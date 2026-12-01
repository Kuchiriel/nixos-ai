import { json } from '@sveltejs/kit';
import { labPontos } from '$lib/server/lab';

export function GET() {
  return json(labPontos(), { headers: { 'Cache-Control': 'no-store, must-revalidate' } });
}
