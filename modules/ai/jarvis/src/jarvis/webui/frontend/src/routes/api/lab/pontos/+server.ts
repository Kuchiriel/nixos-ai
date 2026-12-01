import { json } from '@sveltejs/kit';
import { labPontos } from '$lib/server/lab';
import { hubError } from '$lib/server/fleet';

export function GET() {
  try {
    return json(labPontos(), { headers: { 'Cache-Control': 'no-store, must-revalidate' } });
  } catch (error) {
    return json({ error: hubError(error) }, { status: 500 });
  }
}
