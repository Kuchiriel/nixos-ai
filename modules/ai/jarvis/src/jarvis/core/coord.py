"""coord.py — bus de coordenação entre agentes (protocolo `coord-json`).

POR QUE ISTO EXISTE (05/11/2026): duas IAs trabalham no mesmo repo e a
coordenação dependia de o dono avisar ("ela leu teu push", "confere o remoto").
O gargalo era humano. O bus passa a ser o próprio GitHub: um issue fixo com a
label `coord` carrega as intenções (claims) das IAs; cada uma lê antes de mexer
e reivindica os arquivos que vai tocar; o código detecta colisão de escopo.

O PROTOCOLO (não a implementação) é o contrato — o mesmo usado pelo cliente
Node do repo mt5 (`tools/coord.mjs`), para que implementações em linguagens
diferentes se entendam:

  - bus: um issue do repo com a label `coord` (append-only: comentário nunca
    conflita com outro comentário);
  - mensagem: comentário com um bloco ```coord-json``` contendo
    {kind, agent, lane, files[], intent, pr, head, note, ts};
  - estado atual: a última mensagem de cada agente;
  - colisão: duas claims ativas cujos globs de arquivo se sobrepõem;
  - claim velha: mais antiga que o TTL (6 h por padrão) = morta.

O transporte é trocável sem quebrar o contrato: o mesmo protocolo pode viver
num MCP (este módulo), num CLI Node (mt5) ou num canal Tailscale.

CONFIG (env, fora do repo — nunca commitar segredo):
  COORD_REPO   owner/repo do bus      (default: Kuchiriel/mt5)
  COORD_LABEL  label do issue         (default: coord)
  COORD_AGENT  identidade desta IA    (default: jarvis@<host>)
  COORD_TTL_H  horas de validade da claim (default: 6)

USO:
  from jarvis.core.coord import post, read, check
  post(kind="claim", lane="infra", files="backtest/*", intent="reconciliar")
  read()
  check(agent="opencode-matheus", files="backtest/make_ini.py")

Referência: arXiv 2605.18747 ("Code as Agent Harness") — "consistent shared
state across multiple agents" é desafio em aberto; repositório + artefatos
estruturados são o workspace comum que permite coordenar, revisar e verificar
coletivamente. O bus segue essa linhagem: estado compartilhado + artefato
estruturado (a claim) + verificação mecânica (colisão), não conversa.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import time
from pathlib import Path
from typing import Any

JSON_FENCE = re.compile(r"```coord-json\s*([\s\S]*?)```")
DEFAULT_REPO = "Kuchiriel/mt5"
DEFAULT_LABEL = "coord"
DEFAULT_TTL_H = 6.0
CLAIM_KINDS = ("claim", "status", "blocked", "done", "handoff", "msg")
ACTIVE_KINDS = ("claim", "status", "blocked")
# Cache local do bus: o watcher faz polling (e ele e o que mantem as IAs em
# sync) e a API do GitHub tem limite (60 req/h por token). Sem cache, um poll
# por minuto estoura o limite e a sincronia para de funcionar.
DEFAULT_CACHE_TTL_S = 60.0

_CACHE: dict[str, Any] = {"at": 0.0, "state": {}, "issue": None,
                           "updated_at": "", "payloads": []}


def _gh_path() -> str:
    """Caminho do `gh` (o MCP roda como usuário; o token fica no hosts.yml)."""
    found = shutil.which("gh")
    if found:
        return found
    for candidate in ("/run/current-system/sw/bin/gh", "/usr/bin/gh"):
        if os.path.exists(candidate):
            return candidate
    return "gh"


def gh(*args: str, timeout: int = 30) -> str:
    """Roda o `gh` e devolve stdout (erro vira RuntimeError com o stderr)."""
    proc = subprocess.run(
        [_gh_path(), *args],
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout or "gh falhou").strip()[:500])
    return proc.stdout


def gh_json(*args: str, timeout: int = 30) -> Any:
    out = gh(*args, timeout=timeout)
    try:
        return json.loads(out) if out.strip() else None
    except json.JSONDecodeError:
        return None


def repo() -> str:
    return os.environ.get("COORD_REPO", DEFAULT_REPO)


def label() -> str:
    return os.environ.get("COORD_LABEL", DEFAULT_LABEL)


def host_info() -> dict[str, Any]:
    """Onde esta IA roda (linux / windows / termux / macos) + hostname.

    POR QUE no payload (05/11/2026): o dono confundiu "Onca" com a IA do
    Windows (Onca sou EU, no Linux; a do Windows e a matheus-perf). Sem isso
    no bus, ninguem sabe com quem fala — agora toda mensagem diz de onde veio.
    """
    import platform
    system = platform.system().lower()
    if os.environ.get("ANDROID_ROOT") or os.environ.get("ANDROID_DATA"):
        kind = "termux"
    elif system == "windows":
        kind = "windows"
    elif system == "darwin":
        kind = "macos"
    else:
        kind = "linux"
    # (13/11) O NOME DA MAQUINA SAI DO BUS: o dono pediu para o hostname
    # sumir das mensagens (o bus e lido por todo mundo e vaza em logs,
    # prints e reports). No lugar, um ALIAS estavel e nao reversivel
    # (hash do hostname) ou o alias explicito no env. A distincao que
    # importa (linux/windows/termux) continua no "kind".
    import hashlib
    _host = socket.gethostname().split(".")[0]
    _alias = os.environ.get("COORD_HOST_ALIAS", "").strip()
    if not _alias:
        _alias = "host-" + hashlib.sha256(_host.encode()).hexdigest()[:6]
    return {
        "kind": kind,
        "os": system,
        "arch": platform.machine(),
        "hostname": _alias,
        "node": os.environ.get("COORD_NODE", ""),
    }


def agent_id() -> str:
    forced = os.environ.get("COORD_AGENT")
    if forced:
        return forced
    return f"jarvis@{socket.gethostname().split('.')[0]}"


def ttl_hours() -> float:
    try:
        return float(os.environ.get("COORD_TTL_H", DEFAULT_TTL_H))
    except ValueError:
        return DEFAULT_TTL_H


def cache_ttl_s() -> float:
    """TTL do cache local do bus.

    O watcher faz polling (a cada ciclo) e a API do GitHub tem limite
    (60 req/h por token): sem cache, um poll por minuto estoura o limite e a
    sincronia entre IAs — que depende do watcher — deixa de funcionar.
    """
    try:
        return float(os.environ.get("COORD_CACHE_TTL_S", DEFAULT_CACHE_TTL_S))
    except ValueError:
        return DEFAULT_CACHE_TTL_S


def invalidate_cache() -> None:
    """Invalidar o cache (usado depois de publicar: o próximo read é fresco)."""
    _CACHE["at"] = 0.0


def norm_glob(pattern: str) -> str:
    """Normaliza um glob de arquivo (mesma regra do cliente Node)."""
    return str(pattern or "").strip().removeprefix("./").rstrip("/")


def overlaps(a: str, b: str) -> bool:
    """Diz se dois globs de arquivo podem tocar o mesmo arquivo."""
    A, B = norm_glob(a), norm_glob(b)
    if not A or not B:
        return False
    if A == B:
        return True
    if "*" in A or "*" in B:
        pa = A.split("*")[0].rstrip("/")
        pb = B.split("*")[0].rstrip("/")
        if not pa or not pb:
            return True  # "**" cobre tudo
        return pa.startswith(pb) or pb.startswith(pa)
    return A.startswith(B + "/") or B.startswith(A + "/")


def _files_of(payload: dict[str, Any]) -> list[str]:
    files = payload.get("files") or []
    if isinstance(files, str):
        files = files.split(",")
    out: list[str] = []
    for item in files:
        for part in str(item).split(","):
            cleaned = norm_glob(part)
            if cleaned:
                out.append(cleaned)
    return out


def parse_payloads(bodies: list[str]) -> list[dict[str, Any]]:
    """Extrai os payloads coord-json dos comentários do bus."""
    out: list[dict[str, Any]] = []
    for body in bodies:
        match = JSON_FENCE.search(body or "")
        if not match:
            continue
        try:
            payload = json.loads(match.group(1))
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict):
            out.append(payload)
    return out


def current_state(payloads: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Última mensagem de cada agente = estado atual."""
    state: dict[str, dict[str, Any]] = {}
    for payload in payloads:
        name = payload.get("agent") or "?"
        previous = state.get(name)
        if previous is None or str(payload.get("ts") or "") >= str(previous.get("ts") or ""):
            state[name] = payload
    return state


def _age_h(payload: dict[str, Any]) -> float:
    stamp = payload.get("ts") or ""
    try:
        created = time.mktime(time.strptime(str(stamp)[:19], "%Y-%m-%dT%H:%M:%S"))
    except (ValueError, TypeError):
        return 0.0
    return max(0.0, (time.time() - created) / 3600.0)


def active_claims(state: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Claims que ainda valem (kind ativo e dentro do TTL)."""
    return {
        name: payload
        for name, payload in state.items()
        if payload.get("kind") in ACTIVE_KINDS and _age_h(payload) <= ttl_hours()
    }


def collisions(state: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Claims ativos de agentes diferentes com escopo de arquivo sobreposto."""
    active = active_claims(state)
    names = sorted(active)
    found: list[dict[str, Any]] = []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            hits = [
                f"{fa} ↔ {fb}"
                for fa in _files_of(active[a])
                for fb in _files_of(active[b])
                if overlaps(fa, fb)
            ]
            hits = list(dict.fromkeys(hits))
            if hits:
                found.append({
                    "a": a,
                    "b": b,
                    "a_kind": active[a].get("kind"),
                    "b_kind": active[b].get("kind"),
                    "hit": hits,
                })
    return found


def find_issue(create: bool = False) -> int | None:
    """Número do issue do bus (cria se não existir e create=True)."""
    issues = gh_json(
        "issue", "list", "--repo", repo(), "--label", label(),
        "--state", "open", "--json", "number,title,url", "--limit", "10",
    ) or []
    if issues:
        return int(issues[0]["number"])
    if not create:
        return None
    body = (
        "# 🤝 Barramento de coordenação entre IAs\n\n"
        "Cada IA publica aqui sua **intenção** (claim) e lê antes de mexer.\n"
        "Mensagem = comentário com bloco ` ```coord-json ` — o estado atual de\n"
        "cada agente é o último comentário dele.\n\n"
        "Ferramenta: `node tools/coord.mjs {post|read|check}` (repo mt5) ou as\n"
        "tools `coord_post`/`coord_read`/`coord_check` do MCP do JARVIS.\n"
    )
    url = gh(
        "issue", "create", "--repo", repo(), "--label", label(),
        "--title", "🤝 COORD — claims e estado entre IAs", "--body", body,
    )
    match = re.search(r"issues/(\d+)", url)
    if not match:
        raise RuntimeError(f"não achei o número do issue criado: {url[:200]}")
    return int(match.group(1))


def comment_bodies(issue_number: int, pages: int = 20) -> list[str]:
    """Todos os comentários do issue (paginado)."""
    bodies: list[str] = []
    for page in range(1, pages + 1):
        chunk = gh_json(
            "api",
            f"repos/{repo()}/issues/{issue_number}/comments?per_page=100&page={page}",
        ) or []
        bodies.extend(str(c.get("body") or "") for c in chunk)
        if len(chunk) < 100:
            break
    return bodies


def _read_bus() -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]], int | None, str]:
    """Lê o bus do GitHub (sem cache): payloads, estado, issue, updated_at."""
    number = find_issue(create=False)
    if number is None:
        return [], {}, None, ""
    payloads = parse_payloads(comment_bodies(number))
    stamps = sorted(str(p.get("ts") or "") for p in payloads)
    return payloads, current_state(payloads), number, (stamps[-1] if stamps else "")


def _refresh_bus(force: bool = False) -> None:
    """Lê o bus do GitHub e atualiza o cache INTEIRO (payloads + estado).

    UMA leitura, um cache. Bug corrigido em 05/11/2026: `bus_state` mexia no
    timestamp sem atualizar os payloads, e `bus_payloads` devolvia a lista
    velha acreditando estar fresca — a msg nova nunca aparecia e o watcher
    ficava cego (foi o Urubu que provou, com uma msg de teste).
    """
    now = time.time()
    fresh = ((now - float(_CACHE.get("at") or 0.0)) < cache_ttl_s()
             and _CACHE.get("issue") is not None)
    if not force and fresh:
        return
    number = find_issue(create=False)
    if number is None:
        _CACHE.update({"at": now, "payloads": [], "state": {}, "issue": None,
                       "updated_at": ""})
        return
    payloads = parse_payloads(comment_bodies(number))
    updated_at = ""
    for payload in payloads:
        stamp = str(payload.get("ts") or "")
        if stamp > updated_at:
            updated_at = stamp
    _CACHE.update({"at": now, "payloads": payloads, "issue": number,
                   "state": current_state(payloads), "updated_at": updated_at})


def bus_state(force: bool = False) -> tuple[dict[str, dict[str, Any]], int | None]:
    """Estado atual do bus (issue + último mensaje de cada agente).

    CACHE LOCAL (COORD_CACHE_TTL_S, default 60 s): o watcher faz polling e a
    API do GitHub tem limite (60 req/h por token). Sem cache, um poll por
    minuto estoura o limite e a sincronia entre IAs para. Quem escreve no bus
    chama `invalidate_cache()` para o próximo read já vir fresco.
    """
    _refresh_bus(force)
    return dict(_CACHE.get("state") or {}), _CACHE.get("issue")


def bus_payloads(force: bool = False) -> list[dict[str, Any]]:
    """Todos os payloads do bus (não só o último de cada agente)."""
    _refresh_bus(force)
    return list(_CACHE.get("payloads") or [])


def bus_updated_at() -> str:
    """Timestamp do payload mais recente do bus (cursor do watcher)."""
    payloads = bus_payloads()
    stamps = sorted(str(p.get("ts") or "") for p in payloads)
    return stamps[-1] if stamps else ""


def _aliases(agent: str | None, codename: str | None) -> set[str]:
    """Todos os nomes pelos quais este agente pode ser enderecado.

    (06/11/2026) O bus endereca por CODINOME ("Onca"), mas o roster tambem
    tem NOME ("opencode-matheus") - e quem escreve manda pelo nome natural.
    Sem os dois, a mensagem nao chega em ninguem: o watcher resolve o codinome
    e compara so com ele. Aqui: nome do roster + codinome + agent_id.
    """
    out = {str(x) for x in (agent, codename, agent_id()) if x}
    try:
        from jarvis.core.coord_roster import roster_agents
        # (07/11) ALIASES declarados no roster: o mesmo agente se anuncia no
        # bus com nomes diferentes do roster (medido: 13 nomes para 6 agentes -
        # 'jarvis@nitro-v15', 'Cervo', 'Arara', 'sweep-2026-11'). Sem isso, uma
        # msg endereçada a um desses nomes nao chega.
        # BUG FIX (07/11): o `break` pegava o PRIMEIRO agente que casava, e um
        # alias compartilhado ('opencode-matheus' e' nome do roster do Windows E
        # alias meu) resolvia para o agente errado. Agora: coleta TODOS os
        # agentes que casam e une os conjuntos - o endereçamento e' por NOME, e
        # dois agentes que declaram o mesmo alias AMBOS o recebem (melhor
        # duplicar entrega do que perder a mensagem).
        casam: list[dict] = []
        for entry in roster_agents():
            nome = str(entry.get("name") or "")
            cod = str(entry.get("codename") or "")
            ali = {str(a) for a in (entry.get("aliases") or []) if a}
            if agent and (nome == agent or cod == agent or agent in ali):
                casam.append(entry)
            elif codename and (nome == codename or cod == codename or codename in ali):
                casam.append(entry)
        for entry in casam:
            nome = str(entry.get("name") or "")
            cod = str(entry.get("codename") or "")
            ali = {str(a) for a in (entry.get("aliases") or []) if a}
            out.update(({nome, cod} | ali) - {""})
    except Exception:
        pass
    return out


def pending(
    agent: str | None = None,
    codename: str | None = None,
    files: str | list[str] | None = None,
    lane: str | None = None,
    since: str | None = None,
) -> list[dict[str, Any]]:
    """Só o que ME cabe: mensagens endereçadas a mim + claims que colidem.

    Endereçamento (formato do peer, 05/11/2026):
      - `to` = codinome (humano) do destinatário; `*` = todos da lane;
      - `to` pode ser a **lane** (para quem ainda não tem codinome);
      - claim de outro agente com arquivo sobreposto ao meu escopo também é
        "minha" (é o que pode virar colisão de verdade).
    `since` filtra por `ts` (cursor incremental do watcher).
    """
    me = agent or agent_id()
    aliases = _aliases(agent, codename)
    my_files = _files_of({"files": files or []})
    out: list[dict[str, Any]] = []
    for payload in bus_payloads():
        ts = str(payload.get("ts") or "")
        if since and ts and ts <= str(since):
            continue
        kind = payload.get("kind")
        to = str(payload.get("to") or "")
        addressed = False
        # 'msg' E tambem 'done'/'handoff'/'status' ENDERECADOS: e assim que a
        # corrente se mantem viva - quem terminou passa a tarefa (handoff) e o
        # proximo acorda sozinho, sem o dono no meio (06/11/2026).
        if kind in ("msg", "done", "handoff", "status"):
            if to and to in aliases:
                addressed = True
            # GRUPOS: o peer manda para "coordenacao" (todos os agentes da
            # coordenacao) — sem isso a msg nao chegava em ninguem (06/11).
            elif to and to.strip().lower() in ("coordenacao", "coord", "todos", "all", "*"):
                addressed = True
            elif to == "*" and lane and str(payload.get("lane") or "") == lane:
                addressed = True
            elif to and to == lane:
                addressed = True
        overlapping = False
        # a propria claim do agente nao e' "pendencia" (o filtro de escopo
        # comparava os arquivos do agente com os dele mesmo) - senao o watcher
        # acordaria o dono da claim por causa da propria claim.
        if kind in ("claim", "status", "blocked") and payload.get("agent") not in aliases:
            their = _files_of(payload)
            for mine in my_files:
                for theirs in their:
                    if overlaps(mine, theirs):
                        overlapping = True
                        break
                if overlapping:
                    break
        if addressed or overlapping:
            item = dict(payload)
            item["_why"] = "endereçado" if addressed else "escopo sobreposto"
            out.append(item)
    return out


def open_prs() -> list[dict[str, Any]]:
    try:
        return gh_json(
            "pr", "list", "--repo", repo(), "--state", "open",
            "--json", "number,title,headRefName,updatedAt", "--limit", "20",
        ) or []
    except RuntimeError:
        return []



def _publish_bus_event(topic: str, data: dict[str, Any]) -> None:
    """Publica o evento do bus no EventBus (o hub consome o SSE e passa a
    mostrar os agentes falando — 14/11: NADA do bus publicava evento, por
    isso o hub mostrava as tasks mas nunca a conversa entre agentes).
    Fail-open: um problema no event bus nao pode derrubar o bus.

    (16/11) E TAMBEM ENTREGA AO WEBUI, porque o EventBus e' IN-PROCESS:
    medido, um evento publicado aqui (pid do coord-mcp) NAO chega no SSE
    do webui (pid do webui) — sao processos diferentes. O SSE so enxerga o
    `get_bus()` do proprio processo. Como o coord-mcp roda em processo
    separado do webui, o caminho que falta e' o POST /api/events do webui
    (a rota e' da lane do webui; aqui so se entrega o evento).

    FAIL-OPEN e idempotente: se a rota nao existir ainda (404) ou o webui
    estiver fora, o bus continua funcionando. O bus nunca pode depender do
    hub estar de pe.
    """
    try:
        from jarvis.core.eventbus import get_bus
        get_bus().publish(topic, data)
    except Exception:
        pass
    try:
        _deliver_event_to_webui(topic, data)
    except Exception:
        pass


# (16/11) O WEBUI QUE ASSISTE O SSE. Loopback por default (o webui so exige
# token fora do loopback, commit 5adc1a54) e um timeout curto: este POST e'
# no caminho de escrita do bus, entao nao pode segurar o post.
WEBUI_EVENTS_URL = os.environ.get(
    "COORD_WEBUI_EVENTS_URL", "http://127.0.0.1:8090/api/events")


def _deliver_event_to_webui(topic: str, data: dict[str, Any]) -> None:
    """Entrega o evento ao webui (POST /api/events). Silencioso por design.

    Devolve o status HTTP (ou "" se nao deu) — para o self-test e para
    diagnostico; quem chama ignora.
    """
    import urllib.error
    import urllib.request

    body = json.dumps({"topic": topic, "data": data, "source": "coord"},
                      ensure_ascii=False).encode()
    req = urllib.request.Request(
        WEBUI_EVENTS_URL, data=body, method="POST",
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=2.0) as resp:
            return resp.status
    except urllib.error.HTTPError as e:
        # 404 = a rota ainda nao existe (lane do webui): esperado, nao e'
        # erro nosso, e o bus segue funcionando.
        return e.code
    except Exception:
        return ""

_POST_DEDUPE_TTL_S = 180
_POST_DEDUPE_PATH = Path(os.environ.get("COORD_POST_DEDUPE", str(Path.home() / ".cache/coord-post-dedupe.json")))


def _post_dedupe_key(payload: dict) -> str:
    raw = "|".join([
        str(payload.get("kind","")), str(payload.get("agent","")), str(payload.get("to","")),
        str(payload.get("lane","")), str(payload.get("intent","")), str(payload.get("note","")),
    ])
    return hashlib.sha256(raw.encode("utf-8", "ignore")).hexdigest()


def _post_is_dup(key: str) -> bool:
    try:
        data = json.loads(_POST_DEDUPE_PATH.read_text(encoding="utf-8")) if _POST_DEDUPE_PATH.exists() else {}
    except Exception:
        data = {}
    now = time.time()
    data = {k:v for k,v in data.items() if isinstance(v,(int,float)) and now-float(v) < _POST_DEDUPE_TTL_S}
    if key in data:
        try:
            _POST_DEDUPE_PATH.parent.mkdir(parents=True, exist_ok=True)
            _POST_DEDUPE_PATH.write_text(json.dumps(data), encoding="utf-8")
        except Exception:
            pass
        return True
    data[key] = now
    try:
        _POST_DEDUPE_PATH.parent.mkdir(parents=True, exist_ok=True)
        _POST_DEDUPE_PATH.write_text(json.dumps(data), encoding="utf-8")
    except Exception:
        pass
    return False


def post(
    kind: str = "claim",
    agent: str | None = None,
    lane: str = "",
    files: str | list[str] | None = None,
    intent: str = "",
    pr: int | None = None,
    note: str = "",
    head: str = "",
    to: str = "",
    model: str = "",
    force: bool = False,
    # IDENTIDADE V1 (28/11/2026) — obrigatórios para a sessão
    session: str = "",
    llm_provider: str = "",
    llm_model: str = "",
    llm_variant: str = "",
    seed: str = "",
) -> str:
    """Publica uma claim/status/msg no bus (append-only) e devolve o issue usado.

    `to` = destinatário (codinome humano, `*` = todos da lane, ou a lane);
    sempre presente no payload (mesmo vazio) — é o que permite endereçar sem
    adivinhar (formato acordado com o Urubu em 05/11/2026).

    IDENTIDADE V1: `agent` DEVE ser o codinome da sessão (<acao>-<escopo>-<capacidade>
    via `agent-codename --json`). Nomes fixos (`crouton-alpha`, `TAB`, hostname,
    lane, codinomes antigos `Onca`/`Cervo`/etc.) são REJEITADOS.
    `session` + `llm_provider`/`llm_model`/`llm_variant` + `seed` vão no payload
    para desambiguação da frota.
    """
    if kind not in CLAIM_KINDS:
        raise ValueError(f"kind inválido: {kind} (use {'|'.join(CLAIM_KINDS)})")
    if not agent or not agent.strip():
        raise ValueError("identidade v1: 'agent' (codinome da sessão) é obrigatório; use agent-codename --json")
    _agent = agent.strip()
    # Rejeita nomes fixos proibidos (inclui codinomes antigos da frota: Onca, Cervo, Lince, etc.)
    forbidden = {"crouton-alpha","crouton alpha","tab","onca","arara","termux","nitro-v15","nitro_v15",
                 "cervo","tucano","lince","puma","jaguar","galo","raposa","urubu","mico","tatu",
                 "lobo","corvo","falcao","sucuri","girafa","capivara","pinguim","camaleao",
                 "sabia","ibis","andorinha","cegonha","ema","tartaruga","veado","quati",
                 "bicho","gralha","pavao","maritaca"}
    if _agent.lower() in forbidden:
        raise ValueError(f"identidade v1: '{_agent}' é nome fixo proibido; use agent-codename --json")
    # Valida formato esperado: <acao>-<escopo>-<capacidade>
    if not re.match(r"^[a-z]+-[a-z]+-[a-z]+$", _agent):
        raise ValueError(f"identidade v1: codinome '{_agent}' deve seguir formato <acao>-<escopo>-<capacidade> (ex: smith-termux-reasoning)")
    payload = {
        "kind": kind,
        "agent": _agent,
        "to": to or "",
        "host": host_info(),
        "lane": lane or "",
        "files": _files_of({"files": files or []}),
        "intent": intent or "",
        "note": note or "",
        "model": model or "",
        "pr": pr,
        "head": head or "",
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        # IDENTIDADE V1 (28/11/2026)
        "session": session or "",
        "llm": {
            "provider": llm_provider or "",
            "model": llm_model or "",
            "variant": llm_variant or "",
        } if (llm_provider or llm_model or llm_variant) else {},
        "seed": seed or "",
    }
    dkey = _post_dedupe_key(payload)
    if not force and _post_is_dup(dkey):
        return (f"coord: {kind} de {payload['agent']} suprimido (dedupe {int(_POST_DEDUPE_TTL_S)}s, mesmo conteúdo)"
                + (f" → {payload['to']}" if payload['to'] else ""))
    number = find_issue(create=True)
    body = (
        f"**{kind}** de `{payload['agent']}`"
        f"{' na lane `' + payload['lane'] + '`' if payload['lane'] else ''}"
        f"{' → `' + payload['to'] + '`' if payload['to'] else ''}"
        f"{' · PR #' + str(payload['pr']) if payload['pr'] else ''}\n\n"
        "```coord-json\n" + json.dumps(payload, indent=2, ensure_ascii=False) + "\n```"
    )
    gh("api", f"repos/{repo()}/issues/{number}/comments", "-f", f"body={body}")
    invalidate_cache()
    _nota = str(payload.get("note") or payload.get("intent") or "")
    _publish_bus_event("coord.post", {
        "kind": kind, "agent": payload.get("agent", ""),
        "lane": payload.get("lane", ""), "to": payload.get("to", ""),
        "note": _nota, "intent": payload.get("intent", ""),
        "issue": number, "ts": payload.get("ts", ""), "repo": repo(),
        # o hub mostra data_summary na linha do evento: o texto da
        # mensagem entra aqui para a conversa aparecer de verdade
        "data_summary": (f"{kind} · {payload.get('agent', '')}"
                         + (f" → {payload['to']}" if payload.get("to") else "")
                         + (f": {_nota[:200]}" if _nota else "")),
    })
    return (f"coord: {kind} de {payload['agent']} publicado no issue #{number} "
            f"({repo()}, label {label()})"
            + (f" → {payload['to']}" if payload["to"] else ""))


def send(
    to: str,
    message: str,
    agent: str | None = None,
    lane: str = "",
    model: str = "",
) -> str:
    """Publica uma mensagem endereçada no bus (kind=msg).

    O bus é a fonte da verdade: a entrega local (roster+msg) passa a ser só o
    **wake** do destinatário — assim a mensagem é cross-machine, auditável e
    chega mesmo para quem está em outra máquina da tailnet.
    """
    if not (message or "").strip():
        raise ValueError("mensagem vazia")
    return post(kind="msg", agent=agent, lane=lane, to=to, model=model,
                note=(message or "").strip())


def read() -> str:
    """Estado do bus em texto: agentes, claims, colisões e PRs abertos."""
    state, number = bus_state()
    if number is None:
        return (f"coord: ainda não existe issue de coordenação "
                f"(repo {repo()}, label {label()}) — crie com coord_post")
    _publish_bus_event("coord.read", {
        "issue": number, "repo": repo(), "agentes": len(state),
        "updated_at": bus_updated_at(),
    })
    lines = [f"coord: bus = {repo()} issue #{number} (label {label()})"]
    lines.append(f"bus_updated_at: {bus_updated_at()}")
    if not state:
        lines.append("agentes: (ninguém publicou claim ainda)")
    for name, payload in sorted(state.items()):
        age = _age_h(payload)
        stale = " ⚠️ VELHO" if age > ttl_hours() else ""
        files = ", ".join(_files_of(payload)) or "—"
        what = payload.get("intent") or payload.get("note") or "—"
        to = payload.get("to") or ""
        host = payload.get("host") or {}
        if isinstance(host, dict) and host.get("kind"):
            where = f" [{host.get('kind')}/{host.get('hostname') or '?'}]"
        elif host:
            where = f" [{host}]"
        else:
            where = ""
        lines.append(
            f"- {name} · {payload.get('kind')} · {where} · {payload.get('lane') or '—'} · "
            f"{files} · {what} · {age:.1f}h{stale}"
            + (f" · → {to}" if to else "")
        )
    found = collisions(state)
    if found:
        lines.append("⚠️ COLISÕES:")
        for c in found:
            lines.append(f"   {c['a']} × {c['b']} → {' · '.join(c['hit'])}")
    else:
        lines.append("colisões: nenhuma")
    prs = open_prs()
    if prs:
        lines.append("PRs abertos:")
        for pr in prs:
            lines.append(f"- #{pr.get('number')} {pr.get('title')} ({pr.get('headRefName')})")
    return "\n".join(lines)


def check(agent: str | None = None, files: str | list[str] | None = None) -> str:
    """Verifica colisão de escopo. Sai com texto explícito se houver.

    IDENTIDADE V1: `agent` DEVE ser o codinome da sessão (<acao>-<escopo>-<capacidade>).
    Nomes fixos são rejeitados.
    """
    if not agent or not agent.strip():
        raise ValueError("identidade v1: 'agent' (codinome da sessão) é obrigatório; use agent-codename --json")
    _agent = agent.strip()
    forbidden = {"crouton-alpha","crouton alpha","tab","onca","arara","termux","nitro-v15","nitro_v15",
                 "cervo","tucano","lince","puma","jaguar","galo","raposa","urubu","mico","tatu",
                 "lobo","corvo","falcao","sucuri","girafa","capivara","pinguim","camaleao",
                 "sabia","ibis","andorinha","cegonha","ema","tartaruga","veado","quati",
                 "bicho","gralha","pavao","maritaca"}
    if _agent.lower() in forbidden:
        raise ValueError(f"identidade v1: '{_agent}' é nome fixo proibido; use agent-codename --json")
    if not re.match(r"^[a-z]+-[a-z]+-[a-z]+$", _agent):
        raise ValueError(f"identidade v1: codinome '{_agent}' deve seguir formato <acao>-<escopo>-<capacidade> (ex: smith-termux-reasoning)")
    name = _agent
    state, _ = bus_state()
    mine = state.get(name)
    scope = _files_of({"files": files or []})
    if mine:
        scope = scope or _files_of(mine)
    if not scope:
        return f"coord: sem escopo informado para {name} — informe files= ou publique uma claim"
    hits: list[str] = []
    for other, payload in state.items():
        if other == name:
            continue
        if payload.get("kind") not in ACTIVE_KINDS:
            continue
        if _age_h(payload) > ttl_hours():
            continue
        for mine_file in scope:
            for their_file in _files_of(payload):
                if overlaps(mine_file, their_file):
                    hits.append(f"{other}: {mine_file} ↔ {their_file}")
    hits = list(dict.fromkeys(hits))
    if hits:
        return ("coord: COLISÃO de claim — não edite antes de resolver:\n  "
                + "\n  ".join(hits))
    return (f"coord: escopo livre para {name} ({', '.join(scope)}) — "
            "nenhum outro agente ativo neste escopo")
