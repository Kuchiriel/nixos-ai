import { agentsJson, missionJson } from '$lib/server/fleet';
import { labPontos } from '$lib/server/lab';

export const prerender = false;

export async function load() {
  const [agents, mission, lab] = await Promise.allSettled([agentsJson(), missionJson(), Promise.resolve(labPontos())]);
  return {
    agents: agents.status === 'fulfilled' ? agents.value : null,
    mission: mission.status === 'fulfilled' ? mission.value : null,
    lab: lab.status === 'fulfilled' ? lab.value : null,
  };
}
