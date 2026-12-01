import { readFileSync } from 'node:fs';

export const prerender = false;

export function load() {
  const raw = readFileSync('/home/nixos/projects/nixos-ai/modules/ai/jarvis/src/jarvis/webui/frontend/static/lab-secoes.json', 'utf8');
  return JSON.parse(raw);
}
