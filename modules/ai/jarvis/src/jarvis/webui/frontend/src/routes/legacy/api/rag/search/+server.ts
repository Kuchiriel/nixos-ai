import { json } from '@sveltejs/kit';
import { spawnSync } from 'node:child_process';
import { hubAuthorized } from '$lib/server/fleet';

export function GET({ request, url }) {
  if (!hubAuthorized(request)) return json({ error: 'token required (x-agent-hub-token)' }, { status: 401 });
  const q = String(url.searchParams.get('q') || '').trim().slice(0, 300);
  const limit = Math.min(10, Math.max(1, parseInt(url.searchParams.get('limit') || '5', 10) || 5));
  if (!q) return json({ ok: false, error: 'q required' }, { status: 400 });
  const code = `import json,sys\nfrom jarvis.core.rag import HybridSearch\nq=sys.argv[1]; k=int(sys.argv[2])\nhs=HybridSearch()\nout=[]\nfor h in hs.search(q, top_k=k, collection='books', use_rerank=False):\n    p=h.payload or {}\n    out.append({'title':(p.get('title') or '')[:140],'path':h.path,'score':getattr(h,'score',None),'snippet':(p.get('content') or '')[:280].replace('\\n',' ')})\nprint(json.dumps(out, ensure_ascii=False))`;
  const r = spawnSync('/home/nixos/.venvs/lab/bin/python', ['-c', code, q, String(limit)], {
    cwd: '/home/nixos/projects/nixos-ai', encoding: 'utf8', timeout: 120000,
    env: { ...process.env, PYTHONPATH: '/home/nixos/projects/nixos-ai/modules/ai/jarvis/src' },
  });
  if (r.status !== 0) return json({ ok: false, error: String(r.stderr || r.stdout || 'rag failed').slice(0, 400) }, { status: 500 });
  try {
    const hits = JSON.parse((r.stdout || '[]').trim() || '[]');
    return json({ ok: true, q, hits });
  } catch (error) {
    return json({ ok: false, error: String(error).slice(0, 300) }, { status: 500 });
  }
}
