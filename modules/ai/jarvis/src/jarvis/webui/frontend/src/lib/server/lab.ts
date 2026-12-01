import { readdirSync, readFileSync, statSync, existsSync } from 'node:fs';

const HYBRID = '/home/nixos/work/hybrid/';
const STEP_LIMIT = 60;

function readRun(arquivo: string) {
  const path = HYBRID + arquivo;
  const linhas = readFileSync(path, 'utf8').split('\n');
  const pontos: any[] = [];
  let result: any = null;
  for (const linha of linhas) {
    if (linha.startsWith('RESULT ')) {
      try { result = JSON.parse(linha.slice(7)); } catch { /* RESULT parcial */ }
      continue;
    }
    if (!linha.startsWith('{') || !linha.includes('"step"')) continue;
    try {
      const p = JSON.parse(linha);
      if ([p.step, p.phase, p.loss, p.val, p.acc].every(v => typeof v === 'number')) {
        pontos.push({ step: p.step, phase: p.phase, loss: p.loss, val: p.val, acc: p.acc });
      }
    } catch { /* linha parcial durante escrita */ }
  }
  return {
    pontos: pontos.slice(-STEP_LIMIT),
    result,
    arquivo,
    linhas: linhas.length,
    mtime: statSync(path).mtimeMs / 1000,
  };
}

function processosEscala(): Set<string> {
  const out = new Set<string>();
  for (const pid of readdirSync('/proc')) {
    if (!/^\d+$/.test(pid)) continue;
    try {
      const cmd = readFileSync('/proc/' + pid + '/cmdline', 'utf8').replaceAll('\0', ' ');
      const m = cmd.match(/train-(escala-[^\s]+?)\.py/);
      if (m) out.add(m[1]);
    } catch { /* processo some durante a varredura */ }
  }
  return out;
}

export function labPontos() {
  const runs: Record<string, ReturnType<typeof readRun>> = {};
  for (const arquivo of readdirSync(HYBRID)) {
    if (!/^escala-.+-run\.log$/.test(arquivo)) continue;
    try { runs[arquivo.replace('-run.log', '')] = readRun(arquivo); } catch { /* log some entre readdir/stat */ }
  }
  const porRecente = (a: string, b: string) => (runs[b].mtime || 0) - (runs[a].mtime || 0);
  const agoraTs = Date.now() / 1000;
  const abertos = Object.keys(runs).filter(k => !runs[k].result).sort(porRecente);
  const recentes = abertos.filter(k => agoraTs - runs[k].mtime < 6 * 3600);
  const processos = processosEscala();
  const vivos = recentes.filter(k => processos.has(k)).sort(porRecente);
  const agora = vivos[0] || recentes[0] || Object.keys(runs).sort(porRecente)[0] || null;
  let fechados = 0;
  try {
    const live = JSON.parse(readFileSync(HYBRID + 'live-status.json', 'utf8'));
    fechados = Array.isArray(live.jobs) ? live.jobs.filter((j: any) => j.done).length : 0;
  } catch { /* contador auxiliar */ }
  return {
    ts: new Date().toISOString(),
    runs,
    agora,
    s42: runs['escala-1216-s42-a'] || {},
    s51: runs['escala-1216-s51-a'] || {},
    vivos,
    vivos_fonte: '/proc train-escala-*.py + run.log sem RESULT',
    fechados,
  };
}

export function labFile(name: string): string {
  const allowed = new Set(['index.html', 'lab-agora.html', 'lab-dashboard.html']);
  if (!allowed.has(name)) throw new Error('arquivo de lab não permitido');
  const path = '/home/nixos/projects/nixos-ai/tools/lab-timeline/' + name;
  if (!existsSync(path)) throw new Error('arquivo ausente: ' + name);
  return readFileSync(path, 'utf8');
}
