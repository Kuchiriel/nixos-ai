// smoke-nascer.js — prova de execucao do LAB_NASCAR com DOM stubado (node).
// Roda: node smoke-nascer.js lab-nascer.generated.js
'use strict';
var fs = require('fs');
var arq = process.argv[2] || 'lab-nascer.generated.js';
var js = fs.readFileSync(arq, 'utf8');

// ---- stub minimo de DOM ----
var els = {};
function fakeEl(id) {
  return els[id] || (els[id] = {
    id: id, firstChild: null, children: [], style: {}, dataset: {},
    innerHTML: '', textContent: '',
    insertBefore: function (c) { this.children.unshift(c); this.firstChild = c; },
    appendChild: function (c) { this.children.push(c); },
    querySelectorAll: function () { return []; },
    querySelector: function () { return null; },
    addEventListener: function () {},
    classList: { add: function () {}, remove: function () {}, toggle: function () {} }
  });
}
global.document = {
  getElementById: function (id) {
    var whitelist = ['machArch', 'vvPlay', 'vvOutra', 'vvTexto', 'vvEstado', 'vvKv',
                     'nzPlay', 'nzFim', 'nzFala',
                     'labNascerBox' /* 42fc8d6a: container proprio do nascer */];
    return whitelist.indexOf(id) >= 0 ? fakeEl(id) : null;
  },
  querySelectorAll: function (sel) {
    if (sel === '[data-am]') { return botoes; }
    if (sel === '[data-att]') {
      var rs = [];
      for (var ri = 0; ri < 16; ri++) {
        rs.push({ style: {}, getAttribute: function () { return String(ri % 16); } });
      }
      return rs;
    }
    return [];
  },
  createElement: function () { return fakeEl('novo'); },
  head: { appendChild: function () {} },
  body: fakeEl('body')
};
global.window = global;
global.window.LAB_NASCER = JSON.parse(js.match(/window\.LAB_NASCER=([\s\S]*?);\n/)[1]);
global.EventSource = function () {
  return { addEventListener: function () {}, close: function () {} };
};

var D = JSON.parse(js.match(/window\.LAB_NASCER=([\s\S]*?);\n/)[1]);
var DUMP = process.argv.indexOf('--dump') >= 0 ? process.argv[process.argv.indexOf('--dump') + 1] : null;

  // ---- infra de runtime: botoes fake PRONTOS antes do eval ----
  var botoes = [];
  function fakeBtn(i) {
    return { dataset: {}, style: {}, _on: null,
             set onclick(f) { this._on = f; }, get onclick() { return this._on; },
             getAttribute: function (k) { return k === 'data-am' ? String(i) : '0'; },
             classList: { add: function () {}, remove: function () {}, toggle: function () {} } };
  }
  var nAm = 4;
  for (var bi = 0; bi < nAm; bi++) { botoes.push(fakeBtn(bi)); }
var semDados = js.replace(/window\.LAB_NASCER=[\s\S]*?;\n/, '');
try {
  eval(semDados);
  var caixa = (els.labNascerBox && els.labNascerBox.children[0]) ||
               els.machArch.children[0];
  var html = caixa ? caixa.innerHTML : '';
  if (DUMP) {
    require('fs').writeFileSync(DUMP, html);
    console.log('dump escrito:', DUMP, html.length, 'bytes');
  }
  var cenas = ['COMO O MODELO NASCEU', 'A RODADA NASCENDO', 'O MODELO VIVO'];
  var pecas = ['vvAtencao', 'nzPlay', 'vvPlay', 'vvOutra', 'data-att', 'vvKv'];
  var faltando = cenas.filter(function (c) { return html.indexOf(c) < 0; });
  if (faltando.length) {
    console.log('FALTAM cenas:', faltando.join(', '));
    process.exit(1);
  }
  var faltou = pecas.filter(function (c) { return html.indexOf(c) < 0; });
  if (faltou.length) {
    console.log('FALTAM pecas:', faltou.join(', '));
    process.exit(1);
  }
  console.log('OK 3 cenas montadas');
  // ---- runtime: clicar no botao da amostra 1 troca o prompt ----
  var alvo = botoes[Math.min(1, botoes.length - 1)];
  if (alvo && alvo._on) {
    alvo._on();
    var out = (els['vvTexto'] || {}).innerHTML || '';
    console.log(out.indexOf(D.amostras[1].prompt) >= 0
      ? 'OK clique na amostra 1 trocou o prompt'
      : 'FALHA clique nao trocou o prompt');
    if (out.indexOf(D.amostras[1].prompt) < 0) { process.exit(1); }
  } else {
    console.log('FALHA handler dos botoes nao registrado');
    process.exit(1);
  }

  console.log('fases:', D.serie.length,
    '| tokens amostra:', D.amostras[0].tokens.length,
    '| rodada pts:', D.rodada.pts.length,
    '| baseline:', D.baseline,
    '| ruido:', D.ruido);
  console.log('SMOKE_OK');
} catch (e) {
  console.log('SMOKE_FALHOU:', e.message);
  process.exit(1);
}