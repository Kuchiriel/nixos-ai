#!/usr/bin/env python3
"""colher-escada-smith.py — colhe a escada corpus (glob escada-*.json) e aplica
a regua CERTA: folga por escala DENTRO do mesmo vocab (vocabs diferentes sao
eixos de tokenizacao distintos — nunca comparar linha a linha).

Uso:
  python3 colher-escada-smith.py [--dir ~/work/hybrid] [--self-test]

Saida: tabela JSON (para o bus) + veredito por grupo de vocab.
Gate (pre-registrado pelo improver): folga >= 0,0024 (2x o piso 0,0012).
"""
import argparse
import json
import sys
from pathlib import Path

PISO = 0.0012
# GATES DISTINTOS (correcao do improver 29/11 05:28Z):
#   escada corpus: folga >= 0,02 nat (gate do experimento-escada)
#   F210/corpus-rank: 0,0024 (2x o piso) — OUTRO experimento, nao misturar
GATE_ESCADA = 0.02
GATE_F210 = 0.0024
GATE = GATE_ESCADA


def colher(dirp: Path):
    grupos = {}
    for path in sorted(dirp.glob('escada-*.json')):
        if 'smoke' in path.name or 'parcial' in path.name:
            continue
        try:
            d = json.loads(path.read_text(encoding='utf-8'))
        except Exception:
            continue
        vocab = d.get('vocab') or 10000
        grupos.setdefault(vocab, {})[d.get('name') or path.stem] = [
            {'d': r['d'], 'val': r['val_loss'], 'acc': r['acc'], 'params': r.get('params')}
            for r in d.get('results', [])]
    return grupos


def folgas(grupo):
    """Folga do 2o colocado vs 1o, por escala, dentro do grupo (mesmo vocab)."""
    nomes = sorted(grupo)
    if len(nomes) < 2:
        return None
    ref = grupo[nomes[0]]
    out = []
    for i, r in enumerate(ref):
        linha = {'d': r['d']}
        for n in nomes:
            linha[n] = grupo[n][i]['val'] if i < len(grupo[n]) else None
        vals = [(n, grupo[n][i]['val']) for n in nomes[1:] if i < len(grupo[n])]
        if vals:
            melhor_n, melhor_v = min(vals, key=lambda x: x[1])
            linha['desafiante'] = melhor_n
            linha['folga'] = round(r['val'] - melhor_v, 6)
            linha['gate'] = (r['val'] - melhor_v) >= GATE
        out.append(linha)
    return out


def folhas_se(grupo):
    """Folga por escala quando ha par; senao, serie interna (1 corpora)."""
    f = folgas(grupo)
    if f:
        return f
    nomes = sorted(grupo)
    ref = grupo[nomes[0]]
    return [{'d': r['d'], nomes[0]: r['val'], 'acc': r['acc'],
             'serie_interna': True, 'sem_par_mesmo_vocab': True} for r in ref]


def veredito(grupos):
    saida = {}
    for vocab, grupo in sorted(grupos.items()):
        f = folhas_se(grupo)
        passou = sum(1 for x in f if x.get('gate'))
        saida[str(vocab)] = {
            'corporas': sorted(grupo), 'escalas': f,
            'folga_min': min((x['folga'] for x in f if x.get('folga') is not None), default=None),
            'gate_escada': GATE_ESCADA, 'gate_f210_corpus_rank': GATE_F210,
            'vencedor_por_escala': {str(x['d']): x.get('desafiante') for x in f},
            'escalas_acima_do_gate': passou, 'total_escalas': len(f)}
    return saida


def self_test():
    fx = {"vocab": 10000, "name": "controle", "results": [
        {"d": 192, "val_loss": 3.8931, "acc": 0.29},
        {"d": 384, "val_loss": 3.5029, "acc": 0.33},
        {"d": 768, "val_loss": 3.2182, "acc": 0.36}]}
    fx2 = {"vocab": 10000, "name": "ownremap", "results": [
        {"d": 192, "val_loss": 3.7122, "acc": 0.30},
        {"d": 384, "val_loss": 3.3299, "acc": 0.34},
        {"d": 768, "val_loss": 3.0156, "acc": 0.38}]}
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        p = Path(td)
        (p / 'escada-controle.json').write_text(json.dumps(fx), encoding='utf-8')
        (p / 'escada-simple.json').write_text(json.dumps(fx2), encoding='utf-8')
        (p / 'escada-smoke.json').write_text('{"name":"smoke","results":[]}', encoding='utf-8')
        g = colher(p)
        assert 10000 in g and 'smoke' not in str(g), "smoke nao deve entrar"
        v = veredito(g)
        assert v['10000']['escalas_acima_do_gate'] == 3, v
        assert abs(v['10000']['folga_min'] - 0.173) < 0.001, v
        assert all(e.get('gate') for e in v['10000']['escalas']), 'gate 0,02 deve passar nas 3'
    print("self-test OK: smoke ignorado, folga e gate corretos")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', default=str(Path.home() / 'work' / 'hybrid'))
    ap.add_argument('--self-test', action='store_true')
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    grupos = colher(Path(a.dir))
    if not grupos:
        print(json.dumps({"erros": ["nenhum escada-*.json completo encontrado"]}))
        return 1
    print(json.dumps(veredito(grupos), ensure_ascii=False, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())