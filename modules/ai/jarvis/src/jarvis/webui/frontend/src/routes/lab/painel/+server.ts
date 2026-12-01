import { json } from '@sveltejs/kit';
import { labPainel } from '$lib/server/lab';
import { hubError } from '$lib/server/fleet';

export function GET() {
  try { return json(labPainel(), { headers: { 'Cache-Control': 'no-store' } }); }
  catch (error) { return json({ erro: hubError(error).slice(0, 160) }, { status: 500 }); }
}
