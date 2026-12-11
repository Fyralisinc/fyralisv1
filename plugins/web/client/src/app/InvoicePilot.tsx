import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState, type FormEvent } from "react";
import { ApiError } from "../api/client";
import { invoiceIntake } from "../api/invoiceIntake";
import { invoicesApi, type InvoiceChoice } from "../api/invoices";
import type { ArtifactRef } from "../api/work";
import type { InvoiceAskContext } from "../model";
import { ArtifactDownload } from "./ArtifactDownload";
import { InvoiceMediaReview } from "./InvoiceMediaReview";
import "../design/invoice-pilot.css";

const spreadsheetType =
  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
const kathmanduClock = new Intl.DateTimeFormat("en-US", {
  timeZone: "Asia/Kathmandu",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});
const findingLabels = {
  open: "Overdue receiving gap",
  resolved: "Resolved",
  needs_review: "Needs review",
};

function currentPostingCutoff(at?: Date) {
  const fields = Object.fromEntries(
    kathmanduClock.formatToParts(at).map(({ type, value }) => [type, value]),
  );
  return `${fields.year}-${fields.month}-${fields.day}T${fields.hour}:${fields.minute}`;
}

function readBase64(file: File) {
  return new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("The export could not be read."));
    reader.onload = () => resolve(String(reader.result).split(",", 2)[1]);
    reader.readAsDataURL(file);
  });
}

function importError(error: Error) {
  if (error instanceof ApiError && error.status === 403) {
    return "Your current access does not allow importing this export.";
  }
  if (error instanceof ApiError && error.status === 409) {
    return "The accepted revision has changed. Refresh the invoice before importing a revision.";
  }
  if (error instanceof ApiError && error.status === 413) {
    return "Choose a CSV or XLSX export of 16 MiB or less.";
  }
  if (error instanceof ApiError && error.status === 422) {
    return error.code === "invoice_request_invalid"
      ? "Enter a valid control total and check the worksheet name."
      : error.message;
  }
  return "The export could not be imported. Try again.";
}

function ImportExport({
  target,
  onAccepted,
}: {
  target?: InvoiceChoice;
  onAccepted: (reference: ArtifactRef) => void;
}) {
  const [file, setFile] = useState<File>();
  const [total, setTotal] = useState("");
  const [sheet, setSheet] = useState("");
  const command = useRef<string | undefined>(undefined);
  const form = useRef<HTMLFormElement>(null);
  const spreadsheet = file?.name.toLowerCase().endsWith(".xlsx");
  const submit = useMutation({
    mutationFn: async () => {
      if (!file) throw new Error("Choose an ERP export.");
      command.current ??= `erp-import:${crypto.randomUUID()}`;
      return invoiceIntake.importExport({
        command_id: command.current,
        content_base64: await readBase64(file),
        media_type: spreadsheet ? spreadsheetType : "text/csv",
        expected_total: total.trim(),
        ...(spreadsheet ? { sheet: sheet.trim() } : {}),
        ...(target
          ? {
              expected_invoice: target.revision.artifact_id,
              expected_revision: target.revision.logical_revision,
            }
          : {}),
      });
    },
    onSuccess(reference) {
      clear();
      form.current?.reset();
      setFile(undefined);
      setTotal("");
      setSheet("");
      onAccepted(reference);
    },
  });

  function clear() {
    command.current = undefined;
    submit.reset();
  }

  function importFile(event: FormEvent) {
    event.preventDefault();
    if (!submit.isPending) submit.mutate();
  }

  return (
    <form ref={form} className="invoice-import" onSubmit={importFile}>
      <fieldset disabled={submit.isPending}>
        <legend>
          {target
            ? `Import a new revision for ${target.invoice_id}`
            : "Import an ERP export"}
        </legend>
        <label>
          ERP export
          <input
            type="file"
            accept=".csv,.xlsx"
            onChange={(event) => {
              clear();
              setFile(event.target.files?.[0]);
            }}
            aria-required="true"
          />
        </label>
        {spreadsheet && (
          <label>
            Worksheet name
            <input
              value={sheet}
              onChange={(event) => {
                clear();
                setSheet(event.target.value);
              }}
              required
            />
          </label>
        )}
        <label>
          Control total (t)
          <input
            inputMode="decimal"
            value={total}
            onChange={(event) => {
              clear();
              setTotal(event.target.value);
            }}
            required
          />
        </label>
        <button
          className="home-primary"
          type="submit"
          disabled={!file || !total.trim() || (spreadsheet && !sheet.trim())}
        >
          {submit.isPending ? "Importing…" : "Import export"}
        </button>
      </fieldset>
      {submit.isError && (
        <p role="alert" className="local-error">
          {importError(submit.error)}
        </p>
      )}
    </form>
  );
}

function InvoiceDetail({
  invoice,
  identity,
  receivingCutoff,
  onAsk,
  onAskReceipts,
  onOpenWork,
}: {
  invoice: InvoiceChoice;
  identity: string;
  receivingCutoff?: string;
  onAsk?: (question: string) => void;
  onAskReceipts?: (context: InvoiceAskContext) => void;
  onOpenWork?: (workId: string) => void;
}) {
  const [cutoff, setCutoff] = useState(() =>
    currentPostingCutoff(
      receivingCutoff ? new Date(receivingCutoff) : undefined,
    ),
  );
  const asOf =
    receivingCutoff &&
    cutoff === currentPostingCutoff(new Date(receivingCutoff))
      ? receivingCutoff
      : `${cutoff}:00+05:45`;
  const facts = useQuery({
    queryKey: ["invoice-detail", identity, invoice.revision, asOf],
    queryFn: ({ signal }) =>
      invoiceIntake.read(
        invoice.revision.artifact_id,
        invoice.revision.logical_revision,
        asOf,
        signal,
      ),
    retry: false,
  });
  const invoiceFacts = facts.isError ? undefined : facts.data;
  const reportCutoff = invoiceFacts?.receipt_covered_through
    ? invoiceFacts.as_of
    : asOf;
  const reconciliation = useMutation({
    mutationFn: () => invoiceIntake.reconcile(invoice.revision, reportCutoff),
  });

  return (
    <section
      className="invoice-detail"
      aria-labelledby="invoice-detail-heading"
    >
      <header className="invoice-detail-heading">
        <div>
          <h2 id="invoice-detail-heading">{invoice.invoice_id}</h2>
          <p>
            {invoice.supplier_id} · {invoice.plant_id} · Revision{" "}
            {invoice.revision.logical_revision}
          </p>
        </div>
        {(onAsk || onOpenWork) && invoiceFacts && (
          <button
            className="home-primary"
            type="button"
            disabled={reconciliation.isPending}
            onClick={() => {
              if (onOpenWork) {
                reconciliation.mutate(undefined, {
                  onSuccess: ({ work }) => onOpenWork(work.request.command_id),
                });
              } else {
                onAsk?.(
                  `Prepare invoice reconciliation for ${invoice.invoice_id} using ERP invoice key ${invoice.revision.artifact_id}, revision ${invoice.revision.logical_revision}, as of ${reportCutoff}. Include original invoice and receipt references.`,
                );
              }
            }}
          >
            {reconciliation.isPending
              ? "Opening Work…"
              : "Prepare invoice reconciliation"}
          </button>
        )}
      </header>
      {onAskReceipts && invoiceFacts && (
        <button
          type="button"
          onClick={() =>
            onAskReceipts({
              invoice: invoice.revision.artifact_id,
              as_of: asOf,
            })
          }
        >
          Ask about receipt totals
        </button>
      )}
      {reconciliation.isError && (
        <p role="alert" className="local-error">
          {reconciliation.error instanceof ApiError &&
          reconciliation.error.status === 403
            ? "Your current access does not allow starting invoice reconciliation."
            : "Work could not be opened. Try preparing the invoice again."}
        </p>
      )}
      <label className="invoice-cutoff">
        Posting cutoff
        <input
          type="datetime-local"
          value={cutoff}
          disabled={reconciliation.isPending}
          onChange={(event) => {
            if (event.target.value) setCutoff(event.target.value);
          }}
        />
        <span>Asia/Kathmandu</span>
      </label>
      {facts.isPending && <p role="status">Reading the accepted invoice…</p>}
      {facts.isError && (
        <div role="alert">
          <p>The invoice could not be read with your current access.</p>
          <button type="button" onClick={() => void facts.refetch()}>
            Try again
          </button>
        </div>
      )}
      {invoiceFacts && (
        <>
          {invoiceFacts.receipt_covered_through ? (
            <p>
              Receiving records cover postings through{" "}
              {invoiceFacts.receipt_covered_through}. Figures are as of{" "}
              {invoiceFacts.as_of}.
            </p>
          ) : (
            <p>This export supplies no independent receiving cutoff.</p>
          )}
          <ArtifactDownload file={invoiceFacts.source.original}>
            {receivingCutoff
              ? "Download invoice rows from the batch"
              : "Download original ERP export"}
          </ArtifactDownload>
          <ul className="invoice-lines">
            {invoiceFacts.lines.map((line) => {
              const finding = invoiceFacts.findings?.find(
                (item) => item.line_id === line.line_id,
              );
              return (
                <li key={line.line_id}>
                  <h3>Invoice line {line.line_id}</h3>
                  {finding && (
                    <span
                      className={
                        finding.status === "open"
                          ? "invoice-overdue"
                          : undefined
                      }
                    >
                      {findingLabels[finding.status]}
                    </span>
                  )}
                  <dl>
                    <div>
                      <dt>Billed</dt>
                      <dd>
                        {line.billed} {line.unit}
                      </dd>
                    </div>
                    <div>
                      <dt>Net received</dt>
                      <dd>
                        {line.net_received} {line.unit}
                      </dd>
                    </div>
                    <div>
                      <dt>Gap</dt>
                      <dd>
                        {line.gap} {line.unit}
                      </dd>
                    </div>
                  </dl>
                  <details>
                    <summary>ERP rows</summary>
                    <p>
                      {invoiceFacts.source.sheet
                        ? `${invoiceFacts.source.sheet} · `
                        : ""}
                      Invoice row {line.invoice_row}
                    </p>
                    {Object.entries(line.receipt_rows).map(([receipt, row]) => (
                      <p key={receipt}>
                        Receipt {receipt} · Row {row}
                      </p>
                    ))}
                  </details>
                </li>
              );
            })}
            {invoiceFacts.findings
              ?.filter(
                (finding) =>
                  !invoiceFacts.lines.some(
                    (line) => line.line_id === finding.line_id,
                  ),
              )
              .map((finding) => (
                <li key={finding.finding_id}>
                  <h3>Invoice line {finding.line_id}</h3>
                  <p>
                    {findingLabels[finding.status]} · Missing from the accepted
                    revision
                  </p>
                </li>
              ))}
          </ul>
        </>
      )}
    </section>
  );
}

function DailyReceivingBrief({
  identity,
  onSelect,
}: {
  identity: string;
  onSelect?: (invoice: InvoiceChoice, asOf: string) => void;
}) {
  const [plant, setPlant] = useState("");
  const [cutoff, setCutoff] = useState(currentPostingCutoff);
  const [submitted, setSubmitted] = useState<{ plant: string; asOf: string }>();
  const brief = useQuery({
    queryKey: ["daily-receiving", identity, submitted],
    queryFn: ({ signal }) =>
      invoiceIntake.daily(submitted!.plant, submitted!.asOf, signal),
    enabled: Boolean(submitted),
    retry: false,
  });
  const open = useMutation({
    mutationFn: ({
      plant,
      revision,
      finding,
    }: {
      plant: string;
      revision: number;
      finding: string;
    }) => invoiceIntake.openException(plant, revision, finding),
    onSuccess: ({ invoice, as_of }) => onSelect?.(invoice, as_of),
  });
  const report = brief.isError ? null : brief.data?.report;
  return (
    <details>
      <summary>Daily receiving brief</summary>
      <form
        className="invoice-import"
        onSubmit={(event) => {
          event.preventDefault();
          open.reset();
          const target = { plant: plant.trim(), asOf: `${cutoff}:00+05:45` };
          if (
            target.plant === submitted?.plant &&
            target.asOf === submitted.asOf
          ) {
            void brief.refetch();
          } else {
            setSubmitted(target);
          }
        }}
      >
        <fieldset disabled={brief.isFetching || open.isPending}>
          <label>
            Plant{" "}
            <input
              value={plant}
              onChange={(e) => setPlant(e.target.value)}
              required
            />
          </label>
          <label>
            Expected posting cutoff in Nepal
            <input
              type="datetime-local"
              value={cutoff}
              onChange={(e) => setCutoff(e.target.value)}
              required
            />
          </label>
          <button type="submit" className="home-primary">
            Read brief
          </button>
        </fieldset>
      </form>
      {brief.isFetching && <p role="status">Reading receiving records…</p>}
      {brief.isError && (
        <p role="alert">
          The brief could not be read. Check the plant and cutoff, then try
          again.
        </p>
      )}
      {brief.data?.status === "awaiting_batch" && (
        <p role="status">
          {report
            ? "Waiting for the latest export. Showing the last verified brief."
            : "Waiting for the first complete export."}
        </p>
      )}
      {open.isError && (
        <p role="alert">Refresh the brief and reopen a current exception.</p>
      )}
      {report && (
        <section aria-label="Verified receiving brief">
          <p>
            Verified through{" "}
            {currentPostingCutoff(new Date(report.as_of)).replace("T", " ")}{" "}
            Nepal time
          </p>
          <ArtifactDownload file={report.invoices}>
            Invoice export
          </ArtifactDownload>{" "}
          <ArtifactDownload file={report.movements}>
            Receiving export
          </ArtifactDownload>
          {!report.findings.length && <p>No receiving exceptions.</p>}
          <ul className="invoice-lines">
            {report.findings.map((finding) => (
              <li key={finding.finding_id}>
                <h3>
                  {finding.invoice_id} · Line {finding.line_id}
                </h3>
                <p>
                  {finding.supplier_id} ·{" "}
                  {finding.invoice_row === null && "Last verified amounts · "}
                  {finding.billed} t billed · {finding.net_received} t received
                </p>
                <p>
                  {finding.status === "needs_review"
                    ? "Needs review"
                    : finding.status === "cleared"
                      ? "Cleared"
                      : `${finding.gap} t gap`}
                </p>
                {onSelect &&
                  submitted &&
                  brief.data?.revision &&
                  (finding.status === "open" ||
                    finding.status === "changed") && (
                    <button
                      type="button"
                      className="invoice-revise"
                      disabled={open.isPending || brief.isFetching}
                      onClick={() =>
                        open.mutate({
                          plant: submitted.plant,
                          revision: brief.data!.revision!.logical_revision,
                          finding: finding.finding_id,
                        })
                      }
                    >
                      Open exception for {finding.invoice_id}
                    </button>
                  )}
              </li>
            ))}
          </ul>
        </section>
      )}
    </details>
  );
}

export function InvoicePilot({
  identity,
  canImport,
  canReview = false,
  onAsk,
  onAskReceipts,
  onOpenWork,
}: {
  identity: string;
  canImport: boolean;
  canReview?: boolean;
  onAsk?: (question: string) => void;
  onAskReceipts?: (context: InvoiceAskContext) => void;
  onOpenWork?: (workId: string) => void;
}) {
  const queryClient = useQueryClient();
  const heading = useRef<HTMLHeadingElement>(null);
  const [offset, setOffset] = useState(0);
  const [selectedId, setSelectedId] = useState<string>();
  const [receivingSelection, setReceivingSelection] = useState<{
    invoice: InvoiceChoice;
    asOf: string;
  }>();
  const [revising, setRevising] = useState(false);
  const [accepted, setAccepted] = useState<number>();
  const listKey = ["invoice-list", identity];
  const list = useQuery({
    queryKey: [...listKey, offset],
    queryFn: ({ signal }) => invoicesApi.list(offset, signal),
    retry: false,
  });
  const page = list.isError ? undefined : list.data;
  const selected =
    receivingSelection?.invoice ??
    page?.invoices.find((item) => item.revision.artifact_id === selectedId);

  function importAccepted(reference: ArtifactRef) {
    setReceivingSelection(undefined);
    setAccepted(reference.logical_revision);
    setSelectedId(reference.artifact_id);
    setOffset(0);
    setRevising(false);
    void queryClient.invalidateQueries({ queryKey: listKey });
  }

  return (
    <main className="goal-home" aria-labelledby="invoice-pilot-heading">
      <div className="goal-home-inner invoice-pilot">
        <header className="goal-overview-heading">
          <h1 id="invoice-pilot-heading" ref={heading} tabIndex={-1}>
            Invoices
          </h1>
        </header>
        <DailyReceivingBrief
          identity={identity}
          onSelect={
            onOpenWork
              ? (invoice, asOf) => {
                  setReceivingSelection({ invoice, asOf });
                  setRevising(false);
                }
              : undefined
          }
        />
        {canImport && (
          <ImportExport
            key={revising && selected ? selected.key : "new"}
            target={revising ? selected : undefined}
            onAccepted={importAccepted}
          />
        )}
        {accepted && (
          <p role="status">ERP export accepted as revision {accepted}.</p>
        )}
        <section aria-labelledby="accepted-invoices-heading">
          <h2 id="accepted-invoices-heading">Accepted ERP invoices</h2>
          {list.isPending && <p role="status">Loading invoices…</p>}
          {list.isError && (
            <div role="alert">
              <p>Invoices could not be loaded.</p>
              <button type="button" onClick={() => void list.refetch()}>
                Try again
              </button>
            </div>
          )}
          {page?.invoices.length === 0 && <p>No accepted invoices.</p>}
          <ul className="invoice-list">
            {page?.invoices.map((invoice) => (
              <li key={invoice.key}>
                <button
                  type="button"
                  aria-pressed={invoice.key === selected?.key}
                  onClick={() => {
                    setReceivingSelection(undefined);
                    setSelectedId(invoice.revision.artifact_id);
                    setRevising(false);
                  }}
                >
                  {invoice.invoice_id}
                </button>
                <span>
                  {invoice.supplier_id} · {invoice.plant_id}
                </span>
              </li>
            ))}
          </ul>
          {(offset > 0 || page?.next_offset != null) && (
            <div className="invoice-pagination">
              {offset > 0 && (
                <button type="button" onClick={() => setOffset(0)}>
                  First page
                </button>
              )}
              {page?.next_offset != null && (
                <button
                  type="button"
                  onClick={() => setOffset(page.next_offset ?? 0)}
                >
                  Next page
                </button>
              )}
            </div>
          )}
        </section>
        {selected && (
          <>
            <InvoiceDetail
              key={selected.revision.sha256}
              invoice={selected}
              identity={identity}
              receivingCutoff={receivingSelection?.asOf}
              onAsk={onAsk}
              onAskReceipts={onAskReceipts}
              onOpenWork={onOpenWork}
            />
            {canImport && (
              <button
                type="button"
                className="invoice-revise"
                onClick={() => {
                  setRevising(true);
                  heading.current?.focus();
                }}
              >
                Import a new revision for {selected.invoice_id}
              </button>
            )}
          </>
        )}
        {canReview && (
          <InvoiceMediaReview identity={identity} invoice={selected} />
        )}
      </div>
    </main>
  );
}
