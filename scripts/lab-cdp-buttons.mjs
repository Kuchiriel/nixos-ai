#!/usr/bin/env node
// Auditoria visual/interativa do /lab via Chrome DevTools Protocol.
// Lista controles visíveis, clica botões/inputs habilitados com
// Input.dispatchMouseEvent e mede mudança de estado + erros de console.
// Não altera o source do /lab; só marca elementos temporariamente para o teste.
import { createHash } from "node:crypto";
import { writeFile } from "node:fs/promises";
import { argv, stderr, stdout } from "node:process";

function arg(name, fallback) {
  const i = argv.indexOf(name);
  return i >= 0 && argv[i + 1] ? argv[i + 1] : fallback;
}
const cdp = arg("--cdp", "http://127.0.0.1:9223").replace(/\/$/, "");
const url = arg("--url", "http://127.0.0.1:8091/lab");
const outBefore = arg("--out-before", "/tmp/lab-buttons-before.png");
const outAfter = arg("--out-after", "/tmp/lab-buttons-after.png");
const settleMs = Number(arg("--settle-ms", "4000"));
const clickDelayMs = Number(arg("--click-delay-ms", "250"));
const dryRun = argv.includes("--dry-run");
const selfTest = argv.includes("--self-test");
const uniqueOnly = argv.includes("--unique-only");
const onlyIndexRaw = arg("--only-index", "");
const onlyIndex = onlyIndexRaw === "" ? null : Number(onlyIndexRaw);
const onlyKey = arg("--only-key", "");
const clickMethod = arg("--method", "runtime");
const VOTE_SIGNATURES = new Set([
  "sig:BUTTON:← A melhor",
  "sig:BUTTON:empate",
  "sig:BUTTON:B melhor →",
]);
if (!new Set(["runtime", "input"]).has(clickMethod)) {
  stderr.write(`lab-cdp-buttons: --method invalido: ${clickMethod}\n`);
  process.exit(2);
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
        params: { accept: true },
      }));
    }
  });
  const send = (method, params = {}) => new Promise((resolve, reject) => {
    const n = ++id;
    const timer = setTimeout(() => {
      pending.delete(n);
      reject(new Error(`${method}: CDP timeout after 60s`));
    }, 60000);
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
    }, 50);
  });
  return { ws, send, waitEvent, events };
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

async function evaluate(c, expression) {
  const r = await c.send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true });
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
  return r.result?.value;
}

function withControl(baseKey, occurrence, body) {
  return `(() => {
    const all = [...document.querySelectorAll('button,input,select,a[href]')];
    const counts = {};
    let found = null;
    for (const el of all) {
      const text = (el.textContent || el.value || el.getAttribute('aria-label') || el.title || '').trim().replace(/\\s+/g, ' ').slice(0, 160);
      const key = el.id ? 'id:' + el.id : 'sig:' + el.tagName + ':' + text;
      const n = counts[key] || 0;
      counts[key] = n + 1;
      if (key === ${JSON.stringify(baseKey)} && n === ${Number(occurrence)}) { found = el; break; }
    }
    if (!found) return { missing: true };
    ${body}
  })()`;
}

function runtimeClickExpression(baseKey, occurrence) {
  return withControl(baseKey, occurrence, `
    const details = found.closest?.('details');
    if (details) details.open = true;
    const visible = typeof found.checkVisibility === 'function'
      ? found.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true })
      : true;
    if (!visible) return { status: 'hiddenAtClick', x: 0, y: 0 };
    const state = () => ({
      activeId: document.activeElement?.id || null,
      value: found.value ?? null,
      checked: found.checked ?? null,
      className: String(found.className || ''),
      ariaPressed: found.getAttribute('aria-pressed'),
      ariaExpanded: found.getAttribute('aria-expanded'),
      text: (found.textContent || found.value || '').trim().replace(/\\s+/g, ' ').slice(0, 160),
      context: (found.parentElement?.textContent || '').trim().replace(/\\s+/g, ' ').slice(0, 600),
    });
    const before = state();
    const clickStartedAt = performance.now();
    found.click();
    const clickMs = performance.now() - clickStartedAt;
    const after = state();
    return { status: 'clicked', x: 0, y: 0, before, after, clickMs };
  `);
}

async function openBlankTarget() {
  const r = await fetch(`${cdp}/json/new?about:blank`, { method: "PUT" });
  if (!r.ok) throw new Error(`json/new blank HTTP ${r.status}: ${await r.text()}`);
  return r.json();
}

async function closeTarget(targetId) {
  try { await fetch(`${cdp}/json/close/${targetId}`); } catch {}
}

async function retryWithFreshTarget(operation, attempts = 2) {
  let initialOutcome = null;
  let initialError = null;
  const targetIds = [];
  for (let attempt = 0; attempt < attempts; attempt++) {
    try {
      const value = await operation(attempt);
      return {
        ...value,
        outcome: value.outcome || "clicked",
        initial_outcome: initialOutcome,
        initial_error: initialError,
        retried: initialOutcome !== null,
        attempts: attempt + 1,
        target_ids: targetIds,
      };
    } catch (err) {
      initialOutcome = "timeout";
      initialError = String(err?.message || err);
      if (attempt + 1 >= attempts) {
        return {
          outcome: "timeout_after_retry",
          initial_outcome: initialOutcome,
          initial_error: initialError,
          retried: true,
          attempts: attempt + 1,
          target_ids: targetIds,
        };
      }
    }
  }
  throw new Error("retryWithFreshTarget sem resultado");
}

async function runSelfTest() {
  const fixtureScript = `document.getElementById('slow').addEventListener('click',()=>{const end=performance.now()+120;while(performance.now()<end);});`;
  const fixture = `<!doctype html><meta charset="utf-8"><title>lab-cdp-buttons fixture</title>
<details id="fixture-details"><summary>fixture</summary><button id="hidden">hidden fixture button</button></details>
<button id="slow">slow fixture button</button><script id="fixture-source">${fixtureScript}</script>`;
  const fixtureUrl = `data:text/html;charset=utf-8,${encodeURIComponent(fixture)}`;
  const cases = [];
  const record = (name, passed, details = {}) => cases.push({ name, rc: passed ? 0 : 1, passed, ...details });

  const fixtureTarget = await openBlankTarget();
  const fc = await connect(fixtureTarget.webSocketDebuggerUrl);
  try {
    await fc.send("Page.enable");
    await fc.send("Runtime.enable");
    const loaded = fc.waitEvent("Page.loadEventFired", 10000);
    await fc.send("Page.navigate", { url: fixtureUrl });
    await loaded;

    const hiddenSnap = await evaluate(fc, runtimeClickExpression("id:hidden", 0));
    const sourceUnchanged = await evaluate(fc, `document.getElementById('fixture-source').textContent === ${JSON.stringify(fixtureScript)}`);
    const detailsOpen = await evaluate(fc, `document.getElementById('fixture-details').open === true`);
    record("opens_ancestor_details", hiddenSnap?.status === "clicked" && detailsOpen && sourceUnchanged, {
      status: hiddenSnap?.status || null,
      details_open: detailsOpen,
      source_unchanged: sourceUnchanged,
      click_ms: hiddenSnap?.clickMs ?? null,
    });

    const outerStartedAt = performance.now();
    const slowSnap = await evaluate(fc, runtimeClickExpression("id:slow", 0));
    const outerMs = performance.now() - outerStartedAt;
    record("reports_action_ms_separately", slowSnap?.status === "clicked" && slowSnap?.clickMs >= 100 && slowSnap?.clickMs < 5000 && outerMs >= slowSnap?.clickMs, {
      action_ms: slowSnap?.clickMs ?? null,
      outer_ms: Math.round(outerMs * 1000) / 1000,
    });
  } finally {
    try { fc.ws.close(); } catch {}
    await closeTarget(fixtureTarget.id);
  }

  const targetIds = [];
  const retryProof = await retryWithFreshTarget(async (attempt) => {
    const target = await openBlankTarget();
    targetIds.push(target.id);
    if (attempt === 0) {
      await closeTarget(target.id);
      throw new Error("controlled timeout");
    }
    await closeTarget(target.id);
    return { outcome: "clicked", target_id: target.id };
  }, 2);
  record("retry_uses_fresh_target_and_preserves_initial_outcome", retryProof.initial_outcome === "timeout" && retryProof.outcome === "clicked" && retryProof.retried === true && targetIds.length === 2 && targetIds[0] !== targetIds[1], { ...retryProof, target_ids: targetIds });

  const result = { ok: cases.every((x) => x.passed), cases };
  stdout.write(`${JSON.stringify(result, null, 2)}\n`);
  return result.ok ? 0 : 1;
}

async function screenshot(c, path) {
  const shot = await c.send("Page.captureScreenshot", { format: "png" });
  const png = Buffer.from(shot.data, "base64");
  await writeFile(path, png);
  return {
    path,
    bytes: png.length,
    sha256: createHash("sha256").update(png).digest("hex"),
  };
}

if (selfTest) {
  process.exitCode = await runSelfTest();
} else {
const { target, created } = await openTarget();
const c = await connect(target.webSocketDebuggerUrl);
let exitCode = 0;
try {
  await c.send("Page.enable");
  await c.send("Runtime.enable");
  await c.send("Log.enable");
  await c.send("Console.enable");
  const loaded = c.waitEvent("Page.loadEventFired", 15000);
  await c.send("Page.navigate", { url });
  await loaded;
  await new Promise((resolve) => setTimeout(resolve, settleMs));

  const controls = await evaluate(c, `(() => {
    const els = [...document.querySelectorAll('button,input,select,a[href]')];
    const counts = {};
    return els.map((el, index) => {
      const r = el.getBoundingClientRect();
      const s = getComputedStyle(el);
      const visible = (r.width > 0 && r.height > 0) && s.display !== 'none' && s.visibility !== 'hidden' && Number(s.opacity) > 0;
      const text = (el.textContent || el.value || el.getAttribute('aria-label') || el.title || '').trim().replace(/\\s+/g, ' ').slice(0, 160);
      const baseKey = el.id ? 'id:' + el.id : 'sig:' + el.tagName + ':' + text;
      const occurrence = counts[baseKey] || 0;
      counts[baseKey] = occurrence + 1;
      return {
        index,
        baseKey,
        occurrence,
        tag: el.tagName,
        id: el.id || null,
        className: String(el.className || '').slice(0, 160),
        type: el.getAttribute('type') || null,
        text,
        href: el.tagName === 'A' ? el.getAttribute('href') : null,
        visible,
        disabled: !!el.disabled || el.getAttribute('aria-disabled') === 'true',
        rect: { x: r.x, y: r.y, width: r.width, height: r.height },
        inViewport: r.bottom > 0 && r.right > 0 && r.top < innerHeight && r.left < innerWidth,
      };
    });
  })()`);

  const beforeShot = await screenshot(c, outBefore);
  const errorsBefore = consoleErrors(c.events);
  const results = [];
  const clickableCandidates = controls.filter((x) => x.visible && !x.disabled && x.tag !== "A" && x.tag !== "SELECT" && x.type !== "hidden" && x.type !== "submit").filter((x) => (onlyIndex === null || x.index === onlyIndex) && (onlyKey === "" || x.baseKey === onlyKey));
  const seenSignatures = new Set();
  const clickable = uniqueOnly
    ? clickableCandidates.filter((x) => {
        if (seenSignatures.has(x.baseKey)) return false;
        seenSignatures.add(x.baseKey);
        return true;
      })
    : clickableCandidates;

  if (!dryRun) {
    for (const item of clickable) {
      stderr.write(`progress index=${item.index} id=${item.id || ""} text=${JSON.stringify(item.text.slice(0, 50))} total=${clickable.length}\n`);
      const errorStart = c.events.length;
      let click = { ok: false, x: null, y: null, error: null };
      if (clickMethod === "runtime") {
        try {
          if (VOTE_SIGNATURES.has(item.baseKey) && item.occurrence > 0) {
            results.push({ ...item, outcome: "duplicateRepresentativeSkipped", click, responded: false, stateBefore: null, stateAfter: null, errors: [] });
            continue;
          }
          const snap = await evaluate(c, runtimeClickExpression(item.baseKey, item.occurrence));
          if (snap?.missing) {
            results.push({ ...item, outcome: "missingAtClick", click, responded: false, stateBefore: null, stateAfter: null, errors: [] });
          } else if (snap?.status === "hiddenAtClick") {
            results.push({ ...item, outcome: "hiddenAtClick", click, responded: false, stateBefore: null, stateAfter: null, errors: [] });
          } else {
            click = { ok: true, x: snap.x, y: snap.y, method: "runtime", error: null };
            results.push({
              ...item,
              outcome: "clicked",
              click,
              responded: JSON.stringify(snap.before) !== JSON.stringify(snap.after),
              action_ms: snap.clickMs,
              stateBefore: snap.before,
              stateAfter: snap.after,
              errors: consoleErrors(c.events, errorStart),
            });
          }
        } catch (err) {
          results.push({ ...item, outcome: "error", click, responded: false, stateBefore: null, stateAfter: null, errors: consoleErrors(c.events, errorStart), error: String(err?.message || err) });
        }
        continue;
      }
      try {
        const pos = await evaluate(c, withControl(item.baseKey, item.occurrence, `
          const details = found.closest?.('details');
          if (details) details.open = true;
          ${clickMethod === "input" ? "found.scrollIntoView({ block: 'center', inline: 'center' });" : ""}
          const r = found.getBoundingClientRect();
          return { missing: false, x: r.left + r.width / 2, y: r.top + r.height / 2, w: r.width, h: r.height };
        `));
        if (pos?.missing) {
          results.push({ ...item, outcome: "missingAtClick", click, responded: false, stateBefore: null, stateAfter: null, errors: [] });
          continue;
        }
        if (!pos || pos.w <= 0 || pos.h <= 0) {
          results.push({ ...item, outcome: "hiddenAtClick", click, responded: false, stateBefore: null, stateAfter: null, errors: [] });
          continue;
        }
        click = { ok: true, x: pos.x, y: pos.y, method: clickMethod, error: null };
        const stateBefore = await evaluate(c, withControl(item.baseKey, item.occurrence, `
          return {
            activeId: document.activeElement?.id || null,
            value: found.value ?? null,
            checked: found.checked ?? null,
            className: String(found.className || ''),
            ariaPressed: found.getAttribute('aria-pressed'),
            ariaExpanded: found.getAttribute('aria-expanded'),
            text: (found.textContent || found.value || '').trim().replace(/\\s+/g, ' ').slice(0, 160),
            context: (found.parentElement?.textContent || '').trim().replace(/\\s+/g, ' ').slice(0, 600),
          };
        `));
        const actionStartedAt = performance.now();
        if (clickMethod === "runtime") {
          await evaluate(c, withControl(item.baseKey, item.occurrence, `found.click(); return true;`));
        } else {
          await c.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: pos.x, y: pos.y });
          await c.send("Input.dispatchMouseEvent", { type: "mousePressed", x: pos.x, y: pos.y, button: "left", clickCount: 1 });
          await c.send("Input.dispatchMouseEvent", { type: "mouseReleased", x: pos.x, y: pos.y, button: "left", clickCount: 1 });
        }
        await new Promise((resolve) => setTimeout(resolve, clickDelayMs));
        const actionMs = performance.now() - actionStartedAt;
        const stateAfter = await evaluate(c, withControl(item.baseKey, item.occurrence, `
          return {
            activeId: document.activeElement?.id || null,
            value: found.value ?? null,
            checked: found.checked ?? null,
            className: String(found.className || ''),
            ariaPressed: found.getAttribute('aria-pressed'),
            ariaExpanded: found.getAttribute('aria-expanded'),
            text: (found.textContent || found.value || '').trim().replace(/\\s+/g, ' ').slice(0, 160),
            context: (found.parentElement?.textContent || '').trim().replace(/\\s+/g, ' ').slice(0, 600),
          };
        `));
        results.push({
          ...item,
          outcome: "clicked",
          click,
          responded: JSON.stringify(stateBefore) !== JSON.stringify(stateAfter),
          action_ms: actionMs,
          stateBefore,
          stateAfter,
          errors: consoleErrors(c.events, errorStart),
        });
      } catch (err) {
        results.push({ ...item, outcome: "error", click, responded: false, stateBefore: null, stateAfter: null, errors: consoleErrors(c.events, errorStart), error: String(err?.message || err) });
      }
    }
  }

  const controlsAfter = await evaluate(c, `(() => {
    const els = [...document.querySelectorAll('button,input,select,a[href]')];
    const counts = {};
    return els.map((el, index) => {
      const r = el.getBoundingClientRect();
      const s = getComputedStyle(el);
      const visible = (r.width > 0 && r.height > 0) && s.display !== 'none' && s.visibility !== 'hidden' && Number(s.opacity) > 0;
      const text = (el.textContent || el.value || el.getAttribute('aria-label') || el.title || '').trim().replace(/\\s+/g, ' ').slice(0, 160);
      const baseKey = el.id ? 'id:' + el.id : 'sig:' + el.tagName + ':' + text;
      const occurrence = counts[baseKey] || 0;
      counts[baseKey] = occurrence + 1;
      return { index, baseKey, occurrence, tag: el.tagName, id: el.id || null, text, visible };
    });
  })()`);
  const afterShot = await screenshot(c, outAfter);
  const errorsAfter = consoleErrors(c.events);
  const visible = controls.filter((x) => x.visible);
  const visibleClickable = clickable;
  const clicked = results.filter((x) => x.outcome === "clicked");
  const skippedHidden = results.filter((x) => x.outcome === "hiddenAtClick");
  const skippedMissing = results.filter((x) => x.outcome === "missingAtClick");
  const skippedDuplicates = results.filter((x) => x.outcome === "duplicateRepresentativeSkipped");
  const responded = results.filter((x) => x.responded);
  const errored = results.filter((x) => x.outcome === "error" || x.errors.length);
  const actionTimes = results.map((x) => x.action_ms).filter((x) => Number.isFinite(x));
  const report = {
    cdp,
    url,
    dryRun,
    clickMethod,
    counts: {
      total: controls.length,
      visible: visible.length,
      hidden: controls.length - visible.length,
      visibleClickableCandidates: clickableCandidates.length,
      visibleClickable: visibleClickable.length,
      duplicateSignaturesSkipped: clickableCandidates.length - visibleClickable.length,
      attempted: results.length,
      clicked: clicked.length,
      skippedHiddenAtClick: skippedHidden.length,
      skippedMissingAtClick: skippedMissing.length,
      skippedDuplicateRepresentative: skippedDuplicates.length,
      responded: responded.length,
      unchanged: clicked.length - responded.length,
      errored: errored.length,
      consoleErrorsBefore: errorsBefore.length,
      consoleErrorsAfter: errorsAfter.length,
      javascriptDialogsHandled: c.events.filter((e) => e.method === "Page.javascriptDialogOpening").length,
      max_action_ms: actionTimes.length ? Math.max(...actionTimes) : null,
      slow_actions_over_5s: actionTimes.filter((x) => x > 5000).length,
      linksVisible: visible.filter((x) => x.tag === "A").length,
      inputsVisible: visible.filter((x) => x.tag === "INPUT").length,
      buttonsVisible: visible.filter((x) => x.tag === "BUTTON").length,
    },
    screenshots: { before: beforeShot, after: afterShot },
    controls,
    controlsAfter,
    results,
    consoleErrors: { before: errorsBefore, after: errorsAfter },
  };
  stdout.write(`${JSON.stringify(report, null, 2)}\n`);
  if (errored.length > 0) exitCode = 1;
} catch (err) {
  stderr.write(`lab-cdp-buttons: ${err?.stack || err}\n`);
  exitCode = 2;
} finally {
  try { c.ws.close(); } catch {}
  if (created) {
    try { await fetch(`${cdp}/json/close/${target.id}`); } catch {}
  }
}
process.exitCode = exitCode;
}
