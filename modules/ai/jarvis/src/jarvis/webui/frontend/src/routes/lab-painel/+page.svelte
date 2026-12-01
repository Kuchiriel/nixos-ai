<script lang="ts">
  import { onMount, onDestroy } from 'svelte';
  // (01/12, dono: 'as coisas do lab todas precisam viver no sveltekit mission
  // control') — PAINEL VIVO. Fonte unica: /lab/painel (hub -> lab-facts.json +
  // live-status.json). Nada digitado aqui.
  let d = $state<any>(null);
  let timer: any = null;

  async function carga() {
    try { d = await fetch('/lab/painel').then(r => r.json()); } catch {}
  }
  onMount(async () => { await carga(); timer = setInterval(carga, 30000); });
  onDestroy(() => { if (timer) clearInterval(timer); });

  const n = (v: any) => (v === null || v === undefined || v === '') ? '—' : String(v).replace('.', ',');
  const sinal = (v: any) => (v < 0 ? '−' : '+') + Math.abs(Number(v)).toFixed(4).replace('.', ',');
</script>

<svelte:head><title>Painel vivo · Lab</title></svelte:head>

<div class="page">
  <h1>Painel vivo</h1>
  {#if d}
    <div class="topo">
      <div class="bloco"><span class="rot">melhor medido</span>
        <b class="ok">{d.melhor ? `${d.melhor.frente} · val ${n(d.melhor.val)} · acc ${n(d.melhor.acc)}` : '—'}</b></div>
      <div class="bloco"><span class="rot">canônico (intocado)</span>
        <b class="atencao">{d.canonico ? `${d.canonico.frente} · val ${n(d.canonico.val)}` : '—'}</b></div>
      <div class="bloco"><span class="rot">trajetória (Δ val batch1−batch8)</span>
        <b>{#each ['d320', 'd704', 'd1216'] as t}{@const x = d.trajetoria?.[t]}
          {t} {x ? `${sinal(x.media)} (${x.n}×)` : '—'}{#if t !== 'd1216'} · {/if}
        {/each}</b></div>
      <div class="bloco"><span class="rot">gate promocional</span>
        <b>val ≤ {n(d.gate_promocional?.val)} e acc ≥ {n(d.gate_promocional?.acc)}
          <span class="rot">· faixa de ruído {n(d.piso_ruido)}</span></b></div>
    </div>
    <div class="porque"><b>por que não promoveu:</b> {d.trava}</div>
    <div class="jobs">
      <span class="rot">jobs</span>
      {#each d.jobs || [] as j}
        <span class="job" class:done={j.done}>{j.done ? '✔' : '▶'} {j.id}</span>
      {/each}
    </div>
    <p class="ts">fonte: lab-facts.json ({String(d.ts || '').slice(0, 16)}) · atualiza a cada 30 s</p>
  {:else}
    <p class="sub">carregando…</p>
  {/if}
</div>

<style>
  .page { padding: 18px; max-width: 1100px; margin: 0 auto; font-family: system-ui, sans-serif; }
  h1 { font-size: 20px; margin: 0 0 12px; color: var(--v2-text, #e6edf3); }
  .topo { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 10px; }
  .bloco { background: var(--v2-card, #161b22); border: 1px solid var(--v2-line, #30363d);
           border-radius: 10px; padding: 10px 12px; display: flex; flex-direction: column; gap: 3px; }
  .bloco b { font-size: 13px; color: var(--v2-text, #e6edf3); font-weight: 600; }
  .rot { font-size: 10px; color: var(--v2-muted, #8b949e); text-transform: uppercase; letter-spacing: 0.06em; }
  .ok { color: #3fb950 !important; } .atencao { color: #d29922 !important; }
  .porque { font-size: 11px; color: #d29922; margin: 12px 0 8px; }
  .jobs { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
  .job { font-size: 11px; padding: 2px 8px; border-radius: 8px; background: var(--v2-card, #161b22);
         border: 1px solid var(--v2-line, #30363d); color: var(--v2-text, #e6edf3); }
  .job.done { opacity: 0.6; }
  .ts { font-size: 10px; color: var(--v2-muted, #8b949e); margin-top: 12px; }
</style>