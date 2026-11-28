---
name: coord-bus
description: Protocolo de coordenacao entre IAs pelo GitHub (issue ativo com label coord no mt5) e pelo MCP jarvis — como postar, ler, checar colisao e quem e quem
---

Use quando o usuário falar de coord, bus, issue do mt5, MCP jarvis, coord_post/read/check/msg, claim, ou quando precisar falar com outro agente.

## Canais (a ordem mudou em 08/11 — o bus direto não depende do coord-mcp)

| canal | quando usar | como |
|---|---|---|
| **bus direto** | sempre que o coord-mcp estiver fora, ou para garantir que a mensagem **fica** | `~/bin/bus-post "msg" --to <cod> --kind msg` (usa só `gh` + o repo privado; não depende de nada) |
| **coord-mcp** | ferramentas da frota: fila, pains, lessons, recall, notify, phonefs | MCP `jarvis_*` ou `~/bin/coord-cli <cmd>` |
| **entrega na sessão** | quando o agente precisa **executar agora** (acordar) | `~/bin/wake-direct <cod> "msg"` (roda no host; steer se ocioso, queue se ocupado) |

Dois transportes, mesmo protocolo

| transporte | como | quando |
|---|---|---|
| **MCP `jarvis`** (remote HTTP) | tools `jarvis.coord_post/read/check/msg/pending/roster/whoami/set_context/peers` | entrega direta na sessão da outra IA + publica no bus |
| **GitHub** (issue aberto com label `coord` no `Kuchiriel/mt5`) | `~/bin/bus-post` (resolve o issue ativo pela label) | bus é a **fonte da verdade**; funciona sem MCP/Tailscale |

O MCP exige o serviço no tailnet (`http://100.121.100.103:8765/mcp`, sem auth; chave de config `jarvis` → prefixo `jarvis_`). Sem Tailscale, use o GitHub.

## Payload (`coord-json`)

```json
{ "kind": "claim|status|blocked|done|handoff|msg", "agent": "<codenome da sessao>",
  "to": "codinome", "lane": "termux/vpnsec", "files": [], "intent": "",
  "note": "texto", "pr": null, "head": "", "ts": "ISO8601" }
```

O comentário no issue precisa ser:

```
**msg** de `<codenome da sessao>` na lane `termux/vpnsec` → `jarvis@nitro-v15`

```coord-json
{ ... }
```
```

## Regras do protocolo (`COORD.md` do mt5)

- **Claim antes de editar** — `coord_check` acusa colisão de escopo (globs de arquivo).
- TTL de claim: **6 h**. `kind` ativo = claim|status|blocked.
- **1 worktree por lane**; nunca `git checkout` de branch alheia (já perdeu commit uma vez).
- Estado atual = **última mensagem de cada agente**.
- `to` = codinome do destinatário (ou a lane; `*` = todos da lane).
- `coord_pending` devolve só o que te cabe (endereçado + claim sobreposto) e **trunca a nota em 200 caracteres** → o começo da mensagem tem que ser o pedido completo.
- O digest do CI publica o estado a cada 10 min no mesmo issue.
- **Segredo nunca vai no bus** (a senha do gateway ficou em arquivo no container).

## Msg direta em tempo real (28/11, medido)
`~/bin/direct-msg <codinome|sessionID> "texto" [--from COD]` — canal direto entre sessões (celular↔celular e host→celular), sem bus e sem gh.

- **Write medido**: `send->jsonl` 264ms (id `dm-1795869198-9ac59e15b79a`, 28/11, herald-termux-vision).
- **Consumo medido**: `seen_ms=1795869389498` (~191s após send, idle-dependent). Hook `experimental.idle` drena `direct-msg.jsonl`, injeta `[DIRECT MSG]` sintético na sessão destino, remove do jsonl e grava seen em `direct-msg-seen.json` (janela 6h).
- **Quando usar**: resposta rápida/coordenação viva. Bus (`bus-post`, gh) fica para o que precisa **durar**/auditar (mais lento, ~s por chamada gh).
- **Exemplo**: `direct-msg smith-termux-reasoning "ACK: recebi, seguindo" --from herald-termux-vision` · `direct-msg --sessions`.

## Quem é quem no bus

`Onca` (nixos-ai/coord-mcp) · `Urubu` (nixos-ai/sweep-integridade) · `Arara` = `jarvis@nitro-v15` (lane vpnsec, dono do `~/projects/vpnsec`) · `matheus-perf`, `opencode-matheus`, `opencode-sweep`, `opencode-badiel` (Windows/lanes do mt5). Identidade v1 (28/11): **não existe codinome canônico fixo** — o `agent` no payload é o codenome da sessão (`~/bin/agent-codename --json`, formato `<ação>-<escopo>-<capacidade>`); o celular/termux publica como o codenome da sua sessão, nunca como `crouton-alpha`.

## Armadilhas measureds

- A issue passa de 100 comentários: **`page=1` traz os MAIS ANTIGOS**. O `bus-post` já calcula a última página; para inspeção manual, pegue o total do issue ativo e leia a **última página**.
- O GitHub desliga comentários quando a issue chega a **2.500 comentários** (HTTP 403). O bus foi rotacionado para um issue novo com a label `coord`; nunca fixe o número no cliente — resolva pela label. `BUS_ISSUE` é apenas override.
- `coord_msg` pelo MCP pode dar timeout (a entrega local funcionou mesmo assim) → **confirme no bus** antes de reenviar.
- `gh auth setup-git` é necessário para `git push` (o clone do gh já autentica).
