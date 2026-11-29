# Self-test do harness `lab-cdp-buttons.mjs` — 29/11/2026

`node scripts/lab-cdp-buttons.mjs --cdp http://127.0.0.1:9223 --self-test`
usa uma fixture HTML em `data:` URL e targets CDP descartáveis. Não abre nem
edita o `/lab` real.

| caso | rc | prova |
|---|---:|---|
| `opens_ancestor_details` | 0 | botão dentro de `<details>` fechado → `details_open=true`, `source_unchanged=true`, clique concluído |
| `reports_action_ms_separately` | 0 | ação lenta de 120 ms → `action_ms=120,7`, `outer_ms=124,967` |
| `retry_uses_fresh_target_and_preserves_initial_outcome` | 0 | 1ª target faz timeout controlado; 2ª target tem id distinto; `initial_outcome=timeout`, `outcome=clicked`, `retried=true` |

Resultado agregado: `ok=true`, **3/3 casos rc=0**.

O runtime e o self-test agora compartilham a mesma expressão
`runtimeClickExpression()`, garantindo que o fixture testa o mesmo caminho que
abre `<details>` e mede `action_ms` na produção.

Evidência: `docs/lab-cdp-buttons-selftest-2026-11-29.json`.

Nenhum arquivo de UI foi editado e nenhum serviço foi reiniciado.
