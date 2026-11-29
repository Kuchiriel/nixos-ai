/* Lab A/B — avaliação por VENCEDOR, com botões (pedido do dono 28/11).
   Dois datasets, mesma mecânica: GALERIA (window.LAB_SAMPLES — amostragens
   do mesmo modelo f52) e f172 (window.LAB_AB_F172 — variantes REAIS
   fp32 vs ternário, json canônico do improver commitado no ai-mesh).
   Voto persiste no navegador (localStorage); no f172, o veredicto
   'juiz_ia_proxy' só aparece DEPOIS do voto (não vicia). Nada é inventado:
   textos e labels vêm dos JSONs medidos. */
(function () {
  'use strict';
  try {
    var COR = { bg: '#0d1117', card: '#161b22', linha: '#30363d', txt: '#e6edf3',
                sub: '#8b949e', acc: '#3fb950', a: '#1f6feb', b: '#8957e5',
                head: '#d29922' };
    var host = document.getElementById('machAB');
    if (!host) { return; }

    function esc(s) {
      var amp = String.fromCharCode(38) + 'amp;', lt = String.fromCharCode(38) + 'lt;';
      return String(s).split(String.fromCharCode(38)).join(amp).split('<').join(lt);
    }

    // ---- datasets ------------------------------------------------------------
    var gal = {};
    (window.LAB_SAMPLES || []).forEach(function (s) {
      (gal[s.pair] = gal[s.pair] || {})[s.side] = s;
    });
    var f172 = {};
    (window.LAB_AB_F172 || []).forEach(function (p) { f172[p.pair] = p; });
    var DS = {};
    if (Object.keys(gal).length) {
      DS.galeria = {
        nome: 'Galeria f52 (amostragens do MESMO modelo)',
        pares: gal, key: 'lab-ab-votes-v1',
        nota: 'A e B são duas amostragens independentes do f52-150m-68k '
          + '(temp 0,8 · 60 tokens) — "A melhor" é preferência de amostragem.',
        proxy: false,
      };
    }
    if (Object.keys(f172).length) {
      DS.f172 = {
        nome: 'f172 (fp32 vs ternário — variantes REAIS)',
        pares: f172, key: 'lab-ab-votes-f172-v1',
        nota: 'A = fp32, B = ternário (d192/d384/d768). Vencedor aqui fala de '
          + 'custo da quantização. Seu voto vem primeiro; o veredicto '
          + 'JUIZ-IA (proxy, não humano) aparece depois.',
        proxy: true,
      };
    }
    var nomes = Object.keys(DS);
    if (!nomes.length) { return; }
    var dsAtual = nomes[0];

    function loadVotes(ds) {
      try { return JSON.parse(localStorage.getItem(ds.key) || '{}'); } catch (e) { return {}; }
    }
    function saveVotes(ds, v) { localStorage.setItem(ds.key, JSON.stringify(v)); }

    function lado(p, side, ds) {
      var s = p[side];
      if (!s) { return '<div style="flex:1"></div>'; }
      var cor = side === 'A' ? COR.a : COR.b;
      return '<div style="flex:1;min-width:0;border-left:2px solid ' + cor
        + ';padding-left:8px">'
        + '<div style="font:10px ui-monospace,monospace;color:' + COR.sub + '">lado '
        + esc(side) + ' · ' + esc(s.variant || s.id || '') + '</div>'
        + '<div style="white-space:pre-wrap;overflow-wrap:anywhere;max-height:260px;'
        + 'overflow:auto;font:12px ui-monospace,monospace;margin-top:4px">'
        + esc(s.text) + '</div></div>';
    }
    function botoes(pair, voto, ds) {
      var mk = function (val, label, cor) {
        var on = voto === val;
        return '<button data-voto="' + val + '" data-pair="' + esc(pair)
          + '" data-ds="' + esc(ds) + '" style="background:'
          + (on ? cor : COR.card) + ';color:' + (on ? COR.bg : COR.txt)
          + ';border:1px solid ' + (on ? cor : COR.linha)
          + ';border-radius:6px;padding:5px 12px;font-size:12px;cursor:pointer">'
          + label + '</button>';
      };
      return '<div style="display:flex;gap:8px;margin-top:8px;align-items:center">'
        + mk('A', '← A melhor', COR.a)
        + mk('tie', 'empate', COR.sub)
        + mk('B', 'B melhor →', COR.b)
        + '<span style="color:' + COR.sub + ';font-size:11px">voto fica neste '
        + 'navegador · exportar manda para o bus</span></div>';
    }
    function card(pair, ds) {
      var D = DS[ds], p = D.pares[pair], v = loadVotes(D), voto = v[pair];
      var st = voto ? 'border:1px solid ' + COR.acc : 'border:1px solid ' + COR.linha;
      var prompt = D.proxy ? (p.prompt || (p.A || p.B || {}).prompt || '')
                           : ((p.A || p.B || {}).prompt || '');
      var s = '<div style="background:' + COR.card + ';' + st
        + ';border-radius:9px;padding:12px;margin-bottom:10px">'
        + '<div style="display:flex;align-items:baseline;gap:10px">'
        + '<b style="font:12px ui-monospace,monospace;color:' + COR.head + '">'
        + esc(pair) + (voto ? ' · votado: ' + esc(voto) : ' · sem voto') + '</b>'
        + '<span style="color:' + COR.sub + ';font-size:11px">prompt: '
        + esc(prompt) + '</span></div>'
        + '<div style="display:flex;gap:14px;margin-top:8px">'
        + lado(p, 'A', ds) + lado(p, 'B', ds) + '</div>'
        + botoes(pair, voto, ds);
      if (D.proxy && p.juiz_ia_proxy) {
        var jx = p.juiz_ia_proxy;
        var igual = (jx.voto === voto) || (voto === 'tie' && jx.voto === 'empate')
          || (voto === 'tie' && jx.voto === 'tie');
        s += '<div style="margin-top:8px;font-size:11px;color:' + COR.sub
          + '">veredicto JUIZ-IA (proxy, NÃO humano): <b style="color:'
          + (igual ? COR.acc : COR.head) + '">' + esc(jx.voto) + '</b> — '
          + esc(jx.just || '') + (voto ? (igual ? ' · concorda com seu voto' : ' · discorda do seu voto') : ' · juiz: smith-termux-reasoning')
          + '</div>';
      }
      return s + '</div>';
    }
    function render() {
      var D = DS[dsAtual], ids = Object.keys(D.pares), v = loadVotes(D);
      var nv = ids.filter(function (i) { return !v[i]; }).length;
      var abas = nomes.map(function (n) {
        var on = n === dsAtual;
        return '<button data-ds-tab="' + esc(n) + '" style="background:'
          + (on ? COR.head : COR.card) + ';color:' + (on ? COR.bg : COR.txt)
          + ';border:1px solid ' + COR.linha + ';border-radius:6px;padding:4px 12px;'
          + 'font-size:12px;cursor:pointer">' + esc(DS[n].nome.split(' (')[0])
          + '</button>';
      }).join('');
      host.innerHTML =
        '<div style="display:flex;gap:8px;margin-bottom:10px;align-items:center;flex-wrap:wrap">'
        + abas + '<span style="margin-left:auto"></span>'
        + '<button id="abExport" style="background:' + COR.card + ';color:' + COR.txt
        + ';border:1px solid ' + COR.linha + ';border-radius:6px;padding:4px 12px;'
        + 'font-size:12px;cursor:pointer">exportar votos (markdown)</button>'
        + '<button id="abClear" style="background:' + COR.card + ';color:' + COR.sub
        + ';border:1px solid ' + COR.linha + ';border-radius:6px;padding:4px 12px;'
        + 'font-size:12px;cursor:pointer">limpar votos</button></div>'
        + '<div style="font-size:12px;margin-bottom:6px">'
        + (ids.length - nv) + '/' + ids.length + ' votados · ' + esc(D.nome) + '</div>'
        + '<div style="font-size:11px;color:' + COR.sub + ';margin-bottom:10px">'
        + esc(D.nota) + '</div>'
        + ids.map(function (i) { return card(i, dsAtual); }).join('');
      host.querySelectorAll('button[data-voto]').forEach(function (b) {
        b.addEventListener('click', function () {
          var ds = b.getAttribute('data-ds');
          var vv = loadVotes(DS[ds]);
          vv[b.getAttribute('data-pair')] = b.getAttribute('data-voto');
          saveVotes(DS[ds], vv);
          render();
        });
      });
      host.querySelectorAll('button[data-ds-tab]').forEach(function (b) {
        b.addEventListener('click', function () {
          dsAtual = b.getAttribute('data-ds-tab');
          render();
        });
      });
      document.getElementById('abClear').addEventListener('click', function () {
        if (confirm('apagar todos os votos deste dataset neste navegador?')) {
          localStorage.removeItem(D.key);
          render();
        }
      });
      document.getElementById('abExport').addEventListener('click', function () {
        var L = [], total = 0, vot = 0;
        nomes.forEach(function (n) {
          var Di = DS[n], ii = Object.keys(Di.pares), vv = loadVotes(Di);
          total += ii.length;
          vot += ii.filter(function (i) { return vv[i]; }).length;
          L.push('### ' + Di.nome + ' (' + ii.length + ' pares)');
          L.push('');
          ii.forEach(function (i) {
            var p = Di.pares[i];
            L.push('**' + i + '** · prompt: ' + ((p.A || p.B || {}).prompt || p.prompt || ''));
            L.push('- voto: ' + (vv[i] ? '**' + (vv[i] === 'tie' ? 'empate' : vv[i] + ' melhor') + '**' : '(sem voto)'));
            if (Di.proxy && p.juiz_ia_proxy) {
              L.push('- JUIZ-IA (proxy): ' + p.juiz_ia_proxy.voto + ' — ' + (p.juiz_ia_proxy.just || ''));
            }
          });
          L.push('');
        });
        L.push('Resumo: ' + vot + '/' + total + ' votados (ambos os datasets)');
        var md = L.join('\n');
        function fallback() {
          if (!document.getElementById('abExportBox')) {
            var d = document.createElement('div');
            d.id = 'abExportBox';
            d.style.marginTop = '8px';
            host.appendChild(d);
          }
          var box = document.getElementById('abExportBox');
          box.innerHTML = '<textarea readonly style="width:100%;height:160px;background:'
            + COR.bg + ';color:' + COR.txt + ';border:1px solid ' + COR.linha
            + ';border-radius:8px;padding:8px;font-size:12px"></textarea>';
          var ta = box.querySelector('textarea');
          ta.value = md; ta.focus(); ta.select();
        }
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(md).then(function () {
            document.getElementById('abExport').textContent = 'copiado!';
          }, fallback);
        } else { fallback(); }
      });
    }
    render();
  } catch (e) {
    if (document.getElementById('machAB')) {
      document.getElementById('machAB').innerHTML =
        '<p style="color:#f85149;font-size:12px">painel A/B indisponível: '
        + String((e && e.message) || e) + '</p>';
    }
  }
})();