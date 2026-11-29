#!/usr/bin/env python3
"""corpus-rank — ranking de corpus por mini-experimentos (estilo DataDecide).

Frente 'receita/corpus' (proposta do smith, aceita pelo improver 29/11 01:3xZ):
antes de escalar o modelo, medir QUAL corpus dá menor val_loss no regime mini
que a casa já usa (d=384, 240 passos — mesmo do f161) e só escalar o vencedor.
Par de controle (2 seeds) só no vencedor. Custo: ~2-3 min por candidato.

Compatível com o pipeline do improver: ScaleLM ngpt_only via runpy, ids .npy
com split 99/1, evaluate = CE sum + acc (mesmo do f203-modelo.py).

Candidatos default (paths MEDIDOS no host em 29/11 01:33Z):
  ownremap = ~/Books/corpora/simple-full-ownremap-ids.npy  (210M tokens)
  dedup8   = ~/Books/corpora/tiny-dedup8-ids.npy
  full     = ~/Books/corpora/simple-full-ids.npy
  mistura  = ownremap + dedup8 intercalados 50/50
Gate do ranking (pré-registrado): vencedor = val <= segundo - 0,002
(2x o piso de ruído medido 0,0012, medido nessa escala mini).

Uso:
  python3 corpus-rank.py --dry-run                       # só valida paths/plano
  python3 corpus-rank.py --out ~/work/hybrid/f210-rank.json
  python3 corpus-rank.py --candidates ownremap,dedup8    # subconjunto
NÃO roda em GPU sem a janela marcada pelo dono da lane.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

try:
    import numpy  # noqa: F401
except ImportError:
    import os
    import glob
    _ld = os.environ.get('LD_LIBRARY_PATH', '')
    if os.path.isdir('/nix/store') and 'nix-ld' not in _ld:
        _extra = ['/run/opengl-driver/lib', '/run/current-system/sw/share/nix-ld/lib']
        _extra += glob.glob('/nix/store/*gcc-*/lib')[:1]
        os.environ['LD_LIBRARY_PATH'] = ':'.join(_extra + ([_ld] if _ld else []))
    _venv = os.path.expanduser('~/.venvs/finetune/bin/python')
    if os.path.exists(_venv) and os.environ.get('RANK_BOOTSTRAPPED') != '1':
        os.environ['RANK_BOOTSTRAPPED'] = '1'
        os.execve(_venv, [_venv] + sys.argv, os.environ)
    raise

import numpy as np
import torch
import torch.nn.functional as F

C = Path('/home/nixos/Books/corpora')
SCALE_SRC = '/home/nixos/projects/nixos-ai/scripts/scale-loop-ablation.py'
D, STEPS, SEQ, BATCH, LR = 384, 240, 256, 8, 1e-4
CAND = {
    'ownremap': C / 'simple-full-ownremap-ids.npy',
    'dedup8': C / 'tiny-dedup8-ids.npy',
    'full': C / 'simple-full-ids.npy',
}


def load_ids(nome: str):
    if nome == 'mistura':
        a = np.load(CAND['ownremap'], mmap_mode='r')
        b = np.load(CAND['dedup8'], mmap_mode='r')
        n = min(len(a), len(b))
        # intercalado 50/50, truncado ao menor
        idx = np.empty(2 * n, dtype=a.dtype)
        idx[0::2] = a[:n]
        idx[1::2] = b[:n]
        return idx
    return np.load(CAND[nome], mmap_mode='r')


def main() -> int:
    ap = argparse.ArgumentParser(description='ranking de corpus por mini-experimentos')
    ap.add_argument('--out', default='/home/nixos/work/hybrid/f210-rank.json')
    ap.add_argument('--candidates', default='ownremap,dedup8,full,mistura')
    ap.add_argument('--d', type=int, default=D)
    ap.add_argument('--steps', type=int, default=STEPS)
    ap.add_argument('--seed', type=int, default=42)
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()

    nomes = [c.strip() for c in a.candidates.split(',') if c.strip()]
    plano = []
    for n in nomes:
        p = 'mistura(ownremap+dedup8)' if n == 'mistura' else str(CAND.get(n, '?'))
        plano.append({'candidato': n, 'fonte': p, 'existe': (n == 'mistura') or (CAND.get(n) and CAND[n].exists())})
    for pl in plano:
        if not pl['existe']:
            print(f'FALHA: corpus não encontrado: {pl["fonte"]}')
            return 2
    print(json.dumps({'plano': plano, 'regime': {'d': a.d, 'steps': a.steps, 'seq': SEQ,
                                                  'batch': BATCH, 'lr': LR, 'seed': a.seed},
                      'gate': 'vencedor = val <= segundo - 0,002 (2x o piso de ruído)'},
                     ensure_ascii=False, indent=1))
    if a.dry_run:
        print('DRY-RUN ok: paths conferidos, nenhum toque em GPU')
        return 0

    import runpy
    dev = 'cuda' if torch.cuda.is_available() else 'cpu'
    ScaleLM = runpy.run_path(SCALE_SRC)['ScaleLM']
    vocab = 10000
    rng = random.Random(a.seed)
    torch.manual_seed(a.seed)
    if dev == 'cuda':
        torch.cuda.manual_seed_all(a.seed)
        torch.cuda.reset_peak_memory_stats()

    def run_one(nome: str, seed: int) -> dict:
        seq = load_ids(nome)
        n = int(len(seq) * 0.99)
        train, val = seq[:n], seq[n:]
        torch.manual_seed(seed)
        model = ScaleLM(vocab, a.d, 'ngpt_only').to(dev)
        model.train()
        opt = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=0.01,
                                fused=(dev == 'cuda'))
        r = random.Random(seed)
        t0 = time.time()

        def evaluate():
            model.eval()
            vl = 0.0
            corr = 0
            tot = 0
            # batching adaptativo: nseq <= BATCH calculado do val real, e a
            # ultima janela nunca vira fatia menor que SEQ (array rachada).
            nseq = max(1, min(BATCH, (len(val) - SEQ - 1) // SEQ))
            jan = nseq * SEQ
            with torch.no_grad():
                for k in range(0, min(200000, len(val) - jan - 1), jan):
                    xs = [val[k + j:k + j + SEQ] for j in range(0, jan, SEQ)]
                    x = torch.tensor(np.asarray(xs), dtype=torch.long, device=dev)
                    y = torch.tensor(np.asarray([val[k + j + 1:k + j + 1 + SEQ]
                                                 for j in range(0, jan, SEQ)]),
                                     dtype=torch.long, device=dev)
                    lg = model(x, causal=True)
                    vl += float(F.cross_entropy(lg.reshape(-1, vocab).float(),
                                                y.reshape(-1), reduction='sum'))
                    corr += int((lg.argmax(-1) == y).sum())
                    tot += y.numel()
            model.train()
            return round(vl / max(tot, 1), 4), round(corr / max(tot, 1), 4)

        for _step in range(1, a.steps + 1):
            st = r.randrange(0, len(train) - SEQ - 1)
            x = torch.tensor(np.asarray(train[st:st + SEQ]), dtype=torch.long,
                             device=dev).unsqueeze(0)
            y = torch.tensor(np.asarray(train[st + 1:st + 1 + SEQ]), dtype=torch.long,
                             device=dev).unsqueeze(0)
            with torch.autocast(device_type=dev, dtype=torch.bfloat16) if dev == 'cuda' \
                    else torch.autocast(enabled=False):
                loss = F.cross_entropy(model(x, causal=True).reshape(-1, vocab).float(),
                                       y.reshape(-1))
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
        vl, ac = evaluate()
        return {'candidato': nome, 'seed': seed, 'val_loss': vl, 'acc': ac,
                'tokens_train': int(len(train)), 'seconds': round(time.time() - t0, 1)}

    resultados = [run_one(n, a.seed) for n in nomes]
    resultados.sort(key=lambda r: r['val_loss'])
    vencedor = resultados[0]
    # par de controle só no vencedor
    controle = run_one(vencedor['candidato'], a.seed + 1)
    passou = len(resultados) > 1 and (resultados[1]['val_loss'] - vencedor['val_loss']) >= 0.002
    r = {'event': 'F210-rank', 'regime': {'d': a.d, 'steps': a.steps, 'seed': a.seed},
         'resultados': resultados, 'vencedor': vencedor,
         'par_de_controle': controle, 'gate': 'val <= segundo - 0,002',
         'gate_passou': passou,
         'ressalva': 'ranking em escala mini (d384/240) — confirma em d1216 antes de escalar'}
    Path(a.out).write_text(json.dumps(r, indent=2))
    print('RESULT ' + json.dumps({'vencedor': vencedor['candidato'],
                                  'val': vencedor['val_loss'],
                                  'controle_val': controle['val_loss'],
                                  'gate_passou': passou}), flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())