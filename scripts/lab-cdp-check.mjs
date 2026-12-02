#!/usr/bin/env node
// Validação real do /lab via Chrome DevTools Protocol.
// Node >=22 (WebSocket global). Não usa Playwright nem inventa screenshot:
// abre uma target HTTP, coleta erros de console/exceptions, mede o DOM/3D/2D
// e salva um PNG retornado pelo próprio Chromium.
import { writeFile } from "node:fs/promises";
import { argv, stderr, stdout } from "node:process";

function arg(name, fallback) {
  const i = argv.indexOf(name);
  return i >= 0 && argv[i + 1] ? argv[i + 1] : fallback;
}

const cdp = arg("--cdp", "http://127.0.0.1:9223").replace(/\/$/, "");
// MEDIDO 02/12: a porta :8091 (agent-hub standalone) esta MORTA desde a
// migracao do mission control para o Vite 5173 (0 listeners; as rotas da
// 8091 davam 000). A rota do lab no Vite e' http://127.0.0.1:5173/lab
// (medido 200). O --url continua mandando.
const url = arg("--url", "http://127.0.0.1:5173/lab");
const out = arg("--out", "/tmp/lab-cdp.png");
const settleMs = Number(arg("--settle-ms", "5000"));

async function httpMetric() {
  const t0 = performance.now();
  const r = await fetch(url);
  const b = await r.arrayBuffer();
  return {
    status: r.status,
    bytes: b.byteLength,
    ms: Math.round((performance.now() - t0) * 10) / 10,
  };
}

async function openTarget() {
  const list = await fetch(`${cdp}/json/list`).then((r) => r.json());
  const existing = list.find((t) => t.type === "page" && t.url === url);
  if (existing) return { target: existing, created: false };
  const r = await fetch(`${cdp}/json/new?${encodeURIComponent(url)}`, { method: "PUT" });
  if (!r.ok) throw new Error(`json/new HTTP ${r.status}: ${await r.text()}`);
  return { target: await r.json(), created: true };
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
    if (msg.id) {
      const p = pending.get(msg.id);
      if (!p) return;
      pending.delete(msg.id);
      if (msg.error) p.reject(new Error(`${p.method}: ${msg.error.message}`));
      else p.resolve(msg.result ?? {});
      return;
    }
    events.push(msg);
  });
  const send = (method, params = {}) => new Promise((resolve, reject) => {
    const n = ++id;
    pending.set(n, { resolve, reject, method });
    ws.send(JSON.stringify({ id: n, method, params }));
  });
  const waitEvent = (method, timeoutMs) => new Promise((resolve) => {
    const started = Date.now();
    const timer = setInterval(() => {
      const hit = events.find((e) => e.method === method);
      if (hit || Date.now() - started >= timeoutMs) {
        clearInterval(timer);
        resolve(hit ?? null);
      }
    }, 50);
  });
  return { ws, send, waitEvent, events };
}

const consoleErrors = [];
let exitCode = 0;
const http = await httpMetric();
const { target, created } = await openTarget();
const c = await connect(target.webSocketDebuggerUrl);

try {
  await c.send("Page.enable");
  await c.send("Runtime.enable");
  await c.send("Log.enable");
  await c.send("Console.enable");
  const loaded = c.waitEvent("Page.loadEventFired", 15000);
  await c.send("Page.navigate", { url });
  await loaded;
  await new Promise((resolve) => setTimeout(resolve, settleMs));

  const expression = `(() => ({
    readyState: document.readyState,
    title: document.title,
    ssrLabNascer: !!document.getElementById("labNascer"),
    ssrMachArch: !!document.getElementById("machArch"),
    labNascerTextLen: (document.getElementById("labNascer")?.innerText || "").length,
    machArchTextLen: (document.getElementById("machArch")?.innerText || "").length,
    machStages: (window.MACH_STAGES || []).length,
    pickables: typeof window.lab3d?.count === "function" ? window.lab3d.count() : 0,
    archSerie: (window.MACH_ARCH?.serie || []).length,
    archMedidos: (window.MACH_ARCH?.medidos || []).length,
    canvases: document.querySelectorAll("canvas").length,
    bodyTextLen: (document.body?.innerText || "").length
  }))()`;
  const evaluated = await c.send("Runtime.evaluate", {
    expression,
    returnByValue: true,
    awaitPromise: true,
  });
  if (evaluated.exceptionDetails) {
    throw new Error(`Runtime.evaluate: ${evaluated.exceptionDetails.text}`);
  }
  const metrics = evaluated.result?.value ?? {};

  for (const e of c.events) {
    if (e.method === "Runtime.exceptionThrown") {
      const d = e.params?.exceptionDetails ?? {};
      consoleErrors.push({
        kind: "exception",
        text: d.exception?.description || d.text || "unknown",
        url: d.url || d.exception?.url || null,
        line: d.lineNumber ?? null,
      });
    } else if (e.method === "Log.entryAdded" && e.params?.entry?.level === "error") {
      consoleErrors.push({
        kind: "log",
        text: e.params.entry.text,
        url: e.params.entry.url || null,
        source: e.params.entry.source || null,
      });
    } else if (e.method === "Runtime.consoleAPICalled" && e.params?.type === "error") {
      consoleErrors.push({
        kind: "console",
        text: e.params.args?.map((a) => a.value ?? a.description ?? "").join(" ") || "console.error",
      });
    }
  }

  const shot = await c.send("Page.captureScreenshot", { format: "png" });
  const png = Buffer.from(shot.data, "base64");
  await writeFile(out, png);

  const result = {
    cdp,
    url,
    targetId: target.id,
    targetCreated: created,
    http,
    metrics,
    consoleErrors,
    screenshot: { path: out, bytes: png.length },
  };
  stdout.write(`${JSON.stringify(result, null, 2)}\n`);

  const pass =
    http.status === 200 &&
    metrics.readyState === "complete" &&
    metrics.ssrLabNascer === true &&
    metrics.ssrMachArch === true &&
    metrics.machStages === 52 &&
    metrics.pickables === 54 &&
    metrics.archSerie >= 3 &&
    metrics.archMedidos >= 10 &&
    metrics.canvases >= 1 &&
    png.length > 1000 &&
    consoleErrors.length === 0;
  exitCode = pass ? 0 : 1;
} catch (err) {
  stderr.write(`lab-cdp-check: ${err?.stack || err}\n`);
  exitCode = 2;
} finally {
  try { c.ws.close(); } catch {}
  if (created) {
    try { await fetch(`${cdp}/json/close/${target.id}`); } catch {}
  }
}
process.exitCode = exitCode;
