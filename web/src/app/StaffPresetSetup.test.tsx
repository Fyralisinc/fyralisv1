import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { StaffPresetSetup } from "./StaffPresetSetup";

const root = "/api/work/staff-cases";
const path = root + "/setup/collections";
const method = {
  capability_id: "staff-preset:collections",
  capability_version: 1,
  binding_version: 1,
};
const head = (logical_revision: number) => ({
  artifact_id: "aged-bills.csv",
  resource_id: "finance-exports",
  logical_revision,
  sha256: "a".repeat(64),
  media_type: "text/csv",
  byte_count: 120,
  evidence_id: "accepted-source",
  payload_digest: "b".repeat(64),
});
const source = (revision: number, status = "ready") => ({
  key: "aged-bills.csv",
  label: "Aged invoices",
  artifact_id: "aged-bills.csv",
  resource_id: "finance-exports",
  columns: ["bill", "overdue_rupees"],
  status,
  can_import: false,
  revision,
  reference: head(revision),
  row_count: status === "ready" ? 1 : null,
  sample:
    status === "ready"
      ? { row: 2, cells: { bill: "INV-701", overdue_rupees: "235000" } }
      : null,
  detail:
    status === "ready" ? null : "Required column overdue_rupees is missing.",
});
function json(body: object, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}
function start() {
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <StaffPresetSetup preset="collections" identity="finance" />
    </QueryClientProvider>,
  );
}

afterEach(() => vi.unstubAllGlobals());

it("shows the authorized mapping, lets the reviewer refresh a corrected original and requires a new review after a stale confirmation", async () => {
  let latest = 1;
  const calls: { url: string; body: Record<string, unknown> }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init: RequestInit) => {
      if (url === path)
        return json({
          title: "Cash collections",
          method,
          can_review: true,
          effect: "Open cases using invoice aging and posted allocations.",
          channel: "web",
          recipients: [{ role: "sales", principal_id: "sales-owner" }],
          sources: [source(latest, latest === 1 ? "invalid" : "ready")],
        });
      const body = JSON.parse(String(init.body));
      calls.push({ url, body });
      if (url === path + "/review")
        return json({
          method,
          token: `review-${latest}`,
          expires_at: "2099-12-03T10:00:00Z",
          plan: {},
        });
      if (body.token === "review-2")
        return json(
          {
            error: "case_subscription_needs_correction",
            detail: "A reviewed source revision changed.",
          },
          422,
        );
      return json({ method, subscription_id: "review-3" });
    }),
  );
  start();
  const user = userEvent.setup();
  expect(await screen.findByText(/Required column/)).toBeVisible();
  expect(screen.getByText(/Ask a source importer/)).toBeVisible();
  expect(
    screen.getByRole("button", { name: "Review follow-up" }),
  ).toBeDisabled();
  expect(screen.getByText("sales-owner")).toBeVisible();
  expect(calls).toEqual([]);

  latest = 2;
  await user.click(
    screen.getByRole("button", { name: "Refresh accepted exports" }),
  );
  expect(await screen.findByText("INV-701")).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Review follow-up" }));
  const approve = await screen.findByRole("button", {
    name: "Activate follow-up",
  });
  expect(calls.map((call) => call.url)).toEqual([path + "/review"]);
  expect(calls[0].body.sources).toEqual({ "aged-bills.csv": head(2) });
  latest = 3;
  await user.click(approve);
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "A reviewed source revision changed.",
  );
  expect(
    screen.queryByRole("button", { name: "Activate follow-up" }),
  ).toBeNull();
  await user.click(
    screen.getByRole("button", { name: "Refresh accepted exports" }),
  );
  expect(await screen.findByText("Revision 3")).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Review follow-up" }));
  await user.click(
    await screen.findByRole("button", { name: "Activate follow-up" }),
  );
  expect(await screen.findByText("Follow-up activated")).toBeVisible();
  expect(calls[2].body.sources).toEqual({ "aged-bills.csv": head(3) });
  expect(calls[3]).toEqual({
    url: root + "/confirm",
    body: { token: "review-3" },
  });
});

it("lets an authorized source importer replace the exact prior revision without offering activation", async () => {
  let latest = 1;
  const uploads: object[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init: RequestInit) => {
      if (url === path)
        return json({
          title: "Cash collections",
          method,
          can_review: false,
          recipients: [],
          sources: [{ ...source(latest), can_import: true }],
        });
      expect(url).toBe("/api/artifacts");
      uploads.push(JSON.parse(String(init.body)));
      return json({ artifact: head(++latest) }, 201);
    }),
  );
  start();
  const user = userEvent.setup();
  await user.click(
    await screen.findByRole("button", { name: "Correct export" }),
  );
  const data = new TextEncoder().encode("bill,overdue_rupees\nINV-701,235000");
  const corrected = new File([data], "corrected.csv", { type: "text/csv" });
  Object.defineProperty(corrected, "arrayBuffer", {
    value: async () => data.buffer,
  });
  await user.upload(screen.getByLabelText("CSV export"), corrected);
  expect(uploads).toEqual([]);
  await user.click(
    screen.getByRole("button", { name: "Import corrected export" }),
  );
  expect(
    await screen.findByText("Imported Aged invoices, revision 2."),
  ).toBeVisible();
  expect(uploads).toEqual([
    expect.objectContaining({
      resource_id: "finance-exports",
      artifact_id: "aged-bills.csv",
      media_type: "text/csv",
      expected_revision: 1,
      data_base64: btoa("bill,overdue_rupees\nINV-701,235000"),
    }),
  ]);
  expect(screen.queryByRole("button", { name: "Review follow-up" })).toBeNull();
  expect(
    screen.queryByRole("button", { name: "Activate follow-up" }),
  ).toBeNull();
});
