import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, request } from "../api/client";
import type { InvoiceAskContext } from "../model";
import { InvoicePilot } from "./InvoicePilot";

vi.mock("../api/client", async () => ({
  ...(await vi.importActual("../api/client")),
  request: vi.fn(),
}));

const original = {
  resource_id: "erp-invoices",
  artifact_id: "invoice-a",
  logical_revision: 1,
  sha256: "a".repeat(64),
  media_type: "text/csv",
  byte_count: 9,
};

function show(
  canImport: boolean,
  canReview = false,
  onOpenWork?: (workId: string) => void,
  onAskReceipts?: (context: InvoiceAskContext) => void,
) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  render(
    <QueryClientProvider client={queryClient}>
      <InvoicePilot
        identity="fixture-operator"
        canImport={canImport}
        canReview={canReview}
        onOpenWork={onOpenWork}
        onAskReceipts={onAskReceipts}
      />
    </QueryClientProvider>,
  );
  return userEvent.setup();
}

describe("signed invoice workspace", () => {
  beforeEach(() => {
    vi.mocked(request).mockReset();
    vi.mocked(request).mockResolvedValue({ invoices: [], next_offset: null });
  });

  it("opens the invoice and its verified cutoff from a daily exception", async () => {
    const asOf = "2026-11-30T11:12:35Z";
    vi.mocked(request).mockImplementation(async <T,>(url: string) => {
      if (url.startsWith("/invoices/daily?"))
        return {
          status: "awaiting_batch",
          revision: original,
          report: {
            as_of: asOf,
            invoices: original,
            movements: original,
            findings: [
              {
                finding_id: "finding-a",
                invoice_id: "INV-A",
                supplier_id: "SUP-8",
                line_id: "L1",
                status: "open",
                billed: "17",
                net_received: "15.5",
                gap: "1.5",
              },
            ],
          },
        } as T;
      if (url === "/invoices/daily/exception")
        return {
          as_of: asOf,
          invoice: {
            key: "invoice-key",
            invoice_id: "INV-A",
            supplier_id: "SUP-8",
            plant_id: "PLANT-1",
            revision: original,
          },
        } as T;
      if (url.startsWith("/invoices/invoice-a?"))
        return {
          invoice_id: "INV-A",
          as_of: asOf,
          receipt_covered_through: asOf,
          source: { original, sheet: null },
          lines: [],
        } as T;
      if (url.endsWith("/reconcile"))
        return {
          work: { request: { command_id: "work:daily" } },
        } as T;
      return { invoices: [], next_offset: null } as T;
    });
    const opened = vi.fn();
    const user = show(false, false, opened);
    await user.click(screen.getByText("Daily receiving brief"));
    await user.type(screen.getByLabelText("Plant"), "PLANT-1");
    await user.click(screen.getByRole("button", { name: "Read brief" }));
    expect(
      await screen.findByText(/showing the last verified brief/i),
    ).toBeVisible();
    await user.click(
      screen.getByRole("button", { name: "Open exception for INV-A" }),
    );
    const prepare = await screen.findByRole("button", {
      name: "Prepare invoice reconciliation",
    });
    expect(opened).not.toHaveBeenCalled();
    await user.click(prepare);
    await waitFor(() => expect(opened).toHaveBeenCalledWith("work:daily"));
    const call = vi
      .mocked(request)
      .mock.calls.find(([url]) => url.endsWith("/reconcile"));
    expect(JSON.parse(String(call?.[1]?.body))).toMatchObject({ as_of: asOf });
  });

  it("corrects a rejected control total and shows the accepted invoice", async () => {
    let published = false;
    const commands: Record<string, unknown>[] = [];
    vi.mocked(request).mockImplementation(
      async <T,>(path: string, init?: RequestInit) => {
        if (path === "/invoices/import") {
          const payload = JSON.parse(String(init?.body));
          commands.push(payload);
          if (payload.expected_total !== "17.0") {
            throw new ApiError(
              422,
              "invoice_invalid",
              "Control total differs from the export.",
            );
          }
          published = true;
          return original as T;
        }
        if (path.startsWith("/invoices/invoice-a?")) {
          return {
            invoice_id: "INV-A",
            source: { original, sheet: null },
            lines: [
              {
                line_id: "A-01",
                billed: "17.0",
                net_received: "15.5",
                gap: "1.5",
                unit: "t",
                invoice_row: 2,
                receipt_rows: { "GR-A": 3 },
              },
            ],
            findings: [
              {
                finding_id: "finding-a",
                line_id: "A-01",
                status: "open",
                gap: "1.5",
              },
            ],
          } as T;
        }
        return {
          invoices: published
            ? [
                {
                  key: "A",
                  invoice_id: "INV-A",
                  supplier_id: "SUP-8",
                  plant_id: "PLANT-1",
                  revision: original,
                },
              ]
            : [],
          next_offset: null,
        } as T;
      },
    );
    const user = show(true);
    await user.upload(
      screen.getByLabelText("ERP export"),
      new File(["abc"], "invoice.csv", { type: "text/csv" }),
    );
    const total = screen.getByLabelText("Control total (t)");
    await user.type(total, "16");
    await user.click(screen.getByRole("button", { name: "Import export" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Control total differs",
    );
    expect(
      screen.getByLabelText<HTMLInputElement>("ERP export").files?.[0].name,
    ).toBe("invoice.csv");
    expect(screen.queryByRole("button", { name: "INV-A" })).toBeNull();

    await user.clear(total);
    await user.type(total, "17.0");
    await user.click(screen.getByRole("button", { name: "Import export" }));
    expect(await screen.findByRole("button", { name: "INV-A" })).toBeVisible();
    expect(await screen.findByText("Overdue receiving gap")).toBeVisible();
    expect(screen.getByText("15.5 t")).toBeVisible();
    await user.click(screen.getByText("ERP rows"));
    expect(screen.getByText("Receipt GR-A · Row 3")).toBeVisible();
    expect(commands).toHaveLength(2);
    expect(commands[1]).toMatchObject({
      content_base64: "YWJj",
      media_type: "text/csv",
      expected_total: "17.0",
    });
    expect(commands[0].command_id).not.toEqual(commands[1].command_id);

    await user.click(
      screen.getByRole("button", { name: "Import a new revision for INV-A" }),
    );
    const amendment = within(
      screen.getByRole("group", { name: "Import a new revision for INV-A" }),
    );
    await user.upload(
      amendment.getByLabelText("ERP export"),
      new File(["corrected"], "amended.csv"),
    );
    await user.type(amendment.getByLabelText("Control total (t)"), "17.0");
    await user.click(amendment.getByRole("button", { name: "Import export" }));
    await waitFor(() =>
      expect(commands[2]).toMatchObject({
        expected_invoice: "invoice-a",
        expected_revision: 1,
      }),
    );
  });

  it("keeps import controls out of a signed read-only session", async () => {
    show(false);
    expect(await screen.findByText("No accepted invoices.")).toBeVisible();
    expect(screen.queryByLabelText("ERP export")).toBeNull();
  });

  it.each([false, true])(
    "starts Work at its covered cutoff (receiving controls %s)",
    async (controlled) => {
      const coveredThrough = "2026-11-30T10:12:00+05:45";
      vi.mocked(request).mockImplementation(async <T,>(url: string) => {
        if (url.endsWith("/reconcile")) {
          return {
            work: { request: { command_id: "work:reconcile-fixture" } },
          } as T;
        }
        if (url.startsWith("/invoices/invoice-a?")) {
          return {
            invoice_id: "INV-A",
            source: { original, sheet: null },
            ...(controlled
              ? {
                  receipt_covered_through: coveredThrough,
                  as_of: coveredThrough,
                }
              : {}),
            lines: [],
          } as T;
        }
        return {
          invoices: [
            {
              key: "A",
              invoice_id: "INV-A",
              supplier_id: "SUP-8",
              plant_id: "PLANT-1",
              revision: original,
            },
          ],
        } as T;
      });
      const opened = vi.fn();
      const askReceipts = vi.fn();
      const user = show(false, false, opened, askReceipts);
      await user.click(await screen.findByRole("button", { name: "INV-A" }));
      const prepare = await screen.findByRole("button", {
        name: "Prepare invoice reconciliation",
      });
      expect(
        vi
          .mocked(request)
          .mock.calls.some(([url]) => url.endsWith("/reconcile")),
      ).toBe(false);
      await user.click(
        screen.getByRole("button", { name: "Ask about receipt totals" }),
      );
      expect(askReceipts).toHaveBeenCalledWith({
        invoice: "invoice-a",
        as_of: expect.stringMatching(/\+05:45$/),
      });
      expect(opened).not.toHaveBeenCalled();
      if (controlled) {
        expect(
          screen.getByText(/receiving records cover postings through/i),
        ).toBeVisible();
      } else {
        expect(
          screen.getByText(/no independent receiving cutoff/i),
        ).toBeVisible();
      }
      await user.click(prepare);
      await waitFor(() =>
        expect(opened).toHaveBeenCalledWith("work:reconcile-fixture"),
      );
      const call = vi
        .mocked(request)
        .mock.calls.find(([url]) => url === "/invoices/invoice-a/reconcile");
      expect(JSON.parse(String(call?.[1]?.body))).toMatchObject({
        invoice: "invoice-a",
        invoice_revision: 1,
        as_of: controlled ? coveredThrough : expect.stringMatching(/\+05:45$/),
      });
    },
  );

  it("corrects the captured reading and links its evidence to the selected ERP invoice", async () => {
    const path = "/jagadamba/whatsapp/intake";
    const review = {
      event_id: "submission-1",
      revision: 1,
      invoice_key: "A",
      evidence_id: "reading-1",
      observed_value: "17.8 t",
      value: "17.0 t",
      reviewer_id: "Finance",
    };
    let saved = false;
    vi.mocked(request).mockImplementation(async <T,>(url: string) => {
      if (url === `${path}/submission-1/review`) {
        saved = true;
        return review as T;
      }
      if (url === path) {
        return {
          items: [
            {
              event_id: "submission-1",
              media_kind: "document",
              received_at: "2026-12-02T10:00:00Z",
              readings: [
                {
                  evidence_id: "reading-1",
                  source_locator: "Page 1",
                  text: "17.8 t",
                },
              ],
              current_review: saved ? review : null,
            },
          ],
        } as T;
      }
      if (url.startsWith("/invoices/invoice-a?")) {
        return {
          invoice_id: "INV-A",
          source: { original, sheet: null },
          lines: [],
        } as T;
      }
      return {
        invoices: [
          {
            key: "A",
            invoice_id: "INV-A",
            supplier_id: "SUP-8",
            plant_id: "PLANT-1",
            revision: original,
          },
        ],
        next_offset: null,
      } as T;
    });

    const user = show(false, true);
    await user.click(await screen.findByRole("button", { name: "INV-A" }));
    await user.click(await screen.findByText("Document"));
    const field = screen.getByLabelText("Reviewed reading");
    expect(field).toHaveValue("17.8 t");
    await user.clear(field);
    await user.type(field, "17.0 t");
    await user.click(
      screen.getByRole("button", { name: "Save review for INV-A" }),
    );
    expect(
      await screen.findByText("Reviewed by Finance · Revision 1"),
    ).toBeVisible();
    const command = vi
      .mocked(request)
      .mock.calls.find(([url]) => url.endsWith("/review"))?.[1];
    expect(JSON.parse(String(command?.body))).toEqual({
      expected_revision: 0,
      invoice_key: "A",
      evidence_id: "reading-1",
      value: "17.0 t",
    });
  });
});
