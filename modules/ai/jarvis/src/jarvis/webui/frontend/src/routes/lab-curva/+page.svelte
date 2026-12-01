<script lang="ts">
  import { onMount } from 'svelte';
  // (01/12, dono: 'as coisas do lab todas precisam viver no sveltekit mission
  // control') — CURVA do 3x3. Fonte unica: /lab/curva (hub -> lab-facts.json
  // pares_escala). Nada digitado aqui.
  interface Ponto { tamanho: string; seed: string; delta: number; ts?: string; evento?: string }
  let d = $state<any>(null);

  onMount(async () => {
    try { d = await fetch('/lab/curva').then(r => r.json()); } catch {}
  });

  const grupos = $derived.by(() => {
    if (!d?.pontos?.length) return [];
    const g = new Map<string, number[]>();
    for (const p of d.pontos as Ponto[]) {
      (g.get(p.tamanho) || g.set(p.tamanho, []).get(p.tamanho)!).push(p.delta);
    }
    return [...g.entries()].map(([k, vs]) => ({ k, vs, md: vs.reduce((a, b) => a + b, 0) / vs.length }));
  });

  // SVG: 3 grupos por tamanho; faixa de ruido em volta do 0
  const W = 680, H = 260, L = 60, R = 610, T = 30, B = 200;
  const alvos = $derived.by(() => {
    if (!d?.pontos?.length) return [];
    const ds = (d.pontos as Ponto[]).map(p => p.delta);
    const lo = Math.min(...ds, -0.02), hi = Math.max(...ds, 0.02);
    const pad = (hi - lo) * 0.15;
    return { lo: lo - pad, hi: hi + pad };
  });
  const X = (i: number) => L + (R - L) * (i / Math.max(1, grupos.length - 1));
  const Y = (v: number) => B - (B - T) * (v - alvos.lo) / (alvos.hi - alvos.lo || 1);
  const n = (v: number) => (v < 0 ? '−' : '+') + Math.abs(v).toFixed(4).replace('.', ',');
</script>

<svelte:head><title>Curva do 3×3 · Lab</title></svelte:head>

<div class="page">
  <h1>Curva do 3×3</h1>
  {#if d?.pontos?.length}
    <p class="sub">delta val (batch1 − batch8) por tamanho · faixa = piso de ruído <b>{String(d.piso_ruido).replace('.', ',')}</b> nat</p>
    <svg viewBox="0 0 {W} {H}" width="100%" style="max-width:760px;background:#0d1117;border:1px solid #30363d;border-radius:10px">
      <rect x={L} y={Y(d.piso_ruido)} width={R - L} height={Math.max(2, Y(-d.piso_ruido) - Y(d.piso_ruido))} fill="#1f6feb" opacity="0.18" />
      <line x1={L} y1={Y(0)} x2={R} y2={Y(0)} stroke="#8b949e" stroke-dasharray="4" />
      {#each grupos as g, i}
        <line x1={X(i)} y1={T} x2={X(i)} y2={B} stroke="#21262d" />
        {@const ys = g.vs.map((v: number) => Y(v))}
        <polyline points={ys.map((y: number, j: number) => `${X(i) + (j - (g.vs.length - 1) / 2) * 14},${y}`).join(' ')} fill="none" stroke="#58a6ff" stroke-width="2" />
        {#each g.vs as v, j}
          <circle cx={X(i) + (j - (g.vs.length - 1) / 2) * 14} cy={Y(v)} r="5" fill={v < 0 ? '#3fb950' : '#f85149'} />
          <text x={X(i) + (j - (g.vs.length - 1) / 2) * 14} y={Y(v) + 20} fill="#8b949e" font-size="11" text-anchor="middle">{n(v)}</text>
        {/each}
        <text x={X(i)} y={B + 20} fill="#e6edf3" font-size="13" text-anchor="middle">{g.k} ({g.vs.length}{g.vs.length > 1 ? ' sementes' : ' semente'})</text>
      {/each}
      <text x={L} y={H - 12} fill="#8b949e" font-size="11">{d.leitura}</text>
    </svg>
    <p class="ts">gate promocional val ≤ {String(d.gate_promocional?.val).replace('.', ',')} e acc ≥ {String(d.gate_promocional?.acc).replace('.', ',')} — {d.gate_promocional?.cruzado ? 'cruzado' : 'não cruzado por nenhum braço'} · fonte: lab-facts.json ({String(d.ts || '').slice(0, 16)})</p>
  {:else}
    <p class="sub">carregando…</p>
  {/if}
</div>

<style>
  .page { padding: 18px; max-width: 1100px; margin: 0 auto; font-family: system-ui, sans-serif; }
  h1 { font-size: 20px; margin: 0 0 4px; color: var(--v2-text, #e6edf3); }
  .sub { font-size: 12px; color: var(--v2-muted, #8b949e); margin: 0 0 14px; }
  .ts { font-size: 10px; color: var(--v2-muted, #8b949e); margin-top: 12px; }
</style>