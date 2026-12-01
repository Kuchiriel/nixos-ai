#!/usr/bin/env node
// mach-arch-dump.mjs — SSR do painel 2D: roda mach-arch.js contra um DOM
// stubado e despeja o innerHTML do #machArch (uso: sync injeta no index).
// Modelo: smoke-nascer.js (mesma familia de stub). Uso:
//   node mach-arch-dump.mjs [saida.html]
'use strict';
var fs = require('fs');
var path = require('path');
var arq = process.argv[2] || path.join(__dirname, 'mach-arch-static.html');
var aqui = __dirname;

function stubEl(id) {
  return {
    id: id, firstChild: null, children: [], style: {}, dataset: {},
    innerHTML: '', textContent: '', className: '',
    insertBefore: function (c) { this.children.unshift(c); this.firstChild = c; return c; },
    appendChild: function (c) { this.children.push(c); return c; },
    removeChild: function (c) {
      var i = this.children.indexOf(c);
      if (i >= 0) { this.children.splice(i, 1); }
      this.firstChild = this.children[0] || null;
      return c;
    },
    querySelectorAll: function () { return []; },
    querySelector: function () { return null; },
    getAttribute: function () { return null; },
    setAttribute: function () {},
    addEventListener: function () {},
    classList: { add: function () {}, remove: function () {}, toggle: function () {} }
  };
}
var els = {};
function byId(id) {
  if (!els[id]) { els[id] = stubEl(id); }
  return els[id];
}
global.document = {
  getElementById: byId,
  createElement: function (tag) { return stubEl('novo-' + tag); },
  querySelectorAll: function () { return []; },
  querySelector: function () { return null; },
  addEventListener: function () {},
  body: byId('body'),
  head: byId('head'),
  documentElement: byId('html')
};
global.window = global;
global.LAB_SVELTE_ARCH = 1;
global.getComputedStyle = function () { return { position: '' }; };
global.EventSource = function () {
  return { addEventListener: function () {}, close: function () {} };
};
try { global.navigator = { clipboard: null }; } catch (e) { /* read-only */ }

function carrega(rel) {
  var p = path.join(aqui, rel);
  if (!fs.existsSync(p)) { return ''; }
  return fs.readText ? '' : require('fs').readFileSync(p, 'utf8');
}
['mach-arch.generated.js', 'lab-gaps.generated.js', 'lab-aprendemos.generated.js',
 'lab-ab-veredictos.generated.js', 'lab-curva.generated.js'].forEach(function (f) {
  var p = path.join(aqui, f);
  if (fs.existsSync(p)) { eval(fs.readFileSync(p, 'utf8')); }
});
eval(fs.readFileSync(path.join(aqui, 'mach-arch.js'), 'utf8'));

var host = document.getElementById('machArch');
var html = (host && host.innerHTML) || '';
fs.writeFileSync(arq, html, 'utf8');
process.stdout.write('mach-arch dump: ' + html.length + ' chars -> ' + arq + '\n');
