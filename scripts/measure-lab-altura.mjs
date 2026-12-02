#!/usr/bin/env node
// measure-lab-altura.mjs — mede a ALTURA da pagina do /lab e a posicao das
// 3 cenas + nav no DOM real (CDP). Uso:
//   node scripts/measure-lab-altura.mjs --url 'http://127.0.0.1:5173/lab?cb=x'
// MEDIDO 02/12: a :8091 esta MORTA (Vite 5173); exemplo atualizado.
// 29/11 19:00Z: NUNCA reusar target (medicao ia parar em documento velho) —
// cria target novo, navega, mede e fecha no exit. Cache off.
import { argv, stdout } from "node:process";

function arg(name, fallback) {
  const i = argv.indexOf(name);
  return i >= 0 && argv[i + 1] ? argv[i + 1] : fallback;
}
const cdp = arg("--cdp", "http://127.0.0.1:9223").replace(/\/$/, "");
// MEDIDO 02/12: a porta :8091 (agent-hub standalone) esta MORTA desde a
// migracao do mission control para o Vite 5173 (0 listeners; as rotas da
// 8091 davam 000). A rota do lab no Vite e' http://127.0.0.1:5173/lab
// (medido 200). O argumento da CLI continua mandando.
const url = arg("--url", "http://127.0.0.1:5173/lab");
const settle = Number(arg("--settle", "7000"));

async function openTarget() {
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
const watchdog = setTimeout(() => {
  console.log("MEASURE-TIMEOUT");
  process.exit(2);
}, 40000);
await new Promise((res) => ws.addEventListener("open", res, { once: true }));
await send("Runtime.enable");
try { await send("Network.enable"); await send("Network.setCacheDisabled", { cacheDisabled: true }); } catch (e) {}
await send("Page.enable");
try { await send("Page.navigate", { url }); } catch (e) {}
await new Promise((r) => setTimeout(r, settle));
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
clearTimeout(watchdog);
ws.close();
try { await fetch(`${cdp}/json/close/${alvo.id}`); } catch (e) {}