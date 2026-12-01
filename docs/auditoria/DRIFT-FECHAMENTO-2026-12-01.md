# DRIFT DA FROTA: fechamento de 01/12/2026 e camada do opencode

**Lane:** `nixos-ai/guard` (session `ses_spawn1795167439671`, codinome de runtime `mapper-termux-fast`)
**Data:** 01/12/2026 00:10 as 00:25 (America/Sao_Paulo)
**Ferramenta:** `scripts/check-live-drift.py` (3 modos: tabela, `--discover`, `--opencode`)
**Documentos anteriores:** `docs/auditoria/DRIFT-REPO-PROCESSO-2026-11-29.md` e `docs/auditoria/DRIFT-FROTA-2026-11-30.md`

## Resumo: o drift da frota zerou

O owner fez deploy e reiniciou a maquina em 30/11 17:24:48. Os PIDs novos sao baixos (1524, 1528, 1536, 3214 a 3217, 3569), o que confirma o boot. Todos os 8 drifts medidos em 30/11 foram fechados sem nenhuma acao da minha lane:

| Alvo | PID em 30/11 | PID em 01/12 | Veredito em 30/11 | Veredito em 01/12 |
|---|---|---|---|---|
| nv-gate.service | 1411228 | 1528 | STORE_OLDER | IN_SYNC |
| coord-mcp.service | 1671663 | 3215 | REPO_EDITED_AFTER_START | IN_SYNC |
| coord-mcp-v6.service | 1668238 | 3214 | REPO_EDITED_AFTER_START | IN_SYNC |
| night-watch.service | 3338061 | 1524 | REPO_EDITED_AFTER_START | IN_SYNC |
| jarvis-knowledge-mcp.service | 2159190 | 3217 | REPO_EDITED_AFTER_START | IN_SYNC |
| jarvis-knowledge-mcp-v6.service | 4191438 | 3216 | REPO_EDITED_AFTER_START | IN_SYNC |
| tailnet-v4-8090.service | 3172462 | 1536 | REPO_EDITED_AFTER_START | IN_SYNC |
| async-fleet3.py (processo) | 2335359 | (encerrado) | REPO_EDITED_AFTER_START | (processo nao existe mais) |

O nv-gate e' o caso mais importante, porque era o unico que exigia DEPLOY: o vivo agora roda `/nix/store/sg214nj0n5r9fk57qhkrrp0l17dl990k-nv-gate.py`, com sha `759423f21d49`, identico ao do repo. O arquivo novo tem 1 ocorrencia de "tokens que o upstream ja recusou" e 0 de "bytes que o upstream ja recusou": a logica em tokens (o fix de 28/11 e 29/11) esta no ar. Em 18h de madrugada o gate recusou 0 request, e agora a regra de bytes saiu de cena.

## Camada do opencode: o codigo que o opencode carrega, sem argv

O codigo do opencode nao aparece no cmdline do processo, entao o checker nao o via. O modo `--opencode` fecha essa lacuna: ele lista os plugins carregaveis, compara cada um com o repo por sha256, e le o log do opencode para saber quando cada plugin foi realmente carregado pelo processo vivo. Um plugin cujo arquivo muda depois do carregamento e' `LOADED_OLD`: a sessao viva roda a versao antiga ate `opencode reload`.

Medido as 00:19, com o processo vivo PID 3569 (inicio 30/11 17:24:56):
```
PLUGIN                      VERDICT      ORIGEM  CARREGADO
agent-wake.js               IN_SYNC      repo    2026-11-30T20:25:22.149Z
check-redteam.mjs           NOT_LOADED   store   (nao carregado)
consulta-obrigatoria.js     IN_SYNC      repo    2026-11-30T20:25:22.170Z
memory.js                   IN_SYNC      repo    2026-11-30T20:25:22.173Z
redteam.js                  IN_SYNC      repo    2026-11-30T20:25:22.175Z
rtk.ts                      IN_SYNC      repo    2026-11-30T20:25:22.179Z
anon-guard.ts               IN_SYNC      other   2026-11-30T20:25:22.589Z
[config] IN_SYNC
```
O que cada linha diz:
- 5 plugins sao symlink para o repo (`home-manager/files/opencode/plugins/`), com sha igual: o que o opencode executa e' o codigo do repo.
- `check-redteam.mjs` e' symlink para a store, mas o conteudo e' identico ao do repo (sha `ec7ff201c7327770` nos dois) e nunca foi carregado neste boot (0 ocorrencias no log inteiro). Fica registrado como `NOT_LOADED`, nao como drift.
- `anon-guard.ts` vem de `/home/nixos/projects/.opencode/plugins/`, arquivo regular do repo do monorepo raiz (commit `302d5ad`, 08/11), e nao do nixos-ai. Carregado normalmente.
- A config viva `~/.config/opencode/opencode.json` e' symlink para o build novo (`/nix/store/iqplppygcsg41lgk3scaxil5ai2a0yly-opencode.json`) e o conteudo e' igual ao da copia do store. Nao ha edicao manual: o risco que o AGENTS.md avisa (o 2.2.6 transformar o symlink em arquivo regular) nao esta presente.
- Sobram no diretorio de plugins arquivos de backup (`memory.js.backup`, `memory.js.nixstore-target`, `memory.js.bak-19-11-compaction`), com extensao que o carregador nao carrega.

## Correcao no veredito de modulo

O modo tabela tratava a unit de modulo (`python -m jarvis.coord_http`) pela arvore inteira do pacote: qualquer arquivo do pacote alterado depois do start marcava a unit como `REPO_EDITED_AFTER_START`. Isso atribui a uma unit a mudanca de outro modulo e produz falso positivo: em 01/12 o coord-mcp foi marcado assim por causa de `webui/frontend/.svelte-kit/env.d.ts`, um artefato de build de 30/11 18:36. Agora o veredito segue o modulo que o processo importou (resolvido pelo PYTHONPATH), e a arvore do pacote fica como contexto, com a ressalva de import tardio.

## Estado dos tres modos

```
python3 scripts/check-live-drift.py                 # 5 alvos, exit 1 quando ha drift
python3 scripts/check-live-drift.py --discover       # todas as units e processos soltos
python3 scripts/check-live-drift.py --opencode       # plugins e config do opencode
python3 scripts/check-live-drift.py --discover --json
```
Medido em 01/12: os tres modos sai com 0 drift (exit 0). Nenhum servico foi reiniciado, nenhum arquivo de outra lane foi editado, nada foi escrito no vault, no RAG ou na memoria de producao.

## O que a lane nao faz ainda

A verificacao e manual: alguem precisa rodar o checker. O repo tem precedente de gate automatico (o check `opencode-compaction-model` do flake), mas um check que falharia o build por causa do estado da maquina viva seria errado: o build nao pode depender de o dono ter reiniciado a maquina. O caminho certo, se o dono quiser, e um timer do usuario que roda o checker e avisa o bus quando ha drift, sem falhar nada.
