import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, request } from "../api/client";
import type { AnalyticsResult } from "../api/analytics";
import { AnalyticsWorkspace } from "./AnalyticsWorkspace";

vi.mock("../api/client", async () => ({
  ...(await vi.importActual("../api/client")),
  request: vi.fn(),
}));

const cutoff = "2026-12-02T12:00:00+05:45";
const source = {
  resource_id: "erp-procurement",
  artifact_id: "erp-original-1",
  logical_revision: 1,
  sha256: "a".repeat(64),
  byte_count: 72,
  media_type: "text/csv",
};

const procurement: AnalyticsResult = {
  domain: "procurement",
  snapshot: {
    ...source,
    artifact_id: "analytics-procurement",
    logical_revision: 4,
  },
  original: source,
  sheet: null,
  source_as_of: cutoff,
  as_of: cutoff,
  stale: false,
  data: {
    coverage: { status: "complete" },
    rows: [
      {
        supplier_id: "SUP-A",
        grade: "Fe 500",
        quantity_t: "10.000",
        unit_cost_npr_per_t: "97120.75",
        source_rows: [2, 8],
      },
    ],
  },
  findings: [],
};

function open(
  operations: React.ComponentProps<typeof AnalyticsWorkspace>["operations"],
) {
  const user = userEvent.setup();
  const ask = vi.fn();
  render(
    <QueryClientProvider client={new QueryClient()}>
      <AnalyticsWorkspace
        identity="synthetic-reader"
        operations={operations}
        onAsk={ask}
      />
    </QueryClientProvider>,
  );
  return { user, ask };
}

describe("signed analytics workspace", () => {
  beforeEach(() => {
    vi.mocked(request).mockReset();
    vi.mocked(request).mockResolvedValue(procurement);
  });

  it("shows permitted results and sends a pinned Ask context after a filter", async () => {
    const { user, ask } = open({ analytics_procurement: true });
    expect(await screen.findByText("97120.75")).toBeVisible();
    expect(screen.getByText("2, 8")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Receivables" })).toBeNull();
    expect(screen.queryByLabelText("ERP export")).toBeNull();
    await user.click(screen.getByText("More filters"));
    await user.type(screen.getByLabelText("Supplier ID"), "SUP-A");
    await user.click(screen.getByRole("button", { name: "Apply filters" }));
    await waitFor(() =>
      expect(vi.mocked(request).mock.calls.at(-1)?.[0]).toContain(
        "supplier_id=SUP-A",
      ),
    );
    await user.click(
      await screen.findByRole("button", { name: "Ask about this view" }),
    );
    expect(ask).toHaveBeenCalledWith(
      expect.objectContaining({
        domain: "procurement",
        revision: 4,
        as_of: cutoff,
        filters: expect.objectContaining({ supplier_id: "SUP-A" }),
      }),
      expect.any(String),
    );
  });

  it("withdraws displayed results when a refresh denies access", async () => {
    const { user } = open({ analytics_procurement: true });
    expect(await screen.findByText("97120.75")).toBeVisible();
    vi.mocked(request).mockRejectedValue(new ApiError(403, "analytics_denied"));
    await user.click(screen.getByRole("button", { name: "Refresh results" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("access");
    expect(screen.queryByText("97120.75")).toBeNull();
    expect(
      screen.queryByRole("button", { name: "Ask about this view" }),
    ).toBeNull();
  });

  it("opens the collections queue and shows the date of an older balance", async () => {
    const result: AnalyticsResult = {
      ...procurement,
      domain: "receivables",
      original: { ...source, resource_id: "erp-receivables" },
      stale: true,
      data: {
        queue: [
          {
            dealer_id: "DEALER-1",
            currency: "NPR",
            overdue: "250",
            overdue_invoices: 2,
            oldest_due: "2026-11-10",
            balance_as_of: "2026-12-01",
            balance_status: "Older balance",
            source_rows: [2, 3, 9],
          },
        ],
      },
    };
    vi.mocked(request).mockResolvedValue(result);
    const { user, ask } = open({ analytics_receivables: true });
    await user.selectOptions(
      screen.getByLabelText("View"),
      "collections_queue",
    );
    await user.click(screen.getByRole("button", { name: "Apply filters" }));
    expect(await screen.findByText("DEALER-1")).toBeVisible();
    expect(screen.getByText("Older balance")).toBeVisible();
    expect(screen.getByText("2026-12-01")).toBeVisible();
    expect(screen.getByText("2, 3, 9")).toBeVisible();
    expect(screen.getByText(/Stale export/)).toBeVisible();
    await user.click(
      screen.getByRole("button", { name: "Ask about this view" }),
    );
    expect(ask).toHaveBeenCalledWith(
      expect.objectContaining({ filters: { view: "collections_queue" } }),
      "Show the collections queue for this selection.",
    );
  });

  it("shows the taught dealer comparison and opens Ask in the Sales workspace", async () => {
    const salesOriginal = { ...source, resource_id: "erp-sales" };
    const report: AnalyticsResult = {
      ...procurement,
      domain: "sales",
      original: salesOriginal,
      data: {
        rows: [
          {
            dealer_id: "D1",
            month: "2026-11-01",
            net_t: "60",
            prior_year_t: "100",
          },
        ],
      },
    };
    vi.mocked(request).mockImplementation(async <T,>(path: string) => {
      if (!path.endsWith("/preferences")) return report as T;
      return {
        domain: "sales",
        revision: 2,
        presets: [],
        watchlist: [],
        follow_up_methods: [{ title: "Dealer sales recovery" }],
        comparison_findings: [
          {
            finding_id: "comparison-d1",
            category: "dealer_sales_decline",
            status: "open",
            description: "Dealer D1 measured 60 t against 100 t",
            source: salesOriginal,
            source_rows: [2, 3, 4, 5],
          },
        ],
        findings: [
          {
            finding_id: "comparison-d1",
            follow_up: {
              record: {
                definition: { title: "Dealer sales recovery" },
                next_follow_up: "2026-12-04",
              },
              status: "open",
              due: true,
            },
          },
        ],
      } as T;
    });
    const { user, ask } = open({
      analytics_sales: true,
      analytics_preferences_sales: true,
    });
    expect(
      await screen.findByText("Dealer D1 measured 60 t against 100 t"),
    ).toBeVisible();
    expect(screen.getByText("1 follow-up due")).toBeVisible();
    expect(
      screen.getByRole("columnheader", { name: "Same month last year (t)" }),
    ).toBeVisible();
    await user.click(
      screen.getByRole("button", { name: "Ask about this view" }),
    );
    expect(ask).toHaveBeenCalledWith(
      expect.objectContaining({ domain: "sales", revision: 4 }),
      "Show the dealer sales for this selection.",
    );
  });

  it("confirms an editable promise from a short update and logs one due follow-up", async () => {
    const finding = {
      finding_id: "invoice-1",
      category: "overdue_receivable",
      unit: "NPR",
      status: "open" as const,
      description: "Invoice I1 is overdue",
    };
    const result: AnalyticsResult = {
      ...procurement,
      domain: "receivables",
      findings: [finding],
    };
    const requests: Record<string, unknown>[] = [];
    const prefs = {
      domain: "receivables",
      revision: 0,
      presets: [],
      watchlist: [],
      findings: [],
      promise_preview_available: true,
    };
    vi.mocked(request).mockImplementation(
      async <T,>(path: string, init?: RequestInit) => {
        if (path.endsWith("/promise-preview")) {
          expect(JSON.parse(String(init?.body))).toEqual({
            finding_id: finding.finding_id,
            note: "Eighty rupees tomorrow.",
          });
          return { amount: "80", due_date: "2026-12-03", question: null } as T;
        }
        if (!path.endsWith("/preferences")) return result as T;
        if (init?.method !== "POST") return prefs as T;
        const payload = JSON.parse(String(init.body));
        requests.push(payload);
        const followed = payload.operation === "collection_follow_up";
        return {
          ...prefs,
          revision: followed ? 2 : 1,
          findings: [
            {
              finding_id: finding.finding_id,
              collection: {
                promise: {
                  currency: "NPR",
                  amount: "75",
                  due_date: "2026-12-03",
                  note: "Eighty rupees tomorrow.",
                  follow_up_note: followed ? "Called the dealer." : null,
                },
                state: "part_paid",
                verified_amount: "25",
                follow_up_due: !followed,
                next_follow_up: followed ? "2026-12-04" : "2026-12-03",
                source_rows: [],
              },
            },
          ],
        } as T;
      },
    );
    const { user } = open({
      analytics_receivables: true,
      analytics_preferences_receivables: true,
    });
    await user.click(
      await screen.findByRole("button", { name: "Record payment promise" }),
    );
    await user.type(
      screen.getByLabelText("Dealer’s promise"),
      "Eighty rupees tomorrow.",
    );
    await user.click(screen.getByRole("button", { name: "Continue" }));
    const amount = await screen.findByLabelText("Promised amount (NPR)");
    expect(amount).toHaveValue("80");
    expect(requests).toHaveLength(0);
    await user.clear(amount);
    await user.type(amount, "75");
    await user.click(screen.getByRole("button", { name: "Save promise" }));
    expect(await screen.findByText("Partly paid")).toBeVisible();
    expect(screen.getByText("1 collections follow-up due")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Log follow-up" }));
    await user.type(
      screen.getByLabelText("What happened?"),
      "Called the dealer.",
    );
    await user.click(screen.getByRole("button", { name: "Save follow-up" }));
    expect(await screen.findByText("Called the dealer.")).toBeVisible();
    expect(screen.queryByText("1 collections follow-up due")).toBeNull();
    expect(requests).toEqual([
      expect.objectContaining({
        operation: "promise",
        amount: "75",
        due_date: "2026-12-03",
        snapshot_revision: 4,
        expected_revision: 0,
      }),
      expect.objectContaining({
        operation: "collection_follow_up",
        note: "Called the dealer.",
        next_follow_up: null,
        expected_revision: 1,
      }),
    ]);
  });

  it("retains the export after a rejected control count and opens the accepted revision", async () => {
    const commands: Record<string, unknown>[] = [];
    let accepted = false;
    vi.mocked(request).mockImplementation(
      async <T,>(path: string, init?: RequestInit) => {
        if (path === "/analytics/procurement/import") {
          const payload = JSON.parse(String(init?.body));
          commands.push(payload);
          if (payload.expected_rows !== 2) {
            throw new ApiError(
              422,
              "analytics_needs_correction",
              "Expected rows do not match the export.",
            );
          }
          accepted = true;
          return {
            snapshot: procurement.snapshot,
            original: procurement.original,
          } as T;
        }
        if (!accepted) throw new ApiError(404, "analytics_export_unavailable");
        return procurement as T;
      },
    );
    const { user } = open({
      analytics_procurement: true,
      analytics_import_procurement: true,
    });
    await user.click(await screen.findByText("Import an ERP export"));
    expect(await screen.findByText("Accept the first revision")).toBeVisible();
    await user.upload(
      screen.getByLabelText("ERP export"),
      new File(["row\na\nb"], "procurement.csv"),
    );
    fireEvent.change(screen.getByLabelText("Export cutoff (Kathmandu)"), {
      target: { value: "2026-12-02T12:00" },
    });
    const count = screen.getByLabelText("Expected rows");
    await user.type(count, "1");
    await user.click(screen.getByRole("button", { name: "Import export" }));
    expect(
      await screen.findByText("Expected rows do not match the export."),
    ).toBeVisible();
    await user.clear(count);
    await user.type(count, "2");
    await user.click(screen.getByRole("button", { name: "Import export" }));
    expect(
      await screen.findByText("ERP export accepted as revision 4."),
    ).toBeVisible();
    expect(await screen.findByText("97120.75")).toBeVisible();
    expect(commands).toHaveLength(2);
    expect(commands[0].command_id).not.toBe(commands[1].command_id);
    expect(commands[0].content_base64).toBe(commands[1].content_base64);
    expect(commands[1]).toMatchObject({
      as_of: cutoff,
      expected_rows: 2,
      media_type: "text/csv",
    });
  });

  it("waits for the accepted head and preserves the import draft during a refresh", async () => {
    let settle: (report: AnalyticsResult) => void = () => {};
    const uploads: Record<string, unknown>[] = [];
    vi.mocked(request).mockImplementation(
      <T,>(path: string, init?: RequestInit) => {
        if (path === "/analytics/procurement/import") {
          uploads.push(JSON.parse(String(init?.body)));
          return Promise.resolve({
            snapshot: procurement.snapshot,
            original: procurement.original,
          } as T);
        }
        return new Promise<T>((resolve) => {
          settle = (report) => resolve(report as T);
        });
      },
    );
    const { user } = open({
      analytics_procurement: true,
      analytics_import_procurement: true,
    });
    await user.click(await screen.findByText("Import an ERP export"));
    const fileInput = screen.getByLabelText("ERP export");
    expect(fileInput).toBeDisabled();
    expect(screen.queryByText("Accept the first revision")).toBeNull();
    settle(procurement);
    expect(
      await screen.findByText("Replace accepted revision 4"),
    ).toBeVisible();
    await user.upload(fileInput, new File(["row\na"], "procurement.csv"));
    fireEvent.change(screen.getByLabelText("Export cutoff (Kathmandu)"), {
      target: { value: "2026-12-02T12:00" },
    });
    await user.type(screen.getByLabelText("Expected rows"), "1");
    await user.click(screen.getByRole("button", { name: "Refresh results" }));
    expect(
      screen.getByRole("button", { name: "Import export" }),
    ).toBeDisabled();
    expect(screen.getByLabelText("Expected rows")).toHaveValue(1);
    settle({
      ...procurement,
      snapshot: { ...procurement.snapshot, logical_revision: 5 },
    });
    expect(
      await screen.findByText("Replace accepted revision 5"),
    ).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Import export" }));
    await waitFor(() => expect(uploads).toHaveLength(1));
    expect(uploads[0]).toMatchObject({
      expected_revision: 5,
      expected_rows: 1,
      as_of: cutoff,
    });
  });

  it("uses the signed personal preference revision to save a monitoring threshold", async () => {
    const calls: Record<string, unknown>[] = [];
    const preferences = {
      domain: "procurement",
      revision: 5,
      presets: [
        { preset: "price_variance", label: "Price variance", units: ["%"] },
      ],
      watchlist: [],
      findings: [],
    };
    vi.mocked(request).mockImplementation(
      async <T,>(path: string, init?: RequestInit) => {
        if (!path.endsWith("/preferences")) return procurement as T;
        if (init?.method !== "POST") return preferences as T;
        const payload = JSON.parse(String(init.body));
        calls.push(payload);
        return {
          ...preferences,
          revision: 6,
          watchlist: [
            {
              preset: "price_variance",
              threshold: "7.5",
              unit: "%",
              matching_findings: [],
            },
          ],
        } as T;
      },
    );
    const { user } = open({
      analytics_procurement: true,
      analytics_preferences_procurement: true,
    });
    await user.selectOptions(
      await screen.findByLabelText("Monitor preset"),
      "price_variance",
    );
    await user.type(screen.getByLabelText("Optional threshold (%)"), "7.5");
    await user.click(screen.getByRole("button", { name: "Save watch" }));
    expect(await screen.findByText("7.5 % · 0 matches")).toBeVisible();
    expect(calls).toEqual([
      expect.objectContaining({
        operation: "watch",
        preset: "price_variance",
        threshold: "7.5",
        unit: "%",
        expected_revision: 5,
      }),
    ]);
  });
});
