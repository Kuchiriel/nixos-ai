#!/usr/bin/env python3
"""lab-view-sync — integra dados medidos, estado ao vivo e controles no /lab."""
from __future__ import annotations
import json, re, subprocess
from pathlib import Path

H = Path('/home/nixos')
T = H / 'projects/nixos-ai/tools/lab-timeline'
S = H / 'projects/nixos-ai/scripts'
LIVE = H / 'work/hybrid/live-status.json'
B_BEGIN, B_END = '/* LAB_MOBILE_BEGIN */', '/* LAB_MOBILE_END */'
V_BEGIN, V_END = '/* LAB_LIVE_BEGIN */', '/* LAB_LIVE_END */'


def block(marker_begin: str, marker_end: str, inner: str) -> str:
    return f'{marker_begin}\n<script>\n{inner}\n</script>\n{marker_end}'


def main() -> int:
    r = subprocess.run(['python3', str(S / 'lab-data-sync.py')],
                       capture_output=True, text=True, timeout=180)
    print(r.stdout.strip() or r.stderr.strip())
    if r.returncode != 0:
        return r.returncode
    stages = (T / 'mach-stages.generated.js').read_text(encoding='utf-8')
    mobile = (T / 'mobile-controls.js').read_text(encoding='utf-8')
    live_js = (T / 'lab-live.js').read_text(encoding='utf-8')
    # Os arquivos-fonte ja trazem marcadores; removê-los aqui evita 3 copias
    # do LAB_LIVE_END no HTML servido (medido na auditoria F174).
    for marker in ('LAB_MOBILE_BEGIN', 'LAB_MOBILE_END', 'LAB_LIVE_BEGIN', 'LAB_LIVE_END'):
        mobile = mobile.replace('/* ' + marker + ' */', '')
        live_js = live_js.replace('/* ' + marker + ' */', '')
    status = json.loads(LIVE.read_text(encoding='utf-8')) if LIVE.exists() else {}
    live_data = 'window.LAB_LIVE=' + json.dumps(status, ensure_ascii=False) + ';\n'
    def _clean_eos_text(t):
        if not isinstance(t, str):
            return t
        for mk in ('<|endoftext|>', '<|end_of_text|>', '<|im_end|>'):
            if mk in t:
                t = t.split(mk)[0]
        return t.rstrip()
    def _clean_samples(arr):
        out=[]
        for x in (arr or []):
            if isinstance(x, dict):
                x=dict(x)
                for k in ('text','A','B','output','completion'):
                    if k in x: x[k]=_clean_eos_text(x[k])
            out.append(x)
        return out

    sp = H / 'work/hybrid/lab-gallery-samples.json'
    if sp.exists():
        sd = json.loads(sp.read_text(encoding='utf-8'))
        flat = _clean_samples(sd.get('samples', []))
        live_data += 'window.LAB_SAMPLES=' + json.dumps(flat, ensure_ascii=False) + ';\n'
        live_data += ('window.LAB_REVEAL=' + json.dumps(
            [{'pair': f'real-{i}', 'A': 'F52·amostra A', 'B': 'F52·amostra B'}
             for i in range(15)], ensure_ascii=False) + ';\n')
        live_data += ('window.LAB_GALLERY_NOTE=' + json.dumps(
            sd.get('note', ''), ensure_ascii=False) + ';\n')
    else:
        sp = H / 'work/hybrid/f171-quant.json'
        if not sp.exists():
            sp = H / 'work/hybrid/f170-samples.json'
        if sp.exists():
            sd = json.loads(sp.read_text(encoding='utf-8'))
            flat = _clean_samples(sd.get('samples') or [s for r in sd.get('runs', []) for s in r.get('samples', [])])
            live_data += 'window.LAB_SAMPLES=' + json.dumps(flat, ensure_ascii=False) + ';\n'
    mp = H / 'work/hybrid/f180-gallery.json'
    if mp.exists():
        md = json.loads(mp.read_text(encoding='utf-8'))
        live_data += 'window.LAB_METRICS=' + json.dumps(
            md.get('arms', {}), ensure_ascii=False) + ';\n'
    tp = H / 'work/hybrid/lab-human-tags.json'
    if tp.exists():
        live_data += 'window.LAB_HUMAN_TAGS=' + tp.read_text(encoding='utf-8') + ';\n'
    gp = H / 'work/hybrid/gate-status.json'
    if gp.exists():
        live_data += 'window.LAB_GATES=' + gp.read_text(encoding='utf-8') + ';\n'
    rp = H / 'work/hybrid/f172-reveal.json'
    if rp.exists():
        rd = json.loads(rp.read_text(encoding='utf-8'))
        live_data += 'window.LAB_REVEAL=' + json.dumps(
            rd.get('pares', []), ensure_ascii=False) + ';\n'

    p = T / 'index.html'
    html = p.read_text(encoding='utf-8')
    # Remove a view legada e textos inúteis do RODAPÉ na fonte (não só via JS).
    html = re.sub(r'<details[^>]*>\s*<summary[^>]*>Ver visão antiga[\s\S]*?</details>',
                  '', html, count=1)
    html = re.sub(r'<p[^>]*>[^<]*(Inspiração de visualização|Frentes anteriores a F32)[^<]*</p>',
                  '', html)
    pat = re.compile(r'const MACH_STAGES=\[[\s\S]*?\n\];')
    if not pat.search(html):
        raise SystemExit('MACH_STAGES nao encontrado')
    html = pat.sub(stages.rstrip(), html, count=1)

    # Dados do poller + painel ao vivo (sempre reescritos entre marcadores).
    # Remove TODOS os blocos antigos (count=0) antes de inserir um unico par
    # fresco — count=1 deixava copias e inflava os marcadores (7 no F175).
    html = re.sub(re.escape(V_BEGIN) + r'[\s\S]*?' + re.escape(V_END), '', html)
    html = re.sub(re.escape(B_BEGIN) + r'[\s\S]*?' + re.escape(B_END), '', html)
    # Sobrevivem marcadores órfãos de syncs antigos (sem BEGIN correspondente).
    for marker in (V_BEGIN, V_END, B_BEGIN, B_END):
        html = html.replace(marker, '')
    html = re.sub(r'(</script>\s*){2,}', '</script>\n', html)
    html = html.replace('</body>',
                        block(V_BEGIN, V_END, live_data + live_js)
                        + '\n' + block(B_BEGIN, B_END, mobile) + '\n</body>', 1)

    if 'id="labLiveHost"' not in html:
        html = re.sub(r'<body[^>]*>', lambda m: m.group(0) +
                      '<div id="labLiveHost"></div>', html, count=1)
    # Sem location.reload(): o painel usa fast-poll de 3s dentro de lab-live.js.
    html = re.sub(r'<script>/\* LAB_AUTOREFRESH \*/[\s\S]*?</script>', '', html)
    p.write_text(html, encoding='utf-8')
    print(f'index.html: {len(stages.splitlines())} linhas stages, '
          f'{len(live_js)} bytes painel vivo, {len(mobile)} bytes touch')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
