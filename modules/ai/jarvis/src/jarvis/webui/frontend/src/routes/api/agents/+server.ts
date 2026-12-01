import { json } from '@sveltejs/kit';
import { agentsJson } from '$lib/server/fleet';

export async function GET() {
  return json(await agentsJson(), { headers: { 'Cache-Control': 'no-store' } });
}
