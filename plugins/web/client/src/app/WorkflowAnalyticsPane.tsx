import { Fragment, useId, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError } from "../api/client";
import {
  readAnalyticsMetric,
  readAnalyticsOriginal,
  type AnalyticsWorkflowSummary,
  type WorkflowAnalyticsRecord,
} from "../api/workflowWorkspaceAnalytics";
import { WorkflowContributionUnderstanding } from "./WorkflowCaseUnderstanding";
import type { SourceContext } from "./SourceReading";

const headings = {
  receivables: "Receivables from Finance",
  sales: "Comparable sales from ERP",
  inventory: "Internal warehouse transfers",
};
const basis = {
  snapshot: "At cutoff",
  period_flow: "Completed month",
  cohort: "Through cutoff",
};

function amount(value: string | null, unit: string) {
  if (value === null) return "Unknown";
  const [whole, fraction] = value.split(".");
  const grouped = BigInt(whole).toLocaleString();
  const text =
    (whole === "-0" ? "-0" : grouped) +
    (fraction === undefined ? "" : `.${fraction}`);
  return unit ? `${text} ${unit}` : text;
}

interface PaneProps {
  analytics: AnalyticsWorkflowSummary;
  kind: string;
  subscriptionId: string;
  identity: string;
  onOpenEvidence?: (id: string, context?: SourceContext) => void;
}

function label(field: string) {
  return field.replaceAll("_", " ");
}

function ReadError({
  error,
  retry,
  refresh,
}: {
  error: unknown;
  retry: () => void;
  refresh: () => void;
}) {
  const changed = error instanceof ApiError && error.status === 409;
  const denied =
    error instanceof ApiError && [401, 403, 404].includes(error.status);
  return (
    <div
      className="workflow-workspace__notice workflow-workspace__notice--caution"
      role="status"
    >
      <p>
        {changed
          ? "The accepted ERP inputs changed."
          : denied
            ? "This ERP record is unavailable."
            : "The ERP read did not finish."}
      </p>
      {!denied && (
        <button
          type="button"
          className="workflow-workspace__button"
          onClick={changed ? refresh : retry}
        >
          {changed ? "Refresh metrics" : "Retry read"}
        </button>
      )}
    </div>
  );
}

function Contribution({
  record,
  kind,
  subscriptionId,
  metricId,
  snapshotId,
  identity,
  onOpenEvidence,
  refresh,
}: {
  record: WorkflowAnalyticsRecord;
  kind: string;
  subscriptionId: string;
  metricId: string;
  snapshotId: string;
  identity: string;
  onOpenEvidence?: (id: string, context?: SourceContext) => void;
  refresh: () => void;
}) {
  const selection = { kind, subscriptionId, metricId, snapshotId };
  const original = useQuery({
    queryKey: ["workflow-analytics-original", identity, selection, record.id],
    queryFn: ({ signal }) =>
      readAnalyticsOriginal(selection, record.id, signal),
    retry: false,
    gcTime: 0,
  });
  return (
    <div className="workflow-workspace__inspector">
      {original.isPending && (
        <p role="status">Reading the original ERP rows…</p>
      )}
      {original.isError && (
        <ReadError
          error={original.error}
          retry={() => void original.refetch()}
          refresh={refresh}
        />
      )}
      {original.data && !original.isError && (
        <section className="workflow-workspace__section">
          <h3>Original ERP rows</h3>
          <p className="workflow-workspace__subtle">
            Export revision {original.data.source_revision}
            {original.data.sheet && ` · ${original.data.sheet}`}
          </p>
          <ul className="workflow-workspace__list">
            {original.data.rows.map((row) => (
              <li key={row.number}>
                <strong>Row {row.number}</strong>
                <dl className="workflow-workspace__facts">
                  {Object.entries(row.cells)
                    .filter(([, value]) => value !== null && value !== "")
                    .map(([field, value]) => (
                      <div key={field}>
                        <dt>{label(field)}</dt>
                        <dd>{String(value)}</dd>
                      </div>
                    ))}
                </dl>
              </li>
            ))}
          </ul>
        </section>
      )}
      {record.type === "receivable" && (
        <WorkflowContributionUnderstanding
          identity={identity}
          {...selection}
          recordId={record.id}
          onOpenEvidence={onOpenEvidence}
        />
      )}
    </div>
  );
}

function MetricRecords({
  kind,
  subscriptionId,
  identity,
  snapshotId,
  metricId,
  onOpenEvidence,
}: Omit<PaneProps, "analytics"> & {
  snapshotId: string;
  metricId: string;
}) {
  const [offset, setOffset] = useState(0);
  const [openId, setOpenId] = useState<string | null>(null);
  const queryClient = useQueryClient();
  const selection = { kind, subscriptionId, snapshotId, metricId };
  const query = useQuery({
    queryKey: ["workflow-analytics-records", identity, selection, offset],
    queryFn: ({ signal }) => readAnalyticsMetric(selection, offset, signal),
    retry: false,
    gcTime: 0,
  });
  const refresh = () => {
    void queryClient.invalidateQueries({
      queryKey: ["workflow-workspace", identity, kind],
    });
  };
  if (query.isPending)
    return <p role="status">Reading contributing records…</p>;
  if (query.isError)
    return (
      <ReadError
        error={query.error}
        retry={() => void query.refetch()}
        refresh={refresh}
      />
    );
  const page = query.data;
  const previous = page.previous_offset;
  const next = page.next_offset;
  return (
    <section
      className="workflow-workspace__section"
      aria-label={`${page.metric.label} records`}
    >
      <h3>{page.metric.label}</h3>
      <p>{page.metric.formula}</p>
      <p className="workflow-workspace__subtle">
        Export revision {page.source_revision} · {page.metric.record_count}{" "}
        contributing records
      </p>
      <div
        className="workflow-workspace__table-scroll"
        tabIndex={0}
        aria-label="Contributing ERP records"
      >
        <table>
          <thead>
            <tr>
              <th scope="col">Record</th>
              <th scope="col">Contribution</th>
              <th scope="col">Evidence</th>
            </tr>
          </thead>
          <tbody>
            {page.records.map((record) => (
              <Fragment key={record.id}>
                <tr>
                  <th scope="row">{record.label}</th>
                  <td>{amount(record.amount, page.metric.unit)}</td>
                  <td>
                    <button
                      type="button"
                      className="workflow-workspace__button"
                      aria-expanded={record.id === openId}
                      onClick={() =>
                        setOpenId(record.id === openId ? null : record.id)
                      }
                    >
                      {record.id === openId
                        ? "Close original"
                        : "View original"}
                    </button>
                  </td>
                </tr>
                {record.id === openId && (
                  <tr>
                    <td colSpan={3}>
                      <Contribution
                        record={record}
                        {...selection}
                        identity={identity}
                        onOpenEvidence={onOpenEvidence}
                        refresh={refresh}
                      />
                    </td>
                  </tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </table>
      </div>
      {(previous !== null || next !== null) && (
        <div className="workflow-workspace__actions">
          {previous !== null && (
            <button
              type="button"
              className="workflow-workspace__button"
              onClick={() => {
                setOpenId(null);
                setOffset(previous);
              }}
            >
              Previous records
            </button>
          )}
          {next !== null && (
            <button
              type="button"
              className="workflow-workspace__button"
              onClick={() => {
                setOpenId(null);
                setOffset(next);
              }}
            >
              Next records
            </button>
          )}
        </div>
      )}
    </section>
  );
}

export function WorkflowAnalyticsPane({ analytics, ...context }: PaneProps) {
  const [selected, setSelected] = useState<string | null>(null);
  const metricsHeading = useId();
  const recordsRegion = useId();
  const selectedMetric = analytics.metrics.find(
    (metric) => metric.id === selected && metric.record_count > 0,
  );
  const cutoff =
    analytics.as_of &&
    new Intl.DateTimeFormat(undefined, {
      dateStyle: "medium",
      timeStyle: "short",
      timeZone: analytics.timezone,
    }).format(new Date(analytics.as_of));
  return (
    <section
      className="workflow-workspace__section"
      aria-labelledby={metricsHeading}
    >
      <div className="workflow-workspace__section-head">
        <h2 id={metricsHeading}>{headings[analytics.scope.domain]}</h2>
        {analytics.as_of && (
          <p className="workflow-workspace__subtle">
            {analytics.status === "stale"
              ? "Last known through "
              : "Accepted through "}
            <time dateTime={analytics.as_of}>{cutoff}</time> ·{" "}
            {analytics.timezone}
          </p>
        )}
      </div>
      <details>
        <summary>ERP scope</summary>
        {analytics.scope.dealer_ids.length > 0 && (
          <p>Dealers {analytics.scope.dealer_ids.join(", ")}</p>
        )}
        {analytics.scope.routes.length > 0 && (
          <ul className="workflow-workspace__list">
            {analytics.scope.routes.map(({ from_warehouse, to_warehouse }) => (
              <li key={JSON.stringify([from_warehouse, to_warehouse])}>
                {from_warehouse} to {to_warehouse}
              </li>
            ))}
          </ul>
        )}
      </details>
      {analytics.status === "missing" && (
        <p>No accepted ERP export is available for this installed scope.</p>
      )}
      {analytics.metrics.length > 0 && (
        <div
          className="workflow-workspace__table-scroll"
          tabIndex={0}
          aria-label="Accepted ERP measures"
        >
          <table>
            <thead>
              <tr>
                <th scope="col">Measure</th>
                <th scope="col">Value</th>
                <th scope="col">Reporting period</th>
              </tr>
            </thead>
            <tbody>
              {analytics.metrics.map((metric) => (
                <tr key={metric.id}>
                  <th scope="row">
                    {metric.record_count > 0 && analytics.snapshot_id ? (
                      <button
                        type="button"
                        className="workflow-workspace__button"
                        aria-controls={recordsRegion}
                        aria-expanded={selected === metric.id}
                        onClick={() =>
                          setSelected(selected === metric.id ? null : metric.id)
                        }
                      >
                        {metric.label}
                      </button>
                    ) : (
                      metric.label
                    )}
                  </th>
                  <td>
                    {amount(metric.value, metric.unit)}
                    {metric.reason && (
                      <p className="workflow-workspace__subtle">
                        {metric.reason}
                      </p>
                    )}
                  </td>
                  <td>
                    {basis[metric.time_basis]} · {metric.period}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <div id={recordsRegion}>
        {selectedMetric && analytics.snapshot_id && (
          <MetricRecords
            {...context}
            key={`${analytics.snapshot_id}:${selectedMetric.id}`}
            metricId={selectedMetric.id}
            snapshotId={analytics.snapshot_id}
          />
        )}
      </div>
    </section>
  );
}
