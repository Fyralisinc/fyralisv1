#!/usr/bin/env node
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { mkdir, readFile, readdir, rename, writeFile } from "node:fs/promises";
import path from "node:path";
import { createRequire } from "node:module";
import { setTimeout as sleep } from "node:timers/promises";

const require = createRequire(import.meta.url);
const { chromium } = require(process.env.FYRALIS_PLAYWRIGHT ?? "playwright");
const directory = path.resolve(process.argv[2]);
const config = JSON.parse(
  await readFile(path.join(directory, "config.json"), "utf8"),
);
const origin = new URL(config.origin);
assert(["localhost", "127.0.0.1", "[::1]"].includes(origin.hostname));
const chrome = await chromium.launch({
  channel: process.env.FYRALIS_CHROMIUM_CHANNEL || undefined,
  headless: true,
  args: ["--disable-background-networking", "--disable-sync"],
});
const sessions = {};
const work = new Set();
const requests = path.join(directory, "requests");
const results = path.join(directory, "results");
await Promise.all([
  mkdir(requests, { recursive: true }),
  mkdir(results, { recursive: true }),
]);
const assetDigests = new Map();

async function publish(file, data) {
  const target = path.join(results, file);
  await writeFile(target + ".part", JSON.stringify(data, null, 2) + "\n", {
    mode: 0o600,
  });
  await rename(target + ".part", target);
}
async function setup(role) {
  const context = await chrome.newContext({
    viewport: { width: 1440, height: 900 },
    serviceWorkers: "block",
  });
  const page = await context.newPage();
  page.setDefaultTimeout(12000);
  const session = {
    context,
    page,
    network: [],
    wires: [],
    errors: [],
    session: null,
    previousSession: null,
  };
  await context.route(
    (url) =>
      ["http:", "https:"].includes(url.protocol) &&
      url.origin !== origin.origin,
    async (route) => {
      session.errors.push(
        "Blocked external browser request to " +
          new URL(route.request().url()).origin,
      );
      await route.abort("blockedbyclient");
    },
  );
  // The app cancels its SSE reader after the final event. Chrome then evicts its
  // DevTools response body. Observe a copy of the same finite stream in-page.
  await page.exposeFunction("recordPilotAskStream", (path, code, body) => {
    const data = body.split("\n").filter((line) => line.startsWith("data: "));
    for (const line of data) {
      session.wires.push({
        path,
        method: "GET",
        code,
        input: null,
        receipt: JSON.parse(line.slice(6)),
      });
    }
  });
  await page.addInitScript(() => {
    const originalFetch = window.fetch.bind(window);
    window.fetch = async (...args) => {
      const response = await originalFetch(...args);
      if (
        response.status === 200 &&
        response.headers.get("content-type")?.includes("text/event-stream")
      ) {
        const path = new URL(response.url).pathname;
        if (/^\/api\/ask\/[^/]+\/events$/.test(path)) {
          void response
            .clone()
            .text()
            .then((body) =>
              window.recordPilotAskStream(path, response.status, body),
            );
        }
      }
      return response;
    };
  });
  page.on("pageerror", (error) => session.errors.push(error.message));
  page.on("response", (response) => {
    const url = new URL(response.url());
    if (url.origin !== origin.origin) return;
    const req = response.request();
    const requestContext = req.headers()["x-fyralis-session-context"];
    const boundContext = response.headers()["x-fyralis-session-context"];
    const observed = {
      method: req.method(),
      path: url.pathname,
      code: response.status(),
    };
    if (url.pathname.startsWith("/api/")) {
      observed.contextSent = Boolean(requestContext);
      observed.responseBoundToRequest = Boolean(
        requestContext && requestContext === boundContext,
      );
      session.network.push(observed);
    }
    const workId = session.recordWorkId;
    const workList = url.pathname === "/api/work";
    const recordedWork = workId && req.method() === "GET" &&
      observed.responseBoundToRequest && response.ok() &&
      (workList || decodeURIComponent(url.pathname) === "/api/work/" + workId);
    const read = (async () => {
      // Browser navigation can discard the background lists before DevTools reads
      // their bytes. Record their HTTP status only; conversation replies are evidence.
      const ask = /^\/api\/ask(?:\/[^/]+)?$/.test(url.pathname) &&
        !["/api/ask/threads", "/api/ask/follow-up-drafts"].includes(url.pathname);
      const command =
        req.method() === "POST" &&
        /\/(?:commands|control|commit)$/.test(url.pathname);
      // The tests read draft state from the restored UI and native records
      // through signed requests. A navigation can discard these unused bodies.
      const invoiceImport =
        config.jagadamba === true &&
        req.method() === "POST" &&
        url.pathname === "/api/invoices/import";
      if (
        (ask || command || invoiceImport) &&
        response.headers()["content-type"]?.includes("json")
      ) {
        session.wires.push({
          path: url.pathname,
          method: req.method(),
          code: response.status(),
          input: req.postDataJSON(),
          receipt: await response.json(),
        });
      }
      if (recordedWork) {
        const body = await response.json();
        const frames = workList ? body.items : [body.work];
        const selected = frames.find((frame) => frame?.request?.command_id === workId);
        if (selected) {
          session.wires.push({
            ...observed,
            receipt: {
              command_id: selected.request.command_id,
              outcome: selected.request.outcome,
              status: selected.status,
            },
          });
        }
      }
      if (url.pathname === "/api/session" && response.ok()) {
        const body = await response.json();
        if (body.authenticated) {
          const previous = session.previousSession;
          observed.compared = previous
            ? {
                sameIdentity:
                  JSON.stringify(previous.identity) ===
                  JSON.stringify(body.identity),
                sameContext: previous.session_context === body.session_context,
                sameCapabilities:
                  JSON.stringify(previous.operations) ===
                  JSON.stringify(body.operations),
              }
            : null;
          observed.contextRequired = body.context_required;
          observed.cache = response.headers()["cache-control"];
          session.previousSession = body;
          session.session = {
            release: body.release_id,
            principal: body.identity?.principal_id,
            actor: body.identity?.actor_object_id,
          };
        }
      }
      if (
        (req.resourceType() === "script" || req.resourceType() === "stylesheet") &&
        !assetDigests.has(url.pathname)
      ) {
        const bytes = await response.body();
        assetDigests.set(
          url.pathname,
          createHash("sha256").update(bytes).digest("hex"),
        );
      }
    })()
      .catch((error) =>
        session.errors.push("Response evidence for " + url.pathname + ": " + error.message),
      )
      .finally(() => work.delete(read));
    work.add(read);
  });
  return session;
}
for (const role of config.roles ?? ["operator", "reviewer"])
  sessions[role] = await setup(role);

function element(page, action) {
  const area = action.within ? page.locator(action.within).last() : page;
  if (action.label) return area.getByLabel(action.label, { exact: action.exact ?? true });
  if (action.css) return area.locator(action.css);
  if (action.text !== undefined)
    return area.getByText(action.text, { exact: action.exact ?? true });
  return area.getByRole(action.role ?? "button", {
    name: action.name,
    exact: action.exact ?? true,
  });
}
async function navigate(page, relative) {
  const target = new URL(relative, origin);
  assert.equal(target.origin, origin.origin);
  await page.goto(target.href, { waitUntil: "domcontentloaded" });
}
async function execute(session, action, role) {
  const { page } = session;
  switch (action.do) {
    case "login": {
      await navigate(page, "/");
      const secret = await readFile(config[role].credential_file, "utf8");
      const field = page.getByLabel("Operator access secret");
      await field.fill(secret.trim());
      await page.getByRole("button", { name: "Continue", exact: true }).click();
      await field.waitFor({ state: "hidden" });
      return;
    }
    case "open":
      return navigate(page, action.url);
    case "back":
      return page.goBack({ waitUntil: "domcontentloaded" });
    case "reload":
      return page.reload({ waitUntil: "domcontentloaded" });
    case "size":
      return page.setViewportSize({
        width: action.width,
        height: action.height ?? 900,
      });
    case "click":
      return element(page, action).click();
    case "download-sha256": {
      const [download] = await Promise.all([
        page.waitForEvent("download"), element(page, action).click(),
      ]);
      const bytes = await readFile(await download.path());
      assert.equal(createHash("sha256").update(bytes).digest("hex"), action.sha256);
      return;
    }
    case "scroll-into-view":
      return element(page, action).scrollIntoViewIfNeeded();
    case "in-viewport":
      assert(await element(page, action).evaluate((node) => {
        const rect = node.getBoundingClientRect();
        return rect.width > 0 && rect.height > 0 && rect.top >= 0 && rect.bottom <= innerHeight;
      }), "Expected control to be within the viewport");
      return;
    case "first-offered": {
      for (let i = 0; i < 80; ++i) {
        for (const choice of action.choices) {
          const target = element(page, choice);
          if ((await target.count()) === 1 && (await target.isVisible())) {
            await target.click();
            return;
          }
        }
        await sleep(100);
      }
      throw Error(
        "No unique offered control matched " + JSON.stringify(action.choices),
      );
    }
    case "focused":
      assert(
        await element(page, action).evaluate(
          (e) => e === document.activeElement,
        ),
      );
      return;
    case "type":
      return element(page, action).fill(action.value);
    case "file":
      return page.getByLabel(action.name, { exact: true }).setInputFiles(action.path);
    case "select":
      return element(page, action).selectOption(action.value);
    case "press":
      return element(page, action).press(action.key);
    case "visible":
      return element(page, action).waitFor({
        state: "visible",
        timeout: action.timeout ?? 15000,
      });
    case "absent":
      return element(page, action).waitFor({ state: "hidden" });
    case "original": {
      const dialog = page.getByRole("dialog", {
        name: "Original source",
        exact: true,
      });
      let buttons = page.locator(".answer-sources .source-open:visible");
      if (!(await buttons.count())) {
        const basis = page.locator("details.answer-source-inventory").last();
        if (!(await basis.evaluate((e) => e.open)))
          await basis.locator("summary").first().click();
        buttons = basis.locator("button.source-open:visible");
      }
      const count = await buttons.count();
      for (let i = count - 1; i >= 0; --i) {
        await buttons.nth(i).click();
        await dialog.getByText("Exact original text", { exact: true }).click();
        const exact = await dialog
          .locator("details.source-exact pre")
          .innerText();
        if (exact.includes(action.value)) return;
        await dialog.getByRole("button", { name: "Close source" }).click();
      }
      throw Error("No cited original contained: " + action.value);
    }
    case "submitted": {
      const matches = () =>
        session.wires.some(
          (row) =>
            row.method === "POST" &&
            row.code < 300 &&
            row.path.endsWith(action.path) &&
            (!action.kind || row.input?.kind === action.kind),
        );
      for (let i = 0; i < 120 && !matches(); ++i) await sleep(100);
      assert(
        matches(),
        "The browser did not receive the submitted native command",
      );
      return;
    }
    case "signed-response": {
      const observed = () => session.network.some((row) =>
        row.method === action.method && row.path === action.path &&
        row.code === (action.code ?? 200) && row.responseBoundToRequest,
      );
      const attempts = Math.ceil((action.timeout ?? 25000) / 100);
      for (let i = 0; i < attempts && !observed(); ++i) await sleep(100);
      assert(observed(), "Missing signed response: " + action.method + " " + action.path);
      return;
    }
    case "workflow-command": {
      const attempts = Math.ceil((action.timeout ?? 30000) / 100);
      for (let index = 0; index < attempts; ++index) {
        if (session.wires.some((row) => row.method === "POST" &&
            row.path.endsWith("/commands") && row.input?.operation === action.operation))
          return;
        await sleep(100);
      }
      throw Error("Signed workflow command did not settle: " + action.operation);
    }
    case "workflow-review": {
      const buttons = [
        ["Run this plan", false],
        ["Continue recorded instruction", true],
        ["Create plan", true],
      ];
      const end = Date.now() + (action.timeout ?? 130000);
      while (Date.now() < end) {
        for (const [name, click] of buttons) {
          const control = page.locator(".workflow-review").last()
            .getByRole("button", { name, exact: true });
          if (!(await control.isVisible()) || !(await control.isEnabled())) continue;
          if (!click) return;
          await control.click();
          await sleep(500);
          break;
        }
        await sleep(200);
      }
      throw Error("The current workflow did not reach an employee review");
    }
    case "workflow-selection": {
      const card = page.locator(".workflow-review").last();
      const find = card.getByRole("button", { name: "Find saved method", exact: true });
      const end = Date.now() + (action.timeout ?? 130000);
      let clicked = false;
      while (Date.now() < end) {
        if (await card.locator(".work-receipt").isVisible()) return;
        if (!clicked && await find.isVisible() && await find.isEnabled()) {
          await find.click();
          clicked = true;
        }
        await sleep(200);
      }
      throw Error("Saved method selection did not produce a Work receipt");
    }
    case "home-attention-cleared": {
      const area = page.locator(
        "section[aria-label='Work needing your input']",
      );
      await area.waitFor({ state: "attached" });
      for (let i = 0; i < 100; i++) {
        if (
          session.network.some(
            (r) => r.path === "/api/work/assignments" && r.code === 200,
          )
        )
          break;
        await sleep(100);
      }
      assert(
        session.network.some(
          (r) => r.path === "/api/work/assignments" && r.code === 200,
        ),
      );
      await area
        .getByText("Checking your work and deliveries…", { exact: true })
        .waitFor({ state: "hidden" });
      assert.equal(await area.getByRole("alert").count(), 0);
      assert(
        !(await area.innerText()).includes(
          "The approved change is saved. Verification was interrupted.",
        ),
      );
      return;
    }
    case "answer": {
      const submitted = (row) =>
        row.method === "POST" &&
        row.path === "/api/ask" &&
        row.input?.message_text === action.message &&
        row.receipt?.conversation_id;
      const attempts = Math.ceil((action.timeout ?? 45000) / 100);
      for (let i = 0; i < attempts; ++i) {
        const admission = session.wires.find(submitted);
        const answer =
          admission &&
          session.wires.find(
            (row) =>
              row.receipt?.conversation_id ===
                admission.receipt.conversation_id &&
              !["pending", "running"].includes(row.receipt.status),
          );
        if (answer) return;
        await sleep(100);
      }
      throw Error(
        "The submitted Ask did not produce a final receipt: " + action.message,
      );
    }
    case "steer-if-offered": {
      const label = page.getByRole("textbox", { name: "Steer this work" });
      if (!(await label.isVisible())) {
        const activity = page.getByText("Step controls and activity", {
          exact: true,
        });
        if (await activity.isVisible()) await activity.click();
      }
      if (!(await label.isVisible()))
        return { submitted: false, reason: "No current steering input" };
      await label.fill(action.value);
      const button = page.getByRole("button", {
        name: "Update direction",
        exact: true,
      });
      if (!(await button.isVisible())) {
        const summary = page.getByText("Change the approach", { exact: true });
        if (await summary.isVisible()) await summary.click();
      }
      if (!(await button.isVisible()) || !(await button.isEnabled())) {
        await label.fill("");
        return { submitted: false, reason: "No enabled steering control" };
      }
      await button.click();
      await execute(
        session,
        { do: "submitted", path: "/control", kind: "steer" },
        role,
      );
      return { submitted: true };
    }
    case "value":
      assert.equal(await element(page, action).inputValue(), action.value);
      return;
    case "contains":
      return page.waitForFunction(
        (needle) => document.body.innerText.includes(needle),
        action.value,
        { timeout: action.timeout ?? 15000 },
      );
    case "identity": {
      await page.waitForURL(
        (url) =>
          url.origin === origin.origin &&
          Object.entries(action.params).every(
            ([key, value]) =>
              url.searchParams.getAll(key).length === 1 &&
              url.searchParams.get(key) === value,
          ),
      );
      return;
    }
    case "record-work-read":
      session.recordWorkId = action.id;
      return;
    case "shaurya-header-layout": {
      const menu = page.getByRole("button", { name: "Workspace menu", exact: true });
      await menu.waitFor({ state: "visible" });
      const layout = await page.locator(".shaurya-topbar").evaluate((header) => {
        const measure = (selector) => {
          const { left, right, width, height } = header.querySelector(selector).getBoundingClientRect();
          return { left, right, width, height };
        };
        return {
          company: measure(".company-name"),
          menu: measure(".shaurya-nav-toggle"),
          account: measure(".account-menu summary"),
          companyOverflow: getComputedStyle(header.querySelector(".company-name")).textOverflow,
          viewport: innerWidth,
        };
      });
      assert(layout.company.width > 0 && layout.companyOverflow === "ellipsis", JSON.stringify(layout));
      assert(layout.company.right < layout.menu.left && layout.menu.right < layout.account.left, JSON.stringify(layout));
      assert(layout.account.right <= layout.viewport && [layout.menu, layout.account].every(({ width, height }) => width >= 44 && height >= 44), JSON.stringify(layout));
      return layout;
    }
    case "goal-achievement-layout": {
      const completion = page.getByRole("region", { name: "Goal completion" });
      await completion.getByRole("button", { name: "Open completed work" }).waitFor();
      const layout = await completion.evaluate((region) => {
        const heading = region.querySelector("h2");
        const finding = region.querySelector(".brief-answer");
        const work = region.querySelector(".brief-primary");
        const status = region.querySelector(".brief-status");
        const date = region.querySelector("time");
        return {
          readingOrder:
            heading.getBoundingClientRect().bottom < finding.getBoundingClientRect().top &&
            finding.getBoundingClientRect().bottom < work.getBoundingClientRect().top,
          statusGap: date.getBoundingClientRect().left - status.getBoundingClientRect().right,
        };
      });
      assert(layout.readingOrder && layout.statusGap >= 4, JSON.stringify(layout));
      return;
    }
    case "goal-typography": {
      const getRole = (name) =>
        page
          .getByText(name, { exact: true })
          .filter({ visible: true })
          .evaluate((e) => {
            const style = getComputedStyle(e);
            return [style.fontSize, style.fontWeight, style.color];
          });
      const current = await getRole("Where things stand");
      if (
        !(await page
          .getByText("Path to completion", { exact: true })
          .filter({ visible: true })
          .count())
      )
        return { position: current, completion: null };
      const next = await getRole("Path to completion");
      assert.deepEqual(current, next);
      assert.deepEqual(current.slice(0, 2), ["21px", "640"]);
      return { position: current, completion: next };
    }
    default:
      throw new Error("Unknown browser action " + action.do);
  }
}

async function capture(session, phase, outcome) {
  const { page } = session;
  await Promise.allSettled([...work]);
  const body = await page.locator("body").innerText();
  const dimensions = await page.evaluate(() => ({
    viewport: innerWidth,
    document: document.documentElement.scrollWidth,
    height: innerHeight,
    screenTitle: document.title,
  }));
  const file = phase.replace(/\.json$/, ".png");
  await page.screenshot({
    path: path.join(results, file),
    animations: "disabled",
  });
  if (session.recordWorkId) {
    session.recordWorkId = undefined;
    await Promise.allSettled([...work]);
  }
  return {
    ...outcome,
    url: page.url(),
    session: session.session,
    dimensions,
    body,
    screenshot: file,
    assets: Object.fromEntries(assetDigests),
    network: session.network.splice(0),
    wires: session.wires.splice(0),
    errors: session.errors.splice(0),
  };
}
await publish("ready.json", { chrome: chrome.version() });
let stop = false;
const processed = new Set();
try {
  while (!stop) {
    const names = (await readdir(requests))
      .filter((n) => /^\d+-[a-z0-9-]+\.json$/.test(n) && !processed.has(n))
      .sort();
    if (!names.length) {
      await sleep(125);
      continue;
    }
    for (const name of names) {
      const command = JSON.parse(
        await readFile(path.join(requests, name), "utf8"),
      );
      const role = command.role ?? "operator";
      if (command.fresh_session) {
        await sessions[role].context.close();
        sessions[role] = await setup(role);
      }
      const session = sessions[role];
      assert(session);
      let completed = 0;
      const details = [];
      try {
        for (const action of command.steps ?? []) {
          const observation = await execute(session, action, role);
          if (action.do === "goal-typography")
            details.push({ typography: observation });
          if (action.do === "shaurya-header-layout")
            details.push({ shauryaHeaderLayout: observation });
          if (action.do === "steer-if-offered")
            details.push({ steering: observation });
          completed++;
        }
        const result = await capture(session, name, {
          ok: true,
          role,
          completed,
          details,
        });
        if (command.same_width)
          assert.equal(
            result.dimensions.document,
            result.dimensions.viewport,
            "content overflows viewport",
          );
        if (command.release_id)
          assert.equal(result.session?.release, command.release_id);
        await publish(name, result);
      } catch (error) {
        const failure = await capture(session, name, {
          ok: false,
          role,
          completed,
          error: String(error),
        });
        await publish(name, failure);
      }
      processed.add(name);
      stop = Boolean(command.stop);
    }
  }
} finally {
  await chrome.close();
}
