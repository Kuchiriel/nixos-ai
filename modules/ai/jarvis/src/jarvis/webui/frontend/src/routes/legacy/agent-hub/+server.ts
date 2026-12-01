import { readFileSync } from 'node:fs';

export function GET() {
  let html = readFileSync('/home/nixos/projects/nixos-ai/scripts/agent-hub-ui.html', 'utf8');
  html = html.replaceAll("'/api/", "'/legacy/api/").replaceAll('"/api/', '"/legacy/api/');
  return new Response(html, {
    headers: { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store, must-revalidate' },
  });
}
