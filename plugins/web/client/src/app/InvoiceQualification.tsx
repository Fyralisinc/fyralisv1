import { useEffect, useId, useState } from "react";
import { invoicesApi, type InvoiceChoice } from "../api/invoices";
import type {
  InvoiceQualificationRow,
  WorkflowCommand,
  WorkflowProjection,
} from "../api/workflows";

type InvoiceBinding = Required<
  NonNullable<WorkflowProjection["invoice_qualification"]>
>;
type ExpectedRows = NonNullable<
  WorkflowProjection["qualification_expectation"]
>;
type Comparison = NonNullable<WorkflowProjection["qualification_differences"]>;
type FormRow = { lineId: string; gap: string; unit: string; receipts: string };
const emptyRow = (): FormRow => ({
  lineId: "",
  gap: "",
  unit: "t",
  receipts: "",
});

function quantityAndReceipts(row: InvoiceQualificationRow) {
  return [`${row.gap} ${row.unit}`, row.receipt_ids.join(", ")]
    .filter(Boolean)
    .join(" · ");
}

export function InvoiceQualificationComparison({
  expectation,
  differences,
}: {
  expectation?: ExpectedRows | null;
  differences?: Comparison | null;
}) {
  return (
    <>
      {expectation && (
        <section
          aria-label="Saved independent expectation"
          className="invoice-qualification-result"
        >
          <h4>Saved independent expectation</h4>
          {expectation.rows.length ? (
            <ul>
              {expectation.rows.map((row) => (
                <li key={row.line_id}>
                  Line {row.line_id} · {quantityAndReceipts(row)}
                </li>
              ))}
            </ul>
          ) : (
            <p>No lines expected.</p>
          )}
        </section>
      )}
      {!!differences?.length && (
        <section
          aria-label="Independent case comparison"
          className="invoice-qualification-result"
        >
          <h4>Independent case comparison</h4>
          <p role="alert">
            The result differs from your expectation. Correct the method before
            saving.
          </p>
          {differences.map((difference) => (
            <div key={difference.line_id}>
              <h5>Line {difference.line_id}</h5>
              <dl>
                <div>
                  <dt>Expected</dt>
                  <dd>
                    {difference.expected
                      ? quantityAndReceipts(difference.expected)
                      : "No expected line"}
                  </dd>
                </div>
                <div>
                  <dt>Actual</dt>
                  <dd>
                    {difference.actual
                      ? quantityAndReceipts(difference.actual)
                      : "Line missing from result"}
                  </dd>
                </div>
              </dl>
            </div>
          ))}
        </section>
      )}
    </>
  );
}

export function InvoiceQualificationForm({
  binding,
  disabled,
  submit,
}: {
  binding: InvoiceBinding;
  disabled: boolean;
  submit: (payload: WorkflowCommand["payload"]) => void;
}) {
  const [open, setOpen] = useState(false);
  const [invoices, setInvoices] = useState<InvoiceChoice[]>([]);
  const [offset, setOffset] = useState(0);
  const [nextOffset, setNextOffset] = useState<number | null>(null);
  const [loadAttempt, setLoadAttempt] = useState(0);
  const [listRequest, setListRequest] = useState<
    "loading" | "failed" | "ready"
  >("loading");
  const [invoiceKey, setInvoiceKey] = useState("");
  const [rows, setRows] = useState<FormRow[]>([emptyRow()]);
  const [error, setError] = useState("");
  const receiptInstructions = useId();

  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    void invoicesApi.list(offset, controller.signal).then(
      (page) => {
        if (controller.signal.aborted) return;
        setInvoices((previous) =>
          offset === 0
            ? page.invoices
            : [
                ...new Map(
                  [...previous, ...page.invoices].map((invoice) => [
                    invoice.key,
                    invoice,
                  ]),
                ).values(),
              ],
        );
        if (offset === 0) {
          setInvoiceKey((selected) =>
            page.invoices.some((invoice) => invoice.key === selected)
              ? selected
              : "",
          );
        }
        setNextOffset(page.next_offset);
        setListRequest("ready");
      },
      () => {
        if (!controller.signal.aborted) setListRequest("failed");
      },
    );
    return () => controller.abort();
  }, [open, offset, loadAttempt]);

  function refreshInvoices() {
    setOffset(0);
    setListRequest("loading");
    setLoadAttempt((count) => count + 1);
  }

  function updateRow(index: number, field: keyof FormRow, value: string) {
    setRows((current) =>
      current.map((row, rowIndex) =>
        rowIndex === index ? { ...row, [field]: value } : row,
      ),
    );
  }

  function runCase() {
    const invoice = invoices.find((candidate) => candidate.key === invoiceKey);
    if (!invoice) {
      setError("Choose an invoice to validate.");
      return;
    }
    const expected: InvoiceQualificationRow[] = rows.map((row) => ({
      line_id: row.lineId.trim(),
      gap: row.gap.trim(),
      unit: row.unit.trim(),
      receipt_ids: row.receipts
        .split(",")
        .map((entry) => entry.trim())
        .filter(Boolean),
    }));
    if (
      expected.some(
        (row) =>
          !row.line_id ||
          !row.unit ||
          !/^(?:\d+(?:\.\d+)?|\.\d+)$/.test(row.gap),
      )
    ) {
      setError(
        "Enter a line ID, decimal quantity, and unit for each expected line.",
      );
      return;
    }
    if (new Set(expected.map((row) => row.line_id)).size !== expected.length) {
      setError("Enter each expected line once.");
      return;
    }
    const output = `invoice-case-${crypto.randomUUID()}.json`;
    setError("");
    submit({
      invoice_revision: invoice.revision.logical_revision,
      values: {
        [binding.invoice_slot]: invoice.revision.artifact_id,
        [binding.output_slot]: output,
      },
      expected_artifacts: [
        {
          resource_id: binding.resource_id,
          artifact_id: output,
          format: "json",
          expected_json: JSON.stringify(expected),
        },
      ],
    });
  }

  return (
    <details
      className="workflow-reviewed-approach invoice-qualification-form"
      onToggle={(event) => {
        const opening = event.currentTarget.open;
        setOpen(opening);
        if (opening) refreshInvoices();
      }}
    >
      <summary>Set up an independent case</summary>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          runCase();
        }}
      >
        <label>
          Independent invoice
          <select
            disabled={disabled || listRequest !== "ready"}
            value={invoiceKey}
            onChange={(event) => setInvoiceKey(event.target.value)}
          >
            <option value="">Choose an invoice</option>
            {invoices.map((invoice) => (
              <option key={invoice.key} value={invoice.key}>
                {invoice.invoice_id} · {invoice.supplier_id} ·{" "}
                {invoice.plant_id}
              </option>
            ))}
          </select>
        </label>
        {listRequest === "loading" && <p role="status">Loading invoices…</p>}
        {listRequest === "ready" && !invoices.length && nextOffset === null && (
          <p>No invoices available to validate.</p>
        )}
        {listRequest === "ready" && (
          <button type="button" disabled={disabled} onClick={refreshInvoices}>
            Refresh invoice list
          </button>
        )}
        {listRequest === "failed" && (
          <div>
            <p role="alert">Could not load the invoice list.</p>
            <button
              type="button"
              disabled={disabled}
              onClick={() => {
                setListRequest("loading");
                setLoadAttempt((count) => count + 1);
              }}
            >
              Retry invoice list
            </button>
          </div>
        )}
        {listRequest === "ready" && nextOffset !== null && (
          <button
            type="button"
            disabled={disabled}
            onClick={() => {
              setListRequest("loading");
              setOffset(nextOffset);
            }}
          >
            Load more invoices
          </button>
        )}
        <fieldset disabled={disabled}>
          <legend>Expected lines</legend>
          {!!rows.length && (
            <p id={receiptInstructions}>
              Separate multiple receipt IDs with commas.
            </p>
          )}
          {rows.map((row, index) => (
            <div
              key={index}
              className="invoice-qualification-row"
              role="group"
              aria-label={`Expected line ${index + 1}`}
            >
              <label>
                Expected invoice line
                <input
                  maxLength={200}
                  value={row.lineId}
                  onChange={(event) =>
                    updateRow(index, "lineId", event.target.value)
                  }
                />
              </label>
              <label>
                Expected quantity
                <input
                  inputMode="decimal"
                  maxLength={32}
                  value={row.gap}
                  onChange={(event) =>
                    updateRow(index, "gap", event.target.value)
                  }
                />
              </label>
              <label>
                Expected unit
                <input
                  maxLength={32}
                  value={row.unit}
                  onChange={(event) =>
                    updateRow(index, "unit", event.target.value)
                  }
                />
              </label>
              <label>
                Expected receipt IDs
                <input
                  aria-describedby={receiptInstructions}
                  maxLength={2000}
                  value={row.receipts}
                  onChange={(event) =>
                    updateRow(index, "receipts", event.target.value)
                  }
                />
              </label>
              <button
                type="button"
                aria-label={`Remove expected line ${index + 1}`}
                onClick={() =>
                  setRows((current) =>
                    current.filter((_row, rowIndex) => rowIndex !== index),
                  )
                }
              >
                Remove line
              </button>
            </div>
          ))}
          {!rows.length && <p>No lines expected.</p>}
          <button
            type="button"
            onClick={() => setRows((current) => [...current, emptyRow()])}
          >
            Add expected line
          </button>
        </fieldset>
        {error && <p role="alert">{error}</p>}
        <button
          type="submit"
          disabled={disabled || listRequest !== "ready" || !invoiceKey}
        >
          Run independent case
        </button>
      </form>
    </details>
  );
}
