#!/usr/bin/env python3
"""Gera 30 amostras reais (15 pares) com o checkpoint F52 para a galeria do /lab."""
import json, sys
from pathlib import Path
from collections import Counter
import torch, runpy
from transformers import GPT2TokenizerFast

CKPT = Path('/home/nixos/work/hybrid/checkpoints/f52-150m-68k-s42-best.pt')
OUT = Path('/home/nixos/work/hybrid/lab-gallery-samples.json')
PROMPTS = [
    'Once upon a time', 'The little girl', 'One day, a dog', 'In the garden',
    'A small red car', 'The brave boy', 'At the beach', 'My best friend',
    'The old tree', 'A rainy morning', 'The cat and the mouse', 'A big castle',
    'The happy family', 'On the moon', 'A winter day',
]
dev = 'cuda' if torch.cuda.is_available() else 'cpu'
ck = torch.load(CKPT, map_location=dev, weights_only=False)
tk = GPT2TokenizerFast.from_pretrained(ck.get('tokenizer') or '/home/nixos/work/hybrid/gpt2-local', local_files_only=True)
st = json.load(open('/home/nixos/Books/corpora/tinystories-full-ids-stats.json'))
remap = {int(k): int(v) for k, v in st['remap'].items()}
rev = {i: w for w, i in remap.items()}
ScaleLM = runpy.run_path('/home/nixos/projects/nixos-ai/scripts/scale-loop-ab.py')['ScaleLM']
m = ScaleLM(ck['vocab'], ck['d'], 'ngpt_only').to(dev)
m.load_state_dict(ck['state'], strict=True); m.eval()
n = 60
samples = []
for i, prompt in enumerate(PROMPTS):
    for side in ('A', 'B'):
        torch.manual_seed(1000 + i * 2 + (0 if side == 'A' else 1))
        ids = [remap.get(w, 0) for w in tk.encode(prompt)[:ck['seq']]]
        h = torch.tensor([ids], device=dev)
        out = []
        with torch.no_grad():
            for _ in range(n):
                lg = m(h, causal=True)[0, -1, :]
                pr = torch.softmax(lg.float() / 0.8, -1)
                nxt = int(torch.multinomial(pr, 1))
                out.append(nxt)
                h = torch.cat([h, torch.tensor([[nxt]], device=dev)], dim=1)
        samples.append({'id': f'real-{i}-{side}', 'pair': f'real-{i}', 'side': side,
                        'variant': 'f52-150m-68k', 'prompt': prompt,
                        'text': prompt + ' ' + tk.decode([rev.get(j, 0) for j in out])})
    print(f'{i+1}/{len(PROMPTS)}', flush=True)
OUT.write_text(json.dumps({'event': 'LAB_GALLERY_REAL', 'model': 'f52-150m-68k-best',
                           'temperature': 0.8, 'tokens': n, 'device': dev,
                           'note': 'A/B sao duas amostragens independentes do MESMO modelo real; nao comparacao FP32/ternario',
                           'samples': samples}, ensure_ascii=False, indent=2))
print(json.dumps({'samples': len(samples), 'model': 'f52-150m-68k', 'device': dev}))
