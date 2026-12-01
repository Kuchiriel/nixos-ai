<script lang="ts">
  import { onMount } from 'svelte';

  interface P { step: number; phase: number; loss: number; val: number; acc: number }
  interface Run { pontos: P[]; result?: any; arquivo?: string; linhas?: number; mtime?: number }

  let { data } = $props();
  let runs = $state<Record<string, Run>>(data.pontos?.runs || {});
  let agora = $state<string | null>(data.pontos?.agora || null);
  let vivos = $state<string[]>(data.pontos?.vivos || []);
  let ts = $state<string>(data.pontos?.ts || '');
  let serie = $state('agora');
  let tip = $state<P | null>(null);
  let erro = $state<string | null>(data.erro || null);
  let research = $state<any>(data.research || null);

  onMount(() => {
    let vivo = true;
    async function puxar() {
      try {
        const [r, rr] = await Promise.all([
          fetch('/api/lab/pontos?t=' + Date.now(), { cache: 'no-store' }),
          fetch('/api/lab/research?t=' + Date.now(), { cache: 'no-store' }),
        ]);
        if (!r.ok) throw new Error('HTTP ' + r.status);
        const d = await r.json();
        research = await rr.json();
        if (!vivo) return;
        runs = d.runs || {};
        agora = d.agora || null;
        vivos = d.vivos || [];
        ts = d.ts || '';
        erro = null;
      } catch (e) {
        if (vivo) erro = e instanceof Error ? e.message : String(e);
      }
    }
    puxar();
    const timer = setInterval(puxar, 10000);
    return () => { vivo = false; clearInterval(timer); };
  });

  const runKeys = $derived(Object.keys(runs).sort());
  const ativoKey = $derived(serie === 'agora'
    ? (agora || runKeys[runKeys.length - 1] || '')
    : serie);
  const ativo = $derived(runs[ativoKey] as Run | undefined);
  const pts = $derived(ativo?.pontos?.slice(-40) || []);
  const refKey = $derived(runKeys.filter(k => k !== ativoKey && k.includes('1216')).slice(-1)[0]
    || runKeys.find(k => k !== ativoKey) || '');
  const outro = $derived((runs[refKey]?.pontos || []).slice(-40));
  const ult = $derived(pts[pts.length - 1]);
  const res = $derived(ativo?.result);
  const gateOk = $derived(!!res && res.val_loss <= 1.4058 && res.acc >= 0.6267);
  const geo = $derived.by(() => {
    if (pts.length < 2) return null;
    const x0 = pts[0].step, x1 = pts[pts.length - 1].step;
    const all = [...pts, ...outro].map(p => p.val);
    const y0 = Math.min(...all), y1 = Math.max(...all);
    return {
      X: (v: number) => 34 + (v - x0) * 480 / ((x1 - x0) || 1),
      Y: (v: number) => 130 - (v - y0) * 100 / ((y1 - y0) || 0.001),
      y0, y1,
    };
  });
  const hora = $derived(ts ? ts.replace('T', ' ').slice(0, 19) + 'Z' : '—');
  function label(k: string) {
    return k.replace('escala-1216-', '').replace('-a', '') + (vivos.includes(k) ? ' · vivo' : '');
  }
</script>

<svelte:head><title>Lab — rodada atual</title></svelte:head>

<div class="wrap">
  <div class="topo">
    <div>
      <h1>lab agora <span>· {hora}</span></h1>
      <p>SSR + atualização 10 s · mesma origem · fonte: run.log</p>
    </div>
    <nav><a href="/hub">mission control</a><a href="/lab-arquitetura">arquitetura 2D/3D</a><a href="/agents">agents</a></nav>
  </div>

  {#if erro}<div class="aviso">última atualização falhou: {erro}; mantendo os últimos dados válidos.</div>{/if}

  <div class="grid2">
    <section class="card">
      <div class="rotulo">RODADA ATUAL</div>
      <div class="run">{ativoKey || '—'}</div>
      <div class="grande">{ult ? 'passo ' + ult.step.toLocaleString('pt-BR') : (res ? 'RESULT' : '—')}</div>
      <div class="medidas">
        {#if ult}val <b>{ult.val}</b> · acc <b>{ult.acc}</b> · fase {ult.phase}{/if}
        {#if res} · RESULT val <b>{res.val_loss}</b> · acc <b>{res.acc}</b>{/if}
      </div>
      <div class="fonte">{ativo?.arquivo || 'sem arquivo'} · {vivos.length ? 'vivos: ' + vivos.join(', ') : 'sem run vivo'}</div>
    </section>
    <section class="card">
      <div class="rotulo">GATE PROMOCIONAL (INALTERADO)</div>
      <div class="grande">1,4058 / 0,6267</div>
      <div class="medidas">{res ? (gateOk ? 'esta semente cruza os números; promoção ainda exige decisão conjunta' : 'esta semente NÃO cruza; nada promovido') : 'curva intermediária não é RESULT; sem veredito e nada promovido'}</div>
    </section>
  </div>

  {#if research}
    <section class="card">
      <div class="rotulo">PESQUISA AGORA · JSONs/run.logs reais</div>
      <div class="research-grid">
        {#if research.molt}
          <article><h3>MoLT s51-off</h3><p>passo <b>{research.molt.step.toLocaleString('pt-BR')}</b>/{research.molt.total_steps.toLocaleString('pt-BR')} · val <b>{research.molt.val}</b> · acc <b>{research.molt.acc}</b></p><p>controle s50 {research.molt.control_val}/{research.molt.control_acc} → Δ <b>{research.molt.delta_val >= 0 ? '+' : ''}{research.molt.delta_val}</b> val / {research.molt.delta_acc} acc</p><small>{research.molt.run}</small></article>
        {/if}
        {#if research.elr}
          <article><h3>ELR · Elastic Latent Recurrence</h3><p>{research.elr.status} · +{research.elr.delta_params_pct}% params · zero-init {research.elr.zero_init ? 'confirmado' : 'falhou'}</p><p>val k1 <b>{research.elr.val_k1}</b> · val k4 <b>{research.elr.val_k4}</b> · {research.elr.steps} passos mixed-depth</p><small>base hash igual ao controle: {research.elr.base_hash_equal ? 'sim' : 'não'}</small></article>
        {/if}
        {#if research.halting}
          <article><h3>Halting por Δ de logits</h3><p>threshold {research.halting.threshold} → <b>{research.halting.loops_executed_pct_mean}%</b> dos loops (3/4) em todos os chunks</p>{#if research.halting.first}<p>offset 0: val <b>{research.halting.first.val_loss.toFixed(4)}</b> · acc <b>{research.halting.first.acc.toFixed(4)}</b></p>{/if}<small>halting-smoke-threshold-0.3.json</small></article>
        {/if}
        {#if research.untiedB}
          <article><h3>Untied B · compute fixo</h3><p>{research.untiedB.status} · {research.untiedB.blocks} blocos · <b>+{research.untiedB.delta_params_pct}% params</b></p><p>val finito: {JSON.stringify(research.untiedB.losses)}</p><small>bracoB-smoke-result.json · 11 aplicações/token</small></article>
        {/if}
      </div>
    </section>
  {/if}

  <div class="tabs">
    <button class="tab" class:on={serie === 'agora'} onclick={() => serie = 'agora'}>AGORA</button>
    {#each runKeys as k}
      <button class="tab" class:on={serie === k} onclick={() => serie = k}>{label(k)}</button>
    {/each}
  </div>

  <section class="card">
    {#if pts.length > 1 && geo}
      <svg viewBox="0 0 520 150" style="width:100%;touch-action:pan-y" aria-label="curva val por passo">
        {#each [0, 1, 2, 3] as i}
          <line x1="34" y1={10 + i * 30} x2="514" y2={10 + i * 30} stroke="#232c3b" />
          <text x="2" y={13 + i * 30} fill="#8b98ab" font-size="8">{(geo.y1 - i * (geo.y1 - geo.y0) / 3).toFixed(2)}</text>
        {/each}
        <path d={outro.map((p, i) => (i ? 'L' : 'M') + geo.X(p.step).toFixed(1) + ' ' + geo.Y(p.val).toFixed(1)).join(' ')} fill="none" stroke="#8b98ab" stroke-width="1.6" stroke-dasharray="4 3" />
        <path d={pts.map((p, i) => (i ? 'L' : 'M') + geo.X(p.step).toFixed(1) + ' ' + geo.Y(p.val).toFixed(1)).join(' ')} fill="none" stroke="#5cb3ff" stroke-width="2.4" />
        {#each pts as p}
          <circle cx={geo.X(p.step)} cy={geo.Y(p.val)} r="4" fill="#5cb3ff" role="button" tabindex="0" onclick={() => tip = tip === p ? null : p} />
        {/each}
      </svg>
      {#if tip}<div class="tooltip"><b>passo {tip.step.toLocaleString('pt-BR')}</b> · fase {tip.phase} · val <b>{tip.val}</b> · acc <b>{tip.acc}</b> · loss <b>{tip.loss}</b></div>{/if}
      <p class="fonte">azul = {ativoKey} · cinza = {refKey || 'referência'} · {pts.length} pontos medidos</p>
    {:else}
      <p>sem pontos ainda{res ? ' · RESULT val ' + res.val_loss : ''}</p>
    {/if}
  </section>
</div>

<style>
  .wrap { padding: 4px; max-width: 900px; margin: 0 auto; }
  .topo { display:flex; justify-content:space-between; gap:12px; flex-wrap:wrap; margin-bottom:12px; }
  h1 { font-size:18px; margin:0 0 4px; } h1 span { color:#8b98ab; font-size:11px; }
  p { margin:0; color:#9aa8ba; font-size:11px; } nav { display:flex; gap:12px; align-items:center; flex-wrap:wrap; }
  nav a { color:#5cb3ff; font-size:11px; }
  .grid2 { display:grid; grid-template-columns:1fr 1fr; gap:10px; }
  .card { background:#141922; border:1px solid #232c3b; border-radius:14px; padding:14px; margin-top:10px; }
  .rotulo { color:#8b98ab; font-size:10px; font-weight:700; letter-spacing:1px; }
  .run { color:#5cb3ff; font-size:12px; margin-top:7px; overflow-wrap:anywhere; }
  .grande { font-size:22px; font-weight:750; margin-top:4px; }
  .medidas { color:#c6d0dd; font-size:12px; margin-top:5px; }
  .fonte { color:#8b98ab; font-size:10px; margin-top:8px; overflow-wrap:anywhere; }
  .tabs { display:flex; gap:6px; flex-wrap:wrap; margin-top:12px; }
  .tab { padding:7px 11px; border-radius:10px; background:#1b2230; font-size:11px; font-weight:700; color:#8b98ab; border:1px solid #232c3b; min-height:34px; }
  .tab.on { color:#06121f; background:#5cb3ff; border-color:#5cb3ff; }
  .research-grid { display:grid; grid-template-columns:repeat(2,1fr); gap:10px; margin-top:10px; }
  .research-grid article { background:#0d1117; border:1px solid #232c3b; border-radius:11px; padding:10px; min-width:0; }
  .research-grid h3 { font-size:12px; color:#5cb3ff; margin:0 0 6px; }
  .research-grid p { font-size:11px; line-height:1.45; margin:3px 0; }
  .research-grid small { color:#6f7d90; font-size:9px; overflow-wrap:anywhere; }
  @media (max-width:640px) { .research-grid { grid-template-columns:1fr; } }
  .aviso { background:#2b2111; color:#f0c36d; border:1px solid #6b531c; padding:9px; border-radius:10px; font-size:11px; }
  .tooltip { background:#1b2230; border:1px solid #5cb3ff; border-radius:10px; padding:8px; margin-top:8px; font-size:11px; }
  @media (max-width:640px) { .grid2 { grid-template-columns:1fr; } .grande { font-size:19px; } }
</style>
