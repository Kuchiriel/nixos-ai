import { agentsJson, missionJson, hubError } from '$lib/server/fleet';

export const prerender = false;

export async function load() {
  const [agents, mission] = await Promise.allSettled([agentsJson(), missionJson()]);
  return {
    agents: agents.status === 'fulfilled' ? agents.value : null,
    mission: mission.status === 'fulfilled' ? mission.value : null,
    erro: agents.status === 'rejected' ? hubError(agents.reason) : null,
  };
}
