#!/usr/bin/env bash
# spawn-visible — cria um agente em ABERTO no TUI do Linux (não headless).
#
# Diferença do agent-spawn.py: aquele roda `opencode run` com capture_output
# (sem janela). Aqui a sessão é criada pela API, aberta num `foot` com
# `opencode -s <id>` e a tarefa entra como user-turn visível. O humano pode
# ver, interromper e conversar. Nada de background para o agente.
set -uo pipefail

TASK="${1:?uso: spawn-visible.sh 'tarefa' [nome] [modelo]}"
NAME="${2:-agente-visor}"
MODEL="${3:-}"
BASE="http://100.121.100.103:4599/api"
ENVFILE="$HOME/.config/opencode/server.env"
PW=$(sed -n 's/^OPENCODE_SERVER_PASSWORD=//p' "$ENVFILE" | head -1 | tr -d '"' | tr -d "'")
AUTH="Authorization: Basic $(printf 'opencode:%s' "$PW" | base64 -w0 | tr -d '\n')"
JS() { python3 -c 'import json,sys;print(json.dumps(sys.argv[1],ensure_ascii=False))' "$1"; }

# 1) cria a sessão (a resposta vem em .data)
RESP=$(curl -s --max-time 20 -X POST -H "$AUTH" -H 'Content-Type: application/json' \
  -d "{\"title\":\"$NAME\"}" "$BASE/session")
SID=$(printf '%s' "$RESP" | python3 -c 'import json,sys
try: print((json.load(sys.stdin).get("data") or {}).get("id",""))
except Exception: print("")')
[ -z "$SID" ] && { echo "erro: sessão não criada: ${RESP:0:200}"; exit 1; }

# 2) ambiente gráfico do usuário (systemd --user tem DISPLAY/WAYLAND/HYPRLAND)
eval "$(systemctl --user show-environment 2>/dev/null | grep -E '^(DISPLAY|WAYLAND_DISPLAY|HYPRLAND_INSTANCE_SIGNATURE)=' | sed 's/^/export /')"
export DISPLAY WAYLAND_DISPLAY HYPRLAND_INSTANCE_SIGNATURE
DIR="/home/nixos/projects/nixos-ai"

# 3) ABRE a janela — o agente roda no TUI, à vista. Só o launcher é destacado.
setsid foot --app-id opencode -e bash -c \
  "'$HOME/projects/nixos-ai/scripts/opencode-session.sh' --cwd '$DIR' -s '$SID'" \
  >/dev/null 2>&1 < /dev/null &
disown || true
sleep 2

# 4) injeta a tarefa como user-turn na sessão aberta
BODY=$(python3 -c '
import json,sys
name,task=sys.argv[1],sys.argv[2]
print(json.dumps({"text":f"@{name} {task}", "delivery":"steer"},ensure_ascii=False))' "$NAME" "$TASK")
curl -s --max-time 20 -X POST -H "$AUTH" -H 'Content-Type: application/json' \
  -d "$BODY" "$BASE/session/$SID/prompt" >/dev/null

printf 'sessão=%s nome=%s modelo=%s\n' "$SID" "$NAME" "${MODEL:-padrão}"
echo "$TASK" | head -1
