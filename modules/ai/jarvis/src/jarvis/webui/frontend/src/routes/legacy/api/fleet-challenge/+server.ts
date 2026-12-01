import { json } from '@sveltejs/kit';
import { readFileSync } from 'node:fs';
import { hubAuthorized } from '$lib/server/fleet';

export function GET({ request }) {
  if (!hubAuthorized(request)) return json({ error: 'token required' }, { status: 401 });
  const file = '/home/nixos/.local/state/jarvis/fleet-challenge/run.json';
  try {
    return json(JSON.parse(readFileSync(file, 'utf8')));
  } catch (error) {
    return json({ status: 'not-started', error: String(error) });
  }
}
