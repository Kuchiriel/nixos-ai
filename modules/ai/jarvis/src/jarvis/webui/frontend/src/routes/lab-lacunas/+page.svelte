<script lang="ts">
  import { onMount } from 'svelte';
  // (01/12, dono: 'as coisas do lab todas precisam viver no sveltekit mission
  // control') — LACUNAS PREENCHIDAS pelo juiz. Fonte unica: /lab/lacunas (hub
  // le do lab-facts.json). Nada digitado aqui.
  interface Item { id: string; numero: string; leitura?: string; fonte?: string }
  let dados = $state<{ ts?: string; total_preenchidas?: number; aainda_sem_numero?: string[]; itens?: Item[] } | null>(null);
  let aberto = $state<string | null>(null);

  onMount(async () => {
    try { dados = await fetch('/lab/lacunas').then(r => r.json()); } catch {}
  });
</script>

<svelte:head>
  <title>Lacunas preenchidas · Lab</title>
</svelte:head>

<div class="page">
  <h1>Lacunas preenchidas</h1>
  {#if dados && dados.itens}
    <p class="sub">
      {dados.total_preenchidas ?? dados.itens.length} números achados em disco pelo juiz
      {#if dados.ts}<span class="ts"> · {dados.ts.slice(0, 10)}</span>{/if}
      — nada deduzido virou medido.
    </p>
    <div class="grid">
      {#each dados.itens as it}
        <button class="card" class:aberta={aberto === it.id} onclick={() => (aberto = aberto === it.id ? null : it.id)}>
          <span class="id">{it.id}</span>
          <span class="num">{it.numero}</span>
          {#if aberto === it.id}
            <span class="lei">{it.leitura ?? ''}</span>
            <span class="fonte">fonte: {it.fonte ?? '—'}</span>
          {/if}
        </button>
      {/each}
    </div>
    {#if dados.ainda_sem_numero?.length}
      <p class="ainda">ainda sem número: {dados.ainda_sem_numero.join(' · ')}</p>
    {/if}
  {:else}
    <p class="sub">carregando…</p>
  {/if}
</div>

<style>
  .page { padding: 18px; max-width: 1100px; margin: 0 auto; font-family: system-ui, sans-serif; }
  h1 { font-size: 20px; margin: 0 0 4px; color: var(--v2-text, #e6edf3); }
  .sub { font-size: 12px; color: var(--v2-muted, #8b949e); margin: 0 0 14px; }
  .ts { opacity: 0.8; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 10px; }
  .card { display: flex; flex-direction: column; gap: 3px; text-align: left; padding: 10px 12px;
          background: var(--v2-card, #161b22); border: 1px solid var(--v2-line, #30363d);
          border-radius: 10px; cursor: pointer; color: var(--v2-text, #e6edf3); font: inherit; }
  .card:hover, .card.aberta { border-color: #1f6feb; }
  .id { font-size: 10px; color: #79c0ff; text-transform: uppercase; letter-spacing: 0.06em; }
  .num { font-size: 13px; }
  .lei { font-size: 11px; color: var(--v2-muted, #8b949e); }
  .fonte { font-size: 10px; color: var(--v2-muted, #8b949e); opacity: 0.8; }
  .ainda { font-size: 10px; color: #d29922; margin-top: 12px; }
</style>