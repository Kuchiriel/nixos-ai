/* Lab A/B — avaliação por VENCEDOR, com botões (pedido do dono 28/11 23:47Z).
   Consome window.LAB_SAMPLES (a galeria da outra lane já injeta os dados no
   index.html — aqui NÃO duplico dados, adiciono a camada de decisão que
   falta: 3 botões por par (A melhor / empate / B melhor), voto persistido
   no navegador (localStorage), progresso e export pronto para colar no bus.
   Nenhum número é inventado: os textos vêm dos JSONs medidos. */
(function () {
  'use strict';
  try {
    var COR = { bg: '#0d1117', card: '#161b22', linha: '#30363d', txt: '#e6edf3',
                sub: '#8b949e', acc: '#3fb950', a: '#1f6feb', b: '#8957e5',
                head: '#d29922' };
    var host = document.getElementById('machAB');
    var S = window.LAB_SAMPLES || [];
    if (!host || !S.length) { return; }
    var KEY = 'lab-ab-votes-v1';

    function esc(s) {
      var amp = String.fromCharCode(38) + 'amp;', lt = String.fromCharCode(38) + 'lt;';
      return String(s).split(String.fromCharCode(38)).join(amp).split('<').join(lt);
    }
    function loadVotes() {
      try { return JSON.parse(localStorage.getItem(KEY) || '{}'); } catch (e) { return {}; }
    }
    function saveVotes(v) { localStorage.setItem(KEY, JSON.stringify(v)); }

    var pairs = {};
    S.forEach(function (s) { (pairs[s.pair] = pairs[s.pair] || {})[s.side] = s; });
    var ids = Object.keys(pairs);
    var reveal = {};
    (window.LAB_REVEAL || []).forEach(function (r) { reveal[r.pair] = r; });

    function lado(p, side) {
      var s = p[side];
      if (!s) { return '<div style="flex:1"></div>'; }
      var nome = reveal[p.pairName || Object.keys(p)[0]] && reveal[pair]
        ? '' : '';
      var cor = side === 'A' ? COR.a : COR.b;
      return '<div style="flex:1;min-width:0;border-left:2px solid ' + cor + ';padding-left:8px">'
        + '<div style="font:10px ui-monospace,monospace;color:' + COR.sub + '">lado '
        + esc(side) + ' · ' + esc(s.variant || '') + '</div>'
        + '<div style="white-space:pre-wrap;overflow-wrap:anywhere;max-height:260px;'
        + 'overflow:auto;font:12px ui-monospace,monospace;margin-top:4px">'
        + esc(s.text) + '</div></div>';
    }
    function botoes(pair, voto) {
      var mk = function (val, label, cor) {
        var on = voto === val;
        return '<button data-voto="' + val + '" data-pair="' + esc(pair) + '" '
          + 'style="background:' + (on ? cor : COR.card) + ';color:'
          + (on ? COR.bg : COR.txt) + ';border:1px solid ' + (on ? cor : COR.linha)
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
    function card(pair) {
      var p = pairs[pair], v = loadVotes(), voto = v[pair];
      var st = voto ? 'border:1px solid ' + COR.acc : 'border:1px solid ' + COR.linha;
      return '<div style="background:' + COR.card + ';' + st + ';border-radius:9px;'
        + 'padding:12px;margin-bottom:10px">'
        + '<div style="display:flex;align-items:baseline;gap:10px">'
        + '<b style="font:12px ui-monospace,monospace;color:' + COR.head + '">'
        + esc(pair) + (voto ? ' · votado: ' + esc(voto) : ' · sem voto') + '</b>'
        + '<span style="color:' + COR.sub + ';font-size:11px">prompt: '
        + esc((p.A || p.B || {}).prompt || '') + '</span></div>'
        + '<div style="display:flex;gap:14px;margin-top:8px">'
        + lado(p, 'A') + lado(p, 'B') + '</div>'
        + botoes(pair, voto) + '</div>';
    }
    function render() {
      var v = loadVotes();
      var nv = ids.filter(function (i) { return !v[i]; }).length;
      host.innerHTML =
        '<div style="display:flex;gap:8px;margin-bottom:10px;align-items:center;flex-wrap:wrap">'
        + '<b style="font-size:14px">Avaliação A/B — ' + ids.length + ' pares</b>'
        + '<span style="color:' + COR.sub + ';font-size:12px">'
        + (ids.length - nv) + '/' + ids.length + ' votados</span>'
        + '<span style="margin-left:auto"></span>'
        + '<button id="abExport" style="background:' + COR.card + ';color:' + COR.txt
        + ';border:1px solid ' + COR.linha + ';border-radius:6px;padding:4px 12px;'
        + 'font-size:12px;cursor:pointer">exportar votos (markdown)</button>'
        + '<button id="abClear" style="background:' + COR.card + ';color:' + COR.sub
        + ';border:1px solid ' + COR.linha + ';border-radius:6px;padding:4px 12px;'
        + 'font-size:12px;cursor:pointer">limpar votos</button></div>'
        + '<div style="font-size:11px;color:' + COR.sub + ';margin-bottom:10px">'
        + 'Os pares real-* são duas amostragens independentes do MESMO modelo '
        + '(F52 · f52-150m-68k, temp 0,8 · 60 tokens) — "A melhor" aqui é '
        + 'preferência de amostragem, não de variante. Onde há reveal (f172), o '
        + 'lado é fp32 vs ternário. Textos: JSONs medidos, nada inventado.</div>'
        + ids.map(function (i) { return card(i); }).join('');
      host.querySelectorAll('button[data-voto]').forEach(function (b) {
        b.addEventListener('click', function () {
          var vv = loadVotes();
          vv[b.getAttribute('data-pair')] = b.getAttribute('data-voto');
          saveVotes(vv);
          render();
        });
      });
      document.getElementById('abClear').addEventListener('click', function () {
        if (confirm('apagar todos os votos A/B deste navegador?')) {
          localStorage.removeItem(KEY);
          render();
        }
      });
      document.getElementById('abExport').addEventListener('click', function () {
        var vv = loadVotes(), L = [];
        L.push('### Votação A/B do dono (' + new Date().toISOString() + ')');
        L.push('');
        ids.forEach(function (i) {
          var p = pairs[i], g = vv[i];
          L.push('**' + i + '** · prompt: ' + (p.A || p.B || {}).prompt);
          if (g) {
            L.push('- voto: **' + (g === 'tie' ? 'empate' : g + ' melhor') + '**');
          } else {
            L.push('- voto: (sem voto)');
          }
          L.push('');
        });
        L.push('Resumo: ' + ids.filter(function (i) { return vv[i]; }).length + '/'
          + ids.length + ' votados');
        var md = L.join('\n');
        var bx = document.getElementById('abExportBox');
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(md).then(function () {
            document.getElementById('abExport').textContent = 'copiado!';
          }, function () { fallback(md); });
        } else { fallback(md); }
      });
      function fallback(md) {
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