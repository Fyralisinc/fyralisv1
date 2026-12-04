#!/usr/bin/env node
// Use the same Chrome/Playwright environment as the signed pilot browser journey.
// Usage: node shaurya_workflow_browse.mjs LOCAL_DEMO_URL NEW_RECEIPT_DIR [--baseline]
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { mkdir, writeFile } from "node:fs/promises";
import { createRequire } from "node:module";
import path from "node:path";

const require = createRequire(import.meta.url);
const { chromium } = require(process.env.FYRALIS_PLAYWRIGHT ?? "playwright");
const [demoUrl, receiptDirectory, mode] = process.argv.slice(2);
const origin = new URL(demoUrl).origin;
assert(["localhost", "127.0.0.1", "[::1]"].includes(new URL(origin).hostname));
assert(!mode || mode === "--baseline");
await mkdir(receiptDirectory, { mode: 0o700 });

const workflows = [
  {
    kind: "collections",
    old: "Collections",
    title: "Payment collections",
    queue: "Invoices to follow up",
    key: "Cobalt · F-73",
    amount: "235,000 NPR",
    records: "Invoices",
    table: "Reviewed overdue invoice balances",
    record: "Cobalt / F-73",
  },
  {
    kind: "orders",
    title: "Dealer orders",
    queue: "Orders to follow up",
    key: "Sora · N-47 · 3",
    amount: "47 bags",
    records: "Order book",
    table: "Order pipeline by reviewed request",
    record: "Sora / N-47",
  },
  {
    kind: "lost_sales",
    title: "Sales declines",
    queue: "Sales declines to investigate",
    key: "Oriel · North",
    amount: "33 tonnes",
    records: "Sales records",
    table: "Six-period mean, review volume and later trading",
    record: "Oriel / North",
  },
  {
    kind: "dispatch",
    old: "Dispatch",
    title: "Dispatch & delivery",
    queue: "Deliveries to check",
    key: "W52 · 4",
    amount: "8 bags",
    records: "Shipments",
    table: "Dispatched, unloaded and signed accepted quantities",
    record: "W52 / 4",
  },
  {
    kind: "management",
    title: "Management assignments",
    records: "Electricity",
    table: "Electricity use and bill comparison",
    record: "Larch",
  },
  {
    kind: "daily",
    title: "Stock reconciliation",
    queue: "Stock differences to check",
    key: "Rewa · D9",
    amount: "14 tonnes shortage",
    records: "Stock counts",
    table: "Yard ledger and physical count by cutoff",
    record: "Rewa / D9",
  },
];
const desktop = { width: 1440, height: 900 };
const mobile = { width: 390, height: 844 };
const assignmentsPath = "/api/work/management-delegations";
const workflow = (page) => page.locator(".workflow-workspace:visible");
const recordDetail = (page) =>
  workflow(page).locator("#workflow-case-inspector");
const heading = (area, name, level) =>
  area.getByRole("heading", { name, exact: true, level });
const link = (area, name) => area.getByRole("link", { name, exact: true });
const button = (area, name) => area.getByRole("button", { name, exact: true });
const tab = (page, name) =>
  link(
    workflow(page).getByRole("navigation", { name: "Workflow views" }),
    name,
  );
const params = (page) => new URL(page.url()).searchParams;
const route = (kind) => origin + "/?view=workflow&workflow=" + kind;
const checkVisible = (target) => target.waitFor({ state: "visible" });

const result = {
  origin,
  evidence: {},
  assets: {},
  signedReads: [],
  pageErrors: [],
  failedResponses: [],
  writeAttempts: [],
};
const chrome = await chromium.launch({
  channel: process.env.FYRALIS_CHROMIUM_CHANNEL || undefined,
  headless: true,
  args: ["--disable-background-networking", "--disable-sync"],
});

async function open(viewport) {
  const context = await chrome.newContext({
    viewport,
    serviceWorkers: "block",
  });
  await context.route(
    (url) => ["http:", "https:"].includes(url.protocol),
    (intercepted) => {
      const request = intercepted.request();
      const method = request.method();
      const target = new URL(request.url());
      if (target.origin !== origin) return intercepted.abort("blockedbyclient");
      if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
        result.writeAttempts.push({ method, path: target.pathname });
        return intercepted.abort("blockedbyclient");
      }
      return intercepted.continue();
    },
  );
  const page = await context.newPage();
  page.setDefaultTimeout(12000);
  page.on("pageerror", (error) => result.pageErrors.push(error.message));
  page.on("response", (response) => {
    const pathname = new URL(response.url()).pathname;
    if (response.status() >= 500)
      result.failedResponses.push({
        status: response.status(),
        path: pathname,
      });
    const request = response.request();
    const session = request.headers()["x-fyralis-session-context"];
    if (
      response.ok() &&
      session &&
      response.headers()["x-fyralis-session-context"] === session &&
      request.method() === "GET" &&
      pathname.startsWith("/api/work/")
    ) {
      result.signedReads.push(pathname);
    }
  });
  return page;
}

async function capture(page, label) {
  const observation = await workflow(page).evaluate((region) => {
    const walker = document.createTreeWalker(region, NodeFilter.SHOW_TEXT);
    let visibleWords = 0;
    let initialViewportWords = 0;
    while (walker.nextNode()) {
      const node = walker.currentNode;
      if (getComputedStyle(node.parentElement).visibility !== "visible")
        continue;
      const range = document.createRange();
      for (const token of node.textContent.matchAll(/\S+/g)) {
        range.setStart(node, token.index);
        range.setEnd(node, token.index + token[0].length);
        const boxes = [...range.getClientRects()].filter(
          ({ width, height }) => width > 0 && height > 0,
        );
        if (boxes.length) {
          visibleWords++;
          if (
            boxes.some(
              ({ right, bottom, left, top }) =>
                right > 0 &&
                bottom > 0 &&
                left < innerWidth &&
                top < innerHeight,
            )
          )
            initialViewportWords++;
        }
      }
    }
    return {
      headings: [...region.querySelectorAll("h1, h2, h3")]
        .filter((item) => item.getClientRects().length)
        .map((item) => item.innerText),
      visibleWords,
      initialViewportWords,
      pageWidth: document.documentElement.scrollWidth,
      viewportWidth: window.innerWidth,
      text: region.innerText,
    };
  });
  const screenshot = path.join(receiptDirectory, label + ".png");
  await page.screenshot({ path: screenshot, animations: "disabled" });
  await page.screenshot({
    path: path.join(receiptDirectory, label + "-full.png"),
    fullPage: true,
    animations: "disabled",
  });
  result.evidence[label] = { ...observation, url: page.url(), screenshot };
  if (!mode)
    assert.equal(
      observation.pageWidth,
      observation.viewportWidth,
      label + " overflows the page",
    );
}

async function identifyAssets(page) {
  const urls = await page
    .locator("script[src], link[rel=stylesheet]")
    .evaluateAll((elements) =>
      elements
        .map((element) => element.src || element.href)
        .filter((url) => new URL(url).origin === location.origin),
    );
  assert(urls.length > 0, "The compiled page must link its assets");
  for (const url of urls) {
    const asset = await page.request.get(url);
    assert(asset.ok(), url);
    result.assets[new URL(url).pathname] = createHash("sha256")
      .update(await asset.body())
      .digest("hex");
  }
}

async function baseline() {
  for (const [viewport, label] of [
    [desktop, "desktop"],
    [mobile, "mobile"],
  ]) {
    const page = await open(viewport);
    for (const item of [workflows[0], workflows[3]]) {
      await page.goto(route(item.kind));
      await checkVisible(heading(workflow(page), item.old, 1));
      await checkVisible(button(workflow(page), item.key));
      await capture(page, item.kind + "-" + label);
    }
    await identifyAssets(page);
    await page.context().close();
  }
}

async function checkInvoiceColumns(area, table) {
  const invoice = table.getByRole("row", { name: /Cobalt \/ F-73/ });
  const allColumns = area.getByRole("checkbox", { name: "All columns" });
  const financePostings = table.getByRole("columnheader", {
    name: "Net Finance postings",
    exact: true,
  });
  for (const expanded of [false, true, false]) {
    await allColumns.setChecked(expanded);
    await financePostings.waitFor({ state: expanded ? "visible" : "hidden" });
    const headings = await table.getByRole("columnheader").allTextContents();
    const balanceColumn = headings.indexOf("Remaining overdue invoice balance");
    assert(balanceColumn > 0);
    assert.equal(
      await invoice
        .getByRole("cell")
        .nth(balanceColumn - 1)
        .innerText(),
      "235,000 NPR",
      "The signed overdue balance must retain its column and precision",
    );
    if (expanded) {
      assert.equal(
        await invoice
          .getByRole("cell")
          .nth(headings.indexOf("Net Finance postings") - 1)
          .innerText(),
        "0 NPR",
      );
    }
  }
}

async function browse() {
  const page = await open(desktop);
  await page.goto(route("collections"));
  await identifyAssets(page);
  const purposes = new Set();
  for (const item of workflows) {
    if (item.kind === "management") {
      await Promise.all([
        page.waitForResponse(
          (response) =>
            new URL(response.url()).pathname === assignmentsPath &&
            response.ok(),
        ),
        link(page, item.title).click(),
      ]);
    } else if (item.kind !== "collections") {
      await link(page, item.title).click();
    }
    const area = workflow(page);
    const title = heading(area, item.title, 1);
    await checkVisible(title);
    assert.equal(params(page).get("workflow"), item.kind);
    const purposeLine = title.locator("+ p");
    await checkVisible(purposeLine);
    const purpose = (await purposeLine.innerText()).trim();
    assert(
      purpose.length > item.title.length,
      item.title + " has no explanatory purpose",
    );
    assert(
      !purposes.has(purpose),
      item.title + " repeats another workflow's purpose",
    );
    purposes.add(purpose);
    if (item.queue) {
      await checkVisible(heading(area, item.queue, 2));
      assert.equal(
        await tab(page, "Follow-ups").getAttribute("aria-current"),
        "page",
      );
      const row = link(area, item.key);
      await checkVisible(row);
      assert(
        (await row.innerText()).includes(item.amount),
        item.title + " queue shows the wrong measure",
      );
    } else {
      await checkVisible(heading(area, "Your assignments", 2));
      await checkVisible(button(area, "Delegate work"));
      assert.equal(
        await tab(page, "Assignments").getAttribute("aria-current"),
        "page",
      );
      assert.equal(
        await tab(page, "Follow-ups").count(),
        0,
        "Management starts with assignments",
      );
      const [refresh] = await Promise.all([
        page.waitForResponse(
          (response) =>
            new URL(response.url()).pathname === assignmentsPath &&
            response.request().method() === "GET",
        ),
        area
          .getByRole("button", { name: /^Refresh(?: assignments)?$/i })
          .click(),
      ]);
      assert(refresh.ok());
      const session = refresh.request().headers()["x-fyralis-session-context"];
      assert(
        session && refresh.headers()["x-fyralis-session-context"] === session,
      );
      assert.equal(
        await tab(page, "Assignments").getAttribute("aria-current"),
        "page",
      );
      result.managementRefresh = {
        path: assignmentsPath,
        status: refresh.status(),
        signed: true,
      };
    }
    assert.equal(
      await area.getByRole("table").count(),
      0,
      "Source tables stay out of the default view",
    );
    await capture(page, item.kind + "-desktop");
    await tab(page, item.records).click();
    const table = area.getByRole("table", { name: item.table, exact: true });
    await checkVisible(table.getByText(item.record, { exact: true }));
    if (item.kind === "management") {
      await checkVisible(table.getByText("22 kWh/t", { exact: true }));
    }
    assert.equal(params(page).get("tab"), "records");
    if (item.kind === "collections") {
      await checkInvoiceColumns(area, table);
      await capture(page, "collections-records-desktop");
    }
    await page.goBack();
    if (item.queue) await checkVisible(heading(area, item.queue, 2));
    else {
      await tab(page, "Electricity history").click();
      await checkVisible(heading(area, "Follow-up history", 2));
      assert.equal(params(page).get("tab"), "activity");
      await tab(page, "Electricity settings").click();
      await checkVisible(heading(area, "Sources and monitoring", 2));
      assert.equal(params(page).get("tab"), "settings");
      await tab(page, "Assignments").click();
      await button(area, "Delegate work").click();
      await checkVisible(
        page.getByText("Assign work to Fyralis", { exact: true }),
      );
      await checkVisible(button(page, "Start work"));
      await button(page, "Close Ask Fyralis").click();
      await checkVisible(heading(area, "Your assignments", 2));
    }
    assert.equal(await area.getByRole("table").count(), 0);
  }

  await link(page, "Payment collections").click();
  const area = workflow(page);
  const row = link(area, workflows[0].key);
  await checkVisible(row);
  await page.waitForFunction(() =>
    document.activeElement?.matches(".shaurya-route-page"),
  );
  await tab(page, "Settings").focus();
  await page.keyboard.press("Tab");
  assert.equal(
    await row.evaluate((element) => document.activeElement === element),
    true,
  );
  await page.keyboard.press("Enter");
  const caseHeading = heading(area, workflows[0].key, 1);
  await checkVisible(caseHeading);
  assert.equal(
    await caseHeading.evaluate((element) => document.activeElement === element),
    true,
  );
  const caseId = params(page).get("case");
  assert(caseId);
  const caseUrl = page.url();
  await checkVisible(
    recordDetail(page)
      .getByText("235,000 NPR", { exact: true })
      .filter({ visible: true }),
  );
  await capture(page, "collections-case-desktop");
  await openOriginal(page);
  await capture(page, "collections-source-desktop");
  const dialog = page.getByRole("dialog", { name: "Original source" });
  await button(dialog, "Close source").press("Escape");
  await dialog.waitFor({ state: "hidden" });
  await page.waitForURL(caseUrl);
  await checkVisible(caseHeading);
  await button(area, "Back to Payment collections").click();
  await checkVisible(row);
  assert.equal(
    await row.evaluate((element) => document.activeElement === element),
    true,
  );
  assert(!params(page).has("case"));
  await page.goBack();
  await checkVisible(caseHeading);
  assert.equal(page.url(), caseUrl);
  await page.goBack();
  await checkVisible(row);
  await tab(page, "Invoices").click();
  const invoiceRecord = button(
    area.getByRole("table", { name: workflows[0].table }),
    "Fir / F-72",
  );
  const invoiceHeading = heading(area, "Fir · F-72", 1);
  await invoiceRecord.click();
  await checkVisible(invoiceHeading);
  assert.equal(params(page).get("tab"), "records");
  await page.reload();
  await checkVisible(invoiceHeading);
  assert.equal(await button(recordDetail(page), "Open work").count(), 0);
  await button(area, "Back to Payment collections").click();
  await checkVisible(invoiceRecord);
  assert.equal(params(page).get("tab"), "records");
  await page.context().close();

  const phone = await open(mobile);
  await phone.goto(route("collections"));
  const phoneArea = workflow(phone);
  await checkVisible(link(phoneArea, workflows[0].key));
  await capture(phone, "collections-mobile");
  await tab(phone, "Invoices").click();
  await checkVisible(
    button(
      phoneArea.getByRole("table", { name: workflows[0].table }),
      workflows[0].record,
    ),
  );
  await tab(phone, "Follow-ups").click();
  await link(phoneArea, workflows[0].key).click();
  const phoneAmount = recordDetail(phone)
    .getByText("235,000 NPR", { exact: true })
    .filter({ visible: true });
  await checkVisible(phoneAmount);
  assert(
    await phoneAmount.evaluate((element) => {
      const { top, bottom } = element.getBoundingClientRect();
      return top >= 0 && bottom <= innerHeight;
    }),
    "The overdue balance should be visible without scrolling on mobile",
  );
  await capture(phone, "collections-case-mobile");
  await openOriginal(phone);
  await capture(phone, "collections-source-mobile");
  await button(
    phone.getByRole("dialog", { name: "Original source" }),
    "Close source",
  ).click();
  await button(phoneArea, "Back to Payment collections").click();
  await checkVisible(link(phoneArea, workflows[0].key));
  for (const item of workflows.slice(1)) {
    await button(phone, "Workspace menu").click();
    await link(phone, item.title).click();
    await checkVisible(heading(phoneArea, item.title, 1));
    assert.equal(params(phone).get("workflow"), item.kind);
    if (item.key) {
      await checkVisible(heading(phoneArea, item.queue, 2));
      await checkVisible(link(phoneArea, item.key));
    } else {
      await checkVisible(heading(phoneArea, "Your assignments", 2));
      await checkVisible(button(phoneArea, "Delegate work"));
    }
    await capture(phone, item.kind + "-mobile");
  }
  await phone.context().close();
  assert.equal(
    result.writeAttempts.length,
    0,
    "Reading workflows must never issue commands",
  );
  assert(
    result.signedReads.some((pathname) =>
      decodeURIComponent(pathname).startsWith(
        "/api/work/staff-cases/workspace/collections/cases/" +
          caseId +
          "/evidence/",
      ),
    ),
    "The original source must use the signed case evidence read",
  );
}

async function openOriginal(page) {
  const area = workflow(page);
  await area.getByText("Sources", { exact: true }).click();
  await button(area, "Open aged-bills.csv").click();
  const dialog = page.getByRole("dialog", { name: "Original source" });
  await checkVisible(dialog);
  await dialog.getByText("Exact original text", { exact: true }).click();
  assert.match(
    await dialog.locator("details.source-exact pre").innerText(),
    /bill: F-73/,
  );
  assert(!(await dialog.innerText()).includes("bill: F-72"));
}

try {
  await (mode ? baseline() : browse());
  assert.deepEqual(result.pageErrors, []);
  assert.deepEqual(result.failedResponses, []);
  result.passed = true;
} catch (error) {
  result.failure = error.message;
  throw error;
} finally {
  await writeFile(
    path.join(receiptDirectory, "result.json"),
    JSON.stringify(result, null, 2) + "\n",
  );
  await chrome.close();
}
