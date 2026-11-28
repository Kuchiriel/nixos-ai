#!/usr/bin/env node
/* lab-3d-check — validação PERMANENTE do gerador 3D do /lab (aditivo).
 *
 * A lacuna que motiva (medida na tarefa IDLE-UTIL-LAB, 28/11): a lane dona do
 * lab3d.js validou o gerador pontualmente (commit 13707b7d, "gerador 3D nos
 * 10 marcos com 54 peças") e NÃO deixou script — regressão futura no 3D seria
 * invisível. Este script fecha o buraco sem tocar em nenhum arquivo alheio:
 *
 *   - three.js REAL (vendor/three.min.js do lab);
 *   - document/window/canvas/RAF mockados no mínimo para o lab3d.js rodar
 *     (WebGLRenderer mockado: cena/geometria são três puro, não precisam de GL);
 *   - varre TODOS os stages via window.lab3d.showStage(i) (o gerador já expõe
 *     showStage + count) e conta as peças clicáveis de cada cena;
 *   - falha (rc 1) se algum stage lançar exceção ou tiver 0 peças.
 *
 * Uso: node ~/projects/nixos-ai/scripts/lab-3d-check.js
 */
'use strict';
const fs = require('fs');
const path = require('path');

const T_DIR = path.join(__dirname, '..', 'tools', 'lab-timeline');
const falhas = [];

// ---- mock de DOM mínimo -----------------------------------------------------
function elem(extra) {
  const ev = {};
  return Object.assign({
    style: {}, textContent: '', value: '0', max: '0',
    clientWidth: 1024, clientHeight: 430,
    appendChild() {},
    addEventListener(k, fn) { (ev[k] = ev[k] || []).push(fn); },
    getBoundingClientRect() { return { left: 0, top: 0, width: 1024, height: 430 }; },
  }, extra || {});
}
const hostEl = elem();
function canvasMock() {
  // label() do lab3d mede texto com canvas 2D — mock do mínimo usado.
  return elem({
    width: 300, height: 40,
    getContext() {
      return {
        font: '', textBaseline: '', fillStyle: '', strokeStyle: '', lineWidth: 1,
        measureText(t) { return { width: 7 * String(t || '').length }; },
        fillText() {}, strokeText() {}, fillRect() {}, strokeRect() {},
        clearRect() {}, beginPath() {}, closePath() {}, fill() {}, stroke() {},
        moveTo() {}, lineTo() {}, save() {}, restore() {}, translate() {},
        rotate() {}, scale() {}, arc() {}, rect() {}, clip() {},
      };
    },
  });
}
global.document = {
  getElementById(id) { return id === 'lab3dCanvas' ? hostEl : elem(); },
  createElement(tag) { return tag === 'canvas' ? canvasMock() : elem(); },
};
global.window = {
  THREE: null,
  MACH_STAGES: null,
  machDetail() {},                       // detalhe do lab: no-op no teste
  addEventListener() {},
};
global.requestAnimationFrame = function () { return 0; };   // sem loop de render
// navigator: Node 21+ já expõe global.navigator (read-only) — não sobrescrever.

// ---- three.js REAL + renderer mockado ---------------------------------------
const THREE = require(path.join(T_DIR, 'vendor', 'three.min.js'));
if (!THREE || !THREE.Scene) {
  console.error('FALHA three.min.js não carregou (vendor)');
  process.exit(1);
}
THREE.WebGLRenderer = function () {
  return { setPixelRatio() {}, setSize() {}, render() {}, domElement: elem() };
};
global.window.THREE = THREE;

// ---- stages medidos ------------------------------------------------------------
let stages;
try {
  stages = JSON.parse(fs.readFileSync(path.join(T_DIR, 'mach-stages.generated.json'), 'utf8'));
} catch (e) {
  console.error('FALHA mach-stages.generated.json não parseia:', e.message);
  process.exit(1);
}
if (!Array.isArray(stages)) { stages = stages.stages || []; }
if (!stages.length) {
  console.error('FALHA 0 stages em mach-stages.generated.json');
  process.exit(1);
}
global.window.MACH_STAGES = stages;

// ---- carrega o gerador (lab3d.js) ------------------------------------------------
try {
  require(path.join(T_DIR, 'lab3d.js'));
} catch (e) {
  console.error('FALHA lab3d.js lançou exceção no load:',
    String((e && e.stack) || e).split('\n').slice(0, 6).join(' | '));
  process.exit(1);
}
const api = global.window.lab3d;
if (!api || typeof api.showStage !== 'function' || typeof api.count !== 'function') {
  console.error('FALHA lab3d.js não expôs window.lab3d {showStage, count}');
  process.exit(1);
}

// ---- varre todos os stages ---------------------------------------------------------
const contagem = [];
let totalPecas = 0;
stages.forEach(function (s, i) {
  const nome = s.label || ('stage ' + i);
  try {
    api.showStage(i);
    const n = api.count();
    contagem.push(n);
    totalPecas += n;
    if (!n) { falhas.push('stage ' + i + ' (' + nome + '): 0 peças'); }
  } catch (e) {
    contagem.push(0);
    falhas.push('stage ' + i + ' (' + nome + '): exceção ' + e.message);
  }
});

const min = Math.min.apply(null, contagem);
const max = Math.max.apply(null, contagem);
console.log('lab-3d-check: ' + stages.length + ' stages · peças por cena min '
  + min + ' / max ' + max + ' · total ' + totalPecas + ' peças'
  + (falhas.length ? ' · ' + falhas.length + ' FALHA(S)' : ' · 0 falhas'));
falhas.forEach(function (f) { console.log('  FALHA ' + f); });
if (falhas.length) {
  console.log('RESULTADO: regressão no gerador 3D — PUBLICAR no bus para a lane '
    + 'dona de lab3d.js (claim alheia; NÃO editar daqui).');
  process.exit(1);
}
console.log('RESULTADO: tudo ok');
process.exit(0);