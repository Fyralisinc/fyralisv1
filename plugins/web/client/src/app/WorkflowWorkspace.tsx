import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { useIsFetching, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError, type WorkspaceAskScope } from "../api/client";
import type { DealerOrderJourney } from "../api/dealerOrderJourneys";
import {
  readWorkflowWorkspace,
  type StaffWorkspace,
  type StaffWorkspaceCase,
  type WorkflowWorkspaceKind,
  type WorkspaceDomain,
} from "../api/workflowWorkspace";
import {
  workspaceHref,
  workspaceWorkflowTitle,
  type WorkflowTab,
  type WorkspaceLocation,
} from "../state/ui";
import { ProductIcon } from "./ProductIcon";
import { dealerOrderKey, LinkedDealerOrder } from "./LinkedDealerOrder";
import {
  recordViewColumns,
  workflowTasks,
  recordReference,
} from "./workflowTasks";
import type { SourceContext } from "./SourceReading";
import {
  RecordFollowUpPanel,
  WorkflowFollowUpRequests,
} from "./RecordFollowUpPanel";
import { StaffCaseReview } from "./StaffCases";
import {
  WorkflowMonitorActivity,
  WorkflowMonitorSettings,
} from "./WorkflowMonitorSettings";
import { ManagementDelegation } from "./ManagementDelegation";
import { WorkflowCaseUnderstanding } from "./WorkflowCaseUnderstanding";
import { WorkflowAnalyticsPane } from "./WorkflowAnalyticsPane";
import "../design/workflow-workspace.css";
import "../design/workflow-case-reading.css";

export type { WorkflowWorkspaceKind } from "../api/workflowWorkspace";

export interface WorkflowWorkspaceProps {
  identity: string;
  actorId?: string;
  dealerOrderJourneys?: readonly DealerOrderJourney[];
  onNavigateLinkedRecord?: (location: WorkspaceLocation) => void;
  canRequestFollowUp?: boolean;
  onOpenFollowUp?: (id: string) => void;
  pageTitle?: string;
  kind: WorkflowWorkspaceKind;
  subscriptionId?: string | null;
  caseId?: string | null;
  tab?: WorkflowTab;
  onSelectTab?: (tab: WorkflowTab) => void;
  onSelectSubscription?: (id: string) => void;
  onSelectCase: (id: string | null, subscriptionId?: string) => void;
  onOpenAsk?: (scope: WorkspaceAskScope, label: string) => void;
  onAskTargetChange?: (
    target: { scope: WorkspaceAskScope; label: string } | null,
  ) => void;
  onOpenWork: (id: string) => void;
  onOpenEvidence: (id: string, context?: SourceContext) => void;
  onOpenSetup?: () => void;
  onStartWork?: () => void;
  onOpenConversation?: (requestId: string, threadId?: string) => void;
}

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
  canRequestFollowUp,
  onOpenFollowUp,
  data,
  entry,
  retainedRecord,
  dealerOrderJourneys,
  onNavigateLinkedRecord,
  onClose,
  onOpenAsk,
  onOpenWork,
  onStartWork,
  onOpenEvidence,
  onRefresh,
  refreshing,
  onReviewed,
}: {
  identity: string;
  canRequestFollowUp?: boolean;
  onOpenFollowUp?: (id: string) => void;
  data: StaffWorkspace;
  entry: StaffWorkspaceCase;
  retainedRecord?: WorkspaceDomain["records"][number];
  dealerOrderJourneys?: WorkflowWorkspaceProps["dealerOrderJourneys"];
  onNavigateLinkedRecord?: WorkflowWorkspaceProps["onNavigateLinkedRecord"];
  onClose: () => void;
  onOpenAsk: WorkflowWorkspaceProps["onOpenAsk"];
  onOpenWork: WorkflowWorkspaceProps["onOpenWork"];
  onStartWork?: WorkflowWorkspaceProps["onStartWork"];
  onOpenEvidence: WorkflowWorkspaceProps["onOpenEvidence"];
  onRefresh: () => void;
  refreshing: boolean;
  onReviewed: () => void;
}) {
  const title = entry.key.join(" · ");
  const reference = recordReference(data.kind, entry.key);
  const heading = useRef<HTMLHeadingElement>(null);
  const {
    subscription_id: subscriptionId,
    snapshot_id: snapshotId,
    selection_id: selectionId,
  } = data;
  const sourceScope =
    subscriptionId && snapshotId && selectionId && !data.stale
      ? { kind: data.kind, subscriptionId, snapshotId, caseId: selectionId }
      : undefined;
  const caseScope =
    data.coverage === "current" && !data.read_only ? sourceScope : undefined;
  const exactRecord = data.selected_record;
  const task = workflowTasks[data.kind];
  const isCollections = data.kind === "collections";
  const invoiceCaseIds = [
    selectionId,
    entry.case_id,
    exactRecord?.source_record_id,
    exactRecord?.id,
  ];
  const linkedOrders =
    isCollections && !data.stale && !refreshing
      ? (dealerOrderJourneys?.filter(
          ({ origin_invoice_record: origin }) =>
            origin &&
            origin.subscription_id === subscriptionId &&
            invoiceCaseIds.includes(origin.case_id),
        ) ?? [])
      : [];
  // Offer to check an invoice or a visible evidence gap while the signed request context loads.
  const showRequestWhileLoading = Boolean(
    exactRecord?.in_current_cohort &&
    !data.stale &&
    !data.read_only &&
    data.monitor?.state !== "paused" &&
    data.monitor?.state !== "disabled" &&
    exactRecord.source_refs.some(
      (ref) => ref.evidence_id && ref.row_numbers.length,
    ) &&
    (isCollections ||
      exactRecord.reason ||
      exactRecord.status === "unknown" ||
      [
        "partial",
        "awaiting_clearance",
        "awaiting_acceptance",
        "approved_quantity_fulfilled",
        "missing_receipt",
      ].includes(exactRecord.status) ||
      (data.kind === "dispatch" && exactRecord.status === "mismatch") ||
      (exactRecord.status === "decline" &&
        exactRecord.cells.some(
          (cell) => cell.id === "later_posted" && cell.value === null,
        ))),
  );
  const paymentCalendar =
    isCollections && caseScope && exactRecord?.in_current_cohort
      ? data.domain?.views.find((view) => view.kind === "payment_calendar")
      : undefined;
  const reviewedPayments =
    paymentCalendar?.rows.filter(
      (row) => exactRecord && row.case_ids.includes(exactRecord.id),
    ) ?? [];
  const measures = exactRecord?.cells.length
    ? exactRecord.cells
    : entry.measures;
  const primaryFigure = exactRecord?.cells.find(
    (cell) => cell.id === task.cell,
  );
  const mainFigure = primaryFigure ?? measures[0];
  const mainFigureLabel =
    data.kind === "orders" && (primaryFigure || !exactRecord)
      ? task.measure
      : mainFigure?.label === "Remaining overdue invoice balance"
        ? "Overdue invoice balance"
        : mainFigure?.label;
  const comparisonFigures = !data.stale
    ? (task.caseFigures ?? []).flatMap((id) => {
        const figure = exactRecord?.cells.find((cell) => cell.id === id);
        return figure && figure !== mainFigure ? [figure] : [];
      })
    : [];
  const stockResolution =
    data.kind === "daily" &&
    !data.stale &&
    !retainedRecord &&
    exactRecord &&
    primaryFigure?.value != null &&
    ["shortage", "surplus", "matched"].includes(exactRecord.status)
      ? friendlyStatus(exactRecord.status)
      : null;
  const remainingPromise = isCollections
    ? exactRecord?.cells.find(
        (cell) => cell.id === "remaining_promise" && cell !== mainFigure,
      )
    : undefined;
  const noPaymentPromise =
    paymentCalendar &&
    reviewedPayments.length === 0 &&
    remainingPromise?.value === null;
  const moreFigures = measures.filter(
    (measure) =>
      measure !== mainFigure &&
      measure !== remainingPromise &&
      !comparisonFigures.some((figure) => figure === measure),
  );
  const evidence = new Map(
    (data.coverage === "current" ? entry.evidence : []).map((source) => [
      `${source.evidence_id}:${source.revision}`,
      source,
    ]),
  );
  for (const source of exactRecord?.source_refs ?? []) {
    if (
      !source.evidence_id ||
      (!source.row_numbers.length && data.coverage !== "current")
    )
      continue;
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
  const [review, setReview] = useState<"unopened" | "open" | "closed">(
    "unopened",
  );
  const canReview = Boolean(subscriptionId && entry.reply_review_available);
  const hasWork = entry.work_links.length > 0;
  const isManagement = data.kind === "management";
  const draftAssignment =
    isManagement && data.management_delegation_available
      ? onStartWork
      : undefined;
  const existingWorkLabel = isManagement ? "View existing work" : "Open work";
  const staffActionFirst =
    isCollections && canReview && Boolean(entry.next_actor);
  const reviewButton = canReview && (
    <button
      type="button"
      className={`workflow-workspace__button${staffActionFirst || !hasWork ? " workflow-workspace__button--primary" : ""}`}
      aria-expanded={review === "open"}
      aria-controls="workflow-case-reply"
      onClick={() =>
        setReview((current) => (current === "open" ? "closed" : "open"))
      }
    >
      Staff questions and replies
    </button>
  );
  const exactCountAvailable =
    data.kind === "daily" &&
    exactRecord?.in_current_cohort &&
    exactRecord.cells.some(
      (cell) => cell.id === "reported_count" && cell.value !== null,
    );
  const coverageNotice = data.stale
    ? "These figures may be out of date. Refresh to check for changes."
    : data.coverage === "current"
      ? null
      : data.kind === "daily" && exactRecord?.record_coverage === "known"
        ? "This cutoff has both checked inputs. Other records in the workflow may be incomplete."
        : exactCountAvailable
          ? "Some workflow sources are unavailable. The reported count below is available for this yard."
          : "Some source records are unavailable. Figures may be incomplete.";

  useLayoutEffect(() => {
    heading.current?.focus();
  }, [entry.case_id]);

  return (
    <section
      id="workflow-case-inspector"
      className="workflow-case-reading"
      aria-labelledby="workflow-record-title"
      onKeyDown={(event) => {
        if (event.key === "Escape" && !event.defaultPrevented) {
          event.stopPropagation();
          onClose();
        }
      }}
    >
      <div className="workflow-case-reading__navigation">
        <button
          type="button"
          className="workflow-case-reading__quiet"
          onClick={onClose}
        >
          <ProductIcon name="back" size={17} /> Back to{" "}
          {workspaceWorkflowTitle(
            data.kind,
            data.management_delegation_available,
          )}
        </button>
        <button
          type="button"
          className="workflow-case-reading__quiet"
          disabled={refreshing}
          onClick={onRefresh}
        >
          <ProductIcon name="refresh" size={17} /> Refresh
        </button>
      </div>

      <header className="workflow-case-reading__identity">
        <div>
          <h1
            id="workflow-record-title"
            aria-label={title}
            tabIndex={-1}
            ref={heading}
          >
            {entry.key[0]}
          </h1>
          {reference && (
            <p className="workflow-case-reading__reference">{reference}</p>
          )}
        </div>
        {retainedRecord ? (
          <span className="workflow-workspace__state">
            {friendlyStatus(retainedRecord.status)}
          </span>
        ) : (
          <CaseStatus status={entry.status} />
        )}
      </header>

      {canRequestFollowUp && subscriptionId && selectionId && snapshotId && (
        <RecordFollowUpPanel
          key={identity + ":" + selectionId}
          identity={identity}
          record={{
            workflow: data.kind,
            subscription_id: subscriptionId,
            case_id: selectionId,
          }}
          snapshotId={snapshotId}
          localDate={data.local_date}
          timezone={data.reporting_timezone}
          showRequestWhileLoading={showRequestWhileLoading}
          stale={data.stale}
          onOpenFollowUp={onOpenFollowUp}
          onRefresh={onRefresh}
        />
      )}

      {coverageNotice && (
        <p
          className="workflow-workspace__notice workflow-workspace__notice--caution"
          role="status"
        >
          {coverageNotice}
        </p>
      )}

      <div
        className={`workflow-case-reading__facts${comparisonFigures.length > 0 ? " workflow-case-reading__facts--comparison" : ""}`}
      >
        {mainFigure ? (
          <dl
            className="workflow-case-reading__figures"
            aria-label="Key figures"
          >
            <div>
              <dt>{mainFigureLabel}</dt>
              <dd>
                {exactValue(mainFigure.value, mainFigure.unit)}
                {stockResolution && (
                  <span className="workflow-case-reading__measure-state">
                    {stockResolution}
                  </span>
                )}
              </dd>
            </div>
            {remainingPromise && (
              <div>
                <dt>
                  {noPaymentPromise
                    ? "Payment promise"
                    : remainingPromise.label === "Unfulfilled reviewed promise"
                      ? "Remaining reviewed promise"
                      : remainingPromise.label}
                </dt>
                <dd>
                  {noPaymentPromise
                    ? "No payment promise recorded"
                    : exactValue(remainingPromise.value, remainingPromise.unit)}
                </dd>
              </div>
            )}
            {comparisonFigures.map((figure) => (
              <div key={figure.id}>
                <dt>{figure.label}</dt>
                <dd>{exactValue(figure.value, figure.unit)}</dd>
              </div>
            ))}
          </dl>
        ) : (
          <p className="workflow-workspace__subtle">
            No figures are available from the source records.
          </p>
        )}
        {!retainedRecord && (
          <dl
            className="workflow-case-reading__follow-up"
            aria-label="Next follow-up"
          >
            <div>
              <dt>{canRequestFollowUp ? "Workflow contact" : "Next owner"}</dt>
              <dd>{entry.next_actor ?? "Unknown"}</dd>
            </div>
            <div>
              <dt>{isCollections ? "Staff follow-up due" : "Follow-up due"}</dt>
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
        )}
      </div>

      {exactRecord?.reason && (
        <p className="workflow-case-reading__reason">{exactRecord.reason}</p>
      )}
      {linkedOrders.length > 0 && (
        <section
          className="linked-dealer-orders"
          aria-labelledby="workflow-linked-orders"
        >
          <h2 id="workflow-linked-orders">Linked dealer orders</h2>
          <ul>
            {linkedOrders.map((journey) => (
              <li key={dealerOrderKey(journey)}>
                <LinkedDealerOrder
                  journey={journey}
                  onNavigate={onNavigateLinkedRecord}
                />
              </li>
            ))}
          </ul>
        </section>
      )}
      {entry.reply_waiting_for_source_refresh && (
        <p className="workflow-case-reading__reason" role="status">
          Reply received. The source changed. Follow-up is pending.
        </p>
      )}

      {(draftAssignment ||
        hasWork ||
        canReview ||
        (onOpenAsk && caseScope)) && (
        <div className="workflow-workspace__actions workflow-case-reading__actions">
          {draftAssignment && (
            <button
              type="button"
              className="workflow-workspace__button workflow-workspace__button--primary"
              onClick={draftAssignment}
            >
              Draft assignment
            </button>
          )}
          {staffActionFirst && reviewButton}
          {entry.work_links.map(({ work_id }, index) => (
            <button
              type="button"
              key={work_id}
              className={`workflow-workspace__button${index === 0 && !staffActionFirst && !draftAssignment ? " workflow-workspace__button--primary" : ""}`}
              onClick={() => onOpenWork(work_id)}
            >
              {entry.work_links.length === 1
                ? existingWorkLabel
                : `${existingWorkLabel} ${index + 1}`}
            </button>
          ))}
          {!staffActionFirst && reviewButton}
          {onOpenAsk && caseScope && (
            <button
              type="button"
              className={
                draftAssignment || hasWork || canReview
                  ? "workflow-case-reading__quiet"
                  : "workflow-workspace__button workflow-workspace__button--primary"
              }
              onClick={() =>
                onOpenAsk(
                  {
                    subscription_id: caseScope.subscriptionId,
                    snapshot_id: caseScope.snapshotId,
                    case_id: caseScope.caseId,
                  },
                  title,
                )
              }
            >
              {retainedRecord ? "Ask about this record" : "Ask about this case"}
            </button>
          )}
        </div>
      )}

      {canReview && subscriptionId && (
        <div
          id="workflow-case-reply"
          className="workflow-case-reading__review"
          hidden={review !== "open"}
        >
          {review !== "unopened" && (
            <StaffCaseReview
              identity={identity}
              subscriptionId={subscriptionId}
              caseId={entry.case_id}
              onReviewed={onReviewed}
            />
          )}
        </div>
      )}

      <div className="workflow-case-reading__support">
        {reviewedPayments.length > 0 && (
          <details className="workflow-case-reading__disclosure">
            <summary>
              Reviewed payment promises <ProductIcon name="chevron" size={17} />
            </summary>
            <ul className="workflow-workspace__list">
              {reviewedPayments.map((term) => (
                <li key={term.id}>
                  <dl className="workflow-case-reading__figures">
                    {term.cells.map((cell) => (
                      <div key={cell.id}>
                        <dt>{cell.label}</dt>
                        <dd>
                          {cell.id === "due" &&
                          cell.value &&
                          Number.isFinite(Date.parse(cell.value)) ? (
                            <Timestamp
                              value={cell.value}
                              timezone={data.reporting_timezone}
                            />
                          ) : (
                            exactValue(cell.value, cell.unit)
                          )}
                        </dd>
                      </div>
                    ))}
                  </dl>
                </li>
              ))}
            </ul>
          </details>
        )}
        {moreFigures.length > 0 && (
          <details className="workflow-case-reading__disclosure">
            <summary>
              More figures <ProductIcon name="chevron" size={17} />
            </summary>
            <dl className="workflow-case-reading__figures">
              {moreFigures.map((measure, index) => (
                <div key={"id" in measure ? measure.id : index}>
                  <dt>{measure.label}</dt>
                  <dd>{exactValue(measure.value, measure.unit)}</dd>
                </div>
              ))}
            </dl>
          </details>
        )}
        <details className="workflow-case-reading__disclosure">
          <summary>
            Sources <ProductIcon name="chevron" size={17} />
          </summary>
          {data.as_of && (
            <p className="workflow-workspace__subtle">
              {data.stale ? "Last known figures from " : "Figures as of "}
              <Timestamp
                value={data.as_of}
                timezone={data.reporting_timezone}
              />
            </p>
          )}
          {evidence.size === 0 || !sourceScope ? (
            <p className="workflow-workspace__subtle">
              No accessible source is linked to this record.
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
                        workflowEvidence: sourceScope,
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
        </details>
        {entry.reports.length > 0 && (
          <details className="workflow-case-reading__disclosure">
            <summary>
              Staff reports <ProductIcon name="chevron" size={17} />
            </summary>
            <section aria-label="Staff reports">
              <ul className="workflow-workspace__list">
                {entry.reports.map((report, index) => (
                  <li
                    key={`${report.recipient}:${report.received_at}:${index}`}
                  >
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
          </details>
        )}
        {entry.understanding && !retainedRecord && (
          <details className="workflow-case-reading__disclosure">
            <summary>
              Business understanding and history{" "}
              <ProductIcon name="chevron" size={17} />
            </summary>
            <WorkflowCaseUnderstanding
              understanding={entry.understanding}
              onOpenEvidence={onOpenEvidence}
              sourceScope={caseScope}
            />
          </details>
        )}
      </div>
    </section>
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
  const [visibleView, setVisibleView] = useState(0);
  const [allColumns, setAllColumns] = useState(false);
  if (!domain)
    return (
      <p className="workflow-workspace__empty">
        No reviewed records are available for this workflow.
      </p>
    );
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
      {domain.views.length > 1 && (
        <label className="workflow-workspace__picker">
          Show
          <select
            value={visibleView}
            onChange={(event) => {
              setVisibleView(Number(event.target.value));
              setAllColumns(false);
              setDrilldown(undefined);
            }}
          >
            {domain.views.map((view, index) => (
              <option key={view.kind} value={index}>
                {view.label}
              </option>
            ))}
          </select>
        </label>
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
      {domain.views.slice(visibleView, visibleView + 1).map((view) => {
        const fields = [
          ...new Map(
            view.rows.flatMap((row) =>
              row.cells.map((cell) => [cell.id, cell.label] as const),
            ),
          ),
        ];
        const preferred = recordViewColumns[view.kind];
        const summaryColumns = preferred.flatMap((id) =>
          fields.filter(([field]) => field === id),
        );
        const columns = allColumns
          ? fields
          : summaryColumns.length
            ? summaryColumns
            : fields.slice(0, 2);
        return (
          <section
            className="workflow-workspace__section"
            key={view.kind}
            aria-label={view.label}
          >
            <div className="workflow-workspace__section-head">
              <h2>{view.label}</h2>
              {fields.length > (summaryColumns.length || 2) && (
                <label className="workflow-column-toggle">
                  <input
                    type="checkbox"
                    checked={allColumns}
                    onChange={(event) => setAllColumns(event.target.checked)}
                  />{" "}
                  All columns
                </label>
              )}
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
                <table
                  className="workflow-record-table"
                  role="table"
                  aria-label={view.label}
                >
                  <thead role="rowgroup">
                    <tr role="row">
                      <th scope="col" role="columnheader">
                        Record
                      </th>
                      {columns.map(([id, label]) => (
                        <th scope="col" role="columnheader" key={id}>
                          {label}
                        </th>
                      ))}
                      <th scope="col" role="columnheader">
                        Status
                      </th>
                    </tr>
                  </thead>
                  <tbody role="rowgroup">
                    {view.rows.map((row) => (
                      <tr role="row" key={row.id}>
                        <th scope="row" role="rowheader">
                          {onRow(row.label, row.case_ids)}
                        </th>
                        {columns.map(([id, label]) => {
                          const cell = row.cells.find((item) => item.id === id);
                          return (
                            <td role="cell" key={id}>
                              <span
                                className="workflow-record-table__label"
                                aria-hidden="true"
                              >
                                {label}
                              </span>
                              <span className="workflow-record-table__value">
                                {cell
                                  ? exactValue(cell.value, cell.unit)
                                  : "Unknown"}
                              </span>
                            </td>
                          );
                        })}
                        <td role="cell">
                          <span
                            className="workflow-record-table__label"
                            aria-hidden="true"
                          >
                            Status
                          </span>
                          <span className="workflow-record-table__value">
                            {friendlyStatus(row.status)}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        );
      })}
      {domain.metrics.length > 0 && (
        <details className="workflow-disclosure workflow-totals">
          <summary>Totals and calculations</summary>
          <section
            className="workflow-workspace__section"
            aria-label="Workflow metrics"
          >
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
        </details>
      )}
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
  const [showAllFinanceOrders, setShowAllFinanceOrders] = useState(false);
  const requestedTab = props.tab ?? localTab;
  const [offsets, setOffsets] = useState([0]);
  const offset = offsets[offsets.length - 1];
  const prefix = ["workflow-workspace", identity, kind];
  const pinnedCase = Boolean(caseId && subscriptionId);
  const overviewKey = [...prefix, subscriptionId ?? null, offset];
  const overview = useQuery({
    queryKey: overviewKey,
    queryFn: ({ signal }) =>
      readWorkflowWorkspace(kind, { subscriptionId, offset, signal }),
    enabled: !pinnedCase,
    retry: false,
  });
  const data = overview.isSuccess ? overview.data : undefined;
  const selectedSubscriptionId = data?.subscription_id;
  const caseSubscriptionId = subscriptionId ?? selectedSubscriptionId;
  const task = workflowTasks[kind];
  const hasAssignments =
    kind === "management" && Boolean(data?.management_delegation_available);
  const installed =
    data?.status === "available" && Boolean(selectedSubscriptionId);
  const canChooseElectricity =
    hasAssignments &&
    Boolean(data?.setup_available || data?.subscriptions.length);
  const tab =
    !installed &&
    hasAssignments &&
    !(requestedTab === "records" && canChooseElectricity)
      ? "overview"
      : requestedTab;
  const viewingAssignments = hasAssignments && tab === "overview";
  const assignmentOwner = props.actorId ?? identity;
  const supportingQuery = viewingAssignments
    ? ["management-delegations", assignmentOwner]
    : ["workflow-monitor", identity, selectedSubscriptionId];
  const supportingReads = useIsFetching({ queryKey: supportingQuery });
  const caseKey = [
    ...prefix,
    caseSubscriptionId ?? null,
    "case",
    caseId ?? null,
  ];
  const selected = useQuery({
    queryKey: caseKey,
    queryFn: ({ signal }) =>
      readWorkflowWorkspace(kind, {
        subscriptionId: caseSubscriptionId,
        caseId,
        signal,
      }),
    enabled: Boolean(
      caseId && caseSubscriptionId && (pinnedCase || overview.isSuccess),
    ),
    staleTime: 0,
    retry: false,
  });
  const activePage = pinnedCase && selected.isSuccess ? selected.data : data;
  const title = activePage
    ? workspaceWorkflowTitle(kind, activePage.management_delegation_available)
    : (props.pageTitle ?? workspaceWorkflowTitle(kind));
  const fallbackFocus = useRef<HTMLHeadingElement>(null);
  const caseTrigger = useRef<HTMLElement | null>(null);
  const hadCase = useRef(false);
  useEffect(() => {
    setOffsets([0]);
  }, [kind, selectedSubscriptionId]);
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
  const refreshCase = async () => {
    const queryKey = !pinnedCase && !overview.isSuccess ? overviewKey : caseKey;
    const filters = { queryKey, exact: true, type: "active" as const };
    // An initial fetch without cached data must be explicitly canceled before retrying it.
    await queryClient.cancelQueries(filters);
    if (pinnedCase) await queryClient.invalidateQueries(filters);
    else refresh();
  };
  const refreshPage = () => {
    refresh();
    if (tab === "overview" && props.onOpenFollowUp) {
      void queryClient.invalidateQueries({
        queryKey: ["workspace-attention", identity],
      });
    }
    if (viewingAssignments || tab === "activity" || tab === "settings") {
      void queryClient.invalidateQueries({ queryKey: supportingQuery });
    }
  };
  const openCase = (id: string) => {
    caseTrigger.current =
      document.activeElement instanceof HTMLElement
        ? document.activeElement
        : null;
    if (data && selectedSubscriptionId && !subscriptionId) {
      queryClient.setQueryData(
        [...prefix, selectedSubscriptionId, offset],
        data,
      );
    }
    onSelectCase(id, selectedSubscriptionId ?? undefined);
  };
  const closeCase = () => onSelectCase(null, caseSubscriptionId ?? undefined);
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
    pinnedCase ||
    (selected.isSuccess &&
      data &&
      selected.data.source_revision === data.source_revision &&
      selected.data.stale === data.stale &&
      selected.data.local_date === data.local_date);
  const loadingCase =
    (!pinnedCase && overview.isPending) ||
    (selected.isFetching &&
      (selected.isPending || !selected.isFetchedAfterMount));
  const unavailableCase =
    (!pinnedCase &&
      (workspaceDenied(overview.error) ||
        (overview.isSuccess && !caseSubscriptionId))) ||
    workspaceDenied(selected.error);
  const changedCase =
    selected.error instanceof ApiError &&
    selected.error.code === "case_subscription_changed";
  const caseData =
    selected.isSuccess && !loadingCase && versionsAgree
      ? selected.data
      : undefined;
  const retainedRecord =
    caseData && !caseData.selected_case
      ? (caseData.selected_record ?? undefined)
      : undefined;
  const entry =
    caseData?.selected_case ??
    (retainedRecord ? sourceOnlyCase(retainedRecord) : null);
  // The bottom Ask bar uses the same issued snapshot as the page's own Ask action.
  const dockData = caseId
    ? caseData
    : canOpenAsk && !viewingAssignments
      ? data
      : undefined;
  const dockSelection = caseId ? dockData?.selection_id : undefined;
  const dockSubscription =
    onOpenAsk &&
    dockData?.coverage === "current" &&
    !dockData.stale &&
    (!caseId || (dockSelection && entry))
      ? dockData.subscription_id
      : undefined;
  const dockSnapshot = dockData?.snapshot_id;
  const dockLabel = caseId
    ? entry?.key.join(" · ")
    : kind === "management"
      ? "Electricity investigation"
      : title;
  const publishAskTarget = props.onAskTargetChange;
  useLayoutEffect(() => {
    if (!publishAskTarget) return;
    publishAskTarget(
      dockSubscription && dockSnapshot && dockLabel
        ? {
            scope: {
              subscription_id: dockSubscription,
              snapshot_id: dockSnapshot,
              ...(dockSelection ? { case_id: dockSelection } : {}),
            },
            label: dockLabel,
          }
        : null,
    );
    return () => publishAskTarget(null);
  }, [
    publishAskTarget,
    dockSubscription,
    dockSnapshot,
    dockSelection,
    dockLabel,
  ]);
  const queue = (data?.cases ?? []).filter(
    (item) =>
      !(
        item.case_id === caseId &&
        selected.isError &&
        workspaceDenied(selected.error)
      ),
  );
  const followUps = queue.filter((item) => item.status !== "verified");
  const financeOrders =
    kind === "orders" && data && !data.stale && !overview.isFetching
      ? (props.dealerOrderJourneys ?? []).filter(
          ({ status, order_record: order }) =>
            order &&
            order.subscription_id === selectedSubscriptionId &&
            (status === "ready_for_finance" || status === "evidence_requested"),
        )
      : [];
  const nav = (value: WorkflowTab, label: string) => (
    <a
      key={value}
      href={workspaceHref({
        section: "workflow",
        workflow: kind,
        subscriptionId: selectedSubscriptionId ?? undefined,
        tab: value,
      })}
      aria-current={tab === value ? "page" : undefined}
      onClick={(event) => {
        if (
          event.button ||
          event.metaKey ||
          event.ctrlKey ||
          event.shiftKey ||
          event.altKey
        )
          return;
        event.preventDefault();
        selectTab(value);
      }}
    >
      {label}
    </a>
  );
  const pagination = (offset > 0 || data?.next_offset != null) && (
    <div className="workflow-workspace__actions workflow-pagination">
      <button
        type="button"
        className="workflow-workspace__button"
        disabled={offset === 0}
        onClick={() => setOffsets((pages) => pages.slice(0, -1))}
      >
        Previous page
      </button>
      <button
        type="button"
        className="workflow-workspace__button"
        disabled={data?.next_offset == null}
        onClick={() => {
          const next = data?.next_offset;
          if (next != null) setOffsets((pages) => [...pages, next]);
        }}
      >
        Next page
      </button>
    </div>
  );
  const setup = data?.status === "setup_required" && (
    <section className="workflow-workspace__notice">
      <h2>Setup required</h2>
      <p>Review the source files and who can receive follow-ups.</p>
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
  );
  const queueList = data && (
    <section aria-label={task.queue} className="workflow-queue">
      <h2>{task.queue}</h2>
      {followUps.length > 0 ? (
        <>
          <div className="workflow-queue__columns">
            <span>{task.subject}</span>
            <span>{task.measure}</span>
            <span>Next follow-up</span>
          </div>
          <ul className="workflow-queue__list">
            {followUps.map((item) => {
              const record = data.domain?.records.find(
                (row) => row.native_case_id === item.case_id,
              );
              const metric = record?.cells.find(
                (cell) => cell.id === task.cell,
              );
              // The native sales follow-up measures a recovery target, while this column compares the baseline.
              const measure =
                metric ??
                (kind === "lost_sales" ? undefined : item.measures[0]);
              const amount = measure
                ? exactValue(measure.value, measure.unit)
                : "Unknown";
              const amountText =
                kind === "daily" &&
                metric?.value &&
                record &&
                ["shortage", "surplus"].includes(record.status)
                  ? `${exactValue(metric.value.replace(/^-/, ""), metric.unit)} ${record.status}`
                  : amount;
              const reference = recordReference(kind, item.key);
              return (
                <li key={item.case_id}>
                  <a
                    className="workflow-queue__row"
                    href={workspaceHref({
                      section: "workflow",
                      workflow: kind,
                      subscriptionId: selectedSubscriptionId ?? undefined,
                      tab,
                      caseId: item.case_id,
                    })}
                    aria-label={item.key.join(" · ")}
                    aria-description={`${task.measure}: ${amountText}. ${item.next_actor ?? "Next owner unknown"}.`}
                    onClick={(event) => {
                      if (
                        event.button ||
                        event.metaKey ||
                        event.ctrlKey ||
                        event.shiftKey ||
                        event.altKey
                      )
                        return;
                      event.preventDefault();
                      openCase(item.case_id);
                    }}
                  >
                    <span className="workflow-queue__identity">
                      <strong>{item.key[0]}</strong>
                      {reference && <small>{reference}</small>}
                    </span>
                    <span className="workflow-queue__amount">
                      <small>{task.measure}</small>
                      {amountText}
                    </span>
                    <span className="workflow-queue__next">
                      <span>
                        {item.next_actor
                          ? `Waiting for ${item.next_actor[0].toUpperCase() + item.next_actor.slice(1)}`
                          : item.reply_waiting_for_source_refresh
                            ? "Reply received"
                            : "Owner unknown"}
                      </span>
                      {item.due_at && (
                        <small>
                          {kind === "collections"
                            ? "Staff follow-up due"
                            : "Follow-up due"}{" "}
                          <time
                            dateTime={item.due_at}
                            title={new Date(item.due_at).toLocaleString(
                              undefined,
                              {
                                timeZone: data.reporting_timezone ?? "UTC",
                                timeZoneName: "short",
                              },
                            )}
                          >
                            {new Intl.DateTimeFormat(undefined, {
                              month: "short",
                              day: "numeric",
                              year: "numeric",
                              timeZone: data.reporting_timezone ?? "UTC",
                            }).format(new Date(item.due_at))}
                          </time>
                        </small>
                      )}
                    </span>
                    <ProductIcon name="forward" size={17} />
                  </a>
                </li>
              );
            })}
          </ul>
        </>
      ) : (
        <p className="workflow-workspace__empty">
          {data.coverage !== "current" || data.stale
            ? "Current records are needed to check which cases the monitor has flagged."
            : offset || data.next_offset != null
              ? "The monitor has flagged no open cases on this page."
              : "The monitor has flagged no open cases in these records."}
        </p>
      )}
      {pagination}
    </section>
  );
  return (
    <article
      className="workflow-workspace"
      aria-labelledby={
        caseId && entry
          ? "workflow-record-title"
          : caseId
            ? "workflow-case-state"
            : "workflow-workspace-title"
      }
    >
      <div hidden={Boolean(caseId)} className="workflow-reading-page">
        <header className="workflow-workspace__header">
          <div>
            <h1 id="workflow-workspace-title" tabIndex={-1} ref={fallbackFocus}>
              {title}
            </h1>
            <p className="workflow-purpose">
              {kind === "management" && data && !viewingAssignments
                ? "Investigate how much electricity each site uses per tonne of production."
                : task.purpose}
            </p>
          </div>
          {(installed || viewingAssignments) && (
            <div className="workflow-workspace__actions workflow-header-actions">
              {canOpenAsk && !viewingAssignments && (
                <button
                  type="button"
                  className="workflow-workspace__button"
                  onClick={() =>
                    onOpenAsk(
                      {
                        subscription_id: selectedSubscriptionId!,
                        snapshot_id: snapshotId,
                      },
                      kind === "management"
                        ? "Electricity investigation"
                        : title,
                    )
                  }
                >
                  <ProductIcon name="chat" size={16} /> {task.ask}
                </button>
              )}
              <button
                type="button"
                className="workflow-workspace__button workflow-refresh"
                aria-label="Refresh"
                title="Refresh"
                disabled={
                  overview.isFetching ||
                  selected.isFetching ||
                  supportingReads > 0
                }
                onClick={refreshPage}
              >
                <ProductIcon name="refresh" size={17} />
              </button>
            </div>
          )}
        </header>
        {overview.isPending && (
          <p role="status" className="workflow-workspace__subtle">
            Loading {title.toLowerCase()}…
          </p>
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
        {data &&
          !viewingAssignments &&
          options.length > 1 &&
          onSelectSubscription && (
            <label className="workflow-workspace__picker">
              Monitored workflow
              <select
                value={selectedSubscriptionId ?? ""}
                onChange={(event) => onSelectSubscription(event.target.value)}
              >
                <option value="" disabled>
                  Choose a workflow
                </option>
                {options.map((item) => (
                  <option
                    key={item.subscription_id}
                    value={item.subscription_id}
                  >
                    {item.subscription_id} · {subscriptionStatus[item.status]}
                  </option>
                ))}
              </select>
            </label>
          )}
        {(installed || hasAssignments) && (
          <nav className="workflow-workspace__tabs" aria-label="Workflow views">
            {nav("overview", hasAssignments ? "Assignments" : "Follow-ups")}
            {(installed || canChooseElectricity) &&
              nav("records", task.records)}
            {installed &&
              nav(
                "activity",
                hasAssignments ? "Electricity history" : "History",
              )}
            {installed &&
              nav(
                "settings",
                hasAssignments ? "Electricity settings" : "Settings",
              )}
          </nav>
        )}
        {data &&
          !viewingAssignments &&
          installed &&
          (data.stale ||
            data.coverage !== "current" ||
            data.monitor?.state === "degraded" ||
            data.monitor?.state === "paused" ||
            data.monitor?.state === "disabled" ||
            data.subscriptions.find(
              (sub) => sub.subscription_id === selectedSubscriptionId,
            )?.status === "ended") && (
            <p
              className="workflow-workspace__notice workflow-workspace__notice--caution"
              role="status"
            >
              {data.stale
                ? "These records have changed. Refresh to see the latest figures."
                : data.coverage !== "current" ||
                    data.monitor?.state === "degraded"
                  ? "Some source records are unavailable. Figures may be incomplete."
                  : "Monitoring has stopped. Existing follow-ups are listed below."}
            </p>
          )}
        {viewingAssignments ? (
          <ManagementDelegation
            actorId={assignmentOwner}
            onStartWork={props.onStartWork}
            onOpenWork={onOpenWork}
            onOpenConversation={props.onOpenConversation}
            relatedWork={(id) => {
              const linked = data?.cases.find((item) =>
                item.work_links.some((ref) => ref.work_id === id),
              );
              return linked
                ? {
                    label: "Open electricity investigation",
                    open: () => openCase(linked.case_id),
                  }
                : undefined;
            }}
          />
        ) : (
          setup
        )}
        {data?.status === "unavailable" && !hasAssignments && (
          <p role="status" className="workflow-workspace__notice">
            This workflow is unavailable.
          </p>
        )}
        {data?.status === "available" &&
          !installed &&
          (!hasAssignments || tab !== "overview") && (
            <p className="workflow-workspace__notice">
              {options.length > 1
                ? "Choose a monitored workflow to see its records."
                : "No monitored records are available for this account."}
            </p>
          )}
        {data && selectedSubscriptionId && installed && (
          <>
            {tab === "overview" && !hasAssignments && (
              <>
                {financeOrders.length > 0 && (
                  <section
                    className="linked-dealer-orders"
                    aria-labelledby="workflow-finance-orders"
                  >
                    <h2 id="workflow-finance-orders">
                      Orders in Finance review
                    </h2>
                    <ul>
                      {(showAllFinanceOrders
                        ? financeOrders
                        : financeOrders.slice(0, 3)
                      ).map((journey) => (
                        <li key={dealerOrderKey(journey)}>
                          <LinkedDealerOrder
                            journey={journey}
                            showOriginalInvoice
                            onNavigate={props.onNavigateLinkedRecord}
                          />
                        </li>
                      ))}
                    </ul>
                    {financeOrders.length > 3 && (
                      <button
                        type="button"
                        className="workflow-workspace__button"
                        aria-expanded={showAllFinanceOrders}
                        onClick={() => setShowAllFinanceOrders((show) => !show)}
                      >
                        {showAllFinanceOrders
                          ? "Show fewer orders"
                          : "Show all orders in Finance review"}
                      </button>
                    )}
                  </section>
                )}
                {props.onOpenFollowUp && !caseId && (
                  <WorkflowFollowUpRequests
                    identity={identity}
                    workflow={kind}
                    onOpenFollowUp={props.onOpenFollowUp}
                  />
                )}
                {queueList}
              </>
            )}
            {tab === "records" && (
              <div className="workflow-records">
                {hasAssignments && queueList}
                <DomainOverview
                  key={snapshotId ?? "empty"}
                  data={data}
                  onSelectCase={openCase}
                />
                {data.analytics && (
                  <details className="workflow-disclosure">
                    <summary>ERP reports</summary>
                    <WorkflowAnalyticsPane
                      key={selectedSubscriptionId}
                      analytics={data.analytics}
                      kind={kind}
                      identity={identity}
                      subscriptionId={selectedSubscriptionId}
                      onOpenEvidence={onOpenEvidence}
                    />
                  </details>
                )}
              </div>
            )}
            {tab === "settings" && (
              <div className="workflow-records">
                <h2>Sources and monitoring</h2>
                <SnapshotCoverage data={data} onOpenEvidence={onOpenEvidence} />
                {data.monitor && (
                  <WorkflowMonitorSettings
                    identity={identity}
                    subscriptionId={selectedSubscriptionId}
                    onChanged={refresh}
                    reportingTimezone={data.reporting_timezone ?? undefined}
                  />
                )}
              </div>
            )}
            {tab === "activity" && (
              <section
                aria-label="Workflow history"
                className="workflow-records"
              >
                <h2>Follow-up history</h2>
                {queue.some(
                  (item) => item.reports.length || item.status === "verified",
                ) ? (
                  <ul className="workflow-workspace__list">
                    {queue
                      .filter(
                        (item) =>
                          item.reports.length || item.status === "verified",
                      )
                      .map((item) => (
                        <li key={item.case_id}>
                          <button
                            type="button"
                            className="workflow-workspace__button"
                            onClick={() => openCase(item.case_id)}
                          >
                            {item.key.join(" · ")}
                          </button>
                          {item.status === "verified" && <p>Verified</p>}
                          {item.reports.map((report, index) => (
                            <p key={index}>
                              {report.text}{" "}
                              <small>
                                — {report.recipient},{" "}
                                <Timestamp
                                  value={report.received_at}
                                  timezone={data.reporting_timezone}
                                />
                              </small>
                            </p>
                          ))}
                        </li>
                      ))}
                  </ul>
                ) : (
                  <p className="workflow-workspace__empty">
                    No replies or verified follow-ups on this page.
                  </p>
                )}
                {pagination}
                {data.monitor && (
                  <details className="workflow-disclosure">
                    <summary>Monitoring history</summary>
                    <WorkflowMonitorActivity
                      identity={identity}
                      subscriptionId={selectedSubscriptionId}
                      reportingTimezone={data.reporting_timezone ?? undefined}
                    />
                  </details>
                )}
              </section>
            )}
          </>
        )}
      </div>
      {caseId &&
        (entry && caseData && caseSubscriptionId ? (
          <CaseInspector
            key={caseSubscriptionId + entry.case_id}
            identity={identity}
            data={caseData}
            entry={entry}
            canRequestFollowUp={props.canRequestFollowUp}
            onOpenFollowUp={props.onOpenFollowUp}
            retainedRecord={retainedRecord}
            dealerOrderJourneys={props.dealerOrderJourneys}
            onNavigateLinkedRecord={props.onNavigateLinkedRecord}
            onClose={closeCase}
            onRefresh={() => {
              refresh();
              if (kind === "collections") {
                void queryClient.invalidateQueries({
                  queryKey: ["workspace-attention", identity],
                  type: "active",
                });
              }
            }}
            refreshing={
              (!pinnedCase && overview.isFetching) || selected.isFetching
            }
            onOpenAsk={onOpenAsk}
            onOpenWork={onOpenWork}
            onStartWork={props.onStartWork}
            onOpenEvidence={onOpenEvidence}
            onReviewed={refresh}
          />
        ) : (
          <section
            className="workflow-workspace__notice"
            aria-labelledby="workflow-case-state"
          >
            <h1 id="workflow-case-state">{title}</h1>
            <p role="status">
              {unavailableCase
                ? "This case is unavailable."
                : loadingCase
                  ? "Loading case…"
                  : changedCase || (selected.isSuccess && !versionsAgree)
                    ? "The records changed while opening this case. Refresh to see the current version."
                    : "This case could not be loaded."}
            </p>
            <div className="workflow-workspace__actions">
              <button
                type="button"
                className="workflow-workspace__button"
                onClick={closeCase}
              >
                Back to {title}
              </button>
              {!unavailableCase && (
                <button
                  type="button"
                  className="workflow-workspace__button"
                  onClick={() => void refreshCase()}
                >
                  Refresh case
                </button>
              )}
            </div>
          </section>
        ))}
    </article>
  );
}
