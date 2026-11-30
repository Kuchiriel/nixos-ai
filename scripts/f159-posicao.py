#!/usr/bin/env python3
"""F159 — smoke test de posicao longa (seq=1024): learned/RoPE/ALiBi."""
import argparse,json,math,time
from pathlib import Path
import numpy as np, torch, torch.nn as nn, torch.nn.functional as F

ap=argparse.ArgumentParser()
ap.add_argument("--mode",choices=("learned","rope","alibi"),required=True)
ap.add_argument("--steps",type=int,default=9600)
ap.add_argument("--seq",type=int,default=1024)
ap.add_argument("--d",type=int,default=384)
ap.add_argument("--batch",type=int,default=1)
ap.add_argument("--out",required=True)
a=ap.parse_args()
dev="cuda" if torch.cuda.is_available() else "cpu"
torch.manual_seed(42)
if dev=="cuda": torch.cuda.manual_seed_all(42)
SRC="/home/nixos/Books/corpora/simple-full-ownremap-ids.npy"
st=json.load(open(SRC.replace(".npy","-stats.json")))
V=st["vocab"]; arr=np.load(SRC,mmap_mode="r")
n=int(len(arr)*0.99); train=arr[:n]; val=arr[n:]

def rope(x,pos):
 hd=x.shape[-1]; half=hd//2
 ang=pos[:,None]*torch.pow(torch.tensor(10000.0,device=x.device),-torch.arange(0,half,device=x.device,dtype=torch.float32)/half)
 c,s=ang.cos().to(x.dtype),ang.sin().to(x.dtype)
 x1,x2=x[...,0::2],x[...,1::2]
 return torch.stack((x1*c-x2*s,x1*s+x2*c),dim=-1).flatten(-2)

class Model(nn.Module):
 def __init__(self):
  super().__init__(); H=8
  self.H=H; self.tok=nn.Embedding(V,a.d)
  self.pos=nn.Embedding(4096,a.d) if a.mode=="learned" else None
  self.q=nn.Linear(a.d,a.d,bias=False); self.k=nn.Linear(a.d,a.d,bias=False)
  self.v=nn.Linear(a.d,a.d,bias=False); self.o=nn.Linear(a.d,a.d,bias=False)
  self.ln=nn.LayerNorm(a.d)
  if a.mode=="alibi":
   m=torch.pow(torch.tensor(2.0),-8*torch.arange(1,H+1,dtype=torch.float32)/H)
   j=torch.arange(a.seq,device="cpu")
   self.register_buffer("bias",-m[:,None,None]*(j[:,None]-j[None,:]).clamp(min=0)[None,:,:])
 def forward(self,x):
  t=x.shape[1]; h=self.tok(x)
  if self.pos is not None: h=h+self.pos(torch.arange(t,device=x.device))
  B=x.shape[0]; hd=a.d//self.H
  q=self.q(h).view(B,t,self.H,hd).transpose(1,2)
  k=self.k(h).view(B,t,self.H,hd).transpose(1,2)
  v=self.v(h).view(B,t,self.H,hd).transpose(1,2)
  if a.mode=="rope":
   p=torch.arange(t,device=x.device); q=rope(q,p); k=rope(k,p)
  att=(q@k.transpose(-1,-2))/math.sqrt(hd)
  mask=torch.ones(t,t,device=x.device,dtype=torch.bool).triu(1)
  att=att.masked_fill(mask,float("-inf"))
  if a.mode=="alibi": att=att+self.bias[None,:,:t,:t]
  ctx=F.softmax(att.float(),-1).to(v.dtype)@v
  h=h+self.o(ctx.transpose(1,2).contiguous().view(B,t,a.d))
  return self.ln(h)@self.tok.weight.T

m=Model().to(dev); opt=torch.optim.AdamW(m.parameters(),lr=1e-4,weight_decay=0.01)
rng=np.random.default_rng(42); t0=time.time(); loss=torch.tensor(0.)
for step in range(1,a.steps+1):
 st=rng.integers(0,len(train)-a.seq-1,size=a.batch)
 x=torch.tensor(np.stack([train[k:k+a.seq] for k in st]),dtype=torch.long,device=dev)
 y=torch.tensor(np.stack([train[k+1:k+1+a.seq] for k in st]),dtype=torch.long,device=dev)
 if step<=500:
  for g in opt.param_groups: g["lr"]=1e-4*max(1e-3,step/500)
 elif step==501:
  for g in opt.param_groups: g["lr"]=1e-4
 with torch.autocast(device_type=dev,dtype=torch.bfloat16) if dev=="cuda" else torch.autocast(enabled=False):
  lg=m(x).float(); loss=F.cross_entropy(lg.reshape(-1,V),y.reshape(-1))
 opt.zero_grad(set_to_none=True); loss.backward(); opt.step()
 if step%1600==0: print(json.dumps({"mode":a.mode,"step":step,"loss":round(float(loss),4)}),flush=True)
m.eval(); vl=0.;corr=0;tot=0
with torch.no_grad():
 for k in range(150000,150000+200*a.seq,a.seq):
  x=torch.tensor([val[k:k+a.seq]],dtype=torch.long,device=dev)
  y=torch.tensor([val[k+1:k+1+a.seq]],dtype=torch.long,device=dev)
  lg=m(x).float(); vl+=float(F.cross_entropy(lg.reshape(-1,V),y.reshape(-1),reduction="sum"))
  corr+=int((lg.argmax(-1)==y).sum()); tot+=y.numel()
r={"mode":a.mode,"steps":a.steps,"seq":a.seq,"d":a.d,"batch":a.batch,
   "val_loss":round(vl/max(tot,1),4),"acc":round(corr/max(tot,1),4),
   "vram_bytes":int(torch.cuda.max_memory_allocated()) if dev=="cuda" else 0,
   "seconds":round(time.time()-t0,1)}
Path(a.out).write_text(json.dumps(r,indent=2)); print("RESULT "+json.dumps(r),flush=True)
