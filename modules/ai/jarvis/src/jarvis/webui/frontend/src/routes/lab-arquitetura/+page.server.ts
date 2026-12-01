import { readFileSync } from 'node:fs';

export const prerender = false;
const T = '/home/nixos/projects/nixos-ai/tools/lab-timeline/';

export async function load() {
  try {
    const raw = readFileSync(T + 'mach-arch.generated.js', 'utf8');
    const arch = JSON.parse(raw.slice(raw.indexOf('=') + 1).trim().replace(/;$/, ''));
    const archSsr = readFileSync(T + 'mach-arch-static.html', 'utf8');
    return { arch, archSsr, erro: null };
  } catch (error) {
    return { arch: null, archSsr: '', erro: error instanceof Error ? error.message : String(error) };
  }
}
