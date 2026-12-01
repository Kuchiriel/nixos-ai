<script lang="ts">
  import { onMount } from 'svelte';

  let { data } = $props();
  let erro = $state<string | null>(data.erro);
  let detalhe = $state<any>(null);

  function irPara3D() {
    const alvo = document.getElementById('lab3d');
    if (!alvo) return;
    const container = document.querySelector('main.content');
    if (!container) return;
    const y = container.scrollTop + alvo.getBoundingClientRect().top - 260;
    container.scrollTo({ top: Math.max(0, y), behavior: 'smooth' });
  }

  async function executar(src: string, transform?: (s: string) => string) {
    const r = await fetch(src, { cache: 'no-store' });
    if (!r.ok) throw new Error(`${src}: HTTP ${r.status}`);
    let texto = await r.text();
    if (transform) texto = transform(texto);
    const script = document.createElement('script');
    script.textContent = texto;
    document.body.appendChild(script);
    script.remove();
  }

  onMount(() => {
    let cancelado = false;
    (window as any).LAB_SVELTE_ARCH = true;
    (window as any).machDetail = (part: string, stage: any) => {
      detalhe = { peca: part, etapa: stage, definicao: (window as any).MACH_PARTS?.[part] || null };
    };
    async function iniciar() {
      await executar('/lab-legacy/mach-arch.generated.js');
      await executar('/lab-legacy/mach-arch.js');
      await executar('/lab-legacy/three-inline.js');
      await executar('/lab-legacy/mach-stages.generated.js', s => s.replace('const MACH_STAGES=', 'var MACH_STAGES='));
      await executar('/lab-legacy/machine3d-data.js', s => s.replace('const MACH_PARTS=', 'var MACH_PARTS='));
      if (!cancelado) await executar('/lab-legacy/machine3d.js');
    }
    iniciar().catch(e => { if (!cancelado) erro = e instanceof Error ? e.message : String(e); });
    return () => { cancelado = true; delete (window as any).LAB_SVELTE_ARCH; };
  });
</script>

<svelte:head><title>Arquitetura completa — 2D/3D</title></svelte:head>

<div class="wrap">
  <div class="topo">
    <div>
      <h1>arquitetura completa <span>2D + 3D · sem iframe</span></h1>
      <p>{data.arch?.titulo || 'ScaleLM'} · gerado {data.arch?.ts || '—'} · mesma fonte do lab legado</p>
    </div>
    <nav><a href="/lab">lab agora</a><a href="/hub">mission control</a><a href="/agents">agents</a></nav>
  </div>

  {#if erro}<div class="aviso">JS/WebGL: {erro}. O painel 2D pré-renderizado continua disponível.</div>{/if}

  <section class="card" aria-label="Arquitetura 2D">
    <div id="machArch">{@html data.archSsr}</div>
  </section>

  <section class="card" id="lab3d">
    <div class="lab3d-head">
      <h2>Máquina 3D — arraste, aproxime e toque numa peça</h2>
      <button id="archVer3d" class="ver3d" type="button" onclick={irPara3D}>ver em 3D ↓</button>
    </div>
    <p class="sub">A mesma cena e as correções do lab completo, agora dentro do SvelteKit. Sem WebGL, o 2D acima continua íntegro.</p>
    <div class="controle">
      <input id="lab3dStage" type="range" min="0" max="7" value="7" step="1" aria-label="Etapa do modelo 3D" />
      <strong id="lab3dStageLabel"></strong>
    </div>
    <div id="lab3dCanvas"><span class="sub">carregando cena 3D…</span></div>
    <p class="sub">Blocos translúcidos = invólucro; peças internas = LayerNorm, atenção (8 cabeças), FFN (4d) e somas residuais. A fita laranja é o laço ι=0..3; as bandas cinza são a memória KV. Geometria esquemática; números vêm dos checkpoints.</p>
  </section>

  {#if detalhe}
    <section class="card detalhe">
      <button onclick={() => detalhe = null}>fechar</button>
      <h2>Detalhe da peça: {detalhe.peca}</h2>
      <pre>{JSON.stringify(detalhe, null, 2)}</pre>
    </section>
  {/if}
</div>

<style>
  .wrap { max-width:1120px; margin:0 auto; padding:4px; }
  .topo { display:flex; justify-content:space-between; gap:12px; flex-wrap:wrap; margin-bottom:12px; }
  h1 { font-size:18px; margin:0 0 4px; } h1 span { color:#8b98ab; font-size:11px; margin-left:8px; }
  h2 { font-size:15px; margin:0 0 8px; } p { margin:0; color:#9aa8ba; font-size:11px; }
  nav { display:flex; gap:12px; align-items:center; flex-wrap:wrap; } nav a { color:#5cb3ff; font-size:11px; }
  .card { background:#0d1117; border:1px solid #30363d; border-radius:14px; padding:14px; margin-top:12px; overflow:hidden; }
  .sub { color:#8b949e; font-size:11px; line-height:1.5; }
  .lab3d-head { display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap; }
  .ver3d { position:relative; top:-46px; background:#1b2230; color:#5cb3ff; border:1px solid #30363d; border-radius:8px; padding:6px 11px; font-size:11px; cursor:pointer; }
  .controle { display:flex; gap:10px; align-items:center; margin:12px 0; }
  .controle input { flex:1; min-width:180px; }
  #lab3dCanvas { height:430px; max-width:100%; overflow:hidden; background:#0d1117; border:1px solid #30363d; border-radius:8px; margin-bottom:10px; }
  #lab3dCanvas :global(canvas) { max-width:100%; display:block; }
  .aviso { background:#2b2111; color:#f0c36d; border:1px solid #6b531c; padding:9px; border-radius:10px; font-size:11px; }
  .detalhe { position:relative; } .detalhe button { float:right; background:#1b2230; color:#e6edf3; border:1px solid #30363d; border-radius:7px; padding:5px 9px; }
  pre { white-space:pre-wrap; overflow-wrap:anywhere; color:#c6d0dd; font-size:11px; }
  :global(#machArch svg) { max-width:100%; height:auto; }
  @media (max-width:640px) { .card { padding:10px; } #lab3dCanvas { height:360px; } }
</style>
