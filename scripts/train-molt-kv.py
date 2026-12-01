#!/usr/bin/env python3
"""Treino MoLT-KV (arXiv 2611.34923) com ABLACAO DUPLA reuso ON/OFF.

Pre-registro: ai-mesh:docs/lac-loop-attention-premediacao-2026-11-29.md
  - mesma receita do F206/d1216 (corpus simple-full-ownremap, 160k passos,
    40,96M tokens pareados, fase 1 140k @1e-4 + fase 2 20k @1e-5);
  - gate do pre-registro INALTERADO: val<=1,4058 e acc>=0,6267;
  - ABLACAO DUPLA: reuso ON vs OFF com loops IDENTICOS -> isola o ganho do
    reuso do ganho do loop. OFF = o mesmo loop sem a memoria cross-loop
    (embedding restart + loop forcing, sem ler a KV do loop anterior);
  - loop forcing: o loss e' a MEDIA sobre a saida dos 4 loops (o paper
    supervisiona todo loop a partir do token inicial).

REGRAS DA CASA QUE ESTE SCRIPT CUMPRE:
  - --phase1/--phase2 tem default 88k (a armadilha): aqui o default e'
    140000/20000 = 160k, e o launcher passa explicito;
  - o evento corpus150-init imprime os steps REALMENTE usados;
  - o veredito so vale com orcamento_pareado (steps*256 == 40,96M);
  - tokens_per_second e' calculado com o batch EFETIVO (1 sequencia de 256
    tokens por passo) — o modelo.json da familia usava BATCH=8 na formula e
    inflava o tok/s em 8x (achado medido 30/11 23:4xZ).

Nao promove nada: o veredito e' do improver.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess as _sp
import time
from pathlib import Path

_orig = _sp.check_output


def _co(cmd, *a, **k):
    """Diz ao torch que a libcuda existe (o torch do venv nao acha a lib do
    Nix). Mesmo workaround medido do trainer d1216."""
    if isinstance(cmd, (list, tuple)) and cmd and str(cmd[0]) == "/sbin/ldconfig":
        return b"libcuda.so.1 (libc6,x86-64) => /run/opengl-driver/lib/libcuda.so.1\n"
    return _orig(cmd, *a, **k)


_sp.check_output = _co

import numpy as np
import torch
import torch.nn.functional as F

H = Path("/home/nixos")
B = H / "work/hybrid"
IDS = H / "Books/corpora/simple-full-ownremap-ids.npy"
STATS = H / "Books/corpora/simple-full-ownremap-ids-stats.json"
SCALE_AB = H / "projects/nixos-ai/scripts/scale-loop-ab.py"
MOLT_MOD = H / "projects/nixos-ai/scripts/scale_loop_molt.py"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--phase1", type=int, default=140000)
    ap.add_argument("--phase2", type=int, default=20000)
    ap.add_argument("--seed", type=int, default=50)
    ap.add_argument("--reuse", choices=("on", "off"), default="on",
                    help="ablacao dupla: reuso da KV-memoria cross-loop")
    ap.add_argument("--d", type=int, default=1216)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    os.environ.pop("LD_LIBRARY_PATH", None)

    sys_path = str(SCALE_AB.parent)
    import sys
    if sys_path not in sys.path:
        sys.path.insert(0, sys_path)
    import runpy
    ScaleLM = runpy.run_path(str(SCALE_AB))["ScaleLM"]
    molt_mod = runpy.run_path(str(MOLT_MOD))

    st = json.loads(STATS.read_text())
    V, D, SEQ = int(st["vocab"]), a.d, 256
    BATCH_EFETIVO = 1  # 1 sequencia de 256 tokens por passo (medido no loop)
    SEED = a.seed
    ids = np.load(IDS, mmap_mode="r")
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    torch.manual_seed(SEED)
    if dev == "cuda":
        torch.cuda.manual_seed_all(SEED)
        torch.cuda.reset_peak_memory_stats()
        torch.backends.cuda.enable_flash_sdp(False)
        torch.backends.cuda.enable_mem_efficient_sdp(False)

    tag = "molt-kv-d%d-s%d-%s" % (D, SEED, a.reuse)
    ckpt = B / "checkpoints" / (tag + ".pt")
    out = Path(a.out) if a.out else (B / (tag + "-modelo.json"))
    if a.smoke:
        ckpt = Path("/tmp/" + tag + "-smoke.pt")
        out = Path("/tmp/" + tag + "-smoke.json")

    # ---- modelo: MoLT-KV, e o OFF e' a MESMA variante sem a memoria ----
    if a.reuse == "on":
        model = molt_mod["build"](V, D)
    else:
        # OFF: mesma classe, memoria sempre None (loops identicos, sem reuso)
        class _Off(molt_mod["MoltScaleLM"]):
            def forward(self, x, causal=False, return_all_loops=False):
                t = x.shape[1]
                emb = self.tok(x) + self.pos(torch.arange(t, device=x.device))
                h = emb
                for i, blk in enumerate(self.blocks):
                    if i == 2:
                        loop_outs = []
                        for _l in range(self.N_LOOPS):
                            h_in = emb
                            if self.scale_in:
                                h_in = torch.nn.functional.normalize(h_in, dim=-1)
                            h, _ = self._loop_block(blk, h_in, None, causal)
                            loop_outs.append(self.head(self.ln(h)))
                        return loop_outs if return_all_loops else loop_outs[-1]
                    h = blk(h, causal=causal)
                return self.head(self.ln(h))
        model = _Off(V, D)
    model = model.to(dev)
    nparams = sum(p.numel() for p in model.parameters())
    n = int(len(ids) * 0.99)
    train, val = ids[:n], ids[n:]

    def loop_outputs(m, xs):
        """Roda o modelo devolvendo as saidas de todos os loops (loop forcing)."""
        outs = m(xs, causal=True, return_all_loops=True)
        return outs if isinstance(outs, list) else [outs]

    def loss_loop_forcing(outs, ys):
        """Loss = MEDIA sobre os loops (o paper supervisiona todo loop)."""
        tot = 0.0
        for o in outs:
            tot = tot + F.cross_entropy(o.reshape(-1, V).float(),
                                         ys.reshape(-1))
        return tot / len(outs)

    def evaluate():
        model.eval()
        vl = corr = tot = 0
        with torch.no_grad():
            for k in range(0, min(200000, len(val) - SEQ * 8 - 1), SEQ * 8):
                xs = [val[k + j:k + j + SEQ] for j in range(0, SEQ * 8, SEQ)]
                x = torch.tensor(np.asarray(xs), dtype=torch.long, device=dev)
                y = torch.tensor(np.asarray([val[k + j + 1:k + j + 1 + SEQ]
                                             for j in range(0, SEQ * 8, SEQ)]),
                                 dtype=torch.long, device=dev)
                with torch.autocast(device_type="cuda", dtype=torch.bfloat16) \
                        if dev == "cuda" else torch.autocast(enabled=False):
                    outs = loop_outputs(model, x)
                    lg = outs[-1]
                vl += float(F.cross_entropy(lg.reshape(-1, V).float(),
                                            y.reshape(-1), reduction="sum"))
                corr += int((lg.argmax(-1) == y).sum())
                tot += y.numel()
        model.train()
        return round(vl / max(tot, 1), 4), round(corr / max(tot, 1), 4)

    print(json.dumps({"event": "corpus150-init", "tokens": len(ids),
                      "vocab": V, "params": nparams, "smoke": a.smoke,
                      "steps": [a.phase1, a.phase2],
                      "variant": "molt_kv", "reuse": a.reuse, "seed": SEED,
                      "d": D, "batch_efetivo": BATCH_EFETIVO,
                      "tokens_reais_por_semente": (a.phase1 + a.phase2) * SEQ
                      * BATCH_EFETIVO}), flush=True)
    t0 = time.time()
    step = 0
    curve = []
    rng = np.random.default_rng(SEED)
    for phase, lr, steps in ((1, 1e-4, a.phase1), (2, 1e-5, a.phase2)):
        opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=0.01,
                                fused=(dev == "cuda"))
        for local in range(1, steps + 1):
            step += 1
            k = rng.integers(0, len(train) - SEQ - 2)
            x = torch.tensor(np.asarray(train[k:k + SEQ]), dtype=torch.long,
                             device=dev).unsqueeze(0)
            y = torch.tensor(np.asarray(train[k + 1:k + 1 + SEQ]),
                             dtype=torch.long, device=dev).unsqueeze(0)
            if local <= 500:
                for g in opt.param_groups:
                    g["lr"] = lr * max(1e-3, local / 500)
            elif local == 501:
                for g in opt.param_groups:
                    g["lr"] = lr
            with torch.autocast(device_type="cuda", dtype=torch.bfloat16) \
                    if dev == "cuda" else torch.autocast(enabled=False):
                outs = loop_outputs(model, x)
                loss = loss_loop_forcing(outs, y)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            if step % 8000 == 0:
                vl, ac = evaluate()
                curve.append({"step": step, "val_loss": vl, "acc": ac})
                print(json.dumps({"step": step, "phase": phase,
                                  "loss": round(float(loss.detach()), 4),
                                  "val": vl, "acc": ac}), flush=True)
    vl, ac = evaluate()
    secs = time.time() - t0
    ckpt.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"state": model.state_dict(), "vocab": V, "d": D, "seq": SEQ,
                "step": step, "seed": SEED, "variant": "molt_kv",
                "reuse": a.reuse}, ckpt)
    tokens_reais = step * SEQ * BATCH_EFETIVO
    r = {"event": "corpus150", "corpus": str(IDS), "vocab": V, "d": D,
         "seed": SEED, "steps": step, "variant": "molt_kv", "reuse": a.reuse,
         "val_loss": vl, "acc": ac, "seconds": round(secs, 1),
         "tokens_per_second": round(tokens_reais / secs, 1),
         "tokens_reais": tokens_reais,
         "batch_efetivo": BATCH_EFETIVO,
         "peak_vram_bytes": int(torch.cuda.max_memory_allocated())
         if dev == "cuda" else 0,
         "checkpoint": str(ckpt), "curve": curve,
         "gate": "val<=1,4058 e acc>=0,6267",
         "orcamento_pareado": tokens_reais == 40960000}
    out.write_text(json.dumps(r, indent=2, ensure_ascii=False) + "\n")
    print("RESULT " + json.dumps({k: r[k] for k in (
        "val_loss", "acc", "seconds", "tokens_per_second",
        "tokens_reais", "orcamento_pareado")}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
