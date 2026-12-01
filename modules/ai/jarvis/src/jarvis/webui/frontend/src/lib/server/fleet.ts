import { readFileSync } from 'node:fs';
import { timingSafeEqual } from 'node:crypto';

const HOME = '/home/nixos';
const OC = process.env.AGENTS_OC_URL || 'http://100.121.100.103:4599/';
const ROSTER = HOME + '/projects/.agents/roster.json';
const TASKS_FILE = HOME + '/.local/state/jarvis/agent-hub-tasks.json';
const BUSY_MS = Number(process.env.AGENT_HUB_BUSY_MS || 90000);

let authCache: string | null = null;
function authorization(): string {
  if (authCache !== null) return authCache;
  const raw = readFileSync(HOME + '/.config/opencode/server.env', 'utf8');
  const password = raw.match(/^OPENCODE_SERVER_PASSWORD=(.*)$/m)?.[1]?.trim().replace(/^["']|["']$/g, '') || '';
  authCache = 'Basic ' + Buffer.from('opencode:' + password).toString('base64');
  return authCache;
}

export async function ocJson(path: string) {
  const r = await fetch(OC + path, {
    headers: { Authorization: authorization() },
    cache: 'no-store',
    signal: AbortSignal.timeout(10000),
  });
  const body = await r.text();
  try { return { status: r.status, json: JSON.parse(body) }; }
  catch { return { status: r.status, json: null, body }; }
}

async function sessions() {
  const { status, json } = await ocJson('api/session');
  if (status !== 200) throw new Error('OpenCode /api/session HTTP ' + status);
  const list = Array.isArray(json) ? json : (json?.data || []);
  return new Map<string, any>(list.map((s: any) => [String(s.id), s]));
}

function roster(): any[] {
  try { return JSON.parse(readFileSync(ROSTER, 'utf8')).agents || []; }
  catch { return []; }
}

function sessionModel(s: any) {
  return s?.model ? (typeof s.model === 'object' ? (s.model.modelID || s.model.id) : s.model) : null;
}

export async function agentsJson() {
  let map = new Map<string, any>();
  let ocOk = false;
  try { map = await sessions(); ocOk = true; } catch { /* painel mostra OFFLINE sem inventar busy */ }
  const rr = roster();
  const rows: any[] = rr.map(a => {
    const s = a.session ? map.get(a.session) : null;
    const updated = s?.time?.updated ?? null;
    const busy = updated ? (Date.now() - updated < BUSY_MS) : null;
    return {
      name: a.name, codename: a.codename || '?', lane: a.lane || '-', session: a.session || null,
      busy, updated, status: s ? (busy ? 'busy' : 'idle') : 'ghost', persona: a.mbti || null,
      model: a.model || sessionModel(s), note: a.note || null, context: a.context || null,
      host: a.host || null, aliases: a.aliases || null,
    };
  });
  const covered = new Set(rr.map(a => a.session).filter(Boolean));
  for (const [sid, s] of map) {
    if (covered.has(sid)) continue;
    const updated = s.time?.updated ?? null;
    const busy = updated ? (Date.now() - updated < BUSY_MS) : null;
    rows.push({
      name: s.title || sid, codename: null, lane: '-', session: sid, busy, updated,
      status: busy ? 'busy' : 'idle', persona: null, model: sessionModel(s),
      note: 'sessao sem dono no roster', context: null, host: s.location?.directory || null,
      aliases: null, unclaimed: true,
    });
  }
  rows.sort((x, y) => Number(!!y.busy) - Number(!!x.busy) || String(x.codename || x.name).localeCompare(String(y.codename || y.name)));
  return { servers: { opencode: ocOk }, agents: rows, ts: Date.now() };
}

export function tasksJson() {
  try {
    const tasks = JSON.parse(readFileSync(TASKS_FILE, 'utf8'));
    return Array.isArray(tasks) ? tasks : [];
  } catch { return []; }
}

function abEvents() {
  const events: any[] = [];
  try {
    const lines = readFileSync('/home/nixos/logs/ab_loop/results.jsonl', 'utf8').split('\n').filter(Boolean).slice(-100);
    for (const line of lines) {
      try {
        const r = JSON.parse(line);
        const text = `A/B ${r.modelo || '?'} @ ${r.nivel || 'L3'}: ${r.checker || r.erro || r.veredito || 'medido'}`;
        const failed = !!(r.erro || r.error || r.veredito === 'fail' || r.ok === false || /failed/i.test(String(r.checker || '')) && !/0 failed/i.test(String(r.checker)));
        events.push({ kind: failed ? 'fail' : 'ok', text, ts: r.ts || Date.now(), meta: { src: 'ab', modelo: r.modelo, nivel: r.nivel } });
      } catch { /* linha parcial */ }
    }
  } catch { /* A/B pode não ter log */ }
  return events;
}

function legacyEvents() {
  try {
    const j = JSON.parse(readFileSync(HOME + '/.local/state/jarvis/mission-legacy-snapshot.json', 'utf8'));
    return [...(j.recentEvents || []), ...(j.failures || [])];
  } catch { return []; }
}

export async function missionJson() {
  const j = await agentsJson().catch(error => ({ servers: { opencode: false }, agents: [], error: String(error) }));
  const agents = j.agents || [];
  const now = Date.now();
  const byStatus = agents.reduce((acc: Record<string, number>, a: any) => {
    const k = a.status || 'unknown'; acc[k] = (acc[k] || 0) + 1; return acc;
  }, {});
  const allEvents = [...legacyEvents(), ...abEvents()];
  const seen = new Set<string>();
  const events = allEvents.filter(e => {
    const key = `${e.kind}|${e.text}|${e.ts}`; if (seen.has(key)) return false; seen.add(key); return true;
  }).sort((a, b) => (b.ts || 0) - (a.ts || 0));
  const failures = events.filter(e => ['fail', 'error'].includes(String(e.kind).toLowerCase())).slice(0, 10);
  const recentEvents = events.slice(0, 30);
  const stale = agents.filter((a: any) => a.updated && now - a.updated > 30 * 60 * 1000 && !a.unclaimed)
    .slice(0, 10).map((a: any) => ({ name: a.codename || a.name, session: a.session, age_s: Math.round((now - a.updated) / 1000), status: a.status, model: a.model }));
  const openTasks = tasksJson().filter(t => ['pending', 'doing', 'blocked'].includes(t.status)).slice(0, 8);
  const nextActions = [
    ...openTasks.slice(0, 4).map(t => `${t.status}: ${t.title}${t.agent ? ' -> ' + t.agent : ''}`),
    ...(stale.length ? [`revisar stale: ${stale[0].name}`] : []),
    ...(failures.length ? [`investigar falha: ${String(failures[0].text).slice(0, 80)}`] : []),
  ].slice(0, 6);
  const suggested = failures.length ? `investigar falha: ${String(failures[0].text).slice(0, 100)}`
    : stale.length ? `acordar/revisar stale: ${stale[0].name}`
    : openTasks.length ? `avançar task: ${openTasks[0].title}${openTasks[0].agent ? ' -> ' + openTasks[0].agent : ''}`
    : 'monitorar frota e enfileirar próxima frente útil';
  return {
    ok: true, ts: now, servers: j.servers,
    counts: { total: agents.length, roster: agents.filter((a: any) => !a.unclaimed).length, unclaimed: agents.filter((a: any) => a.unclaimed).length, ...byStatus },
    stale, failures, recentEvents,
    chief: {
      blockers: failures.slice(0, 5).map(f => f.text),
      stale: stale.slice(0, 5).map(x => `${x.name} (${Math.round(x.age_s / 60)}m, ${x.status})`),
      next_actions: nextActions, suggested_action: suggested, open_tasks: openTasks.length,
    },
    links: { lab: '/lab', architecture: '/lab-arquitetura', agents: '/agents', hub: '/hub' },
  };
}

export function hubAuthorized(request: Request): boolean {
  let token = '';
  try { token = readFileSync(HOME + '/.config/opencode/agent-hub.token', 'utf8').trim(); } catch { return false; }
  const supplied = request.headers.get('x-agent-hub-token') || request.headers.get('authorization')?.replace(/^Bearer\s+/i, '') || '';
  if (!token || !supplied || token.length !== supplied.length) return false;
  return timingSafeEqual(Buffer.from(token), Buffer.from(supplied));
}

export function hubError(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}
