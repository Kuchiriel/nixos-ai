#!/usr/bin/env node
// mede-abclear.mjs — mede o TEMPO do abClear por clique direto no CDP.
// Alvo da tarefa: <=5s (era >60s com confirm() modal). Snapshot dos votos
// antes e restaura depois (nao destroidor). Uso: node mede-abclear.mjs [url]
// MEDIDO 02/12: a porta :8091 (agent-hub standalone) esta MORTA desde a
// migracao do mission control para o Vite 5173 (0 listeners; as rotas da
// 8091 davam 000). A rota do lab no Vite e' http://127.0.0.1:5173/lab
// (medido 200). O argumento da CLI continua mandando.
const url = process.argv[2] || "http://127.0.0.1:5173/lab?cb=abclear01";
const cdp = "http://127.0.0.1:9223";
async function main() {
  const list = await fetch(cdp + "/json/list").then((r) => r.json());
  let alvo = list.find((t) => t.type === "page" && t.url === url);
  if (!alvo) {
    const r = await fetch(cdp + "/json/new?" + encodeURIComponent(url), { method: "PUT" });
    if (!r.ok) { console.log("json/new FALHOU", r.status); process.exit(1); }
    alvo = await r.json();
  }
  const ws = new WebSocket(alvo.webSocketDebuggerUrl);
  let id = 0;
  const pend = new Map();
  function send(m, p = {}) {
    return new Promise((res, rej) => {
      const i = ++id;
      pend.set(i, { res, rej });
      ws.send(JSON.stringify({ id: i, method: m, params: p }));
    });
  }
  ws.addEventListener("message", (e) => {
    const m = JSON.parse(e.data);
    if (m.id && pend.has(m.id)) {
      const q = pend.get(m.id);
      pend.delete(m.id);
      m.error ? q.rej(new Error(m.error.message)) : q.res(m.result);
    }
  });
  const wd = setTimeout(() => { console.log("AB-TIMEOUT"); process.exit(2); }, 30000);
  await new Promise((r) => ws.addEventListener("open", r, { once: true }));
  await send("Runtime.enable");
  await send("Page.enable");
  try { await send("Page.navigate", { url }); } catch (e) {}
  await new Promise((r) => setTimeout(r, 9000));
  async function ev(expression) {
    const r = await send("Runtime.evaluate", { expression, returnByValue: true });
    return r.result.value;
  }
  // 1) snapshot dos votos + abre o details do machAB + posicao do abClear
  const prep = await ev(`JSON.stringify((function () {
    var snap = {};
    try { for (var i = 0; i < localStorage.length; i++) { var k = localStorage.key(i); if (k && k.indexOf('lab') === 0) { snap[k] = localStorage.getItem(k); } } } catch (e) {}
    var ab = document.getElementById('machAB');
    var det = ab && ab.closest ? ab.closest('details') : null;
    if (det) { det.open = true; }
    var b = document.getElementById('abClear');
    if (b && b.scrollIntoView) { b.scrollIntoView({ block: 'center' }); }
    var rect = b ? b.getBoundingClientRect() : null;
    return { snap: snap, temAb: !!b, temDet: !!det, temNav: !!document.getElementById('labNav'),
             temMachAB: !!document.getElementById('machAB'),
             machABFilhos: ab ? ab.children.length : -1,
             x: rect ? Math.round(rect.left + rect.width / 2) : null,
             y: rect ? Math.round(rect.top + rect.height / 2) : null };
  })())`);
  const p = JSON.parse(prep);
  console.log("prep:", JSON.stringify(p));
  if (!p.temAb || p.x === null) { console.log("abClear nao encontrado"); clearTimeout(wd); ws.close(); return; }
  async function click(x, y) {
    await send("Input.dispatchMouseEvent", { type: "mousePressed", x, y, button: "left", clickCount: 1 });
    await send("Input.dispatchMouseEvent", { type: "mouseReleased", x, y, button: "left", clickCount: 1 });
  }
  // 2) clique 1 (arma) — mede
  const t1 = Date.now();
  await click(p.x, p.y);
  await new Promise((r) => setTimeout(r, 400));
  const estado1 = await ev(`(function(){var b=document.getElementById('abClear');return b?b.getAttribute('data-arme')+':'+b.textContent:'sumiu';})()`);
  // 3) clique 2 (executa) — mede o total
  await click(p.x, p.y);
  const t2 = Date.now();
  await new Promise((r) => setTimeout(r, 600));
  const estado2 = await ev(`(function(){var b=document.getElementById('abClear');return b?b.getAttribute('data-arme')+':'+b.textContent:'sumiu';})()`);
  console.log("clique1 (arma):", estado1);
  console.log("clique2 (executa):", estado2);
  console.log("TEMPO total dos 2 cliques:", t2 - t1, "ms");
  // 4) restaura os votos (nao destroidor)
  const rest = await ev(`(function(){ var s = ${JSON.stringify(p.snap || {})};
    var n = 0; for (var k in s) { try { localStorage.setItem(k, s[k]); n++; } catch (e) {} }
    return n; })()`);
  console.log("votos restaurados:", rest);
  clearTimeout(wd);
  ws.close();
}
main();