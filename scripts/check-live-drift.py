#!/usr/bin/env python3
"""check-live-drift.py — is the code in the repo the code the process is running?

PURPOSE
    The house rule "committed code != live code" is only checkable mechanically.
    A long-lived systemd unit keeps the .py it loaded in memory; a Nix-deployed
    unit runs the store path pinned in its ExecStart, so editing the repo
    changes nothing until a deploy happens. This checker measures, per unit:
      * the file the process actually runs (from /proc/<pid>/cmdline)
      * the process start time (/proc/<pid>/stat field 22 + /proc/stat btime)
      * the repo counterpart (sha256 + mtime, plus the newest file of a tree)
    and prints one verdict per target.

VERDICTS
    IN_SYNC                 live code == repo code
    STORE_OLDER             live code is a /nix/store file that differs from
                            the repo: a deploy is pending (restart does NOT
                            help: the path is pinned inside the unit file)
    REPO_EDITED_AFTER_START live process runs the repo but the repo file was
                            touched after the process started: the live process
                            holds the OLD code in memory
    CONFIG_EDITED_AFTER_START  same, for a config file the process read at boot
    NO_PID                  unit is inactive (nothing to compare)
    NO_COUNTERPART          live file has no counterpart in the repo
    BINARY_PINNED           unit runs a binary (informational)

USAGE
    scripts/check-live-drift.py                  # human table + details
    scripts/check-live-drift.py --json           # machine output
    scripts/check-live-drift.py --unit nv-gate.service
    scripts/check-live-drift.py --list-targets
    scripts/check-live-drift.py --discover       # scan the whole host, no table
    scripts/check-live-drift.py --discover --json
    scripts/check-live-drift.py --opencode       # plugins + config of opencode

DISCOVER MODE
    The table above is hand-written. --discover does not need it: it lists
    every systemd --user unit that runs a .py/.sh/.mjs/.js file, matches that
    file against the repo by basename and sha256, and also picks up loose
    processes (started by hand) that run a script of the repo. That answers
    "how many services of the house run code that differs from the repo?"

OPENCODE MODE
    The code opencode runs is not in the argv of the process: it is the
    plugins (symlinks into the repo or into the store) and the config file.
    --opencode lists the loadable plugins, compares each one with the repo
    (sha256), reads the opencode log to find when each plugin was actually
    loaded by the live process, and flags a plugin whose file changed after
    that load: the live session keeps the old code until "opencode reload".

EXIT CODE
    0 = every target IN_SYNC (or informational only)
    1 = at least one real drift
    2 = the checker itself failed (no systemctl, bad target, ...)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# Each target: a systemd --user unit plus what in the repo holds its code.
TARGETS: list[dict] = [
    {
        "unit": "nv-gate.service",
        "kind": "script",
        "repo_file": "scripts/nv-gate.py",
        "why": "Nix-deployed gate: ExecStart pins the store path of the script.",
    },
    {
        "unit": "coord-mcp.service",
        "kind": "module",
        "repo_tree": "modules/ai/jarvis/src/jarvis",
        "repo_file": "modules/ai/jarvis/src/jarvis/coord_http.py",
        "why": "Runs from the repo checkout (python -m jarvis.coord_http).",
    },
    {
        "unit": "night-watch.service",
        "kind": "script",
        "repo_file": "scripts/night-watch.py",
        "why": "Runs from the repo checkout.",
    },
    {
        "unit": "opencode-serve.service",
        "kind": "binary",
        "repo_file": None,
        "config": str(Path.home() / ".config/opencode/opencode.json"),
        "why": "Binary from the store; the config is read at boot.",
    },
    {
        "unit": "agent-hub.mjs",
        "kind": "process",
        "match": "agent-hub.mjs",
        "repo_file": "scripts/agent-hub.mjs",
        "why": "Started by hand (not a systemd unit): matched by cmdline.",
    },
]

CODE_SUFFIXES = (".py", ".sh", ".mjs", ".js", ".mjs")


def run(cmd: list[str]) -> str:
    """Run a command and return stdout (empty string on failure)."""
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return ""
    return out.stdout if out.returncode == 0 else ""


def unit_show(unit: str, prop: str) -> str:
    return run(["systemctl", "--user", "show", unit, "-p", prop, "--value"]).strip()


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(131072), b""):
            h.update(chunk)
    return h.hexdigest()


def proc_argv(pid: int) -> list[str]:
    try:
        raw = Path(f"/proc/{pid}/cmdline").read_bytes()
    except OSError:
        return []
    return [p for p in raw.decode("utf-8", "replace").split("\0") if p]


def proc_environ(pid: int) -> dict[str, str]:
    env: dict[str, str] = {}
    try:
        raw = Path(f"/proc/{pid}/environ").read_bytes()
    except OSError:
        return env
    for item in raw.decode("utf-8", "replace").split("\0"):
        if "=" in item:
            key, value = item.split("=", 1)
            env[key] = value
    return env


def proc_start_epoch(pid: int) -> float | None:
    """Absolute start time of the process (epoch seconds)."""
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return None
    # The comm field can contain spaces and parentheses: split after the last ')'.
    tail = stat.rsplit(")", 1)[-1].split()
    if len(tail) < 20:
        return None
    starttime_ticks = int(tail[19])  # field 22 overall
    btime = 0
    for line in Path("/proc/stat").read_text().splitlines():
        if line.startswith("btime "):
            btime = int(line.split()[1])
            break
    return btime + starttime_ticks / os.sysconf("SC_CLK_TCK")


def iso(epoch: float | None) -> str:
    if epoch is None:
        return "?"
    return datetime.fromtimestamp(epoch).strftime("%Y-%m-%d %H:%M:%S")


def live_script(argv: list[str]) -> str | None:
    """First argument that looks like a source file the process runs."""
    for arg in argv[1:]:
        if arg.startswith("-"):
            continue
        if arg.endswith(CODE_SUFFIXES) and Path(arg).is_file():
            return arg
    return None


def find_process(needle: str) -> int | None:
    """First live PID whose cmdline contains the needle (skip this checker)."""
    me = os.getpid()
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        if pid == me:
            continue
        try:
            cmdline = (entry / "cmdline").read_bytes().decode("utf-8", "replace")
        except OSError:
            continue
        if needle in cmdline and "check-live-drift" not in cmdline:
            return pid
    return None


def newest_in_tree(tree: Path) -> tuple[Path | None, float | None]:
    newest_path: Path | None = None
    newest_mtime = 0.0
    for path in tree.rglob("*"):
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        try:
            mtime = path.stat().st_mtime
        except OSError:
            continue
        if mtime > newest_mtime:
            newest_mtime = mtime
            newest_path = path
    return newest_path, (newest_mtime or None)


def diff_line_count(a: Path, b: Path) -> int | None:
    try:
        out = subprocess.run(
            ["diff", str(a), str(b)], capture_output=True, text=True, timeout=20
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return sum(1 for line in out.splitlines() if line[:1] in "<>")


def unit_deploy_path(unit: str) -> str | None:
    """Where the unit file itself comes from (the deploy lever)."""
    fragment = unit_show(unit, "FragmentPath")
    if not fragment:
        return None
    target = os.path.realpath(fragment)
    return target if target != fragment else None


# ---------------------------------------------------------------- discover --

SKIP_DIRS = {
    ".git", "node_modules", "__pycache__", ".venv", "venv",
    ".mypy_cache", ".pytest_cache", ".ruff_cache",
    ".worktrees", "worktrees",
}
NIX_HASH = re.compile(r"^[0-9a-z]{32}-")


def original_name(name: str) -> str:
    """Strip the Nix store hash prefix: <hash>-name.py -> name.py."""
    return NIX_HASH.sub("", name)


def repo_basename_index() -> dict[str, list[Path]]:
    """Map file name -> repo paths, for every code file of the repo."""
    index: dict[str, list[Path]] = {}
    for path in REPO_ROOT.rglob("*"):
        if not path.is_file() or path.suffix not in CODE_SUFFIXES:
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        index.setdefault(path.name, []).append(path)
    return index


def module_file(argv: list[str], index: dict[str, list[Path]]) -> Path | None:
    """Resolve `python -m a.b.c` to the repo file that implements it."""
    if "-m" not in argv:
        return None
    try:
        module = argv[argv.index("-m") + 1]
    except IndexError:
        return None
    parts = module.split(".")
    candidates = index.get(parts[-1] + ".py", [])
    for candidate in candidates:
        relative = candidate.relative_to(REPO_ROOT).parts
        if len(relative) >= len(parts) and relative[-len(parts):-1] == tuple(parts[:-1]):
            return candidate
    # the module may live in a package dir: match the dotted path anywhere
    needle = "/".join(parts)
    for candidate in candidates:
        if needle in str(candidate):
            return candidate
    return None


def pick_counterpart(
    index: dict[str, list[Path]], live_path: Path
) -> tuple[Path | None, list[Path]]:
    """Best repo match for a live file, by name and by common path suffix."""
    candidates = index.get(original_name(live_path.name), [])
    if not candidates:
        return None, []

    def score(candidate: Path) -> int:
        left = list(candidate.parts)
        right = list(live_path.parts)
        common = 0
        for a, b in zip(reversed(left), reversed(right)):
            if a == b:
                common += 1
            else:
                break
        return common

    ranked = sorted(candidates, key=score, reverse=True)
    return ranked[0], ranked


def live_code_file(argv: list[str]) -> Path | None:
    """The code file the process runs (skip the interpreter)."""
    for arg in argv[1:]:
        if arg.startswith("-"):
            continue
        if arg.endswith(CODE_SUFFIXES):
            path = Path(arg)
            if path.is_file():
                return path
    return None


def list_user_units() -> list[str]:
    out = run([
        "systemctl", "--user", "list-units", "--all", "--type=service",
        "--no-legend", "--no-pager",
    ])
    units = []
    for line in out.splitlines():
        parts = line.split()
        if parts and parts[0].endswith(".service"):
            units.append(parts[0])
    return units


def unit_state(unit: str, index: dict[str, list[Path]] | None = None) -> dict:
    """Live state of one unit: pid, start, argv, live code file."""
    pid_raw = unit_show(unit, "MainPID")
    if not pid_raw:
        return {"unit": unit, "pid": None, "argv": [], "live": None,
                "start": None, "execstart": ""}
    pid = int(pid_raw)
    if pid <= 0:
        return {"unit": unit, "pid": None, "argv": [], "live": None,
                "start": None, "execstart": ""}
    argv = proc_argv(pid)
    live = live_code_file(argv)
    if live is None and index is not None:
        live = module_file(argv, index)
    return {
        "unit": unit,
        "pid": pid,
        "argv": argv,
        "live": live,
        "start": proc_start_epoch(pid),
        "execstart": unit_show(unit, "ExecStart")[:200],
    }


def git_blob_sha_before(path: Path, start: float | None) -> str | None:
    """sha256 of the file as committed in the last commit touching it before start.

    Comparing mtime with the process start is not enough: a file can be
    touched (or rewritten with the same content) without the live process
    holding different code. This returns the content the process most likely
    loaded, so the verdict can separate TOUCHED_ONLY from a real drift.
    """
    if start is None or not path.is_relative_to(REPO_ROOT):
        return None
    relative = path.relative_to(REPO_ROOT)
    stamp = datetime.fromtimestamp(start).strftime("%Y-%m-%d %H:%M:%S")
    rev = run([
        "git", "-C", str(REPO_ROOT), "log", "-1", "--format=%H",
        f"--before={stamp}", "--", str(relative),
    ]).strip()
    if not rev:
        return None
    try:
        blob = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "show", f"{rev}:{relative}"],
            capture_output=True, timeout=20,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if blob.returncode != 0:
        return None
    return hashlib.sha256(blob.stdout).hexdigest()


def judge_live(live: Path, start: float | None, repo_path: Path | None) -> dict:
    """Verdict for one live file against its repo counterpart."""
    verdict = {
        "live_path": str(live),
        "live_sha256": sha256(live)[:16],
        "live_size": live.stat().st_size,
        "repo_file": str(repo_path) if repo_path else None,
        "verdict": "NO_COUNTERPART",
        "drift": False,
        "evidence": [],
    }
    if live.is_relative_to(REPO_ROOT):
        mtime = live.stat().st_mtime
        verdict["repo_mtime"] = iso(mtime)
        if start is not None and mtime > start:
            before = git_blob_sha_before(live, start)
            current = sha256(live)
            if before is None:
                verdict["verdict"] = "REPO_EDITED_AFTER_START"
                verdict["drift"] = True
                verdict["evidence"].append(
                    f"{live} changed at {iso(mtime)}, process started at "
                    f"{iso(start)}: the live process holds the OLD code"
                )
            elif before != current:
                verdict["verdict"] = "REPO_EDITED_AFTER_START"
                verdict["drift"] = True
                verdict["evidence"].append(
                    f"{live} changed at {iso(mtime)}, process started at "
                    f"{iso(start)}; the content differs from the last commit "
                    f"before the start: the live process holds the OLD code"
                )
            else:
                verdict["verdict"] = "TOUCHED_ONLY"
                verdict["evidence"].append(
                    f"{live} was touched at {iso(mtime)} but the content is the "
                    f"same as the last commit before the start: no code drift"
                )
        else:
            verdict["verdict"] = "IN_SYNC"
            verdict["evidence"].append(
                f"runs the repo file, unchanged since {iso(mtime)}"
            )
        return verdict

    if not repo_path or not repo_path.is_file():
        verdict["evidence"].append("no counterpart in the repo")
        return verdict

    repo_hash = sha256(repo_path)
    verdict["repo_sha256"] = repo_hash[:16]
    verdict["repo_size"] = repo_path.stat().st_size
    verdict["repo_mtime"] = iso(repo_path.stat().st_mtime)
    if repo_hash == sha256(live):
        verdict["verdict"] = "IN_SYNC"
        verdict["evidence"].append("live store file == repo file (byte identical)")
        return verdict

    verdict["verdict"] = "STORE_OLDER"
    verdict["drift"] = True
    verdict["diff_lines"] = diff_line_count(live, repo_path)
    verdict["evidence"].append(
        f"live={live} (store) != repo={repo_path}; "
        f"{verdict['diff_lines']} changed lines"
    )
    return verdict


def discover() -> dict:
    """Scan every user unit and every loose process for code drift."""
    index = repo_basename_index()
    rows: list[dict] = []
    covered_pids: set[int] = set()

    for unit in list_user_units():
        state = unit_state(unit, index)
        if not state["pid"]:
            continue
        covered_pids.add(state["pid"])
        live = state["live"]
        if live is None:
            rows.append({
                "kind": "unit", "unit": unit, "pid": state["pid"],
                "started_at": iso(state["start"]),
                "live_path": None, "repo_file": None,
                "verdict": "BINARY_OR_NO_CODE", "drift": False,
                "evidence": [f"argv: {' '.join(state['argv'])[:120]}"],
            })
            continue
        counterpart, candidates = pick_counterpart(index, live)
        row = judge_live(live, state["start"], counterpart)
        row.update({
            "kind": "unit", "unit": unit, "pid": state["pid"],
            "started_at": iso(state["start"]),
            "repo_candidates": [str(c) for c in candidates[:4]],
        })
        rows.append(row)

    # loose processes (started by hand, not by a unit)
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        if pid == os.getpid() or pid in covered_pids:
            continue
        try:
            raw = (entry / "cmdline").read_bytes().decode("utf-8", "replace")
        except OSError:
            continue
        argv = [a for a in raw.split("\0") if a]
        if not argv or "check-live-drift" in raw:
            continue
        live = None
        for arg in argv:
            if arg.endswith(CODE_SUFFIXES):
                path = Path(arg)
                if path.is_file():
                    live = path
                    break
        if live is None or not live.is_relative_to(REPO_ROOT):
            continue
        start = proc_start_epoch(pid)
        row = judge_live(live, start, live)
        row.update({
            "kind": "process", "unit": f"pid:{pid}", "pid": pid,
            "started_at": iso(start),
            "repo_candidates": [str(live)],
        })
        rows.append(row)

    return {
        "scanned_at": iso(datetime.now().timestamp()),
        "units": len(list_user_units()),
        "rows": rows,
        "drift": [r for r in rows if r["drift"]],
    }


# --------------------------------------------------------------- opencode --

LOADABLE_SUFFIXES = (".js", ".ts", ".mjs")
PLUGIN_DIRS = [
    (Path.home() / ".config/opencode/plugins",
     REPO_ROOT / "home-manager/files/opencode/plugins"),
    (Path.home() / "projects/.opencode/plugins",
     REPO_ROOT.parent / ".opencode/plugins"),
]
OPENCODE_LOG = Path.home() / ".local/share/opencode/log/opencode.log"
OPENCODE_CONFIG = Path.home() / ".config/opencode/opencode.json"


def opencode_load_events(after_epoch: float | None) -> dict[str, str]:
    """plugin path -> first load timestamp (UTC ISO) after the process start.

    The opencode log is the only evidence of what the live process actually
    loaded: the plugins are not in the argv.
    """
    events: dict[str, str] = {}
    if not OPENCODE_LOG.exists():
        return events
    threshold = ""
    if after_epoch is not None:
        threshold = datetime.fromtimestamp(
            after_epoch, timezone.utc
        ).strftime("%Y-%m-%dT%H:%M:%S")
    raw = OPENCODE_LOG.read_bytes()[-8_000_000:].decode("utf-8", "replace")
    for line in raw.splitlines():
        if 'msg="loading plugin"' not in line:
            continue
        stamp = line.split("timestamp=", 1)[-1].split(" ", 1)[0]
        if threshold and stamp < threshold:
            continue
        match = re.search(r"id=(\S+)", line)
        if match and match.group(1) not in events:
            events[match.group(1)] = stamp
    return events


def audit_opencode() -> dict:
    """Plugins and config of the live opencode, against the repo."""
    pid_raw = unit_show("opencode-serve.service", "MainPID")
    pid = int(pid_raw) if pid_raw.isdigit() else 0
    start = proc_start_epoch(pid) if pid else None
    loads = opencode_load_events(start)

    rows: list[dict] = []
    for plugin_dir, repo_dir in PLUGIN_DIRS:
        if not plugin_dir.is_dir():
            continue
        for entry in sorted(plugin_dir.iterdir()):
            if not entry.is_file() or entry.suffix not in LOADABLE_SUFFIXES:
                continue
            target = entry.resolve()
            repo_file = repo_dir / entry.name
            row = {
                "plugin": str(entry),
                "target": str(target),
                "origin": ("store" if str(target).startswith("/nix/store")
                           else "repo" if str(target).startswith(str(REPO_ROOT))
                           else "other"),
                "repo_file": str(repo_file) if repo_file.exists() else None,
                "mtime": iso(target.stat().st_mtime),
                "loaded_at": loads.get(str(entry)),
                "verdict": "IN_SYNC",
                "drift": False,
                "evidence": [],
            }
            if repo_file.exists():
                live_hash = sha256(target)
                repo_hash = sha256(repo_file)
                row["live_sha256"] = live_hash[:16]
                row["repo_sha256"] = repo_hash[:16]
                if live_hash != repo_hash:
                    row["verdict"] = "STORE_OLDER"
                    row["drift"] = True
                    row["evidence"].append(
                        f"live sha {live_hash[:12]} != repo sha {repo_hash[:12]}: "
                        f"deploy pendente"
                    )
            loaded_at = row["loaded_at"]
            if loaded_at and target.stat().st_mtime > start if start else False:
                row["verdict"] = "LOADED_OLD"
                row["drift"] = True
                row["evidence"].append(
                    f"o arquivo mudou depois do carregamento ({row['mtime']}): "
                    f"a sessao viva roda a versao antiga ate 'opencode reload'"
                )
            elif not loaded_at:
                row["verdict"] = "NOT_LOADED"
                row["evidence"].append(
                    "nao aparece no log como carregado neste boot do opencode"
                )
            else:
                row["evidence"].append(
                    f"carregado em {loaded_at}, arquivo sem mudanca depois"
                )
            rows.append(row)

    config_row = {
        "config": str(OPENCODE_CONFIG),
        "is_symlink": OPENCODE_CONFIG.is_symlink(),
        "target": os.path.realpath(OPENCODE_CONFIG) if OPENCODE_CONFIG.exists() else None,
        "mtime": iso(OPENCODE_CONFIG.stat().st_mtime) if OPENCODE_CONFIG.exists() else None,
        "verdict": "IN_SYNC",
        "drift": False,
        "evidence": [],
    }
    if OPENCODE_CONFIG.exists():
        if OPENCODE_CONFIG.is_symlink():
            config_row["evidence"].append(
                f"symlink para {config_row['target']}: a config segue o build"
            )
        else:
            config_row["verdict"] = "CONFIG_EDITED_AFTER_START"
            config_row["drift"] = True
            config_row["evidence"].append(
                "ARQUIVO REGULAR: um ajuste manual aqui some no proximo build"
            )
        if start is not None and OPENCODE_CONFIG.stat().st_mtime > start:
            config_row["verdict"] = "CONFIG_EDITED_AFTER_START"
            config_row["drift"] = True
            config_row["evidence"].append(
                f"a config mudou as {config_row['mtime']} e o processo subiu "
                f"as {iso(start)}: o vivo leu a versao antiga"
            )
    return {
        "scanned_at": iso(datetime.now().timestamp()),
        "pid": pid,
        "started_at": iso(start),
        "plugins": rows,
        "config": config_row,
        "drift": [r for r in rows if r["drift"]]
        + ([config_row] if config_row["drift"] else []),
    }


def render_opencode(report: dict) -> str:
    lines = []
    lines.append(f"OPENCODE {report['scanned_at']}: PID {report['pid']} "
                 f"(inicio {report['started_at']}), "
                 f"{len(report['plugins'])} plugins carregaveis, "
                 f"{len(report['drift'])} com drift")
    lines.append(f"{'PLUGIN':46} {'VERDICT':14} {'ORIGEM':7} CARREGADO")
    lines.append("-" * 100)
    for r in sorted(report["plugins"], key=lambda x: (not x["drift"], x["plugin"])):
        lines.append(
            f"{Path(r['plugin']).name[:46]:46} {r['verdict']:14} "
            f"{r['origin']:7} {r['loaded_at'] or '(nao carregado)'}"
        )
    lines.append("")
    for r in report["plugins"]:
        if not r["drift"]:
            continue
        lines.append(f"[{r['plugin']}] {r['verdict']}")
        lines.append(f"  target: {r['target']}")
        if r.get("repo_file"):
            lines.append(f"  repo  : {r['repo_file']}")
        for note in r["evidence"]:
            lines.append(f"  - {note}")
        lines.append("")
    cfg = report["config"]
    lines.append(f"[config] {cfg['verdict']}")
    lines.append(f"  {cfg['config']} -> {cfg['target']}")
    for note in cfg["evidence"]:
        lines.append(f"  - {note}")
    return "\n".join(lines)


def render_discover(report: dict) -> str:
    rows = report["rows"]
    code_rows = [r for r in rows if r["verdict"] != "BINARY_OR_NO_CODE"]
    noise = [r for r in rows if r["verdict"] == "BINARY_OR_NO_CODE"]
    lines = []
    lines.append(f"DISCOVER {report['scanned_at']}: {len(code_rows)} processos com codigo, "
                 f"{len(report['drift'])} com drift")
    lines.append(f"{'KIND':8} {'ALVO':26} {'VERDICT':28} {'PID':>9}  STARTED")
    lines.append("-" * 100)
    for r in sorted(code_rows, key=lambda x: (not x["drift"], x["kind"], x["unit"])):
        lines.append(
            f"{r['kind']:8} {r['unit'][:26]:26} {r['verdict']:28} "
            f"{str(r['pid'] or '-'):>9}  {r['started_at'] or '-'}"
        )
    lines.append("")
    for r in report["drift"]:
        lines.append(f"[{r['unit']}] {r['verdict']}")
        lines.append(f"  live : {r['live_path']}")
        if r.get("repo_file"):
            lines.append(f"  repo : {r['repo_file']}")
        for note in r["evidence"]:
            lines.append(f"  - {note}")
        if len(r.get("repo_candidates") or []) > 1:
            lines.append(f"  outros candidatos: {r['repo_candidates'][1:]}")
        lines.append("")
    lines.append(
        f"({len(noise)} units sem codigo do repo (binarios do sistema e do "
        f"ambiente grafico), omitidos; estao no --json)"
    )
    return "\n".join(lines)


def check_target(target: dict) -> dict:
    unit = target["unit"]
    result: dict = {
        "unit": unit,
        "kind": target["kind"],
        "why": target.get("why", ""),
        "verdict": "UNKNOWN",
        "drift": False,
        "pid": None,
        "started_at": None,
        "live_path": None,
        "repo_file": target.get("repo_file"),
        "evidence": [],
    }
    repo_file = (
        REPO_ROOT / target["repo_file"] if target.get("repo_file") else None
    )

    if target["kind"] == "process":
        pid = find_process(target["match"])
        if pid is None:
            result["verdict"] = "NO_PID"
            result["evidence"].append(
                f"no running process matches {target['match']!r}"
            )
            return result
        result["pid"] = pid
        start = proc_start_epoch(pid)
        result["started_at"] = iso(start)
        argv = proc_argv(pid)
        result["argv"] = argv
        live = live_script(argv)
        if not live:
            result["verdict"] = "NO_COUNTERPART"
            result["evidence"].append(f"no source file in argv: {argv}")
            return result
        live_path = Path(live)
        result["live_path"] = str(live_path)
        if not live_path.is_file():
            result["verdict"] = "NO_COUNTERPART"
            result["evidence"].append(f"live file not readable: {live}")
            return result
        result["live_sha256"] = sha256(live_path)[:16]
        result["live_size"] = live_path.stat().st_size
        mtime = live_path.stat().st_mtime
        result["repo_mtime"] = iso(mtime)
        if repo_file and repo_file.is_file():
            repo_hash = sha256(repo_file)
            result["repo_sha256"] = repo_hash[:16]
            if repo_hash != sha256(live_path):
                result["verdict"] = "REPO_EDITED_AFTER_START"
                result["drift"] = True
                result["evidence"].append(
                    f"live process runs a different content than the repo file "
                    f"(live sha {result['live_sha256']}, repo sha "
                    f"{result['repo_sha256']})"
                )
                return result
        if start is not None and mtime > start:
            result["verdict"] = "REPO_EDITED_AFTER_START"
            result["drift"] = True
            result["evidence"].append(
                f"{live_path} changed at {iso(mtime)}, process started at "
                f"{iso(start)}: the live process holds the OLD code"
            )
        else:
            result["verdict"] = "IN_SYNC"
            result["evidence"].append(
                f"runs the repo file, unchanged since {iso(mtime)}"
            )
        return result

    pid_raw = unit_show(unit, "MainPID")
    if not pid_raw:
        result["evidence"].append("systemctl returned no MainPID")
        result["verdict"] = "NO_PID"
        return result
    pid = int(pid_raw)
    if pid <= 0:
        result["verdict"] = "NO_PID"
        result["evidence"].append("unit is not running")
        return result

    result["pid"] = pid
    start = proc_start_epoch(pid)
    result["started_at"] = iso(start)
    argv = proc_argv(pid)
    result["argv"] = argv

    execstart = unit_show(unit, "ExecStart")
    result["execstart"] = execstart[:220]

    # --- binary target -------------------------------------------------
    if target["kind"] == "binary":
        result["verdict"] = "BINARY_PINNED"
        result["live_path"] = argv[0] if argv else None
        if repo_file and repo_file.is_file():
            result["evidence"].append(
                f"binary={result['live_path']} (store hash pinned in the unit)"
            )
        config = target.get("config")
        if config:
            cfg_path = Path(config)
            if cfg_path.is_file():
                cfg_mtime = cfg_path.stat().st_mtime
                result["config_mtime"] = iso(cfg_mtime)
                if start is not None and cfg_mtime > start:
                    result["verdict"] = "CONFIG_EDITED_AFTER_START"
                    result["drift"] = True
                    result["evidence"].append(
                        f"config {cfg_path} changed at {iso(cfg_mtime)}, "
                        f"process started at {iso(start)}: the live process "
                        f"holds the config it read at boot"
                    )
        return result

    # --- module target -------------------------------------------------
    if target["kind"] == "module":
        env = proc_environ(pid)
        pythonpath = env.get("PYTHONPATH", "")
        result["pythonpath"] = pythonpath
        # The verdict follows the module the process actually imported. The
        # whole package tree is only context: a file of another module that
        # changed after the start says nothing about this process.
        index = repo_basename_index()
        imported = module_file(argv, index)
        tree = REPO_ROOT / target["repo_tree"]
        newest_path, newest_mtime = newest_in_tree(tree)
        result["newest_repo_file"] = str(newest_path) if newest_path else None
        result["newest_repo_mtime"] = iso(newest_mtime)
        if imported is None:
            result["verdict"] = "NO_COUNTERPART"
            result["evidence"].append(
                f"could not resolve the module of argv: {argv[:3]}"
            )
            return result
        result["imported_file"] = str(imported)
        result["live_sha256"] = sha256(imported)[:16]
        judged = judge_live(imported, start, imported)
        result["verdict"] = judged["verdict"]
        result["drift"] = judged["drift"]
        result["evidence"].extend(judged["evidence"])
        if newest_mtime and start is not None and newest_mtime > start:
            result["evidence"].append(
                f"other file of {target['repo_tree']} changed after the start: "
                f"{newest_path} ({iso(newest_mtime)}); it only matters if this "
                f"process imports it later (lazy import)"
            )
        if repo_file and repo_file.is_file():
            result["repo_sha256"] = sha256(repo_file)[:16]
        return result

    # --- script target -------------------------------------------------
    live = live_script(argv) or target.get("live_path")
    if not live:
        result["verdict"] = "NO_COUNTERPART"
        result["evidence"].append(f"no source file in argv: {argv}")
        return result
    live_path = Path(live)
    result["live_path"] = str(live_path)
    if not live_path.is_file():
        result["verdict"] = "NO_COUNTERPART"
        result["evidence"].append(f"live file not readable: {live}")
        return result

    live_hash = sha256(live_path)
    result["live_sha256"] = live_hash[:16]
    result["live_size"] = live_path.stat().st_size

    if live_path.is_relative_to(REPO_ROOT):
        # Live code IS the repo file: only the start time can drift.
        mtime = live_path.stat().st_mtime
        result["repo_mtime"] = iso(mtime)
        if start is not None and mtime > start:
            result["verdict"] = "REPO_EDITED_AFTER_START"
            result["drift"] = True
            result["evidence"].append(
                f"{live_path} changed at {iso(mtime)}, process started at "
                f"{iso(start)}: the live process holds the OLD code"
            )
        else:
            result["verdict"] = "IN_SYNC"
            result["evidence"].append(
                f"runs the repo file, unchanged since {iso(mtime)}"
            )
        return result

    # Live code lives in the Nix store: compare with the repo counterpart.
    result["live_kind"] = "nix-store"
    deploy = unit_deploy_path(unit)
    if deploy:
        result["unit_file_from"] = deploy
    if not repo_file or not repo_file.is_file():
        result["verdict"] = "NO_COUNTERPART"
        result["evidence"].append(
            f"live={live_path} has no counterpart in the repo"
        )
        return result

    repo_hash = sha256(repo_file)
    result["repo_sha256"] = repo_hash[:16]
    result["repo_size"] = repo_file.stat().st_size
    result["repo_mtime"] = iso(repo_file.stat().st_mtime)
    if repo_hash == live_hash:
        result["verdict"] = "IN_SYNC"
        result["evidence"].append("live store file == repo file (byte identical)")
        return result

    result["verdict"] = "STORE_OLDER"
    result["drift"] = True
    result["diff_lines"] = diff_line_count(live_path, repo_file)
    result["evidence"].append(
        f"live={live_path} (store, sha {live_hash[:12]}) != repo={repo_file} "
        f"(sha {repo_hash[:12]}, changed at {result['repo_mtime']}); "
        f"{result['diff_lines']} changed lines"
    )
    if deploy:
        result["evidence"].append(
            f"the unit file comes from {deploy}: restart does NOT change the "
            f"pinned store path, a deploy (home-manager rebuild) does"
        )
    return result


def render(results: list[dict]) -> str:
    lines = []
    lines.append(f"{'UNIT':24} {'VERDICT':28} {'PID':>9}  STARTED")
    lines.append("-" * 86)
    for r in results:
        lines.append(
            f"{r['unit']:24} {r['verdict']:28} {str(r['pid'] or '-'):>9}  "
            f"{r['started_at'] or '-'}"
        )
    lines.append("")
    for r in results:
        lines.append(f"[{r['unit']}] {r['verdict']}")
        if r.get("live_path"):
            lines.append(f"  live : {r['live_path']}")
        if r.get("execstart"):
            lines.append(f"  exec : {r['execstart']}")
        if r.get("unit_file_from"):
            lines.append(f"  unit : {r['unit_file_from']}")
        if r.get("repo_file"):
            lines.append(f"  repo : {r['repo_file']}")
        for note in r["evidence"]:
            lines.append(f"  - {note}")
        lines.append("")
    drift = [r["unit"] for r in results if r["drift"]]
    if drift:
        lines.append(f"DRIFT in {len(drift)}/{len(results)}: {', '.join(drift)}")
    else:
        lines.append(f"no drift in {len(results)}/{len(results)} targets")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="machine output")
    parser.add_argument("--unit", action="append", help="only this unit")
    parser.add_argument("--list-targets", action="store_true")
    parser.add_argument(
        "--discover",
        action="store_true",
        help="scan every user unit and loose process, no hand-written table",
    )
    parser.add_argument(
        "--opencode",
        action="store_true",
        help="audit the plugins and the config the live opencode loaded",
    )
    args = parser.parse_args()

    if args.list_targets:
        for t in TARGETS:
            print(f"{t['unit']:24} {t['kind']:8} {t.get('repo_file') or t.get('repo_tree')}")
        return 0

    if not shutil.which("systemctl"):
        print("systemctl not found: cannot inspect systemd units", file=sys.stderr)
        return 2

    if args.discover:
        report = discover()
        if args.json:
            print(json.dumps(report, indent=2, ensure_ascii=False))
        else:
            print(render_discover(report))
        return 1 if report["drift"] else 0

    if args.opencode:
        report = audit_opencode()
        if args.json:
            print(json.dumps(report, indent=2, ensure_ascii=False))
        else:
            print(render_opencode(report))
        return 1 if report["drift"] else 0

    targets = TARGETS
    if args.unit:
        wanted = set(args.unit)
        targets = [t for t in TARGETS if t["unit"] in wanted]
        if not targets:
            print(f"no target matches {sorted(wanted)}", file=sys.stderr)
            return 2

    results = [check_target(t) for t in targets]
    if args.json:
        print(json.dumps(results, indent=2, ensure_ascii=False))
    else:
        print(render(results))
    return 1 if any(r["drift"] for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
