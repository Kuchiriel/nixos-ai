import { json } from '@sveltejs/kit';
import { labResearch } from '$lib/server/lab';

export function GET() {
  return json(labResearch(), { headers: { 'Cache-Control': 'no-store' } });
}
