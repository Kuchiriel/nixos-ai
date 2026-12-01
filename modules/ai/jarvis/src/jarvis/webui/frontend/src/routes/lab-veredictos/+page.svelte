<script lang="ts">
  import { onMount } from 'svelte';
  // (01/12, dono: 'as coisas do lab todas precisam viver no sveltekit mission
  // control') — VEREDICTOS do juiz por par. Fonte unica: /lab/veredictos (hub ->
  // JSONs FIXADOS lab-ab-juiz-ia-verdicts*.json). Nada reavaliado aqui.
  interface Par { par: string; voto: string; just?: string; fonte?: string }
  let d = $state<any>(null);

  onMount(async () => {
    try { d = await fetch('/lab/veredictos').then(r => r.json()); } catch {}
  });

  const cor = (v: string) => (v === 'empate' ? '#8b949e' : v === 'A' ? '#1f6feb' : '#8957e5');
</script>

<svelte:head><title>Veredictos do juiz · Lab</title></svelte:head>

<div class="page">
  <h1>Veredictos do juiz</h1>
  {#if d?.pares?.length}
    <p class="sub">{d.juiz || 'juiz'} · {d.total} pares · placar
      {#each Object.keys(d.placar || {}) as k}<span class="tag">{k}: {d.placar[k]}</span>{/each}
    </p>
    {#if d.ressalva}<p class="ressalva">ressalva: {d.ressalva}</p>{/if}
    <div class="lista">
      {#each d.pares as p}
        <div class="par">
          <span class="id">{p.par}</span>
          <span class="voto" style="color:{cor(p.voto)}">{p.voto}</span>
          <span class="just">{p.just || '—'}</span>
        </div>
      {/each}
    </div>
    <p class="ts">fonte: {d.fonte} · veredictos FIXADOS (não reavaliados)</p>
  {:else}
    <p class="sub">carregando…</p>
  {/if}
</div>

<style>
  .page { padding: 18px; max-width: 1100px; margin: 0 auto; font-family: system-ui, sans-serif; }
  h1 { font-size: 20px; margin: 0 0 4px; color: var(--v2-text, #e6edf3); }
  .sub { font-size: 12px; color: var(--v2-muted, #8b949e); margin: 0 0 8px; }
  .tag { display: inline-block; background: var(--v2-card, #161b22); border: 1px solid var(--v2-line, #30363d);
         border-radius: 8px; padding: 1px 7px; margin-left: 4px; font-size: 11px; }
  .ressalva { font-size: 11px; color: #d29922; margin: 0 0 12px; }
  .lista { display: flex; flex-direction: column; gap: 4px; }
  .par { display: grid; grid-template-columns: 110px 56px 1fr; gap: 8px; align-items: baseline;
         background: var(--v2-card, #161b22); border: 1px solid var(--v2-line, #30363d);
         border-radius: 8px; padding: 6px 10px; font-size: 12px; }
  .id { color: #79c0ff; font-size: 10px; text-transform: uppercase; }
  .voto { font-weight: 700; }
  .just { color: var(--v2-text, #e6edf3); opacity: 0.85; }
  .ts { font-size: 10px; color: var(--v2-muted, #8b949e); margin-top: 12px; }
</style>