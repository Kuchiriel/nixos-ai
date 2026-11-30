# yt-insights — pipeline de transcrição do YouTube → RAG offline do celular

> Criado 16/11/2026 no `nitro-v15`. Cópia canônica no repo `nixos-ai`
> (`scripts/yt-insights.py`, `scripts/yt-push-phone.sh`, `scripts/yt-channels.json`).
> No host, `~/docs/agentes/yt-insights.md` é symlink para este arquivo.

## O que é

Transforma os vídeos de IA/tech que o dono assiste no YouTube em **transcrições
curadas em markdown** e as empurra para o **corpus offline do celular** — o índice
FTS5 (BM25, sem internet, sem LLM, sem embedding) que responde as perguntas do
`~/bin/offline` e dos widgets `crouton-offline` / `crouton-offline-ask`.

O celular é o alvo do RAG; o **PC é onde a coleta acontece** (é lá que estão o
`yt-dlp`, o `curl` e a banda). O contrato entre os dois é o arquivo `.md` com
frontmatter — o mesmo formato que o `offline-build` do celular já lê.

## Componentes

| arquivo | onde | papel |
|---|---|---|
| `scripts/yt-channels.json` | repo (Linux) | lista curada de canais que o dono segue (`id`, `name`, `topics`, `min_duration_s`) |
| `scripts/yt-insights.py` | repo (Linux) | **coletor**: RSS → vídeo novo → `fetch-video-transcript.py` → `.md` curado + estado |
| `scripts/yt-push-phone.sh` | repo (Linux) | **push**: scp dos `.md` pro celular + reindex do FTS5 |
| `scripts/fetch-video-transcript.py` | repo (Linux) | peça já existente: baixa metadados (yt-dlp) e legendas (endpoint `timedtext`) |
| `~/Books/videos/<id>/<id>.md` | PC | saída curada: frontmatter + transcrição com `[mm:ss]` |
| `~/.local/state/jarvis/yt-insights.json` | PC | estado: o que já foi processado (idempotência) |
| `~/offline-corpus/<id>.md` | celular | cópia indexada (19046 docs em 16/11) |

## Como rodar

```bash
cd ~/projects/nixos-ai

# 1) ver o que seria coletado (não baixa nada)
python3 scripts/yt-insights.py --days 14 --limit 5 --dry-run --json

# 2) coletar (baixa transcrição e escreve o .md curado)
python3 scripts/yt-insights.py --days 14 --limit 3

# 3) empurrar pro celular + reindexar o FTS5
bash scripts/yt-push-phone.sh

# 4) provar no celular
ssh -p 8022 u0_a438@100.104.175.123 '~/bin/offline "1TB AI model cost per token" -k 2'
```

Opções que importam:

- `--days N` — só vídeos publicados nos últimos N dias (default 14; `0` = sem filtro).
- `--limit N` — máximo de vídeos **novos** por canal (default 5; `0` = sem limite).
- `--channels ID[,ID]` — coleta só de um canal (o `id` está no `yt-channels.json`).
- `--langs pt,en` — faixas pedidas ao fetcher. O fetcher prefere a faixa
  **original** (`pt-orig`, `en-orig`) do vídeo: o texto entra **sem tradução**.
- `--force` — reprocessa o que já está no estado.
- `--json` — resumo em JSON no stdout (o progresso vai para stderr, então dá para
  pipear).

## Como o celular indexa

1. `yt-push-phone.sh` faz `scp -O` dos `<id>.md` para `~/offline-corpus/` do celular.
2. O `~/bin/offline-build` (rodado no celular) reconstrói `~/offline-corpus/corpus.db`
   — FTS5 (`porter unicode61 remove_diacritics 2`), com `title`, `body`, `license`
   lidos do **frontmatter** do `.md`. Medido: 19046 docs, 27,6 MB, **8,9 s**.
3. O `~/bin/offline` consulta esse banco (BM25) e devolve score, título, trecho,
   arquivo e licença; os widgets do celular usam a mesma base.

Se o `corpus.db` não for reconstruído, o `offline` cai no BM25 sobre os `.md`
— funciona, mas é mais lento e não tem o glossário. O push já chama o
`offline-build --force` por padrão (`--no-reindex` pula).

## Armadilhas (todas medidas em 16/11)

- **429 do yt-dlp nas legendas.** O `yt-dlp` leva 429 com frequência no endpoint de
  legendas. Por isso o `fetch-video-transcript.py` baixa a legenda **direto no
  `timedtext`**, com User-Agent e retry. Não substitua isso por `yt-dlp --write-subs`.
- **O `yt-dlp` não está no PATH do shell não-interativo.** Ele vive em
  `/etc/profiles/per-user/nixos/bin/yt-dlp`; o `yt-insights.py` injeta esse diretório
  no PATH do filho. Sem isso o fetcher morre com "yt-dlp: command not found".
- **RSS do YouTube não pede chave de API.** `https://www.youtube.com/feeds/videos.xml?channel_id=<ID>`
  traz ~15 vídeos recentes por canal. A chave do dono **não entra** em nenhum passo.
- **O sshd do Termux não tem subsistema sftp.** `scp` moderno falha com
  `subsystem request failed on channel 0` (rc=255). O caminho é **`scp -O`** (protocolo
  legado). Foi exatamente o que travou o primeiro push.
- **O `yt-dlp` devolve `upload_date` em `YYYYMMDD`**; o `.md` publica `YYYY-MM-DD`
  (o `yt-insights.py` normaliza).
- **Idioma original, não traduzido.** Pedir `pt,en` no yt-dlp entrega a *tradução*
  automática (degradada). O fetcher ordena as faixas putting a original na frente:
  `<lang>-orig` primeiro. O `.md` registra o idioma em `transcript_language:`.
- **Vídeo sem legenda é normal.** O coletor registra a falha no estado e **segue o
  lote** (um vídeo quebrado não trava os outros). A tentativa volta no próximo lote.
- **O digest é escrito por um LLM depois.** As seções `## Tópicos`,
  `## Perguntas em aberto` e `## Digest (preenchido pelo LLM)` saem com
  `<!-- DIGEST-PENDENTE -->`. O coletor não tem rede de LLM nem chave.

## Estado e idempotência

`~/.local/state/jarvis/yt-insights.json` guarda, por vídeo: status (`ok`/`failed`),
canal, título, caminho do `.md`, nº de blocos e timestamp. Um vídeo `ok` é pulado no
lote seguinte; um `failed` é tentado de novo (o 429 é transitório). `--force` ignora
o estado.

## Como ampliar o corpus

1. Descobrir o `channel_id`:
   `yt-dlp --skip-download --print "%(channel)s\t%(channel_id)s" "https://youtu.be/<id>"`
2. Editar `scripts/yt-channels.json` (id, name, topics, min_duration_s).
3. `python3 scripts/yt-insights.py --channels <id> --days 0 --limit 1` (prova).
4. `bash scripts/yt-push-phone.sh`.

Canais atuais (12): Codacus, The Next New Thing, Kai, Caspersight, Zubair Trabzada
(AI Workshop), Vex, Prabhanjana Kumar, VIDEU, ViktorKav, IndyDevDan, Sascha Koenig e
Li Mei's Sword of Destiny (audiobook — `min_duration_s: 600`).

## Limites conhecidos

- O RSS traz ~15 vídeos por canal: vídeos mais antigos que isso só entram com
  `--days 0` (ou apontando o id direto).
- A transcrição do YouTube é **automática**: erros de transcrição existem e o texto
  entra cru. O digest por LLM é o filtro de qualidade.
- A licença real do conteúdo é do autor (YouTube Standard License). O `.md` marca
  `license: youtube-standard` e cita o canal — o corpus é de uso interno, não para
  redistribuir.
- O `offline-build` do celular reconstrói o índice inteiro a cada push (~9 s hoje).
