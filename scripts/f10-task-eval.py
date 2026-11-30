#!/usr/bin/env python3
"""F10: tokens ate acerto em TAREFA REAL, 150M plain vs ngpt_only.

Tarefa: completion de caracteres com prompt fixo (contexto -> proximo char).
100 prompts determinísticos extrairdos do validation split; medir:
  - acurácia do primeiro token gerado
  - tokens gerados até acerto (com teacher-forcing do prefixo do alvo)
Mesmo Adafactor, seed 43, mesmos 2.46M tokens de treino.
"""
from __future__ import annotations
import argparse, json, math, random, time
from pathlib import Path
import torch
import torch.nn.functional as F

SRC = Path("/home/nixos/projects/nixos-ai/scripts/scale-loop-ab.py")
DATA = Path("/home/nixos/projects/build-nanogpt/input.txt")


def seed(s):
    random.seed(s); torch.manual_seed(s)
    if torch.cuda.is_available(): torch.cuda.manual_seed_all(s)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--variant", choices=["plain", "ngpt_only"], required=True)
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--seed", type=int, default=43)
    ap.add_argument("--steps", type=int, default=2400)
    ap.add_argument("--prompts", type=int, default=100)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    import runpy
    sm = runpy.run_path(str(SRC))
    ScaleLM, lo_steps = sm["ScaleLM"], sm["lo_steps"]
    seed(a.seed)
    text = DATA.read_text(encoding="utf-8")
    n = int(len(text) * 0.9)
    chars = sorted(set(text)); stoi = {c: i for i, c in enumerate(chars)}
    ids = [stoi[c] for c in text[:n]]; vids = [stoi[c] for c in text[n:]]
    d = 1216  # 150M
    model = ScaleLM(len(chars), d, a.variant).to(a.device)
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
    # --- avaliacao: 100 prompts fixos do validation ---
    model.eval()
    rng = random.Random(1234)
    starts = [rng.randint(0, len(vids) - 160) for _ in range(a.prompts)]
    correct_first = 0; total_tokens = 0; solved = 0; hits_at = []
    with torch.no_grad():
        for k in starts:
            ctx = vids[k:k+64]
            target = vids[k+64:k+80]  # 16 caracteres alvo
            h = torch.tensor([ctx], device=a.device)
            first = None; steps_used = 0
            for t in range(len(target)):
                logits = model(h)[:, -1, :]
                pred = int(logits.argmax(-1).item())
                steps_used += 1
                if first is None:
                    first = int(pred == target[0])
                if pred == target[t]:
                    solved += 1; hits_at.append(steps_used); break
                # teacher-forcing do caractere correto para continuar
                h = torch.cat([h, torch.tensor([[target[t]]], device=a.device)], dim=1)
            correct_first += first or 0
            total_tokens += steps_used
    r = {"variant": a.variant, "seed": a.seed, "prompts": a.prompts,
         "accuracy_first": round(correct_first / a.prompts, 4),
         "solved_rate": round(solved / a.prompts, 4),
         "tokens_until_correct_mean": round(total_tokens / a.prompts, 3),
         "tokens_until_correct_median": (sorted(hits_at)[len(hits_at)//2]
                                         if hits_at else None),
         "params": sum(p.numel() for p in model.parameters())}
    Path(a.out).write_text(json.dumps(r, indent=2) + "\n")
    print("RESULT " + json.dumps(r), flush=True)


if __name__ == "__main__":
    raise SystemExit(main())
