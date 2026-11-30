#!/usr/bin/env node
// Checker fail-closed da regressão visual 1080p do /lab.
import { spawn } from "node:child_process";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const repo = path.resolve(here, "..");
const baselinePath = process.argv[2] || path.join(repo, "docs/lab-cdp-owner-visual-2026-11-30.json");
const outPath = process.argv[3] || "/tmp/lab-cdp-visual-regression.json";
const workDir = process.argv[4] || `/tmp/lab-cdp-visual-regression-${Date.now()}`;

function runOwnerVisualAttempt() {
  return new Promise((resolve) => {
    const child = spawn(process.execPath, [path.join(here, "lab-cdp-owner-visual.mjs"), workDir], {
      stdio: ["ignore", "pipe", "pipe"],
    });
    let stdout = "";
    let stderr = "";
    child.stdout.on("data", (chunk) => { stdout += chunk; });
    child.stderr.on("data", (chunk) => { stderr += chunk; });
    const timer = setTimeout(() => child.kill("SIGTERM"), 240000);
    child.on("close", (code) => {
      clearTimeout(timer);
      resolve({ code, stdout, stderr });
    });
  });
}

async function runOwnerVisualWithRetry(attempts = 3) {
  let last = null;
  for (let attempt = 1; attempt <= attempts; attempt++) {
    last = await runOwnerVisualAttempt();
    if (last.code === 0) return { ...last, attempt };
    await new Promise((resolve) => setTimeout(resolve, 1000));
  }
  return { ...last, attempt: attempts };
}

await mkdir(workDir, { recursive: true });
const baseline = JSON.parse(await readFile(baselinePath, "utf8"));
const owner = await runOwnerVisualWithRetry();
if (owner.code !== 0) {
  console.error(JSON.stringify({ error: "owner_visual_failed", code: owner.code, stderr: owner.stderr.slice(-1000) }, null, 2));
  process.exit(2);
}
const current = JSON.parse(await readFile(path.join(workDir, "manifest.json"), "utf8"));
const baselineResults = baseline.results.filter((x) => x.href);
const currentResults = current.results.filter((x) => x.href);
const checks = [];

for (const base of baselineResults) {
  const now = currentResults.find((x) => x.href === base.href);
  const is3d = base.href === "#lab3d";
  const topMin = is3d ? 240 : 108;
  const topMax = is3d ? 310 : 140;
  const top = now?.metrics?.target?.top ?? null;
  const consoleErrors = now?.consoleErrors || [];
  const conditions = {
    present: Boolean(now),
    clicked: now?.clicked === true,
    nav_visible: now?.metrics?.nav?.visible === true,
    target_visible: now?.metrics?.target?.visible === true,
    target_top_range: typeof top === "number" && top >= topMin && top <= topMax,
    controls_visible: (now?.metrics?.controlsVisible ?? 0) > 0,
    screenshot_after_gt_1kb: (now?.after?.bytes ?? 0) > 1024,
    console_clean: consoleErrors.length === 0,
  };
  checks.push({
    name: base.name,
    href: base.href,
    passed: Object.values(conditions).every(Boolean),
    conditions,
    current: {
      targetTop: top,
      controlsVisible: now?.metrics?.controlsVisible ?? null,
      controlsTotal: now?.metrics?.controlsTotal ?? null,
      screenshotAfter: now?.after || null,
      consoleErrors,
    },
    baseline: {
      targetTop: base.metrics?.target?.top ?? null,
      controlsVisible: base.metrics?.controlsVisible ?? null,
      controlsTotal: base.metrics?.controlsTotal ?? null,
      screenshotAfter: base.after || null,
    },
    delta: {
      targetTop: typeof top === "number" ? top - (base.metrics?.target?.top ?? 0) : null,
      controlsVisible: (now?.metrics?.controlsVisible ?? 0) - (base.metrics?.controlsVisible ?? 0),
      screenshotShaChanged: now?.after?.sha256 !== base.after?.sha256,
    },
  });
}

const result = {
  ok: checks.length === 7 && checks.every((x) => x.passed),
  baseline: baselinePath,
  currentManifest: path.join(workDir, "manifest.json"),
  workDir,
  destinationsChecked: checks.length,
  checks,
};
await writeFile(outPath, `${JSON.stringify(result, null, 2)}\n`);
console.log(JSON.stringify(result, null, 2));
process.exitCode = result.ok ? 0 : 1;
