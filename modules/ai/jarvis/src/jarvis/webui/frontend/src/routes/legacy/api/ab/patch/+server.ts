import { json } from '@sveltejs/kit';
import { readFileSync } from 'node:fs';
import { hubAuthorized } from '$lib/server/fleet';

export function GET({ request, url }) {
  if (!hubAuthorized(request)) return json({ error: 'token required' }, { status: 401 });
  const file = String(url.searchParams.get('file') || '');
  if (!/^patch-[A-Za-z0-9_.-]+\.diff$/.test(file)) return json({ error: 'file invalido' }, { status: 400 });
  try {
    const body = readFileSync('/home/nixos/logs/ab_loop/' + file, 'utf8');
    return new Response(body, { status: 200, headers: { 'Content-Type': 'text/plain; charset=utf-8' } });
  } catch {
    return json({ error: 'patch nao encontrado' }, { status: 404 });
  }
}
