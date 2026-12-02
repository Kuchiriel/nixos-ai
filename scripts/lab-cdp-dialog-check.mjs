#!/usr/bin/env node
// Diagnostica um botão que bloqueia o renderer via native dialog.
// Em vez de esperar indefinidamente por Runtime.evaluate, observa
// Page.javascriptDialogOpening, responde com Page.handleJavaScriptDialog e
// mede latência + efeito no localStorage. Não altera o source do /lab.
import { createHash } from "node:crypto";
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
// (medido 200). O argumento da CLI continua mandando.
const url = arg("--url", "http://127.0.0.1:5173/lab");
const buttonId = arg("--button-id", "abClear");
const beforePath = arg("--out-before", "/tmp/lab-dialog-before.png");
const afterPath = arg("--out-after", "/tmp/lab-dialog-after.png");
const accept = arg("--accept", "true") !== "false";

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
      clearTimeout(p.timer);
      if (msg.error) p.reject(new Error(`${p.method}: ${msg.error.message}`));
      else p.resolve(msg.result ?? {});
      return;
    }
    events.push(msg);
    if (msg.method === "Page.javascriptDialogOpening") {
      const n = ++id;
      const timer = setTimeout(() => pending.delete(n), 10000);
      pending.set(n, { resolve: () => {}, reject: () => {}, method: "Page.handleJavaScriptDialog", timer });
      ws.send(JSON.stringify({
        id: n,
        method: "Page.handleJavaScriptDialog",
        params: { accept },
      }));
    }
  });
  const send = (method, params = {}) => new Promise((resolve, reject) => {
    const n = ++id;
    const timer = setTimeout(() => {
      pending.delete(n);
      reject(new Error(`${method}: CDP timeout after 30s`));
    }, 30000);
    pending.set(n, { resolve, reject, method, timer });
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
    }, 10);
  });
  return { ws, send, waitEvent, events };
}

async function evaluate(c, expression) {
  const r = await c.send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true });
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
  return r.result?.value;
}

async function screenshot(c, path) {
  const shot = await c.send("Page.captureScreenshot", { format: "png" });
  const png = Buffer.from(shot.data, "base64");
  await writeFile(path, png);
  return { path, bytes: png.length, sha256: createHash("sha256").update(png).digest("hex") };
}

const storageExpr = `(() => Object.entries(localStorage).map(([key, value]) => {
  let entries = null;
  try { entries = Object.keys(JSON.parse(value)).length; } catch (e) {}
  return { key, bytes: value.length, entries };
}).sort((a, b) => a.key.localeCompare(b.key)))()`;

const { target, created } = await openTarget();
const c = await connect(target.webSocketDebuggerUrl);
let exitCode = 0;
try {
  await c.send("Page.enable");
  await c.send("Runtime.enable");
  const loaded = c.waitEvent("Page.loadEventFired", 15000);
  await c.send("Page.navigate", { url });
  await loaded;
  await new Promise((resolve) => setTimeout(resolve, 1200));

  const before = await evaluate(c, storageExpr);
  const beforeShot = await screenshot(c, beforePath);
  const clickSentAt = Date.now();
  const clickPromise = c.send("Runtime.evaluate", {
    expression: `document.getElementById(${JSON.stringify(buttonId)}).click()`,
    returnByValue: true,
  });
  const dialog = await c.waitEvent("Page.javascriptDialogOpening", 5000);
  const dialogAt = Date.now();
  if (!dialog) throw new Error("Page.javascriptDialogOpening não chegou em 5s");
  const clickResult = await clickPromise;
  const clickResolvedAt = Date.now();
  await new Promise((resolve) => setTimeout(resolve, 250));
  const after = await evaluate(c, storageExpr);
  const afterShot = await screenshot(c, afterPath);

  const beforeKeys = new Set(before.map((x) => x.key));
  const afterKeys = new Set(after.map((x) => x.key));
  const removed = [...beforeKeys].filter((k) => !afterKeys.has(k));
  const changed = before.filter((b) => {
    const a = after.find((x) => x.key === b.key);
    return a && (a.bytes !== b.bytes || a.entries !== b.entries);
  }).map((b) => b.key);

  const result = {
    cdp,
    url,
    buttonId,
    accept,
    dialog: {
      type: dialog.params?.type ?? null,
      message: dialog.params?.message ?? null,
      url: dialog.params?.url ?? null,
      hasBrowserHandler: dialog.params?.hasBrowserHandler ?? null,
      defaultPrompt: dialog.params?.defaultPrompt ?? null,
    },
    timings_ms: {
      dialog_after_click: dialogAt - clickSentAt,
      click_response_after_dialog_handled: clickResolvedAt - dialogAt,
      click_total: clickResolvedAt - clickSentAt,
    },
    storage: {
      before,
      after,
      removed_keys: removed,
      changed_keys: changed,
    },
    click_result: clickResult,
    screenshots: { before: beforeShot, after: afterShot },
  };
  stdout.write(`${JSON.stringify(result, null, 2)}\n`);
} catch (err) {
  stderr.write(`lab-cdp-dialog-check: ${err?.stack || err}\n`);
  exitCode = 2;
} finally {
  try { c.ws.close(); } catch {}
  if (created) {
    try { await fetch(`${cdp}/json/close/${target.id}`); } catch {}
  }
}
process.exitCode = exitCode;
