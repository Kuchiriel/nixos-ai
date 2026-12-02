#!/usr/bin/env node
// Mede a navegação do /lab na TV e simula, apenas no DOM da target,
// uma nav sticky + abertura de <details>. Não altera o source do /lab.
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
const beforePath = arg("--out-before", "/tmp/lab-viewport-before.png");
const afterPath = arg("--out-after", "/tmp/lab-viewport-after.png");
const targets = ["cenaNascer", "cenaVivo", "machAB", "machArch", "maquina", "galeria"];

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
      reject(new Error(`${method}: CDP timeout after 120s`));
    }, 120000);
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

async function screenshot(c, path) {
  const shot = await c.send("Page.captureScreenshot", { format: "png" });
  const png = Buffer.from(shot.data, "base64");
  await writeFile(path, png);
  return { path, bytes: png.length, sha256: createHash("sha256").update(png).digest("hex") };
}

const stateExpr = `(() => {
  const nav = document.getElementById('labNav');
  const ids = ${JSON.stringify(targets)};
  const controls = [...document.querySelectorAll('button,input,select,a[href]')];
  const inViewport = (el) => {
    const r = el.getBoundingClientRect();
    return r.bottom > 0 && r.right > 0 && r.top < innerHeight && r.left < innerWidth;
  };
  return {
    viewport: { width: innerWidth, height: innerHeight },
    scrollY,
    bodyHeight: document.documentElement.scrollHeight,
    controlsTotal: controls.length,
    controlsInViewport: null,
    nav: nav ? {
      rect: (() => { const r = nav.getBoundingClientRect(); return { top: r.top, bottom: r.bottom, left: r.left, right: r.right, width: r.width, height: r.height }; })(),
      position: getComputedStyle(nav).position,
      visible: inViewport(nav),
    } : null,
    targets: ids.map((id) => {
      const el = document.getElementById(id);
      if (!el) return { id, exists: false };
      const r = el.getBoundingClientRect();
      const details = el.closest ? el.closest('details') : null;
      return {
        id, exists: true,
        rect: { top: r.top, bottom: r.bottom, left: r.left, right: r.right, width: r.width, height: r.height },
        visible: inViewport(el),
        detailsOpen: details ? details.open : null,
        y: r.top + scrollY,
      };
    }),
  };
})()`;

async function clickRuntime(c, id) {
  return evaluate(c, `(() => { const a = document.querySelector('a[href="#${id}"]'); if (!a) return false; a.click(); return true; })()`);
}

async function clickInput(c, id) {
  const pos = await evaluate(c, `(() => {
    const a = document.querySelector('a[href="#${id}"]');
    if (!a) return null;
    a.scrollIntoView({ block: 'center', inline: 'center' });
    const r = a.getBoundingClientRect();
    return { x: r.left + r.width / 2, y: r.top + r.height / 2, w: r.width, h: r.height };
  })()`);
  if (!pos || pos.w <= 0 || pos.h <= 0) return false;
  await c.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: pos.x, y: pos.y });
  await c.send("Input.dispatchMouseEvent", { type: "mousePressed", x: pos.x, y: pos.y, button: "left", clickCount: 1 });
  await c.send("Input.dispatchMouseEvent", { type: "mouseReleased", x: pos.x, y: pos.y, button: "left", clickCount: 1 });
  return true;
}

const { target, created } = await openTarget();
const c = await connect(target.webSocketDebuggerUrl);
let exitCode = 0;
try {
  await c.send("Page.enable");
  await c.send("Runtime.enable");
  const loadedPromise = new Promise((resolve) => {
    const timer = setInterval(() => {
      if (c.events.some((e) => e.method === "Page.loadEventFired")) { clearInterval(timer); resolve(); }
    }, 50);
    setTimeout(() => { clearInterval(timer); resolve(); }, 15000);
  });
  await c.send("Page.navigate", { url });
  await loadedPromise;
  await new Promise((resolve) => setTimeout(resolve, 1200));
  stderr.write("progress loaded\n");

  const beforeInitial = await evaluate(c, stateExpr);
  const beforeShot = await screenshot(c, beforePath);
  const before = [];
  for (const id of targets) {
    stderr.write(`progress before=${id}\n`);
    await clickRuntime(c, id);
    await new Promise((resolve) => setTimeout(resolve, 180));
    const state = await evaluate(c, stateExpr);
    before.push({ id, navVisible: state.nav?.visible ?? false, targetVisible: state.targets.find((x) => x.id === id)?.visible ?? false, targetTop: state.targets.find((x) => x.id === id)?.rect.top ?? null, detailsOpen: state.targets.find((x) => x.id === id)?.detailsOpen ?? null, scrollY: state.scrollY });
  }

  stderr.write("progress before-clicks-done\n");
  await evaluate(c, `(() => {
    scrollTo(0, 0);
    const nav = document.getElementById('labNav');
    if (nav) {
      nav.dataset.proposalFixed = '1';
      nav.style.setProperty('position', 'fixed', 'important');
      nav.style.setProperty('top', '8px', 'important');
      nav.style.setProperty('left', '20px', 'important');
      nav.style.setProperty('right', '20px', 'important');
      nav.style.setProperty('z-index', '1000', 'important');
      nav.style.setProperty('background', '#0d1117', 'important');
      document.body.style.setProperty('padding-top', '114px', 'important');
    }
    for (const id of ${JSON.stringify(targets)}) {
      const el = document.getElementById(id);
      if (el) el.style.setProperty('scroll-margin-top', '120px', 'important');
    }
    if (nav) nav.addEventListener('click', (event) => {
      const a = event.target.closest?.('a[href^="#"]');
      if (!a) return;
      const el = document.getElementById(a.getAttribute('href').slice(1));
      const d = el?.closest?.('details');
      if (d) d.open = true;
    }, true);
    return true;
  })()`);
  await new Promise((resolve) => setTimeout(resolve, 150));

  const after = [];
  for (const id of targets) {
    stderr.write(`progress after=${id}\n`);
    const clicked = await clickInput(c, id);
    await new Promise((resolve) => setTimeout(resolve, 220));
    const state = await evaluate(c, stateExpr);
    const targetState = state.targets.find((x) => x.id === id);
    after.push({ id, clicked, navVisible: state.nav?.visible ?? false, targetVisible: targetState?.visible ?? false, targetTop: targetState?.rect.top ?? null, detailsOpen: targetState?.detailsOpen ?? null, scrollY: state.scrollY, controlsInViewport: state.controlsInViewport });
  }
  const afterState = await evaluate(c, stateExpr);
  const afterShot = await screenshot(c, afterPath);

  const result = {
    cdp,
    url,
    targets,
    beforeInitial,
    before,
    after,
    afterState,
    screenshots: { before: beforeShot, after: afterShot },
    proposed_patch: `#labNav { position: fixed !important; top: 8px !important; left: 20px !important; right: 20px !important; z-index: 1000 !important; background: #0d1117 !important; }\nbody { padding-top: 114px !important; }\n#cenaNascer,#cenaVivo,#machAB,#machArch,#maquina,#galeria { scroll-margin-top: 120px; }\n// antes do scroll: abrir details ancestral do alvo.`,
  };
  stdout.write(`${JSON.stringify(result, null, 2)}\n`);
} catch (err) {
  stderr.write(`lab-cdp-viewport-proposal: ${err?.stack || err}\n`);
  exitCode = 2;
} finally {
  try { c.ws.close(); } catch {}
  if (created) {
    try { await fetch(`${cdp}/json/close/${target.id}`); } catch {}
  }
}
process.exitCode = exitCode;
