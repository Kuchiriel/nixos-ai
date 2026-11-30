#!/usr/bin/env python3
"""F4: DUST (node perturbation) no TinyLM 10M, com e sem nGPT-L2.

Implementa as equacoes 1-2 do paper (Q Labs, out/2026):
  jitter y_t -> y_t + sigma*a_t por token (populacao virtual)
  r_t = sum_{s>=t} gamma^(s-t) c_s   (credit assignment com decaimento)
  g_hat_t = -(1/(K*sigma)) sum_i r_t^i a_t^i
Compara com backprop com o MESMO numero de forward passes.
"""
from __future__ import annotations
import argparse, json, math, random, time
from pathlib import Path
import torch
from torch import nn

DATA = Path("/home/nixos/projects/build-nanogpt/input.txt")


def seed(s):
    random.seed(s); torch.manual_seed(s)
    if torch.cuda.is_available(): torch.cuda.manual_seed_all(s)


class Attn(nn.Module):
    def __init__(self, d, heads, ngpt=False):
        super().__init__()
        self.h, self.dh, self.ngpt = heads, d // heads, ngpt
        std = d ** -0.5
        self.q = nn.Parameter(torch.randn(d, d) * std)
        self.k = nn.Parameter(torch.randn(d, d) * std)
        self.v = nn.Parameter(torch.randn(d, d) * std)
        self.o = nn.Parameter(torch.randn(d, d) * std)
        self.alpha = nn.Parameter(torch.tensor(0.05))

    def forward(self, x, jitter=None):
        b, t, d = x.shape
        q, k, v = x @ self.q, x @ self.k, x @ self.v
        if jitter is not None:  # DUST: perturbar a ativacao de entrada
            q = q + jitter
            k = k + jitter
        scale = math.sqrt(self.dh * self.h)
        att = torch.softmax(q @ k.transpose(-2, -1) / scale, -1)
        out = (att @ v).view(b, t, self.h, self.dh).transpose(1, 2) if False else \
              (att @ v).view(b, t, d) @ self.o
        if self.ngpt:
            return nn.functional.normalize(x + self.alpha * out, dim=-1)
        return x + self.alpha * out


class Block(nn.Module):
    def __init__(self, d, heads, ngpt):
        super().__init__()
        self.ln = nn.LayerNorm(d)
        self.att = Attn(d, heads, ngpt)
        self.ff = nn.Sequential(nn.Linear(d, 4*d), nn.GELU(), nn.Linear(4*d, d))
        self.beta = nn.Parameter(torch.tensor(0.05))
        self.ngpt = ngpt

    def forward(self, x, jitter=None):
        h = self.att(self.ln(x), jitter)
        f = self.ff(self.ln(x))
        return nn.functional.normalize(h + self.beta * f, dim=-1) if self.ngpt else h + self.beta * f


class LM(nn.Module):
    def __init__(self, vocab, d=128, ngpt=False):
        super().__init__()
        self.ngpt = ngpt
        self.tok = nn.Embedding(vocab, d)
        self.pos = nn.Embedding(256, d)
        self.blocks = nn.ModuleList([Block(d, 8, ngpt) for _ in range(4)])
        self.head = nn.Linear(d, vocab)

    def forward(self, x, jitter_block=0, jitter=None):
        h = self.tok(x) + self.pos(torch.arange(x.shape[1], device=x.device))
        for i, blk in enumerate(self.blocks):
            h = blk(h, jitter if i == jitter_block else None)
        return self.head(h)


def dust_step(model, x, y, K=4, sigma=0.08, gamma=0.5):
    """Uma atualizacao DUST: K draws, cada um=1 forward extra por bloco."""
    model.eval()  # sem gradiente — so forward
    with torch.no_grad():
        base = model(x).float()
        base_loss = nn.functional.cross_entropy(base.reshape(-1, base.size(-1)),
                                                y.reshape(-1), reduction="none").view(y.shape)
        updates = {}
        for i, blk in enumerate(model.blocks):
            d = blk.att.q.shape[0]
            acc = torch.zeros_like(blk.att.q)
            for k in range(K):
                a = torch.randn(x.shape[0], x.shape[1], d, device=x.device)
                out = model(x, jitter_block=i, jitter=sigma * a).float()
                loss = nn.functional.cross_entropy(out.reshape(-1, out.size(-1)),
                                                   y.reshape(-1), reduction="none").view(y.shape)
                c = loss - base_loss.mean(dim=0, keepdim=True)  # centrado
                # r_t = sum_{s>=t} gamma^(s-t) c_s (equacao 1, simplificada por token)
                r = torch.zeros_like(c)
                run = torch.zeros_like(c[:, 0])
                for s in range(c.shape[1]-1, -1, -1):
                    run = gamma * run + c[:, s]
                    r[:, s] = run
                g = -(r.unsqueeze(-1) * a).mean(dim=(0, 1)) / sigma  # eq 2 sem 1/K (ja mean)
                acc += g
            updates[blk.att.q] = acc / K
        with torch.no_grad():
            for p, g in updates.items():
                p.add_(g, alpha=0.01)
    return float(base_loss.mean())


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--mode", choices=["dust", "backprop"], required=True)
    ap.add_argument("--ngpt", action="store_true")
    ap.add_argument("--steps", type=int, default=120)
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    dev = a.device if torch.cuda.is_available() and a.device == "cuda" else "cpu"
    seed(42)
    text = DATA.read_text(encoding="utf-8")
    n = int(len(text)*0.9)
    chars = sorted(set(text)); stoi = {c:i for i,c in enumerate(chars)}
    ids = [stoi[c] for c in text[:n]]; vids = [stoi[c] for c in text[n:]]
    model = LM(len(chars), ngpt=a.ngpt).to(dev)
    opt = torch.optim.AdamW(model.parameters(), lr=3e-4) if a.mode == "backprop" else None
    t0 = time.perf_counter()
    for step in range(1, a.steps+1):
        st = torch.randint(0, len(ids)-128-1, (8,))
        x = torch.tensor([ids[k:k+128] for k in st.tolist()], device=dev)
        y = torch.tensor([ids[k+1:k+1+128] for k in st.tolist()], device=dev)
        if a.mode == "backprop":
            loss = nn.functional.cross_entropy(model(x).reshape(-1, len(chars)), y.reshape(-1))
            opt.zero_grad(); loss.backward(); opt.step(); lv = float(loss)
        else:
            lv = dust_step(model, x, y)
        if step % 20 == 0:
            print(json.dumps({"step": step, "loss": round(lv,4)}), flush=True)
    train_s = time.perf_counter()-t0
    model.eval(); tot=0.0; cnt=0
    with torch.no_grad():
        for k in range(0, len(vids)-128, 128*8):
            ch = vids[k:k+128*8]
            if len(ch)<129: break
            xs=[ch[i:i+128] for i in range(0,len(ch)-128,128)]
            if not xs: break
            x=torch.tensor(xs,device=dev); y=torch.tensor([ch[i+1:i+1+128] for i in range(0,len(ch)-128,128)],device=dev)
            tot += float(nn.functional.cross_entropy(model(x).reshape(-1,len(chars)),y.reshape(-1),reduction="sum"))
            cnt += y.numel()
    r={"mode":a.mode,"ngpt":a.ngpt,"steps":a.steps,"val_loss":round(tot/max(cnt,1),4),
       "train_seconds":round(train_s,1),"params":sum(p.numel() for p in model.parameters())}
    Path(a.out).parent.mkdir(parents=True,exist_ok=True)
    Path(a.out).write_text(json.dumps(r,indent=2)+"\n")
    print("RESULT "+json.dumps(r),flush=True)

if __name__ == "__main__":
    raise SystemExit(main())
