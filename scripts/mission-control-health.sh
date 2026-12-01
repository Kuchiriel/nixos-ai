#!/usr/bin/env bash
# Healthcheck do Mission Control SvelteKit; falha se qualquer rota cair ou 8091 voltar.
set -uo pipefail

if [[ "${1:-}" == "--help" ]]; then
  echo "uso: mission-control-health.sh"
  echo "Exige HTTP 200 em rotas nativas/legacy do Vite 5173 e porta 8091 fechada."
  exit 0
fi

routes=(
  /hub
  /lab
  /agents
  /lab-arquitetura
  /lab/completo
  /legacy/agent-hub
  /api/lab/pontos
  /legacy/api/agents
)

for attempt in $(seq 1 30); do
  ok=1
  for route in "${routes[@]}"; do
    code=$(curl -sS -o /dev/null -w '%{http_code}' --max-time 3 "http://127.0.0.1:5173${route}" 2>/dev/null) || code=0
    if [[ "$code" != "200" ]]; then
      echo "health: tentativa=${attempt} rota=${route} HTTP=${code}" >&2
      ok=0
      break
    fi
  done
  if ss -ltn 2>/dev/null | grep -q ':8091'; then
    echo "health: porta 8091 voltou a abrir" >&2
    ok=0
  fi
  if [[ "$ok" == "1" ]]; then
    echo "health: OK rotas=${#routes[@]} porta5173=200 porta8091=fechada tentativa=${attempt}"
    exit 0
  fi
  sleep 1
done

echo "health: FALHOU após 30 tentativas" >&2
exit 1
