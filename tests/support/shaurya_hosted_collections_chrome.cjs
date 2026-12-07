const assert = require("node:assert/strict");
const { chromium } = require(process.env.FYRALIS_PLAYWRIGHT);

(async () => {
  const origin = new URL(process.env.FYRALIS_COLLECTIONS_ORIGIN).origin;
  assert.match(origin, /^https:\/\/127\.0\.0\.1:\d+$/);
  const browser = await chromium.launch({
    channel: "chrome",
    args: ["--disable-background-networking", "--no-first-run"],
  });
  try {
    const context = await browser.newContext({ ignoreHTTPSErrors: true });
    await context.route("**/*", (route) =>
      new URL(route.request().url()).origin === origin ? route.continue() : route.abort(),
    );
    const errors = [];
    const page = await context.newPage();
    page.on("pageerror", (error) => errors.push(error.message));
    const login = await page.request.post(origin + "/api/session", {
      headers: {
        Origin: origin,
        Authorization: `Bearer ${process.env.FYRALIS_COLLECTIONS_CEO_TOKEN}`,
      },
    });
    assert.equal(login.status(), 201);
    assert.equal((await login.json()).identity.principal_id, "ceo-reader");
    await page.goto(origin + "/?view=morning-brief");
    await page.getByRole("heading", { name: "Morning brief" }).waitFor({ timeout: 15000 });
    const marker = process.env.FYRALIS_COLLECTIONS_REPLY_MARKER;
    const pending = process.env.FYRALIS_COLLECTIONS_BALANCE_PENDING === "1";
    const brief = page.getByRole("main", { name: "Morning brief" });
    if (pending) await brief.getByText("Other cases and visibility", { exact: true }).click();
    if (marker) {
      await brief.getByText(new RegExp(marker)).filter({ visible: true }).first().waitFor({ timeout: 15000 });
      await brief.getByRole("button", { name: "Open original reply" }).first().click();
      const original = page.getByRole("dialog", { name: "Original source" });
      await original.getByText(new RegExp(marker)).first().waitFor({ timeout: 10000 });
      await original.getByRole("button", { name: "Close source" }).click();
    }
    if (!pending) {
      const link = brief.getByRole("link", { name: /open case.*Tamarind/i });
      await link.waitFor({ timeout: 15000 });
      await brief.getByText(/1[\s,]200[\s,]000/).filter({ visible: true }).first().waitFor({ timeout: 15000 });
      await link.click();
      await page.getByText(/1[\s,]200[\s,]000/).filter({ visible: true }).first().waitFor({ timeout: 15000 });
      assert.match(page.url(), /workflow=collections/);
    }
    assert.deepEqual(errors, []);
    process.stdout.write(JSON.stringify({ brief: true, exact_case: !pending, signed_reply: Boolean(marker), page_errors: 0 }) + "\n");
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error.message);
  process.exitCode = 1;
});
