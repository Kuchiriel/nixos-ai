#!/usr/bin/env python3
"""fleet-endpoint-sweep.py — use every configured LLM endpoint overnight.

Reads the hub's canonical /api/models catalog, picks one active model per
provider, spawns a read-only agent for each with a concrete task, makes them
converse via the bus, then consolidates their transcripts into a chronological
daily conversation log (the hub /api/transcript is now ordered + deduped).

Safe by design: no production DB/Qdrant writes, no service restarts, no
deletions. Idempotent per day (skips providers already spawned today).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
from datetime import datetime
from pathlib import Path

HOME = Path.home()
REPO = HOME / "projects/nixos-ai"
# MEDIDO 02/12: a porta :8091 (agent-hub standalone) esta MORTA desde a
# migracao do mission control para o Vite 5173 (0 listeners; as rotas da
# 8091 davam 000). No Vite as rotas do hub vivem em /legacy/api/* (as
# /api/* do Vite sao as nativas do SvelteKit: /api/transcript e
# /api/wake dao 404). A base vem do agent-config (fonte unica) e o
# prefixo de rota depende da base.
import sys as _sys
_sys.path.insert(0, str(REPO / "scripts"))
try:
    from agent_config import carregar as _cfg
    _BASE = _cfg().url("agent_hub")
except Exception:
    _BASE = "http://127.0.0.1:5173"
HUB = _BASE
ROUTE_PREFIX = "/legacy/api" if ":5173" in _BASE else "/api"
TOKEN = (HOME / ".config/opencode/agent-hub.token").read_text().strip()
STATE = HOME / ".local/state/jarvis/fleet-endpoint-sweep"
DAY = datetime.now().strftime("%Y-%m-%d")
MANIFEST = STATE / f"{DAY}.json"
LOGDIR = HOME / ".local/state/jarvis/conversation-log"
LOGDIR.mkdir(parents=True, exist_ok=True)
STATE.mkdir(parents=True, exist_ok=True)

TASKS = {
    "groq": "Read-only audit: inspect scripts/agent-hub.mjs /api/transcript and scripts/TOOLS-INDEX.md. Report 3 concrete inconsistencies. Post result to bus issue 100 with tag [endpoint-groq]. Then reply on the bus to the agent [endpoint-nvidia].",
    "nvidia": "Read-only audit: compare modules/ai/models.nix model flags with /etc/jarvis/model-registry.json and report drift. Post to bus with tag [endpoint-nvidia]. Then reply on the bus to [endpoint-cloudflare].",
    "cloudflare": "Read-only audit: list broken relative links in docs/audit/*.md (use scripts/xref_audit.py if useful). Post 3 findings to bus with tag [endpoint-cloudflare]. Then reply to [endpoint-gemini].",
    "gemini": "Read-only audit: verify which scripts in scripts/TOOLS-INDEX.md exist on disk and list stale entries. Post to bus with tag [endpoint-gemini]. Then reply to [endpoint-openrouter].",
    "openrouter": "Read-only audit: summarize active models and cooldowns from /api/models; flag providers with no active model. Post to bus with tag [endpoint-openrouter]. Then reply to [endpoint-ovhcloud].",
    "ovhcloud": "Read-only audit: review docs/audit/TECHNICAL-DEBT.md and IMPROVEMENT-ROADMAP.md for items already fixed; list them. Post to bus with tag [endpoint-ovhcloud]. Then reply to [endpoint-kilocode].",
    "kilocode": "Read-only audit: check inbox delivery states via scripts/wake-fix-inbox.py --dry-run and report stuck queue items. Post to bus with tag [endpoint-kilocode]. Then reply to [endpoint-llm7].",
    "llm7": "Read-only audit: measure which local LLM endpoints answer (/health or /v1/models on 8092/8084/8095/8096) and report. Do not restart or switch models. Post to bus with tag [endpoint-llm7]. Then reply to [endpoint-cohere].",
    "cohere": "Read-only audit: summarize the fleet state from /api/state and highlight idle agents with no model. Post to bus with tag [endpoint-cohere]. Then reply to [endpoint-groq].",
}


def sh(cmd: list[str], timeout: int = 180) -> tuple[int, str]:
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=str(REPO))
    return p.returncode, (p.stdout or p.stderr or "").strip()


def api(path: str) -> dict:
    rc, out = sh(["curl", "-s", "--max-time", "20", "-H",
                  f"x-agent-hub-token: {TOKEN}", HUB + path])
    if rc != 0:
        return {}
    try:
        return json.loads(out)
    except Exception:
        return {}


# (19/11, medido) IDs que responderam de verdade nesta casa. O catalogo
# marca modelos EOL como "active" (diffusiongemma morreu 12/11) e o
# alphabetical-first escolheu um deles -> 0 trabalho do endpoint nvidia.
GOOD_MODEL = {
    # (20/11, MEDIDO) groq e' inutilizavel nesta conta: ate `opencode run` com
    # prompt minimo em /tmp pede 11.843 tokens contra TPM 8.000 do tier free
    # (413). Nao e bug do sweep — exige upgrade da conta ou outra rota.
    "groq": "groq/openai/gpt-oss-20b",
    "nvidia": "nvidia/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning",
    "cloudflare": "cloudflare/@cf/google/gemma-4-26b-a4b-it",
    "gemini": "gemini/gemini-2.5-flash",
    "openrouter": "openrouter/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
    "ovhcloud": "ovhcloud/gpt-oss-20b",
    "kilocode": "kilocode/nvidia/nemotron-3-ultra-550b-a55b:free",
    "llm7": "llm7/gpt-oss:20b",
    "cohere": "cohere/command-r7b-12-2024",
}


def pick_model(provider: dict) -> str:
    pid = provider.get("id", "")
    models = [m for m in provider.get("models", [])
              if m.get("status") == "active" and not m.get("in_cooldown")]
    ids = {m.get("id") for m in models}
    preferred = GOOD_MODEL.get(pid, "")
    if preferred in ids:
        return preferred
    # nunca escolher modelo EOL/diffusion: catalogo diz "active" mas o
    # provider recusa (medido 19/11 no nvidia diffusiongemma).
    usable = [m for m in models
              if not any(w in m.get("id", "").lower() for w in ("diffusion", "eol", "legacy"))]
    usable.sort(key=lambda m: (0 if m.get("tier") in ("fast", "general") else 1,
                               m.get("id", "")))
    return usable[0].get("id", "") if usable else ""


def load_manifest() -> dict:
    return json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {"date": DAY, "spawns": []}


def spawn(provider_id: str, model: str, task: str, peer: str) -> dict | None:
    name = f"endpoint-{provider_id}"
    env = dict(os.environ, JARVIS_SPAWN_ALLOW_OVERRIDE="1")
    cmd = ["python3", "scripts/agent-spawn.py", "--task", task, "--name", name,
           "--model", model, "--requester", os.environ.get("BUS_AGENT", __import__("subprocess").run(["agent-codename"], capture_output=True, text=True).stdout.strip() or "operator-unknown-general")]
    # (22/11, medido) o spawn interno permite 900s; 240s do wrapper rotulava
    # como "spawn timeout" sessoes que EXISTIAM e estavam trabalhando
    # (nvidia/cloudflare/openrouter medidos no /api/agents e /api/transcript).
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=900,
                       cwd=str(REPO), env=env)
    try:
        d = json.loads(p.stdout)
    except Exception:
        return {"name": name, "error": (p.stdout + p.stderr)[:300], "rc": p.returncode}
    if not d.get("ok"):
        return {"name": name, "error": d.get("error", "spawn failed")}
    return {"name": name, "provider": provider_id, "model": model,
            "session": d.get("session"), "peer": peer, "task": task,
            "persona": (d.get("persona") or {}).get("id", "")}


def consolidate_log(manifest: dict) -> Path:
    """Append each spawned conversation to one chronological daily log."""
    out = LOGDIR / f"conversations-{DAY}.md"
    header = f"# Conversas da frota — {DAY}\n\nGerado de /api/transcript (ordenado, dedupado).\n"
    blocks = []
    seen_sessions = set()
    for e in manifest.get("spawns", []):
        sid = e.get("session")
        if not sid:
            continue
        d = api(f"{ROUTE_PREFIX}/transcript?session={sid}")
        lines = d.get("lines", [])
        if not lines:
            continue
        seen_sessions.add(sid)
        blocks.append((e.get("name", sid), e.get("model", "?"), lines))
    # (22/11, medido) spawns que excederam o timeout do wrapper nao entraram
    # no manifest com session, mas EXISTIAM no hub com tool calls reais.
    # Descobrir pelo /api/agents evita que o log diario perca conversas.
    day_start = int(datetime.now().replace(hour=0, minute=0, second=0,
                                          microsecond=0).timestamp() * 1000)
    agents = api(f"{ROUTE_PREFIX}/agents").get("agents") or []
    if isinstance(agents, dict):
        agents = [a for group in agents.values() for a in group]
    for a in agents:
        name = str(a.get("name") or a.get("codename") or "")
        sid = str(a.get("session") or a.get("sessionID") or "")
        if not name.startswith("endpoint-") or sid in seen_sessions:
            continue
        m = re.match(r"ses_spawn(\d+)", sid)
        if not m or int(m.group(1)) < day_start:
            continue
        d = api(f"{ROUTE_PREFIX}/transcript?session={sid}")
        lines = d.get("lines", [])
        if not lines:
            continue
        seen_sessions.add(sid)
        blocks.append((name, str(a.get("model") or "?"), lines))
    blocks.sort(key=lambda b: b[0])
    text = header
    for name, model, lines in blocks:
        text += f"\n## {name} — `{model}`\n\n"
        seen = set()
        for line in lines:
            key = line.replace("\n", " ")[:300]
            if key in seen:
                continue
            seen.add(key)
            text += line.replace("\n", "\n  ") + "\n"
    out.write_text(text)
    (STATE / f"conversations-{DAY}.sha256").write_text(
        hashlib.sha256(out.read_bytes()).hexdigest() + "  " + out.name + "\n")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Use every configured LLM endpoint overnight; consolidate the hub conversation log.")
    ap.add_argument("--consolidate-only", action="store_true",
                    help="only rebuild the daily conversation log from existing spawns")
    ap.add_argument("--only", default="",
                    help="comma-separated provider ids to spawn (retry selective)")
    ap.add_argument("--force", action="store_true",
                    help="respawn providers already present in today's manifest")
    ap.add_argument("--short-task", action="store_true",
                    help="minimal task text for low-TPM tiers")
    args = ap.parse_args()
    manifest = load_manifest()
    if args.consolidate_only:
        log = consolidate_log(manifest)
        print("log:", log, "bytes=", log.stat().st_size)
        return 0
    done = set()
    if not args.force:
        done = {e.get("provider") for e in manifest.get("spawns", []) if e.get("ok", True)}
    models = api(f"{ROUTE_PREFIX}/models")
    providers = models.get("providers", [])
    if args.only:
        wanted = {x.strip() for x in args.only.split(",") if x.strip()}
        providers = [p for p in providers if p.get("id") in wanted]
    print(f"providers={len(providers)} already_today={sorted(done)}")
    ids = [p.get("id") for p in providers if p.get("id")]
    for i, provider in enumerate(providers):
        pid = provider.get("id", "")
        if pid == "groq":
            print("  skip groq: TPM 8000 < 11843 pedidos ate com prompt minimo (20/11)")
            continue
        if not pid or pid in done:
            continue
        model = pick_model(provider)
        if not model:
            print(f"  skip {pid}: no model")
            continue
        peer = f"endpoint-{ids[(i + 1) % len(ids)]}" if ids else " coordinator"
        task = TASKS.get(pid, f"Read-only audit of {pid} configuration; post 3 findings to bus issue 100 with tag [endpoint-{pid}].")
        if args.short_task:
            task = (f"Reply in one sentence what the agent hub /api/transcript does now. "
                    f"Post it to bus issue 100 with tag [endpoint-{pid}] using "
                    "`gh issue comment 100 --repo Kuchiriel/mt5 --body \"<finding>\"`. "
                    "No tools, no file changes.")
        task += (" Use `gh issue comment 100 --repo Kuchiriel/mt5 --body \"<finding>\"` "
                 "to publish. Never write secrets, never restart services, never "
                 "modify production data.")
        try:
            result = spawn(pid, model, task, peer)
        except subprocess.TimeoutExpired:
            # (19/11) Um provider lento (ovhcloud 70B) nao pode matar a
            # varredura inteira: registra o tempo esgotado e segue.
            result = {"name": f"endpoint-{pid}", "provider": pid,
                      "error": "spawn timeout 900s", "ok": False}
        except Exception as exc:  # noqa: BLE001
            result = {"name": f"endpoint-{pid}", "provider": pid,
                      "error": f"spawn failed: {type(exc).__name__}: {exc}"[:300], "ok": False}
        result["ok"] = bool(result.get("session"))
        manifest.setdefault("spawns", []).append(result)
        print(f"  {pid}: {model} -> {result.get('session') or result.get('error')}")
        MANIFEST.write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
    log = consolidate_log(manifest)
    print("log:", log, "bytes=", log.stat().st_size)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
