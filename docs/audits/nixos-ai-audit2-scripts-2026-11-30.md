# Auditoria 2 — scripts nixos-ai (30/11/2026, herald-termux-vision)

Escopo: varredura estática em `/home/nixos/projects/nixos-ai/scripts` (606 arquivos). Sem tocar arquivos dirty de outras lanes. Evidência gerada por scan Python (regex simples, sem execução).

## Resumo medido

| Categoria | Total | Ativos (fora `archive/`) |
|---|---:|---:|
| `curl` sem timeout (`--max-time`/`--connect-timeout`/`--timeout`) | 24 | 12 |
| `mktemp` sem `XXXX`/padrão seguro aparente | 7 | 7 |
| `.sh` sem strict (`set -euo pipefail`/equiv. nas 20 primeiras linhas) | 52 | 52 |

## Top achados ativos (acionáveis)

### Curl sem timeout (ativo)
- `scripts/hot-swap-model.sh:48`
- `scripts/jarvis-cli.sh:285`
- `scripts/lab-arch-check.sh:15`
- `scripts/lab-check-all.sh:15`
- `scripts/lab.sh:176`
- `scripts/llama-swap.sh:42`
- `scripts/llm-swap.sh:204` — **dirty em outra lane; não tocar**
- `scripts/mlock-benchmark.sh:40`
- `scripts/overnight-24-09/CLAIMS.md:7` (doc, falso positivo provável)
- `scripts/overnight-24-09/LOOP-STATE.md:14` (doc, falso positivo provável)
- `scripts/roo-nightwatch-setup.sh:69`
- `scripts/thermal-curve.sh:66`

### mktemp inseguro/aparente (ativo)
- `scripts/agent-checkpoint.sh:146`
- `scripts/agent-keepalive.sh:106`
- `scripts/agent-pains.sh:214`
- `scripts/fleet-watchdog.sh:15`
- `scripts/llama-swap.sh:150`
- `scripts/night-anchor.sh:85`
- `scripts/voice-watchdog.sh:130`

### .sh sem strict (amostra, 52 ativos)
- `scripts/ab_loop.sh`, `scripts/ab_loop_motivo.sh`, `scripts/agent-checkpoint.sh`, `scripts/agent-keepalive.sh`, `scripts/agent-msg.sh`, `scripts/agents-keepawake.sh`, `scripts/agents-reload.sh`, `scripts/agents-watcher.sh`, `scripts/ctx-usage.sh`, `scripts/dungeon-lab-zero.sh`, `scripts/dungeon-lab.sh`, `scripts/duplex-restart.sh`, `scripts/fleet-watchdog.sh`, `scripts/harbor-lite.sh`, `scripts/host-health.sh`, `scripts/hot-swap-model.sh`, `scripts/house-offline.sh`, `scripts/jarvis-cli.sh`, `scripts/jarvis-registry.sh`, `scripts/kaggle-conta.sh` (lista completa no scan).

## Observações

- Scan é heurístico: pode ter falso positivo/negativo (ex.: timeout em variável, `mktemp -d` seguro com template em outra forma, docs `.md` dentro de scripts/). Antes de fix, confirmar linha real.
- `scripts/llm-swap.sh` está dirty por outra lane; achados nele são **report-only**.
- Próximo turno fix/test recomendado: escolher 1 arquivo ativo limpo (não dirty), adicionar timeout/strict/mktemp seguro, validar `bash -n` + comportamento mínimo.

## Comando de evidência

Scan executado via `ssh nixos@nitro-v15` com Python inline sobre `scripts/**/*` (606 arquivos), classificando archive/ativo e emitindo contagens/amostras.
