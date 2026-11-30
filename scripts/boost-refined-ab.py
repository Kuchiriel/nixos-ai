#!/usr/bin/env python3
"""Refined A/B: answer-shaped boost requiring query concept + numeric value."""
import json, re, sys
from pathlib import Path
REPO = Path('/home/nixos/projects/nixos-ai')
sys.path.insert(0, str(REPO / 'modules/ai/jarvis/src'))
from jarvis.core import rag as R
COL = 'jarvis_test_relevance'
BASE = R.apply_legacy_boosts
FIX = [json.loads(l) for l in (REPO / 'scripts/rag-eval-queries.jsonl').read_text().splitlines()
       if l.strip() and not l.lstrip().startswith('#')]

def refined(query, hits):
    out = BASE(query, hits)
    ql = query.lower()
    # so pergunta "how many/how much" com termo de tamanho no conteudo
    if not ('how many' in ql or 'how much' in ql):
        return out
    for h in out:
        c = str((h.get('payload') or {}).get('content', ''))
        qwords = {w for w in re.findall(r'\w+', ql) if len(w) > 4 and w not in ('many','much','does','which')}
        concept = any(re.search(re.escape(w) + r'[_\s-]?(?:size|length|chars?|count)\s*=\s*\d+', c, re.I)
                      for w in qwords)
        if concept:
            h['score'] += 12.0
    out.sort(key=lambda h: h['score'], reverse=True)
    return out

s = R.HybridSearch()
res = {}
for label, fn in (('baseline', BASE), ('refined', refined)):
    R.apply_legacy_boosts = fn
    ranks = []
    for row in FIX:
        hits = s.search(row['query'], top_k=8, use_rerank=False, diversify=False,
                        collection=COL, dense_limit=2000, sparse_limit=2000)
        paths = [str(h.path) for h in hits]
        ranks.append(next((i+1 for i,p in enumerate(paths) if row['expect'] in p), None))
    found = [r for r in ranks if r]
    res[label] = {'recall':round(len(found)/len(ranks),3),
                  'mrr':round(sum(1/r for r in found)/len(ranks),3),
                  'target_rank':ranks[1],'ranks':ranks}
R.apply_legacy_boosts = BASE
print(json.dumps({'collection':COL,'queries':len(FIX),'results':res,
                  'production_writes':False},indent=2,ensure_ascii=False))
