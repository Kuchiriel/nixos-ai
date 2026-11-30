#!/usr/bin/env python3
"""yt-insights.py — coleta transcrições de vídeos do YouTube para o RAG offline do celular.

POR QUE (16/11, medido no nitro-v15): o dono consume IA/tech no YouTube (Codacus,
The Next New Thing, Kai, Caspersight e companhia) e a casa JA TINHA a peça que faz o
download — `scripts/fetch-video-transcript.py`, que resolve o 429 do yt-dlp baixando a
legenda direto no endpoint `timedtext`. Faltava a peça que DECIDE o que baixar: quais
canais, quais vídeos, e o registro do que já foi processado. Sem isso cada rodada
re-baixa o mesmo vídeo e o celular ingere transcrição solta, sem canal, sem data, sem
licença — e o `offline-build` do celular não consegue indexá-la direito.

O QUE FAZ (nenhum passo pede chave de API — RSS e timedtext são públicos):
  1. Lê `scripts/yt-channels.json` (a lista curada de canais que o dono segue).
  2. Por canal, busca o feed RSS público
     `https://www.youtube.com/feeds/videos.xml?channel_id=<ID>` (~15 vídeos recentes)
     e filtra por `--days` (publicados nos últimos N dias).
  3. Por vídeo NOVO (ausente do estado), chama `fetch-video-transcript.py`
     (`--langs pt,en --digest --timeout N`) e escreve o `.md` curado em
     `~/Books/videos/<id>/<id>.md`, com frontmatter `title:`/`license:` — o formato
     que o `~/bin/offline-build` do celular lê (title, license, body).
  4. Mantém o estado em `~/.local/state/jarvis/yt-insights.json` para não reprocessar.
     Vídeo com FALHA fica no estado só como tentativa: o próximo lote tenta de novo
     (429 é transitório; travar o lote por causa de um vídeo quebrado é pior).

MARKERS: as seções `## Tópicos`, `## Perguntas em aberto` e `## Digest (preenchido pelo
LLM)` saem com `<!-- DIGEST-PENDENTE -->` — o digest é escrito depois por um LLM, não
por este script (aqui não há rede de LLM nem chave).

USO
    python3 scripts/yt-insights.py --days 14 --limit 5
    python3 scripts/yt-insights.py --channels UCsRvxZErBo0ByyWUX_aVuvg --limit 1
    python3 scripts/yt-insights.py --dry-run --json

SAÍDA
    ~/Books/videos/<id>/<id>.md            .md curado (frontmatter + transcrição com [mm:ss])
    ~/Books/videos/<id>/<id>.segs.json     segmentos com timestamp (do fetch-video-transcript)
    ~/.local/state/jarvis/yt-insights.json  estado (o que já foi processado)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import UTC, datetime, timedelta
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_CHANNELS_FILE = SCRIPT_DIR / "yt-channels.json"
FETCHER = SCRIPT_DIR / "fetch-video-transcript.py"
DEFAULT_OUT_DIR = Path.home() / "Books/videos"
STATE_DIR = Path(os.environ.get("JARVIS_STATE_DIR", str(Path.home() / ".local/state/jarvis")))
DEFAULT_STATE = STATE_DIR / "yt-insights.json"

RSS_URL = "https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0 Safari/537.36"
ATOM = "{http://www.w3.org/2005/Atom}"
YT = "{http://www.youtube.com/xml/schemas/2015}"

BLOCK_SECONDS = 30.0  # bloco de transcrição por ~30s
DIGEST_MARK = "<!-- DIGEST-PENDENTE -->"

# O yt-dlp do dono vive no profile do home-manager; o PATH de um shell nao
# interativo NAO o inclui, e `fetch-video-transcript.py` chama "yt-dlp" do PATH.
YTDLP_FALLBACK = Path("/etc/profiles/per-user/nixos/bin/yt-dlp")


# --------------------------------------------------------------------------
# log (stderr: stdout fica limpo para o --json)
# --------------------------------------------------------------------------
def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


# --------------------------------------------------------------------------
# sanitizacao (nenhum segredo e nenhum caminho da casa entra no corpus)
# --------------------------------------------------------------------------
SECRET_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"), "[chave privada removida]"),
    (re.compile(r"\b(?:sk|pk|rk)-[A-Za-z0-9_\-]{20,}"), "[chave removida]"),
    (re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr|github_pat)_[A-Za-z0-9_]{20,}"), "[token removido]"),
    (re.compile(r"\bxox[abprs]-[A-Za-z0-9\-]{10,}"), "[token removido]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[chave removida]"),
    (re.compile(r"\bAIza[0-9A-Za-z_\-]{30,}"), "[chave removida]"),
    (re.compile(r"(?i)\b(?:api[_-]?key|apikey|secret[_-]?key|client[_-]?secret|password|passwd|private[_-]?key|access[_-]?token)\b\s*[:=]\s*\S+"), "[segredo removido]"),
    (re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._\-]{20,}"), "[token removido]"),
    (re.compile(r"\b[A-Za-z0-9+/]{80,}={0,2}\b"), "[blob removido]"),
]

# caminhos absolutos da casa (o resto do video nao muda de valor no RAG)
PATH_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"/(?:home|data/data/com\.termux/files/home|srv|mnt|media|var/folders)/[^\s)\"'`,;]*"), "<caminho local removido>"),
]

EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")


def sanitize(text: str) -> str:
    """Tira segredo, e-mail e caminho local do texto que vai para o corpus."""
    if not text:
        return ""
    for pat, repl in SECRET_PATTERNS:
        text = pat.sub(repl, text)
    for pat, repl in PATH_PATTERNS:
        text = pat.sub(repl, text)
    text = EMAIL_RE.sub("<email removido>", text)
    return text


def yaml_quote(value: str) -> str:
    """Valor seguro para o frontmatter YAML (aspas + escape)."""
    return '"' + str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ") + '"'


# --------------------------------------------------------------------------
# RSS
# --------------------------------------------------------------------------
def http_get(url: str, timeout: int) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # https fixo (RSS publico do YouTube)
        return resp.read()


def parse_rss(payload: bytes) -> list[dict[str, str]]:
    """RSS do YouTube (Atom) -> lista de {id, title, published, link}."""
    out: list[dict[str, str]] = []
    root = ET.fromstring(payload)
    for entry in root.findall(f"{ATOM}entry"):
        vid = entry.findtext(f"{YT}videoId") or ""
        title = (entry.findtext(f"{ATOM}title") or "").strip()
        published = (entry.findtext(f"{ATOM}published") or "").strip()
        link = ""
        for le in entry.findall(f"{ATOM}link"):
            if le.get("rel") == "alternate":
                link = le.get("href") or ""
                break
        if vid:
            out.append({"id": vid, "title": title, "published": published, "link": link or f"https://www.youtube.com/watch?v={vid}"})
    return out


def parse_date(text: str) -> datetime | None:
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        pass
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", text)
    if m:
        return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), tzinfo=UTC)
    return None


def fetch_feed(channel_id: str, timeout: int) -> list[dict[str, str]]:
    """Busca o feed do canal. RSS é público: sem chave, sem cookie."""
    try:
        payload = http_get(RSS_URL.format(channel_id=channel_id), timeout=timeout)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        log(f"  RSS FALHOU ({channel_id}): {exc}")
        return []
    try:
        return parse_rss(payload)
    except ET.ParseError as exc:
        log(f"  RSS INVALIDO ({channel_id}): {exc}")
        return []


# --------------------------------------------------------------------------
# estado
# --------------------------------------------------------------------------
def load_state(path: Path) -> dict[str, dict]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    videos = data.get("videos")
    return videos if isinstance(videos, dict) else {}


def save_state(path: Path, state: dict[str, dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "updated_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "videos": state,
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")


# --------------------------------------------------------------------------
# transcricao -> blocos com [mm:ss]
# --------------------------------------------------------------------------
def fmt_ts(seconds: float) -> str:
    seconds = max(0.0, float(seconds))
    return f"{int(seconds // 60):02d}:{int(seconds % 60):02d}"


def norm_date(text: object) -> str:
    """O upload_date do yt-dlp vem em YYYYMMDD; a casa usa YYYY-MM-DD."""
    s = str(text or "").strip()
    if re.fullmatch(r"\d{8}", s):
        return f"{s[0:4]}-{s[4:6]}-{s[6:8]}"
    return s or "?"


def fmt_duration(seconds: int | float | None) -> str:
    if not seconds:
        return "?"
    seconds = int(seconds)
    return f"{seconds // 60}:{seconds % 60:02d}"


def blocks_from_segs(segs: list[dict], step: float = BLOCK_SECONDS) -> list[tuple[float, str]]:
    """Agrupa os segmentos em blocos de ~step segundos (timestamp real do video)."""
    blocks: list[tuple[float, str]] = []
    cur: list[dict] = []
    start = 0.0
    for seg in segs:
        t = float(seg.get("t", 0.0))
        text = str(seg.get("text", "")).strip()
        if not text:
            continue
        if not cur:
            cur, start = [seg], t
            continue
        if t - start >= step:
            blocks.append((start, " ".join(str(s.get("text", "")).strip() for s in cur)))
            cur, start = [seg], t
        else:
            cur.append(seg)
    if cur:
        blocks.append((start, " ".join(str(s.get("text", "")).strip() for s in cur)))
    return blocks


def blocks_from_lines(text: str, per_block: int = 8) -> list[tuple[float, str]]:
    """Sem .segs.json: marca por linhas (nao inventa horario)."""
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    if not lines:
        return []
    out: list[tuple[float, str]] = []
    for i in range(0, len(lines), per_block):
        out.append((float(i), " ".join(lines[i : i + per_block])))
    return out


def render_transcript(video_dir: Path, vid: str) -> tuple[list[tuple[float, str]], str, bool]:
    """(blocos, idioma, tem_timestamp) — prefer .segs.json; cai no .txt."""
    segs_path = video_dir / f"{vid}.segs.json"
    if segs_path.is_file():
        try:
            segs = json.loads(segs_path.read_text(encoding="utf-8"))
            if isinstance(segs, list) and segs:
                blocks = blocks_from_segs(segs)
                if blocks:
                    return blocks, "", True
        except (OSError, json.JSONDecodeError):
            pass
    txt_path = video_dir / f"{vid}.txt"
    if txt_path.is_file():
        return blocks_from_lines(txt_path.read_text(encoding="utf-8", errors="replace")), "", False
    return [], "", False


# --------------------------------------------------------------------------
# metadados
# --------------------------------------------------------------------------
def read_meta(video_dir: Path, vid: str) -> dict:
    """meta.json (formato da casa) ou o .info.json cru do yt-dlp."""
    house = video_dir / "meta.json"
    if house.is_file():
        try:
            return json.loads(house.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            pass
    raw = video_dir / f"{vid}.info.json"
    if raw.is_file():
        try:
            data = json.loads(raw.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        return {
            "title": data.get("title"),
            "channel": data.get("channel") or data.get("uploader"),
            "uploader": data.get("uploader"),
            "upload_date": data.get("upload_date"),
            "duration": data.get("duration"),
            "language": data.get("language"),
            "source": data.get("webpage_url"),
        }
    return {}


def build_md(vid: str, meta: dict, blocks: list[tuple[float, str]], has_ts: bool, lang: str) -> str:
    """Monta o .md curado (frontmatter no formato que o offline-build do celular le)."""
    title = str(meta.get("title") or vid)
    channel = str(meta.get("channel") or meta.get("uploader") or "?")
    upload_date = norm_date(meta.get("upload_date"))
    duration = meta.get("duration")
    url = f"https://www.youtube.com/watch?v={vid}"
    lang_label = lang or str(meta.get("language") or "?")

    head = [
        "---",
        f"title: {yaml_quote(title)}",
        "license: youtube-standard",
        f"author: {yaml_quote(channel)}",
        f"source: {yaml_quote(url)}",
        f"video_id: {yaml_quote(vid)}",
        f"published: {yaml_quote(upload_date)}",
        f"duration_s: {duration if duration else 0}",
        f"transcript_language: {yaml_quote(lang_label)}",
        f"fetched_at: {yaml_quote(datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%SZ'))}",
        "---",
        "",
        f"# {title}",
        "",
        f"- **Canal:** {channel} · **Data:** {upload_date} · **Duração:** {fmt_duration(duration)} "
        f"· **URL:** {url} · **ID:** {vid}",
        "- **Licença:** youtube-standard — conteúdo do autor (YouTube Standard License); não redistribuir.",
        f"- **Idioma da transcrição:** {lang_label} (original do vídeo, sem tradução).",
        "",
        "## Transcrição",
        "",
    ]
    if not blocks:
        head.append("<!-- sem transcrição disponível -->")
    elif has_ts:
        for t, text in blocks:
            head.append(f"[{fmt_ts(t)}] {sanitize(text)}")
            head.append("")
    else:
        for t, text in blocks:
            head.append(f"[linha {int(t) + 1}] {sanitize(text)}")
            head.append("")
    head += [
        "## Tópicos",
        "",
        DIGEST_MARK,
        "",
        "## Perguntas em aberto",
        "",
        DIGEST_MARK,
        "",
        "## Digest (preenchido pelo LLM)",
        "",
        DIGEST_MARK,
        "",
    ]
    return "\n".join(head)


# --------------------------------------------------------------------------
# download (delega no fetch-video-transcript.py, que ja resolve o 429)
# --------------------------------------------------------------------------
def ytdlp_env() -> dict[str, str]:
    env = os.environ.copy()
    ytdlp = shutil.which("yt-dlp")
    if not ytdlp and YTDLP_FALLBACK.is_file():
        ytdlp = str(YTDLP_FALLBACK)
    if ytdlp:
        env["PATH"] = str(Path(ytdlp).parent) + os.pathsep + env.get("PATH", "")
    return env


def fetch_transcript(vid: str, out_dir: Path, langs: str, timeout: int) -> tuple[bool, str]:
    """Chama o fetcher da casa. (ok, mensagem) — nunca levanta excecao pra fora."""
    if not FETCHER.is_file():
        return False, f"fetcher ausente: {FETCHER}"
    cmd = [
        sys.executable, str(FETCHER), vid,
        "--langs", langs,
        "--out-dir", str(out_dir),
        "--timeout", str(timeout),
        "--digest",
    ]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout * 5 + 120,
            env=ytdlp_env(),
        )
    except subprocess.TimeoutExpired:
        return False, f"timeout do fetcher ({timeout * 5 + 120}s)"
    except OSError as exc:
        return False, f"exec falhou: {exc}"
    tail = ""
    if proc.returncode != 0:
        tail = ((proc.stderr or proc.stdout or "").strip().splitlines() or [""])[-1]
        return False, f"fetcher rc={proc.returncode}: {tail[:200]}"
    return True, "ok"


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="yt-insights.py",
        description="Coleta transcricoes de videos do YouTube (RSS publico) para o RAG offline.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "exemplos:\n"
            "  yt-insights.py --days 14 --limit 5\n"
            "  yt-insights.py --channels UCsRvxZErBo0ByyWUX_aVuvg --limit 1\n"
            "  yt-insights.py --dry-run --json\n"
        ),
    )
    ap.add_argument("--channels-file", default=str(DEFAULT_CHANNELS_FILE), help="lista de canais (default: scripts/yt-channels.json)")
    ap.add_argument("--days", type=int, default=14, help="so videos publicados nos ultimos N dias (0 = sem filtro)")
    ap.add_argument("--channels", default="", help="filtra por ID de canal, separado por virgula")
    ap.add_argument("--limit", type=int, default=5, help="maximo de videos por canal (0 = sem limite)")
    ap.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR), help="raiz das transcricoes (default: ~/Books/videos)")
    ap.add_argument("--langs", default="pt,en", help="faixas pedidas ao fetcher (default: pt,en)")
    ap.add_argument("--timeout", type=int, default=300, help="timeout de rede por chamada (default: 300s = 5min; fetcher subprocess timeout = timeout*4+60 = 21min para videos longos)")
    ap.add_argument("--max-duration", type=int, default=0, help="teto global de duracao do video em segundos (0 = sem limite; videos acima sao pulados APOS download de metadados)")
    ap.add_argument("--state", default=str(DEFAULT_STATE), help="arquivo de estado (default: ~/.local/state/jarvis/yt-insights.json)")
    ap.add_argument("--force", action="store_true", help="reprocessa ate o que ja esta no estado")
    ap.add_argument("--dry-run", action="store_true", help="lista o que seria processado, sem baixar nada")
    ap.add_argument("--json", action="store_true", help="saida resumida em JSON (stdout)")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    channels_file = Path(args.channels_file).expanduser()
    if not channels_file.is_file():
        log(f"ERRO: lista de canais ausente: {channels_file}")
        return 2
    try:
        raw = json.loads(channels_file.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        log(f"ERRO: lista de canais invalida ({exc})")
        return 2
    channels = raw.get("channels") or []
    if args.channels:
        wanted = {c.strip() for c in args.channels.split(",") if c.strip()}
        channels = [c for c in channels if c.get("id") in wanted]
        if not channels:
            log(f"ERRO: nenhum canal casa com --channels {args.channels}")
            return 2

    out_dir = Path(args.out_dir).expanduser()
    state_path = Path(args.state).expanduser()
    state = load_state(state_path)
    cutoff = (datetime.now(UTC) - timedelta(days=args.days)) if args.days > 0 else None

    summary: dict[str, object] = {
        "channels": len(channels),
        "days": args.days,
        "limit": args.limit,
        "dry_run": bool(args.dry_run),
        "processed": [],
        "skipped": [],
        "failed": [],
    }
    ok_count = 0

    for ch in channels:
        cid = str(ch.get("id") or "")
        cname = str(ch.get("name") or cid)
        if not cid:
            continue
        log(f"== {cname} ({cid})")
        entries = fetch_feed(cid, timeout=max(15, min(args.timeout, 45)))
        if not entries:
            summary["failed"].append({"channel": cname, "id": cid, "error": "rss vazio ou falhou"})  # type: ignore[union-attr]
            continue

        min_dur = int(ch.get("min_duration_s") or 0)
        taken = 0
        for entry in entries:
            if args.limit and taken >= args.limit:
                break
            vid = entry["id"]
            published = parse_date(entry.get("published", ""))
            if cutoff and published and published < cutoff:
                continue
            prev = state.get(vid) or {}
            if prev.get("status") == "ok" and not args.force:
                summary["skipped"].append({"id": vid, "title": entry.get("title", ""), "reason": "ja processado"})  # type: ignore[union-attr]
                continue
            taken += 1

            if args.dry_run:
                log(f"  [dry-run] {vid} {entry.get('title', '')[:70]}")
                summary["processed"].append({"id": vid, "title": entry.get("title", ""), "status": "dry-run"})  # type: ignore[union-attr]
                continue

            log(f"  baixando {vid} {entry.get('title', '')[:60]}")
            ok, msg = fetch_transcript(vid, out_dir, args.langs, args.timeout)
            if not ok:
                log(f"    FALHOU: {msg}")
                state[vid] = {
                    "status": "failed",
                    "channel": cname,
                    "channel_id": cid,
                    "title": entry.get("title", ""),
                    "attempts": int(prev.get("attempts") or 0) + 1,
                    "error": msg[:200],
                    "ts": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
                }
                summary["failed"].append({"id": vid, "title": entry.get("title", ""), "error": msg[:200]})  # type: ignore[union-attr]
                continue

            video_dir = out_dir / vid
            blocks, _, has_ts = render_transcript(video_dir, vid)
            meta = read_meta(video_dir, vid)
            meta.setdefault("title", entry.get("title", ""))
            meta.setdefault("channel", cname)
            lang = str(meta.get("language") or "")

            # min_duration_s do canal: video curto (trailer/short) nao entra no corpus.
            # So da para saber a duracao DEPOIS do download (o RSS nao traz).
            duration = meta.get("duration")
            if min_dur and duration and int(duration) < min_dur:
                log(f"    curto demais ({duration}s < {min_dur}s): nao entra no corpus")
                state[vid] = {
                    "status": "skipped_short",
                    "channel": cname,
                    "channel_id": cid,
                    "title": str(meta.get("title") or entry.get("title", "")),
                    "duration": int(duration),
                    "ts": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
                }
                summary["skipped"].append({"id": vid, "title": str(meta.get("title") or ""), "reason": f"duracao {duration}s < {min_dur}s"})  # type: ignore[union-attr]
                continue

            # max_duration global: video longo demais (ex: 20min+) pula para nao travar o lote.
            # So da para saber a duracao DEPOIS do download (o RSS nao traz).
            max_dur = int(args.max_duration) if args.max_duration else 0
            if max_dur and duration and int(duration) > max_dur:
                log(f"    longo demais ({duration}s > {max_dur}s): pula (max-duration)")
                state[vid] = {
                    "status": "skipped_long",
                    "channel": cname,
                    "channel_id": cid,
                    "title": str(meta.get("title") or entry.get("title", "")),
                    "duration": int(duration),
                    "ts": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
                }
                summary["skipped"].append({"id": vid, "title": str(meta.get("title") or ""), "reason": f"duracao {duration}s > {max_dur}s"})  # type: ignore[union-attr]
                continue

            md_path = video_dir / f"{vid}.md"
            md_path.write_text(build_md(vid, meta, blocks, has_ts, lang), encoding="utf-8")

            state[vid] = {
                "status": "ok",
                "channel": cname,
                "channel_id": cid,
                "title": str(meta.get("title") or entry.get("title", "")),
                "md": str(md_path),
                "blocks": len(blocks),
                "timestamped": has_ts,
                "ts": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            }
            ok_count += 1
            log(f"    ok: {md_path} ({len(blocks)} blocos, ts={has_ts})")
            summary["processed"].append({"id": vid, "title": state[vid]["title"], "md": str(md_path), "status": "ok"})  # type: ignore[union-attr]
            save_state(state_path, state)

    if not args.dry_run:
        save_state(state_path, state)

    summary["ok"] = ok_count
    summary["failed_count"] = len(summary["failed"])  # type: ignore[arg-type]
    summary["processed_count"] = len(summary["processed"])  # type: ignore[arg-type]

    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=1))
    else:
        log(
            f"fim: {ok_count} processado(s), "
            f"{len(summary['skipped'])} ja processado(s), "  # type: ignore[arg-type]
            f"{len(summary['failed'])} falha(s)"  # type: ignore[arg-type]
        )
    if ok_count == 0 and summary["failed"]:  # type: ignore[operator]
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
