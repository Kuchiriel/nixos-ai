# DRIFT DA FROTA: varredura de 30/11/2026

**Lane:** `nixos-ai/guard` (session `ses_spawn1795167439671`, codinome de runtime `mapper-termux-fast`)
**Data:** 30/11/2026 00:09 as 00:30 (America/Sao_Paulo)
**Ferramenta:** `scripts/check-live-drift.py` no modo `--discover` (novo nesta noite)
**Documento anterior:** `docs/auditoria/DRIFT-REPO-PROCESSO-2026-11-29.md` (tabela de 4 alvos, 29/11)

## O que mudou na ferramenta

O modo `--discover` nao depende da tabela escrita a mao. Ele lista as 57 units de usuario do systemd, le o argv e o start time de cada processo vivo, casa o arquivo de codigo com o repo pelo nome e compara por sha256. Alem disso, pega os processos soltos (iniciados a mao, fora de unit) que rodam script do repo. Duas correcoes de precisao:
- `python -m jarvis.coord_http` nao tem arquivo no argv: o modo descobre o modulo pelo PYTHONPATH do processo e acha `modules/ai/jarvis/src/jarvis/coord_http.py`. Sem isso, os dois coord-mcp passavam como "sem codigo".
- mtime maior que o start nao prova drift: o arquivo pode ter sido apenas tocado. Agora o veredito compara o conteudo com o ultimo commit do arquivo antes do start. Se o conteudo e' igual, o veredito e' `TOUCHED_ONLY` e nao conta como drift. Nenhum dos 8 drifts reais foi um falso positivo de toque.

## Resultado da varredura

```
DISCOVER 2026-11-30 00:26: 10 processos com codigo, 8 com drift
KIND     ALVO                       VERDICT                          PID      STARTED
process  pid:2335359                REPO_EDITED_AFTER_START          2335359  2026-11-29 05:12:46
unit     coord-mcp-v6.service       REPO_EDITED_AFTER_START          1668238  2026-11-28 07:57:35
unit     coord-mcp.service          REPO_EDITED_AFTER_START          1671663  2026-11-28 07:58:28
unit     jarvis-knowledge-mcp-v6.se REPO_EDITED_AFTER_START          4191438  2026-11-15 07:16:34
unit     jarvis-knowledge-mcp.servi REPO_EDITED_AFTER_START          2159190  2026-11-14 16:36:28
unit     night-watch.service        REPO_EDITED_AFTER_START          3338061  2026-11-15 00:53:27
unit     nv-gate.service            STORE_OLDER                      1411228  2026-11-29 01:13:22
unit     tailnet-v4-8090.service    REPO_EDITED_AFTER_START          3172462  2026-11-14 23:42:26
```
Mais 32 units sem codigo do repo (binarios do sistema e do ambiente grafico), omitidas do quadro e presentes no `--json`.

## Achado novo 1: jarvis-knowledge-mcp escreve no vault sem commitar

Duas instances vivas: `jarvis-knowledge-mcp.service` (PID 2159190, desde 14/11 16:36:28) e `jarvis-knowledge-mcp-v6.service` (PID 4191438, desde 15/11 07:16:34). As duas importam `modules/ai/jarvis/src/jarvis/jarvis_http.py` do repo (primeira entrada do PYTHONPATH) e por isso tem o arquivo de 14/11 e 15/11, nao o de hoje.
O que o vivo nao tem, medido no diff do `_handle_vault_write`:
```
repo (HEAD):    note_path = mv.write_note(safe_name, content)
vivo (14/11):   from jarvis.core import vault_cipher
                note_path = vault_cipher.note_path(mv.vault_dir, f"{safe_name}.md")
                vault_cipher.write_text(note_path, content)
```
`MemoryVault.write_note` grava e commita por default (`commit: bool = True`, docstring: "Nota escrita e nao commitada nao e duravel: o repo do vault nao tem remote"). `vault_cipher.write_text` so escreve o arquivo, nao commita. O commit `f6013355` (19/11 18:09, "fix(vault): commit every written note, honor the cipher, reject traversal") existe porque 276 notas ficaram untracked por um mes. O vivo e' exatamente o codigo que reproduz esse problema: toda nota escrita pelo knowledge MCP pela tailnet fica fora do git do vault.
A protecao contra traversal (basename, sem subdir, `..` barrado) existe nas duas versoes: nao e' regressao de seguranca, e' perda de durabilidade. O vivo tambem nao tem o bloco AUDIT CHECKPOINT no `jarvis_rehydrate` (19/11 12:32 a 18:11).
Nao escrevi nada no vault para provar isso: a medicao e' por diff do codigo vivo.

## Achado novo 2: tailnet-v4-8090 com 16 dias de codigo

`tailnet-v4-8090.service` (PID 3172462, desde 14/11 23:42:26) roda `scripts/tailnet-v4-8090.mjs`. O repo pegou o commit `a32e073b` (28/11 10:53): o vivo ainda tem `BIND = '100.121.100.103'` e `TARGET_HOST = '127.0.0.1'` fixos, o repo le `FORWARD_BIND`, `FORWARD_TARGET_HOST` e `FORWARD_TARGET_PORT` do ambiente. O vivo continua funcionando (o IP fixo e' o certo), mas nao e' reconfiguravel: mudar o bind exige editar o arquivo e reiniciar, o que a mudanca de 28/11 eliminou.

## Achado novo 3: async-fleet3.py (processo de outra lane)

PID 2335359, iniciado 29/11 05:12:46, o arquivo mudou 29/11 20:23:18. O vivo roda a versao de 05:12. Nao e' da minha lane: medido e publicado, sem tocar.

## O que continua pendente de 29/11

| Alvo | PID | Inicio | Falta no vivo | Acao |
|---|---|---|---|---|
| nv-gate.service | 1411228 | 29/11 01:13:22 | fix em tokens do context guard (178 linhas) | DEPLOY (rebuild), restart nao basta |
| coord-mcp.service | 1671663 | 28/11 07:58:28 | `router_8080_nota` do health | restart |
| coord-mcp-v6.service | 1668238 | 28/11 07:57:35 | o mesmo | restart |
| night-watch.service | 3338061 | 15/11 00:53:27 | tratamento de 404 (libera claim em vez de acordar sessao morta) | restart |

O nv-gate recusou 0 request nas 18h da madrugada (nenhuma sessao passou do limite em bytes), mas o gate continua armado com a logica em bytes: o risco e o mesmo de 29/11.

## Correcao do mapa de rede medido em 29/11

O achado de 29/11 afirmava que a porta 4599 respondia so na tailnet. Mudou: o `opencode-serve` agora escuta nos dois enderecos, com dois processos (PID 3544835 em 127.0.0.1:4599 e PID 3544925 em 100.121.100.103:4599). Isso e' o que fez o fix do hub funcionar: com a barra final no default (`http://127.0.0.1:4599/`, commit `313c58b2` de 29/11 11:16) o fetch do hub nao monta mais URL invalida, e o loopback agora responde.
Verificacao do hub vivo (PID 3698087, desde 29/11 11:16:56): `GET /api/agents` devolve 51 agentes com `busy`, `status` e `updated` preenchidos, campos que so existem quando a lista de sessoes do opencode chega ao hub. `GET /api/session` com as credenciais do hub devolve HTTP 200 e 25.065 bytes nos dois enderecos. O defeito da URL sem barra esta fechado no vivo.

## O que a lane nao fez

Nenhum servico foi reiniciado, nenhum arquivo de outra lane foi editado, nada foi escrito no vault, no RAG ou na memoria de producao. O hub, o repo do agent-hub e o async-fleet3.py pertencem a outras lanes.

## Como reverificar

```bash
cd /home/nixos/projects/nixos-ai
python3 scripts/check-live-drift.py --discover          # exit 1 quando ha drift
python3 scripts/check-live-drift.py --discover --json   # saida para maquina
python3 scripts/check-live-drift.py                    # a tabela de 5 alvos, mais rapida
```
