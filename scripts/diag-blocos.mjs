#!/usr/bin/env node
// diag-blocos.mjs — identifica os filhos sem id do body do /lab (texto+classe).
// MEDIDO 02/12: a porta :8091 (agent-hub standalone) esta MORTA desde a
// migracao do mission control para o Vite 5173 (0 listeners; as rotas da
// 8091 davam 000). A rota do lab no Vite e' http://127.0.0.1:5173/lab
// (medido 200). O argumento da CLI continua mandando.
const url = process.argv[2] || "http://127.0.0.1:5173/lab?cb=blocos01";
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
  await new Promise((r) => setTimeout(r, 7000));
  const expr = `JSON.stringify(Array.prototype.slice.call(document.body.children).map(function (el, i) {
    var r = el.getBoundingClientRect();
    return {
      i: i, tag: el.tagName, id: el.id || null,
      cls: (el.className || '').toString().slice(0, 40),
      top: Math.round(r.top + window.scrollY), h: Math.round(r.height),
      texto: (el.innerText || '').replace(/\\s+/g, ' ').slice(0, 90)
    };
  }))`;
  try {
    const r = await send("Runtime.evaluate", { expression: expr, returnByValue: true });
    const rows = JSON.parse(r.result.value);
    rows.forEach(function (x) {
      if (x.h > 0) { console.log(JSON.stringify(x)); }
    });
  } catch (e) {
    console.log("evaluate ERRO:", e.message);
  }
  clearTimeout(wd);
  ws.close();
}
main();