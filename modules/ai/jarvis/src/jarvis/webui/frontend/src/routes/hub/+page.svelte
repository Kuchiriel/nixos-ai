<script lang="ts">
  import { onMount } from 'svelte';
  let { data } = $props();
  let agents = $state<any>(data.agents);
  let mission = $state<any>(data.mission);
  let lab = $state<any>(data.lab);

  onMount(() => {
    let vivo = true;
    async function puxar() {
      try {
        const [a, m, l] = await Promise.all([
          fetch('/api/hub/agents', { cache: 'no-store' }).then(r => r.json()),
          fetch('/api/hub/mission', { cache: 'no-store' }).then(r => r.json()),
          fetch('/api/lab/pontos', { cache: 'no-store' }).then(r => r.json()),
        ]);
        if (!vivo) return;
        if (!a.error) agents = a;
        if (!m.error) mission = m;
        if (!l.error) lab = l;
      } catch { /* mantém último dado válido */ }
    }
    const timer = setInterval(puxar, 10000);
    return () => { vivo = false; clearInterval(timer); };
  });

  const run = $derived(lab?.agora ? lab.runs?.[lab.agora] : null);
  const ultimo = $derived(run?.pontos?.slice(-1)[0]);
  const chief = $derived(mission?.chief || {});
</script>

<svelte:head><title>Mission Control — JARVIS</title></svelte:head>

<div class="wrap">
  <header>
    <div><h1>mission control</h1><p>SvelteKit nativo · fontes reais · atualização 10 s · sem 8091 e sem iframe</p></div>
    <nav><a href="/agents">agents hub</a><a href="/lab">lab agora</a><a href="/lab-arquitetura">arquitetura 2D/3D</a></nav>
  </header>

  <div class="grid">
    <a class="card destaque" href="/lab">
      <span class="rotulo">LAB · RODADA ATUAL</span>
      <strong>{lab?.agora || '—'}</strong>
      <b>{ultimo ? 'passo ' + ultimo.step.toLocaleString('pt-BR') : 'sem ponto'}</b>
      <span>{ultimo ? `val ${ultimo.val} · acc ${ultimo.acc}` : 'aguardando log'}</span>
      <small>{lab?.vivos?.length ? 'vivo: ' + lab.vivos.join(', ') : 'sem run vivo'}</small>
    </a>
    <a class="card" href="/agents">
      <span class="rotulo">FROTA</span>
      <strong>{mission?.counts?.total || agents?.agents?.length || 0} agentes</strong>
      <b>{mission?.counts?.busy || 0} busy · {mission?.counts?.idle || 0} idle</b>
      <span>{mission?.counts?.ghost || 0} ghost · {mission?.counts?.unclaimed || 0} sem dono</span>
      <small>OpenCode {mission?.servers?.opencode ? 'ONLINE' : 'OFFLINE'}</small>
    </a>
    <a class="card" href="/lab-arquitetura">
      <span class="rotulo">ARQUITETURA</span>
      <strong>ScaleLM · 2D + 3D</strong>
      <b>sem iframe</b>
      <span>fluxo treino/inferência, tensores, gate, máquina 3D e drilldown</span>
      <small>dados gerados dos JSONs/logs medidos</small>
    </a>
    <a class="card" href="/activity">
      <span class="rotulo">OPERAÇÃO</span>
      <strong>{mission?.failures?.length || 0} falhas recentes</strong>
      <b>{mission?.stale?.length || 0} agentes stale</b>
      <span>{chief.open_tasks || 0} tasks abertas</span>
      <small>eventos, serviços e histórico</small>
    </a>
  </div>

  <section class="painel">
    <div><span class="rotulo">PRÓXIMA AÇÃO SUGERIDA</span><h2>{chief.suggested_action || 'monitorar fontes reais'}</h2></div>
    <div class="acoes">{#each chief.next_actions || [] as acao}<p>{acao}</p>{:else}<p>nenhuma ação pendente registrada.</p>{/each}</div>
  </section>

  <section class="painel">
    <span class="rotulo">ATALHOS DO MISSION CONTROL</span>
    <div class="links">
      <a href="/agents">frota e modelos</a><a href="/lab">curva em tempo real</a><a href="/lab-arquitetura">arquitetura completa</a>
      <a href="/tasks">tasks</a><a href="/services">serviços</a><a href="/memory">memória/RAG</a><a href="/nightwatch">nightwatch</a><a href="/system">sistema</a><a href="/lab/completo">lab legado</a><a href="/legacy/agent-hub">hub legado</a>
    </div>
  </section>
</div>

<style>
  .wrap { max-width:1200px; margin:0 auto; padding:4px; }
  header { display:flex; justify-content:space-between; gap:12px; flex-wrap:wrap; margin-bottom:14px; }
  h1 { font-size:22px; margin:0 0 4px; } header p { color:#8b98ab; font-size:11px; margin:0; }
  nav { display:flex; gap:12px; align-items:center; flex-wrap:wrap; } nav a { color:#5cb3ff; font-size:11px; }
  .grid { display:grid; grid-template-columns:repeat(2,1fr); gap:10px; }
  .card { display:flex; flex-direction:column; gap:6px; min-height:150px; background:#141922; border:1px solid #232c3b; border-radius:14px; padding:15px; color:#e6edf3; text-decoration:none; }
  .card:hover { border-color:#5cb3ff; } .card.destaque { border-color:#285b88; }
  .rotulo { color:#8b98ab; font-size:10px; font-weight:700; letter-spacing:1px; }
  .card strong { color:#5cb3ff; font-size:13px; overflow-wrap:anywhere; } .card b { font-size:20px; } .card span { color:#c6d0dd; font-size:12px; } .card small { color:#8b98ab; font-size:10px; margin-top:auto; }
  .painel { background:#0d1117; border:1px solid #30363d; border-radius:14px; padding:14px; margin-top:12px; }
  .painel h2 { font-size:15px; margin:6px 0 12px; } .painel p { color:#b8c4d1; font-size:11px; margin:5px 0; }
  .links { display:flex; gap:8px; flex-wrap:wrap; margin-top:10px; } .links a { color:#5cb3ff; background:#161b22; border:1px solid #30363d; border-radius:9px; padding:8px 10px; font-size:11px; text-decoration:none; }
  @media (max-width:700px) { .grid { grid-template-columns:1fr; } .card { min-height:130px; } }
</style>
