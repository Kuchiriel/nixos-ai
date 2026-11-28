#!/usr/bin/env python3
"""lab-gate-status — estado dos gates para o /lab, sempre a partir de JSONs medidos."""
import json, re, subprocess, tempfile, time
from pathlib import Path

H = Path('/home/nixos')


def main() -> None:
    gates = []
    with tempfile.TemporaryDirectory() as td:
        subprocess.run(['git', '-C', str(H / 'projects/ai-mesh'),
                        'fetch', 'origin', 'main', '-q'], check=True)
        with open(Path(td) / 'f.tar', 'wb') as fh:
            subprocess.run(['git', '-C', str(H / 'projects/ai-mesh'), 'archive',
                            'origin/main', 'docs/lab-facts.json'], stdout=fh, check=True)
        subprocess.run(['tar', '-x', '-f', str(Path(td) / 'f.tar'), '-C', td], check=True)
        facts = json.loads((Path(td) / 'docs/lab-facts.json').read_text(encoding='utf-8'))
        with open(Path(td) / 'h.tar', 'wb') as fh:
            subprocess.run(['git', '-C', str(H / 'projects/ai-mesh'), 'archive',
                            'origin/main', 'docs/hipoteses-arquivadas-2026-11-28.md'],
                           stdout=fh, check=True)
        subprocess.run(['tar', '-x', '-f', str(Path(td) / 'h.tar'), '-C', td], check=True)
        doc = Path(td) / 'docs/hipoteses-arquivadas-2026-11-28.md'
        doc_text = doc.read_text(encoding='utf-8') if doc.exists() else ''
    for g in facts.get('gates', []):
        gates.append({'id': g.get('id'), 'status': g.get('status'),
                      'value': g.get('value'), 'source': g.get('source') or 'lab-facts.json'})

    f190 = {'status': 'pendente', 'source': 'f190-atencao.json', 'detalhe': 'JSON ainda nao existe'}
    p = H / 'work/hybrid/f190-atencao.json'
    if p.exists():
        d = json.loads(p.read_text(encoding='utf-8'))
        rows = d['results']
        ok = all((r['bias']['val_loss'] - r['control']['val_loss'] <= -0.02
                  and r['bias']['acc'] - r['control']['acc'] >= -0.01) for r in rows)
        f190 = {'status': 'passou' if ok else 'reprovado', 'source': 'f190-atencao.json',
                'detalhe': ' | '.join(
                    f"d{r['d']} {round(r['bias']['val_loss'] - r['control']['val_loss'], 4):+}"
                    for r in rows)}

    arquivadas = []
    if doc_text:
        for line in doc_text.splitlines():
            if line.startswith('| '):
                cell = line.split('|')[1].strip()
                if cell and cell not in ('hipótese', 'hipotese', '---') and not set(cell) <= {'-', ' '}:
                    arquivadas.append(cell)

    out = {'ts': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
           'gates': gates, 'f190': f190, 'arquivadas': arquivadas}
    (H / 'work/hybrid/gate-status.json').write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'gates': len(gates), 'f190': f190['status'],
                      'arquivadas': len(arquivadas)}))


if __name__ == '__main__':
    main()
