import { json } from '@sveltejs/kit';
import { missionJson } from '$lib/server/fleet';

export async function GET() {
  return json(await missionJson(), { headers: { 'Cache-Control': 'no-store' } });
}
