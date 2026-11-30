#!/usr/bin/env node
// Orquestrador canônico da bateria completa lab-cdp-buttons.
// Uma target nova por assinatura; timeout abre outra target e preserva
// initial_outcome/retried=true. Screenshots e erros de cada caso são mantidos.
import { spawn } from "node:child_process";
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { retryWithFreshTarget } from "./lab-cdp-retry.mjs";

function arg(name, fallback) {
  const i = process.argv.indexOf(name);
  return i >= 0 && process.argv[i + 1] ? process.argv[i + 1] : fallback;
}
const cdp = arg("--cdp", "http://127.0.0.1:9223").replace(/\/$/, "");
const url = arg("--url", "http://127.0.0.1:8091/lab");
const settleMs = Number(arg("--settle-ms", "3000"));
const attempts = Number(arg("--attempts", "2"));
const timeoutMs = Number(arg("--timeout-ms", "35000"));
const out = arg("--out", "/tmp/lab-cdp-buttons-full.json");
const workDir = arg("--work-dir", "/tmp/lab-cdp-buttons-full");
const onlyKey = arg("--only-key", "");
const injectTimeoutFirst = process.argv.includes("--inject-timeout-first");
const childScript = path.join(path.dirname(fileURLToPath(import.meta.url)), "lab-cdp-buttons.mjs");

async function closeLabTargets() {
  try {
    const targets = await fetch(`${cdp}/json/list`).then((r) => r.json());
    const closed = [];
    for (const target of targets) {
      if (target.type === "page" && target.url === url) {
        try {
          await fetch(`${cdp}/json/close/${target.id}`);
          closed.push(target.id);
        } catch {}
      }
    }
    return closed;
  } catch {
    return [];
  }
}

function runChild(args) {
  return new Promise((resolve) => {
    const child = spawn(process.execPath, [childScript, ...args], {
      stdio: ["ignore", "pipe", "pipe"],
    });
    let stdout = "";
    let stderr = "";
    let timedOut = false;
    child.stdout.on("data", (chunk) => { stdout += chunk; });
    child.stderr.on("data", (chunk) => { stderr += chunk; });
    const timer = setTimeout(() => {
      timedOut = true;
      child.kill("SIGTERM");
    }, timeoutMs);
    child.on("close", (code) => {
      clearTimeout(timer);
      resolve({ code, stdout, stderr, timedOut });
    });
  });
}

await mkdir(workDir, { recursive: true });
const dryRecord = await retryWithFreshTarget(async () => {
  await closeLabTargets();
  const dry = await runChild([
    "--cdp", cdp, "--url", url, "--settle-ms", String(settleMs), "--dry-run",
    "--out-before", path.join(workDir, "dry-before.png"),
    "--out-after", path.join(workDir, "dry-after.png"),
  ]);
  if (dry.timedOut) {
    const error = new Error(`dry timeout after ${timeoutMs}ms`);
    error.outcome = "timeout";
    error.details = { stderr: dry.stderr.slice(-500) };
    throw error;
  }
  let report;
  try {
    report = JSON.parse(dry.stdout);
  } catch (error) {
    const wrapped = new Error(`dry process error: ${error}`);
    wrapped.outcome = "process_error";
    wrapped.details = { child_rc: dry.code, stderr: dry.stderr.slice(-500) };
    throw wrapped;
  }
  if (dry.code !== 0) {
    const error = new Error(`dry child rc=${dry.code}`);
    error.outcome = "process_error";
    error.details = { child_rc: dry.code, stderr: dry.stderr.slice(-500) };
    throw error;
  }
  return { outcome: "clicked", report };
}, attempts);
if (dryRecord.outcome !== "clicked" || !dryRecord.report) {
  console.error(JSON.stringify({ error: "dry_run_failed", dry: dryRecord }, null, 2));
  process.exit(2);
}
const dryReport = dryRecord.report;
const clickable = dryReport.controls.filter((x) => x.visible && !x.disabled && x.tag !== "A" && x.tag !== "SELECT" && !["hidden", "submit"].includes(x.type));
const unique = [];
const seen = new Set();
for (const control of clickable) {
  if (seen.has(control.baseKey)) continue;
  seen.add(control.baseKey);
  unique.push(control);
}
const selected = onlyKey ? unique.filter((x) => x.baseKey === onlyKey) : unique;

const runs = [];
for (let index = 0; index < selected.length; index++) {
  const control = selected[index];
  const number = String(index + 1).padStart(3, "0");
  const before = path.join(workDir, `${number}-before.png`);
  const after = path.join(workDir, `${number}-after.png`);
  const closedBeforeAttempt = [];
  const record = await retryWithFreshTarget(async (attempt) => {
    closedBeforeAttempt.push(...(await closeLabTargets()));
    if (injectTimeoutFirst && index === 0 && attempt === 0) {
      const error = new Error("controlled production timeout");
      error.outcome = "timeout";
      error.details = { injected: true, target_fresh_on_retry: true };
      throw error;
    }
    const child = await runChild([
      "--cdp", cdp, "--url", url, "--settle-ms", String(settleMs), "--click-delay-ms", "0",
      "--method", "runtime", "--unique-only", "--only-key", control.baseKey,
      "--out-before", before, "--out-after", after,
    ]);
    if (child.timedOut) {
      const error = new Error(`timeout after ${timeoutMs}ms`);
      error.outcome = "timeout";
      error.details = { child_rc: child.code, stderr: child.stderr.slice(-500) };
      throw error;
    }
    let report;
    try {
      report = JSON.parse(child.stdout);
    } catch (error) {
      const wrapped = new Error(`process error: ${error}`);
      wrapped.outcome = "process_error";
      wrapped.details = { child_rc: child.code, stderr: child.stderr.slice(-500) };
      throw wrapped;
    }
    const result = report.results?.[0];
    if (!result) {
      const error = new Error("missing_result");
      error.outcome = "missing_result";
      error.details = {
        target_id: report.target_id || null,
        before: report.screenshots?.before || null,
        after: report.screenshots?.after || null,
        child_rc: child.code,
        stderr: child.stderr.slice(-500),
      };
      throw error;
    }
    if (result.outcome !== "clicked") {
      const error = new Error(`non-click outcome: ${result.outcome}`);
      error.outcome = result.outcome || "missing_result";
      error.details = {
        result,
        target_id: report.target_id || null,
        before: report.screenshots?.before || null,
        after: report.screenshots?.after || null,
        child_rc: child.code,
        stderr: child.stderr.slice(-500),
      };
      throw error;
    }
    return {
      outcome: result.outcome || "missing_result",
      responded: Boolean(result.responded),
      action_ms: result.action_ms ?? null,
      errors: result.errors || [],
      error: result.error || null,
      target_id: report.target_id || null,
      before: report.screenshots?.before || null,
      after: report.screenshots?.after || null,
      child_rc: child.code,
    };
  }, attempts);
  runs.push({
    key: control.baseKey,
    tag: control.tag,
    text: control.text,
    ...record,
    closed_before_attempts: closedBeforeAttempt,
  });
  process.stderr.write(`progress ${index + 1}/${selected.length} key=${control.baseKey} outcome=${record.outcome}\n`);
}

await closeLabTargets();
const actions = runs.map((r) => r.action_ms).filter((x) => Number.isFinite(x));
const summary = {
  ok: runs.length === selected.length
    && runs.every((r) => r.outcome === "clicked")
    && runs.every((r) => !r.errors.length && !r.error),
  enumerated: dryReport.counts.total,
  visible: dryReport.counts.visible,
  hidden: dryReport.counts.hidden,
  injected_timeout_first: injectTimeoutFirst,
  dry_retried: Boolean(dryRecord.retried),
  dry_initial_outcome: dryRecord.initial_outcome,
  clickable_candidates: clickable.length,
  unique_signatures: unique.length,
  selected_signatures: selected.length,
  completed: runs.filter((r) => r.outcome === "clicked").length,
  retries: runs.filter((r) => r.retried).length,
  timeouts: runs.filter((r) => r.outcome.startsWith("timeout")).length,
  process_errors: runs.filter((r) => r.outcome === "process_error").length,
  errors: runs.filter((r) => (r.errors?.length || 0) || r.error).length,
  responded: runs.filter((r) => r.responded).length,
  unchanged: runs.filter((r) => r.outcome === "clicked" && !r.responded).length,
  actions_within_5s: actions.filter((x) => x <= 5000).length,
  actions_over_5s: actions.filter((x) => x > 5000).length,
  max_action_ms: actions.length ? Math.max(...actions) : null,
  runs,
};
await writeFile(out, `${JSON.stringify(summary, null, 2)}\n`);
console.log(JSON.stringify({ ...summary, runs: undefined }, null, 2));
process.exitCode = summary.ok ? 0 : 1;
