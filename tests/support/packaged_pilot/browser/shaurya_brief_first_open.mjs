import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { performance } from "node:perf_hooks";

const require = createRequire(import.meta.url);
const { chromium } = require(process.env.FYRALIS_PLAYWRIGHT ?? "playwright");
const [url, release] = process.argv.slice(2);
const origin = new URL(url);
assert.equal(origin.hostname, "127.0.0.1", "Use the isolated Shaurya demo host");
assert(release, "Supply the compiled release ID");

const index = "/api/work/staff-cases/workspace";
const detail = ["collections", "orders", "lost_sales", "dispatch", "management", "daily"].map((kind) => `${index}/${kind}`);
const reads = [index, "/api/workspace/attention", ...detail];
const timeout = 25_000;

async function firstOpen(page) {
  const badResponses = [];
  const writeAttempts = [];
  const pageErrors = [];
  page.on("pageerror", (error) => pageErrors.push(error.message));
  page.on("response", (response) => {
    if (response.status() >= 500) badResponses.push([new URL(response.url()).pathname, response.status()]);
  });
  page.on("request", (request) => {
    const path = new URL(request.url()).pathname;
    if (path.startsWith("/api/") && path !== "/api/session" && request.method() !== "GET") writeAttempts.push(path);
  });
  const watch = (path) => page.waitForResponse((response) => new URL(response.url()).pathname === path, { timeout });
  const start = performance.now();
  const [session, ...answers] = await Promise.all([
    watch("/api/session"), ...reads.map(watch), page.goto(origin.href, { waitUntil: "domcontentloaded", timeout }),
  ]);
  const signed = await session.json();
  assert.equal(signed.release_id, release);
  assert.equal(signed.operations.shaurya_morning_brief, true);
  const statuses = Object.fromEntries(reads.map((path, position) => [path, answers[position].status()]));
  assert.deepEqual(statuses, Object.fromEntries(reads.map((path) => [path, 200])));
  for (const response of answers.slice(2, reads.length)) {
    const workspace = await response.json();
    assert.equal(workspace.status, "available");
    assert(workspace.subscription_id);
    assert(workspace.sources.length > 0);
  }
  await page.getByRole("heading", { name: "Morning brief", exact: true }).waitFor({ timeout });
  await page.getByRole("region", { name: "Reviewed position", exact: true }).waitFor({ timeout });
  await page.getByRole("region", { name: "Meeting agenda", exact: true }).getByRole("link", { name: /Open case:/ }).first().waitFor({ timeout });
  assert.deepEqual({ badResponses, writeAttempts, pageErrors }, { badResponses: [], writeAttempts: [], pageErrors: [] });
  return { viewport: page.viewportSize(), elapsed_ms: Math.round(performance.now() - start), statuses };
}

const browsers = await Promise.all([
  chromium.launch({ channel: "chrome" }),
  chromium.launch({ channel: "chrome" }),
]);
try {
  const pages = await Promise.all(browsers.map((browser, i) => browser.newPage({ viewport: i === 0 ? { width: 1440, height: 900 } : { width: 390, height: 844 } })));
  const sessions = await Promise.all(pages.map(firstOpen));
  console.log(JSON.stringify({ release, sessions }, null, 2));
} finally {
  await Promise.all(browsers.map((browser) => browser.close()));
}
