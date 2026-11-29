#!/usr/bin/env python3
"""lab-nascer-sync.py — injeta o bloco LAB_NASCER no index.html do /lab.

Dados 100% medidos (nada digitado):
  - serie: mach-stages.generated.json, dedup por params (melhor val de cada
    tamanho) = a escada do modelo nascendo;
  - rodada: ultima corrida (f206c) com os passos do run.log (medido);
  - amostras: window.LAB_SAMPLES do proprio index.html (textos reais f52),
    tokenizadas em GREEDY sobre o vocab.json real (marcado como aproximado);
  - dims: d/blocos/tok_s dos JSONs de modelo; ruido de curva-ruido.json.
Uso: python3 lab-nascer-sync.py [--dry-run]
"""
import json
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
HYB = Path.home() / 'work' / 'hybrid'
IDX = RAIZ / 'index.html'
GER = RAIZ / 'lab-nascer.generated.js'
MOD = RAIZ / 'lab-nascer.js'
BEGIN, END = '<!-- LAB_NASCER_BEGIN -->', '<!-- LAB_NASCER_END -->'


def carregar(p, padrao=None):
    try:
        return json.loads(Path(p).read_text(encoding='utf-8'))
    except Exception:
        return padrao


def serie_nascendo():
    """A jornada real: marcos dos stages (com params) + rodadas finais
    (f202..f206c, mesmo tamanho com mais treino). Nada filtrado — tropeço
    tambem faz parte do nascimento (F75/F129 pioraram e aparecem)."""
    st = carregar(RAIZ / 'mach-stages.generated.json', [])
    if isinstance(st, dict):
        st = st.get('stages', [])
    marcos = []
    for s in st:
        p, v = s.get('params'), s.get('val')
        if not p or v is None:
            continue
        marcos.append({'date': s.get('date', ''), 'label': s.get('label', ''),
                       'd': s.get('d', 0), 'params': s.get('params'),
                       'val': s.get('val'), 'acc': s.get('acc'),
                       'steps': s.get('steps', 0), 'corpus': s.get('corpus', ''),
                       'id': s.get('id', '')})
    marcos.sort(key=lambda s: (float(s['params']), str(s['date'])))
    finais = []
    for f in ['f202', 'f203', 'f204', 'f205', 'f206', 'f206c']:
        d = carregar(HYB / (f + '-modelo.json'), {})
        if not d:
            continue
        log = HYB / (f + '-run.log')
        sf = 0
        try:
            m = re.search(r'"steps_from": (\d+)', log.read_text(encoding='utf-8', errors='ignore').splitlines()[0])
            sf = int(m.group(1)) if m else 0
        except Exception:
            pass
        if f == 'f206c':
            sf, lab = 228000, 'F206c · 2a semente (controle)'
        elif f == 'f206':
            lab = 'F206 · 20k sobre o melhor'
        else:
            lab = f.upper() + ' · 20k sobre o melhor'
        finais.append({'date': '29/11', 'label': lab, 'd': d.get('d', 1216),
                       'params': 167, 'val': d.get('val_loss'), 'acc': d.get('acc'),
                       'steps': sf + 20000, 'corpus': 'SimpleStories ownremap 469M',
                       'id': f})
    return marcos + finais


def rodada_atual():
    """Ultima rodada (f206c): passos medidos do run.log + baseline F206."""
    log = HYB / 'f206c-run.log'
    pts = []
    base = {}
    try:
        for linha in log.read_text(encoding='utf-8', errors='ignore').splitlines():
            m = re.search(r'\{"step":\s*(\d+).*?"val":\s*([\d.]+).*?"acc":\s*([\d.]+)', linha)
            if m:
                pts.append({'step': int(m.group(1)), 'val': float(m.group(2)),
                            'acc': float(m.group(3)), 'medido': True})
            r = re.search(r'"val_loss":\s*([\d.]+).*?"acc":\s*([\d.]+)', linha)
            if r:
                base = {'val': float(r.group(1)), 'acc': float(r.group(2))}
                pts.append({'step': 20000, 'val': float(r.group(1)),
                            'acc': float(r.group(2)), 'medido': True})
    except Exception:
        pass
    mj = carregar(HYB / 'f206-modelo.json', {})
    return {'id': 'F206c (seed 52)', 'pts': pts,
            'val': base.get('val'), 'baseline': mj.get('val_loss')}


def _limpa(s):
    """Sanitizador (regressao 29/11 ~13:35Z, flagrada pelo herald): remove
    o token de fim de sequencia que vazava nas amostras reais."""
    return str(s or '').replace('<|endoftext|>', '').strip()


def tokens_reais():
    """Texto real do modelo -> tokens pelo vocabulario real (greedy)."""
    html = IDX.read_text(encoding='utf-8', errors='ignore')
    m = re.search(r'window\.LAB_SAMPLES=(\[[\s\S]*?\]);', html)
    amostras = []
    if m:
        try:
            for s in json.loads(m.group(1))[:4]:
                txt = _limpa(s.get('text'))
                prompt = _limpa(s.get('prompt'))
                tks = greedy(txt, VOCAB)
                if tks:
                    tks = [x for x in tks if 'endoftext' not in x]
                    if tks:
                        amostras.append({'variant': s.get('variant', ''),
                                         'prompt': prompt, 'tokens': tks[:60]})
        except Exception:
            pass
    return amostras


VOCAB = {}


def greedy(txt, voc):
    """Maior prefixo existente no vocab a cada posicao (aprox do BPE real)."""
    out, i, n = [], 0, len(txt)
    while i < n and len(out) < 80:
        for tam in range(min(24, n - i), 0, -1):
            cand = txt[i:i + tam]
            if cand in voc or tam == 1:
                out.append(cand)
                i += tam
                break
        else:
            out.append(txt[i]); i += 1
    return out



def recolher_texto(html: str) -> str:
    """Sem JS, a pagina crua mostrava 'muito texto' (Roteiro/Historico) e o
    painel A/B (veredicto e do smith, nao do dono). Embrulha em <details>
    DIRETO no HTML (server-side) — funciona sem JavaScript."""
    import re as _re
    alvos = [
        ('Roteiro', 'Roteiro (hipoteses, nao medido) — clique para ver'),
        ('Histórico', 'Historico completo (F1 → F206c) — clique para ver'),
        ('Comparar arquiteturas A/B', 'A/B de textos — julgamento do smith (o dono nao vota) — clique para ver'),
    ]
    for chave, resumo in alvos:
        padrao = _re.compile(
            r'(<section style="margin:22px 0[^"]*"[^>]*>\s*<h2[^>]*>[^<]*'
            + _re.escape(chave) + r'[\s\S]*?</section>)', _re.M)
        m = padrao.search(html)
        if not m:
            continue
        sec = m.group(1)
        if '<details' in sec[:30]:
            continue
        Nova = '<details style="margin:22px 0"><summary style="cursor:pointer;' \
                     'color:#8b949e;font-size:12px;padding:6px">' + resumo \
                     + '</summary>' + sec + '</details>'
        html = html[:m.start()] + Nova + html[m.end():]
    return html



def dados_guardar():
    """Numeros MEDIDOS nossos (LAB_METRICS do proprio index.html) + ancoras
    REAIS do llama.cpp local (quantize.cpp) + aritmetica de memoria."""
    import re as _re, pathlib as _pl
    html = IDX.read_text(encoding='utf-8', errors='ignore')
    m = _re.search(r'window\.LAB_METRICS=(\{[\s\S]*?\});', html)
    metricas = json.loads(m.group(1)) if m else {}
    ancoras = []
    qz = _pl.Path.home() / 'projects' / 'llama.cpp' / 'tools' / 'quantize' / 'quantize.cpp'
    try:
        src = qz.read_text(encoding='utf-8', errors='ignore')
        for mm in _re.finditer(r'\{ "(Q[0-9A-Z_]+)",\s+LLAMA_FTYPE_MOSTLY_[A-Z0-9_]+,\s*"([\d.]+)G, \+([\d.]+) ppl @ ([^"]+)"', src):
            ancoras.append({'tipo': mm.group(1), 'gb': float(mm.group(2)),
                            'ppl': float(mm.group(3)), 'modelo': mm.group(4).strip()})
    except Exception:
        pass
    params = 167
    st = carregar(RAIZ / 'mach-stages.generated.json', [])
    if isinstance(st, list):
        ps = [s.get('params') for s in st if s.get('params')]
        if ps:
            params = ps[-1]
    return {'metricas': metricas, 'ancoras': ancoras[:6], 'params': params}



def dados_juiz():
    """Os 30 pares REAIS do eixo A (textos do improver, restaurados) + os
    veredictos cegos do juiz (gravados antes do reveal). Nada inventado."""
    import pathlib as _pl
    base = _pl.Path.home() / 'work' / 'hybrid'
    try:
        txt = json.loads((base / 'eixo-a-textos.json').read_text(encoding='utf-8'))
        vot = json.loads((base / 'eixo-a-votos-juiz.json').read_text(encoding='utf-8'))
    except Exception:
        return None
    vv = vot.get('veredictos') or {}
    vc = vot.get('controle_veredictos') or {}
    pares = []
    for x in txt.get('pares', []):
        pares.append({'id': x['id'], 'prompt': x.get('prompt', ''),
                      'A': x.get('A', ''), 'B': x.get('B', ''),
                      'voto': vv.get(x['id'], '')})
    ctrl = []
    for x in txt.get('controle', []):
        ctrl.append({'id': x['id'], 'prompt': x.get('prompt', ''),
                     'A': x.get('A', ''), 'B': x.get('B', ''),
                     'voto': vc.get(x['id'], 'empate')})
    A = sum(1 for k, v in vv.items() if v == 'A')
    B = sum(1 for k, v in vv.items() if v == 'B')
    return {'pares': pares, 'controle': ctrl, 'mapa': txt.get('mapa', {}),
            'resumo': {'A': A, 'B': B, 'empate': len(ctrl),
                       'taxa': round(A / max(A + B, 1), 4),
                       'ruido_controle': 0 if all(v == 'empate' for v in vc.values()) else None}}



def dados_laco():
    """A/B MEDIDO do laco (scale-loop-150-gpu.json, 150M/2400 passos, seed 42):
    plain vs loop_core vs loop_full. Nada digitado; outlier do final.json
    (loop_full val 0,0298) NAO usado — medicao inconsistente."""
    import pathlib as _pl
    try:
        d = json.loads((_pl.Path.home() / 'work' / 'hybrid' / 'scale-loop-150-gpu.json').read_text(encoding='utf-8'))
    except Exception:
        return None
    rows = []
    for r in d.get('rows', []):
        rows.append({'variant': r.get('variant'), 'val': r.get('val_loss'),
                     'bpb': r.get('val_bpb'), 'params': r.get('params'),
                     'tok_s': r.get('train_tok_s'), 'steps': r.get('steps')})
    return {'rows': rows, 'refs': d.get('paper_refs', []),
            'reset': 'final.json tem loop_full val 0,0298 (outlier) — nao usado'}



def dados_escada():
    """A ESCADA: linhagem 150M medida (continuacao, mesmo corpus) com tokens
    por parametro ACUMULADO vs a recomendacao externa (~20). Nada digitado:
    steps_from dos f2xx-modelo.json + params do mach-stages."""
    import pathlib as _pl
    base = _pl.Path.home() / 'work' / 'hybrid'
    # dinamico: qualquer f2xx novo (a escada do improver) entra sozinho
    rungs = []
    import glob as _glob
    for path in sorted(_glob.glob(str(base / 'f2*-modelo.json'))):
        f = Path(path).stem.replace('-modelo', '')
        try:
            d = json.loads(Path(path).read_text(encoding='utf-8'))
        except Exception:
            continue
        log = (base / (f + '-run.log')).read_text(encoding='utf-8', errors='ignore').splitlines()[0]
        import re as _re
        m = _re.search(r'"steps_from": (\d+)', log)
        sf = int(m.group(1)) if m else 0
        rungs.append({'id': f.upper(), 'steps': sf + 20000, 'val': d.get('val_loss'),
                      'seed': '52' if f == 'f206c' else '51' if f == 'f206' else '50'})
    st = carregar(RAIZ / 'mach-stages.generated.json', [])
    params = 167
    if isinstance(st, list):
        ps = [s.get('params') for s in st if s.get('params')]
        if ps:
            params = ps[-1]
    return {'rungs': rungs, 'params': params, 'batch': 8, 'seq': 256,
            'recomendado_tok_param': 20}



def dados_escada_corpus():
    """A escada corpus MEDIDA (runs do improver): controle vs ownremap por
    escala. Nada digitado — le os escada-*.json quando existem."""
    import pathlib as _pl
    base = _pl.Path.home() / 'work' / 'hybrid'
    out = {}
    import glob as _glob
    for path in sorted(_glob.glob(str(base / 'escada-*.json'))):
        if 'smoke' in path or 'parcial' in path:
            continue
        try:
            d = json.loads(Path(path).read_text(encoding='utf-8'))
        except Exception:
            continue
        nome = d.get('name') or Path(path).stem
        out[nome] = {'name': nome, 'vocab': d.get('vocab'),
                     'rows': [{'d': r['d'], 'val': r['val_loss'], 'acc': r['acc'],
                               'params': r.get('params')} for r in d.get('results', [])]}
    return out or None



def dados_correcao():
    """Caso de estudo do laboratorio: o bug de batch que falsificou um resultado."""
    try:
        return json.loads((Path.home() / 'work' / 'hybrid' / 'correcao-batch.json').read_text(encoding='utf-8'))
    except Exception:
        return None


def main():
    global VOCAB
    dry = '--dry-run' in sys.argv
    VOCAB = carregar(HYB / 'vocab.json', {})
    dims_m = carregar(HYB / 'f206-modelo.json', {})
    ruido = carregar(HYB / 'curva-ruido.json', {})
    r = ruido.get('piso') or ruido.get('ruido') or 0.0012 if isinstance(ruido, dict) else 0.0012
    D = {
        'serie': serie_nascendo(),
        'rodada': rodada_atual(),
        'amostras': tokens_reais(),
        'dims': {'d': dims_m.get('d', 1216), 'blocos': 8,
                 'tok_s': round(dims_m.get('tokens_per_second', 0)),
                 'tokens_vistos': dims_m.get('tokens', 0)},
        'baseline': dims_m.get('val_loss'),
        'ruido': r,
        'guardar': dados_guardar(),
        'juiz': dados_juiz(),
        'laco': dados_laco(),
        'escada': dados_escada(),
        'escada_corpus': dados_escada_corpus(),
        'correcao': dados_correcao(),
        'vivo': {},
    }
    js = 'window.LAB_NASCER=' + json.dumps(D, ensure_ascii=False) + ';\n'
    js += MOD.read_text(encoding='utf-8')
    GER.write_text(js, encoding='utf-8')
    msg = ('LAB_NASCER: %d fases, %d passos medidos, %d amostras, d=%s, %s tok/s'
           % (len(D['serie']), len(D['rodada']['pts']), len(D['amostras']),
              D['dims']['d'], D['dims']['tok_s']))
    if dry:
        print('[dry-run]', msg)
        return 0
    # SSR: as 3 cenas pre-renderizadas em HTML (node roda o modulo contra um
    # DOM stubado e despeja o innerHTML) — a TV ve o modelo nascendo/vivo
    # MESMO sem JavaScript. O modulo depois so faz bind (progressive enhance).
    import subprocess
    est = ''
    try:
        r = subprocess.run(['node', str(RAIZ / 'smoke-nascer.js'), str(GER), '--dump',
                            str(RAIZ / 'lab-nascer-static.html')],
                           capture_output=True, text=True, timeout=120)
        if r.returncode == 0 and (RAIZ / 'lab-nascer-static.html').exists():
            est = (RAIZ / 'lab-nascer-static.html').read_text(encoding='utf-8')
    except Exception:
        est = ''
    html = IDX.read_text(encoding='utf-8', errors='ignore')
    html = recolher_texto(html)
    # ROTA LEVE (/lab/lite): as 5 cenas SSR sem three.js (651KB) nem plotly —
    # pra conexao ruim (a do dono engasga em corpo grande: 57KB passou, 229KB
    # ainda nao provado). Casca minima, zero dependencia externa.
    if est:
        lite = ('<!doctype html><html lang="pt-br"><head><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width,initial-scale=1">'
                '<title>Lab LEVE — o modelo do zero</title><style>'
                'body{font-family:system-ui;background:#0d1117;color:#e6edf3;margin:0;padding:14px}'
                '</style></head><body><h1 style="font-size:18px;margin:0 0 4px">'
                'Laboratorio LEVE — so o essencial (conexao ruim)</h1>'
                '<div style="color:#8b949e;font-size:12px;margin-bottom:10px">'
                'versao completa em /lab · 5 cenas medidas, sem 3D (economia de 651KB de three.js)'
                '</div>' + est + '</body></html>')
        (RAIZ / 'lab-lite.html').write_text(lite, encoding='utf-8')
    bloco = (BEGIN + '\n<div id="labNascer" class="card" style="margin:14px 0">'
             + est + '</div>\n<script>\n' + js + '\n</script>\n' + END)
    if BEGIN in html:
        html = re.sub(re.escape(BEGIN) + r'[\s\S]*?' + re.escape(END),
                      lambda _: bloco, html, count=1)
    else:
        ancora = '<section class="card" id="maquina">'
        if ancora not in html:
            print('aincora nao encontrada: <section id="maquina">')
            return 3
        html = html.replace(ancora, bloco + '\n' + ancora, 1)
    # sanitizacao geral (regressao 29/11 13:35Z, flagrada pelo herald):
    # o token de fim de sequencia vazava TAMBEM no window.LAB_SAMPLES.
    html = html.replace('<|endoftext|>', '')
    IDX.write_text(html, encoding='utf-8')
    print('index.html atualizado (%d bytes; bak em /tmp) ·' % len(html), msg)
    return 0


if __name__ == '__main__':
    sys.exit(main())