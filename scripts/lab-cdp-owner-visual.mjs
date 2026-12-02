#!/usr/bin/env node
// Auditoria visual 1080p do /lab via CDP real. Não altera o source.
import { createHash } from "node:crypto";
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";

const cdp = "http://127.0.0.1:9223";
// MEDIDO 02/12: a porta :8091 (agent-hub standalone) esta MORTA desde a
// migracao do mission control para o Vite 5173 (0 listeners; as rotas da
// 8091 davam 000). A rota do lab no Vite e' http://127.0.0.1:5173/lab
// (medido 200). O argumento da CLI continua mandando.
const url = process.argv[3] || "http://127.0.0.1:5173/lab/index.html";
const outDir = process.argv[2] || "/tmp/lab-cdp-owner-visual";
const width = 1920;
const height = 1080;

async function jsonTarget(pathname, method = "GET") {
  const r = await fetch(`${cdp}${pathname}`, { method });
  if (!r.ok) throw new Error(`${pathname} HTTP ${r.status}: ${await r.text()}`);
  return r.json();
}
async function connect(wsUrl) {
  const ws = new WebSocket(wsUrl);
  await new Promise((resolve, reject) => {
    ws.addEventListener("open", resolve, { once: true });
    ws.addEventListener("error", reject, { once: true });
  });
  let id = 0;
  const pending = new Map();
  const events = [];
  ws.addEventListener("message", (ev) => {
    const msg = JSON.parse(String(ev.data));
    if (!msg.id) { events.push(msg); return; }
    const p = pending.get(msg.id);
    if (!p) return;
    pending.delete(msg.id);
    clearTimeout(p.timer);
    if (msg.error) p.reject(new Error(`${p.method}: ${msg.error.message}`));
    else p.resolve(msg.result ?? {});
  });
  const send = (method, params = {}) => new Promise((resolve, reject) => {
    const n = ++id;
    const timer = setTimeout(() => {
      pending.delete(n);
      reject(new Error(`${method}: timeout`));
    }, 60000);
    pending.set(n, { resolve, reject, method, timer });
    ws.send(JSON.stringify({ id: n, method, params }));
  });
  return { ws, send, events };
}
async function evaluate(c, expression) {
  const r = await c.send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true });
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
  return r.result?.value;
}
async function shot(c, file) {
  const r = await c.send("Page.captureScreenshot", { format: "png" });
  const png = Buffer.from(r.data, "base64");
  await writeFile(file, png);
  return { path: file, bytes: png.length, sha256: createHash("sha256").update(png).digest("hex") };
}
async function clickSelector(c, selector) {
  const pos = await evaluate(c, `(() => {
    const el = document.querySelector(${JSON.stringify(selector)});
    if (!el) return null;
    el.scrollIntoView({ block: 'center', inline: 'center' });
    const r = el.getBoundingClientRect();
    return { x: r.left + r.width / 2, y: r.top + r.height / 2, w: r.width, h: r.height };
  })()`);
  if (!pos || pos.w <= 0 || pos.h <= 0) return false;
  await c.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: pos.x, y: pos.y });
  await c.send("Input.dispatchMouseEvent", { type: "mousePressed", x: pos.x, y: pos.y, button: "left", clickCount: 1 });
  await c.send("Input.dispatchMouseEvent", { type: "mouseReleased", x: pos.x, y: pos.y, button: "left", clickCount: 1 });
  return true;
}
function consoleErrors(events, from = 0) {
  const out = [];
  for (const e of events.slice(from)) {
    if (e.method === "Runtime.exceptionThrown") {
      const d = e.params?.exceptionDetails ?? {};
      out.push({ kind: "exception", text: d.exception?.description || d.text || "unknown", url: d.url || null, line: d.lineNumber ?? null });
    } else if (e.method === "Log.entryAdded" && e.params?.entry?.level === "error") {
      out.push({ kind: "log", text: e.params.entry.text, url: e.params.entry.url || null, source: e.params.entry.source || null });
    } else if (e.method === "Runtime.consoleAPICalled" && e.params?.type === "error") {
      out.push({ kind: "console", text: e.params.args?.map((a) => a.value ?? a.description ?? "").join(" ") || "console.error" });
    }
  }
  return out;
}

const metricsExpr = (targetId) => `(() => {
  const target = document.getElementById(${JSON.stringify(targetId)});
  const nav = document.getElementById('labNav');
  const controls = [...document.querySelectorAll('button,input,select,a[href]')];
  const visible = controls.filter((el) => {
    const r = el.getBoundingClientRect();
    return r.bottom > 0 && r.right > 0 && r.top < innerHeight && r.left < innerWidth && getComputedStyle(el).visibility !== 'hidden';
  });
  const tr = target?.getBoundingClientRect();
  const nr = nav?.getBoundingClientRect();
  return {
    viewport: { width: innerWidth, height: innerHeight, dpr: devicePixelRatio },
    scrollY,
    pageHeight: document.documentElement.scrollHeight,
    nav: nav ? { top: nr.top, bottom: nr.bottom, visible: nr.bottom > 0 && nr.top < innerHeight, position: getComputedStyle(nav).position } : null,
    target: target ? { exists: true, top: tr.top, bottom: tr.bottom, height: tr.height, visible: tr.bottom > 0 && tr.top < innerHeight, detailsOpen: target.closest('details')?.open ?? null } : { exists: false },
    controlsTotal: controls.length,
    controlsVisible: visible.length,
    buttonsVisible: visible.filter((el) => el.tagName === 'BUTTON').length,
    canvases: document.querySelectorAll('canvas').length,
    bodyTextLen: (document.body?.innerText || '').length,
  };
})()`;

await mkdir(outDir, { recursive: true });
const target = await jsonTarget(`/json/new?${encodeURIComponent(url)}`, "PUT");
const c = await connect(target.webSocketDebuggerUrl);
const results = [];
try {
  await c.send("Page.enable");
  await c.send("Runtime.enable");
  await c.send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: false });
  const loaded = new Promise((resolve) => {
    const started = Date.now();
    const timer = setInterval(() => {
      if (Date.now() - started > 15000) { clearInterval(timer); resolve(); }
    }, 100);
    setTimeout(() => { clearInterval(timer); resolve(); }, 15000);
  });
  await c.send("Page.navigate", { url });
  await loaded;
  await new Promise((resolve) => setTimeout(resolve, 4000));

  const navLinks = await evaluate(c, `(() => [...(document.getElementById('labNav')?.querySelectorAll('a[href^="#"]') || [])].map((a, index) => ({ index, text: a.textContent.trim(), href: a.getAttribute('href') })))()`);
  const top = await shot(c, path.join(outDir, "00-top.png"));
  results.push({ name: "Top", href: null, before: top, after: top, metrics: await evaluate(c, metricsExpr("labNascer")), consoleErrors: consoleErrors(c.events) });

  for (const link of navLinks) {
    const targetId = link.href.slice(1);
    const slug = link.text.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
    const before = await shot(c, path.join(outDir, `${String(link.index + 1).padStart(2, "0")}-${slug}-before.png`));
    const errorStart = c.events.length;
    const clicked = await clickSelector(c, `a[href="${link.href}"]`);
    await new Promise((resolve) => setTimeout(resolve, 700));
    const after = await shot(c, path.join(outDir, `${String(link.index + 1).padStart(2, "0")}-${slug}-after.png`));
    results.push({ name: link.text, href: link.href, targetId, clicked, before, after, metrics: await evaluate(c, metricsExpr(targetId)), consoleErrors: consoleErrors(c.events, errorStart) });
  }

  const arch = results.find((x) => x.href === "#machArch");
  if (arch) {
    await clickSelector(c, 'a[href="#machArch"]');
    await new Promise((resolve) => setTimeout(resolve, 500));
    const before = await shot(c, path.join(outDir, "90-3d-before.png"));
    const errorStart = c.events.length;
    const clicked = await clickSelector(c, "#archVer3d");
    // scroll suave pode nao terminar em 700ms; forca visibilidade deterministica
    for (let i = 0; i < 20; i++) {
      await new Promise((resolve) => setTimeout(resolve, 250));
      const top = await evaluate(c, "(()=>{const el=document.getElementById('lab3d'); if(!el) return null; const r=el.getBoundingClientRect(); if(!(r.width>0&&r.height>0)) return null; return r.top;})()");
      if (typeof top === 'number' && top >= 240 && top <= 310) break;
      if (typeof top === 'number') {
        await evaluate(c, "(()=>{const el=document.getElementById('lab3d'); if(!el) return; const y=el.getBoundingClientRect().top+window.scrollY-275; window.scrollTo({top:Math.max(0,y),behavior:'instant'});})()");
      } else if (i >= 4) {
        await evaluate(c, "document.getElementById('lab3d')?.scrollIntoView({block:'start',behavior:'instant'})");
      }
    }
    await new Promise((resolve) => setTimeout(resolve, 300));
    const after = await shot(c, path.join(outDir, "90-3d-after.png"));
    results.push({ name: "3D", href: "#lab3d", targetId: "lab3d", clicked, before, after, metrics: await evaluate(c, metricsExpr("lab3d")), consoleErrors: consoleErrors(c.events, errorStart) });
  }

  const report = {
    ok: results.filter((x) => x.href !== null).every((x) => x.clicked !== false && x.metrics?.nav?.visible && x.metrics?.target?.visible && (x.consoleErrors || []).length === 0),
    cdp,
    url,
    viewport: { width, height },
    outDir,
    navLinks,
    results,
  };
  const manifest = path.join(outDir, "manifest.json");
  await writeFile(manifest, `${JSON.stringify(report, null, 2)}\n`);
  console.log(JSON.stringify({
    ok: report.ok,
    outDir,
    manifest,
    viewport: { width, height },
    destinations: results.map((x) => ({ name: x.name, href: x.href, clicked: x.clicked, navVisible: x.metrics?.nav?.visible, targetVisible: x.metrics?.target?.visible, controlsVisible: x.metrics?.controlsVisible, controlsTotal: x.metrics?.controlsTotal, targetTop: x.metrics?.target?.top ?? null, pageHeight: x.metrics?.pageHeight, consoleErrors: (x.consoleErrors || []).length, screenshotAfter: x.after })),
  }, null, 2));
  process.exitCode = report.ok ? 0 : 1;
} finally {
  try { c.ws.close(); } catch {}
  try { await fetch(`${cdp}/json/close/${target.id}`); } catch {}
}
