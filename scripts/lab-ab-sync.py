#!/usr/bin/env python3
"""lab-ab-sync — injeta o painel de avaliação A/B (por vencedor, com botões)
no /lab. Aditivo: marcadores próprios (LAB_AB_BEGIN/END), inline (o server
serve /lab, não os arquivos irmãos — medido 28/11), idempotente. Consome
window.LAB_SAMPLES que a galeria da outra lane já injeta — não duplica dados.
Não mexe em lab-view-sync.py nem em nenhum outro marcador.

Uso: python3 ~/projects/nixos-ai/scripts/lab-ab-sync.py
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

H = Path('/home/nixos')
B = H / 'work/hybrid'
T = H / 'projects/nixos-ai/tools/lab-timeline'
IDX = T / 'index.html'
A_BEGIN, A_END = '/* LAB_AB_BEGIN */', '/* LAB_AB_END */'


def main() -> int:
    viewer = (T / 'mach-ab.js').read_text(encoding='utf-8')
    if '</script' in viewer.lower():
        print('mach-ab.js contém </script — abortando (quebraria o HTML)')
        return 1
    # dados do f172 (variantes reais fp32 vs ternario): json canonico do
    # improver (ai-mesh docs) com copia em work/hybrid — nada digitado aqui.
    dados_f172 = ''
    for cand in (B / 'f172-textos.json',
                 H / 'projects/ai-mesh/docs/f172-textos-reais.json'):
        if cand.exists():
            try:
                j = json.loads(cand.read_text(encoding='utf-8'))
                pares = j.get('pares') or []
                if pares:
                    dados_f172 = ('window.LAB_AB_F172='
                                  + json.dumps(pares, ensure_ascii=False) + ';\n')
            except Exception:
                continue
            break
    html = IDX.read_text(encoding='utf-8')
    bloco = (A_BEGIN + '\n<details style="margin-top:18px"><summary style="cursor:pointer;color:#8b949e;font-size:12px">'
             + 'A/B de textos — julgamento do smith-termux-reasoning (o dono nao vota; veredictos publicados no bus)</summary>'
             + '<div id="machAB" class="card" style="margin-top:8px"></div></details>\n'
             + ('<script>\n' + dados_f172 + '</script>\n' if dados_f172 else '')
             + '<script>\n' + viewer + '\n</script>\n' + A_END + '\n')
    novo = re.sub(re.escape(A_BEGIN) + r'[\s\S]*?' + re.escape(A_END) + r'\n?', '', html)
    for marker in (A_BEGIN, A_END):
        novo = novo.replace(marker, '')
    if '</body>' not in novo:
        print('</body> não encontrado — abortando')
        return 1
    novo = novo.replace('</body>', bloco + '</body>', 1)
    with tempfile.NamedTemporaryFile('w', encoding='utf-8', delete=False,
                                     dir=str(T), prefix='.idx-', suffix='.tmp') as fh:
        fh.write(novo)
        tmp = fh.name
    if shutil.which('node'):
        r = subprocess.run(['node', '--check', str(T / 'mach-ab.js')],
                           capture_output=True, text=True)
        if r.returncode != 0:
            print('mach-ab.js inválido:', r.stderr[:300])
            return 1
    bak = Path(tempfile.gettempdir()) / ('labab-bak-%s.html'
                                         % __import__('datetime').datetime.now().strftime('%H%M%S'))
    shutil.copy2(IDX, bak)
    shutil.move(tmp, IDX)
    print(f'index.html atualizado ({len(novo)} bytes; bak {bak}) — painel A/B injetado')
    return 0


if __name__ == '__main__':
    sys.exit(main())