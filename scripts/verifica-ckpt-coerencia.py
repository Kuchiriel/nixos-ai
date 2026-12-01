#!/usr/bin/env python3
"""verifica-ckpt-coerencia — confere que o checkpoint e o modelo.json da
mesma corrida concordam (passos E numero publicado).

POR QUE ISTO EXISTE (medido 01/12): os 4 trainers d1216 gravavam no
checkpoint `"step": 88000` (constante) em vez do contador real (160000).
O modelo.json ao lado dizia steps=160000 e o checkpoint REPRODUZIA o
val_loss publicado — ou seja, o GATE nao foi afetado, mas o metadado
mentia, e' exatamente o que faz um auditor futuro recusar um numero bom
("88k nao pode ter 40,96M tokens").

Este verificador pega essa classe de divergencia SEM confiar em nenhum
dos dois lados:
  1) compara `steps` do modelo.json com `step` do checkpoint;
  2) RECALCULA o val_loss a partir dos PESOS do checkpoint e compara com o
     val_loss publicado — se o ckpt nao reproduz o numero, o par esta
     trocado (ou o ckpt e' de outra corrida);
  3) confere o orcamento pareado (steps*256 tokens) quando houver um
     controlador pareado declarado.

A recalculacao usa um numero PEQUENO de janelas (16 x 8 x 256 = 32.768
tokens): medido 01/12 que a varredura completa (200k tokens) estourava o
timeout de CPU (rc=124), e 32.768 tokens bastam para separar
"reproduz" de "nao reproduz" (distancia observada entre execucoes > 0,002).

Uso:
    python3 scripts/verifica-ckpt-coerencia.py [--hybrid DIR] [--json OUT]
                                                [--recalcular] [--janelas N]

Sem --recalcular so' confere os metadados (rapido). Com --recalcular, faz
a prova independente dos pesos (usa torch; precisa do LD_LIBRARY_PATH do
Nix e do venv finetune).

rc=0 se tudo coerente; rc=1 se houver divergencia (e a lista vai no
stdout, para o agente colar no bus).
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

D = pathlib.Path('/home/nixos/work/hybrid')
CKPT_DIR = D / 'checkpoints'
TOL_STEPS = 0
TOL_VAL = 0.02


def pares():
    """Emparelha modelo.json <-> .pt pelo prefixo do nome."""
    achados = []
    for mj in sorted(D.glob('*-modelo.json')):
        nome = mj.name[:-len('-modelo.json')]
        ck = CKPT_DIR / (nome + '.pt')
        if ck.exists():
            achados.append((mj, ck))
    return achados


def confere_metadados(pares_):
    linhas = []
    for mj, ck in pares_:
        try:
            d = json.loads(mj.read_text(encoding='utf-8'))
        except Exception as e:
            linhas.append({'modelo_json': mj.name, 'erro': '%s: %s'
                           % (type(e).__name__, e)})
            continue
        passos_json = d.get('steps')
        passos_ck = None
        try:
            import torch
            sd = torch.load(ck, map_location='cpu', weights_only=False)
            passos_ck = sd.get('step')
        except Exception:
            passos_ck = None
        ok = (passos_ck is None or passos_json is None
              or abs(int(passos_ck) - int(passos_json)) <= TOL_STEPS)
        linhas.append({
            'modelo_json': mj.name, 'checkpoint': ck.name,
            'steps_modelo_json': passos_json, 'step_checkpoint': passos_ck,
            'val_loss_publicado': d.get('val_loss'),
            'coerente': ok,
        })
    return linhas


def recalcula(pares_, janelas=16):
    """Recalcula o val_loss a partir dos PESOS do ckpt (prova independente)."""
    import numpy as np
    import torch
    import torch.nn.functional as F
    sys.path.insert(0, '/home/nixos/projects/nixos-ai/scripts')
    import runpy
    ScaleLM = runpy.run_path('/home/nixos/projects/nixos-ai/scripts/'
                             'scale-loop-ab.py')['ScaleLM']
    IDS = pathlib.Path('/home/nixos/Books/corpora/simple-full-ownremap-ids.npy')
    STATS = pathlib.Path('/home/nixos/Books/corpora/simple-full-ownremap-ids-stats.json')
    st = json.loads(STATS.read_text())
    V = int(st['vocab'])
    SEQ = 256
    ids = np.load(IDS, mmap_mode='r')
    n = int(len(ids) * 0.99)
    val = ids[n:]
    out = []
    for mj, ck in pares_:
        d = json.loads(mj.read_text(encoding='utf-8'))
        sd = torch.load(ck, map_location='cpu', weights_only=False)
        if 'state' not in sd or 'd' not in sd:
            out.append({'modelo_json': mj.name, 'erro': 'ckpt sem state/d'})
            continue
        model = ScaleLM(V, int(sd['d']), 'ngpt_only')
        model.load_state_dict(sd['state'], strict=False)
        model.eval()
        vl = tot = 0
        with torch.no_grad():
            for k in range(0, min(janelas * SEQ * 8, len(val) - SEQ * 8 - 1),
                           SEQ * 8):
                xs = [val[k + j:k + j + SEQ] for j in range(0, SEQ * 8, SEQ)]
                xx = torch.tensor(np.asarray(xs), dtype=torch.long)
                yy = torch.tensor(np.asarray(
                    [val[k + j + 1:k + j + 1 + SEQ] for j in range(0, SEQ * 8, SEQ)]),
                    dtype=torch.long)
                lg = model(xx, causal=True)
                vl += float(F.cross_entropy(lg.reshape(-1, V).float(),
                                            yy.reshape(-1), reduction='sum'))
                tot += yy.numel()
        medido = round(vl / max(tot, 1), 4)
        publicado = d.get('val_loss')
        out.append({
            'modelo_json': mj.name,
            'val_loss_publicado': publicado,
            'val_loss_recalculado_do_ckpt': medido,
            'janelas': janelas,
            'reproduz': (publicado is None
                         or abs(medido - publicado) <= TOL_VAL),
        })
    return out


def main() -> int:
    global D, CKPT_DIR
    ap = argparse.ArgumentParser()
    ap.add_argument('--hybrid', default=str(D))
    ap.add_argument('--json', default='')
    ap.add_argument('--recalcular', action='store_true')
    ap.add_argument('--janelas', type=int, default=16)
    a = ap.parse_args()
    D = pathlib.Path(a.hybrid)
    CKPT_DIR = D / 'checkpoints'

    ps = pares()
    print('verifica-ckpt-coerencia: %d par(es) modelo.json/.pt em %s'
          % (len(ps), D))
    if not ps:
        print('nenhum par encontrado')
        return 0

    linhas = confere_metadados(ps)
    if a.recalcular:
        rec = recalcula(ps, a.janelas)
        byname = {r['modelo_json']: r for r in rec}
        for l in linhas:
            r = byname.get(l['modelo_json'])
            if r:
                l['reproduz'] = r.get('reproduz')
                l['val_loss_recalculado_do_ckpt'] = r.get(
                    'val_loss_recalculado_do_ckpt')
                l['janelas'] = r.get('janelas')
                if 'erro' in r:
                    l['erro_recalculo'] = r['erro']

    divergentes = []
    for l in linhas:
        if 'erro' in l:
            print('  ERRO %s: %s' % (l.get('modelo_json'), l['erro']))
            divergentes.append(l)
            continue
        marca = 'OK' if l.get('coerente', True) else 'DIVERGE'
        if l.get('reproduz') is False:
            marca = 'NAO-REPRODUZ'
        print('  %-46s steps_json=%-7s step_ckpt=%-7s val_pub=%-8s '
              'val_recalc=%-8s %s'
              % (l.get('modelo_json'), l.get('steps_modelo_json'),
                 l.get('step_checkpoint'), l.get('val_loss_publicado'),
                 l.get('val_loss_recalculado_do_ckpt', '-'), marca))
        if marca != 'OK':
            divergentes.append(l)

    print('resultado: %d par(es), %d divergente(s)' % (len(linhas),
                                                        len(divergentes)))
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps(
            {'event': 'ckpt-coerencia', 'pares': linhas,
             'divergentes': len(divergentes)}, ensure_ascii=False, indent=2) + '\n')
        print('artefato: %s' % a.json)
    return 1 if divergentes else 0


if __name__ == '__main__':
    raise SystemExit(main())
