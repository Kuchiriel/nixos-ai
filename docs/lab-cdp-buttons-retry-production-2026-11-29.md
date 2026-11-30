# Retry de produção da bateria de botões CDP — 29/11/2026

## Ferramentas canônicas

- `scripts/lab-cdp-retry.mjs` — helper compartilhado;
- `scripts/lab-cdp-buttons.mjs` — harness por assinatura;
- `scripts/lab-cdp-buttons-full.mjs` — orquestrador da bateria completa.

O orquestrador fecha targets anteriores, abre uma target nova por assinatura,
preserva screenshots/erros, e em timeout executa outra tentativa mantendo
`initial_outcome`, `initial_error`, `initial_details`, `failures[]` e
`retried=true`.

## Bateria real, sem timeout

```text
240 controles, 240 visíveis, 0 ocultos
230 candidatos, 41 assinaturas únicas
41/41 concluídas
41/41 ações ≤ 5 s
máxima ação: 41,7 ms
0 timeout, 0 process error, 0 erro de console
10 responderam, 31 sem mudança no fingerprint
```

Evidência: `docs/lab-cdp-buttons-full-production-2026-11-29.json`.

## Prova do retry em produção

Uma execução controlada escolheu `sig:BUTTON:boa`, injetou timeout na primeira
tentativa e deixou a segunda abrir outra target:

```text
outcome=clicked
initial_outcome=timeout
retried=true
attempts=2
action_ms=0,4
target_id=CB229AC310959EDD7C1E6E4B2DCAAA8A
screenshot antes=61.739 B sha256 bb1a963a...
screenshot depois=79.166 B sha256 efbe0e8c...
```

Evidência: `docs/lab-cdp-buttons-retry-production-proof-2026-11-29.json`.

Durante o desenvolvimento, um timeout **real** (não injetado) em
`sig:BUTTON:ruim` também foi preservado e a segunda target concluiu com
sucesso. Com apenas 2 tentativas, um caso que falhou duas vezes permaneceu
`timeout_after_retry`; por isso `--attempts` é configurável e o relatório
mostra `failures[]` em vez de esconder a tentativa inicial. Evidência:
`docs/lab-cdp-buttons-full-production-retry-evidence-attempts2-2026-11-29.json`.

Nenhum arquivo de UI foi editado e nenhum serviço foi reiniciado.
