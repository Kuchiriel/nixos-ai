import { spawnSync } from 'node:child_process';

export function ragSearch(q: string, limit = 5) {
  const code = `import json,sys\nfrom jarvis.core.rag import HybridSearch\nq=sys.argv[1]; k=int(sys.argv[2])\nhs=HybridSearch()\nout=[]\nfor h in hs.search(q, top_k=k, collection='books', use_rerank=False):\n    p=h.payload or {}\n    out.append({'title':(p.get('title') or '')[:140],'path':h.path,'score':getattr(h,'score',None),'snippet':(p.get('content') or '')[:280].replace('\\n',' ')})\nprint(json.dumps(out, ensure_ascii=False))`;
  const r = spawnSync('/home/nixos/.venvs/lab/bin/python', ['-c', code, q, String(limit)], {
    cwd: '/home/nixos/projects/nixos-ai', encoding: 'utf8', timeout: 120000,
    env: { ...process.env, PYTHONPATH: '/home/nixos/projects/nixos-ai/modules/ai/jarvis/src' },
  });
  if (r.status !== 0) throw new Error(String(r.stderr || r.stdout || 'rag failed').slice(0, 400));
  return JSON.parse((r.stdout || '[]').trim() || '[]');
}
