#!/usr/bin/env node
// diag-cenas v2 — com location/tamanho/marcadores para identificar QUAL
// documento o evaluate ve. Uso: node diag-cenas.mjs [url]
// MEDIDO 02/12: a porta :8091 (agent-hub standalone) esta MORTA desde a
// migracao do mission control para o Vite 5173 (0 listeners; as rotas da
// 8091 davam 000). A rota do lab no Vite e' http://127.0.0.1:5173/lab
// (medido 200). O argumento da CLI continua mandando.
const url = process.argv[2] || "http://127.0.0.1:5173/lab?cb=diagv2";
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
  try { await send("Network.enable"); await send("Network.setCacheDisabled", { cacheDisabled: true }); } catch (e) {}
  await send("Page.enable");
  try { await send("Page.navigate", { url }); } catch (e) {}
  await new Promise((r) => setTimeout(r, 5000));
  const expr = `JSON.stringify((function () {
    var html = document.documentElement.innerHTML;
    var nz = document.getElementById('labNascer');
    var nav = document.getElementById('labNav');
    return {
      href: location.href,
      htmlLen: html.length,
      labNavNoHtml: (html.split('labNav').length - 1),
      marcadorNascer: html.indexOf('LAB_NASCER_BEGIN') >= 0,
      labNascerExiste: !!nz,
      labNascerFilhos: nz ? nz.children.length : -1,
      navExiste: !!nav,
      navLinks: nav ? nav.querySelectorAll('a').length : -1,
      cenaNascerNoDom: !!document.getElementById('cenaNascer'),
      cenaVivoNoDom: !!document.getElementById('cenaVivo'),
      ssrVazioNoHtml: html.indexOf('id="labNascer" class="card" style="margin:14px 0"></div>') >= 0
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