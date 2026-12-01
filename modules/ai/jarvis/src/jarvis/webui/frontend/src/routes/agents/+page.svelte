<script lang="ts">
  import { onMount } from 'svelte';

  let { data } = $props();
  let agents = $state<any[]>(data.agents?.agents || []);
  let servers = $state<any>(data.agents?.servers || {});
  let mission = $state<any>(data.mission || {});
  let erro = $state<string | null>(data.erro);
  let consulta = $state('');
  let filtro = $state('todos');
  let limite = $state(30);

  onMount(() => {
    let vivo = true;
    async function puxar() {
      try {
        const [a, m] = await Promise.all([
          fetch('/api/hub/agents?t=' + Date.now(), { cache: 'no-store' }).then(r => r.json()),
          fetch('/api/hub/mission?t=' + Date.now(), { cache: 'no-store' }).then(r => r.json()),
        ]);
        if (!vivo || a.error) return;
        agents = a.agents || []; servers = a.servers || {}; mission = m || {}; erro = null;
      } catch (e) { if (vivo) erro = e instanceof Error ? e.message : String(e); }
    }
    const timer = setInterval(puxar, 15000);
    return () => { vivo = false; clearInterval(timer); };
  });

  const contagem = $derived({
    busy: agents.filter(a => a.status === 'busy').length,
    idle: agents.filter(a => a.status === 'idle').length,
    ghost: agents.filter(a => a.status === 'ghost').length,
  });
  const filtrados = $derived(agents.filter(a => {
    if (filtro !== 'todos' && a.status !== filtro) return false;
    const q = consulta.trim().toLowerCase();
    return !q || JSON.stringify([a.name, a.codename, a.lane, a.model, a.context]).toLowerCase().includes(q);
  }));
  const visiveis = $derived(filtrados.slice(0, limite));
  function dataUtc(ms: number | null) { return ms ? new Date(ms).toISOString().replace('T', ' ').slice(0, 16) + 'Z' : '—'; }
</script>

<svelte:head><title>Agents Hub — frota ao vivo</title></svelte:head>

<div class="wrap">
  <div class="topo">
    <div><h1>agents hub <span>nativo no SvelteKit</span></h1><p>OpenCode: {servers.opencode ? 'ONLINE' : 'OFFLINE'} · atualização 15 s · sem iframe</p></div>
    <nav><a href="/hub">mission control</a><a href="/lab">lab agora</a><a href="/lab-arquitetura">arquitetura</a></nav>
  </div>

  {#if erro}<div class="aviso">{erro}</div>{/if}
  <div class="resumo">
    <a href="/agents" class="metric"><b>{agents.length}</b><span>agentes</span></a>
    <button class="metric" class:on={filtro === 'busy'} onclick={() => filtro = filtro === 'busy' ? 'todos' : 'busy'}><b>{contagem.busy}</b><span>busy</span></button>
    <button class="metric" class:on={filtro === 'idle'} onclick={() => filtro = filtro === 'idle' ? 'todos' : 'idle'}><b>{contagem.idle}</b><span>idle</span></button>
    <button class="metric" class:on={filtro === 'ghost'} onclick={() => filtro = filtro === 'ghost' ? 'todos' : 'ghost'}><b>{contagem.ghost}</b><span>ghost</span></button>
    <div class="metric"><b>{mission.failures?.length || 0}</b><span>falhas</span></div>
  </div>

  <div class="filtros">
    <input bind:value={consulta} placeholder="filtrar nome, lane, modelo, contexto…" aria-label="Filtrar agentes" />
    <button onclick={() => { filtro = 'todos'; consulta = ''; }}>limpar</button>
  </div>

  <div class="lista">
    {#each visiveis as a}
      <article class="agente">
        <div class="linha"><strong>{a.codename || a.name}</strong><span class={'status ' + a.status}>{a.status}</span></div>
        <div class="nome">{a.name} · {a.lane || 'sem lane'}</div>
        <div class="modelo">{a.model || 'modelo não informado'}</div>
        {#if a.context}<p>{a.context}</p>{/if}
        <footer><span>{a.session || 'sem sessão'}</span><time>{dataUtc(a.updated)}</time></footer>
      </article>
    {:else}
      <div class="vazio">nenhum agente corresponde ao filtro.</div>
    {/each}
  </div>
  {#if filtrados.length > visiveis.length}<button class="mais" onclick={() => limite += 50}>mostrar mais ({filtrados.length - visiveis.length})</button>{/if}

  {#if mission.failures?.length}
    <section class="falhas"><h2>Últimas falhas medidas</h2>{#each mission.failures.slice(0, 5) as f}<p>{f.text}</p>{/each}</section>
  {/if}
</div>

<style>
  .wrap { max-width:1200px; margin:0 auto; padding:4px; }
  .topo { display:flex; justify-content:space-between; gap:12px; flex-wrap:wrap; margin-bottom:12px; }
  h1 { font-size:18px; margin:0 0 4px; } h1 span { color:#8b98ab; font-size:11px; margin-left:8px; }
  p { color:#9aa8ba; font-size:11px; margin:4px 0; } nav { display:flex; gap:12px; align-items:center; } nav a { color:#5cb3ff; font-size:11px; }
  .resumo { display:grid; grid-template-columns:repeat(5,1fr); gap:8px; }
  .metric { display:flex; flex-direction:column; align-items:flex-start; background:#141922; color:#e6edf3; border:1px solid #232c3b; border-radius:12px; padding:10px; text-decoration:none; }
  .metric b { font-size:20px; } .metric span { color:#8b98ab; font-size:10px; } .metric.on { border-color:#5cb3ff; }
  .filtros { display:flex; gap:8px; margin:12px 0; } .filtros input { flex:1; min-width:180px; background:#141922; border:1px solid #30363d; border-radius:9px; color:#e6edf3; padding:9px; }
  button { cursor:pointer; } .filtros button, .mais { background:#1b2230; color:#5cb3ff; border:1px solid #30363d; border-radius:9px; padding:8px 12px; }
  .lista { display:grid; grid-template-columns:repeat(auto-fill,minmax(280px,1fr)); gap:9px; }
  .agente { background:#141922; border:1px solid #232c3b; border-radius:12px; padding:11px; min-width:0; }
  .linha { display:flex; justify-content:space-between; gap:8px; } .linha strong { color:#e6edf3; }
  .status { border-radius:10px; padding:1px 7px; font-size:10px; } .status.busy { background:#123c28; color:#3fb950; } .status.idle { background:#1b2b41; color:#79c0ff; } .status.ghost { background:#3d2525; color:#f85149; }
  .nome,.modelo { color:#9aa8ba; font-size:11px; margin-top:4px; overflow-wrap:anywhere; } .modelo { color:#5cb3ff; }
  .agente p { max-height:54px; overflow:auto; line-height:1.45; }
  footer { display:flex; flex-direction:column; gap:3px; color:#6f7d90; font-size:9px; margin-top:8px; overflow-wrap:anywhere; }
  .aviso,.vazio { background:#2b2111; color:#f0c36d; padding:9px; border-radius:9px; margin-bottom:10px; }
  .mais { width:100%; margin-top:10px; } .falhas { margin-top:16px; border-top:1px solid #30363d; padding-top:10px; } .falhas h2 { font-size:14px; }
  @media (max-width:640px) { .resumo { grid-template-columns:repeat(3,1fr); } .lista { grid-template-columns:1fr; } }
</style>
