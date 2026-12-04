import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import {
  analyticsApi,
  domains,
  type AnalyticsDomain,
  type AnalyticsResult,
  type PreferenceEdit,
} from "../api/analytics";
import { ApiError } from "../api/client";
import type { AnalyticsAskContext, ProductSession } from "../model";
import { AnalyticsImport, fromKathmandu, inKathmandu } from "./AnalyticsImport";
import { FindingActions, Watchlist } from "./AnalyticsPreferences";
import { CollectionActions } from "./CollectionActions";
import {
  analyticsFilters,
  analyticsViews,
  defaultAnalyticsView,
  domainLabels,
  tableRows,
} from "./analyticsViews";
import { ArtifactDownload } from "./ArtifactDownload";
import { ManagementBrief } from "./ManagementBrief";
import "../design/analytics.css";

type Operations = NonNullable<ProductSession["operations"]>;
type Ask = (context: AnalyticsAskContext, question: string) => void;
const pageSize = 30;
const findingStatus = {
  open: "Open",
  resolved: "Resolved",
  needs_review: "Needs review",
};

function formatCell(value: unknown) {
  if (typeof value === "boolean") return value ? "Yes" : "No";
  return typeof value === "number" || typeof value === "string"
    ? String(value)
        .replace(/^days_(\d+)_plus$/, "$1+ days")
        .replace(/^days_(\d+)_(\d+)$/, "$1–$2 days")
    : "Unavailable";
}

function explainQueryError(error: Error) {
  if (error instanceof ApiError) {
    if (error.status === 403 || error.status === 401) {
      return "Your current access does not include these ERP results.";
    }
    if (error.status === 404)
      return "No accepted ERP export is available for this view.";
    if (error.status === 422)
      return error.message === error.code
        ? "Check the filters and cutoff."
        : error.message;
  }
  return "These results could not be loaded. Try refreshing.";
}

function ResultTable({
  result,
  view,
}: {
  result: AnalyticsResult;
  view: string;
}) {
  const [offset, setOffset] = useState(0);
  const rows = tableRows(result, view);
  const { label, columns } = analyticsViews[result.domain][view];
  const start = offset >= rows.length ? 0 : offset;
  return (
    <section className="analytics-result" aria-label={label}>
      <h2>{label}</h2>
      {typeof result.data.summary === "string" && (
        <p className="analytics-support">{result.data.summary}</p>
      )}
      {!rows.length ? (
        <p>No rows match this view.</p>
      ) : (
        <>
          <div
            className="analytics-table-wrap"
            role="region"
            aria-label={`${label} table`}
            tabIndex={0}
          >
            <table>
              <thead>
                <tr>
                  {columns.map(([key, heading]) => (
                    <th key={key} scope="col">
                      {heading}
                    </th>
                  ))}
                  <th scope="col">ERP rows</th>
                </tr>
              </thead>
              <tbody>
                {rows.slice(start, start + pageSize).map((row, index) => (
                  <tr key={start + index}>
                    {columns.map(([key], column) =>
                      column === 0 ? (
                        <th key={key} scope="row">
                          {formatCell(row[key])}
                        </th>
                      ) : (
                        <td key={key}>{formatCell(row[key])}</td>
                      ),
                    )}
                    <td>{row.source_rows?.join(", ") || "Unavailable"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {rows.length > pageSize && (
            <nav className="analytics-pagination" aria-label="Result pages">
              <button
                className="analytics-secondary"
                type="button"
                disabled={!start}
                onClick={() => setOffset(start - pageSize)}
              >
                Previous rows
              </button>
              <span>
                {start + 1}–{Math.min(start + pageSize, rows.length)} of{" "}
                {rows.length}
              </span>
              <button
                className="analytics-secondary"
                type="button"
                disabled={start + pageSize >= rows.length}
                onClick={() => setOffset(start + pageSize)}
              >
                Next rows
              </button>
            </nav>
          )}
        </>
      )}
    </section>
  );
}

function DomainWorkspace({
  domain,
  identity,
  canImport,
  canSetPreferences,
  onAsk,
}: {
  domain: AnalyticsDomain;
  identity: string;
  canImport: boolean;
  canSetPreferences: boolean;
  onAsk?: Ask;
}) {
  const client = useQueryClient();
  const [query, setQuery] = useState<AnalyticsAskContext>(() => ({
    domain,
    filters: { view: defaultAnalyticsView(domain) },
  }));
  const [formKey, setFormKey] = useState(0);
  const [accepted, setAccepted] = useState<number>();
  const view = query.filters?.view ?? defaultAnalyticsView(domain);
  const queryKey = ["analytics", identity, domain, query];
  const preferencesKey = ["analytics-preferences", identity, domain];
  const report = useQuery({
    queryKey,
    queryFn: ({ signal }) => analyticsApi.query(query, signal),
    retry: false,
  });
  const preferences = useQuery({
    queryKey: preferencesKey,
    queryFn: ({ signal }) => analyticsApi.preferences(domain, signal),
    enabled: canSetPreferences && report.isSuccess,
    retry: false,
    refetchInterval: (query) =>
      domain === "receivables" || query.state.data?.follow_up_methods?.length
        ? 60_000
        : false,
  });
  const currentPreferences = preferences.isError ? undefined : preferences.data;
  const edit = useMutation({
    mutationFn: (change: PreferenceEdit) => {
      if (!currentPreferences)
        throw new Error("The current watchlist is unavailable.");
      return analyticsApi.editPreference(
        domain,
        currentPreferences.revision,
        change,
      );
    },
    onSuccess(updated) {
      client.setQueryData(preferencesKey, updated);
    },
    onError(error) {
      if (
        error instanceof ApiError &&
        (error.status === 409 || error.status === 403)
      ) {
        void client.invalidateQueries({ queryKey: preferencesKey });
        if (error.status === 409) {
          void client.invalidateQueries({ queryKey });
        }
      }
    },
  });

  function apply(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const cutoff = String(form.get("as_of") ?? "");
    const filters = Object.fromEntries(
      [["view"], ...analyticsFilters[domain]]
        .map(([name]) => [name, String(form.get(name) ?? "").trim()])
        .filter(([, value]) => value),
    );
    const next = {
      domain,
      filters,
      as_of: cutoff ? fromKathmandu(cutoff) : undefined,
    };
    setAccepted(undefined);
    if (JSON.stringify(query) === JSON.stringify(next)) void report.refetch();
    else setQuery(next);
  }

  function importAccepted(revision: number) {
    setAccepted(revision);
    setQuery({ domain, filters: { view } });
    setFormKey((current) => current + 1);
    void client.invalidateQueries({
      queryKey: ["analytics", identity, domain],
    });
    void client.invalidateQueries({ queryKey: preferencesKey });
  }

  const result = report.isError ? undefined : report.data;
  const savedFindings = new Map(
    currentPreferences?.findings.map((entry) => [entry.finding_id, entry]),
  );
  const due = (findingId: string) => {
    const saved = savedFindings.get(findingId);
    return !!(saved?.follow_up?.due || saved?.collection?.follow_up_due);
  };
  const findings = [
    ...(result?.findings ?? []),
    ...(currentPreferences?.comparison_findings ?? []),
  ].sort((a, b) => Number(due(b.finding_id)) - Number(due(a.finding_id)));
  const dueFollowUps = findings.filter((finding) =>
    due(finding.finding_id),
  ).length;
  const followUpLabel =
    domain === "receivables" ? "collections follow-up" : "follow-up";
  const coverage = result?.data.coverage;
  const revisionState =
    report.fetchStatus !== "idle" || report.isPending
      ? "checking"
      : report.isSuccess ||
          (report.error instanceof ApiError &&
            report.error.status === 404 &&
            report.error.code === "analytics_export_unavailable")
        ? "known"
        : "unavailable";
  const denied =
    report.error instanceof ApiError &&
    (report.error.status === 401 || report.error.status === 403);
  return (
    <>
      <header className="analytics-heading">
        <h1>{domainLabels[domain]}</h1>
        {result && onAsk && (
          <button
            className="home-primary"
            type="button"
            onClick={() =>
              onAsk(
                {
                  ...query,
                  revision: result.snapshot.logical_revision,
                  as_of: result.as_of,
                },
                `Show the ${analyticsViews[domain][view].label.toLowerCase()} for this selection.`,
              )
            }
          >
            Ask about this view
          </button>
        )}
      </header>
      <form key={formKey} className="analytics-filters" onSubmit={apply}>
        <div className="analytics-form-fields">
          <label>
            View
            <select name="view" defaultValue={view}>
              {Object.entries(analyticsViews[domain]).map(([name, option]) => (
                <option key={name} value={name}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>
          <label>
            Posting cutoff (Kathmandu)
            <input
              name="as_of"
              type="datetime-local"
              defaultValue={query.as_of ? inKathmandu(query.as_of) : ""}
            />
          </label>
        </div>
        <details>
          <summary>More filters</summary>
          <div className="analytics-form-fields">
            {analyticsFilters[domain].map(([name, text]) => (
              <label key={name}>
                {text}
                <input
                  name={name}
                  type={name === "month" ? "month" : "text"}
                  maxLength={100}
                  defaultValue={query.filters?.[name] ?? ""}
                />
              </label>
            ))}
          </div>
        </details>
        <button className="analytics-secondary" type="submit">
          Apply filters
        </button>
        <button
          className="analytics-secondary"
          type="button"
          onClick={() => {
            void report.refetch();
            if (canSetPreferences)
              void client.invalidateQueries({ queryKey: preferencesKey });
          }}
        >
          Refresh results
        </button>
      </form>
      {accepted !== undefined && (
        <p role="status">ERP export accepted as revision {accepted}.</p>
      )}
      {report.isFetching && (
        <p role="status" className="analytics-support">
          Loading ERP results…
        </p>
      )}
      {report.isError && (
        <p
          role={
            report.error instanceof ApiError && report.error.status === 404
              ? "status"
              : "alert"
          }
          className="local-error"
        >
          {explainQueryError(report.error)}
        </p>
      )}
      {canImport && !denied && (
        <AnalyticsImport
          domain={domain}
          revision={result?.snapshot.logical_revision}
          revisionState={revisionState}
          onAccepted={importAccepted}
        />
      )}
      {result && (
        <>
          {result.stale && (
            <p className="analytics-warning">
              Stale export. Figures reflect the accepted source below.
            </p>
          )}
          <ResultTable
            key={JSON.stringify(queryKey)}
            result={result}
            view={view}
          />
          <section
            className="analytics-sources"
            aria-label="ERP sources and coverage"
          >
            <h2>ERP source</h2>
            <p>
              Revision {result.snapshot.logical_revision} · Source cutoff{" "}
              <time dateTime={result.source_as_of}>
                {inKathmandu(result.source_as_of).replace("T", " ")} Kathmandu
              </time>
              {result.sheet && <> · Sheet {result.sheet}</>}
            </p>
            <ArtifactDownload
              file={result.original}
              load={(signal) =>
                analyticsApi.original(
                  domain,
                  result.snapshot.logical_revision,
                  signal,
                )
              }
            >
              Download original ERP export
            </ArtifactDownload>
            {coverage?.status && (
              <p
                className={
                  coverage.status === "complete"
                    ? "analytics-support"
                    : "analytics-warning"
                }
              >
                Coverage {coverage.status.replaceAll("_", " ")}
                {coverage.excluded_rows
                  ? ` · ${coverage.excluded_rows} rows excluded`
                  : ""}
              </p>
            )}
            {coverage?.reason && <p>{coverage.reason}</p>}
            {coverage?.note && <p>{coverage.note}</p>}
            {coverage?.reasons?.map((reason) => (
              <p key={reason}>{reason}</p>
            ))}
          </section>
          {findings.length > 0 && (
            <section
              className="analytics-findings"
              aria-label="Monitoring findings"
            >
              <h2>Findings</h2>
              {dueFollowUps > 0 && (
                <p role="status">
                  {dueFollowUps} {followUpLabel}
                  {dueFollowUps === 1 ? "" : "s"} due
                </p>
              )}
              {!!currentPreferences?.follow_up_methods?.length && onAsk && (
                <button
                  type="button"
                  className="analytics-secondary"
                  onClick={() => onAsk({ domain }, "Show follow-up cases")}
                >
                  Ask about follow-ups
                </button>
              )}
              <ul>
                {findings.map((finding) => {
                  const saved = savedFindings.get(finding.finding_id);
                  return (
                    <li key={finding.finding_id}>
                      <p>
                        <strong>{finding.description}</strong> ·{" "}
                        {finding.checking
                          ? "Waiting for ERP evidence"
                          : findingStatus[finding.status]}
                      </p>
                      {!!finding.source_rows?.length && (
                        <small>ERP rows {finding.source_rows.join(", ")}</small>
                      )}
                      {saved?.follow_up && !saved.collection && (
                        <p>
                          {saved.follow_up.record.definition.title} ·{" "}
                          {saved.follow_up.status === "resolved"
                            ? "Resolved by ERP"
                            : `${saved.follow_up.due ? "Follow-up due" : "Next follow-up"} · ${saved.follow_up.record.next_follow_up}`}
                        </p>
                      )}
                      {finding.source && (
                        <ArtifactDownload
                          file={finding.source}
                          load={(signal) =>
                            analyticsApi.original(
                              domain,
                              finding.snapshot_revision ??
                                result.snapshot.logical_revision,
                              signal,
                              finding.snapshot_revision !== undefined
                                ? undefined
                                : finding.finding_id,
                            )
                          }
                        >
                          Download finding source
                        </ArtifactDownload>
                      )}
                      {domain === "receivables" &&
                        finding.category === "overdue_receivable" &&
                        currentPreferences &&
                        (finding.status === "open" || saved?.collection) && (
                          <CollectionActions
                            finding={finding}
                            collection={saved?.collection}
                            revision={result.snapshot.logical_revision}
                            modelAvailable={
                              !!currentPreferences.promise_preview_available
                            }
                            pending={edit.isPending}
                            onSave={edit.mutateAsync}
                          />
                        )}
                      {currentPreferences && (
                        <FindingActions
                          finding={finding}
                          saved={saved}
                          pending={edit.isPending}
                          onEdit={edit.mutate}
                        />
                      )}
                    </li>
                  );
                })}
              </ul>
            </section>
          )}
          {edit.isError &&
            edit.variables?.operation !== "promise" &&
            edit.variables?.operation !== "collection_follow_up" && (
              <p role="alert" className="local-error">
                Your change could not be saved. Refresh results and try again.
              </p>
            )}
          {edit.isSuccess && (
            <p role="status">
              {edit.variables.operation === "promise"
                ? "Payment promise saved."
                : edit.variables.operation === "collection_follow_up"
                  ? "Follow-up saved."
                  : "Personal preference saved."}
            </p>
          )}
          {currentPreferences && (
            <Watchlist
              preferences={currentPreferences}
              pending={edit.isPending}
              onEdit={edit.mutate}
            />
          )}
        </>
      )}
    </>
  );
}

export function AnalyticsWorkspace({
  identity,
  operations,
  onAsk,
}: {
  identity: string;
  operations: Operations;
  onAsk?: Ask;
}) {
  const available = domains.filter(
    (domain) => operations[`analytics_${domain}`],
  );
  const [selected, setSelected] = useState<AnalyticsDomain | "management">();
  const canReadBrief = Boolean(operations.management_brief);
  const domain =
    selected && selected !== "management" && available.includes(selected)
      ? selected
      : available[0];
  const showBrief = canReadBrief && selected === "management";
  return (
    <main className="goal-home" aria-label="Analytics">
      <div className="goal-home-inner analytics-workspace">
        {domain || canReadBrief ? (
          <>
            <nav
              className="analytics-domain-nav"
              aria-label="Analytics domains"
            >
              {canReadBrief && (
                <button
                  aria-current={showBrief ? "page" : undefined}
                  className="analytics-secondary"
                  type="button"
                  onClick={() => setSelected("management")}
                >
                  Management briefing
                </button>
              )}
              {available.map((name) => (
                <button
                  aria-current={
                    !showBrief && name === domain ? "page" : undefined
                  }
                  className="analytics-secondary"
                  key={name}
                  type="button"
                  onClick={() => setSelected(name)}
                >
                  {domainLabels[name]}
                </button>
              ))}
            </nav>
            {showBrief ? (
              <ManagementBrief
                key={identity}
                identity={identity}
                onAsk={onAsk}
              />
            ) : (
              domain && (
                <DomainWorkspace
                  key={JSON.stringify([identity, domain])}
                  identity={identity}
                  domain={domain}
                  onAsk={onAsk}
                  canImport={Boolean(operations[`analytics_import_${domain}`])}
                  canSetPreferences={Boolean(
                    operations[`analytics_preferences_${domain}`],
                  )}
                />
              )
            )}
          </>
        ) : (
          <h1>Analytics access is unavailable</h1>
        )}
      </div>
    </main>
  );
}
