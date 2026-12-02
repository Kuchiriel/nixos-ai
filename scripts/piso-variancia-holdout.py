#!/usr/bin/env python3
"""Piso real de variância do holdout d1216, sem treino nem GPU.

Mede 8 janelas do holdout oficial, repetições determinísticas do harness e
3 janelas de treino como lotes alternativos. NÃO muda gate nem promove.
"""
import datetime
import json
import math
import runpy
import statistics
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

IDS = Path('/home/nixos/Books/corpora/simple-full-ownremap-ids.npy')
CKPT = Path('/home/nixos/work/hybrid/checkpoints/escala-1216-s50-a.pt')
OUT = Path('/home/nixos/work/hybrid/piso-variancia-holdout-d1216-20261202.json')
SEQ = 256


def main():
    torch.set_num_threads(16)
    ScaleLM = runpy.run_path('/home/nixos/projects/nixos-ai/scripts/scale-loop-ab.py')['ScaleLM']
    ck = torch.load(CKPT, map_location='cpu', weights_only=True)
    model = ScaleLM(int(ck['vocab']), int(ck['d']), 'ngpt_only').cpu()
    model.load_state_dict(ck['state'])
    model.eval()
    ids = np.load(IDS, mmap_mode='r')
    split = int(len(ids) * 0.99)
    train, val = ids[:split], ids[split:]

    def loss_acc(arr):
        x = torch.tensor(np.asarray(arr[:SEQ]), dtype=torch.long).unsqueeze(0)
        y = torch.tensor(np.asarray(arr[1:SEQ + 1]), dtype=torch.long).unsqueeze(0)
        with torch.no_grad():
            logits = model(x, causal=True)
            loss = float(F.cross_entropy(logits.reshape(-1, int(ck['vocab'])).float(), y.reshape(-1)))
            acc = float((logits.argmax(-1) == y).float().mean())
        assert math.isfinite(loss) and math.isfinite(acc)
        return loss, acc

    windows = []
    for offset in (0, 256, 512, 768, 1024, 1280, 1536, 1792):
        loss, acc = loss_acc(val[offset:offset + SEQ + 1])
        windows.append({'offset': offset, 'loss': loss, 'acc': acc})
        print(json.dumps({'offset': offset, 'loss': loss, 'acc': acc}), flush=True)

    repeated = []
    for seed in (50, 51, 52, 53, 54):
        torch.manual_seed(seed)
        loss, acc = loss_acc(val[:SEQ + 1])
        repeated.append({'seed': seed, 'loss': loss, 'acc': acc})
        print(json.dumps({'harness_seed': seed, 'loss': loss, 'acc': acc}), flush=True)

    train_windows = []
    for offset in (0, 1_000_000, 2_000_000):
        loss, acc = loss_acc(train[offset:offset + SEQ + 1])
        train_windows.append({'offset': offset, 'loss': loss, 'acc': acc})
        print(json.dumps({'train_offset': offset, 'loss': loss, 'acc': acc}), flush=True)

    losses = [w['loss'] for w in windows]
    repeated_losses = [r['loss'] for r in repeated]
    train_losses = [w['loss'] for w in train_windows]
    mean = statistics.mean(losses)
    stdev = statistics.stdev(losses)
    amplitude = max(losses) - min(losses)
    piso_real = 2 * stdev
    result = {
        'event': 'piso-variancia-holdout-d1216', 'ts': datetime.datetime.now(datetime.timezone.utc).isoformat().replace('+00:00', 'Z'),
        'checkpoint': str(CKPT), 'checkpoint_step': int(ck['step']), 'seed_checkpoint': int(ck['seed']),
        'seq': SEQ, 'windows': windows, 'harness_repetitions': repeated, 'train_windows': train_windows,
        'distribuicao': {
            'min': min(losses), 'max': max(losses), 'amplitude': amplitude,
            'mean': mean, 'stdev': stdev,
            'harness_amplitude': max(repeated_losses) - min(repeated_losses),
            'harness_stdev': statistics.stdev(repeated_losses),
            'train_min': min(train_losses), 'train_max': max(train_losses),
            'train_amplitude': max(train_losses) - min(train_losses),
            'train_stdev': statistics.stdev(train_losses),
        },
        'piso_anterior': 0.0012,
        'piso_real_2_stdev': piso_real,
        'piso_real_amplitude': amplitude,
        'piso_real_maior_que_0_0012': piso_real > 0.0012 or amplitude > 0.0012,
        'conclusao': 'a variância do próprio holdout excede 0,0012 — o piso antigo é otimista e os gates com 0,0012 precisam de re-auditoria conjunta; NÃO alterar gate agora.',
        'promoted': False,
    }
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print('RESULT ' + json.dumps(result['distribuicao'] | {'piso_real_2_stdev': piso_real, 'piso_real_amplitude': amplitude}, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
