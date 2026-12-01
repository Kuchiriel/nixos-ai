import { json } from '@sveltejs/kit';
import { hubAuthorized } from '$lib/server/fleet';
import { ragSearch } from '$lib/server/rag';

export async function POST({ request, url }) {
  if (!hubAuthorized(request)) return json({ error: 'token required (x-agent-hub-token)' }, { status: 401 });
  const body = await request.json().catch(() => ({}));
  const q = String(body.q ?? url.searchParams.get('q') ?? '').trim().slice(0, 300);
  const limit = Math.min(10, Math.max(1, Number(body.limit ?? url.searchParams.get('limit') ?? 5) || 5));
  if (!q) return json({ ok: false, error: 'q required' }, { status: 400 });
  try { return json({ ok: true, q, hits: ragSearch(q, limit) }); }
  catch (error) { return json({ ok: false, error: String(error).slice(0, 300) }, { status: 500 }); }
}
