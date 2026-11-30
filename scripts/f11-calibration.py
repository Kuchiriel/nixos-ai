#!/usr/bin/env python3
"""F11: calibracao confianca vs acerto (ECE) em 150M, seed 44.

Mesmo protocolo do F10 (100 prompts, contexto 64 -> alvo 16), mas mede:
  - confianca p(top1) no primeiro token
  - entropia da distribuicao no primeiro token
  - acerto do primeiro token
  - ECE (expected calibration error, 10 bins)
Decide se '3 tokens ate entropia baixa' era sobreconfianca do ngpt.
"""
from __future__ import annotations
import argparse, json, math, random
from pathlib import Path
import torch
import torch.nn.functional as F

SRC = Path("/home/nixos/projects/nixos-ai/scripts/scale-loop-ab.py")
DATA = Path("/home/nixos/projects/build-nanogpt/input.txt")


def ece(conf, corr, bins=10):
    out = 0.0
    for i in range(bins):
        lo, hi = i / bins, (i + 1) / bins
        idx = [j for j, c in enumerate(conf) if lo <= c < hi]
        if not idx:
            continue
        ac = sum(corr[j] for j in idx) / len(idx)
        av = sum(conf[j] for j in idx) / len(idx)
        out += len(idx) / len(conf) * abs(ac - av)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--variant", choices=["plain", "ngpt_only"], required=True)
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--seed", type=int, default=44)
    ap.add_argument("--steps", type=int, default=2400)
    ap.add_argument("--prompts", type=int, default=100)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    import runpy
    ScaleLM = runpy.run_path(str(SRC))["ScaleLM"]
    random.seed(a.seed); torch.manual_seed(a.seed)
    if torch.cuda.is_available(): torch.cuda.manual_seed_all(a.seed)
    text = DATA.read_text(encoding="utf-8")
    n = int(len(text) * 0.9)
    chars = sorted(set(text)); stoi = {c: i for i, c in enumerate(chars)}
    ids = [stoi[c] for c in text[:n]]; vids = [stoi[c] for c in text[n:]]
    model = ScaleLM(len(chars), 1216, a.variant).to(a.device)
    opt = torch.optim.Adafactor(model.parameters(), lr=3e-4,
                                beta2_decay=-0.8, eps=(None, 0.001))
    model.train()
    for step in range(1, a.steps + 1):
        st = torch.randint(0, len(ids) - 128 - 1, (8,))
        x = torch.tensor([ids[k:k+128] for k in st.tolist()], device=a.device)
        y = torch.tensor([ids[k+1:k+1+128] for k in st.tolist()], device=a.device)
        with torch.autocast(device_type=a.device, dtype=torch.bfloat16):
            loss = F.cross_entropy(model(x).reshape(-1, len(chars)).float(), y.reshape(-1))
        opt.zero_grad(); loss.backward(); opt.step()
        if step % 600 == 0:
            print(json.dumps({"variant": a.variant, "step": step,
                              "loss": round(float(loss), 4)}), flush=True)
    model.eval()
    rng = random.Random(1234)
    starts = [rng.randint(0, len(vids) - 160) for _ in range(a.prompts)]
    confs, corrs, ents = [], [], []
    with torch.no_grad():
        for k in starts:
            ctx = vids[k:k+64]; target = vids[k+64:k+80]
            h = torch.tensor([ctx], device=a.device)
            logits = model(h)[:, -1, :].float()
            p = torch.softmax(logits, -1)
            conf = float(p.max())
            ent = float(-(p * p.log()).sum())
            pred = int(p.argmax())
            confs.append(conf); ents.append(ent); corrs.append(int(pred == target[0]))
    acc = sum(corrs) / len(corrs)
    r = {"variant": a.variant, "seed": a.seed, "prompts": a.prompts,
         "accuracy_first": round(acc, 4),
         "confidence_mean": round(sum(confs) / len(confs), 4),
         "entropy_mean": round(sum(ents) / len(ents), 4),
         "ECE10": round(ece(confs, corrs), 4),
         "overconfident_rate": round(sum(1 for c, ok in zip(confs, corrs) if c > 0.8 and not ok) / len(confs), 4)}
    Path(a.out).write_text(json.dumps(r, indent=2) + "\n")
    print("RESULT " + json.dumps(r), flush=True)


if __name__ == "__main__":
    raise SystemExit(main())
