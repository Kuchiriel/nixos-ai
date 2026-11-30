#!/usr/bin/env bash
# yt-push-phone.sh — empurra as transcrições curadas dos vídeos do YouTube para o
# RAG offline do CELULAR (que é o alvo do corpus, não o PC).
#
# POR QUE (16/11, medido no nitro-v15): o `yt-insights.py` roda no PC (é lá que
# está o yt-dlp, o curl e o bandwidth), mas quem pergunta é o celular. O
# `~/bin/offline-build` do celular indexa `~/offline-corpus/*.md` num índice
# FTS5 (BM25, sem rede, sem embedding) e o `offline`/widget do aparelho
# consulta esse índice. Sem este push, os .md ficam no PC e o celular não
# sabe deles.
#
# ARMADILHA MEDIDA (16/11): o sshd do Termux NÃO tem subsistema sftp
# ("subsystem request failed on channel 0"), então o scp moderno falha com
# rc=255. O caminho é `scp -O` (protocolo SCP legado), que funciona.
#
# USO:
#   ./yt-push-phone.sh --dry-run
#   ./yt-push-phone.sh --limit 10
#   ./yt-push-phone.sh --no-reindex
#
# CONTRATO:
#   - Testa a conectividade antes (ssh ... 'echo ok'); se falhar, diz o motivo
#     e sai != 0 (nada de scp no escuro).
#   - Só empurra o .md curado (`<id>.md`, 11 chars do id do YouTube) — não os
#     `<id>.<lang>.md` nem os `.DIGEST.md` que o fetcher deixa do lado.
#   - Reindexa o FTS5 do celular no fim (--no-reindex para pular).
set -euo pipefail

PHONE="u0_a438@100.104.175.123"
PORT="8022"
# O "~" e expandido pelo shell REMOTO (o scp monta "scp -t <path>" do outro lado).
# shellcheck disable=SC2088
DEST="~/offline-corpus"
VIDEOS_DIR="${HOME}/Books/videos"
CHANNELS_FILE=""
LIMIT=0
DRY_RUN=0
REINDEX=1
SSH_OPTS=(-o ConnectTimeout=10 -o BatchMode=yes -o StrictHostKeyChecking=accept-new)

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
CHANNELS_FILE_DEFAULT="${SCRIPT_DIR}/yt-channels.json"

usage() {
  cat <<'EOF'
yt-push-phone.sh — push das transcrições do YouTube para o RAG offline do celular

USO:
  yt-push-phone.sh [--dry-run] [--limit N] [--no-reindex] [opções]

OPÇÕES:
  --phone HOST      alvo SSH (default:  ou u0_a438@100.104.175.123)
  --port N          porta SSH do celular (default: 8022)
  --dest PATH       destino remoto (default: ~/offline-corpus)
  --videos-dir DIR  onde estão os .md curados (default: ~/Books/videos)
  --channels-file F arquivo de canais a enviar junto (default: scripts/yt-channels.json)
  --limit N         máximo de .md a enviar (0 = todos)
  --dry-run         lista o que seria enviado, não envia
  --no-reindex      não reconstrói o índice FTS5 do celular
  -h, --help        esta ajuda

SAÍDA:
  0  tudo certo (ou dry-run)
  2  uso inválido / arquivo faltando
  3  conectividade com o celular falhou
  4  scp falhou
  5  reindex falhou
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --phone) PHONE="$2"; shift 2 ;;
    --port) PORT="$2"; shift 2 ;;
    --dest) DEST="$2"; shift 2 ;;
    --videos-dir) VIDEOS_DIR="$2"; shift 2 ;;
    --channels-file) CHANNELS_FILE="$2"; shift 2 ;;
    --limit) LIMIT="$2"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --no-reindex) REINDEX=0; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "opção desconhecida: $1" >&2; usage >&2; exit 2 ;;
  esac
done

[ -n "$CHANNELS_FILE" ] || CHANNELS_FILE="$CHANNELS_FILE_DEFAULT"

if [ ! -d "$VIDEOS_DIR" ]; then
  echo "ERRO: pasta de vídeos ausente: $VIDEOS_DIR" >&2
  exit 2
fi

# Só o .md curado: nome = id do YouTube (11 chars) + .md
mapfile -t FILES < <(find "$VIDEOS_DIR" -mindepth 2 -maxdepth 2 -type f -name '*.md' -printf '%p\n' 2>/dev/null |
  awk -F/ '{ if ($NF ~ /^[A-Za-z0-9_-]{11}\.md$/) print $0 }' | sort)

if [ "$LIMIT" -gt 0 ] && [ "${#FILES[@]}" -gt "$LIMIT" ]; then
  FILES=("${FILES[@]:0:$LIMIT}")
fi

echo "celular alvo : ${PHONE}:${PORT}"
echo "destino      : ${DEST}"
echo "origem       : ${VIDEOS_DIR}"
echo ".md a enviar : ${#FILES[@]}"

if [ "$DRY_RUN" -eq 1 ]; then
  for f in "${FILES[@]}"; do echo "  $f"; done
  if [ -f "$CHANNELS_FILE" ]; then echo "  $CHANNELS_FILE"; else echo "  (sem $CHANNELS_FILE)"; fi
  echo "dry-run: nada foi enviado"
  exit 0
fi

# 1) conectividade — sem isso o scp falha com erro de baixo nível
echo "testando conectividade..."
PONG="$(timeout 25 ssh -p "$PORT" "${SSH_OPTS[@]}" "$PHONE" 'printf ok' 2>&1)"
if [ "$PONG" != "ok" ]; then
  echo "ERRO: sem conectividade com o celular (${PHONE}:${PORT})" >&2
  echo "  ssh respondeu: ${PONG:-<vazio>}" >&2
  echo "  o sshd do Termux roda na 8022 e o host Linux alcança o celular pelo tailnet IPv4." >&2
  exit 3
fi
echo "conectividade ok"

# 2) scp em lotes (o Termux nao tem sftp: precisa de -O)
SENT=0
FAILED=0
BATCH=()
flush_batch() {
  [ "${#BATCH[@]}" -eq 0 ] && return 0
  if ! timeout 300 scp -O -P "$PORT" "${SSH_OPTS[@]}" "${BATCH[@]}" "${PHONE}:${DEST}/" 2>&1; then
    FAILED=$((FAILED + ${#BATCH[@]}))
  fi
  SENT=$((SENT + ${#BATCH[@]}))
  BATCH=()
}

for f in "${FILES[@]}"; do
  BATCH+=("$f")
  if [ "${#BATCH[@]}" -ge 50 ]; then flush_batch; fi
done
flush_batch

if [ -f "$CHANNELS_FILE" ]; then
  if timeout 60 scp -O -P "$PORT" "${SSH_OPTS[@]}" "$CHANNELS_FILE" "${PHONE}:${DEST}/" >/dev/null 2>&1; then
    echo "canais enviados: $(basename "$CHANNELS_FILE")"
  else
    echo "ERRO: falha ao enviar $CHANNELS_FILE" >&2
    FAILED=$((FAILED + 1))
  fi
fi

echo "enviados: ${SENT} .md"
if [ "$FAILED" -gt 0 ]; then
  echo "ERRO: ${FAILED} arquivo(s) não foram enviados" >&2
  exit 4
fi

# 3) reindexa o FTS5 do celular (o que faz o offline/widget enxergar os .md)
if [ "$REINDEX" -eq 1 ]; then
  echo "reindexando o corpus offline no celular..."
  # shellcheck disable=SC2016  # o $HOME e expandido pelo shell REMOTO
  if timeout 900 ssh -p "$PORT" "${SSH_OPTS[@]}" "$PHONE" '$HOME/bin/offline-build --force' 2>&1 | tail -5; then
    COUNT="$(timeout 60 ssh -p "$PORT" "${SSH_OPTS[@]}" "$PHONE" \
      "python3 -c \"import sqlite3,os;c=sqlite3.connect(os.path.expanduser('~/offline-corpus/corpus.db'));print(c.execute('select count(*) from docs').fetchone()[0])\"" 2>/dev/null)"
    echo "documentos no índice do celular: ${COUNT:-?}"
  else
    echo "ERRO: offline-build falhou no celular" >&2
    exit 5
  fi
fi

echo "ok: RAG offline do celular atualizado"
exit 0
