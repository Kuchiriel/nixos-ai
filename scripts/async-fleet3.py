#!/usr/bin/env python3
"""async-fleet v3 — poller nao bloqueante para GPU local + Kaggle.

Correcao v3 (28/11 11:2xZ):
  - `complete` recebe strings cruas (json.dumps adicionava aspas literais);
  - se a tarefa nao esta claimed, usar `archive` e/ou publicar no bus —
    nunca perder o numero medido por causa de rc=3;
  - `kernels output` puxa o JSON de resultado (o `pull` so traz o codigo).
"""
from __future__ import annotations
import json, subprocess, time
from pathlib import Path

HERE = Path('/home/nixos')
EVENTS = HERE / 'work/hybrid/async-events.jsonl'
# (01/12 10:21Z) IPv4 do celular MORTO (ssh connection refused, medido). Só IPv6 responde — TODO phone() depende disso para injetar wake.
PHONE = 'u0_a438@fd7a:115c:a1e0::7f01:64bd'
AW = '/data/data/com.termux/files/home/bin/auto-wake'
BUS = '/data/data/com.termux/files/home/bin/bus-post'
DIRECT = '/data/data/com.termux/files/home/bin/direct-msg'
PRIN = 'improver-termux-fast@termux:ses_e52816aa7ffe4zi1iV7cJ8mvtc'
MY_SID = 'ses_e52816aa7ffe4zi1iV7cJ8mvtc'  # sessionID explicito (codinome pode duplicar)
JOBS = [

    # >>> WF_S53_JOBS_BEGIN (weaver-termux-codegen) >>>
    # s53 REAL (seed 53) — a "s53" anterior era uma REPLICA do s52
    # (trainer byte-identico, SEED=52, medido 01/12 12:0xZ; a replica foi
    # parada e o log dela preservado como evidencia).
    # Prova de que este e' outra semente: primeiro ponto (step 8000)
    # val 2,5241 contra 2,5451 do s52 (d -0,0210) e 2,5395 do s51.
    {
        'id': 'escala-1216-s53-seed53-a',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/escala-1216-s53-seed53-a-modelo.json'),
        'task': 'weaver-termux-codegen: termux/IDLE-UTIL-s53-seed53-veredito',
        'reason': ('s53 REAL seed 53 (a s53 anterior era replica do s52): '
                   'd1216, 160k passos, 40,96M tokens pareados. 4a semente '
                   'para a consolidacao. Gate 1,4058/0,6267 INALTERADO; o '
                   'veredito/promocao e do improver.'),
    },
    # <<< WF_S53_JOBS_END <<<

    # >>> WF_MOLT_JOBS_BEGIN (weaver-termux-codegen) >>>
    # Treino MoLT-KV (arXiv 2611.34923) braco OFF da ablacao dupla:
    # MESMOS loops do braco ON, sem a leitura da KV-memoria cross-loop.
    # Isola se o que falta no ON e' o REUSO ou o proprio embedding restart.
    {
        'id': 'molt-kv-d1216-s50-off',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/molt-kv-d1216-s50-off-modelo.json'),
        'task': 'weaver-termux-codegen: termux/IDLE-UTIL-molt-kv-off-veredito',
        'reason': ('MoLT-KV braco OFF (ablacao dupla): d1216 seed 50, 160k passos, '
                   '40,96M tokens pareados, embedding restart + loop forcing SEM '
                   'reuso da KV-memoria. Gate 1,4058/0,6267 INALTERADO. O braco '
                   'ON reprovou (val 1,7790 vs controle 1,3816, delta +0,3974); '
                   'este braco isola reuso-de-restart.'),
    },
    # <<< WF_MOLT_JOBS_END <<<

    {
        'id': 'escala-1216-s51-a',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/escala-1216-s51-a-modelo.json'),
        'task': 'improver-termux-fast: termux/IDLE-UTIL-d1216-s51-veredito',
        'reason': '2a semente d1216 (fecha 2/2 do gate primario 1.4058/0.6267)',
    },

    {
        'id': 'alien-flt-magbeatles',
        'kind': 'kaggle',
        'account': 'magbeatles',
        'slug': 'magbeatles/alien-flt-vs-lt-loop-seis-iteracoes',
        'task': 'improver-termux-fast: termux/IDLE-UTIL-kaggle-flt',
        'reason': 'kernel FLT vs LT (arXiv 2605.18797) 6 loops',
    },

    {
        'id': 'alien-cma-magbeatles',
        'kind': 'kaggle',
        'account': 'magbeatles',
        'slug': 'magbeatles/alien-cma-puro-checkpoint-averaging',
        'task': 'improver-termux-fast: termux/IDLE-UTIL-kaggle-cma',
        'reason': 'kernel CMA (PuRo-2B 2608.27370) — equal-weight avg vs final',
    },
    {
        'id': 'escala-1216-s50-a',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/escala-1216-s50-a-modelo.json'),
        'task': 'improver-termux-fast: termux/IDLE-UTIL-d1216-s50-launch',
        'reason': '2a semente d1216 (decide se crossover de escala e lei); 160k/40,96M pareados',
    },
    {
        'id': 'rebuild-pdftotext',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/rebuild-pdftotext-result.json'),
        'task': 'improver-termux-fast: termux/IDLE-UTIL-rag-pdftotext-rebuild',
        'reason': 'rebuild NixOS com poppler-utils (pdftotext) para RAG',
    },
    {
        'id': 'alien-lr-v2-kuchiriel',
        'kind': 'kaggle',
        'account': 'kuchiriel',
        'slug': 'kuchiriel/alien-lr-schedule-v2-cdma-vs-cosine',
        'task': 'improver-termux-fast: termux/IDLE-UTIL-kaggle-alien-v2',
        'reason': 'kernel v2 CDMA/WSD vs cosine (modelo que aprende)',
    },
    {
        'id': 'alien-lr-v2-magbeatles',
        'kind': 'kaggle',
        'account': 'magbeatles',
        'slug': 'magbeatles/alien-lr-schedule-v2-cdma-vs-cosine',
        'task': 'improver-termux-fast: termux/IDLE-UTIL-kaggle-alien-v2',
        'reason': 'kernel v2 CDMA/WSD vs cosine (modelo que aprende)',
    },
    {
        'id': 'rebuild-numpy-fitz',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/rebuild-numpy-fitz-result.json'),
        'task': 'improver-termux-fast: termux/IDLE-UTIL-rebuild-numpy-fitz',
        'reason': 'rebuild NixOS com numpy+pymupdf no python3 do sistema',
    },
    {
        'id': 'escala-d320-s50-a',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/escala-d320-s50-a-modelo.json'),
        'task': 'improver-termux-fast: termux/IDLE-UTIL-gate-3x3-semente-d320',
        'reason': '2a semente d320 braco a 160k (fecha gate 3x3 se Delta<=-0,01)',
    },
    {
        'id': 'escala-d704-s50-b',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/escala-d704-s50-b-modelo.json'),
        'task': 'improver-termux-fast: termux/IDLE-UTIL-semente50-local',
        'reason': 'semente50 d704 braco b 20000 passos',
    },
    {
        'id': 'escala-d704-s50-a',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/escala-d704-s50-a-modelo.json'),
        'task': 'improver-termux-fast: termux/IDLE-UTIL-semente50-local',
        'reason': 'semente50 d704 braco a 160000 passos',
    },
    {
        'id': 'escala-1216-s42-b',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/escala-1216-s42-b-modelo.json'),
        'task': 'improver-termux-fast: termux/IDLE-UTIL-escala-1216-par',
        'reason': 'escala d1216 seed42 braco b 20000 passos',
    },
    {
        'id': 'escala-1216-s42-a',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/escala-1216-s42-a-modelo.json'),
        'task': 'improver-termux-fast: termux/IDLE-UTIL-escala-1216-par',
        'reason': 'escala d1216 seed42 braco a 160000 passos',
    },
    {
        'id': 'escala-d704-s42-b',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/escala-d704-s42-b-modelo.json'),
        'task': 'improver-termux-fast: termux/IDLE-UTIL-escala-d704-par',
        'reason': 'escala d704 seed42 braco b 20000 passos',
    },
    {
        'id': 'escala-d704-s42-a',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/escala-d704-s42-a-modelo.json'),
        'task': 'improver-termux-fast: termux/IDLE-UTIL-escala-d704-par',
        'reason': 'escala d704 seed42 braco a 160000 passos',
    },
    {
        'id': 'escala-d320-s42-b',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/escala-d320-s42-b-modelo.json'),
        'task': 'improver-termux-fast: termux/IDLE-UTIL-escala-d320-par',
        'reason': 'escala d320 seed42 braco b 20000 passos',
    },
    {
        'id': 'escala-d320-s42-a',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/escala-d320-s42-a-modelo.json'),
        'task': 'improver-termux-fast: termux/IDLE-UTIL-escala-d320-par',
        'reason': 'escala d320 seed42 braco a 160000 passos',
    },
    {
        'id': 'batch8-correcao-20k',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/batch8-correcao-modelo.json'),
        'task': 'improver-termux-fast: termux/IDLE-UTIL-batch8-20k-execucao',
        'reason': 'batch8 real 20k tokens pareados F79, gate 1,4058/0,6267',
    },
    {
        'id': 'h2-cronograma-20k',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/h2-cronograma-20k-modelo.json'),
        'task': 'improver-termux-fast: termux/IDLE-UTIL-H2-cronograma-20k',
        'reason': 'H2: cronograma 20k vs 88k, gate 1.49/1.51',
    },
    {
        'id': 'corpus150-controle-remap',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/corpus150-controle-modelo.json'),
        'task': 'improver-termux-fast: termux/IDLE-UTIL-corpus150-controle-remap',
        'reason': 'controle pareado H1: simple-full-ids 88k vs ownremap 1.5142',
    },
    {
        'id': 'corpus150-simplestories',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/corpus150-modelo.json'),
        'task': 'improver-termux-fast: termux/IDLE-UTIL-corpus150m-execucao',
        'reason': 'corpus150 150M do zero em SimpleStories: gate 1,4058/0,6267',
    },
    {
        'id': 'escada-controle-4p7m',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/escada-controle-4p7m.json'),
        'task': 'improver-termux-fast: termux/IDLE-UTIL-comparativo-4p7m-consumo',
        'reason': 'comparativo limpo 4,7M unicos, vocab32768, gate 0,02 em 3/3',
    },
    {
        'id': 'escada-fineweb-4p7m',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/escada-fineweb-4p7m.json'),
        'task': 'improver-termux-fast: termux/IDLE-UTIL-comparativo-4p7m-consumo',
        'reason': 'comparativo limpo 4,7M unicos, vocab32768, gate 0,02 em 3/3',
    },
    {
        'id': 'escada-controle-32768',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/escada-controle-32768.json'),
        'task': 'improver-termux-fast: termux/IDLE-UTIL-controle-32768-execucao',
        'reason': 'controle do grupo vocab32768 para fechar gate da escada corpus (0,02 em 3/3)',
    },
    {
        'id': 'escada-fineweb',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/escada-fineweb.json'),
        'task': 'improver-termux-fast: termux/IDLE-UTIL-escada-fineweb-execucao',
        'reason': 'escada corpus braco FineWeb-Edu vocab32768 (d192/384/768, gate 0,02 em 3/3)',
    },
    {
        'id': 'escada-controle',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/escada-controle.json'),
        'task': 'improver-termux-fast: termux/IDLE-UTIL-escada-corpus-execucao',
        'reason': 'escada corpus: escada-controle (d192/384/768, 9600 passos, gate 0,02 em 3/3)',
    },
    {
        'id': 'escada-simple',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/escada-simple.json'),
        'task': 'improver-termux-fast: termux/IDLE-UTIL-escada-corpus-execucao',
        'reason': 'escada corpus: escada-simple (d192/384/768, 9600 passos, gate 0,02 em 3/3)',
    },
    {
        'id': 'F206c-par-controle',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/f206c-modelo.json'),
        'task': 'improver-termux-fast: termux/F206c-par-controle',
        'reason': 'F206c: par de controle seed52 apos F206 gate 3/3 (1,4020/0,6350); mesmo gate 1,4021/0,6331/acumulado>=0,015',
    },
    {
        'id': 'F206-modelo-continuo',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/f206-modelo.json'),
        'task': 'improver-termux-fast: termux/F206-modelo-continuo',
        'reason': 'F206: aguardando seed51 20k passos desde F205 1,4051; gate 1,4021/0,6337/acumulado>=0,015',
    },
    {
        'id': 'F205-modelo-continuo',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/f205-modelo.json'),
        'task': 'improver-termux-fast: termux/F205-modelo-continuo',
        'reason': 'F205: aguardando seed50 20k passos desde F204 1,4069; gate 1,4039/0,6331/acumulado>=0,015',
    },
    {
        'id': 'F204-modelo-continuo',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/f204-modelo.json'),
        'task': 'improver-termux-fast: termux/F204-modelo-continuo',
        'reason': 'F204: aguardando seed49 20k passos desde F203 1,4073; gate 1,4043/0,6331/acumulado>=0,015',
    },
    {
        'id': 'F203-modelo-continuo',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/f203-modelo.json'),
        'task': 'improver-termux-fast: termux/F203-modelo-continuo',
        'reason': 'F203: aguardando seed48 20k passos desde F202 1,4088; gate 1,4058/0,6327/acumulado>=0,015',
    },
    {
        'id': 'F202-modelo-continuo',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/f202-modelo.json'),
        'task': 'improver-termux-fast: termux/F202-modelo-continuo',
        'reason': 'F202: aguardando continuacao seed47 do melhor medido F200',
    },
    {
        'id': 'F201-modelo-continuo',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/f201-modelo.json'),
        'task': 'improver-termux-fast: termux/F201-modelo-continuo',
        'reason': 'F201: aguardando continuacao seed46 do modelo real',
    },
    {
        'id': 'F143-kaggle-fix',
        'kind': 'kaggle',
        'slug': 'kuchiriel/f143-fix-path',
        'task': 'improver-termux-fast: termux/F143-calibracao-temperatura',
        'reason': 'F143 Kaggle corrigido (glob recursivo): aguardando output para comparar com gate local',
    },
    {
        'id': 'F144-kaggle-fix',
        'kind': 'kaggle',
        'slug': 'kuchiriel/f144-fix-path',
        'task': 'improver-termux-fast: termux/F144-robustez-calibracao',
        'reason': 'F144 Kaggle corrigido (glob recursivo): aguardando output para comparar com gate local',
    },
    {
        'id': 'F200-promocao-incremental',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/f200-incremental.json'),
        'task': 'improver-termux-fast: termux/F200-hipotese-promocao-incremental',
        'reason': 'F200: aguardando hipotese nova de promocao incremental',
    },
    {
        'id': 'F199-melhor-medido',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/f199-melhor.json'),
        'task': 'improver-termux-fast: termux/F199-modelo-148k',
        'reason': 'F199: aguardando modelo real 128k a partir do melhor medido',
    },
    {
        'id': 'F198b-seed43',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/f198b-seed43.json'),
        'task': 'improver-termux-fast: termux/F198-modelo-128k',
        'reason': 'F198b: aguardando rerun seed43 do modelo real',
    },
    {
        'id': 'F198-modelo-108k',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/f198-continuar.json'),
        'task': 'improver-termux-fast: termux/F198-modelo-128k',
        'reason': 'F198: aguardando modelo real F196->108k apos F197 reprovado',
    },
    {
        'id': 'F197-modelo-104k',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/f197-continuar.json'),
        'task': 'improver-termux-fast: termux/F197-modelo-104k',
        'reason': 'F197: aguardando continuacao do modelo real F196->108k',
    },
    {
        'id': 'F196-modelo-real-lr1e5',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/f196-continuar.json'),
        'task': 'improver-termux-fast: termux/F196-modelo-real-lr-baixo',
        'reason': 'F196: aguardando continuacao do modelo real com LR 1e-5',
    },
    {
        'id': 'F195-modelo-real',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/f195-continuar.json'),
        'task': 'improver-termux-fast: termux/F195-continuar-modelo-real',
        'reason': 'F195: aguardando continuacao do checkpoint real',
    },
    {
        'id': 'F190-atencao-profundidade',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/f190-atencao.json'),
        'task': 'improver-termux-fast: termux/F190-atencao-profundidade',
        'reason': 'F190: aguardando 6 bracos (atencao comum vs vis por profundidade)',
    },
    {
        'id': 'F143-local',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/f143-local.json'),
        'task': 'improver-termux-fast: termux/F143-calibracao-temperatura',
        'reason': 'F143: aguardando migracao local',
    },
    {
        'id': 'F144-local',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/f144-local.json'),
        'task': 'improver-termux-fast: termux/F144-robustez-calibracao',
        'reason': 'F144: aguardando migracao local',
    },
    {
        'id': 'F172-tag-revelacao',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/f172-reveal.json'),
        'task': 'improver-termux-fast: termux/F172-tag-revelacao',
        'reason': 'F172: aguardando revelacao dos 15 pares e metricas do modelo curto',
    },
    {
        'id': 'F171-quant-tag-cega',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/f171-quant.json'),
        'task': 'improver-termux-fast: termux/F171-comparativo-quantizacao',
        'reason': 'F171: aguardando 15 pares cegos (FP32 vs ternario) e metricas',
    },
    {
        'id': 'F170-humano-tags',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/f170-samples.json'),
        'task': 'improver-termux-fast: termux/F170-humano-tag-avaliacao',
        'reason': 'F170: aguardando 30 amostras e metricas para o /lab',
    },
    {
        'id': 'F169-janelas-distribuidas',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/f169-janelas.json'),
        'task': 'improver-termux-fast: termux/F169-janelas-distribuidas',
        'reason': 'F169: aguardando local vs distribuido (3 tamanhos, 240 passos)',
    },
    {
        'id': 'F168-dedup-variantes',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/f168-dedup.json'),
        'task': 'improver-termux-fast: termux/F168-corpus-dedup-variantes',
        'reason': 'F168: aguardando 3 corpora × 2 braços (960 passos, seed42)',
    },
    {
        'id': 'F167-escala-parametros',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/f167-escala.json'),
        'task': 'improver-termux-fast: termux/F167-corpus-escala-parametros',
        'reason': 'F167: aguardando 12 bracos (d704/960/1216 × seed42/43 × controle/binario)',
    },
    {
        'id': 'F166-corpus-mais-passos',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/f166-corpus.json'),
        'task': 'improver-termux-fast: termux/F166-corpus-mais-passos',
        'reason': 'F166: aguardando 12 braços (3 tamanhos × 2 sementes × 2 condições)',
    },
    {
        'id': 'F160-posicao4096',
        'kind': 'files3',
        'paths': [str(HERE / f'work/hybrid/f160-{m}.json')
                  for m in ('learned', 'rope', 'alibi')],
        'blocked': str(HERE / 'work/hybrid/f160-blocked.json'),
        'task': 'improver-termux-fast: termux/F160-posicao-4096',
        'reason': 'F160: aguardando 3 bracos em seq4096',
    },
    {
        'id': 'F144-robustez',
        'kind': 'kaggle',
        'slug': 'kuchiriel/f144-robustez',
        'task': 'improver-termux-fast: termux/F144-robustez-calibracao',
        'reason': ('F144 CONCLUIDO: ler f144-robustez.json (seed43, sem scheduled sampling, '
                   '3 tamanhos pareados) e aplicar gate PRE-REGISTRADO em '
                   'docs/f144-robustez-pre-registro-2026-11-28.md. Nao renegociar.'),
    },
    {
        'id': 'F143-calibracao-v2',
        'kind': 'kaggle',
        'slug': 'kuchiriel/f143-calibracao-v2',
        'task': 'improver-termux-fast: termux/F143-calibracao-temperatura',
        'reason': ('F143 CONCLUIDO: ler f143-calibracao.json (corpus SimpleStories remap top-10000, '
                   '3 tamanhos pareados, 9600 passos) e aplicar gate PRE-REGISTRADO em '
                   'docs/alien-fronteira-resultado-2026-11-28.md: ECE<=base-0,01 e '
                   'val_loss<=base+0,02 e acc>=base-0,01 em todos; temperatura so no val. '
                   'Nao renegociar gate do beta-anchor reprovado. Arquivar/enfileirar F144.'),
    },
    {
        'id': 'F156-elastic',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/f156-elastic-s42.json'),
        'task': 'improver-termux-fast: termux/F156-elastic-gate',
        'reason': ('F156 ELASTIC CONCLUIDO: ler val_loss/acc/VRAM/tempo do JSON e aplicar gate '
                   'pre-registrado em docs/f156-elastic-gate-pre-registro-2026-11-28.md: '
                   'val<=1,6782 (controle F129 1,6982) e acc>=0,5560; custo >25% sem ganho '
                   'primario = nao util. Sem renegociar gate; arquivar e enfileirar F157/F159.'),
    },
    {
        'id': 'F154-H1',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/f154-capacity-s42.json'),
        'task': 'improver-termux-fast: termux/F154-H1-capacidade',
        'reason': ('F154 CONCLUIDO: val_loss 1,7044 / acc 0,5647 / perplexity 5,498 / '
                   'VRAM 4,555 GB / 7276,1 s / d1408 / 19.660.800 tokens. Gate H1 '
                   '(val<=1,6782 vs controle F129 1,6982) NAO PASSOU: 1,7044 e piora '
                   '0,0062 nat. Sem renegociacao; H1 completo (1B tokens unicos) '
                   'segue pendente como tarefa separada.'),
    },
    {
        'id': 'KAGGLE-BETA-ANCHOR',
        'kind': 'kaggle',
        'slug': 'kuchiriel/kaggle-beta-anchor',
        'task': 'improver-termux-fast: termux/F143-alien-calibracao',
        'reason': ('KAGGLE CONCLUIDO (3 tamanhos): val(d1) piora +0,0729/+0,0714/+0,0726 e '
                   'val(d4) +0,1642/+0,1641/+0,1628; ECE 0,0062->0,0042 etc; acc=0 em '
                   'todos (corpus deterministico). Gate original REPROVADO de novo. '
                   'Nova hipotese F143 pre-registrada em '
                   'docs/alien-fronteira-resultado-2026-11-28.md antes de qualquer treino.'),
    },
    # (01/12 10:46Z) Kaggle nas DUAS contas — In-Place TTT v4 (2604.06169),
    # gate pre-registrado val <= controle-0,0024 em >=2/3 escalas, pareado.
    {
        'id': 'kaggle-ttt-v4-kuchiriel',
        'kind': 'kaggle',
        'account': 'kuchiriel',
        'slug': 'kuchiriel/alien-inplace-ttt-v4',
        'task': 'improver-termux-fast: termux/IDLE-UTIL-kaggle-ttt-v4',
        'reason': 'In-Place TTT (2604.06169) update da projecao final; 3 escalas pareadas',
    },
    {
        'id': 'kaggle-ttt-v4-magbeatles',
        'kind': 'kaggle',
        'account': 'magbeatles',
        'slug': 'magbeatles/alien-inplace-ttt-v4',
        'task': 'improver-termux-fast: termux/IDLE-UTIL-kaggle-ttt-v4',
        'reason': 'replicacao independente do TTT v4 na 2a conta (byte-identico esperado)',
    },
    # (01/12 10:48Z) depth v5 — lacuna 'draft/depth' do alien-lacuna,
    # orçamento pareado (150 updates), gate val(k=4)<=val(k=1)-0,0024 em 2/3.
    {
        'id': 'kaggle-depth-v5-kuchiriel',
        'kind': 'kaggle',
        'account': 'kuchiriel',
        'slug': 'kuchiriel/alien-depth-v5-equal-budget',
        'task': 'improver-termux-fast: termux/IDLE-UTIL-kaggle-depth-v5',
        'reason': 'ablacao de depth (k=1 vs k=4) com updates pareados, 3 escalas',
    },
    {
        'id': 'kaggle-depth-v5-magbeatles',
        'kind': 'kaggle',
        'account': 'magbeatles',
        'slug': 'magbeatles/alien-depth-v5-equal-budget',
        'task': 'improver-termux-fast: termux/IDLE-UTIL-kaggle-depth-v5',
        'reason': 'replicacao independente da ablacao depth na 2a conta',
    },
    # (01/12 10:49Z) GPU nao parada: 4a semente d1216 (consolidacao estatistica
    # do gate 1.4058/0.6267). 160k = 40,96M tokens pareados. Smoke 2 passos OK.
    {
        'id': 'escala-1216-s53-a',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/escala-1216-s53-a-modelo.json'),
        'task': 'improver-termux-fast: termux/IDLE-UTIL-d1216-s53-veredito',
        'reason': '4a semente d1216 160k pareado — consolidacao do gate (3/3 -> 4/4)',
    },
    {
        'id': 'accordion-fixed-prefix-s50',
        'kind': 'file',
        'path': str(HERE / 'work/hybrid/accordion-fixed-prefix-s50-modelo.json'),
        'task': 'improver-termux-fast: termux/IDLE-UTIL-accordion-s50-veredito',
        'reason': ('PRE-REGISTRO ai-mesh/docs/hipotese-accordion-fixed-prefix-2026-12-01.md: '
                   'fixed-prefix layer looping (Accordion 2610.32492) com zero-init residual gates; '
                   'controle pareado vs loop_full s50 (1,3816/0,6278), 160k/40,96M tokens, '
                   'gate val <= controle - 0,0024 em >=2/3 sementes. '
                   'Gate promocional 1,4058/0,6267 INALTERADO. Treino ainda NAO lançado.'),
    },
    # (01/12 10:53Z) replicacao de semente (v6) — mantem as 2 contas ocupadas
    # e mede variancia do gate CDMA (nao e' promocao).
    {
        'id': 'kaggle-v6-kuchiriel',
        'kind': 'kaggle', 'account': 'kuchiriel',
        'slug': 'kuchiriel/alien-cdma-v6-seed123',
        'task': 'improver-termux-fast: termux/IDLE-UTIL-kaggle-v6',
        'reason': 'replicacao seed123 do CDMA v3 — variancia do gate',
    },
    {
        'id': 'kaggle-v6-magbeatles',
        'kind': 'kaggle', 'account': 'magbeatles',
        'slug': 'magbeatles/alien-cdma-v6-seed123',
        'task': 'improver-termux-fast: termux/IDLE-UTIL-kaggle-v6',
        'reason': 'replicacao independente seed123 na 2a conta',
    },
    # (01/12 11:55Z) Kaggle v9 seed777 — replicação de semente nas DUAS contas,
    # gate pre-registrado val <= controle-0,0024 em 2/3 escalas, pareado.
    {
        'id': 'kaggle-v9-kuchiriel',
        'kind': 'kaggle',
        'account': 'kuchiriel',
        'slug': 'kuchiriel/alien-cdma-v9-seed777',
        'task': 'improver-termux-fast: termux/IDLE-UTIL-kaggle-v9',
        'reason': 'replicacao CDMA seed777 — variancia do gate entre sementes',
    },
    {
        'id': 'kaggle-v9-magbeatles',
        'kind': 'kaggle',
        'account': 'magbeatles',
        'slug': 'magbeatles/alien-cdma-v9-seed777',
        'task': 'improver-termux-fast: termux/IDLE-UTIL-kaggle-v9',
        'reason': 'replicacao independente seed777 na 2a conta',
    },
]


def run(cmd: list[str], timeout: int = 60) -> tuple[int, str]:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout or r.stderr).strip()
    except subprocess.TimeoutExpired:
        return 124, 'timeout'


def phone(*args: str) -> tuple[int, str]:
    # SSH remoto junta os args numa linha de shell: sem shlex.quote,
    # parenteses/- em reason viram syntax error (medido 11:24Z, rc=2).
    import shlex
    cmd = ['ssh', '-o', 'ConnectTimeout=6', '-o', 'BatchMode=yes',
           # (01/12 10:22Z) sshd do Termux escuta 22, NAO 8022 (medido)
           '-i', str(HERE / '.ssh/id_ed25519'), '-p', '22', PHONE, '--'] + [shlex.quote(a) for a in args]
    return run(cmd, 45)


def kaggle(account: str, *args: str) -> tuple[int, str]:
    return run([str(HERE / 'bin/kaggle-conta'), account] + list(args))


def ts() -> str:
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


def ping(text: str, kind: str = 'msg') -> tuple[str, str]:
    """Publica no bus E injeta na sessao do dono pelo direct-msg.

    O plugin consome direct-msg.jsonl no idle e injeta com synthetic —
    mesmo caminho usado pelo auto-wake. Texto curto, sessionID explicito.
    """
    _, bus = phone(BUS, text[:1200], '--kind', 'status')
    rc, dm = phone(DIRECT, MY_SID, text[:800], '--kind', kind,
                   '--from', 'poller-async')
    return bus[:120], f'rc={rc} {dm[:120]}'


def f202_summary() -> str:
    p = HERE / 'work/hybrid/f202-modelo.json'
    if not p.exists():
        return 'F202: JSON ainda nao existe (treino seed47 em curso)'
    try:
        d = json.loads(p.read_text(encoding='utf-8'))
        ok = (d['val_loss'] <= 1.4088 and d['acc'] >= 0.6315
              and 1.4258 - d['val_loss'] >= 0.015)
        melhor = d['val_loss'] <= 1.4108 and d['acc'] >= 0.6315
        return (f"F202 MODELO REAL seed47: val={d['val_loss']} acc={d['acc']} "
                f"tokens/s={d['tokens_per_second']} VRAM={d['peak_vram_bytes']} "
                + ('GATE PASSOU — novo baseline promovido' if ok else
                   ('GATE NAO PASSOU, mas novo melhor medido (nao promovido)' if melhor
                    else 'GATE NAO PASSOU — F200 segue melhor medido; sem renegociar')))
    except Exception as e:
        return f'F202: falha no gate: {type(e).__name__}: {e}'


def f201_summary() -> str:
    p = HERE / 'work/hybrid/f201-modelo.json'
    if not p.exists():
        return 'F201: JSON ainda nao existe (treino seed46 em curso)'
    try:
        d = json.loads(p.read_text(encoding='utf-8'))
        ok = (d['val_loss'] <= 1.4104 and d['acc'] >= 0.6299
              and 1.4258 - d['val_loss'] >= 0.015)
        # F200 e' o melhor medido atual (1,4108/0,6315) — F199 1,4134 era
        # o baseline da frente, nao o recorde comparativo.
        melhor = d['val_loss'] <= 1.4108 and d['acc'] >= 0.6315
        return (f"F201 MODELO REAL seed46: val={d['val_loss']} acc={d['acc']} "
                f"tokens/s={d['tokens_per_second']} VRAM={d['peak_vram_bytes']} "
                + ('GATE PASSOU — novo baseline promovido' if ok else
                   ('GATE NAO PASSOU, mas novo melhor medido (nao promovido)' if melhor
                    else 'GATE NAO PASSOU — sem renegociar')))
    except Exception as e:
        return f'F201: falha no gate: {type(e).__name__}: {e}'


def f200_summary() -> str:
    p = HERE / 'work/hybrid/f200-incremental.json'
    if not p.exists():
        return 'F200: JSON ainda nao existe (treino da hipotese incremental em curso)'
    try:
        d = json.loads(p.read_text(encoding='utf-8'))
        ok = (d['val_loss'] <= 1.4104 and d['acc'] >= 0.6299
              and 1.4258 - d['val_loss'] >= 0.015)
        return (f"F200 HIPOTESE NOVA: val={d['val_loss']} acc={d['acc']} "
                f"acumulado={round(1.4258 - d['val_loss'], 4)} "
                f"tokens/s={d['tokens_per_second']} VRAM={d['peak_vram_bytes']} "
                + ('GATE NOVO PASSOU — novo baseline promovido' if ok
                   else 'GATE NOVO NAO PASSOU — melhor medido, sem renegociar antigos'))
    except Exception as e:
        return f'F200: falha no gate: {type(e).__name__}: {e}'


def f199_summary() -> str:
    p = HERE / 'work/hybrid/f199-melhor.json'
    if not p.exists():
        return 'F199: JSON ainda nao existe (treino do melhor medido em curso)'
    try:
        d = json.loads(p.read_text(encoding='utf-8'))
        ok = d['val_loss'] <= 1.3977 and d['acc'] >= 0.6292
        melhor = d['val_loss'] <= 1.4177 and d['acc'] >= 0.6292
        return (f"F199 MODELO REAL 128k: val={d['val_loss']} acc={d['acc']} "
                f"tokens/s={d['tokens_per_second']} VRAM={d['peak_vram_bytes']} "
                + ('GATE PASSOU (novo baseline promovido)' if ok else
                   ('GATE NAO PASSOU, mas novo melhor medido (nao promovido)' if melhor
                    else 'GATE NAO PASSOU — F198b segue melhor medido; sem renegociar')))
    except Exception as e:
        return f'F199: falha no gate: {type(e).__name__}: {e}'


def f198b_summary() -> str:
    p = HERE / 'work/hybrid/f198b-seed43.json'
    if not p.exists():
        return 'F198b: JSON ainda nao existe (rerun seed43 em curso)'
    try:
        d = json.loads(p.read_text(encoding='utf-8'))
        ok = d['val_loss'] <= 1.4058 and d['acc'] >= 0.6267
        novo_melhor = d['val_loss'] <= 1.4258 and d['acc'] >= 0.6267
        return (f"F198b MODELO REAL seed43: val={d['val_loss']} acc={d['acc']} "
                f"tokens/s={d['tokens_per_second']} VRAM={d['peak_vram_bytes']} "
                + ('GATE PASSOU (novo melhor promovido)' if ok else
                   ('GATE PRIMARIO NAO PASSOU, mas NOVO MELHOR MEDIDO (nao promovido)' if novo_melhor
                    else 'GATE NAO PASSOU — F196 segue melhor; sem renegociar')))
    except Exception as e:
        return f'F198b: falha no gate: {type(e).__name__}: {e}'


def f198_summary() -> str:
    p = HERE / 'work/hybrid/f198-continuar.json'
    if not p.exists():
        return 'F198: JSON ainda nao existe (treino do modelo real em curso)'
    try:
        d = json.loads(p.read_text(encoding='utf-8'))
        ok = d['val_loss'] <= 1.4058 and d['acc'] >= 0.6267
        return (f"F198 MODELO REAL (F196->108k): val={d['val_loss']} acc={d['acc']} "
                f"tokens/s={d['tokens_per_second']} VRAM={d['peak_vram_bytes']} "
                + ('GATE PASSOU (novo melhor)' if ok
                   else 'GATE NAO PASSOU — F196 segue melhor; sem renegociar'))
    except Exception as e:
        return f'F198: falha no gate: {type(e).__name__}: {e}'


def f197_summary() -> str:
    p = HERE / 'work/hybrid/f197-continuar.json'
    if not p.exists():
        return 'F197: JSON ainda nao existe (treino do modelo real em curso)'
    try:
        d = json.loads(p.read_text(encoding='utf-8'))
        ok = d['val_loss'] <= 1.4058 and d['acc'] >= 0.6267
        return (f"F197 MODELO REAL (F196->108k): val={d['val_loss']} acc={d['acc']} "
                f"tokens/s={d['tokens_per_second']} VRAM={d['peak_vram_bytes']} "
                + ('GATE PASSOU (novo melhor)' if ok
                   else 'GATE NAO PASSOU — F196 segue como melhor; sem renegociar'))
    except Exception as e:
        return f'F197: falha no gate: {type(e).__name__}: {e}'


def f196_summary() -> str:
    p = HERE / 'work/hybrid/f196-continuar.json'
    if not p.exists():
        return 'F196: JSON ainda nao existe (treino do modelo real em curso)'
    try:
        d = json.loads(p.read_text(encoding='utf-8'))
        ok = d['val_loss'] <= 1.4589 and d['acc'] >= 0.6050
        better_f52 = d['val_loss'] <= 1.4859 and d['acc'] >= 0.6128
        return (f"F196 MODELO REAL LR=1e-5 (F52->88k): val={d['val_loss']} acc={d['acc']} "
                f"tokens/s={d['tokens_per_second']} VRAM={d['peak_vram_bytes']} "
                + ('GATE PASSOU (bateu F79)' if ok else
                   ('melhorou F52 mas nao bateu F79' if better_f52 else 'GATE NAO PASSOU — sem renegociar')))
    except Exception as e:
        return f'F196: falha no gate: {type(e).__name__}: {e}'


def f195_summary() -> str:
    p = HERE / 'work/hybrid/f195-continuar.json'
    if not p.exists():
        return 'F195: JSON ainda nao existe (treino do modelo real em curso)'
    try:
        d = json.loads(p.read_text(encoding='utf-8'))
        ok = d['val_loss'] <= 1.4589 and d['acc'] >= 0.6050
        return (f"F195 MODELO REAL (F52->88k): val={d['val_loss']} acc={d['acc']} "
                f"tokens/s={d['tokens_per_second']} VRAM={d['peak_vram_bytes']} "
                f"checkpoint={d['checkpoint']}. "
                + ('GATE PASSOU (bateu F79 1,4789)' if ok
                   else 'GATE NAO PASSOU — sem renegociar; F79/F52 seguem'))
    except Exception as e:
        return f'F195: falha no gate: {type(e).__name__}: {e}'


def f190_summary() -> str:
    p = HERE / 'work/hybrid/f190-atencao.json'
    if not p.exists():
        return 'F190: JSON ainda nao existe'
    try:
        rows = json.loads(p.read_text(encoding='utf-8'))['results']
        parts, ok = [], True
        for r in rows:
            c, b = r['control'], r['bias']
            dv = round(b['val_loss'] - c['val_loss'], 4)
            da = round(b['acc'] - c['acc'], 4)
            extra = round(100 * (b['params'] - c['params']) / max(c['params'], 1), 2)
            good = dv <= -0.02 and da >= -0.01 and extra < 25
            ok = ok and good
            parts.append(f"d{r['d']} dval={dv:+.4f} dacc={da:+.4f} ECE={b['ece']} "
                         f"extra={extra}% VRAM={b['vram']} s={b['seconds']}")
        return ('F190 MEDIDO (atencao + vis de profundidade, gate pre-registrado): '
                + ' | '.join(parts)
                + ('. GATE PASSOU' if ok else '. GATE NAO PASSOU — sem renegociar'))
    except Exception as e:
        return f'F190: falha no gate: {type(e).__name__}: {e}'


def f143_local_summary() -> str:
    p = HERE / 'work/hybrid/f143-local.json'
    if not p.exists():
        return 'F143-local: JSON ainda nao existe'
    try:
        rows = json.loads(p.read_text(encoding='utf-8'))['results']
        ctrl = {r['d']: r for r in rows if not r['anchored']}
        anch = {r['d']: r for r in rows if r['anchored']}
        parts, ok = [], True
        for dim in sorted(ctrl):
            c, a = ctrl[dim], anch[dim]
            de = round(a['before']['ece'] - c['before']['ece'], 4)
            dv = round(a['before']['val_loss'] - c['before']['val_loss'], 4)
            da = round(a['before']['acc'] - c['before']['acc'], 4)
            good = de <= -0.01 and dv <= 0.02 and da >= -0.01
            ok = ok and good
            parts.append(f"d{dim} dECE={de:+.4f} dval={dv:+.4f} dacc={da:+.4f}")
        return ('F143 LOCAL (GPU host, gate original): ' + ' | '.join(parts)
                + ('. GATE PASSOU' if ok else '. GATE NAO PASSOU'))
    except Exception as e:
        return f'F143-local: falha no gate: {type(e).__name__}: {e}'


def f144_local_summary() -> str:
    p = HERE / 'work/hybrid/f144-local.json'
    if not p.exists():
        return 'F144-local: JSON ainda nao existe'
    try:
        rows = json.loads(p.read_text(encoding='utf-8'))['results']
        ctrl = {r['d']: r for r in rows if not r['anchored']}
        anch = {r['d']: r for r in rows if r['anchored']}
        parts, ok = [], True
        for dim in sorted(ctrl):
            c, a = ctrl[dim]['before'], anch[dim]['before']
            dv = round(a['val_loss'] - c['val_loss'], 4)
            da = round(a['acc'] - c['acc'], 4)
            good = dv <= 0.02 and da >= -0.01
            ok = ok and good
            parts.append(f"d{dim} dval={dv:+.4f} dacc={da:+.4f}")
        return ('F144 LOCAL (GPU host, seed43, gate original): ' + ' | '.join(parts)
                + ('. GATE PASSOU' if ok else '. GATE NAO PASSOU'))
    except Exception as e:
        return f'F144-local: falha no gate: {type(e).__name__}: {e}'


def f143_summary(out: Path, fname: str = 'f143-calibracao.json', label: str = 'F143') -> str:
    """Le o JSON medido e aplica o gate PRE-REGISTRADO (sem renegociar)."""
    p = out / fname
    if not p.exists():
        return f'{label}: JSON de resultado NAO encontrado -- medicao pendente.'
    try:
        d = json.loads(p.read_text(encoding='utf-8'))
        rows = d['results']
        ctrl = {r['d']: r for r in rows if not r['anchored']}
        anch = {r['d']: r for r in rows if r['anchored']}
        parts = []
        ok = True
        for dim in sorted(ctrl):
            c, a = ctrl[dim], anch[dim]
            de = round(a['before']['ece'] - c['before']['ece'], 4)
            dv = round(a['before']['val_loss'] - c['before']['val_loss'], 4)
            da = round(a['before']['acc'] - c['before']['acc'], 4)
            passed = de <= -0.01 and dv <= 0.02 and da >= -0.01
            ok = ok and passed
            parts.append(f"d={dim}: dECE={de:+.4f} dval={dv:+.4f} dacc={da:+.4f} "
                         f"T={a['T']} ECEpos={a['after_temperature']['ece']} "
                         f"{'PASSA' if passed else 'NAO PASSA'}")
        return (f'{label} MEDIDO (corpus SimpleStories remap top-10000, 3 tamanhos, 9600 passos): '
                + ' | '.join(parts)
                + ('. GATE PRE-REGISTRADO PASSOU' if ok else '. GATE PRE-REGISTRADO NAO PASSOU — hipotese nao promovida, sem renegociar'))
    except Exception as e:
        return f'{label}: JSON presente mas falha ao aplicar gate: {type(e).__name__}: {e}'


def f172_summary() -> str:
    p = HERE / 'work/hybrid/f172-reveal.json'
    if not p.exists():
        return 'F172: JSON de revelacao ainda nao existe'
    try:
        d = json.loads(p.read_text(encoding='utf-8'))
        m, n = d['model'], len(d.get('pares', []))
        return (f'F172 REVELADO: {n}/15 pares A=FP32/B=ternario; modelo curto '
                f"val={m['val_loss']} acc={m['acc']}; tags disponiveis="
                f"{d.get('tags_disponiveis', 0)}/30 -> gate de analise "
                f"{'AVALIADO' if d.get('concordancia') is not None else 'NAO AVALIADO (sem exportacao do navegador)'}")
    except Exception as e:
        return f'F172: falha ao ler revelacao: {type(e).__name__}: {e}'


def f171_summary() -> str:
    p = HERE / 'work/hybrid/f171-quant.json'
    if not p.exists():
        return 'F171: JSON de amostras ainda nao existe'
    try:
        d = json.loads(p.read_text(encoding='utf-8'))
        n = len(d.get('samples', []))
        metrics = ' | '.join(f"d{r['d']} dval={round(r['ternary']['val_loss'] - r['control']['val_loss'], 4)} "
                             f"dacc={round(r['ternary']['acc'] - r['control']['acc'], 4)}"
                             for r in d['runs'])
        ok = n == 30 and all(r['ternary']['acc'] > 0 for r in d['runs'])
        return (f'F171 MEDIDO (tag cega, rotulo oculto no /lab): {n}/30 amostras; {metrics}. '
                + ('ENTREGAVAL OK' if ok else 'ENTREGAVAL INCOMPLETO'))
    except Exception as e:
        return f'F171: falha ao ler amostras: {type(e).__name__}: {e}'


def f170_summary() -> str:
    p = HERE / 'work/hybrid/f170-samples.json'
    if not p.exists():
        return 'F170: JSON de amostras ainda nao existe'
    try:
        d = json.loads(p.read_text(encoding='utf-8'))
        runs = d['runs']
        n = sum(len(r['samples']) for r in runs)
        metrics = ' | '.join(f"d{r['d']} val={r['val_loss']} acc={r['acc']}" for r in runs)
        ok = n == 30 and all(r['acc'] > 0 for r in runs)
        return (f'F170 MEDIDO: {n}/30 amostras exportadas para /lab; {metrics}. '
                + ('ENTREGAVAL OK' if ok else 'ENTREGAVAL INCOMPLETO'))
    except Exception as e:
        return f'F170: falha ao ler amostras: {type(e).__name__}: {e}'


def f169_summary() -> str:
    p = HERE / 'work/hybrid/f169-janelas.json'
    if not p.exists():
        return 'F169: JSON ainda nao existe'
    try:
        rows = json.loads(p.read_text(encoding='utf-8'))['results']
        parts, ok = [], True
        for r in rows:
            for s in ('local', 'distribuido'):
                c, b = r[s]['control'], r[s]['binary']
                dv = round(b['val_loss'] - c['val_loss'], 4)
                da = round(b['acc'] - c['acc'], 4)
                good = dv <= 0.02 and da >= -0.01
                ok = ok and good
                parts.append(f"{s[:5]}/d{r['d']} {dv:+.4f}/{da:+.4f}")
        return ('F169 MEDIDO (240 passos, mesmo corpus 210M): ' + ' | '.join(parts)
                + ('. GATE DISTRIBUIDO 3/3 PASSOU' if ok else '. GATE NAO PASSOU — sem renegociar'))
    except Exception as e:
        return f'F169: falha ao aplicar gate: {type(e).__name__}: {e}'


def f168_summary() -> str:
    p = HERE / 'work/hybrid/f168-dedup.json'
    if not p.exists():
        return 'F168: JSON ainda nao existe'
    try:
        rows = json.loads(p.read_text(encoding='utf-8'))['results']
        parts, ok = [], True
        for r in rows:
            dv = round(r['binary']['val_loss'] - r['control']['val_loss'], 4)
            da = round(r['binary']['acc'] - r['control']['acc'], 4)
            good = dv <= 0.02 and da >= -0.01
            ok = ok and good
            parts.append(f"{r['corpus']} {dv:+.4f}/{da:+.4f}")
        return ('F168 MEDIDO (3 corpora, 960 passos, seed42): ' + ' | '.join(parts)
                + ('. GATE 3/3 PASSOU' if ok else '. GATE NAO PASSOU — sem renegociar'))
    except Exception as e:
        return f'F168: falha ao aplicar gate: {type(e).__name__}: {e}'


def f167_summary() -> str:
    p = HERE / 'work/hybrid/f167-escala.json'
    if not p.exists():
        return 'F167: JSON ainda nao existe'
    try:
        rows = json.loads(p.read_text(encoding='utf-8'))['results']
        parts, ok = [], True
        for seed in (42, 43):
            for dim in (704, 960, 1216):
                r = next(x for x in rows if x['seed'] == seed and x['d'] == dim)
                dv = round(r['binary']['val_loss'] - r['control']['val_loss'], 4)
                da = round(r['binary']['acc'] - r['control']['acc'], 4)
                good = dv <= 0.02 and da >= -0.01
                ok = ok and good
                parts.append(f's{seed}/d{dim} {dv:+.4f}/{da:+.4f} '
                             f'VRAM={r["binary"]["vram"]}s')
        return ('F167 MEDIDO (GPU, 960 passos, 20M ids): ' + ' | '.join(parts)
                + ('. GATE PASSOU' if ok else '. GATE NAO PASSOU — sem renegociar'))
    except Exception as e:
        return f'F167: falha ao aplicar gate: {type(e).__name__}: {e}'


def f166_summary() -> str:
    p = HERE / 'work/hybrid/f166-corpus.json'
    if not p.exists():
        return 'F166: JSON ainda nao existe'
    try:
        d = json.loads(p.read_text(encoding='utf-8'))
        rows = d['results']
        parts, ok = [], True
        for seed in (42, 43):
            for dim in (192, 384, 768):
                r = next(x for x in rows if x['seed'] == seed and x['d'] == dim)
                dv = round(r['binary']['val_loss'] - r['control']['val_loss'], 4)
                da = round(r['binary']['acc'] - r['control']['acc'], 4)
                p = dv <= 0.02 and da >= -0.01
                ok = ok and p
                parts.append(f's{seed}/d{dim} {dv:+.4f}/{da:+.4f}')
        return ('F166 MEDIDO (960 passos, corpus dedup8 20M, 2 sementes): '
                + ' | '.join(parts)
                + ('. GATE 3/3x2 PASSOU' if ok else '. GATE NAO PASSOU — sem renegociar'))
    except Exception as e:
        return f'F166: falha ao aplicar gate: {type(e).__name__}: {e}'


def f160_summary() -> str:
    base = HERE / 'work/hybrid'
    if (base / 'f160-blocked.json').exists():
        return ('F160 BLOQUEADO por VRAM: smoke seq=4096 falhou; gate F98 NAO aplicado '
                '(nao e reprovacao). Ver f160-run.log.')
    vals = {}
    for m in ('learned', 'rope', 'alibi'):
        p = base / f'f160-{m}.json'
        if not p.exists():
            return 'F160: faltando braço ' + m
        try:
            vals[m] = json.loads(p.read_text(encoding='utf-8'))
        except Exception as e:
            return f'F160: JSON invalido de {m}: {e}'
    b = vals['learned']
    parts = []
    ok = True
    for m in ('rope', 'alibi'):
        dv = round(vals[m]['val_loss'] - b['val_loss'], 4)
        da = round(vals[m]['acc'] - b['acc'], 4)
        p = dv <= -0.02 and da >= -0.01
        ok = ok and p
        parts.append(f"{m}: dval={dv:+.4f} dacc={da:+.4f} VRAM={vals[m]['vram_bytes']} "
                     f"s={vals[m]['seconds']} {'PASSA' if p else 'NAO PASSA'}")
    return ('F160 MEDIDO em seq=4096 (4800 passos, d384, 19,66M tokens, seed42; '
            'threshold absoluto 1,6749 de F98 NAO comparavel nesta escala): '
            + ' | '.join(parts)
            + ('. GATE RELATIVO PASSOU' if ok else '. GATE RELATIVO NAO PASSOU'))


def write_live(done: set) -> None:
    """Estado maquina legivel para o /lab mostrar o que roda onde."""
    def tail_step(name: str) -> dict:
        p = HERE / 'work/hybrid' / f'{name}-run.log'
        if not p.exists():
            return {'log': 'ausente'}
        lines = p.read_text(errors='ignore').splitlines()[-1:] or ['']
        try:
            r = json.loads(lines[0])
            return {'step': r.get('step'), 'loss': r.get('loss'),
                    'seed': r.get('seed'), 'd': r.get('d')}
        except Exception:
            return {'tail': lines[0][:160]}
    jobs = []
    for job in JOBS:
        jobs.append({'id': job['id'],
                     'done': job['id'] in done,
                     'kaggle': STATUS_SEEN.get(job['id'], ''),
                     'file': bool(Path(job.get('path', '')).exists()) if job.get('path') else None})
    live = {'ts': ts(), 'epoch': int(time.time()), 'jobs': jobs,
            'local': {'f166': Path(HERE / 'work/hybrid/f166-corpus.json').exists(),
                      'f167': tail_step('f167'), 'f168': tail_step('f168'),
                      'f160': tail_step('f160')},
            'queue': str(HERE / 'work/hybrid/async-events.jsonl')}
    p = HERE / 'work/hybrid/live-status.json'
    p.write_text(json.dumps(live, ensure_ascii=False, indent=2), encoding='utf-8')


def record(fh, rec: dict) -> None:
    fh.write(json.dumps(rec, ensure_ascii=False) + '\n')
    fh.flush()


STATUS_SEEN: dict[str, str] = {}
STATUS_SINCE: dict[str, float] = {}
STUCK_WARNED: set[str] = set()
LAST_BEAT = 0.0
LAST_PING = 0.0


def main() -> None:
    global LAST_BEAT, LAST_PING
    EVENTS.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if EVENTS.exists():
        for line in EVENTS.read_text(errors='ignore').splitlines():
            try:
                rec = json.loads(line)
                # job fechado = complete rc==0 OU complete com bus publicado
                # (o rc=3 de "claimed nao encontrada" e esperado quando a
                # tarefa esta na fila; o numero ja foi para o #144).
                if rec.get('event') == 'complete' and (rec.get('rc') == 0 or rec.get('bus')):
                    done.add(rec.get('id'))
            except Exception:
                pass
    with EVENTS.open('a', encoding='utf-8') as f:
        record(f, {'event': 'start_v3', 'ts': ts(), 'jobs': len(JOBS)})
    while True:
        # (01/12 10:52Z) DESPACHANTE DE HARDWARE — regra do dono: NUNCA parado.
        # Mede GPU/CPU/quota Kaggle e lanca experimentos pre-registrados quando livre.
        try:
            rc_d, out_d = run([sys.executable, str(HERE / "projects/nixos-ai/scripts/hardware-dispatch.py")], 180)
            if rc_d != 0:
                print("  AVISO hardware-dispatch rc=%s %s" % (rc_d, (out_d or "")[:100]))
        except Exception as _e:
            print("  AVISO hardware-dispatch exc=%s" % str(_e)[:100])
        # self-watch runner (30/11 10:15Z): watcher parou as 07:28Z e nada mais
        # acordava a sessao. Roda a cada ciclo (~60s) via SSH no celular.
        try:
            phone("/data/data/com.termux/files/home/bin/self-watch", "run")
            # (01/12 10:11Z) PONTE DEFINITIVA: o self-watch escreve no direct-msg do HOST;
            # a sessao do celular le o dela. Reenvia qualquer mensagem nova por CLI local
            # (wake-cli-bridge -> opencode -s <SID> --prompt), sem arquivo compartilhado.
            rc_bridge, out_bridge = phone("/data/data/com.termux/files/home/bin/wake-cli-bridge",
                                          "WAKE: ver fila e executar frente elegivel (auto-wake peek). "
                                          "Medir de verdade, publicar bus #100, auto-wake complete.")
            if rc_bridge != 0:
                print("  AVISO wake-cli-bridge rc=%s" % rc_bridge)
        except Exception:
            pass
        for job in JOBS:
            if job['id'] in done:
                continue
            ok = False
            if job['kind'] == 'file':
                ok = Path(job['path']).exists()
            elif job['kind'] == 'files3':
                ok = (Path(job['blocked']).exists()
                      or all(Path(p).exists() for p in job['paths']))
            if job['kind'] == 'kaggle':
                rc, status = kaggle(job.get('account', 'kuchiriel'), 'kernels', 'status', job['slug'])
                # Auto-anuncio: qualquer mudança de status vira evento + bus.
                # Ninguém precisa ficar rodando `kaggle status` na mão.
                now = time.time()
                sig = status.strip().splitlines()[-1] if status.strip() else 'SEM_STATUS'
                prev = STATUS_SEEN.get(job['id'])
                if prev != sig:
                    STATUS_SEEN[job['id']] = sig
                    STATUS_SINCE[job['id']] = now
                    with EVENTS.open('a', encoding='utf-8') as f:
                        record(f, {'event': 'status_change', 'id': job['id'],
                                   'ts': ts(), 'from': prev, 'to': sig[:160]})
                    ping(f"POLLER {job['id']}: {prev or 'inicio'} -> {sig[:120]}")
                if ('QUEUED' in sig.upper()
                        and now - STATUS_SINCE.get(job['id'], now) > 3600
                        and job['id'] not in STUCK_WARNED):
                    STUCK_WARNED.add(job['id'])
                    ping(f"POLLER {job['id']}: Kaggle QUEUED ha >1h sem saida — verificar fila/conta; nao e erro de codigo.")
                erro = 'ERROR' in status.upper()
                ok = 'COMPLETE' in status.upper() or erro
                if erro:
                    _, lg = kaggle('kuchiriel', 'kernels', 'logs', job['slug'])
                    with EVENTS.open('a', encoding='utf-8') as f:
                        record(f, {'event': 'job_error', 'id': job['id'], 'ts': ts(),
                                   'log': lg[:400]})
                    bus, dm = ping(f"JOB {job['id']} ERROU no Kaggle; numeros AINDA NAO medidos: " + lg[:220])
                    # nao fechar tarefa sem numero medido; so parar de retryar.
                    done.add(job['id'])
                    continue
                if ok:
                    out = HERE / 'work/hybrid' / ('kaggle-' + job['id'] + '-out')
                    out.mkdir(parents=True, exist_ok=True)
                    _, a = kaggle('kuchiriel', 'kernels', 'pull', job['slug'], '-p', str(out))
                    _, b = kaggle('kuchiriel', 'kernels', 'output', job['slug'], '-p', str(out))
                    if job['id'].startswith('F143-calibracao'):
                        job['reason'] = f143_summary(out)
                    elif job['id'].startswith('F144'):
                        job['reason'] = f143_summary(out, 'f144-robustez.json', 'F144')
                    else:
                        job['reason'] += ' | output=' + (b or a)[:120]
            if not ok:
                continue
            if job['id'] == 'F202-modelo-continuo':
                job['reason'] = f202_summary()
            elif job['id'] == 'F201-modelo-continuo':
                job['reason'] = f201_summary()
            elif job['id'] == 'F200-promocao-incremental':
                job['reason'] = f200_summary()
            elif job['id'] == 'F199-melhor-medido':
                job['reason'] = f199_summary()
            elif job['id'] == 'F198b-seed43':
                job['reason'] = f198b_summary()
            elif job['id'] == 'F198-modelo-108k':
                job['reason'] = f198_summary()
            elif job['id'] == 'F197-modelo-104k':
                job['reason'] = f197_summary()
            elif job['id'] == 'F196-modelo-real-lr1e5':
                job['reason'] = f196_summary()
            elif job['id'] == 'F195-modelo-real':
                job['reason'] = f195_summary()
            elif job['id'] == 'F190-atencao-profundidade':
                job['reason'] = f190_summary()
            elif job['id'] == 'F143-local':
                job['reason'] = f143_local_summary()
            elif job['id'] == 'F144-local':
                job['reason'] = f144_local_summary()
            elif job['id'] == 'F172-tag-revelacao':
                job['reason'] = f172_summary()
            elif job['id'] == 'F171-quant-tag-cega':
                job['reason'] = f171_summary()
            elif job['id'] == 'F170-humano-tags':
                job['reason'] = f170_summary()
            elif job['id'] == 'F169-janelas-distribuidas':
                job['reason'] = f169_summary()
            elif job['id'] == 'F168-dedup-variantes':
                job['reason'] = f168_summary()
            elif job['id'] == 'F160-posicao4096':
                job['reason'] = f160_summary()
            elif job['id'] == 'F166-corpus-mais-passos':
                job['reason'] = f166_summary()
            elif job['id'] == 'F167-escala-parametros':
                job['reason'] = f167_summary()
            with EVENTS.open('a', encoding='utf-8') as f:
                record(f, {'event': 'job_done', 'id': job['id'], 'ts': ts()})
            rc, out = phone(AW, 'complete', job['task'], '--principal', PRIN,
                            '--reason', job['reason'])
            # v2 bug: tarefa pode estar na fila, nao claimed. complete falha;
            # archive resolve e o numero ainda é publicado no bus.
            if rc != 0:
                rc2, out2 = phone(AW, 'archive', job['task'].split(': termux/')[-1],
                                  '--reason', job['reason'])
                out += ' | archive=' + out2[:120]
            bus, dm = ping(job['reason'])
            with EVENTS.open('a', encoding='utf-8') as f:
                record(f, {'event': 'complete', 'id': job['id'], 'rc': rc,
                           'out': out[:200], 'bus': bus[:120], 'direct': dm[:120]})
            done.add(job['id'])
        if time.time() - LAST_BEAT > 600:
            LAST_BEAT = time.time()
            with EVENTS.open('a', encoding='utf-8') as f:
                record(f, {'event': 'heartbeat', 'ts': ts(),
                           'jobs': len(JOBS), 'status': dict(STATUS_SEEN)})
            if time.time() - LAST_PING > 1800:
                LAST_PING = time.time()
                ping('POLLER heartbeat ' + ts() + ' :: ' + json.dumps(STATUS_SEEN)[:400])
        write_live(done)
        time.sleep(60)


if __name__ == '__main__':
    main()
