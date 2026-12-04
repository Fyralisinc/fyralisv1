import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError, type WorkspaceAskScope } from "../api/client";
import {
  readWorkflowWorkspace,
  type StaffWorkspace,
  type StaffWorkspaceCase,
  type WorkflowWorkspaceKind,
  type WorkspaceDomain,
} from "../api/workflowWorkspace";
import type { SourceContext } from "./SourceReading";
import { StaffCaseReview } from "./StaffCases";
import {
  WorkflowMonitorActivity,
  WorkflowMonitorSettings,
} from "./WorkflowMonitorSettings";
import { ManagementDelegation } from "./ManagementDelegation";
import { WorkflowCaseUnderstanding } from "./WorkflowCaseUnderstanding";
import { WorkflowAnalyticsPane } from "./WorkflowAnalyticsPane";
import "../design/workflow-workspace.css";

export type { WorkflowWorkspaceKind } from "../api/workflowWorkspace";

type WorkflowTab = "overview" | "activity" | "settings";

export interface WorkflowWorkspaceProps {
  identity: string;
  actorId?: string;
  kind: WorkflowWorkspaceKind;
  subscriptionId?: string | null;
  caseId?: string | null;
  tab?: WorkflowTab;
  onSelectTab?: (tab: WorkflowTab) => void;
  onSelectSubscription?: (id: string) => void;
  onSelectCase: (id: string | null, subscriptionId?: string) => void;
  onOpenAsk?: (scope: WorkspaceAskScope, label: string) => void;
  onOpenWork: (id: string) => void;
  onOpenEvidence: (id: string, context?: SourceContext) => void;
  onOpenSetup?: () => void;
  onStartWork?: () => void;
  onOpenConversation?: (requestId: string, threadId?: string) => void;
}

const titles: Record<WorkflowWorkspaceKind, string> = {
  collections: "Payment collection",
  orders: "Dealer orders",
  lost_sales: "Dealer sales",
  dispatch: "Dispatch and delivery",
  management: "Management delegation",
  daily: "Daily business reconciliation",
};
const statusLabel = {
  open: "Open",
  verified: "Verified",
  unknown: "Unknown",
} as const;
const subscriptionStatus = {
  active: "Active",
  paused: "Paused",
  ended: "Ended",
} as const;
const monitorStatus = {
  active: "Active",
  paused: "Paused",
  disabled: "Disabled",
  degraded: "Source check failed",
  unknown: "Unknown",
} as const;
const coverageLabel = {
  current: "Current input",
  stale: "Stale input",
  unknown: "Unknown coverage",
} as const;

function Timestamp({
  value,
  timezone,
}: {
  value: string;
  timezone?: string | null;
}) {
  const format = new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: timezone ?? "UTC",
  });
  return (
    <time dateTime={value} title={timezone ?? "UTC"}>
      {format.format(new Date(value))}
      {!timezone && " UTC"}
    </time>
  );
}

function exactValue(value: string | null, unit?: string | null) {
  if (value === null) return "Unknown";
  const numeric = /^(-?)(\d+)(\.\d+)?$/.exec(value);
  const formatted = numeric
    ? `${numeric[1]}${BigInt(numeric[2]).toLocaleString()}${numeric[3] ?? ""}`
    : value;
  return unit ? `${formatted} ${unit}` : formatted;
}

function workspaceDenied(error: unknown) {
  return error instanceof ApiError && [401, 403, 404].includes(error.status);
}

function SnapshotCoverage({
  data,
  onOpenEvidence,
}: {
  data: StaffWorkspace;
  onOpenEvidence: WorkflowWorkspaceProps["onOpenEvidence"];
}) {
  const coverageScope =
    data.subscription_id &&
    data.snapshot_id &&
    !data.stale &&
    data.coverage === "current"
      ? {
          kind: data.kind,
          subscriptionId: data.subscription_id,
          snapshotId: data.snapshot_id,
          coverage: true as const,
        }
      : undefined;
  const installed = data.subscriptions.find(
    (item) => item.subscription_id === data.subscription_id,
  );
  const monitoring = data.monitor
    ? monitorStatus[data.monitor.state]
    : installed
      ? subscriptionStatus[installed.status]
      : "Unknown";
  return (
    <section
      className="workflow-workspace__coverage"
      aria-label="Coverage and monitoring"
    >
      <dl className="workflow-workspace__metadata">
        <div>
          <dt>Scope</dt>
          <dd>{data.scope_label}</dd>
        </div>
        <div>
          <dt>Monitoring</dt>
          <dd>{monitoring}</dd>
        </div>
        <div>
          <dt>Source coverage</dt>
          <dd>{coverageLabel[data.coverage]}</dd>
        </div>
        <div>
          <dt>{data.stale ? "Last known snapshot" : "Snapshot as of"}</dt>
          <dd>
            {data.as_of ? (
              <Timestamp
                value={data.as_of}
                timezone={data.reporting_timezone}
              />
            ) : (
              "Unknown"
            )}
          </dd>
        </div>
        {data.reporting_timezone && (
          <div>
            <dt>Reporting timezone</dt>
            <dd>{data.reporting_timezone}</dd>
          </div>
        )}
      </dl>
      {(data.domain ||
        data.sources.length > 0 ||
        data.source_revision ||
        data.monitor) && (
        <details>
          <summary>Coverage details</summary>
          {data.domain && <p>{data.domain.coverage_label}</p>}
          {data.domain && (
            <p className="workflow-workspace__subtle">
              {data.domain.inspected_count} inspected ·{" "}
              {data.domain.eligible_count} eligible ·{" "}
              {data.domain.excluded_count} excluded
            </p>
          )}
          {data.monitor && (
            <dl className="workflow-workspace__metadata">
              <div>
                <dt>Last checked</dt>
                <dd>
                  {data.monitor.last_checked_at ? (
                    <Timestamp
                      value={data.monitor.last_checked_at}
                      timezone={data.reporting_timezone}
                    />
                  ) : (
                    "Unknown"
                  )}
                </dd>
              </div>
              <div>
                <dt>Last successful input</dt>
                <dd>
                  {data.monitor.last_successful_input_at ? (
                    <Timestamp
                      value={data.monitor.last_successful_input_at}
                      timezone={data.reporting_timezone}
                    />
                  ) : (
                    "Unknown"
                  )}
                </dd>
              </div>
            </dl>
          )}
          {data.source_revision && (
            <p className="workflow-workspace__subtle">
              Source version {data.source_revision}
            </p>
          )}
          {data.sources.length > 0 && (
            <ul className="workflow-workspace__list">
              {data.sources.map((source, index) => (
                <li key={`${source.evidence_id}:${source.revision}`}>
                  {coverageScope ? (
                    <button
                      type="button"
                      className="workflow-workspace__button"
                      onClick={() =>
                        onOpenEvidence(source.evidence_id, {
                          workflowEvidence: coverageScope,
                        })
                      }
                    >
                      View {source.artifact_id ?? `source ${index + 1}`} details
                    </button>
                  ) : (
                    <p>{source.artifact_id ?? `Source ${index + 1}`}</p>
                  )}
                  <p className="workflow-workspace__subtle">
                    Revision {source.revision}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </details>
      )}
    </section>
  );
}

function CaseStatus({ status }: { status: StaffWorkspaceCase["status"] }) {
  return (
    <span
      className={`workflow-workspace__state workflow-workspace__state--${status}`}
    >
      {statusLabel[status]}
    </span>
  );
}

function CaseInspector({
  identity,
  data,
  entry,
  retainedRecord,
  onClose,
  onOpenAsk,
  onOpenWork,
  onOpenEvidence,
  onReviewed,
}: {
  identity: string;
  data: StaffWorkspace;
  entry: StaffWorkspaceCase;
  retainedRecord?: WorkspaceDomain["records"][number];
  onClose: () => void;
  onOpenAsk: WorkflowWorkspaceProps["onOpenAsk"];
  onOpenWork: WorkflowWorkspaceProps["onOpenWork"];
  onOpenEvidence: WorkflowWorkspaceProps["onOpenEvidence"];
  onReviewed: () => void;
}) {
  const title = entry.key.join(" · ");
  const heading = useRef<HTMLHeadingElement>(null);
  const subscriptionId = data.subscription_id;
  const snapshotId = data.snapshot_id;
  const selectionId = data.selection_id;
  const caseScope =
    subscriptionId &&
    snapshotId &&
    selectionId &&
    !data.stale &&
    data.coverage === "current"
      ? {
          kind: data.kind,
          subscriptionId,
          snapshotId,
          caseId: selectionId,
        }
      : undefined;
  const exactRecord = data.selected_record;
  const measures = exactRecord?.cells.length
    ? exactRecord.cells
    : entry.measures;
  const evidence = new Map(
    entry.evidence.map((source) => [
      `${source.evidence_id}:${source.revision}`,
      source,
    ]),
  );
  for (const source of exactRecord?.source_refs ?? []) {
    if (!source.evidence_id) continue;
    const key = `${source.evidence_id}:${source.logical_revision}`;
    const reference = evidence.get(key);
    evidence.set(key, {
      evidence_id: source.evidence_id,
      artifact_id: source.artifact_id,
      revision: source.logical_revision,
      rows: [
        ...new Set([...(reference?.rows ?? []), ...source.row_numbers]),
      ].sort((a, b) => a - b),
    });
  }
  const [reviewOpened, setReviewOpened] = useState(false);
  useLayoutEffect(() => {
    heading.current?.focus();
  }, [entry.case_id]);
  return (
    <aside
      id="workflow-case-inspector"
      className="workflow-workspace__inspector"
      aria-labelledby="workflow-case-title"
      onKeyDown={(event) => {
        if (event.key === "Escape") {
          event.stopPropagation();
          onClose();
        }
      }}
    >
      <div className="workflow-workspace__case-head">
        <div>
          <h2 id="workflow-case-title" tabIndex={-1} ref={heading}>
            {title}
          </h2>
          {retainedRecord ? (
            <span className="workflow-workspace__state">
              {friendlyStatus(retainedRecord.status)}
            </span>
          ) : (
            <CaseStatus status={entry.status} />
          )}
        </div>
        <button
          type="button"
          className="workflow-workspace__button"
          onClick={onClose}
        >
          Close case
        </button>
      </div>
      <div className="workflow-workspace__actions">
        {entry.work_links.map(({ work_id }, index) => (
          <button
            type="button"
            key={work_id}
            className="workflow-workspace__button workflow-workspace__button--primary"
            onClick={() => onOpenWork(work_id)}
          >
            {entry.work_links.length === 1
              ? "Open work"
              : `Open work ${index + 1}`}
          </button>
        ))}
        {onOpenAsk &&
          selectionId &&
          subscriptionId &&
          snapshotId &&
          !data.stale &&
          data.coverage === "current" && (
            <button
              type="button"
              className="workflow-workspace__button"
              onClick={() =>
                onOpenAsk(
                  {
                    subscription_id: subscriptionId,
                    snapshot_id: snapshotId,
                    case_id: selectionId,
                  },
                  title,
                )
              }
            >
              {retainedRecord ? "Ask about this record" : "Ask about this case"}
            </button>
          )}
      </div>
      {!retainedRecord && (
        <section aria-label="Next action">
          <h3>Next action</h3>
          {entry.reply_waiting_for_source_refresh && (
            <p>Reply received. The source changed. Follow-up is pending.</p>
          )}
          <dl className="workflow-workspace__facts">
            <div>
              <dt>Next actor</dt>
              <dd>{entry.next_actor ?? "Unknown"}</dd>
            </div>
            <div>
              <dt>Follow-up due</dt>
              <dd>
                {entry.due_at ? (
                  <Timestamp
                    value={entry.due_at}
                    timezone={data.reporting_timezone}
                  />
                ) : (
                  "No date recorded"
                )}
              </dd>
            </div>
          </dl>
        </section>
      )}
      <section aria-label="Source observations">
        <h3>Source observations</h3>
        {data.as_of && (
          <p className="workflow-workspace__subtle">
            {data.stale ? "Last known " : "As of "}
            <Timestamp value={data.as_of} timezone={data.reporting_timezone} />
          </p>
        )}
        {exactRecord?.reason && <p>{exactRecord.reason}</p>}
        {measures.length > 0 ? (
          <dl className="workflow-workspace__facts">
            {measures.map((measure) => (
              <div key={measure.label}>
                <dt>{measure.label}</dt>
                <dd>{exactValue(measure.value, measure.unit)}</dd>
              </div>
            ))}
          </dl>
        ) : (
          <p className="workflow-workspace__subtle">
            Source measurements are unavailable for this case.
          </p>
        )}
      </section>
      {entry.reports.length > 0 && (
        <section aria-label="Staff reports">
          <h3>Staff reports</h3>
          <ul className="workflow-workspace__list">
            {entry.reports.map((report, index) => (
              <li key={`${report.recipient}:${report.received_at}:${index}`}>
                <div className="workflow-workspace__subtle">
                  {report.recipient} ·{" "}
                  <Timestamp
                    value={report.received_at}
                    timezone={data.reporting_timezone}
                  />
                </div>
                <p>{report.text}</p>
              </li>
            ))}
          </ul>
        </section>
      )}
      {subscriptionId && entry.reply_review_available && (
        <details
          onToggle={(event) => {
            if (event.currentTarget.open) setReviewOpened(true);
          }}
        >
          <summary>Review staff reply</summary>
          {reviewOpened && (
            <StaffCaseReview
              identity={identity}
              subscriptionId={subscriptionId}
              caseId={entry.case_id}
              onReviewed={onReviewed}
            />
          )}
        </details>
      )}
      <section aria-label="Evidence">
        <h3>Evidence</h3>
        {evidence.size === 0 || !caseScope ? (
          <p className="workflow-workspace__subtle">
            No accessible source is linked to this case.
          </p>
        ) : (
          <ul className="workflow-workspace__list">
            {[...evidence.values()].map((source, index) => (
              <li key={`${source.evidence_id}:${source.revision}`}>
                <button
                  type="button"
                  className="workflow-workspace__button"
                  onClick={() =>
                    onOpenEvidence(source.evidence_id, {
                      claim: title,
                      workflowEvidence: caseScope,
                    })
                  }
                >
                  Open {source.artifact_id ?? `source ${index + 1}`}
                </button>
                <p className="workflow-workspace__subtle">
                  Revision {source.revision}
                  {source.rows.length > 0 &&
                    ` · ${source.rows.length === 1 ? "row" : "rows"} ${source.rows.join(", ")}`}
                </p>
              </li>
            ))}
          </ul>
        )}
      </section>
      {!retainedRecord && (
        <WorkflowCaseUnderstanding
          understanding={entry.understanding}
          onOpenEvidence={onOpenEvidence}
          sourceScope={caseScope}
        />
      )}
    </aside>
  );
}

function friendlyStatus(status: string) {
  return status.charAt(0).toUpperCase() + status.slice(1).replaceAll("_", " ");
}

function sourceOnlyCase(
  record: WorkspaceDomain["records"][number],
): StaffWorkspaceCase {
  return {
    case_id: record.id,
    key: record.key,
    status: "unknown",
    due_at: null,
    next_actor: null,
    work_ids: [],
    work_links: [],
    evidence: [],
    reports: record.reports,
    measures: record.cells.map(({ label, value, unit }) => ({
      label,
      value,
      unit: unit ?? null,
    })),
    reply_review_available: false,
    reply_waiting_for_source_refresh: false,
    understanding: null,
  };
}

function DomainOverview({
  data,
  onSelectCase,
}: {
  data: StaffWorkspace;
  onSelectCase: (id: string) => void;
}) {
  const domain = data.domain;
  const [drilldown, setDrilldown] = useState<{
    label: string;
    caseIds: string[];
  }>();
  if (!domain) return null;
  const caseLabels = new Map(
    data.cases.map((item) => [item.case_id, item.key.join(" · ")]),
  );
  for (const record of domain.records) {
    if (!caseLabels.has(record.id)) caseLabels.set(record.id, record.label);
  }
  const choose = (label: string, caseIds: string[]) => {
    if (caseIds.length === 1) onSelectCase(caseIds[0]);
    if (caseIds.length > 1) setDrilldown({ label, caseIds });
  };
  const onRow = (label: string, ids: string[]) =>
    ids.length ? (
      <button
        type="button"
        className="workflow-workspace__button"
        onClick={() => choose(label, ids)}
      >
        {label}
      </button>
    ) : (
      label
    );
  const metric = (item: WorkspaceDomain["metrics"][number]) => (
    <>
      <span className="workflow-workspace__subtle">{item.label}</span>
      <strong>
        {item.status === "not_applicable"
          ? "Not applicable"
          : exactValue(item.value, item.unit)}
      </strong>
      {item.status === "partial" && (
        <span className="workflow-workspace__subtle">Partial coverage</span>
      )}
      {item.numerator && item.denominator && (
        <span className="workflow-workspace__subtle">
          {item.numerator} of {item.denominator}
        </span>
      )}
      {item.time_basis === "forecast" && (
        <span className="workflow-workspace__subtle">Forecast</span>
      )}
      {item.reason && (
        <span className="workflow-workspace__subtle">{item.reason}</span>
      )}
    </>
  );
  return (
    <>
      {domain.metrics.length > 0 && (
        <section
          className="workflow-workspace__section"
          aria-label="Workflow metrics"
        >
          <div className="workflow-workspace__section-head">
            <h2>Workflow metrics</h2>
          </div>
          <div className="workflow-workspace__stats">
            {domain.metrics.map((item) => (
              <div className="workflow-workspace__metric" key={item.id}>
                {item.case_ids.length > 0 ? (
                  <button
                    type="button"
                    className="workflow-workspace__metric workflow-workspace__button"
                    onClick={() => choose(item.label, item.case_ids)}
                  >
                    {metric(item)}
                  </button>
                ) : (
                  metric(item)
                )}
                {item.denominator_case_ids.length > 0 && (
                  <button
                    type="button"
                    className="workflow-workspace__button"
                    onClick={() =>
                      choose(
                        `Eligible records for ${item.label}`,
                        item.denominator_case_ids,
                      )
                    }
                  >
                    View eligible records
                  </button>
                )}
              </div>
            ))}
          </div>
        </section>
      )}
      {drilldown && (
        <section
          className="workflow-workspace__notice"
          aria-label={`${drilldown.label} cases`}
        >
          <div className="workflow-workspace__section-head">
            <h2>{drilldown.label}</h2>
            <button
              type="button"
              className="workflow-workspace__button"
              onClick={() => setDrilldown(undefined)}
            >
              Clear case filter
            </button>
          </div>
          <ul className="workflow-workspace__list">
            {drilldown.caseIds.map((id) => (
              <li key={id}>
                <button
                  type="button"
                  className="workflow-workspace__button"
                  onClick={() => onSelectCase(id)}
                >
                  {caseLabels.get(id) ?? id}
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
      {domain.views.map((view) => {
        const columns = [
          ...new Map(
            view.rows.flatMap((row) =>
              row.cells.map((cell) => [cell.id, cell.label] as const),
            ),
          ),
        ];
        return (
          <section
            className="workflow-workspace__section"
            key={view.kind}
            aria-label={view.label}
          >
            <div className="workflow-workspace__section-head">
              <h2>{view.label}</h2>
            </div>
            {view.rows.length === 0 ? (
              <p className="workflow-workspace__subtle">
                No comparable records are available in this scope.
              </p>
            ) : (
              <div
                className="workflow-workspace__table-scroll"
                tabIndex={0}
                role="region"
                aria-label={`${view.label} table`}
              >
                <table aria-label={view.label}>
                  <thead>
                    <tr>
                      <th scope="col">Record</th>
                      {columns.map(([id, label]) => (
                        <th scope="col" key={id}>
                          {label}
                        </th>
                      ))}
                      <th scope="col">Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {view.rows.map((row) => (
                      <tr key={row.id}>
                        <th scope="row">{onRow(row.label, row.case_ids)}</th>
                        {columns.map(([id]) => {
                          const cell = row.cells.find((item) => item.id === id);
                          return (
                            <td key={id}>
                              {cell
                                ? exactValue(cell.value, cell.unit)
                                : "Unknown"}
                            </td>
                          );
                        })}
                        <td>{friendlyStatus(row.status)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        );
      })}
    </>
  );
}

export function WorkflowWorkspace(props: WorkflowWorkspaceProps) {
  const {
    identity,
    kind,
    subscriptionId,
    caseId,
    onSelectCase,
    onSelectSubscription,
    onOpenAsk,
    onOpenWork,
    onOpenEvidence,
    onOpenSetup,
  } = props;
  const queryClient = useQueryClient();
  const [localTab, setLocalTab] = useState<WorkflowTab>("overview");
  const requestedTab = props.tab ?? localTab;
  const [offsets, setOffsets] = useState([0]);
  const offset = offsets[offsets.length - 1];
  const prefix = ["workflow-workspace", identity, kind];
  const overview = useQuery({
    queryKey: [...prefix, subscriptionId ?? null, offset],
    queryFn: ({ signal }) =>
      readWorkflowWorkspace(kind, { subscriptionId, offset, signal }),
    retry: false,
  });
  const data = overview.isSuccess ? overview.data : undefined;
  const selectedSubscriptionId = data?.subscription_id;
  const tab =
    requestedTab === "settings" && !data?.monitor ? "overview" : requestedTab;
  const selected = useQuery({
    queryKey: [
      ...prefix,
      selectedSubscriptionId ?? null,
      "case",
      caseId ?? null,
    ],
    queryFn: ({ signal }) =>
      readWorkflowWorkspace(kind, {
        subscriptionId: selectedSubscriptionId,
        caseId,
        signal,
      }),
    enabled: Boolean(caseId && selectedSubscriptionId && overview.isSuccess),
    retry: false,
  });
  const title = overview.isSuccess ? overview.data.label : titles[kind];
  const fallbackFocus = useRef<HTMLHeadingElement>(null);
  const caseTrigger = useRef<HTMLButtonElement | null>(null);
  const hadCase = useRef(false);
  useEffect(() => {
    setOffsets([0]);
  }, [kind, subscriptionId]);
  useLayoutEffect(() => {
    if (!caseId && hadCase.current) {
      (caseTrigger.current?.isConnected
        ? caseTrigger.current
        : fallbackFocus.current
      )?.focus();
      caseTrigger.current = null;
    }
    hadCase.current = Boolean(caseId);
  }, [caseId]);
  const refresh = () =>
    void queryClient.invalidateQueries({ queryKey: prefix });
  const openCase = (id: string) => {
    caseTrigger.current =
      document.activeElement instanceof HTMLButtonElement
        ? document.activeElement
        : null;
    if (!props.onSelectTab) setLocalTab("overview");
    if (data && selectedSubscriptionId && !subscriptionId) {
      queryClient.setQueryData(
        [...prefix, selectedSubscriptionId, offset],
        data,
      );
    }
    onSelectCase(id, selectedSubscriptionId ?? undefined);
  };
  const closeCase = () =>
    onSelectCase(null, selectedSubscriptionId ?? undefined);
  const selectTab = (next: WorkflowTab) => {
    if (next === tab) return;
    if (props.onSelectTab) props.onSelectTab(next);
    else {
      if (caseId) closeCase();
      setLocalTab(next);
    }
  };
  const options = overview.isSuccess ? overview.data.subscriptions : [];
  const snapshotId = data?.snapshot_id;
  const canOpenAsk =
    onOpenAsk &&
    snapshotId &&
    selectedSubscriptionId &&
    !data.stale &&
    data.coverage === "current";
  const versionsAgree =
    selected.isSuccess &&
    selected.data.source_revision === data?.source_revision &&
    selected.data.stale === data.stale &&
    selected.data.local_date === data.local_date;
  const caseData = versionsAgree ? selected.data : undefined;
  const retainedRecord =
    caseData && !caseData.selected_case
      ? (caseData.selected_record ?? undefined)
      : undefined;
  const entry =
    caseData?.selected_case ??
    (retainedRecord ? sourceOnlyCase(retainedRecord) : null);
  const queue = (data?.cases ?? []).filter(
    (item) =>
      !(
        item.case_id === caseId &&
        selected.isError &&
        workspaceDenied(selected.error)
      ),
  );
  return (
    <article
      className="workflow-workspace"
      aria-labelledby="workflow-workspace-title"
    >
      <header className="workflow-workspace__header">
        <h1 id="workflow-workspace-title" tabIndex={-1} ref={fallbackFocus}>
          {title}
        </h1>
        {data?.status === "available" && selectedSubscriptionId && (
          <div className="workflow-workspace__actions">
            {canOpenAsk && (
              <button
                type="button"
                className="workflow-workspace__button workflow-workspace__button--primary"
                onClick={() =>
                  onOpenAsk(
                    {
                      subscription_id: selectedSubscriptionId,
                      snapshot_id: snapshotId,
                    },
                    title,
                  )
                }
              >
                Ask about this workflow
              </button>
            )}
            <button
              type="button"
              className="workflow-workspace__button"
              disabled={overview.isFetching || selected.isFetching}
              onClick={refresh}
            >
              Refresh
            </button>
          </div>
        )}
      </header>
      {kind === "management" && data?.management_delegation_available && (
        <>
          <ManagementDelegation
            actorId={props.actorId ?? identity}
            onStartWork={props.onStartWork}
            onOpenWork={onOpenWork}
            onOpenConversation={props.onOpenConversation}
            relatedWork={(id) => {
              const linked = data?.cases.find((item) =>
                item.work_links.some((ref) => ref.work_id === id),
              );
              return linked
                ? {
                    label: "Open linked electricity investigation",
                    open: () => openCase(linked.case_id),
                  }
                : undefined;
            }}
          />
          <h2 className="workflow-workspace__subheading">
            Electricity investigation
          </h2>
        </>
      )}
      {overview.isPending && (
        <>
          <p role="status" className="workflow-workspace__subtle">
            Loading workflow…
          </p>
          <div aria-hidden="true" className="workflow-workspace__skeletons">
            <span />
            <span />
            <span />
          </div>
        </>
      )}
      {overview.isError && (
        <div className="workflow-workspace__notice">
          <p role="alert">
            {workspaceDenied(overview.error)
              ? "This workflow is unavailable."
              : "The workflow could not be loaded."}
          </p>
          {!workspaceDenied(overview.error) && (
            <button
              type="button"
              className="workflow-workspace__button"
              onClick={refresh}
            >
              Retry read
            </button>
          )}
        </div>
      )}
      {data && options.length > 1 && onSelectSubscription && (
        <label className="workflow-workspace__picker">
          Installation
          <select
            value={selectedSubscriptionId ?? ""}
            onChange={(event) => onSelectSubscription(event.target.value)}
          >
            <option value="" disabled>
              Choose an installation
            </option>
            {options.map((item) => (
              <option key={item.subscription_id} value={item.subscription_id}>
                {item.subscription_id} · {subscriptionStatus[item.status]}
              </option>
            ))}
          </select>
        </label>
      )}
      {data?.status === "setup_required" && (
        <section className="workflow-workspace__notice">
          <h2>Setup required</h2>
          <p>Review the source and staff access to start monitoring.</p>
          {data.setup_available && onOpenSetup && (
            <button
              type="button"
              className="workflow-workspace__button"
              onClick={onOpenSetup}
            >
              Review setup
            </button>
          )}
        </section>
      )}
      {data?.status === "unavailable" && (
        <p role="status" className="workflow-workspace__notice">
          This workflow is unavailable.
        </p>
      )}
      {data?.status === "available" && !selectedSubscriptionId && (
        <p role="status" className="workflow-workspace__notice">
          Choose an installation to see its cases and coverage.
        </p>
      )}
      {data?.status === "available" && selectedSubscriptionId && (
        <>
          <SnapshotCoverage data={data} onOpenEvidence={onOpenEvidence} />
          <nav className="workflow-workspace__tabs" aria-label="Workflow views">
            <button
              type="button"
              aria-current={tab === "overview" ? "page" : undefined}
              onClick={() => selectTab("overview")}
            >
              Overview
            </button>
            <button
              type="button"
              aria-current={tab === "activity" ? "page" : undefined}
              onClick={() => selectTab("activity")}
            >
              Activity
            </button>
            {data.monitor && (
              <button
                type="button"
                aria-current={tab === "settings" ? "page" : undefined}
                onClick={() => selectTab("settings")}
              >
                Settings
              </button>
            )}
          </nav>
          {tab === "settings" && data.monitor && (
            <WorkflowMonitorSettings
              identity={identity}
              subscriptionId={selectedSubscriptionId}
              onChanged={refresh}
              reportingTimezone={data.reporting_timezone ?? undefined}
            />
          )}
          {tab === "activity" && (
            <section
              aria-label="Workflow activity"
              className="workflow-workspace__section"
            >
              <div className="workflow-workspace__section-head">
                <h2>Activity</h2>
              </div>
              {data.monitor && (
                <WorkflowMonitorActivity
                  identity={identity}
                  subscriptionId={selectedSubscriptionId}
                  reportingTimezone={data.reporting_timezone ?? undefined}
                />
              )}
              {queue.some((item) => item.reports.length > 0) ? (
                <ul className="workflow-workspace__list">
                  {queue
                    .flatMap((item) =>
                      item.reports.map((report, index) => ({
                        item,
                        report,
                        index,
                      })),
                    )
                    .sort(
                      (a, b) =>
                        Date.parse(b.report.received_at) -
                        Date.parse(a.report.received_at),
                    )
                    .map(({ item, report, index }) => (
                      <li
                        key={`${item.case_id}:${report.received_at}:${index}`}
                      >
                        <p>{report.text}</p>
                        <p className="workflow-workspace__subtle">
                          Reported by {report.recipient} ·{" "}
                          <Timestamp
                            value={report.received_at}
                            timezone={data.reporting_timezone}
                          />
                        </p>
                        <button
                          type="button"
                          className="workflow-workspace__button"
                          onClick={() => openCase(item.case_id)}
                        >
                          {item.key.join(" · ")}
                        </button>
                      </li>
                    ))}
                </ul>
              ) : (
                <p className="workflow-workspace__subtle">
                  No staff reports are available for this page of cases.
                </p>
              )}
            </section>
          )}
          {tab === "overview" && (
            <div
              className={`workflow-workspace__contents${caseId ? " workflow-workspace__contents--inspecting" : ""}`}
            >
              <div className="workflow-workspace__overview">
                {(data.stale || data.coverage !== "current") && (
                  <p
                    className="workflow-workspace__notice workflow-workspace__notice--caution"
                    role="status"
                  >
                    {data.stale
                      ? "Displayed values come from the last authorized snapshot. Refresh to check for newer input."
                      : "Source coverage is unknown. Missing observations may affect these results."}
                  </p>
                )}
                <section
                  className="workflow-workspace__section"
                  aria-label="Workflow cases"
                >
                  <div className="workflow-workspace__section-head">
                    <h2>Cases</h2>
                  </div>
                  {queue.length > 0 ? (
                    <ul className="workflow-workspace__list workflow-workspace__list--controls">
                      {queue.map((item) => (
                        <li key={item.case_id}>
                          <button
                            type="button"
                            className="workflow-workspace__row"
                            aria-label={item.key.join(" · ")}
                            aria-description={statusLabel[item.status]}
                            aria-expanded={item.case_id === caseId}
                            onClick={() => openCase(item.case_id)}
                          >
                            <span className="workflow-workspace__row-cell">
                              <strong>{item.key.join(" · ")}</strong>
                              {item.measures[0] && (
                                <span className="workflow-workspace__subtle">
                                  {item.measures[0].label} ·{" "}
                                  {exactValue(
                                    item.measures[0].value,
                                    item.measures[0].unit,
                                  )}
                                </span>
                              )}
                            </span>
                            <span className="workflow-workspace__row-cell">
                              {item.next_actor && (
                                <span>{item.next_actor}</span>
                              )}
                              {item.due_at && (
                                <Timestamp
                                  value={item.due_at}
                                  timezone={data.reporting_timezone}
                                />
                              )}
                            </span>
                            <CaseStatus status={item.status} />
                          </button>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="workflow-workspace__notice">
                      {data.coverage === "current"
                        ? "No cases are recorded in this monitored scope."
                        : "Cases are unavailable until the source coverage can be checked."}
                    </p>
                  )}
                  {(offset > 0 || data.next_offset !== null) && (
                    <div className="workflow-workspace__actions">
                      <button
                        type="button"
                        className="workflow-workspace__button"
                        disabled={offset === 0}
                        onClick={() =>
                          setOffsets((pages) => pages.slice(0, -1))
                        }
                      >
                        Previous cases
                      </button>
                      <button
                        type="button"
                        className="workflow-workspace__button"
                        disabled={data.next_offset === null}
                        onClick={() => {
                          const next = data.next_offset;
                          if (next !== null)
                            setOffsets((pages) => [...pages, next]);
                        }}
                      >
                        Next cases
                      </button>
                    </div>
                  )}
                </section>
                <DomainOverview
                  key={snapshotId ?? "empty"}
                  data={data}
                  onSelectCase={openCase}
                />
                {data.analytics && (
                  <WorkflowAnalyticsPane
                    key={selectedSubscriptionId}
                    analytics={data.analytics}
                    kind={kind}
                    identity={identity}
                    subscriptionId={selectedSubscriptionId}
                    onOpenEvidence={onOpenEvidence}
                  />
                )}
              </div>
              {caseId &&
                (entry && caseData ? (
                  <CaseInspector
                    key={`${selectedSubscriptionId}:${entry.case_id}`}
                    identity={identity}
                    data={caseData}
                    entry={entry}
                    retainedRecord={retainedRecord}
                    onClose={closeCase}
                    onOpenAsk={onOpenAsk}
                    onOpenWork={onOpenWork}
                    onOpenEvidence={onOpenEvidence}
                    onReviewed={refresh}
                  />
                ) : (
                  <aside
                    id="workflow-case-inspector"
                    className="workflow-workspace__inspector"
                    aria-label="Case"
                  >
                    <p role="status">
                      {selected.isPending
                        ? "Loading case…"
                        : selected.isError && workspaceDenied(selected.error)
                          ? "This case is unavailable."
                          : selected.isSuccess && !versionsAgree
                            ? "The workflow changed while the case was loading. Refresh to see the current case."
                            : "This case could not be loaded."}
                    </p>
                    <div className="workflow-workspace__actions">
                      <button
                        type="button"
                        className="workflow-workspace__button"
                        onClick={closeCase}
                      >
                        Close case
                      </button>
                      {!selected.isPending &&
                        !(
                          selected.isError && workspaceDenied(selected.error)
                        ) && (
                          <button
                            type="button"
                            className="workflow-workspace__button"
                            onClick={refresh}
                          >
                            Refresh case
                          </button>
                        )}
                    </div>
                  </aside>
                ))}
            </div>
          )}
        </>
      )}
    </article>
  );
}
