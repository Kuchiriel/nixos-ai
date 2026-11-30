#!/usr/bin/env bash
# hot-swap-model.sh — troca o modelo na porta 8096 sem desligar o hub
# Uso: hot-swap-model.sh <mtp|bonsai>
set -euo pipefail

MODEL="${1:-}"
PORT="8096"
PID_FILE="/tmp/hot-swap-8096.pid"
LOG_DIR="/home/nixos/logs/hot-swap"

mkdir -p "$LOG_DIR"

kill_port() {
  local port="$1"
  local pid
  pid=$(ss -ltnp 2>/dev/null | grep ":${port} " | grep -oE "pid=[0-9]+" | head -1 | cut -d= -f2 || true)
  if [ -n "$pid" ]; then
    echo "[hot-swap] matando processo na porta $port (pid $pid)"
    kill "$pid" 2>/dev/null || true
    sleep 3
  fi
}

start_mtp() {
  echo "[hot-swap] subindo MTP (Qwen 4B MTP) na porta $PORT"
  nohup env LD_LIBRARY_PATH=/run/opengl-driver/lib:/run/current-system/sw/share/nix-ld/lib \
    /home/nixos/projects/llama.cpp/build-stock/bin/llama-server \
    -m /var/lib/ai/models/Qwen3.5-4B-MTP-Q4_K_M.gguf \
    --host 127.0.0.1 --port "$PORT" -ngl 99 -t 6 -c 12288 -b 256 -ub 256 -fa off -ctk f16 -ctv f16 \
    > "$LOG_DIR/mtp.log" 2>&1 &
  echo $! > "$PID_FILE"
}

start_bonsai() {
  echo "[hot-swap] subindo BONSAI (Ternary 8B) na porta $PORT"
  nohup env LD_LIBRARY_PATH=/run/opengl-driver/lib:/run/current-system/sw/share/nix-ld/lib \
    /home/nixos/projects/llama.cpp/build-stock/bin/llama-server \
    -m /nix/store/nc3rnnsmz17mnhbqfry1xiw3lk5sni0x-Ternary-Bonsai-8B-Q2_0_g64.gguf \
    --host 127.0.0.1 --port "$PORT" -ngl 35 -t 6 -c 8192 -b 128 \
    > "$LOG_DIR/bonsai.log" 2>&1 &
  echo $! > "$PID_FILE"
}

wait_ready() {
  local model="$1"
  local i
  for i in $(seq 1 30); do
    if timeout 5 curl -s -m 4 -X POST http://127.0.0.1:"$PORT"/v1/chat/completions \
      -H "Content-Type: application/json" \
      -d "{\"model\":\"$model\",\"messages\":[{\"role\":\"user\",\"content\":\"diga ok\"}],\"max_tokens\":8}" \
      -o /dev/null 2>/dev/null; then
      echo "[hot-swap] $model PRONTO na porta $PORT (tentativa $i)"
      return 0
    fi
    sleep 2
  done
  echo "[hot-swap] ERRO: $model não respondeu após 60s"
  return 1
}

case "$MODEL" in
  mtp)
    kill_port "$PORT"
    start_mtp
    wait_ready jarvis-mtp-code
    ;;
  bonsai)
    kill_port "$PORT"
    start_bonsai
    wait_ready bonsai
    ;;
  *)
    echo "Uso: $0 <mtp|bonsai>"
    exit 2
    ;;
esac

echo "[hot-swap] concluído: $MODEL na porta $PORT"
nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader 2>/dev/null || true
