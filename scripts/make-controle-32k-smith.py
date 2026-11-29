#!/usr/bin/env python3
"""make-controle-32k-smith.py — CONTROLE do grupo vocab 32768 (par do FineWeb).

Metodo equivalente ao make-fineweb-32k.py do improver (GPT2TokenizerFast,
truncate 32768, OOV->0, seed 42, alvo de tokens igual) — a diferenca e' só o
CORPUS: aqui o controle de historias (TinyStories-valid.txt), la' o FineWeb-Edu.
Assim o par do grupo 32k isola a variavel CORPUS no mesmo vocab.

Saida (MEU caminho, prefixado — nao escreve nada do improver):
  ~/work/hybrid/controle-32k-smith.npy + controle-32k-smith-stats.json
"""
import argparse
import json
import random
import time
from pathlib import Path

import numpy as np
from transformers import GPT2TokenizerFast

VOCAB = 32768
TARGET = 30_000_000
SEED = 42
CORPUS = Path("/home/nixos/Books/corpora/TinyStories-valid.txt")
OUT = Path("/home/nixos/work/hybrid/controle-32k-smith.npy")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--target', type=int, default=TARGET)
    ap.add_argument('--corpus', default=str(CORPUS))
    ap.add_argument('--out', default=str(OUT))
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()

    txt = Path(a.corpus).read_text(errors='ignore')[:60_000_000]
    if a.dry_run:
        print('[dry-run] corpus %d chars lidos; tokenizaria ~%d tokens com vocab %d'
              % (len(txt), a.target, VOCAB))
        return 0
    tok = GPT2TokenizerFast.from_pretrained('gpt2')
    ids = []
    random.seed(SEED)
    t0 = time.time()
    CH = 2_000_000
    # corpus pequeno (~4,7M tokens): REPETE com épocas até o alvo (determinístico)
    volta = 0
    i = 0
    while len(ids) < a.target:
        parte = txt[i:i + CH]
        if not parte:
            volta += 1
            i = 0
            parte = txt[i:i + CH]
        enc = tok.encode(parte)
        ids.extend(min(x, VOCAB - 1) for x in enc)  # truncate 32768, OOV->0
        i += CH
    ids = ids[:a.target]
    arr = np.asarray(ids, dtype=np.uint16)
    out = Path(a.out)
    np.save(out, arr)
    stats = {
        'event': 'controle-32k-smith', 'n': int(len(arr)), 'vocab': VOCAB,
        'max_id': int(arr.max()), 'oov_rate': float((arr == 0).mean()),
        'source': str(a.corpus), 'seed': SEED, 'seconds': round(time.time() - t0, 1), 'epocas': volta + 1,
        'metodo': 'GPT2TokenizerFast truncate %d (equivalente ao make-fineweb-32k do improver); corpus repetido por epocas (%d voltas) ate o alvo' % (VOCAB, volta),
        'ressalva': 'par do grupo 32768: isola a variavel CORPUS no mesmo vocab'}
    stats_path = out.with_name(out.stem + '-stats.json')
    stats_path.write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps({k: stats[k] for k in ('n', 'vocab', 'oov_rate', 'seconds')}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())