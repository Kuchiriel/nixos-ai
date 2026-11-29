#!/usr/bin/env node
// measure-lab-altura.mjs — mede a ALTURA da pagina do /lab e a posicao das
// 3 cenas + nav no DOM real (CDP). Uso:
//   node scripts/measure-lab-altura.mjs --url 'http://127.0.0.1:8091/lab?cb=x'
// Complementa o lab-cdp-buttons.mjs (que nao mede scrollHeight).
import { argv, stdout } from "node:process";

const cdp = (argv.indexOf("--cdp") >= 0 ? argv[argv.indexOf("--cdp") + 1] : "http://127.0.0.1:9223").replace(/\/$/, "");
const url = argv.indexOf("--url") >= 0 ? argv[argv.indexOf("--url") + 1] : "http://127.0.0.1:8091/lab";

async function openTarget() {
  const list = await fetch(`${cdp}/json/list`).then((r) => r.json());
  const existing = list.find((t) => t.type === "page" && t.url === url);
  if (existing) return existing;
  const r = await fetch(`${cdp}/json/new?${encodeURIComponent(url)}`, { method: "PUT" });
  if (!r.ok) throw new Error(`json/new HTTP ${r.status}`);
  return await r.json();
}

const alvo = await openTarget();
const ws = new WebSocket(alvo.webSocketDebuggerUrl);
let id = 0;
const pending = new Map();
function send(method, params = {}) {
  return new Promise((resolve, reject) => {
    const mid = ++id;
    pending.set(mid, { resolve, reject });
    ws.send(JSON.stringify({ id: mid, method, params }));
  });
}
ws.addEventListener("message", (ev) => {
  const msg = JSON.parse(ev.data);
  if (msg.id && pending.has(msg.id)) {
    const p = pending.get(msg.id);
    pending.delete(msg.id);
    msg.error ? p.reject(new Error(msg.error.message)) : p.resolve(msg.result);
  }
});
await new Promise((res, rej) => { ws.addEventListener("open", res, { once: true }); ws.addEventListener("error", rej, { once: true }); });
await send("Page.enable");
await send("Runtime.enable");
await send("Page.navigate", { url });
await new Promise((r) => setTimeout(r, Number(argv.indexOf("--settle") >= 0 ? argv[argv.indexOf("--settle") + 1] : 4000)));
const expr = `JSON.stringify({
  pageHeight: document.documentElement.scrollHeight,
  innerHeight: window.innerHeight,
  navTop: (document.getElementById('labNav')||{getBoundingClientRect:()=>({top:-1})}).getBoundingClientRect().top,
  cenas: ['cenaNascer','cenaRodada','cenaVivo'].map(i => { const e = document.getElementById(i); return e ? Math.round(e.getBoundingClientRect().top + window.scrollY) : null; }),
  controlesNoViewport: Array.from(document.querySelectorAll('button,input,select,a')).filter(b => { const r = b.getBoundingClientRect(); return r.bottom > 0 && r.top < window.innerHeight && r.width > 0; }).length,
  controlesTotal: document.querySelectorAll('button,input,select,a').length
})`;
const r = await send("Runtime.evaluate", { expression: expr, returnByValue: true });
stdout.write(r.result.value + "\n");
ws.close();