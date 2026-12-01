import { labPontos, labResearch } from '$lib/server/lab';
import { hubError } from '$lib/server/fleet';

export const prerender = false;

export function load() {
  try { return { pontos: labPontos(), research: labResearch(), erro: null }; }
  catch (error) { return { pontos: null, research: null, erro: hubError(error) }; }
}
