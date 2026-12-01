import { json } from '@sveltejs/kit';
import { agentsJson, missionJson, hubError } from '$lib/server/fleet';

export async function GET({ params }) {
  try {
    if (params.path === 'agents') return json(await agentsJson(), { headers: { 'Cache-Control': 'no-store' } });
    if (params.path === 'mission') return json(await missionJson(), { headers: { 'Cache-Control': 'no-store' } });
    return json({ error: 'rota não encontrada' }, { status: 404 });
  } catch (error) {
    return json({ error: hubError(error) }, { status: 500 });
  }
}
