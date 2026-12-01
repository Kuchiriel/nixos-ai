#!/usr/bin/env python3
"""Smoke read-only: halting por delta RMS de logits entre loops no ScaleLM real.

Não treina nem altera checkpoint. Para no primeiro delta abaixo do limiar e mede
quantos loops foram necessários. Gate global inalterado; NADA promover.
"""
import argparse
import datetime
import json
import math
import runpy
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

IDS = Path('/home/nixos/Books/corpora/simple-full-ownremap-ids.npy')
CKPT = Path('/home/nixos/work/hybrid/checkpoints/escala-1216-s53-seed53-a.pt')
OUT = Path('/home/nixos/work/hybrid/halting-smoke-threshold-0.3.json')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--threshold', type=float, default=0.001)
    ap.add_argument('--offsets', default='0,256,512,768')
    a = ap.parse_args()
    ScaleLM = runpy.run_path('/home/nixos/projects/nixos-ai/scripts/scale-loop-ab.py')['ScaleLM']
    ck = torch.load(CKPT, map_location='cpu', weights_only=True)
    vocab, d = int(ck['vocab']), int(ck['d'])
    model = ScaleLM(vocab, d, 'ngpt_only').cpu()
    model.load_state_dict(ck['state'])
    model.eval()
    ids = np.load(IDS, mmap_mode='r')
    val = ids[int(len(ids) * 0.99):]
    rows = []
    for offset in [int(x) for x in a.offsets.split(',')]:
        x = torch.tensor(np.asarray(val[offset:offset + 256]), dtype=torch.long).unsqueeze(0)
        y = torch.tensor(np.asarray(val[offset + 1:offset + 257]), dtype=torch.long).unsqueeze(0)
        h = model.tok(x) + model.pos(torch.arange(256, device=x.device))
        previous = None
        deltas = []
        executed = 0
        halted = False
        with torch.no_grad():
            for i, blk in enumerate(model.blocks):
                if i == 2:
                    u = h.detach().clone()
                    for loop in range(4):
                        h = F.normalize(h + u, dim=-1)
                        h = blk(h, causal=True)
                        executed = loop + 1
                        logits = model.head(model.ln(h))
                        if previous is not None:
                            delta = float(torch.sqrt(((logits - previous) ** 2).mean()))
                            deltas.append(delta)
                            if delta < a.threshold:
                                halted = True
                                break
                        previous = logits
                else:
                    h = blk(h, causal=True)
            final_logits = model.head(model.ln(h))
            loss = float(F.cross_entropy(final_logits.reshape(-1, vocab).float(), y.reshape(-1)))
            acc = float((final_logits.argmax(-1) == y).float().mean())
        assert math.isfinite(loss) and math.isfinite(acc)
        assert all(math.isfinite(v) for v in deltas)
        rows.append({'offset': offset, 'loops_executed': executed,
                     'loops_executed_pct': round(100 * executed / 4, 2),
                     'halted': halted, 'delta_logits_rms': deltas,
                     'val_loss': loss, 'acc': acc})
        print(json.dumps(rows[-1]), flush=True)
    result = {
        'event': 'halting-smoke', 'ts': datetime.datetime.now(datetime.timezone.utc).isoformat().replace('+00:00', 'Z'),
        'checkpoint': str(CKPT), 'checkpoint_step': int(ck['step']), 'seed': int(ck['seed']),
        'threshold': a.threshold, 'rows': rows,
        'loops_executed_pct_mean': round(sum(r['loops_executed_pct'] for r in rows) / len(rows), 2),
        'logs_finite': True, 'promoted': False,
    }
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print('RESULT ' + json.dumps({'loops_executed_pct_mean': result['loops_executed_pct_mean'],
                                 'rows': len(rows), 'logs_finite': True, 'output': str(OUT)}), flush=True)


if __name__ == '__main__':
    main()
