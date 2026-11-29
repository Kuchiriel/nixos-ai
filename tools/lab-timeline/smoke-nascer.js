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
  getElementById: function (id) { return id === 'machArch' ? fakeEl('machArch') : null; },
  querySelectorAll: function () { return []; },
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
var semDados = js.replace(/window\.LAB_NASCER=[\s\S]*?;\n/, '');
try {
  eval(semDados);
  var caixa = els.machArch.children[0];
  var html = caixa ? caixa.innerHTML : '';
  var cenas = ['COMO O MODELO NASCEU', 'A RODADA NASCENDO', 'O MODELO VIVO'];
  var faltando = cenas.filter(function (c) { return html.indexOf(c) < 0; });
  if (faltando.length) {
    console.log('FALTAM cenas:', faltando.join(', '));
    process.exit(1);
  }
  console.log('OK 3 cenas montadas');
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