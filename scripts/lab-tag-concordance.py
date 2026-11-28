#!/usr/bin/env python3
"""lab-tag-concordance — importa as tags do /lab e aplica o gate pré-registrado.

Uso: python3 lab-tag-concordance.py '{"d192-A-0":"boa", ...}'
Regras travadas em ai-mesh:docs/f173-tag-score-pre-registro-2026-11-28.md.
"""
import json, sys
from pathlib import Path

H = Path('/home/nixos')
TAGS = H / 'work/hybrid/lab-human-tags.json'
F171 = H / 'work/hybrid/f171-quant.json'
SCORE = {'boa': 1, 'criativa': 1, 'neutra': 0, 'repetitiva': -1, 'ruim': -1}


def main() -> int:
    raw = sys.argv[1] if len(sys.argv) > 1 else ''
    if raw:
        tags = json.loads(raw)
        TAGS.write_text(json.dumps(tags, ensure_ascii=False, indent=2), encoding='utf-8')
    elif TAGS.exists():
        tags = json.loads(TAGS.read_text(encoding='utf-8'))
    else:
        tags = {}
    tags = {str(k): SCORE.get(str(v), 0) for k, v in tags.items() if str(v) in SCORE}
    samples = json.loads(F171.read_text(encoding='utf-8'))['samples']
    pairs = {}
    for s in samples:
        pairs.setdefault(s['pair'], {})[s['side']] = s
    pref_a = pref_b = 0
    for pair, sides in pairs.items():
        a = tags.get(sides['A']['id'])
        b = tags.get(sides['B']['id'])
        if a is None and b is None:
            continue
        d = (a or 0) - (b or 0)
        if d > 0:
            pref_a += 1
        elif d < 0:
            pref_b += 1
    total = pref_a + pref_b
    conc = round(pref_a / total, 4) if total else None
    n_tags = sum(1 for s in samples if s['id'] in tags)
    gate = 'NAO AVALIADO'
    if n_tags >= 12 and conc is not None:
        gate = 'PASSOU' if conc > 0.60 else 'NAO PASSOU'
    result = {'n_tags': n_tags, 'pares_com_preferencia': total,
              'preferem_A_FP32': pref_a, 'preferem_B_ternario': pref_b,
              'concordancia': conc, 'gate': gate}
    (H / 'work/hybrid/tag-concordance.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
