import { useMutation } from "@tanstack/react-query";
import { useRef, useState, type FormEvent } from "react";
import { analyticsApi, type AnalyticsDomain } from "../api/analytics";
import { ApiError } from "../api/client";

const spreadsheetType =
  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";

export const kathmanduOffset = "+05:45";
export function inKathmandu(value: string) {
  if (!value) return "";
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Kathmandu",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).formatToParts(new Date(value));
  const date = Object.fromEntries(
    parts.map(({ type, value }) => [type, value]),
  );
  return `${date.year}-${date.month}-${date.day}T${date.hour}:${date.minute}`;
}

export function fromKathmandu(value: string) {
  return `${value}:00${kathmanduOffset}`;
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
  if (error instanceof ApiError) {
    if (error.status === 403)
      return "Your current access does not allow importing this export.";
    if (error.status === 409)
      return "The accepted revision has changed. Refresh results and retry.";
    if (error.status === 413) return "Choose a smaller ERP export.";
    if (error.status === 422) {
      return error.code === error.message
        ? "Check the cutoff, row count, control totals and export format."
        : error.message;
    }
  }
  return "The ERP export could not be accepted. Your inputs are still available.";
}

export function AnalyticsImport({
  domain,
  revision,
  revisionState,
  onAccepted,
}: {
  domain: AnalyticsDomain;
  revision?: number;
  revisionState: "checking" | "known" | "unavailable";
  onAccepted: (revision: number) => void;
}) {
  const [file, setFile] = useState<File>();
  const [currencies, setCurrencies] = useState([0]);
  const form = useRef<HTMLFormElement>(null);
  const command = useRef<string | undefined>(undefined);
  const totalsAreRequired = domain === "receivables";
  const spreadsheet = file?.name.toLowerCase().endsWith(".xlsx");
  const submit = useMutation({
    mutationFn: ({
      data,
      exportFile,
    }: {
      data: FormData;
      exportFile: File;
    }) => {
      const amount = (name: string) => String(data.get(name) ?? "").trim();
      const expectedRows = Number(amount("row-count"));
      const fields = currencies.map(
        (index) =>
          [
            amount(`currency-${index}`).toUpperCase(),
            amount(`total-${index}`),
          ] as const,
      );
      const expectedTotal = totalsAreRequired
        ? Object.fromEntries(fields)
        : amount("total") || undefined;
      if (
        totalsAreRequired &&
        Object.keys(expectedTotal ?? {}).length !== fields.length
      ) {
        throw new ApiError(
          422,
          "duplicate_control_currency",
          "Use one total per currency.",
        );
      }
      command.current ??= `analytics-import:${crypto.randomUUID()}`;
      const commandId = command.current;
      return readBase64(exportFile).then((content_base64) =>
        analyticsApi.accept(domain, {
          command_id: commandId,
          content_base64,
          media_type: spreadsheet ? spreadsheetType : "text/csv",
          expected_rows: expectedRows,
          expected_total: expectedTotal,
          as_of: fromKathmandu(amount("cutoff")),
          expected_revision: revision,
          sheet: spreadsheet ? amount("sheet") : undefined,
        }),
      );
    },
    onSuccess(result) {
      form.current?.reset();
      resetCommand();
      setFile(undefined);
      setCurrencies([0]);
      onAccepted(result.snapshot.logical_revision);
    },
  });

  function resetCommand() {
    command.current = undefined;
    submit.reset();
  }

  function importExport(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file || submit.isPending || revisionState !== "known") return;
    submit.mutate({
      data: new FormData(event.currentTarget),
      exportFile: file,
    });
  }

  return (
    <details className="analytics-import">
      <summary>Import an ERP export</summary>
      <form ref={form} onSubmit={importExport} onChange={resetCommand}>
        <fieldset disabled={submit.isPending || revisionState !== "known"}>
          <legend>
            {revisionState === "checking"
              ? "Checking the accepted revision"
              : revisionState === "unavailable"
                ? "Accepted revision unavailable"
                : revision
                  ? `Replace accepted revision ${revision}`
                  : "Accept the first revision"}
          </legend>
          <div className="analytics-form-fields">
            <label>
              ERP export
              <input
                type="file"
                accept=".csv,.xlsx"
                aria-required="true"
                onChange={(event) => setFile(event.target.files?.[0])}
              />
            </label>
            {spreadsheet && (
              <label>
                Worksheet name
                <input name="sheet" required maxLength={31} />
              </label>
            )}
            <label>
              Export cutoff (Kathmandu)
              <input name="cutoff" type="datetime-local" required />
            </label>
            <label>
              Expected rows
              <input name="row-count" type="number" min={1} step={1} required />
            </label>
            {!totalsAreRequired && (
              <label>
                Control total
                <input name="total" inputMode="decimal" />
              </label>
            )}
          </div>
          {totalsAreRequired && (
            <div className="analytics-totals">
              {currencies.map((index) => (
                <div key={index}>
                  <label>
                    Currency
                    <input
                      name={`currency-${index}`}
                      required
                      pattern="[A-Za-z]{3}"
                      maxLength={3}
                    />
                  </label>
                  <label>
                    Control total
                    <input
                      name={`total-${index}`}
                      inputMode="decimal"
                      required
                    />
                  </label>
                  {index !== 0 && (
                    <button
                      className="analytics-secondary"
                      type="button"
                      onClick={() => {
                        resetCommand();
                        setCurrencies((values) =>
                          values.filter((value) => value !== index),
                        );
                      }}
                    >
                      Remove currency
                    </button>
                  )}
                </div>
              ))}
              <button
                className="analytics-secondary"
                type="button"
                onClick={() => {
                  resetCommand();
                  setCurrencies((values) => [
                    ...values,
                    Math.max(...values) + 1,
                  ]);
                }}
              >
                Add currency total
              </button>
            </div>
          )}
          <button
            className="home-primary"
            type="submit"
            disabled={!file || submit.isPending}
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
    </details>
  );
}
