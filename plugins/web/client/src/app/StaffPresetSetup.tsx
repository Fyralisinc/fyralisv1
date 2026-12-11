import { useId, useRef, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ApiError, currentSessionVersion, request } from "../api/client";
import { fileBase64, workApi, type ArtifactRef } from "../api/work";
import type { CapabilityBindingRef } from "../api/workflows";
import type { StaffCasePreview } from "../model";
import {
  postStaffCase,
  staffCasePath,
  useStaffCaseConfirmation,
} from "./StaffCaseActivation";
import { ArtifactDownload } from "./ArtifactDownload";
import "../design/staff-preset-setup.css";

type SetupSource = {
  key: string;
  label: string;
  resource_id: string;
  artifact_id: string;
  revision: number | null;
  columns: string[];
  status: "missing" | "unavailable" | "invalid" | "ready";
  reference: ArtifactRef | null;
  row_count: number | null;
  sample: { row: number; cells: Record<string, string> } | null;
  detail: string | null;
  can_import: boolean;
};

type Setup = {
  title: string;
  method: CapabilityBindingRef;
  sources: SetupSource[];
  can_review: boolean;
  recipients: {
    role: string;
    principal_id: string;
    name?: string | null;
    question: string;
  }[];
  channel: "web" | "simulated_whatsapp" | null;
  effect: string | null;
};

const headings: Record<string, string> = {
  account: "Dealer account",
  bill: "Invoice number",
  overdue_rupees: "Overdue amount (NPR)",
  days_late: "Days overdue",
  posting: "Posting ID",
  allocated_rupees: "Allocated amount",
  currency: "Currency",
};

function ExportImport({
  source,
  onClose,
  onImported,
}: {
  source: SetupSource;
  onClose: () => void;
  onImported: (notice: string) => void;
}) {
  const fileId = useId();
  const [selection, setSelection] = useState<{
    file: File;
    commandId: string;
  }>();
  const importExport = useMutation({
    mutationFn: async ({ file, commandId }: NonNullable<typeof selection>) => {
      const sessionVersion = currentSessionVersion();
      const data = await fileBase64(file);
      if (sessionVersion !== currentSessionVersion())
        throw new ApiError(401, "session_changed");
      return workApi.upload({
        command_id: commandId,
        resource_id: source.resource_id,
        artifact_id: source.artifact_id,
        expected_revision: source.revision,
        media_type: "text/csv",
        data_base64: data,
      });
    },
    onSuccess: ({ artifact }) =>
      onImported(
        `Imported ${source.label}, revision ${artifact.logical_revision}.`,
      ),
    retry: false,
  });
  const error = importExport.error;
  const revisionChanged =
    error instanceof ApiError && error.code === "revision_conflict";
  return (
    <form
      className="preset-export-import"
      onSubmit={(event) => {
        event.preventDefault();
        if (selection && !importExport.isPending && !revisionChanged)
          importExport.mutate(selection);
      }}
    >
      <p>
        {source.revision == null
          ? `Import the first revision of ${source.artifact_id}.`
          : `Replace revision ${source.revision} of ${source.artifact_id} with a corrected export.`}
      </p>
      <label htmlFor={fileId}>CSV export</label>
      <input
        id={fileId}
        type="file"
        accept=".csv,text/csv"
        aria-required="true"
        disabled={importExport.isPending || revisionChanged}
        onChange={(event) => {
          const file = event.target.files?.[0];
          setSelection(
            file ? { file, commandId: crypto.randomUUID() } : undefined,
          );
          importExport.reset();
        }}
      />
      <div className="preset-setup-actions">
        <button
          type="submit"
          disabled={!selection || importExport.isPending || revisionChanged}
        >
          {importExport.isPending
            ? "Importing…"
            : source.revision == null
              ? "Import export"
              : "Import corrected export"}
        </button>
        <button
          type="button"
          disabled={importExport.isPending}
          onClick={onClose}
        >
          {revisionChanged ? "Refresh accepted exports" : "Cancel import"}
        </button>
      </div>
      {error && (
        <p role="alert">
          {revisionChanged
            ? "Another revision was imported. Refresh before replacing it."
            : error instanceof ApiError &&
                (error.status === 403 || error.code === "not_authorized")
              ? "Your import access changed. Ask an authorized source importer to upload this file."
              : error instanceof ApiError
                ? "The upload was not accepted. Check the CSV file and try again."
                : error.message}
        </p>
      )}
    </form>
  );
}

function ExportPreview({
  source,
  correcting,
  locked,
  onCorrect,
  onCancel,
  onImported,
}: {
  source: SetupSource;
  correcting: boolean;
  locked: boolean;
  onCorrect: () => void;
  onCancel: () => void;
  onImported: (notice: string) => void;
}) {
  const importHelp = (
    <p>
      Ask a source importer to open this setup and upload a CSV for{" "}
      <strong>{source.artifact_id}</strong> in {source.resource_id}. Then
      refresh the accepted exports.
    </p>
  );
  const status = {
    missing: "Export needed",
    unavailable: "Accepted export unavailable",
    invalid: "Correction needed",
    ready: `Revision ${source.revision}`,
  }[source.status];
  return (
    <section className="preset-setup-export">
      <div className="preset-setup-export-title">
        <h4>{source.label}</h4>
        <span>{status}</span>
      </div>
      {source.detail && <p className="preset-setup-problem">{source.detail}</p>}
      {source.row_count !== null && (
        <p className="preset-setup-meta">
          {source.row_count} {source.row_count === 1 ? "row" : "rows"} in this
          export
          {source.sample && ` · Sample from row ${source.sample.row}`}
        </p>
      )}
      <dl className="preset-setup-map">
        {source.columns.map((column) => (
          <div key={column}>
            <dt>
              {headings[column] ?? column.replaceAll("_", " ")}
              {headings[column] && <small>{column}</small>}
            </dt>
            {source.sample && <dd>{source.sample.cells[column] || "Blank"}</dd>}
          </div>
        ))}
      </dl>
      <div className="preset-setup-actions">
        {source.reference && (
          <ArtifactDownload file={source.reference}>
            Download revision {source.revision}
          </ArtifactDownload>
        )}
        {source.can_import && !correcting && (
          <button type="button" disabled={locked} onClick={onCorrect}>
            {source.revision === null ? "Import export" : "Correct export"}
          </button>
        )}
      </div>
      {correcting && source.can_import && (
        <ExportImport
          source={source}
          onClose={onCancel}
          onImported={onImported}
        />
      )}
      {!source.can_import &&
        (source.status === "ready" ? (
          <details>
            <summary>Replace this export</summary>
            {importHelp}
          </details>
        ) : (
          importHelp
        ))}
    </section>
  );
}

export function StaffPresetSetup({
  preset,
  identity,
  onConfirmed,
}: {
  preset: string;
  identity?: string;
  onConfirmed?: (subscriptionId: string) => void;
}) {
  const path = `${staffCasePath}/setup/${encodeURIComponent(preset)}`;
  const setup = useQuery({
    queryKey: ["staff-preset-setup", identity, preset],
    queryFn: ({ signal }) => request<Setup>(path, { signal }),
    retry: false,
    gcTime: 0,
  });
  const [editing, setEditing] = useState<string>();
  const [notice, setNotice] = useState("");
  const reviewId = useRef<{ key: string; id: string }>(null);
  const [issued, setIssued] = useState<{
    key: string;
    review: StaffCasePreview;
  }>();
  const review = useMutation({
    mutationFn: ({
      model,
      key,
      id,
    }: {
      model: Setup;
      key: string;
      id: string;
    }) =>
      postStaffCase<StaffCasePreview>(path + "/review", {
        request_id: id,
        method: model.method,
        sources: Object.fromEntries(
          model.sources.map((source) => [source.key, source.reference]),
        ),
      }).then((response) => ({ key, review: response })),
    onSuccess: setIssued,
    onError: (error) => {
      if (error instanceof ApiError && error.status < 500)
        reviewId.current = null;
    },
    retry: false,
  });
  const confirm = useStaffCaseConfirmation(() => {
    setIssued(undefined);
    reviewId.current = null;
  });
  function refresh(message = "") {
    setEditing(undefined);
    setNotice(message);
    setIssued(undefined);
    reviewId.current = null;
    confirm.reset();
    review.reset();
    void setup.refetch();
  }

  if (confirm.data)
    return (
      <section className="preset-setup" aria-label="Follow-up setup">
        <h3>Follow-up activated</h3>
        <p role="status">
          The case monitor is active. Open Work to find the resulting cases.
        </p>
      </section>
    );
  if (setup.isPending) return <p role="status">Checking accepted exports…</p>;
  if (setup.isError || !setup.data)
    return (
      <section className="preset-setup" aria-label="Follow-up setup">
        <p role="alert">
          {setup.error instanceof ApiError &&
          [403, 404].includes(setup.error.status)
            ? "Setup is unavailable for this routine or account. Check the installation and your access."
            : "The accepted exports could not be loaded."}
        </p>
        <button type="button" onClick={() => refresh()}>
          Refresh accepted exports
        </button>
      </section>
    );
  const model = setup.data;
  const selected = JSON.stringify([
    model.method,
    model.can_review,
    model.recipients,
    model.sources.map((source) => [
      source.key,
      source.status,
      source.reference,
    ]),
  ]);
  const approved = issued?.key === selected ? issued.review : undefined;
  const busy = review.isPending || confirm.isPending || setup.isFetching;
  const ready = model.sources.every((source) => source.status === "ready");
  const canReview = ready && !busy && !editing;
  const error = review.error ?? confirm.error;
  return (
    <section className="preset-setup" aria-label={`${model.title} setup`}>
      <header>
        <h3>Set up {model.title.toLowerCase()}</h3>
        <p className="preset-setup-meta">
          Routine version {model.method.capability_version} · Binding{" "}
          {model.method.binding_version}
        </p>
      </header>
      <div className="preset-setup-exports">
        {model.sources.map((source) => (
          <ExportPreview
            key={source.key}
            source={source}
            correcting={editing === source.key}
            locked={busy || !!editing}
            onCorrect={() => {
              setIssued(undefined);
              setEditing(source.key);
            }}
            onCancel={() => refresh()}
            onImported={refresh}
          />
        ))}
      </div>
      {notice && <p role="status">{notice}</p>}
      {model.can_review ? (
        <section className="preset-setup-effect">
          <h4>What activation does</h4>
          <p>{model.effect}</p>
          <h4>
            {model.channel === "web"
              ? "Recipients in Fyralis"
              : "Recipients in the simulated staff inbox"}
          </h4>
          <ul>
            {model.recipients.map((recipient) => (
              <li key={recipient.role}>
                <strong>{recipient.name ?? recipient.principal_id}</strong>
                {recipient.name &&
                  recipient.name !== recipient.principal_id && (
                    <span className="preset-setup-meta">
                      {" "}
                      · {recipient.principal_id}
                    </span>
                  )}{" "}
                ({recipient.role})
              </li>
            ))}
          </ul>
        </section>
      ) : (
        <p>
          The workflow reviewer can refresh the exports and continue setup after
          your import.
        </p>
      )}
      {error && (
        <p role="alert">
          {error instanceof ApiError && error.status === 422
            ? `${error.message} Refresh the exports and review them again.`
            : error instanceof ApiError &&
                [403, 404, 409, 410].includes(error.status)
              ? "The review or your access changed. Refresh the exports and review them again."
              : "The request did not finish. Retry the same step."}
        </p>
      )}
      {issued && !approved && (
        <p role="alert">
          An accepted export changed. Review the new version before activating.
        </p>
      )}
      <div className="preset-setup-actions">
        {!editing && (
          <button type="button" disabled={busy} onClick={() => refresh()}>
            Refresh accepted exports
          </button>
        )}
        {model.can_review && !approved && (
          <button
            type="button"
            className="preset-setup-primary"
            disabled={!canReview}
            onClick={() => {
              setNotice("");
              confirm.reset();
              if (reviewId.current?.key !== selected)
                reviewId.current = { key: selected, id: crypto.randomUUID() };
              review.mutate({ model, ...reviewId.current });
            }}
          >
            {review.isPending ? "Preparing review…" : "Review follow-up"}
          </button>
        )}
        {approved && (
          <section
            className="preset-setup-confirm"
            aria-label="Reviewed follow-up"
          >
            <h4>Approve these source revisions</h4>
            <p>
              Your review expires at{" "}
              <time dateTime={approved.expires_at}>
                {new Date(approved.expires_at).toLocaleString()}
              </time>
              .
            </p>
            <button
              type="button"
              className="preset-setup-primary"
              disabled={busy}
              onClick={() =>
                confirm.mutate(approved.token, {
                  onSuccess: ({ subscription_id }) =>
                    onConfirmed?.(subscription_id),
                })
              }
            >
              {confirm.isPending ? "Activating…" : "Activate follow-up"}
            </button>
          </section>
        )}
      </div>
    </section>
  );
}
