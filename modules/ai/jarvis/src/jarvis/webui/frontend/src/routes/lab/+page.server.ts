import { labPontos } from '$lib/server/lab';
import { hubError } from '$lib/server/fleet';

export const prerender = false;

export function load() {
  try { return { pontos: labPontos(), erro: null }; }
  catch (error) { return { pontos: null, erro: hubError(error) }; }
}
