#!/usr/bin/env python3
"""Treino 150M do zero em SimpleStories ownremap (pre-registro 29/11).
Fase 1: 68k passos LR 1e-4; fase 2: 20k passos LR 1e-5; d1216/seq256/batch8/seed50.
Gate: val<=1,4058 e acc>=0,6267. Nao renegocia gate, zero Kaggle.
"""
import argparse
import json
import math
import os
import subprocess as _sp
import time
from pathlib import Path

_orig = _sp.check_output


def _co(cmd, *a, **k):
    if isinstance(cmd, (list, tuple)) and cmd and str(cmd[0]) == "/sbin/ldconfig":
        return b"libcuda.so.1 (libc6,x86-64) => /run/opengl-driver/lib/libcuda.so.1\n"
    return _orig(cmd, *a, **k)


_sp.check_output = _co

import numpy as np
import torch
import torch.nn.functional as F
import runpy

IDS = Path("/home/nixos/Books/corpora/simple-full-ownremap-ids.npy")
STATS = Path("/home/nixos/Books/corpora/simple-full-ownremap-ids-stats.json")
CKPT_OUT = Path("/home/nixos/work/hybrid/checkpoints/escala-1216-ttt-s50-a.pt")
OUT = Path("/home/nixos/work/hybrid/escala-1216-ttt-s50-a-modelo.json")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--ttt-every", type=int, default=200,
                    help="a cada K passos, 1 update TTT next-token chunk-wise em ff.2 (0 desliga)")
    ap.add_argument("--ttt-lr", type=float, default=1e-5)
    ap.add_argument("--phase1", type=int, default=68000)
    ap.add_argument("--phase2", type=int, default=20000)
    a = ap.parse_args()
    # Smoke é SEMPRE de 2 passos (STEPS=2), nunca 88k/160k nem 2+2.
    phases = ((1, 1e-4, int(os.environ.get("STEPS", "2"))),) if a.smoke else ((1, 1e-4, a.phase1), (2, 1e-5, a.phase2))
    os.environ.pop("LD_LIBRARY_PATH", None)
    st = json.loads(STATS.read_text())
    V, D, SEQ, BATCH, SEED = int(st["vocab"]), 1216, 256, 8, 50
    ids = np.load(IDS, mmap_mode="r")
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    torch.manual_seed(SEED)
    if dev == "cuda":
        torch.cuda.manual_seed_all(SEED)
        torch.cuda.reset_peak_memory_stats()
        torch.backends.cuda.enable_flash_sdp(False)
        torch.backends.cuda.enable_mem_efficient_sdp(False)
    ScaleLM = runpy.run_path("/home/nixos/projects/nixos-ai/scripts/scale-loop-ab.py")["ScaleLM"]
    model = ScaleLM(V, D, "ngpt_only").to(dev)
    nparams = sum(p.numel() for p in model.parameters())
    n = int(len(ids) * 0.99)
    train, val = ids[:n], ids[n:]

    def evaluate():
        model.eval()
        vl = corr = tot = 0
        with torch.no_grad():
            for k in range(0, min(200000, len(val) - SEQ * BATCH - 1), SEQ * BATCH):
                xs = [val[k + j:k + j + SEQ] for j in range(0, SEQ * BATCH, SEQ)]
                x = torch.tensor(np.asarray(xs), dtype=torch.long, device=dev)
                y = torch.tensor(np.asarray([val[k + j + 1:k + j + 1 + SEQ]
                                             for j in range(0, SEQ * BATCH, SEQ)]),
                                 dtype=torch.long, device=dev)
                with torch.autocast(device_type="cuda", dtype=torch.bfloat16) if dev == "cuda" else torch.autocast("cpu", enabled=False):
                    lg = model(x, causal=True)
                vl += float(F.cross_entropy(lg.reshape(-1, V).float(), y.reshape(-1), reduction="sum"))
                corr += int((lg.argmax(-1) == y).sum())
                tot += y.numel()
        model.train()
        return round(vl / max(tot, 1), 4), round(corr / max(tot, 1), 4)

    print(json.dumps({"event": "corpus150-init", "tokens": len(ids), "vocab": V,
                      "params": nparams, "smoke": a.smoke, "steps": [x[2] for x in phases], "ttt_every": a.ttt_every, "ttt_lr": a.ttt_lr}), flush=True)
    t0 = time.time()
    step = 0
    curve = []
    rng = np.random.default_rng(SEED)
    for phase, lr, steps in phases:
        opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=0.01, fused=(dev == "cuda"))
        for local in range(1, steps + 1):
            step += 1
            k = rng.integers(0, len(train) - SEQ - 2)
            x = torch.tensor(np.asarray(train[k:k + SEQ]), dtype=torch.long, device=dev).unsqueeze(0)
            y = torch.tensor(np.asarray(train[k + 1:k + 1 + SEQ]), dtype=torch.long, device=dev).unsqueeze(0)
            if local <= 500:
                for g in opt.param_groups:
                    g["lr"] = lr * max(1e-3, local / 500)
            elif local == 501:
                for g in opt.param_groups:
                    g["lr"] = lr
            with torch.autocast(device_type="cuda", dtype=torch.bfloat16) if dev == "cuda" else torch.autocast("cpu", enabled=False):
                loss = F.cross_entropy(model(x, causal=True).reshape(-1, V).float(), y.reshape(-1))
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            if a.ttt_every and step % a.ttt_every == 0:
                # TTT in-place: 1 update next-token chunk-wise SO em ff.2
                # (demais parametros intactos; autograd.grad nao passa pelo opt)
                _ff2 = [p for n_, p in model.named_parameters()
                        if n_.endswith('ff.2.weight')]
                if _ff2:
                    _k = int(rng.integers(0, len(ids) - SEQ - 2))
                    _xs = torch.tensor(np.asarray(ids[_k:_k+SEQ]),
                                       dtype=torch.long, device=dev).unsqueeze(0)
                    _ys = torch.tensor(np.asarray(ids[_k+1:_k+1+SEQ]),
                                       dtype=torch.long, device=dev).unsqueeze(0)
                    _l2 = F.cross_entropy(model(_xs, causal=True).reshape(-1, V).float(),
                                          _ys.reshape(-1))
                    _g2 = torch.autograd.grad(_l2, _ff2, allow_unused=False)
                    with torch.no_grad():
                        for _w, _g in zip(_ff2, _g2):
                            _w.add_(-a.ttt_lr * _g)
            if step % 8000 == 0:
                vl, ac = evaluate()
                curve.append({"step": step, "val_loss": vl, "acc": ac})
                print(json.dumps({"step": step, "phase": phase, "loss": round(float(loss), 4),
                                  "val": vl, "acc": ac}), flush=True)
    vl, ac = evaluate()
    secs = time.time() - t0
    ck = CKPT_OUT if not a.smoke else Path("/tmp/ttt-inplace-s50-corpus-smoke.pt")
    torch.save({"state": model.state_dict(), "vocab": V, "d": D, "seq": SEQ,
                "step": step, "seed": SEED}, ck)
    r = {"variant": "ttt_inplace", "event": "corpus150", "corpus": str(IDS), "vocab": V, "d": D, "seed": SEED,
         "steps": step, "val_loss": vl, "acc": ac, "seconds": round(secs, 1),
         "tokens_per_second": round(step * BATCH * SEQ / secs, 1),
         "peak_vram_bytes": int(torch.cuda.max_memory_allocated()) if dev == "cuda" else 0,
         "checkpoint": str(ck), "curve": curve,
         "smoke": a.smoke,
         "ttt": {"every": a.ttt_every, "lr": a.ttt_lr, "target": "ff.2.weight", "next_token_chunkwise": True},
         "gate": "val<=1,4058 e acc>=0,6267"}
    out = OUT if not a.smoke else Path("/tmp/ttt-inplace-s50-corpus-smoke.json")
    out.write_text(json.dumps(r, indent=2) + "\n")
    print("RESULT " + json.dumps({k: r[k] for k in ("steps", "val_loss", "acc", "seconds", "tokens_per_second")}), flush=True)


if __name__ == "__main__":
    main()
