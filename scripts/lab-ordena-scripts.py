#!/usr/bin/env python3
"""lab-ordena-scripts.py — reordena os <script> inline do index.html do /lab.

CAUSA RAIZ (29/11 12:30Z, medida): o script 'Maquina: marcos...' (consumidor
de ARCH/D) rodava ANTES dos scripts que definem 'const D' e 'const ARCH'
(injecoes deslocaram a ordem). Resultado: 'ARCH is not defined' -> maquina 2D,
linha do tempo e botoes mortos no navegador.

Correcao: mover os DEFINES (const D / const ARCH) para antes do consumidor.
Idempotente.
"""
import re
import sys
from pathlib import Path

IDX = Path('/home/nixos/projects/nixos-ai/tools/lab-timeline/index.html')


def extrair(html):
    """Devolve (partes, scripts) onde partes eh o texto entre os scripts."""
    partes, scripts, pos = [], [], 0
    for m in re.finditer(r'<script(?![^>]*src=)[^>]*>[\s\S]*?</script>', html):
        partes.append(html[pos:m.start()])
        scripts.append(m.group(0))
        pos = m.end()
    partes.append(html[pos:])
    return partes, scripts


def main():
    dry = '--dry-run' in sys.argv
    html = IDX.read_text(encoding='utf-8')
    partes, scripts = extrair(html)
    if not scripts:
        print('nenhum script inline encontrado')
        return 1

    def define_arquitetura(s):
        return bool(re.search(r'\b(const|let|var)\s+(D|ARCH)\s*=', s))

    def consome_arquitetura(s):
        # 'Maquina: marcos' ou similar que usa ARCH/D mas nao define
        return ('ARCH' in s or re.search(r'\bD\b', s)) and not define_arquitetura(s) \
            and 'const D' not in s and 'const ARCH' not in s

    # indices dos defines e do primeiro consumidor ANTES deles
    idx_defines = [i for i, s in enumerate(scripts) if define_arquitetura(s)]
    primeiro_consumidor = None
    for i, s in enumerate(scripts):
        if i in idx_defines:
            continue
        if consome_arquitetura(s):
            primeiro_consumidor = i
            break
    if not idx_defines or primeiro_consumidor is None:
        print('nada a reordenar (defines ja estao antes dos consumidores)')
        return 0
    if min(idx_defines) < primeiro_consumidor:
        print('ordem ja correta')
        return 0
    # move os defines para antes do primeiro consumidor
    alvo = primeiro_consumidor
    definidos = [scripts[i] for i in idx_defines]
    resto = [s for i, s in enumerate(scripts) if i not in idx_defines]
    nova = resto[:alvo] + definidos + resto[alvo:]
    novo_html = ''
    for i, parte in enumerate(partes):
        novo_html += parte
        if i < len(nova):
            novo_html += nova[i]
    if dry:
        print('[dry-run] scripts reordenados: defines -> antes do consumidor %d'
              % primeiro_consumidor)
        return 0
    IDX.write_text(novo_html, encoding='utf-8')
    print('reordenado: %d defines movidos para antes do script %d'
          % (len(definidos), primeiro_consumidor))
    return 0


if __name__ == '__main__':
    sys.exit(main())