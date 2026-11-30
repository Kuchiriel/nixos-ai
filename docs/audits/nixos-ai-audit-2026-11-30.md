# Auditoria nixos-ai — 30/11/2026 (herald-termux-vision)

Escopo: leitura/diagnóstico em `/home/nixos/projects/nixos-ai` (main, HEAD 1e31e7fb no momento da auditoria). Sem edição em arquivos dirty de outras lanes.

## Estado medido

- `git status --short`: modificados `scripts/async-fleet3.py`, `scripts/llm-swap.sh`, `tools/lab-timeline/index.html`, `tools/lab-timeline/lab-aprendemos.generated.js`, `tools/lab-timeline/lab-curva.generated.js`, `tools/lab-timeline/mach-arch.generated.js`, `tools/lab-timeline/mach-arch.js`; untracked `tools/lab-timeline/mach-arch-dump.js`, `tools/lab-timeline/mach-arch-static.html`.
- Checagens: `python3 -m py_compile scripts/async-fleet3.py scripts/lab-arch-sync.py` OK; `bash -n scripts/llm-swap.sh scripts/lab-check-all.sh scripts/lab-arch-check.sh` OK.
- `systemctl --failed`: `llama-uncensored-4b.service` failed (start-limit-hit, 30/11 08:53:12 -03, ExecStartPre llama-vram-guard SIGTERM) — provável contenção/takeover; não reiniciar com GPU ocupada.
- `systemctl --user --failed`: `waybar.service` failed.

## Achados

| Sev | Achado | Evidência | Ação sugerida |
|---|---|---|---|
| Alta | Serviço residente :8092 em failed | `systemctl status llama-uncensored-4b.service` start-limit-hit | Após GPU livre, restaurar por fluxo normal (llm-swap/release/systemd), não restart cego |
| Média | Acoplamento de identidade no async-fleet3 | diff mostra `PRIN/MY_SID` hardcoded | Mover para env/config; não editar enquanto arquivo estiver dirty por outra lane |
| Média | RAG guard adicionado em llm-swap.sh | diff +29 linhas; mensagem "nao vou iniciar_params aqui" | Revisar texto/escopo quando lane dona tocar o arquivo |
| Baixa | Hits de padrões de segredo | `git grep` redacted: docs/sessions + regexes/fixtures jarvis | Rodar gitleaks/triagem manual; confirmar que são fixtures/docs |
| Baixa | Higiene estática inconsistente | auditoria shellcheck/strict não concluída por quoting ruim | Criar check reproduzível em CI/scripts |

## Oportunidades

- CI leve: `bash -n`, `shellcheck -S warning`, `py_compile` em scripts alterados.
- Config externa para `async-fleet3.py` (identidade/jobs).
- Smoke pós-takeover verificando RAG 8081/8082/6333 e :8092.
