#!/usr/bin/env node
// diag-navstate.mjs — estilo/posicao REAL da #labNav no /lab (CDP).
// MEDIDO 02/12: a porta :8091 (agent-hub standalone) esta MORTA desde a
// migracao do mission control para o Vite 5173 (0 listeners; as rotas da
// 8091 davam 000). A rota do lab no Vite e' http://127.0.0.1:5173/lab
// (medido 200). O argumento da CLI continua mandando.
const url = process.argv[2] || "http://127.0.0.1:5173/lab?cb=navstate2";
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
  const wd = setTimeout(() => { console.log("DIAG-TIMEOUT"); process.exit(2); }, 25000);
  await new Promise((r) => ws.addEventListener("open", r, { once: true }));
  await send("Runtime.enable");
  await send("Page.enable");
  try { await send("Page.navigate", { url }); } catch (e) {}
  await new Promise((r) => setTimeout(r, 6000));
  const expr = `JSON.stringify((function () {
    var nav = document.getElementById('labNav');
    if (!nav) { return { navExiste: false }; }
    var cs = getComputedStyle(nav);
    var r = nav.getBoundingClientRect();
    return {
      position: cs.position, top: cs.top, zIndex: cs.zIndex,
      rect: { top: Math.round(r.top), bottom: Math.round(r.bottom), left: Math.round(r.left), h: Math.round(r.height) },
      scrollY: window.scrollY,
      bodyPaddingTop: getComputedStyle(document.body).paddingTop,
      styleStickyNoHtml: document.documentElement.innerHTML.indexOf('nav-sticky') >= 0
    };
  })())`;
  try {
    const r = await send("Runtime.evaluate", { expression: expr, returnByValue: true });
    console.log(r.result.value);
  } catch (e) {
    console.log("evaluate ERRO:", e.message);
  }
  clearTimeout(wd);
  ws.close();
}
main();