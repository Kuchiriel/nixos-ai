#!/usr/bin/env python3
"""Grade CPU In-Place TTT (ff.2) no MESMO checkpoint/holdout do s50.

lr_ttt ∈ {0.001,0.01,0.1} × steps {2,10,50}. Reset do checkpoint por braço,
next-token chunk-wise, somente ff.2, hash dos demais parâmetros. NaN/inf interrompe
o braço. NÃO escala 160k e NÃO promove; gate global inalterado.
"""
import argparse
import datetime
import hashlib
import json
import math
import runpy
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

IDS = Path('/home/nixos/Books/corpora/simple-full-ownremap-ids.npy')
STATS = Path('/home/nixos/Books/corpora/simple-full-ownremap-ids-stats.json')
CKPT = Path('/home/nixos/work/hybrid/checkpoints/escala-1216-s50-a.pt')
MODEL_JSON = Path('/home/nixos/work/hybrid/escala-1216-s50-a-modelo.json')
OUT = Path('/home/nixos/work/hybrid/ttt-grade-lr-steps-20261201.json')
D, SEQ, SEED = 1216, 256, 50
NOISE = 0.0012


def sha_tensor(p):
    arr = p.detach().contiguous().cpu().numpy()
    return hashlib.sha256(arr.tobytes()).hexdigest()


def next_token_loss(model, x, y):
    model.eval()
    with torch.no_grad():
        logits = model(x, causal=True)
        return float(F.cross_entropy(logits.reshape(-1, logits.shape[-1]).float(), y.reshape(-1)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--lrs', default='0.001,0.01,0.1')
    ap.add_argument('--steps', default='2,10,50')
    ap.add_argument('--out', default=str(OUT))
    a = ap.parse_args()
    out = Path(a.out)
    torch.set_num_threads(16)
    st = json.loads(STATS.read_text())
    vocab = int(st['vocab'])
    ScaleLM = runpy.run_path('/home/nixos/projects/nixos-ai/scripts/scale-loop-ab.py')['ScaleLM']
    ids = np.load(IDS, mmap_mode='r')
    n = int(len(ids) * 0.99)
    train, val = ids[:n], ids[n:]
    meta = json.loads(MODEL_JSON.read_text())
    assert int(meta['seed']) == SEED and int(meta['steps']) == 160000
    hold_x = torch.tensor(np.asarray(val[:SEQ]), dtype=torch.long).unsqueeze(0)
    hold_y = torch.tensor(np.asarray(val[1:SEQ + 1]), dtype=torch.long).unsqueeze(0)
    rows = []
    for lr in [float(x) for x in a.lrs.split(",")]:
        for steps in [int(x) for x in a.steps.split(",")]:
            t0 = time.time()
            torch.manual_seed(SEED)
            model = ScaleLM(vocab, D, 'ngpt_only').cpu()
            ck = torch.load(CKPT, map_location='cpu', weights_only=True)
            model.load_state_dict(ck['state'])
            ck_step, ck_seed = int(ck['step']), int(ck['seed'])
            assert ck_seed == SEED
            del ck
            ff2 = [blk.ff[2].weight for blk in model.blocks]
            ff2_ids = {id(w) for w in ff2}
            assert len(ff2) == 8 and all(list(w.shape) == [D, 4 * D] for w in ff2)
            other_before = {name: sha_tensor(p) for name, p in model.named_parameters() if id(p) not in ff2_ids}
            initial_ff2 = sha_tensor(ff2[0])
            before = next_token_loss(model, hold_x, hold_y)
            assert math.isfinite(before)
            rng = np.random.default_rng(SEED)
            row = {'lr_ttt': lr, 'steps_requested': steps, 'status': 'ARM_INCOMPLETE',
                   'ff2_initial_sha256': initial_ff2, 'holdout_loss_antes': before}
            failed = False
            for step in range(1, steps + 1):
                k = int(rng.integers(0, len(train) - SEQ - 2))
                x = torch.tensor(np.asarray(train[k:k + SEQ]), dtype=torch.long).unsqueeze(0)
                y = torch.tensor(np.asarray(train[k + 1:k + 1 + SEQ]), dtype=torch.long).unsqueeze(0)
                model.train()
                loss = F.cross_entropy(model(x, causal=True).reshape(-1, vocab).float(), y.reshape(-1))
                adapt_loss = float(loss)
                if not math.isfinite(adapt_loss):
                    failed = True
                    row['error'] = f'adapt_loss_nao_finito step={step} valor={adapt_loss}'
                    break
                grads = torch.autograd.grad(loss, ff2, allow_unused=False)
                if not all(torch.isfinite(g).all().item() for g in grads):
                    failed = True
                    row['error'] = f'grad_nao_finito step={step}'
                    break
                grad_norm = math.sqrt(sum(float((g.detach() ** 2).sum()) for g in grads))
                with torch.no_grad():
                    for w, g in zip(ff2, grads):
                        w.add_(-lr * g)
                if not all(torch.isfinite(p).all().item() for p in model.parameters()):
                    failed = True
                    row['error'] = f'peso_nao_finito step={step}'
                    break
            after = next_token_loss(model, hold_x, hold_y)
            other_after = {name: sha_tensor(p) for name, p in model.named_parameters() if id(p) not in ff2_ids}
            changed = [name for name in other_before if other_before[name] != other_after[name]]
            row.update({
                'steps_executed': step if failed else steps,
                'holdout_loss_depois': after,
                'delta_vs_antes': after - before,
                'delta_vs_noise_floor': (after - before) / NOISE,
                'seconds': round(time.time() - t0, 3),
                'other_params_changed': changed,
                'other_params_sha256_antes': other_before,
                'other_params_sha256_depois': other_after,
                'adapt_loss_ultimo': adapt_loss,
                'grad_l2_ultimo': grad_norm,
            })
            if failed or not math.isfinite(after) or changed:
                row['status'] = 'ARM_FAILED_NAN' if failed else 'ARM_FAILED_OTHER_PARAMS'
                if changed:
                    row['error'] = 'demais parâmetros mudaram: ' + ','.join(changed[:4])
            else:
                row['status'] = 'ARM_OK'
            rows.append(row)
            print(json.dumps({k: row[k] for k in ('lr_ttt', 'steps_requested', 'steps_executed', 'status', 'delta_vs_antes', 'delta_vs_noise_floor', 'seconds')}), flush=True)
    valid = [r for r in rows if r['status'] == 'ARM_OK']
    best = min(valid, key=lambda r: r['delta_vs_antes']) if valid else None
    result = {
        'event': 'ttt-grade-lr-steps', 'ts': datetime.datetime.now(datetime.timezone.utc).isoformat().replace('+00:00', 'Z'),
        'checkpoint': str(CKPT), 'checkpoint_step': ck_step, 'seed': SEED,
        'holdout_offset': 0, 'holdout_tokens': SEQ, 'noise_floor': NOISE,
        'rows': rows, 'best': best,
        'arms_ok': len(valid), 'arms_total': len(rows),
        'scale_160k': False, 'promoted': False, 'gate_global': 'val<=1,4058 e acc>=0,6267',
    }
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print('RESULT ' + json.dumps({'arms_ok': len(valid), 'arms_total': len(rows), 'best': best, 'output': str(out)}, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
