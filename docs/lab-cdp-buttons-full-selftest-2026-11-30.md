# Self-test fail-path do orquestrador CDP — 30/11/2026

`node scripts/lab-cdp-buttons-full.mjs --self-test` não abre o `/lab` real nem
depende do Chromium. A fixture usa ids de target sintéticos e o mesmo helper
`retryWithFreshTarget` usado pela bateria production.

| caso | rc | prova |
|---|---:|---|
| `timeout_then_success` | 0 | 1ª target falha/2ª target distinta conclui; `initial_outcome=timeout`, `failures[]` e `initial_details` preservados |
| `missing_result_then_success` | 0 | `initial_outcome=missing_result`; detalhes e target inicial preservados; 2ª target conclui |
| `all_attempts_fail_closed` | 0 | duas targets distintas falham; outcome `timeout_after_retry`, `failures[]` com 2 itens, sem mascarar erro |

Resultado agregado: `ok=true`, **3/3 casos rc=0**. Cada caso confirma
`retried=true`, `attempts=2` e ids de target diferentes.

Evidência: `docs/lab-cdp-buttons-full-selftest-2026-11-30.json`.

Nenhum arquivo de UI foi editado e nenhum serviço foi reiniciado.
