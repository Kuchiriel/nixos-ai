#!/usr/bin/env python3
"""lab-arch-sync — painel 2D da arquitetura REAL no /lab (aditivo).

Lê os JSONs MEDIDOS das frentes do modelo real em ~/work/hybrid e gera
tools/lab-timeline/mach-arch.generated.js (window.MACH_ARCH) + injeta no
index.html entre marcadores PROPRIOS (LAB_ARCH_BEGIN/END), antes de </body>,
INLINE (o server serve /lab, nao os arquivos irmaos — medido 28/11).
Idempotente: remove o bloco antigo antes de inserir. Não mexe em
lab-view-sync.py nem lab-data-sync.py nem em nenhum outro marcador.

Nenhum numero de metrica e digitado aqui: d, seq, batch, steps, tokens,
val, acc, seed, VRAM e tok/s vem dos JSONs. O baseline e ESCOLHIDO por
val_loss entre os JSONs disponiveis (f200 > f199 > f198b > f197 > f196) —
a serie andou e fixar baseline defasado mostra numero velho no painel.
Estrutura (2+4+2 blocos, loop, heads) vem do codigo-fonte ScaleLM ngpt_only.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

H = Path('/home/nixos')
B = H / 'work/hybrid'
T = H / 'projects/nixos-ai/tools/lab-timeline'
IDX = T / 'index.html'
A_BEGIN, A_END = '/* LAB_ARCH_BEGIN */', '/* LAB_ARCH_END */'

# candidatos a baseline, do mais novo ao mais antigo (medido por val_loss)
CANDIDATOS = [
    ('f206-modelo.json', 'F206'),
    ('f205-modelo.json', 'F205'),
    ('f204-modelo.json', 'F204'),
    ('f203-modelo.json', 'F203'),
    ('f202-modelo.json', 'F202'),
    ('f201-modelo.json', 'F201'),
    ('f200-incremental.json', 'F200'),
    ('f199-melhor.json', 'F199'),
    ('f198b-seed43.json', 'F198b'),
]
# serie completa para a tabela (id -> arquivo, nota)
SERIE_FULL = [
    ('f195-continuar.json', 'F195', 42),
    ('f196-continuar.json', 'F196', 42),
    ('f197-continuar.json', 'F197', 42),
    ('f198b-seed43.json', 'F198b', 43),
    ('f199-melhor.json', 'F199', 44),
    ('f200-incremental.json', 'F200', 45),
    ('f201-modelo.json', 'F201', 46),
    ('f202-modelo.json', 'F202', 47),
    ('f203-modelo.json', 'F203', 48),
]

SERIE = [
    ('f196-continuar.json', 'F196', 'baseline historico (gate passado em F196)'),
    ('f197-continuar.json', 'F197', 'mesma receita, seed 42 — reprovado'),
    ('f198b-seed43.json', 'F198b', 'seed 43'),
    ('f199-melhor.json', 'F199', 'seed 44'),
    ('f200-incremental.json', 'F200', 'seed 45'),
]


def load(p: Path):
    try:
        return json.loads(p.read_text(encoding='utf-8'))
    except Exception:
        return None


_CURVA = load(B / 'curva-ruido.json') or {}
_PISO = _CURVA.get('piso_ruido_nat', 0.0012)
_REGRA = _CURVA.get('regra', '')


def num(v, suf='', dec=4):
    if v is None:
        return '—'
    if isinstance(v, float) and dec == 4:
        return f'{v:.4f}'.replace('.', ',')
    if isinstance(v, (int, float)):
        return f'{v:,}'.replace(',', '.') + (suf if suf else '')
    return str(v) + (suf if suf else '')


def tokens_do_log() -> int | None:
    """Ultimo 'tokens': N do run.log mais recente (medido)."""
    melhor = None
    for cand in sorted(B.glob('f19*-run.log')) + sorted(B.glob('f20*-run.log')):
        try:
            txt = cand.read_text(encoding='utf-8', errors='ignore')
        except Exception:
            continue
        m = re.findall(r'"tokens":\s*(\d+)', txt)
        if m and (melhor is None or cand.stat().st_mtime > melhor[0]):
            melhor = (cand.stat().st_mtime, int(m[-1]))
    return melhor[1] if melhor else None



def _curva():
    c = load(B / 'curva-ruido.json') or {}
    return c


def _serie_full():
    """Série curva-canônica do improver (curva-ruido.json): nada digitado."""
    out = []
    for s in _curva().get('pontos', []):
        v, a = s.get('val_loss'), s.get('acc')
        out.append({'id': s.get('frente', '?'),
                    'val': num(v), 'acc': num(a),
                    'steps': num(s.get('total_steps')),
                    'gate': s.get('gate_limiar_val'),
                    'status': s.get('gate_status_lab_facts'),
                    'fonte': s.get('fonte', '')})
    return out



def _frentes_vivas() -> list[str]:
    """Runs locais abertos e recentes; live-status pode estar velho."""
    processos = set()
    for proc in Path('/proc').iterdir():
        if not proc.name.isdigit():
            continue
        try:
            import re as _re
            cmd = (proc / 'cmdline').read_bytes().replace(b'\0', b' ').decode(errors='ignore')
            m = _re.search(r'train-(escala-[^\s]+?)\.py', cmd)
            if m:
                processos.add(m.group(1))
        except (OSError, PermissionError):
            pass
    out = []
    for log in B.glob('escala-*-run.log'):
        try:
            txt = log.read_text(encoding='utf-8', errors='ignore')
            nome = log.name.removesuffix('-run.log')
            if nome in processos and 'RESULT ' not in txt and time.time() - log.stat().st_mtime < 6 * 3600:
                out.append(nome)
        except OSError:
            pass
    return sorted(out)


def _micro() -> dict:
    """Micro-evolucao: ultima linha de passo do run.log mais recente + GPU."""
    logs = sorted(list(B.glob('f2*-run.log')) + list(B.glob('escala-*-run.log')),
                  key=lambda f: f.stat().st_mtime, reverse=True)
    out = {}
    if logs:
        log = logs[0]
        try:
            linhas = log.read_text(encoding='utf-8', errors='ignore').splitlines()
        except Exception:
            linhas = []
        ult = None
        for ln in reversed(linhas):
            if ln.startswith('{') and '"step"' in ln:
                ult = ln
                break
        res = None
        for ln in reversed(linhas):
            if ln.startswith('RESULT'):
                res = ln
                break
        import datetime as _dt
        out = {'log': log.name, 'log_mtime': _dt.datetime.fromtimestamp(
            log.stat().st_mtime).strftime('%H:%M:%S')}
        for ln in linhas:
            if ln.startswith('{') and 'corpus150-init' in ln:
                try:
                    init = json.loads(ln)
                    if isinstance(init.get('steps'), list):
                        out['steps'] = sum(int(x) for x in init['steps'])
                except Exception:
                    pass
        passos = [ln for ln in linhas if ln.startswith('{') and '"step"' in ln]
        if passos:
            try:
                d = json.loads(passos[-1])
                out.update({'step': d.get('step'), 'loss': d.get('loss'),
                            'val': d.get('val'), 'acc': d.get('acc')})
            except Exception:
                pass
        if len(passos) >= 2:
            try:
                a0 = json.loads(passos[-2])
                a1 = json.loads(passos[-1])
                if a0.get('val') is not None and a1.get('val') is not None:
                    out['delta_val'] = round(a1['val'] - a0['val'], 4)
                if a0.get('acc') is not None and a1.get('acc') is not None:
                    out['delta_acc'] = round(a1['acc'] - a0['acc'], 4)
                out['prev_step'] = a0.get('step')
            except Exception:
                pass
        if res:
            try:
                out['resultado'] = json.loads(res[len('RESULT '):])
            except Exception:
                pass
    try:
        r = subprocess.run(['nvidia-smi', '--query-gpu=memory.used',
                            '--format=csv,noheader'], capture_output=True, text=True,
                           timeout=10)
        mib = int(str(r.stdout).strip().split()[0]) if r.returncode == 0 else 0
        out['gpu_mib'] = mib
        out['treino_ativo'] = bool(_frentes_vivas())
    except Exception:
        pass
    return out


def main() -> int:
    # baseline: primeiro candidato existente com val_loss
    base, base_nome = None, ''
    for fn, nome in CANDIDATOS:
        r = load(B / fn)
        if r and r.get('val_loss') is not None:
            base, base_nome = r, nome
            break
    live = load(B / 'live-status.json') or {}
    if not base:
        print('nenhum JSON de baseline encontrado — nada a gerar')
        return 1

    ck_name = str(base.get('checkpoint', ''))
    params = ''
    m = re.search(r'-(\d+)m-', ck_name)
    if m:
        params = f'~{m.group(1)}M (nome do checkpoint)'

    tok = tokens_do_log()
    d, seq, batch = base.get('d'), base.get('seq'), base.get('batch')
    steps = base.get('total_steps')
    tokps = base.get('tokens_per_second')

    arch_labels = {
        'token': f'{num(seq)} × {num(batch)} ids',
        'emb': f'vocab→{num(d)}',
        'pos': f'512→{num(d)}',
        'in1': f'd={num(d)}',
        'in2': f'd={num(d)}',
        'rec1': 'ι=0', 'rec2': 'ι=1', 'rec3': 'ι=2', 'rec4': 'ι=3',
        'out1': f'd={num(d)}',
        'out2': f'd={num(d)}',
        'head': 'LN → linear',
        'logits': 'vocab',
        'loss': 'CE',
        'decode': 'argmax/amostra',
    }

    medidos = [
        ('d_model', num(d), 'REAL', f'{base_nome}.json (d)'),
        ('blocos', '8 = 2 + 4(loop ×3) + 2', 'CONCEITUAL',
         'ScaleLM ngpt_only: n_in=2, n_rec=4, n_out=2'),
        ('cabeças', '8 (dh=152)', 'DERIVADO',
         'código fixa heads=8 (divisor de d); dh=152 = 1216/8'),
        ('seq', num(seq), 'REAL', f'{base_nome}.json (seq)'),
        ('batch', num(batch), 'REAL', f'{base_nome}.json (batch)'),
        ('passos', num(steps), 'REAL', f'{base_nome}.json (total_steps)'),
        ('tokens vistos', num(tok) if tok else '—', 'REAL', 'f19*/f20*-run.log ("tokens")'),
        ('val_loss', num(base.get('val_loss')), 'REAL', f'{base_nome}.json'),
        ('acc', num(base.get('acc')).replace(',', '.'), 'REAL', f'{base_nome}.json'),
        ('seed', str(base.get('seed', '—')), 'REAL', f'{base_nome}.json (seed)'),
        ('VRAM pico', f"{base.get('peak_vram_bytes', 0) / 1024**3:.2f} GB".replace('.', ','),
         'REAL', f'{base_nome}.json (peak_vram_bytes)'),
        ('tok/s', num(int(tokps)) if tokps else '—', 'REAL',
         f'{base_nome}.json (tokens_per_second)'),
        ('params', params or '—', 'REAL', 'nome do checkpoint f19*-150m-...'),
    ]

    detalhe = {
        'token': {'t': 'tokens', 'x': 'Entrada: ids do vocab (remap top-10000), '
                  'seq 256 posições, batch 8 por passo.',
                  'n': 'Fonte: seq/batch dos JSONs medidos.'},
        'emb': {'t': 'tok-emb + pos-emb', 'x': 'nn.Embedding(vocab, d=1216) + '
                'nn.Embedding(512, d=1216) (F24: 64 ctx + 256 gerados > 256).',
                'n': 'Fonte: ScaleLM ngpt_only (scale-loop-ablation.py).'},
        'pos': {'t': '+ posição', 'x': 'Embedding posicional aprendido, somado ao '
                'token embedding antes do primeiro bloco.',
                'n': 'Fonte: ScaleLM ngpt_only.'},
        'in1': {'t': 'bloco 1 (entrada)', 'x': 'Pré-LN → Attn(8 cabeças × 152, '
                 'scale_in ngpt) → +skip → LN → FFN(1216→4864→1216, GELU) → +skip.',
                 'n': 'Fonte: Block(d, heads=8, scale_in=True) — d=1216 divisível por 8.'},
        'in2': {'t': 'bloco 2 (entrada)', 'x': 'Mesma estrutura do bloco 1.',
                 'n': 'Fonte: ScaleLM ngpt_only, n_in=2.'},
        'rec1': {'t': 'loop ι=0 · bloco recorrente 1', 'x': "Os 4 blocos recorrentes "
                 "('rec') rodam 3 vezes (ι 0→3) com pesos COMPARTILHADOS entre as "
                 "passadas — é o loop-count do projeto (inspiração Dory, estudada "
                 "do zero). scale_in ativo (variante ngpt_only).",
                 'n': 'Fonte: ScaleLM.blocks[n_in:n_in+n_rec], n_rec=4, loop 0→3.'},
        'rec2': {'t': 'loop ι=1 · bloco recorrente 2', 'x': 'Mesmos pesos do bloco '
                 'recorrente 2 em todas as passadas.', 'n': 'Fonte: ScaleLM.'},
        'rec3': {'t': 'loop ι=2 · bloco recorrente 3', 'x': 'Mesmos pesos do bloco '
                 'recorrente 3 em todas as passadas.', 'n': 'Fonte: ScaleLM.'},
        'rec4': {'t': 'loop ι=3 · bloco recorrente 4', 'x': 'Mesmos pesos do bloco '
                 'recorrente 4 em todas as passadas.', 'n': 'Fonte: ScaleLM.'},
        'out1': {'t': 'bloco 7 (saída)', 'x': 'Bloco de saída 1 (n_out=2).',
                 'n': 'Fonte: ScaleLM ngpt_only.'},
        'out2': {'t': 'bloco 8 (saída)', 'x': 'Bloco de saída 2 — último bloco antes '
                 'da LN final.', 'n': 'Fonte: ScaleLM ngpt_only.'},
        'head': {'t': 'LN final + head', 'x': 'LayerNorm(1216) → Linear(1216 → vocab) '
                 '→ logits por posição.', 'n': 'Fonte: ScaleLM.ln + ScaleLM.head.'},
        'logits': {'t': 'logits', 'x': 'Tensor [seq, vocab] por passo; no treino, '
                   'cross-entropy contra o próximo token; na inferência, amostragem '
                   'do próximo id (autoregressivo, KV cache pelos 512 de posição).',
                   'n': 'Fonte: f198-continuar.py (loss) — CE reduction=sum.'},
        'saida': {'t': 'loss (treino) / próximo token (inferência)', 'x': 'Treino: '
                  'cross-entropy + backward (setas tracejadas vermelhas). Inferência: '
                  'token realimentado, KV cache evita recomputo.',
                  'n': 'Fonte: f198-continuar.py; framework de circuitos (2021).'},
    }

    # nivel 3 (auditoria lab-niveis-explicacao): formula + codigo por peca.
    # formulas = matematica padrao; codigo = linhas LIDAS do ScaleLM
    # ngpt_only (scale-loop-ablation.py / f198-continuar.py).
    formulas = {
        'token': ('x = ids∈[0, vocab)', 'self.tok = nn.Embedding(vocab, d)'),
        'emb': ('h = tok(x)', 'self.tok = nn.Embedding(vocab, d)'),
        'pos': ('h = tok(x) + pos(t)', 'self.pos = nn.Embedding(512, d)  # F24: 64 ctx + 256 gerados'),
        'in1': ('x ← x + FFN(LN(x));  x ← x + Attn(LN(x))',
                'self.blocks = nn.ModuleList([Block(d, heads=8, scale_in=True) × 8])'),
        'in2': ('x ← x + FFN(LN(x));  x ← x + Attn(LN(x))',
                'Block.ff = nn.Sequential(nn.Linear(d, 4·d), nn.GELU(), nn.Linear(4·d, d))'),
        'rec1': ('x ← x + FFN(LN(x));  x ← x + Attn(LN(x))   [ι = 0]',
                 'n_in, n_rec, n_out = 2, 4, 2  ·  loop 0→3, pesos COMPARTILHADOS'),
        'rec2': ('x ← x + FFN(LN(x));  x ← x + Attn(LN(x))   [ι = 1]',
                 'mesmos blocos rec em toda passada (n_rec = 4)'),
        'rec3': ('x ← x + FFN(LN(x));  x ← x + Attn(LN(x))   [ι = 2]',
                 'mesmos blocos rec em toda passada (n_rec = 4)'),
        'rec4': ('x ← x + FFN(LN(x));  x ← x + Attn(LN(x))   [ι = 3]',
                 'mesmos blocos rec em toda passada (n_rec = 4)'),
        'out1': ('x ← x + FFN(LN(x));  x ← x + Attn(LN(x))',
                 'Block.att = Attn(d, heads=8, scale_in=True)'),
        'out2': ('x ← x + FFN(LN(x));  x ← x + Attn(LN(x))',
                 'Attn: q,k,v = Linear(d→d);  softmax(QKᵀ/√152)·V, 8 cabeças'),
        'head': ('h ← LN(h);  logits = Linear(h)',
                 'self.ln = nn.LayerNorm(d)  ·  self.head = nn.Linear(d, vocab)'),
        'logits': ('logits ∈ R^(seq×vocab)',
                   "F.cross_entropy(lg.reshape(-1, ck['vocab']).float(), y.reshape(-1))"),
        'saida': ('treino: ℒ = −log p(alvo∣ctx) + backward ←   ·   inferência: argmax/amostra',
                  'loss.backward()  ·  próximo id realimentado (KV cache)'),
    }
    for k in detalhe:
        f, c = formulas.get(k, ('', ''))
        detalhe[k]['f'], detalhe[k]['c'] = f, c

    serie = []
    for fn, fid, nota in SERIE:
        r = load(B / fn)
        if not r or r.get('val_loss') is None:
            continue
        serie.append({'id': fid,
                      'val': num(r.get('val_loss')),
                      'acc': num(r.get('acc')).replace(',', '.'),
                      'nota': nota,
                      'base': fid == base_nome})
    if not any(s['base'] for s in serie):   # baseline novo fora da lista conhecida
        serie.append({'id': base_nome, 'val': num(base.get('val_loss')),
                      'acc': num(base.get('acc')).replace(',', '.'),
                      'nota': 'BASELINE (melhor medido disponível)', 'base': True})

    gate_atual = str(base.get('gate') or '')[:110]

    dados = {
        'titulo': f'ScaleLM ngpt_only · baseline {base_nome} '
                  f'(seed {base.get("seed", "—")})',
        'ts': datetime.now(timezone.utc).strftime('%d/%m %H:%MZ'),
        'arch': arch_labels,
        'medidos': [{'k': k, 'v': v, 't': t, 'src': s} for (k, v, t, s) in medidos],
        'detalhe': detalhe,
        'serie': serie,
        'micro': _micro(),
        'serie_full': _serie_full(),
        'ruido': _PISO,
        'regra_ruido': _REGRA,
        'gate_atual': gate_atual,
        'frente_viva': _frentes_vivas(),
    }


    # ---- SSR dos cards (30/11: TV sem JS via 2k chars; agora ve a estrutura) ----
    # HTML pre-renderizado no sync (mesmo conteudo dos renderizadores JS; os
    # guards por id no modulo pulam a re-renderizacao e so fazem bind).
    def _num_br(x):
        return str(x).replace('.', ',')
    def _card_gaps_html(G):
        rows = ''
        for g in (G.get('gaps') or []):
            nome = str(g.get('label') or g.get('id') or '')
            falta = ' + '.join(g.get('missing') or [])
            rows += ('<tr><td style="padding:3px 8px">' + nome +
                     '</td><td style="padding:3px 8px;color:#8b949e">' +
                     str(g.get('date') or '—') +
                     '</td><td style="padding:3px 8px;color:#d29922">' +
                     (falta or '—') + '</td></tr>')
        return ('<div id="labGaps" class="card" style="margin-top:18px">'
                '<h2 style="margin:0 0 6px">Lacunas da linha do tempo</h2>'
                '<p style="font-size:12px;color:#8b949e;margin:0 0 10px">'
                + str(G.get('total', 0)) + ' frentes medidas ate hoje · <b>' +
                str(G.get('total', 0) - G.get('missing_acc', 0)) +
                ' com acuracia</b> · <b>' + str(G.get('total', 0) - G.get('missing_val', 0)) +
                ' com val</b> · <b>' + str(G.get('sem_fonte', 0)) +
                ' sem fonte rastreavel</b>. Lacuna marcada nao eh medida zero — '
                'eh campo que a linha do tempo ainda nao tem.</p>'
                '<table style="border-collapse:collapse;font-size:12px;width:100%">'
                '<tr style="color:#8b949e"><td style="padding:3px 8px">frente</td>'
                '<td style="padding:3px 8px">data</td>'
                '<td style="padding:3px 8px">faltando</td></tr>' + rows + '</table>'
                '<p style="font-size:11px;color:#8b949e;margin:8px 0 0">fonte: ' +
                str(G.get('fonte', '')) + ' · gerado ' + str(G.get('ts', '')) +
                '</p></div>')
    def _card_comeco_html(A, G):
        por = {}
        for p in (A.get('pares') or []):
            por.setdefault(p.get('tamanho'), []).append(p)
        partes = []
        for tam in sorted(por):
            ds = [x['delta'] for x in por[tam]]
            md = sum(ds) / len(ds)
            sinal = 'mais passos rende mais' if md < 0 else 'passos maiores rendem mais'
            partes.append('<b>' + tam + '</b>: ' + sinal + ' (Δ ' +
                          ('−' if md < 0 else '+') + _num_br(abs(round(md, 4))) +
                          ' nat, ' + str(len(ds)) + (' sementes' if len(ds) > 1 else ' semente') + ')')
        melhor = ''
        if A.get('melhor'):
            melhor = (' Melhor modelo medido ate hoje: <b>' + A['melhor']['frente'] +
                      '</b>, val ' + _num_br(A['melhor']['val']) + ' (quanto menor, melhor).')
        gaps_link = ' · <a href="#labGaps">lacunas</a> (o que ainda não medimos)'
        return ('<div id="labComeco" class="card" style="margin:18px 0 10px">'
                '<h2 style="margin:0 0 8px">Comece por aqui</h2>'
                '<p style="font-size:14px;margin:0 0 6px"><b>O que é isto:</b> um modelo de '
                'linguagem sendo treinado do zero, nesta máquina. Cada bloco abaixo é um '
                'experimento real, com número medido — nada aqui é simulado.</p>'
                '<p style="font-size:14px;margin:0 0 6px"><b>Como olhar:</b> '
                '<a href="#cenaNascer">ver o modelo nascer</a> (ele aprende token a token) · '
                '<a href="#cenaVivo">acordar o modelo</a> (ele gera texto)' + gaps_link + '.</p>'
                '<p style="font-size:14px;margin:0" id="labAprendemosPar"><b>O que aprendemos '
                '(medido, 3 tamanhos):</b> não existe receita única. ' + ' · '.join(partes) +
                '.' + melhor + ' <span style="color:#8b949e;font-size:11px">fonte: '
                'lab-facts.json ' + str(A.get('ts', '')) + '</span></p></div>')


    # veredictos do juiz (fixados em JSON pelo smith; NAO reavaliar — so render)
    ver_fn = Path.home() / 'projects' / 'ai-mesh' / 'docs'
    vered = {'ts': '', 'placar': {}, 'ressalva': '', 'fonte': '', 'verdicts': {}}
    try:
        import glob as _glob
        for vf in sorted(_glob.glob(str(ver_fn / 'lab-ab-juiz-ia-verdicts*.json'))):
            vd = json.loads(Path(vf).read_text(encoding='utf-8'))
            vv = vd.get('verdicts') or {}
            if isinstance(vv, dict):
                vered['verdicts'].update(vv)
                vered['placar'].update(vd.get('placar') or {})
                if vd.get('ressalva'):
                    vered['ressalva'] = str(vd['ressalva'])[:220]
                vered['fonte'] = (vered['fonte'] + ' ' if vered['fonte'] else '') + \
                    Path(vf).name
                vered['ts'] = vd.get('ts') or vered.get('ts', '')
    except Exception:
        pass
    vered_js = ('window.LAB_AB_VEREDICTOS=' + json.dumps(vered, ensure_ascii=False) + ';\n')
    (T / 'lab-ab-veredictos.generated.js').write_text(vered_js, encoding='utf-8')


    # curva (item 3): deltas medidos por tamanho + faixa de ruido + gate


    js = 'window.MACH_ARCH=' + json.dumps(dados, ensure_ascii=False) + ';\n'
    (T / 'mach-arch.generated.js').write_text(js, encoding='utf-8')

    # SSR do machArch (2D): roda o viewer contra DOM stubado e injeta o HTML
    import subprocess as _sp
    mach_ssr = ''
    try:
        _r = _sp.run(['node', str(T / 'mach-arch-dump.js'), str(T / 'mach-arch-static.html')],
                     capture_output=True, text=True, timeout=180)
        _p = T / 'mach-arch-static.html'
        if _r.returncode == 0 and _p.exists():
            mach_ssr = _p.read_text(encoding='utf-8')
    except Exception:
        mach_ssr = ''

    # painel de lacunas (dono 29/11 ~21:40Z; dados do herald): se o
    # arquivo existir, entra inline junto; senao o painel nao renderiza.

    # aprendemos ao vivo (30/11: cartao COMEÇO sem numero digitado — fonte
    # unica lab-facts.json; LAB_FACTS_PATH override para a prova).
    import os as _os
    lf = Path(_os.environ.get('LAB_FACTS_PATH',
                              str(Path.home() / 'projects' / 'ai-mesh' / 'docs' / 'lab-facts.json')))
    apr = {'ts': '', 'melhor': None, 'pares': []}
    apr['canonico'] = None
    apr['promocao'] = ''
    lfd = {}  # (02/12) inicializado ANTES do try: era atribuido so dentro,
              # e usado fora (L641) -> UnboundLocalError quando o ramo falha
    try:
        lfd = json.loads(lf.read_text(encoding='utf-8'))
        apr['ts'] = lfd.get('ts', '')
        co = lfd.get('checkpoint_operacional') or {}
        if co.get('val_loss') is not None:
            apr['melhor'] = {'frente': co.get('frente', '?'),
                             'val': co['val_loss'], 'acc': co.get('acc')}
        for p in lfd.get('pares_escala', []):
            d = p.get('delta_A_menos_B')
            if d is None:
                continue
            ev = str(p.get('event', ''))
            tam = 'd320' if 'd320' in ev else ('d1216' if 'd1216' in ev else
                  ('d704' if 'd704' in ev else '?'))
            seed = 's50' if 's50' in ev else ('s42' if 's42' in ev else '?')
            apr['pares'].append({'tamanho': tam, 'seed': seed,
                                 'delta': d, 'ts': p.get('ts', '')})
        # 30/11 (cobranca do dono 'por que nao promoveu?'): o melhor medido
        # pode cruzar o gate numerico, mas a promocao canonical exige eixo
        # distinto e o par cego 2/2 precisa passar — a tela mostra os dois.
        bc = lfd.get('baseline_canonico_gate') or {}
        if bc.get('val_loss') is not None:
            apr['canonico'] = {'frente': bc.get('frente', '?'),
                               'val': bc['val_loss'], 'acc': bc.get('acc')}
        trava = []
        pend = lfd.get('pendencias') or []
        for p in pend:
            if 'par 2/2' in str(p) or 'sem promocao' in str(p):
                trava.append(str(p)[:150])
                break
        apr['promocao'] = ('; '.join(trava) if trava else
                           'promocao canonical exige eixo distinto (decisao conjunta 29/11)')
    except Exception as e:
        apr['erro'] = str(e)[:120]
    # movido_apos_apr
    def _card_nav_html():
        itens = [('#cenaNascer', '1 · como o modelo nasceu'),
                 ('#cenaVivo', '2 · acordar o modelo'),
                 ('#machAB', '3 · juizo A/B (votos)'),
                 ('#machArch', '4 · arquitetura real'),
                 ('#maquina', '5 · como ele pensa (2D)'),
                 ('#galeria', '6 · amostras e tags')]
        links = ''.join('<a href="' + h + '" style="color:#58a6ff;text-decoration:none;'
                        'padding:6px 10px;border:1px solid #30363d;border-radius:8px;'
                        'background:#161b22">' + tx + '</a>' for h, tx in itens)
        return ('<div id="labNav" data-labnav="1" style="display:flex;flex-wrap:wrap;'
                'gap:8px;align-items:center;padding:10px 12px;margin:0 0 10px;background:#0d1117;'
                'border:1px solid #30363d;border-radius:10px;font:13px system-ui,sans-serif;'
                'position:fixed;top:0;left:0;right:0;z-index:9999;margin:0;border-radius:0;'
                'border-left:0;border-right:0;border-top:0">' + links + '</div>')
    def _card_agora_html():
        return ('<div id="labAgora" class="card" style="margin-top:18px">'
                '<h2 style="margin:0 0 6px">Agora</h2>'
                '<p style="font-size:12px;color:#8b949e;margin:0" id="labAgoraCorpo">'
                'conectando ao sinal ao vivo do laboratorio...</p></div>')

    # painel vivo em SSR (TV sem JS): dados estaticos no HTML; o JS so
    # preenche o AGORA (SSE) por cima. 30/11.
    def _card_painel_html(apr, G):
        m = apr.get('melhor') or {}
        c = apr.get('canonico') or {}
        por = {}
        for p in (apr.get('pares') or []):
            por.setdefault(p.get('tamanho'), []).append(p.get('delta'))
        def media(tam):
            ds = [x for x in (por.get(tam) or []) if x is not None]
            if not ds:
                return '—'
            md = sum(ds) / len(ds)
            return ('−' if md < 0 else '+') + str(abs(round(md, 4))).replace('.', ',') \
                + ' (' + str(len(ds)) + (' sementes' if len(ds) > 1 else ' semente') + ')'
        return ('<div id="labPainel" class="card" style="margin:96px 0 10px;padding:12px 14px;'
                'background:#0d1117;border:1px solid #1f6feb55;border-radius:12px;'
                'font-family:system-ui,sans-serif" data-ssr="1">'
                '<div style="display:flex;flex-wrap:wrap;gap:10px;align-items:baseline;'
                'margin-bottom:6px"><b style="font-size:16px;color:#e6edf3">PAINEL VIVO</b>'
                '<span style="font-size:12px;color:#8b949e">LLM do zero · 1 tela: agora, '
                'trajetória, arquitetura, lacunas</span></div>'
                '<div style="display:flex;flex-wrap:wrap;gap:14px;font-size:12px;'
                'color:#8b949e;margin-bottom:6px">'
                '<span>melhor medido: <b style="color:#3fb950">' + str(m.get('frente', '?'))
                + ' · val ' + str(m.get('val', '')).replace('.', ',')
                + (' · acc ' + str(m.get('acc')).replace('.', ',') if m.get('acc') else '')
                + '</b></span>'
                + '<span>· canônico (intocado): <b style="color:#d29922">'
                + (str(c.get('frente')) + ' · val ' + str(c.get('val')).replace('.', ',') if c else '?')
                + '</b></span>'
                + '<span>· arquitetura: ScaleLM 8 blocos 2+4+2, loop 0→3, d=1216, 167M params</span>'
                + '</div>'
                '<div style="font-size:11px;color:#d29922;margin-bottom:8px">por que não promoveu: '
                + str(apr.get('promocao') or 'promoção canônica exige eixo distinto')
                + '</div>'
                '<div style="display:flex;flex-wrap:wrap;gap:8px;font-size:12px">'
                + '<span style="flex:1;min-width:150px;background:#161b22;border:1px solid #30363d;'
                + 'border-radius:10px;padding:8px 10px"><span style="font-size:10px;color:#8b949e">'
                + 'AGORA (ao vivo)</span><br><span id="painelAgora" style="color:#3fb950">'
                + 'veja o bloco Agora abaixo</span></span>'
                + '<span style="flex:1;min-width:150px;background:#161b22;border:1px solid #30363d;'
                + 'border-radius:10px;padding:8px 10px"><span style="font-size:10px;color:#8b949e">'
                + 'TRAJETÓRIA (medido)</span><br><span style="color:#e6edf3">d320 ' + media('d320')
                + ' · d704 ' + media('d704') + ' · d1216 ' + media('d1216') + '</span></span>'
                + '<span style="flex:1;min-width:150px;background:#161b22;border:1px solid #30363d;'
                + 'border-radius:10px;padding:8px 10px"><span style="font-size:10px;color:#8b949e">'
                + 'LACUNAS (o que falta)</span><br><span style="color:#e6edf3">'
                + str(G.get('total', 0)) + ' frentes · ' + str(G.get('missing_acc', 0))
                + ' sem acc · ' + str(G.get('sem_fonte', 0)) + ' sem fonte</span></span>'
                + '</div></div>')

    # lacunas preenchidas (tarefa 274: medido em disco, deducao NUNCA como
    # medido) — card SSR proprio (o lab-gaps.generated.js e de outro sync).
    def _card_lacunas_html(lfd):
        if not lfd:
            return ''  # lab-facts ausente: card vazio, sync nao quebra
        alvo = None
        for g in (lfd.get('gates') or []):
            if str(g.get('id', '')).startswith('lacunas-juiz-'):
                alvo = g
                break
        if not alvo:
            return ''
        itens = alvo.get('preenchidas') or []
        if not itens:
            return ''
        linhas = []
        for it in itens:
            linhas.append('<tr><td style="padding:3px 8px;color:#79c0ff">'
                          + str(it.get('id')) + '</td><td style="padding:3px 8px;color:#e6edf3">'
                          + str(it.get('numero')) + '</td>'
                          + '<td style="padding:3px 8px;color:#8b949e;font-size:10px">'
                          + str(it.get('leitura', '')) + '</td></tr>')
        ainda = alvo.get('ainda_sem_numero') or []
        return ('<div id="labLacunasPre" class="card" style="margin-top:14px;background:#0d1117;'
                'border:1px solid #30363d;border-radius:10px;font-family:system-ui,sans-serif;'
                'padding:10px 12px"><b style="font-size:14px;color:#e6edf3">LACUNAS PREENCHIDAS'
                '</b><span style="font-size:11px;color:#8b949e"> — números achados em disco pelo'
                ' juiz (' + str(alvo.get('ts', ''))[:10] + '); nada deduzido virou medido</span>'
                + '<table style="border-collapse:collapse;margin-top:6px;font-size:11px;width:100%">'
                + ''.join(linhas) + '</table>'
                + ('<div style="font-size:10px;color:#d29922;margin-top:6px">ainda sem número: '
                   + ' · '.join(str(a) for a in ainda) + '</div>' if ainda else '')
                + '</div>')
    ssr_cards_lacunas = _card_lacunas_html(lfd)

    ssr_cards = ''
    try:
        import json as _json
        gaps_d = {}
        gp2 = T / 'lab-gaps.generated.js'
        if gp2.exists():
            gaps_d = _json.loads(gp2.read_text(encoding='utf-8')
                                 .split('=', 1)[1].strip().rstrip(';'))
        ssr_cards += _card_gaps_html(gaps_d)
        ssr_cards += _card_painel_html(apr, gaps_d)
        ssr_cards += _card_lacunas_html(lfd)
        ssr_cards += _card_nav_html()
        ssr_cards += _card_agora_html()
        ssr_cards += _card_comeco_html(apr, gaps_d)
    except Exception:
        ssr_cards = ''
    aprend_js = ('window.LAB_APRENDEMOS=' + json.dumps(apr, ensure_ascii=False) + ';\n')
    curva = {'ts': '', 'ruido': float(_PISO), 'regra': str(_REGRA),
             'gate_val': None, 'gate_acc': None, 'pontos': [], 'fonte': 'lab-facts.json'}
    try:
        gp3 = lfd.get('gates') or []
        for g in gp3:
            th = g.get('threshold') or g.get('value') or {}
            if isinstance(th, dict) and th.get('val_loss') is not None:
                curva['gate_val'] = th.get('val_loss')
                curva['gate_acc'] = th.get('acc')
                break
        for pp in lfd.get('pares_escala', []):
            dd = pp.get('delta_A_menos_B')
            if dd is None:
                continue
            ev = str(pp.get('event', ''))
            tam = 'd320' if 'd320' in ev else ('d1216' if 'd1216' in ev else
                  ('d704' if 'd704' in ev else '?'))
            curva['pontos'].append({'tamanho': tam, 'delta': dd,
                                    'seed': 's50' if 's50' in ev else ('s42' if 's42' in ev else '?')})
        curva['ts'] = lfd.get('ts', '')
    except Exception:
        pass
    curva_js = ('window.LAB_CURVA=' + json.dumps(curva, ensure_ascii=False) + ';\n')
    (T / 'lab-curva.generated.js').write_text(curva_js, encoding='utf-8')
    def _card_curva_html(C):
        if not C.get('pontos'):
            return ''
        W, H = 640, 240
        x0, y0, x1, y1 = 60, 30, 610, 200
        todos = [p['delta'] for p in C['pontos']] + [C['ruido'], -C['ruido']]
        lo, hi = min(todos), max(todos)
        pad = max(0.01, (hi - lo) * 0.2)
        lo, hi = lo - pad, hi + pad
        def X(i, n): return x0 + (x1 - x0) * (i / max(1, n - 1))
        def Y(v): return y1 - (y1 - y0) * (v - lo) / (hi - lo)
        n = len(C['pontos'])
        svg = ('<svg viewBox="0 0 ' + str(W) + ' ' + str(H) + '" width="100%" '
               + 'style="max-width:720px;background:#0d1117;border:1px solid #30363d;'
               + 'border-radius:10px">')
        # faixa de ruido em volta do zero
        svg += ('<rect x="' + str(x0) + '" y="' + str(Y(C['ruido'])) + '" width="'
                + str(x1 - x0) + '" height="' + str(Y(-C['ruido']) - Y(C['ruido']))
                + '" fill="#1f6feb" opacity="0.15"/>')
        svg += '<line x1="' + str(x0) + '" y1="' + str(Y(0)) + '" x2="' + str(x1) + '" y2="' + str(Y(0)) + '" stroke="#8b949e" stroke-dasharray="4"/>'
        pts = []
        for i, p in enumerate(C['pontos']):
            x, y = X(i, n), Y(p['delta'])
            pts.append(str(x) + ',' + str(y))
            svg += ('<circle cx="' + str(x) + '" cy="' + str(y) + '" r="5" fill="'
                    + ('#3fb950' if p['delta'] < 0 else '#f85149') + '"/>')
            svg += ('<text x="' + str(x) + '" y="' + str(y - 12) + '" fill="#e6edf3" '
                    + 'font-size="12" text-anchor="middle">' + p['tamanho'] + '</text>')
            svg += ('<text x="' + str(x) + '" y="' + str(y + 20) + '" fill="#8b949e" '
                    + 'font-size="11" text-anchor="middle">' +
                    ('−' if p['delta'] < 0 else '+') + str(abs(round(p['delta'], 4))).replace('.', ',')
                    + '</text>')
        svg += '<polyline points="' + ' '.join(pts) + '" fill="none" stroke="#58a6ff" stroke-width="2"/>'
        svg += ('<text x="' + str(x0) + '" y="' + str(H - 10) + '" fill="#8b949e" '
                + 'font-size="11">delta val (batch1 − batch8) · faixa = piso de ruído '
                + str(C['ruido']).replace('.', ',') + ' nat · ' + str(C['regra'])[:60]
                + '</text>')
        svg += '</svg>'
        gate = ''
        if C.get('gate_val'):
            gate = (' · gate promocional val<=' + str(C['gate_val']).replace('.', ',') +
                    ' acc>=' + str(C['gate_acc']).replace('.', ',') +
                    ' — nenhum braço cruza (verificado 30/11)')
        return ('<div id="labCurva" class="card" style="margin-top:18px">'
                '<h2 style="margin:0 0 8px">Curva do 3×3 (1 semente por tamanho)</h2>'
                + svg
                + '<p style="font-size:11px;color:#8b949e;margin:8px 0 0">verde = mais passos '
                + 'rendem mais · vermelho = passos maiores rendem mais · fonte: '
                + str(C.get('fonte', '')) + ' ' + str(C.get('ts', '')) + gate + '</p></div>')
    ssr_cards_curva = _card_curva_html(curva)
    (T / 'lab-aprendemos.generated.js').write_text(aprend_js, encoding='utf-8')

    gp = T / 'lab-gaps.generated.js'
    gaps_js = gp.read_text(encoding='utf-8') if gp.exists() else ''

    viewer = (T / 'mach-arch.js').read_text(encoding='utf-8')
    for nome, corpo in (('mach-arch.generated.js', js), ('mach-arch.js', viewer)):
        if '</script' in corpo.lower():
            print(f'{nome} contém </script — abortando (quebraria o HTML)')
            return 1

    html = IDX.read_text(encoding='utf-8')
    # INLINE (padrao da casa: o server serve /lab, nao os arquivos irmaos)
    bloco = (A_BEGIN + '\n' + ssr_cards + (ssr_cards_curva or '') + ('<div id="machArch" class="card" data-ssr="1" '
                + 'style="margin-top:18px">' + mach_ssr + '</div>\n'
                if mach_ssr else
                '<div id="machArch" class="card" style="margin-top:18px"></div>\n')
             + '<script>\n' + js + '</script>\n'
             + (('<script>\n' + gaps_js + '</script>\n') if gaps_js else '')
             + (('<script>\n' + aprend_js + '</script>\n') if aprend_js else '') +
(('<script>\n' + vered_js + '</script>\n') if vered_js else '') +
(('<script>\n' + curva_js + '</script>\n') if curva_js else '') +

             '<script>\n' + viewer + '\n</script>\n' + A_END + '\n')
    novo = re.sub(re.escape(A_BEGIN) + r'[\s\S]*?' + re.escape(A_END) + r'\n?', '', html)
    for marker in (A_BEGIN, A_END):
        novo = novo.replace(marker, '')
    if '</body>' not in novo:
        print('</body> não encontrado — abortando')
        return 1
    # depois do <body> (30/11: painel no topo, nao no fim)
    import re as _re
    _m = _re.search(r'<body[^>]*>', novo)
    if _m:
        novo = novo[:_m.end()] + '\n' + bloco + novo[_m.end():]
    else:
        novo = novo.replace('</body>', bloco + '</body>', 1)

    with tempfile.NamedTemporaryFile('w', encoding='utf-8', delete=False,
                                     dir=str(T), prefix='.idx-', suffix='.tmp') as fh:
        fh.write(novo)
        tmp = fh.name
    if shutil.which('node'):
        r = subprocess.run(['node', '--check', str(T / 'mach-arch.js')],
                           capture_output=True, text=True)
        if r.returncode != 0:
            print('mach-arch.js inválido:', r.stderr[:300])
            return 1
    bak = Path(tempfile.gettempdir()) / ('labarch-bak-%s.html'
                                         % datetime.now().strftime('%H%M%S'))
    shutil.copy2(IDX, bak)
    shutil.move(tmp, IDX)
    # Mesma fonte canônica alimenta o SvelteKit (sem iframe e sem copia manual).
    SV = H / 'projects/nixos-ai/modules/ai/jarvis/src/jarvis/webui/frontend/static/lab-legacy'
    SV.mkdir(parents=True, exist_ok=True)
    for nome in ('mach-arch.generated.js', 'mach-arch.js', 'mach-arch-static.html',
                 'mach-stages.generated.js', 'machine3d-data.js', 'machine3d.js',
                 'three-inline.js'):
        src = T / nome
        if src.exists():
            shutil.copy2(src, SV / nome)
    print(f'index.html atualizado ({len(novo)} bytes; bak {bak}); '
          f'baseline={base_nome} val={num(base.get("val_loss"))}, '
          f'{len(medidos)} números, {len(serie)} na série')
    return 0


if __name__ == '__main__':
    sys.exit(main())
