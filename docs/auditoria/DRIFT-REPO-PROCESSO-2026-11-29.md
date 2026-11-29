# DRIFT REPO versus PROCESSO VIVO: medicao de 29/11/2026

**Lane:** `nixos-ai/guard` (session `ses_spawn1795167439671`, codinome de runtime `mapper-termux-fast`)
**Data:** 29/11/2026 05:30 as 06:10 (America/Sao_Paulo)
**Ferramenta:** `scripts/check-live-drift.py` (nova, nesta lane)
**Escopo:** nv-gate, coord-mcp, night-watch, opencode-serve e o agent-hub

## O problema que a ferramenta fecha

O repo estava certo e o servico vivo nao. Um servigo de vida longa mantem o `.py` que carregou na memoria; um servigo instalado pelo Nix roda o caminho da store gravado dentro do unit file. Nenhum dos dois casos aparece no `git status`: o commit existe, o codigo no disco existe, e mesmo assim o processo roda outra coisa.
A regra "committed code != live code" so fica verificavel por maquina. A ferramenta compara, por alvo: o arquivo que o processo realmente executa (via `/proc/<pid>/cmdline`), o instante de start do processo (campo 22 de `/proc/<pid>/stat` mais o `btime` de `/proc/stat`), e o correspondente no repo (sha256 e mtime). Vereditos possiveis: `IN_SYNC`, `STORE_OLDER`, `REPO_EDITED_AFTER_START`, `CONFIG_EDITED_AFTER_START`, `NO_PID`, `NO_COUNTERPART`, `BINARY_PINNED`. Saida 1 quando ha drift real.

## Resultado medido as 05:40

```
UNIT                     VERDICT                            PID  STARTED
nv-gate.service          STORE_OLDER                    1411228  2026-11-29 01:13:22
coord-mcp.service        REPO_EDITED_AFTER_START        1671663  2026-11-28 07:58:28
night-watch.service      REPO_EDITED_AFTER_START        3338061  2026-11-15 00:53:27
opencode-serve.service   BINARY_PINNED                  3491401  2026-11-21 15:23:10
agent-hub.mjs            IN_SYNC                        1599980  2026-11-29 02:01:28
DRIFT em 3/5
```

## 1. nv-gate: o fix em tokens esta no repo e nunca entrou no ar

O processo vivo (PID 1411228, iniciado 29/11 01:13:22) executa `/nix/store/g4rgmrz1c6nq6lm9x9drhg2a6ajrzh8r-nv-gate.py` (sha `d8e58a42aaf4`, 20.871 bytes). O repo tem `scripts/nv-gate.py` (sha `759423f21d49`, 27.745 bytes, 178 linhas diferentes). O store vivo compara o pedido em BYTES; o repo compara em TOKENS (commits `4ca5cd6b` de 28/11 19:37 e `7e1cc9c1` de 29/11 01:06).
O journal de 12/11 shows o codigo velho em acao: `request 3571893 bytes >= 3922703 bytes que o upstream ja recusou por context_length`. O limite aprendido foi o tamanho em bytes de um pedido recusado pelo upstream; qualquer pedido acima desse tamanho e barrado localmente, mesmo cabendo no teto real de 1.048.576 tokens.
Correcao importante em relacao ao achado anterior: **restart nao resolve**. O `ExecStart` esta gravado dentro do unit file, e o unit file e um symlink para a store do home-manager (`/nix/store/v9v7d4md26dc0r0mnlqbrab1q1k3j2yh-nv-gate.service/nv-gate.service`, linkado em 21/11 15:23). O servico foi reiniciado hoje as 01:13:22 e continuou no codigo velho, porque o caminho da store e fixo no unit. So um deploy (rebuild do home-manager, acao do dono) troca o caminho. A acao do dono e `./rebuild-host.sh` e um restart da unit depois dele.

## 2. coord-mcp: o vivo nao tem a nota do router 8080

O processo (PID 1671663) subiu em 28/11 07:58:28. `coord_http.py` foi alterado as 11:28:31 do mesmo dia, 3h30 depois. O que o processo vivo nao tem (10 insercoes e 3 remocoes entre o start e o HEAD):
- o campo `router_8080_nota` na resposta de health, que diz que a porta 8080 e' o llama de profiling e esta desativado por design, e que `false` ali e' o estado normal e nao servico caido. Sem essa nota, o `coord_health` reporta o router 8080 como queda: falso alarme da classe "queda silenciosa de units".
- a leitura por env do SSH do celular (`TERMUX_PHONE_SSH`, `TERMUX_PHONE_PORT`); o vivo tem o IP do celular fixo no codigo.
- o bind "tailnet-forward" seguro.
Correcao: reiniciar `coord-mcp.service` (acao do dono). O processo roda do checkout, entao um restart sozinho basta, sem rebuild.

## 3. night-watch: 13 dias de codigo velho

O processo (PID 3338061) subiu em 15/11 00:53:27. `scripts/night-watch.py` foi alterado em 28/11 19:19:29. O vivo ainda tem a URL do servidor opencode fixada no codigo (`http://100.121.100.103:4599/api/session/{sess}`), que o commit `4ca5cd6b` removeu em favor da config centralizada (`agent_config.cfg`). Funciona porque o IP da tailnet esta certo, mas o vivo nao enxerga nenhuma das correcoes de rede do commit e roda uma versao anterior a `69c4721b`, `86691a84` e `4ca5cd6b`.
Correcao: reiniciar `night-watch.service` (acao do dono).

## 4. agent-hub: nao e drift, e bug de URL no codigo que roda

O hub (PID 1599980, iniciado 29/11 02:01:28) roda exatamente o conteudo do repo (sha `234c2865eced735f` nos dois lados), ou seja o tool marca `IN_SYNC`. O defeito esta no codigo, e medido.
Duas concatenacoes montam a URL do opencode sem a barra:
- linha 73: `fetch(OC + 'api/session')` dentro de `sessions()`
- linha 1673: `fetch(OC + 'api/session/' + sid)` dentro da rota `POST /api/session/close`
`OC` vale `http://127.0.0.1:4599` (fallback) ou `http://100.121.100.103:4599` (config). Sem barra o resultado e `http://100.121.100.103:4599api/session`, e o fetch nem chega na rede. Prova medida com node: `TypeError: Failed to parse URL from http://100.121.100.103:4599api/session`; com a barra o mesmo fetch responde HTTP 401 (o servidor exige o Basic auth, e alcancavel).
Consequencia: `sessions()` sempre lanca, e os dois chamadores engolem o erro (`agentsJSON()` na linha 91 e `pollSessions()` na linha 835). O hub responde HTTP 200 nas rotas e serve a lista de sessoes vazia, e a rotina que empurra evento de sessao para o `/api/events/stream` nunca emite evento nenhum. `POST /api/session/close` responde HTTP 400 com o TypeError.
Alem disso o hub vivo nao tem `AGENTS_OC_URL` no ambiente (so `BIND=::`), entao `OC` cai no fallback de loopback, que esta fechado. Com a barra corrigida, o fallback ainda estaria errado: o endereco certo esta em `scripts/agent-config.json` (`ambiente.AGENTS_OC_URL`).
Correcao sugerida (2 caracteres nos 2 call sites, mais o fallback do endereco): o arquivo e do owner, que faz commit no hub a cada hora (00:10, 00:17, 00:27, 00:38, 02:02 de 29/11), entao esta lane **nao** editou `scripts/agent-hub.mjs`. Fica publicado no bus #144 com a medicao e o caminho exato.

## 5. Regra de rede medida (vale para a frota inteira)

Conectividade TCP medida as 05:45:
```
127.0.0.1:4599   fechado     100.121.100.103:4599   ABERTO
127.0.0.1:8765   fechado     100.121.100.103:8765   ABERTO
127.0.0.1:8091   ABERTO      100.121.100.103:8091   ABERTO
127.0.0.1:8095   ABERTO      100.121.100.103:8095   fechado
```
opencode-serve e coord-mcp escutam so na tailnet; o nv-gate escuta so no loopback; o hub escuta em `*` (IPv6 wildcard, o vivo tem `BIND=::`). A config centralizada `scripts/agent-config.json` ja traduz isso corretamente (4599 e 8765 na tailnet, 8091 e 8095 no loopback). Os 12 scripts auditados (agent-counter, night-watch, model-catalog, wake-fix-inbox, context-guard, fleet_model_route, agent-hub.mjs, agent-msg.sh, agents-watcher.sh, agent-bus-poll, fleet-discover, agent_config) resolvem o endereco por `agent_config` ou por env-first: sobraram so duas docstrings (agent-bus-poll.py e agent-bus-pending.py) que ainda anunciam `http://127.0.0.1:8765/mcp` como default, enquanto o codigo usa a config. Divergencia de documentacao, nao de runtime.

## 6. Acoes que o dono precisa tomar (nenhuma foi feita nesta lane)

1. `./rebuild-host.sh` e depois `systemctl --user restart nv-gate.service`: deploy do fix em tokens do nv-gate. Sem o rebuild o restart mantem o codigo velho.
2. `systemctl --user restart coord-mcp.service`: entra a nota do router 8080 e o env-first do SSH do celular.
3. `systemctl --user restart night-watch.service`: entra a resolucao de endereco pela config centralizada.
4. No hub: barra nos 2 call sites e `AGENTS_OC_URL` no ambiente do processo. O restart do hub e acao do dono.

## 7. Como reverificar

```bash
cd /home/nixos/projects/nixos-ai
python3 scripts/check-live-drift.py          # exit 1 quando ha drift
python3 scripts/check-live-drift.py --json   # saida para maquina
```
