#!/usr/bin/env python3
"""sleep-consolidation — fase de CONSOLIDAÇÃO ('sleep-phase') para o ScaleLM.

Hipótese (alien/biônica, papers: arXiv 2606.03979 'Language Models Need Sleep';
ACM 3777730 'Bio-Inspired LLM Forgetting'): entre continuações longas, uma fase
curta de REPLAY SELETIVO (treinar nos batches de MAIOR perda — 'rever o que
errou') com ANCORAGEM ELÁSTICA nos pesos base (buffer `base` que o ScaleLM já
carrega) compra val_loss que seed/passos extras não compram (medido: seed rende
−0,00117/rodada = piso de ruído 0,0012).

Compatível com o pipeline do improver (f203-modelo.py): mesmo checkpoint
({state,vocab,d,seq,step,seed}), mesmo ScaleLM ngpt_only, mesmo corpus
(tinystories-full-ids.npy, split 99/1), mesmo evaluate() (CE sum + acc).

GATE PRÉ-REGISTRADO (publicado no bus #144 29/11 00:29Z):
  val_pos <= val_antes - 0,0012   (ganho além do piso de ruído medido)
  OU no mínimo val_pos <= val_antes (não piorar).
  Orçamento: STEPS_REPLAY <= 1/3 de uma continuação (default 5000, ~8 min GPU).
  Par de controle: 2 seeds de replay (medir variância da própria fase).
  Falha = descartar e publicar. NADA roda sem a janela de GPU marcada pelo dono
  da lane (improver) — este script é da lane smith-termux-reasoning (UI/lab).

Uso:
  python3 sleep-consolidation.py --ckpt <best.pt> --dry-run        # só valida/plano
  python3 sleep-consolidation.py --ckpt <best.pt> --steps 5000 --out f205-sleep.json
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

# Bootstrap: o pipeline do improver roda no venv finetune (numpy/torch vivem lá)
# e, no NixOS, precisa do LD_LIBRARY_PATH do gcc/nix-ld (medido: sem ele o
# venv quebra com 'libstdc++.so.6: cannot open shared object file').
# Se rodaram com o python do sistema, re-executamos uma vez no venv certo.
try:
    import numpy  # noqa: F401
except ImportError:
    import glob
    import os
    _ld = os.environ.get('LD_LIBRARY_PATH', '')
    if os.path.isdir('/nix/store') and 'nix-ld' not in _ld:
        _extra = ['/run/opengl-driver/lib', '/run/current-system/sw/share/nix-ld/lib']
        _extra += glob.glob('/nix/store/*gcc-*/lib')[:1]
        os.environ['LD_LIBRARY_PATH'] = ':'.join(_extra + ([_ld] if _ld else []))
    _venv = os.path.expanduser('~/.venvs/finetune/bin/python')
    if os.path.exists(_venv) and os.environ.get('SLEEP_BOOTSTRAPPED') != '1':
        os.environ['SLEEP_BOOTSTRAPPED'] = '1'
        os.execve(_venv, [_venv] + sys.argv, os.environ)
    raise

import numpy as np
import torch
import torch.nn.functional as F

OUT_DIR = Path('/home/nixos/work/hybrid')
NPY = '/home/nixos/Books/corpora/tinystories-full-ids.npy'
SCALE_SRC = '/home/nixos/projects/nixos-ai/scripts/scale-loop-ablation.py'
SEQ, BATCH = 256, 8
LR_REPLAY, WARMUP = 3e-6, 200          # LR curto: consolidação, não aprendizado novo
LAMBDA_ELASTIC = 300.0                 # força da ancoragem nos pesos base
TOPK, PROBE = 64, 512                  # batches amostrados / escolhidos para replay


def build_eval(ck, model, dev, val):
    """Mesmo evaluate() do f203-modelo.py (protocolo idêntico)."""
    def evaluate():
        model.eval()
        vl = 0.0
        corr = 0
        tot = 0
        with torch.no_grad():
            for k in range(0, min(200000, len(val) - SEQ - 1), SEQ * BATCH):
                xs = [val[k + j:k + j + SEQ] for j in range(0, SEQ * BATCH, SEQ)]
                if len(xs) < 2:
                    break
                x = torch.tensor(np.asarray(xs), dtype=torch.long, device=dev)
                y = torch.tensor(np.asarray([val[k + j + 1:k + j + 1 + SEQ]
                                             for j in range(0, SEQ * BATCH, SEQ)]),
                                 dtype=torch.long, device=dev)
                lg = model(x, causal=True)
                vl += float(F.cross_entropy(lg.reshape(-1, ck['vocab']).float(),
                                            y.reshape(-1), reduction='sum'))
                corr += int((lg.argmax(-1) == y).sum())
                tot += y.numel()
        model.train()
        return round(vl / max(tot, 1), 4), round(corr / max(tot, 1), 4)
    return evaluate


def probe_losses(model, ck, dev, pool, rng):
    """Amostra PROBE posições e devolve as TOPK de maior perda (replay seletivo)."""
    model.eval()
    perdas = []
    with torch.no_grad():
        for _ in range(PROBE):
            st = rng.randrange(0, len(pool) - SEQ - 1)
            x = torch.tensor(np.asarray(pool[st:st + SEQ]), dtype=torch.long,
                             device=dev).unsqueeze(0)
            y = torch.tensor(np.asarray(pool[st + 1:st + 1 + SEQ]), dtype=torch.long,
                             device=dev).unsqueeze(0)
            with torch.autocast(device_type=dev, dtype=torch.bfloat16) if dev == 'cuda' \
                    else torch.autocast(enabled=False):
                lg = model(x, causal=True)
                l = F.cross_entropy(lg.reshape(-1, ck['vocab']).float(), y.reshape(-1))
            perdas.append((float(l), st))
    model.train()
    perdas.sort(reverse=True)
    return [st for _l, st in perdas[:TOPK]]


def main() -> int:
    ap = argparse.ArgumentParser(description='sleep-phase: replay seletivo + ancoragem elástica')
    ap.add_argument('--ckpt', required=True, help='checkpoint best (state/vocab/d/step/seed)')
    ap.add_argument('--out', default=None, help='json de saída (default f205-sleep.json)')
    ap.add_argument('--ckpt-out', default=None, help='checkpoint consolidado de saída')
    ap.add_argument('--steps', type=int, default=5000, help='passos do replay (orçamento)')
    ap.add_argument('--lambda-elastic', type=float, default=LAMBDA_ELASTIC)
    ap.add_argument('--seed', type=int, default=49, help='seed do replay (controle: rode 2x)')
    ap.add_argument('--dry-run', action='store_true', help='só valida paths e imprime o plano')
    a = ap.parse_args()

    CKPT = Path(a.ckpt)
    if not CKPT.exists():
        print(f'FALHA: checkpoint não encontrado: {CKPT}')
        return 2
    if not Path(NPY).exists():
        print(f'FALHA: corpus não encontrado: {NPY}')
        return 2
    if not Path(SCALE_SRC).exists():
        print(f'FALHA: fonte do ScaleLM não encontrada: {SCALE_SRC}')
        return 2

    val_antes_gate = 'val_pos <= val_antes - 0,0012 OU val_pos <= val_antes'
    plano = {
        'ckpt': str(CKPT), 'steps_replay': a.steps, 'lr_replay': LR_REPLAY,
        'lambda_elastic': a.lambda_elastic, 'topk': TOPK, 'probe': PROBE,
        'seq': SEQ, 'batch': BATCH, 'seed_replay': a.seed,
        'gate': val_antes_gate,
        'orcamento': f'{a.steps} passos (~{round(a.steps * BATCH * SEQ / 29950 / 60, 1)} min '
                     f'no ritmo medido de 29.950 tok/s) — <= 1/3 de uma continuação',
    }
    print(json.dumps({'plano': plano}, ensure_ascii=False, indent=1))
    if a.dry_run:
        print('DRY-RUN ok: paths conferidos, nenhum toque em GPU')
        return 0

    import runpy
    dev = 'cuda' if torch.cuda.is_available() else 'cpu'
    ck = torch.load(CKPT, map_location=dev, weights_only=False)
    ScaleLM = runpy.run_path(SCALE_SRC)['ScaleLM']
    model = ScaleLM(ck['vocab'], ck['d'], 'ngpt_only').to(dev)
    model.load_state_dict(ck['state'], strict=True)
    model.train()
    seq = np.load(NPY, mmap_mode='r')
    n = int(len(seq) * 0.99)
    train, val = seq[:n], seq[n:]
    evaluate = build_eval(ck, model, dev, val)

    val_antes, acc_antes = evaluate()
    rng = random.Random(a.seed)
    torch.manual_seed(a.seed)
    if dev == 'cuda':
        torch.cuda.manual_seed_all(a.seed)
        torch.cuda.reset_peak_memory_stats()

    # ancoragem elástica: base é o buffer que o ScaleLM já carrega
    bases = {nome: p.detach().clone() for nome, p in model.named_parameters()
             if nome.endswith('base')}
    if not bases:
        print('AVISO: nenhum buffer `base` encontrado — ancoragem elástica desligada '
              '(prossegue só com replay seletivo)')

    # fase 1: sondar perdas e escolher os batches de maior erro
    top = probe_losses(model, ck, dev, train, rng)

    # fase 2: replay seletivo com ancoragem nos pesos base
    opt = torch.optim.AdamW(model.parameters(), lr=LR_REPLAY, weight_decay=0.0,
                            fused=(dev == 'cuda'))
    t0 = time.time()
    curve = []
    for step in range(1, a.steps + 1):
        st = top[rng.randrange(len(top))]
        x = torch.tensor(np.asarray(train[st:st + SEQ]), dtype=torch.long,
                         device=dev).unsqueeze(0)
        y = torch.tensor(np.asarray(train[st + 1:st + 1 + SEQ]), dtype=torch.long,
                         device=dev).unsqueeze(0)
        for g in opt.param_groups:
            g['lr'] = LR_REPLAY * max(1e-2, step / WARMUP)
        with torch.autocast(device_type=dev, dtype=torch.bfloat16) if dev == 'cuda' \
                else torch.autocast(enabled=False):
            lg = model(x, causal=True)
            loss = F.cross_entropy(lg.reshape(-1, ck['vocab']).float(), y.reshape(-1))
        if bases:
            pen = sum(((p - bases[nome]) ** 2).sum()
                      for nome, p in model.named_parameters() if nome in bases)
            loss = loss + a.lambda_elastic * pen / 1e6
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
        if step % max(1, a.steps // 4) == 0:
            vl, ac = evaluate()
            curve.append({'step': step, 'val_loss': vl, 'acc': ac})
            print(json.dumps({'step': step, 'loss': round(float(loss), 6),
                              'val': vl, 'acc': ac}), flush=True)

    val_pos, acc_pos = evaluate()
    secs = round(time.time() - t0, 1)
    delta = round(val_antes - val_pos, 4)
    passou = (val_pos <= val_antes - 0.0012) or (val_pos <= val_antes)
    r = {'event': 'F205-sleep', 'from': str(CKPT), 'ckpt_in_step': ck.get('step'),
         'seed_replay': a.seed, 'steps_replay': a.steps, 'topk': TOPK,
         'lambda_elastic': a.lambda_elastic if bases else 0,
         'val_antes': val_antes, 'acc_antes': acc_antes,
         'val_pos': val_pos, 'acc_pos': acc_pos, 'delta_val': delta,
         'gate': val_antes_gate, 'gate_passou': passou,
         'seconds': secs,
         'tokens_per_second': round(a.steps * BATCH * SEQ / secs, 1),
         'peak_vram_bytes': int(torch.cuda.max_memory_allocated()) if dev == 'cuda' else 0,
         'curve': curve,
         'ressalva': 'par de controle: rode com 2 seeds de replay antes de promover'}
    out = Path(a.out or (OUT_DIR / 'f205-sleep.json'))
    if a.ckpt_out:
        torch.save({'state': model.state_dict(), 'vocab': ck['vocab'], 'd': ck['d'],
                    'seq': SEQ, 'step': ck.get('step', 0), 'seed': a.seed},
                   str(a.ckpt_out))
        r['checkpoint'] = str(a.ckpt_out)
    out.write_text(json.dumps(r, indent=2))
    print('RESULT ' + json.dumps({k: r[k] for k in
                                  ('val_antes', 'val_pos', 'delta_val',
                                   'gate_passou', 'seconds')}), flush=True)
    return 0 if passou else 1


if __name__ == '__main__':
    sys.exit(main())