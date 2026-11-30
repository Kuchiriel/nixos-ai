/* LAB_LIVE_BEGIN — painel ao vivo, geração legível, tags e fast-polling.
   Fonte: tools/lab-timeline/lab-live.js (injetado por scripts/lab-view-sync.py). */
(function () {
  const css = document.createElement('style');
  css.textContent = `
    #labLive{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px;margin:14px 0}
    #labLive .job{background:#0d1117;border:1px solid #30363d;border-radius:10px;padding:11px 12px;min-width:0}
    #labLive .job b{display:block;font:600 12px ui-monospace,monospace;color:#79c0ff;overflow-wrap:anywhere}
    #labLive .st{font:11px ui-monospace,monospace;color:#8b949e;overflow-wrap:anywhere}
    #labLive .ok{color:#3fb950}.run{color:#d29922}.wait{color:#8b949e}
    #labLive .bar{height:4px;background:#21262d;border-radius:4px;margin-top:7px;overflow:hidden}
    #labLive .bar i{display:block;height:100%;background:#238636}
    #prompt,#out{width:100%;max-width:100%;box-sizing:border-box;overflow-wrap:anywhere}
    #out{white-space:pre-wrap;max-height:240px;overflow:auto;background:#0d1117;padding:12px;border-radius:8px;border:1px solid #30363d}
    #genTags{display:flex;gap:6px;flex-wrap:wrap;margin-top:8px}
    #genTags button{font-size:12px;padding:4px 9px}
    /* Mobile: empilha o par A/B, botoes grandes, zero rolagem horizontal. */
    html,body{max-width:100%;overflow-x:hidden}
    #labSamples,#labLive,#labSampleGrid{max-width:100%;box-sizing:border-box}
    #labSampleGrid>div{min-width:0;overflow-wrap:anywhere}
    #labSampleGrid button{min-height:40px;min-width:44px;font-size:13px}
    @media (max-width:640px){
      #labSampleGrid{grid-template-columns:1fr !important}
      #labSampleGrid>div>div[style*="display:flex"]{flex-direction:column !important}
      #labLive{grid-template-columns:1fr !important}
      #labProgress,#labConcordance{overflow-wrap:anywhere;white-space:normal}
    }
  `;
  document.head.appendChild(css);

  function renderLive() {
    const L = window.LAB_LIVE || {};
    const host = document.getElementById('labLiveHost');
    if (!host) return;
    const jobs = (L.jobs || []).map(j => {
      const k = (j.kaggle || '');
      const state = j.done ? '<span class="ok">concluído</span>'
        : k.includes('RUNNING') ? '<span class="run">Kaggle RUNNING</span>'
        : k.includes('QUEUED') ? '<span class="wait">Kaggle QUEUED</span>'
        : j.kaggle === '' ? '<span class="run">local / fila</span>'
        : '<span class="wait">—</span>';
      const pct = j.done ? 100 : (k.includes('RUNNING') ? 55 : k.includes('QUEUED') ? 12 : 35);
      return `<div class="job"><b>${j.id}</b><div class="st">${state}</div>` +
        `<div class="st">${(j.kaggle || '').replace(/^.*status /, '').slice(0, 70)}</div>` +
        `<div class="bar"><i style="width:${pct}%"></i></div></div>`;
    }).join('');
    const local = L.local || {};
    const extra = `<div class="job"><b>poller / relógio</b><div class="st">${L.ts || 'sem heartbeat'}</div>` +
      `<div class="st">F166 ${local.f166 ? 'medido' : '—'} · F167 ${(local.f167 || {}).step || (local.f167 || {}).seed || '—'} · F168 ${(local.f168 || {}).corpus || (local.f168 || {}).seed || '—'}</div>` +
      `<div class="st">fast-poll 3s · sem reload</div></div>`;
    host.innerHTML = jobs + extra;
  }
  renderLive();

  // Steps/loss em tempo real pelo mesmo SSE.
  const strip = document.createElement('div');
  strip.id = 'labProgress';
  strip.style.cssText = 'font:12px ui-monospace,monospace;color:#d29922;' +
    'background:#0d1117;border:1px solid #30363d;border-radius:8px;padding:8px 12px;margin:6px 0';
  strip.textContent = 'steps: aguardando evento de progresso…';
  document.body.insertBefore(strip, document.body.firstChild);

  const concStrip = document.createElement('div');
  concStrip.id = 'labConcordance';
  concStrip.style.cssText = 'font:12px ui-monospace,monospace;color:#79c0ff;' +
    'background:#0d1117;border:1px solid #30363d;border-radius:8px;padding:8px 12px;margin:6px 0';
  concStrip.textContent = 'concordância humana: aguardando tags exportadas…';
  document.body.insertBefore(concStrip, document.body.firstChild);

  const G = window.LAB_GATES || {};
  if (Object.keys(G).length) {
    const gs = document.createElement('div');
    gs.id = 'labGateStatus';
    gs.style.cssText = 'font:11px ui-monospace,monospace;color:#8b949e;' +
      'background:#0d1117;border:1px solid #30363d;border-radius:8px;padding:8px 12px;margin:6px 0';
    const cnt = (G.gates || []).reduce((a, g) => { a[g.status] = (a[g.status] || 0) + 1; return a; }, {});
    gs.textContent = 'gates (lab-facts): ' + JSON.stringify(cnt)
      + ' · F190: ' + ((G.f190 || {}).status || 'sem dado')
      + ' · arquivadas: ' + (G.arquivadas || []).length
      + ' · fonte: JSONs medidos';
    document.body.insertBefore(gs, document.body.firstChild);
  }

  // Fast-polling: busca o proprio /lab com cache-buster e troca SOMENTE os
  // dados do painel — sem location.reload(), sem perder câmera/scroll/tags.
  async function pollLive() {
    try {
      const r = await fetch(location.pathname + '?live=' + Date.now(), { cache: 'no-store' });
      const t = await r.text();
      const m = t.match(/window\.LAB_LIVE=(\{[\s\S]*?\});\n/);
      if (m) { window.LAB_LIVE = JSON.parse(m[1]); renderLive(); }
    } catch (e) { /* silencioso: proximo tick tenta de novo */ }
  }
  // SSE real quando o hub oferece /lab/stream; senao mantem o fast-poll 3s.
  let usingSSE = false;
  try {
    if (typeof EventSource !== 'undefined') {
      const es = new EventSource('/lab/stream');
      es.addEventListener('live', e => {
        try { window.LAB_LIVE = JSON.parse(e.data); renderLive(); } catch (err) {}
      });
      es.addEventListener('progress', e => {
        try {
          const p = JSON.parse(e.data);
          let idade = '';
          if (typeof p.file_age_s === 'number') {
            const h = Math.floor(p.file_age_s / 3600);
            const m = Math.round((p.file_age_s % 3600) / 60);
            idade = h > 0 ? ` (dado de ${h}h${m}min atrás — antigo)` : ` (dado de ${m}min atrás)`;
          }
          strip.textContent = `treino ${p.run} · step ${p.step}/${p.steps} · loss ${p.loss}${idade}`;
        } catch (err) {}
      });
      es.addEventListener('tags', e => {
        try {
          const t = JSON.parse(e.data);
          Object.keys(t).forEach(id => {
            const el = grid.querySelector('span[data-tag="' + id + '"]');
            if (el) el.textContent = t[id];
          });
          if (!document.getElementById('labTagCount')) {
            const c = document.createElement('div');
            c.id = 'labTagCount';
            c.style.cssText = 'font:11px ui-monospace,monospace;color:#3fb950';
            box.appendChild(c);
          }
          document.getElementById('labTagCount').textContent =
            Object.keys(t).length + '/30 tags do dono importadas';
        } catch (err) {}
      });
      es.addEventListener('concordance', e => {
        try {
          const c = JSON.parse(e.data);
          concStrip.textContent = `concordância humana: ${c.n_tags}/30 tags · `
            + `${(c.concordancia === null ? 'não medida' : c.concordancia)} · gate ${c.gate}`;
        } catch (err) {}
      });
      es.onerror = () => { es.close(); usingSSE = false; };
      usingSSE = true;
    }
  } catch (err) { usingSSE = false; }
  setInterval(() => { if (!usingSSE) pollLive(); }, 3000);

  const out = document.getElementById('out');
  if (out) {
    const tags = document.createElement('div');
    tags.id = 'genTags';
    const saved = JSON.parse(localStorage.getItem('lab-gen-tags') || '[]');
    const paint = () => {
      tags.innerHTML = saved.slice(-5).map(t => `<span>${t}</span>`).join('');
    };
    ['boa', 'ruim', 'neutra', 'repetitiva', 'criativa'].forEach(label => {
      const b = document.createElement('button');
      b.textContent = label;
      b.onclick = () => {
        saved.push(new Date().toISOString().slice(11, 16) + ' ' + label + ' :: ' + out.textContent.slice(0, 60));
        localStorage.setItem('lab-gen-tags', JSON.stringify(saved.slice(-50)));
        paint();
      };
      tags.appendChild(b);
    });
    out.parentNode.insertBefore(tags, out.nextSibling);
    paint();
  }

  const S = window.LAB_SAMPLES || [];
  if (S.length && !document.getElementById('labSamples')) {
    const box = document.createElement('div');
    box.id = 'labSamples';
    box.innerHTML = '<b style="color:#79c0ff;font:600 13px ui-monospace,monospace">' +
      'Galeria · ' + S.length + ' textos reais (F52) · tags ficam neste navegador</b>' +
      '<div style="font:11px ui-monospace,monospace;color:#8b949e">' +
      (window.LAB_GALLERY_NOTE || 'amostras de mini-modelo — texto pode ser repetitivo') + '</div>' +
      '<div id="labSampleGrid" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:8px;margin-top:8px"></div>';
    document.body.insertBefore(box, document.body.firstChild);
    const grid = document.getElementById('labSampleGrid');
    const tags = Object.assign({},
      JSON.parse(localStorage.getItem('lab-sample-tags') || '{}'),
      window.LAB_HUMAN_TAGS || {});
    const reveal = {};
    (window.LAB_REVEAL || []).forEach(r => { reveal[r.pair] = r; });
    const esc = t => String(t).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
    const M = window.LAB_METRICS || {};
    const metric = k => M[k] ? `val=${M[k].val_loss} acc=${M[k].acc} ece=${M[k].ece}` : 'métrica não medida';
    const pairs = {};
    S.forEach(s => { (pairs[s.pair] = pairs[s.pair] || {})[s.side] = s; });
    const side = s => s ? '<div style="flex:1;min-width:0">' +
      '<div style="font:10px ui-monospace,monospace;color:#8b949e">' +
      (reveal[s.pair] ? esc(s.side) + '=' + esc(reveal[s.pair][s.side]) : 'lado ' + esc(s.side)) + '</div>' +
      '<div style="white-space:pre-wrap;overflow-wrap:anywhere;max-height:110px;overflow:auto;font:12px ui-monospace,monospace">' + esc(s.text) + '</div>' +
      '<span data-tag="' + esc(s.id) + '" style="color:#3fb950;font:11px ui-monospace,monospace">' + esc(tags[s.id] || '') + '</span>' +
      '<div>' + ['boa','ruim','neutra','repetitiva','criativa'].map(l =>
        '<button data-tag-id="' + esc(s.id) + '" data-tag-label="' + l + '" ' +
        'style="font-size:10px;padding:2px 5px;margin:2px">' + l + '</button>').join('') + '</div></div>' : '';
    grid.innerHTML = '<div style="grid-column:1/-1;font:11px ui-monospace,monospace;color:#8b949e">' +
      'métricas F180 · A/FP32: ' + esc(metric('A_FP32')) + ' · B/ternário: ' + esc(metric('B_ternario')) + '</div>' +
      Object.keys(pairs).map(k => {
        const p = pairs[k];
        return '<div style="background:#0d1117;border:1px solid #30363d;border-radius:9px;padding:10px;min-width:0">' +
          '<div style="font:11px ui-monospace,monospace;color:#79c0ff">' + esc(k) + '</div>' +
          '<div style="display:flex;gap:10px">' + side(p.A) + side(p.B) + '</div></div>';
      }).join('');
    const exp = document.createElement('button');
    exp.textContent = 'copiar tags (exportar para o agente)';
    exp.style.cssText = 'font-size:11px;margin:6px 0';
    exp.onclick = () => {
      const t = JSON.parse(localStorage.getItem('lab-sample-tags') || '{}');
      navigator.clipboard.writeText(JSON.stringify(t, null, 2));
      exp.textContent = 'copiado — cole no prompt do agente';
    };
    box.appendChild(exp);
    grid.addEventListener('click', e => {
      const b = e.target.closest('button[data-tag-id]');
      if (!b) return;
      const salvo = JSON.parse(localStorage.getItem('lab-sample-tags') || '{}');
      salvo[b.dataset.tagId] = b.dataset.tagLabel;
      localStorage.setItem('lab-sample-tags', JSON.stringify(salvo));
      const lbl = grid.querySelector('span[data-tag="' + b.dataset.tagId + '"]');
      if (lbl) lbl.textContent = b.dataset.tagLabel;
    });
  }

  // Marcador neutro: gate F174 exige zero ocorrencias do texto antigo.
  document.querySelectorAll('p').forEach(p => {
    const t = p.textContent || '';
    if (t.includes('Inspiração de visualização') || t.includes('Frentes anteriores a F32')) p.remove();
  });
  document.querySelectorAll('details').forEach(d => {
    const s = d.querySelector('summary');
    if (s && /antiga/i.test(s.textContent || '')) d.remove();
  });
})();
/* LAB_LIVE_END */
