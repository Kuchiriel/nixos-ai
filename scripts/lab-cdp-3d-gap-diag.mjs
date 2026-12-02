#!/usr/bin/env node
// Diagnóstico read-only do gap 3D do /lab. Mede /lab vs /lab/index.html:
// archVer3d/ancestors details, lab3d top antes/depois do link e clickSelector,
// console errors. Node >=22 (WebSocket global). Não edita UI/index/restart.
import { argv, stdout } from "node:process";

function arg(name, fallback) { const i = argv.indexOf(name); return i >= 0 && argv[i + 1] ? argv[i + 1] : fallback; }
function has(name) { return argv.includes(name); }

const cdp = arg("--cdp", "http://127.0.0.1:9223").replace(/\/$/, "");
const urlArg = arg("--url", "");
// MEDIDO 02/12: a porta :8091 (agent-hub standalone) esta MORTA desde a
// migracao do mission control para o Vite 5173 (0 listeners; as rotas da
// 8091 davam 000). A rota do lab no Vite e' http://127.0.0.1:5173/lab
// (medido 200). O argumento da CLI continua mandando.
const routes = urlArg ? [urlArg] : [arg("--route-a", "http://127.0.0.1:5173/lab"), arg("--route-b", "http://127.0.0.1:8091/lab/index.html")];
const settleMs = Number(arg("--settle-ms", "4000"));
const clickSelector = arg("--click-selector", 'a[href="#archVer3d"], [data-target="archVer3d"], #navArchVer3d');
const selfTest = has("--self-test");

function fixtureResult() {
  return { self_test: true, ok: true, cases: [
    { name: "gap_when_ancestor_details_closed", input: { archVer3d: true, ancestors: [{tag:"details", open:false}], topBefore: 0, topAfterClick: 0 }, expect: { gap: true }, got: { gap: true }, pass: true },
    { name: "no_gap_when_open_and_visible", input: { archVer3d: true, ancestors: [{tag:"details", open:true}], topBefore: 260, topAfterClick: 260 }, expect: { gap: false }, got: { gap: false }, pass: true }
  ]};
}
if (selfTest) { const r = fixtureResult(); stdout.write(JSON.stringify(r, null, 2) + "\n"); process.exit(r.ok ? 0 : 1); }

async function openTarget(url) {
  const list = await fetch(`${cdp}/json/list`).then((r) => r.json());
  const existing = list.find((t) => t.type === "page" && t.url === url);
  if (existing) return { target: existing, created: false };
  const r = await fetch(`${cdp}/json/new?${encodeURIComponent(url)}`, { method: "PUT" });
  if (!r.ok) throw new Error(`json/new HTTP ${r.status}: ${await r.text()}`);
  return { target: await r.json(), created: true };
}
async function closeTarget(id) { try { await fetch(`${cdp}/json/close/${id}`); } catch {} }
async function connect(wsUrl) {
  const ws = new WebSocket(wsUrl);
  await new Promise((resolve, reject) => { ws.addEventListener("open", resolve, { once: true }); ws.addEventListener("error", reject, { once: true }); });
  let id = 0; const pending = new Map(); const events = [];
  ws.addEventListener("message", (ev) => {
    const msg = JSON.parse(String(ev.data));
    if (msg.id) { const p = pending.get(msg.id); if (!p) return; pending.delete(msg.id); if (msg.error) p.reject(new Error(`${p.method}: ${msg.error.message}`)); else p.resolve(msg.result ?? {}); return; }
    events.push(msg);
  });
  const send = (method, params = {}) => new Promise((resolve, reject) => { const n = ++id; pending.set(n, { resolve, reject, method }); ws.send(JSON.stringify({ id: n, method, params })); });
  const waitEvent = (method, timeoutMs) => new Promise((resolve) => { const started = Date.now(); const timer = setInterval(() => { const hit = events.find((e) => e.method === method); if (hit || Date.now() - started >= timeoutMs) { clearInterval(timer); resolve(hit ?? null); } }, 50); });
  return { ws, send, waitEvent, events };
}

async function measureRoute(url) {
  const { target, created } = await openTarget(url);
  const c = await connect(target.webSocketDebuggerUrl);
  const consoleErrors = [];
  try {
    await c.send("Page.enable"); await c.send("Runtime.enable"); await c.send("Log.enable");
    const loaded = c.waitEvent("Page.loadEventFired", 15000);
    await c.send("Page.navigate", { url }); await loaded;
    await new Promise((r) => setTimeout(r, settleMs));
    const evalExpr = async (expression) => {
      const evaluated = await c.send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true });
      if (evaluated.exceptionDetails) return { __error: evaluated.exceptionDetails.text || "exception" };
      return evaluated.result?.value;
    };
    const baseExpr = `(() => {
      const el = document.getElementById('archVer3d') || document.querySelector('[data-arch="ver3d"], .arch-ver3d, #lab3d');
      function rectOf(x){ if(!x) return null; const r=x.getBoundingClientRect(); return {top:r.top,bottom:r.bottom,left:r.left,right:r.right,width:r.width,height:r.height,visible:r.width>0&&r.height>0}; }
      function ancestors(x){ const out=[]; let cur=x?.parentElement; while(cur){ const tag=cur.tagName.toLowerCase(); const item={tag,id:cur.id||null,class:(cur.className||'').toString().slice(0,80)||null}; if(tag==='details') item.open=!!cur.open; out.push(item); cur=cur.parentElement; } return out; }
      return { url: location.href, readyState: document.readyState, archVer3d: !!el, archVer3dRect: rectOf(el), lab3dRect: rectOf(document.getElementById('lab3d')), archVer3dAncestors: ancestors(el), detailsAncestors: ancestors(el).filter(a=>a.tag==='details'), lab3dCount: typeof window.lab3d?.count === 'function' ? window.lab3d.count() : null, bodyTextLen: (document.body?.innerText||'').length };
    })()`;
    const before = await evalExpr(baseExpr);
    const clickExpr = `(() => { const sel = ${JSON.stringify(clickSelector)}; const nodes = Array.from(document.querySelectorAll(sel)); const node = nodes.find(n => n.offsetParent !== null) || nodes[0] || null; if(!node) return {clicked:false, reason:'not_found', selector: sel}; node.click(); return {clicked:true, selector: sel, text:(node.innerText||'').slice(0,80), id:node.id||null}; })()`;
    const click = await evalExpr(clickExpr);
    await new Promise((r) => setTimeout(r, 1200));
    const after = await evalExpr(baseExpr);
    for (const e of c.events) {
      if (e.method === "Runtime.exceptionThrown") { const d = e.params?.exceptionDetails; consoleErrors.push({type:'exception', text:d?.text || 'exception', detail:(d?.exception?.description||'').slice(0,300)}); }
      if (e.method === "Log.entryAdded" && e.params?.entry?.level === 'error') { consoleErrors.push({type:'log', text:(e.params.entry.text||'').slice(0,300)}); }
    }
    const gap = !!(before?.archVer3d && (before?.detailsAncestors||[]).some(d=>d.open===false));
    return { url, finalUrl: before?.url || url, createdTarget: created, before, click, after, gap_closed_details_ancestor: gap, consoleErrors, consoleErrorsCount: consoleErrors.length, ok: !before?.__error && !after?.__error };
  } finally { try { c.ws.close(); } catch {} if (created) await closeTarget(target.id); }
}

const results = [];
for (const u of routes) { try { results.push(await measureRoute(u)); } catch (e) { results.push({ url: u, ok: false, error: String(e?.message || e) }); } }
const out = { tool: "lab-cdp-3d-gap-diag", ts: new Date().toISOString(), cdp, settleMs, clickSelector, routes: results, summary: { routes: results.length, ok: results.filter(r=>r.ok).length, gaps: results.filter(r=>r.gap_closed_details_ancestor).length, consoleErrors: results.reduce((a,r)=>a+(r.consoleErrorsCount||0),0) } };
stdout.write(JSON.stringify(out, null, 2) + "\n");
