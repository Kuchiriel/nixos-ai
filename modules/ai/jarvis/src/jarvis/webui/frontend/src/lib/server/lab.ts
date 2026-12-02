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


const FACTS = '/home/nixos/projects/ai-mesh/docs/';
function factsJson() {
  return JSON.parse(readFileSync(FACTS + 'lab-facts.json', 'utf8'));
}


function jsonIfExists(path: string): any {
  try { return JSON.parse(readFileSync(path, 'utf8')); } catch { return null; }
}

function lastStep(file: string): any {
  try {
    const lines = readFileSync(HYBRID + file, 'utf8').split('\n');
    for (let i = lines.length - 1; i >= 0; i--) {
      if (!lines[i].startsWith('{') || !lines[i].includes('"step"')) continue;
      const p = JSON.parse(lines[i]);
      if (typeof p.step === 'number') return p;
    }
  } catch { /* log parcial */ }
  return null;
}

function stepAt(file: string, step: number): any {
  try {
    for (const line of readFileSync(HYBRID + file, 'utf8').split('\n')) {
      if (!line.startsWith('{')) continue;
      const p = JSON.parse(line);
      if (p.step === step) return p;
    }
  } catch { /* sem ponto */ }
  return null;
}

export function labResearch() {
  const run = 'molt-kv-d1216-s51-off-run.log';
  const last = lastStep(run);
  const control = last ? stepAt('escala-1216-s50-a-run.log', last.step) : null;
  const elr = jsonIfExists('/tmp/elr.json');
  const halting = jsonIfExists(HYBRID + 'halting-smoke-threshold-0.3.json');
  const untiedB = jsonIfExists(HYBRID + 'bracoB-smoke-result.json');
  return {
    ts: new Date().toISOString(),
    molt: last ? {
      run: run.replace('-run.log', ''), step: last.step, total_steps: 160000,
      val: last.val, acc: last.acc, control_val: control?.val ?? null, control_acc: control?.acc ?? null,
      delta_val: control ? Number((last.val - control.val).toFixed(4)) : null,
      delta_acc: control ? Number((last.acc - control.acc).toFixed(4)) : null,
      result: jsonIfExists(HYBRID + 'molt-kv-d1216-s51-off-modelo.json'),
    } : null,
    elr: elr ? {
      status: elr.status, params_elr: elr.params_elr, delta_params_pct: elr.delta_params_pct,
      val_k1: elr.val_k1_one_loop, val_k4: elr.val_k4_fundo,
      zero_init: elr.cond_zero_init_confirmado, base_hash_equal: elr.base_hash_igual_ao_controle,
      steps: elr.steps,
    } : null,
    halting: halting ? {
      threshold: halting.threshold, loops_executed_pct_mean: halting.loops_executed_pct_mean,
      halted: halting.rows?.every((r: any) => r.halted), first: halting.rows?.[0] || null,
    } : null,
    untiedB: untiedB ? {
      status: untiedB.status, params: untiedB.params_bracoB, delta_params_pct: untiedB.delta_params_pct,
      blocks: untiedB.blocos_bracoB, losses: untiedB.losses,
    } : null,
  };
}

export function labLacunas() {
  const lf = factsJson();
  const gate = (lf.gates || []).find((g: any) => String(g.id || '').startsWith('lacunas-juiz-')) || null;
  const itens = gate?.preenchidas || [];
  return {
    ts: gate?.ts || lf.ts || '', total_preenchidas: itens.length,
    ainda_sem_numero: gate?.ainda_sem_numero || [],
    itens: itens.map((x: any) => ({ id: x.id, numero: x.numero, leitura: x.leitura, fonte: x.fonte })),
  };
}

function trajectory(lf: any, tamanho: string) {
  const ds = (lf.pares_escala || []).filter((p: any) => String(p.event || '').includes(tamanho))
    .map((p: any) => p.delta_A_menos_B).filter((d: any) => d !== null && d !== undefined);
  if (!ds.length) return null;
  const media = ds.reduce((a: number, b: number) => a + b, 0) / ds.length;
  return { media: Number(media.toFixed(4)), n: ds.length };
}

export function labPainel() {
  const lf = factsJson();
  const up = lf.checkpoint_operacional || {};
  const bc = lf.baseline_canonico_gate || {};
  let trava = 'promocao canonical exige eixo distinto (decisao conjunta 29/11)';
  for (const p of lf.pendencias || []) {
    if (/par 2\/2 falhou|sem promocao/i.test(String(p))) { trava = String(p).slice(0, 150); break; }
  }
  let jobs: any[] = [];
  try {
    const ls = JSON.parse(readFileSync(HYBRID + 'live-status.json', 'utf8'));
    jobs = (ls.jobs || []).map((j: any) => ({ id: j.id, done: j.done === true }));
  } catch { /* auxiliar; o vivo real vem de labPontos */ }
  return {
    ts: lf.ts || '',
    melhor: up.val_loss !== undefined ? { frente: up.frente, val: up.val_loss, acc: up.acc } : null,
    canonico: bc.val_loss !== undefined ? { frente: bc.frente, val: bc.val_loss, acc: bc.acc } : null,
    trava,
    trajetoria: { d320: trajectory(lf, 'd320'), d704: trajectory(lf, 'd704'), d1216: trajectory(lf, 'd1216') },
    piso_ruido: 0.0012, gate_promocional: { val: 1.4058, acc: 0.6267 }, jobs,
    vivos: labPontos().vivos,
  };
}

export function labCurva() {
  const lf = factsJson();
  const pontos: any[] = [];
  for (const p of lf.pares_escala || []) {
    const ev = String(p.event || '');
    const tamanho = ev.includes('d1216') ? 'd1216' : ev.includes('d320') ? 'd320' : ev.includes('d704') ? 'd704' : '?';
    const delta = p.delta_A_menos_B;
    if (delta === undefined || delta === null) continue;
    const seed = ev.includes('s50') ? 's50' : ev.includes('s42') ? 's42' : '?';
    pontos.push({ tamanho, seed, delta, ts: p.ts || '', evento: p.event || '', consolidado: false });
  }
  // Consolidações multi-semente em lf.gates: o estado atual, não só o par antigo.
  const incluidos = new Set(pontos.map(p => p.evento));
  for (const g of lf.gates || []) {
    const id = String(g.id || '');
    if (!id.includes('d1216') || !id.includes('consolid')) continue;
    const delta = g.delta_medio_vs_B ?? g.value?.delta_medio_vs_B;
    if (delta === undefined || delta === null || incluidos.has(id)) continue;
    pontos.push({ tamanho: 'd1216', seed: 'consolidado-4', delta, ts: g.ts || lf.ts || '', evento: id, consolidado: true });
    incluidos.add(id);
  }
  return {
    ts: lf.ts || '', pontos, piso_ruido: 0.0012,
    gate_promocional: { val: 1.4058, acc: 0.6267, cruzado: false },
    leitura: 'delta val batch1 - batch8 · verde = mais passos rendem mais · vermelho = passos maiores rendem mais',
  };
}

export function labVeredictos() {
  const arquivos = readdirSync(FACTS).filter(f => /^lab-ab-juiz-ia-verdicts.*\.json$/.test(f)).sort();
  let juiz = '', ressalva = '', fonte = '';
  let placar: Record<string, any> = {};
  const pares: any[] = [];
  for (const arquivo of arquivos) {
    const d = JSON.parse(readFileSync(FACTS + arquivo, 'utf8'));
    if (d.juiz) juiz = d.juiz;
    if (d.ressalva) ressalva = String(d.ressalva).slice(0, 300);
    if (d.placar) placar = Object.assign(placar, d.placar);
    fonte = fonte ? fonte + ' + ' + arquivo : arquivo;
    for (const k of Object.keys(d.verdicts || {})) {
      if (pares.some(p => p.par === k)) continue;
      pares.push({ par: k, voto: d.verdicts[k].voto || '?', just: d.verdicts[k].just || '' });
    }
  }
  return { ts: new Date().toISOString(), juiz, ressalva, placar, fonte, total: pares.length, pares };
}

export function labFile(name: string): string {
  const allowed = new Set(['index.html', 'lab-agora.html', 'lab-dashboard.html']);
  if (!allowed.has(name)) throw new Error('arquivo de lab não permitido');
  const path = '/home/nixos/projects/nixos-ai/tools/lab-timeline/' + name;
  if (!existsSync(path)) throw new Error('arquivo ausente: ' + name);
  return readFileSync(path, 'utf8');
}
