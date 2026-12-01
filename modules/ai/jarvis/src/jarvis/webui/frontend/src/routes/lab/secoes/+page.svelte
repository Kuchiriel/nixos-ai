<script lang="ts">
  let { data } = $props();
  const secoes = data.secoes || [];
  const anchors: Record<string, string> = {
    'Agora': 'labAgora', 'Como o modelo nasceu': 'cenaNascer', 'A rodada nascendo': 'cenaRodada',
    'O modelo vivo': 'cenaVivo', 'A máquina': 'maquina', 'Máquina 3D': 'lab3d',
    'Comparar A/B': 'machAB', 'Histórico de frentes': 'machTimeline', 'Curva do 3×3': 'labCurva', 'Lacunas': 'labGaps',
  };
</script>

<svelte:head><title>Lab — seções e atalhos</title></svelte:head>

<div class="wrap">
  <h1>lab completo — seções</h1>
  <p>O arquivo original continua preservado; os atalhos principais também têm views nativas e leves.</p>
  <nav><a href="/lab">lab agora</a><a href="/lab-arquitetura">arquitetura 2D/3D</a><a href="/lab/completo">lab legado completo</a></nav>
  <div class="atalhos"><a href="/lab/painel">painel · dados</a><a href="/lab/curva">curva · dados</a><a href="/lab/lacunas">lacunas · dados</a><a href="/lab-veredictos">veredictos A/B</a></div>
  <div class="lista">
    {#each secoes as s}
      <a class="item" href={'/lab/completo' + (anchors[s.nome] ? '#' + anchors[s.nome] : '')}>
        <strong>{s.nome}</strong><span>{s.oque}</span>
      </a>
    {/each}
  </div>
</div>

<style>
  .wrap { max-width:800px; margin:0 auto; padding:4px; } h1 { font-size:18px; margin:0 0 4px; } p { color:#8b98ab; font-size:11px; }
  nav,.atalhos { display:flex; gap:8px; flex-wrap:wrap; margin:10px 0; } nav a,.atalhos a { color:#5cb3ff; font-size:11px; }
  .atalhos a { background:#1b2230; border:1px solid #30363d; border-radius:8px; padding:7px 9px; text-decoration:none; }
  .lista { display:grid; grid-template-columns:repeat(2,1fr); gap:8px; margin-top:12px; }
  .item { display:flex; flex-direction:column; gap:4px; background:#141922; border:1px solid #232c3b; border-radius:11px; padding:11px; color:#e6edf3; text-decoration:none; }
  .item strong { font-size:12px; } .item span { color:#8b98ab; font-size:10px; line-height:1.45; }
  @media (max-width:640px) { .lista { grid-template-columns:1fr; } }
</style>
