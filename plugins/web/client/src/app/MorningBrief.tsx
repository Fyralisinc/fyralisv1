import { useId, useState, type ReactNode } from "react";
import { useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError } from "../api/client";
import {
  readWorkflowWorkspace,
  workflowWorkspaceKind,
  type StaffWorkspace,
  type WorkflowWorkspaceKind,
} from "../api/workflowWorkspace";
import {
  setWorkspaceSourceParams,
  workspaceHref,
  workspaceWorkflowTitle,
  type WorkspaceLocation,
} from "../state/ui";
import { useWorkspaceAttention, type SentFollowUp } from "./ShauryaInbox";
import { useSharedRecordFollowUps } from "./SharedRecordFollowUps";
import type { useShauryaIndex } from "./ShauryaNavigation";
import type { SourceContext } from "./SourceReading";
import { FollowUpDate } from "./RecordFollowUpDetail";
import { dealerOrderKey, LinkedDealerOrder } from "./LinkedDealerOrder";
import { ProductIcon } from "./ProductIcon";
import {
  buildMorningBrief,
  formatAmount,
  type MorningBriefSignal,
} from "./morningBriefFacts";
import "../design/morning-brief.css";

type Props = {
  identity: string;
  actorId?: string;
  reportingTimezone?: string;
  index: ReturnType<typeof useShauryaIndex>;
  onNavigate: (location: WorkspaceLocation) => void;
  onOpenDecision: (id: string) => void;
  onOpenSource: (id: string, context?: SourceContext) => void;
};
type Index = NonNullable<Props["index"]["data"]>;
type Installation = {
  kind: WorkflowWorkspaceKind;
  id: string | null;
  label: string;
};

const featuredMetrics = [
  ["tracked-overdue-balance"],
  ["tracked-fulfilled-orders", "tracked-reconciled-movements"],
  [
    "tracked-declining-dealers",
    "yard-variance-checks",
    "electricity-investigations",
  ],
];

function installations(index: Index | undefined): Installation[] {
  return (index?.workflows ?? []).flatMap<Installation>((entry) => {
    if (entry.status !== "available") return [];
    const label = workspaceWorkflowTitle(entry.kind, false);
    const ids = [
      ...new Set(
        entry.subscriptions?.map(({ subscription_id }) => subscription_id),
      ),
    ];
    return ids.length
      ? ids.map((id, position) => ({
          kind: entry.kind,
          id,
          label: ids.length > 1 ? `${label} · ${position + 1}` : label,
        }))
      : [{ kind: entry.kind, id: null, label }];
  });
}

function workspaceKey(identity: string, { kind, id }: Installation) {
  return ["workflow-workspace", identity, kind, id, 0] as const;
}

// Each native overview computes the installation's whole domain, even when its cases are paged.
function createWorkspaceQueue() {
  const waiting: (() => void)[] = [];
  let active = 0;
  return async ({ kind, id }: Installation, signal: AbortSignal) => {
    signal.throwIfAborted();
    await new Promise<void>((resolve, reject) => {
      const start = () => {
        signal.removeEventListener("abort", abort);
        active += 1;
        resolve();
      };
      const abort = () => {
        const index = waiting.indexOf(start);
        if (index !== -1) waiting.splice(index, 1);
        reject(signal.reason);
      };
      if (active < 3) start();
      else {
        waiting.push(start);
        signal.addEventListener("abort", abort, { once: true });
      }
    });
    try {
      signal.throwIfAborted();
      return await readWorkflowWorkspace(kind, { subscriptionId: id, signal });
    } finally {
      active -= 1;
      waiting.shift()?.();
    }
  };
}

function denied(error: unknown) {
  return error instanceof ApiError && [401, 403, 404].includes(error.status);
}

function stamp(value: string, timeZone?: string) {
  const dateOnly = /^\d{4}-\d{2}-\d{2}$/.test(value);
  const date = new Date(value);
  if (!Number.isFinite(date.valueOf())) return value;
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
    timeZone: dateOnly ? "UTC" : timeZone,
    ...(dateOnly
      ? {}
      : { hour: "numeric", minute: "2-digit", timeZoneName: "short" }),
  }).format(date);
}

function BriefAnchor({
  href,
  onOpen,
  children,
  label,
}: {
  href: string;
  onOpen: () => void;
  children: ReactNode;
  label?: string;
}) {
  return (
    <a
      className="morning-brief-link"
      href={href}
      aria-label={label}
      onClick={(event) => {
        if (
          event.button !== 0 ||
          event.metaKey ||
          event.ctrlKey ||
          event.shiftKey ||
          event.altKey
        )
          return;
        event.preventDefault();
        onOpen();
      }}
    >
      {children}
      <ProductIcon name="forward" size={16} />
    </a>
  );
}

function BriefLink({
  location,
  onNavigate,
  children,
  label,
}: {
  location: WorkspaceLocation;
  onNavigate: Props["onNavigate"];
  children: ReactNode;
  label?: string;
}) {
  return (
    <BriefAnchor
      href={workspaceHref(location)}
      onOpen={() => onNavigate(location)}
      label={label}
    >
      {children}
    </BriefAnchor>
  );
}

function unacceptedOverdue(item: SentFollowUp) {
  return item.state === "follow_up_requested"
    ? (item.follow_up?.days_overdue ?? 0)
    : 0;
}

function FollowUpFinance({
  finance,
  title,
  onOpenSource,
}: {
  finance: NonNullable<NonNullable<SentFollowUp["follow_up"]>["finance"]>;
  title: string;
  onOpenSource: Props["onOpenSource"];
}) {
  const { bank_source: original, currency } = finance;
  const scope = {
    kind: "collections",
    subscriptionId: original.subscription_id,
    snapshotId: original.snapshot_id,
    caseId: original.case_id,
  };
  const path = setWorkspaceSourceParams(
    new URL(workspaceHref({ section: "brief" })),
    original.evidence_id,
    scope,
  );
  const net = finance.net_posted_since_request;
  let delta = "Change since the request unavailable";
  if (net !== null) {
    if (!/[1-9]/.test(net))
      delta = "No net change in postings since the request";
    else {
      delta = net.startsWith("-")
        ? `${formatAmount(net.slice(1), currency)} net reduction in postings since the request`
        : `${formatAmount(net, currency)} net posted since the request`;
    }
  }
  const overdue = /[1-9]/.test(finance.overdue_balance)
    ? `${formatAmount(finance.overdue_balance, currency)} still overdue`
    : "No balance overdue";
  return (
    <div className="morning-brief-follow-up-facts">
      <p className="morning-brief-meta">Verified Finance records</p>
      <p>
        {delta} · {overdue}
      </p>
      {finance.remaining_promise != null && (
        <p>
          {formatAmount(finance.remaining_promise, currency)} remaining on the
          reviewed promise
        </p>
      )}
      <BriefAnchor
        href={path.href}
        label={`Open matched bank evidence for ${title}`}
        onOpen={() =>
          onOpenSource(original.evidence_id, { workflowEvidence: scope })
        }
      >
        Open matched bank evidence
      </BriefAnchor>
    </div>
  );
}

function FollowUpRow({
  item,
  onNavigate,
  onOpenSource,
}: {
  item: SentFollowUp;
  onNavigate: Props["onNavigate"];
  onOpenSource: Props["onOpenSource"];
}) {
  const { target, follow_up: followUp } = item;
  const awaiting = item.state === "follow_up_requested";
  const overdue = unacceptedOverdue(item);
  const acceptedLate =
    followUp?.accepted_local_date &&
    followUp.accepted_local_date > target.due_date;
  const note =
    followUp?.latest_update?.id === target.latest_update_id
      ? followUp?.latest_update
      : undefined;

  return (
    <li>
      <BriefLink
        location={{ section: "alerts", followUpId: target.follow_up_id }}
        onNavigate={onNavigate}
      >
        {item.title}
      </BriefLink>
      {followUp ? (
        <p>{followUp.owner_label}</p>
      ) : (
        item.detail && <p>{item.detail}</p>
      )}
      <p className="morning-brief-meta">
        Due <FollowUpDate value={target.due_date} />
        {overdue > 0 && (
          <>
            {" · "}
            <strong className="morning-brief-overdue">
              {overdue} {overdue === 1 ? "day" : "days"} overdue
            </strong>
          </>
        )}
        {followUp && (
          <>
            {" · "}
            {awaiting
              ? "Awaiting acceptance"
              : acceptedLate
                ? "Accepted late"
                : "Accepted"}
            {acceptedLate && followUp.accepted_at && (
              <>
                {" "}
                <time dateTime={followUp.accepted_at}>
                  {stamp(followUp.accepted_at, followUp.reporting_timezone)}
                </time>
              </>
            )}
          </>
        )}
        {followUp?.dispatch_reconciled && (
          <> · Reconciled from signed records</>
        )}
      </p>
      {target.workflow === "collections" && followUp?.finance && (
        <FollowUpFinance
          finance={followUp.finance}
          title={item.title}
          onOpenSource={onOpenSource}
        />
      )}
      {note && (
        <div className="morning-brief-follow-up-report">
          <p className="morning-brief-meta">
            Staff report · {note.author_label} ·{" "}
            <time dateTime={note.posted_at}>
              {stamp(note.posted_at, followUp?.reporting_timezone)}
            </time>
          </p>
          <p>{note.text}</p>
        </div>
      )}
    </li>
  );
}

function exactLocation(
  workspace: StaffWorkspace,
  item: MorningBriefSignal,
): WorkspaceLocation {
  return {
    section: "workflow",
    workflow: workspace.kind,
    subscriptionId: item.subscriptionId,
    caseId: item.caseId,
  };
}

function WorkflowReply({
  identity,
  kind,
  subscriptionId,
  caseId,
  reportingTimezone,
  onOpenSource,
}: {
  identity: string;
  kind: WorkflowWorkspaceKind;
  subscriptionId: string;
  caseId: string;
  reportingTimezone?: string;
  onOpenSource: Props["onOpenSource"];
}) {
  const query = useQuery({
    queryKey: ["workflow-brief-reply", identity, kind, subscriptionId, caseId],
    queryFn: ({ signal }) =>
      readWorkflowWorkspace(kind, {
        subscriptionId,
        caseId,
        signal,
      }),
    refetchOnMount: "always",
    gcTime: 0,
    retry: false,
  });
  const detail =
    query.isSuccess && query.isFetchedAfterMount && !query.isFetching
      ? query.data
      : null;
  const reply =
    detail?.latest_inquiry_reply ??
    detail?.selected_case?.understanding?.latest_inquiry_reply;
  if (!reply) return null;
  const remainingPromise =
    kind === "collections"
      ? detail?.selected_record?.cells.find(
          ({ id, unit }) => id === "remaining_promise" && unit === "NPR",
        )?.value
      : null;
  return (
    <div>
      {remainingPromise != null && (
        <p>
          {formatAmount(remainingPromise, "NPR")} remaining on the reviewed
          promise
        </p>
      )}
      <p>
        <strong>
          {reply.author ? `Reported by ${reply.author}` : "Signed staff reply"}
        </strong>
        {" · "}
        <time dateTime={reply.reported_at}>
          {stamp(reply.reported_at, reportingTimezone)}
        </time>
      </p>
      <p>{reply.text}</p>
      <button
        type="button"
        className="morning-brief-button"
        data-question-id={reply.question_id}
        onClick={() =>
          onOpenSource(reply.evidence_id, { title: "Signed staff reply" })
        }
      >
        Open original reply
      </button>
    </div>
  );
}

function SignalList({
  identity,
  items,
  bySubscription,
  onNavigate,
  onOpenSource,
  dealerOrderCases,
  compact = false,
}: {
  identity: string;
  items: MorningBriefSignal[];
  bySubscription: Map<string, StaffWorkspace>;
  onNavigate: Props["onNavigate"];
  onOpenSource: Props["onOpenSource"];
  dealerOrderCases: ReadonlySet<string>;
  compact?: boolean;
}) {
  return (
    <ul className="morning-brief-signals">
      {items.map((item) => {
        const workspace = bySubscription.get(item.subscriptionId);
        if (!workspace) return null;
        const location = exactLocation(workspace, item);
        const zone = workspace.reporting_timezone;
        return (
          <li key={item.key}>
            <div className="morning-brief-record-head">
              <h3>{item.title}</h3>
              <BriefLink
                location={location}
                label={`Open case: ${item.title}`}
                onNavigate={onNavigate}
              >
                Open case
              </BriefLink>
            </div>
            <p className="morning-brief-headline">{item.headline}</p>
            {item.comparison && <p>{item.comparison}</p>}
            {(workspace.kind === "dispatch" ||
              (workspace.kind === "collections" &&
                !dealerOrderCases.has(item.key))) && (
              <WorkflowReply
                identity={identity}
                kind={workspace.kind}
                subscriptionId={item.subscriptionId}
                caseId={item.caseId}
                reportingTimezone={zone}
                onOpenSource={onOpenSource}
              />
            )}
            {!compact && item.importance && <p>{item.importance}</p>}
            {(item.owner || item.nextStep || (!compact && item.dueAt)) && (
              <p className="morning-brief-next">
                {item.owner && (
                  <>
                    <strong>{item.owner}</strong>
                    {(item.nextStep || (!compact && item.dueAt)) && " · "}
                  </>
                )}
                {item.nextStep && (
                  <>
                    {compact ? "Suggested: " : "Suggested follow-up — "}
                    {item.nextStep}
                    {!compact && item.dueAt && " · "}
                  </>
                )}
                {!compact && item.dueAt && (
                  <>
                    Follow-up due{" "}
                    <time dateTime={item.dueAt}>{stamp(item.dueAt, zone)}</time>
                  </>
                )}
              </p>
            )}
            {(!compact || item.cutoff) && (
              <p className="morning-brief-meta">
                {!compact && item.workflowTitle}
                {item.cutoff && (
                  <>
                    {!compact && " · "}Cutoff{" "}
                    {/^\d{4}-\d{2}-\d{2}(?:T|$)/.test(item.cutoff) ? (
                      <time dateTime={item.cutoff}>
                        {stamp(item.cutoff, zone)}
                      </time>
                    ) : (
                      item.cutoff
                    )}
                  </>
                )}
                {!compact && item.asOf && (
                  <>
                    {" "}
                    · Read{" "}
                    <time dateTime={item.asOf}>{stamp(item.asOf, zone)}</time>
                  </>
                )}
              </p>
            )}
          </li>
        );
      })}
    </ul>
  );
}

export function MorningBrief({
  identity,
  actorId,
  reportingTimezone,
  index,
  onNavigate,
  onOpenDecision,
  onOpenSource,
}: Props) {
  const heading = useId();
  const client = useQueryClient();
  const attention = useWorkspaceAttention(identity);
  const shared = useSharedRecordFollowUps(identity);
  const [readWorkspace] = useState(createWorkspaceQueue);
  const [refreshing, setRefreshing] = useState(false);
  const sharedFollowUps =
    shared.isSuccess &&
    shared.isFetchedAfterMount &&
    !(refreshing && shared.isFetching)
      ? shared.data
      : [];
  const sharedFollowUp = sharedFollowUps[0];
  const indexData = index.isSuccess ? index.data : undefined;
  const targets = installations(indexData);
  const queries = useQueries({
    queries: targets.map((target) => ({
      queryKey: workspaceKey(identity, target),
      queryFn: ({ signal }: { signal: AbortSignal }) =>
        readWorkspace(target, signal),
      retry: false,
      // A reinstated installation can still have a cached page from before access changed.
      refetchOnMount: "always" as const,
    })),
  });
  const reads = targets.map((target, position) => {
    const query = queries[position];
    const checking =
      refreshing ||
      query.isPending ||
      (query.isFetching && !query.isFetchedAfterMount);
    const data =
      !checking &&
      query.isSuccess &&
      query.data.status === "available" &&
      query.data.subscription_id
        ? query.data
        : undefined;
    return { target, query, checking, data };
  });
  const readable = reads.flatMap(({ data }) => (data ? [data] : []));
  const bySubscription = new Map(
    readable.flatMap((data) =>
      data.subscription_id ? [[data.subscription_id, data] as const] : [],
    ),
  );
  const facts = buildMorningBrief(readable);
  const snapshotTimes = new Map(
    readable.flatMap((data) => {
      if (data.stale || data.coverage === "stale") return [];
      const value = data.as_of ?? data.domain?.metrics[0]?.as_of;
      return value
        ? [[stamp(value, data.reporting_timezone), value] as const]
        : [];
    }),
  );
  const latestSnapshot = [...snapshotTimes].sort(
    (a, b) => Date.parse(b[1]) - Date.parse(a[1]),
  )[0];
  const visibilityGap = facts.visibilityGap;
  const gapWorkspace =
    visibilityGap && bySubscription.get(visibilityGap.subscriptionId);
  const coverageBySubscription = new Map(
    facts.coverage.map((scope) => [scope.subscriptionId, scope]),
  );
  const metrics = reads.flatMap(({ data, target }) => {
    if (!data?.subscription_id) return [];
    const subscriptionId = data.subscription_id;
    return (coverageBySubscription.get(subscriptionId)?.snapshot ?? []).map(
      (metric) => ({
        ...metric,
        partial: metric.partial || data.coverage !== "current",
        subscriptionId,
        scopeLabel: target.label,
        timeZone: data.reporting_timezone,
      }),
    );
  });
  const featured = featuredMetrics.flatMap((keys) => {
    const match = keys
      .map(
        (key) =>
          metrics.find((metric) => metric.key === key && !metric.partial) ??
          metrics.find((metric) => metric.key === key),
      )
      .find(Boolean);
    return match ? [match] : [];
  });
  const selectedCash = featured.find(
    ({ key }) => key === "tracked-overdue-balance",
  );
  const largestReviewedInvoice = facts.cashHighlights.find(
    ({ subscriptionId }) => subscriptionId === selectedCash?.subscriptionId,
  )?.largestOutsideAgenda;
  const largestReviewedWorkspace =
    largestReviewedInvoice &&
    bySubscription.get(largestReviewedInvoice.subscriptionId);
  const largestReviewedRecord = largestReviewedWorkspace?.domain?.records.find(
    ({ id }) => id === largestReviewedInvoice?.caseId,
  );
  const largestHasNoActiveFollowUp =
    largestReviewedRecord &&
    largestReviewedWorkspace &&
    !largestReviewedWorkspace.active_case_ids.includes(
      largestReviewedRecord.native_case_id ?? largestReviewedRecord.id,
    );
  const otherFollowUps = facts.followUps.filter(
    ({ key }) =>
      key !== largestReviewedInvoice?.key && key !== visibilityGap?.key,
  );
  const representedCases = new Map<string, Set<string>>();
  for (const item of [...facts.agenda, ...facts.followUps, ...facts.outcomes]) {
    const set = representedCases.get(item.subscriptionId) ?? new Set<string>();
    set.add(item.caseId);
    representedCases.set(item.subscriptionId, set);
  }
  const checkingAttention =
    refreshing ||
    attention.isPending ||
    (attention.isFetching &&
      (!attention.isFetchedAfterMount || attention.isError));
  const addressedItems =
    !checkingAttention && attention.isSuccess ? attention.data.items : [];
  const linkedOrders =
    !checkingAttention && attention.isSuccess && attention.isFetchedAfterMount
      ? (attention.data.dealer_order_journeys ?? [])
      : [];
  const [showAllLinkedOrders, setShowAllLinkedOrders] = useState(false);
  const briefOrders = linkedOrders.slice(0, 3);
  const dealerOrderCases = new Set(
    briefOrders.flatMap(({ origin_invoice_record: record }) =>
      record ? [`${record.subscription_id}/${record.case_id}`] : [],
    ),
  );
  const decisions = addressedItems.flatMap((item) =>
    item.target.kind === "decision" && item.state === "unresolved"
      ? [{ ...item, decisionId: item.target.decision_id }]
      : [],
  );
  const sentFollowUps = addressedItems
    .flatMap<SentFollowUp>((item) =>
      item.target.kind === "record_follow_up" &&
      item.target.direction === "sent"
        ? [{ ...item, target: item.target }]
        : [],
    )
    .sort((a, b) => unacceptedOverdue(b) - unacceptedOverdue(a));
  const personalRequests = addressedItems.filter(
    ({ state, target }) =>
      state === "unresolved" &&
      (target.kind === "staff_question" || target.kind === "work"),
  ).length;
  const unconfigured = indexData
    ? workflowWorkspaceKind.options.flatMap((kind) => {
        const entry = indexData.workflows.find(
          (workflow) => workflow.kind === kind,
        );
        return entry?.status === "available"
          ? []
          : [{ kind, setup: entry?.status === "setup_required" }];
      })
    : [];
  const checkingAgenda =
    refreshing || index.isPending || reads.some(({ checking }) => checking);
  const incomplete =
    !indexData ||
    unconfigured.length > 0 ||
    reads.some(
      ({ data }) =>
        !data ||
        data.stale ||
        data.coverage !== "current" ||
        !data.domain ||
        data.domain.excluded_count > 0 ||
        data.next_offset !== null,
    );

  async function refresh() {
    setRefreshing(true);
    try {
      const [updated] = await Promise.all([
        index.refetch(),
        attention.refetch(),
        shared.refetch(),
      ]);
      if (!updated.isSuccess) return;
      const authorized = new Set(
        installations(updated.data).map((target) =>
          JSON.stringify(workspaceKey(identity, target)),
        ),
      );
      await Promise.all(
        targets.map(async (target) => {
          const queryKey = workspaceKey(identity, target);
          if (!authorized.has(JSON.stringify(queryKey))) return;
          const filters = { queryKey, exact: true, type: "active" as const };
          await client.cancelQueries(filters);
          await client.invalidateQueries(filters);
        }),
      );
      await client.invalidateQueries({
        queryKey: ["workflow-brief-reply", identity],
        type: "active",
      });
    } finally {
      setRefreshing(false);
    }
  }

  return (
    <section className="morning-brief" aria-labelledby={heading}>
      <header className="morning-brief-header">
        <div>
          <p className="morning-brief-context">Today</p>
          <h1 id={heading}>Morning brief</h1>
          {latestSnapshot ? (
            <p>
              {snapshotTimes.size === 1
                ? "Workflow snapshots read"
                : "Latest workflow snapshot read"}{" "}
              <time dateTime={latestSnapshot[1]}>{latestSnapshot[0]}</time>
            </p>
          ) : (
            <p>Commercial and operating records available to this account.</p>
          )}
        </div>
        <div className="morning-brief-header-actions">
          {checkingAttention ? (
            <p className="morning-brief-follow-up-status" role="status">
              Checking follow-ups you requested…
            </p>
          ) : attention.isError ? (
            <BriefAnchor
              href={`#${heading}-decisions`}
              onOpen={() =>
                document.getElementById(`${heading}-decisions`)?.focus()
              }
            >
              Follow-ups unavailable
            </BriefAnchor>
          ) : sentFollowUps.length > 0 ? (
            <BriefAnchor
              href={`#${heading}-sent`}
              onOpen={() => document.getElementById(`${heading}-sent`)?.focus()}
            >
              Follow-ups you requested
            </BriefAnchor>
          ) : null}
          {(decisions.length > 0 || personalRequests > 0) && (
            <a
              className="morning-brief-link morning-brief-jump"
              href={`#${heading}-decisions`}
              onClick={(event) => {
                if (
                  event.button !== 0 ||
                  event.metaKey ||
                  event.ctrlKey ||
                  event.shiftKey ||
                  event.altKey
                )
                  return;
                event.preventDefault();
                document.getElementById(`${heading}-decisions`)?.focus();
              }}
            >
              {decisions.length > 0 ? "Decisions" : "Your requests"}
              <ProductIcon name="forward" size={16} />
            </a>
          )}
          {visibilityGap && (
            <a
              className="morning-brief-link morning-brief-jump"
              href={`#${heading}-limits`}
              onClick={(event) => {
                if (
                  event.button !== 0 ||
                  event.metaKey ||
                  event.ctrlKey ||
                  event.shiftKey ||
                  event.altKey
                )
                  return;
                event.preventDefault();
                document.getElementById(`${heading}-limits`)?.focus();
              }}
            >
              Missing evidence
              <ProductIcon name="forward" size={16} />
            </a>
          )}
          <button
            type="button"
            className="morning-brief-button"
            disabled={refreshing}
            onClick={() => void refresh()}
          >
            <ProductIcon name="refresh" size={16} />
            {refreshing ? "Refreshing brief…" : "Refresh brief"}
          </button>
        </div>
      </header>

      {sharedFollowUp && (
        <section
          className="morning-brief-shared"
          aria-labelledby={`${heading}-shared`}
        >
          <div>
            <h2 id={`${heading}-shared`}>Follow-ups shared with you</h2>
            <BriefLink
              location={{
                section: "alerts",
                sharedFollowUpId: sharedFollowUp.id,
              }}
              onNavigate={onNavigate}
            >
              {sharedFollowUp.record_label}
            </BriefLink>
            <p className="morning-brief-meta">
              {sharedFollowUp.owner_label} ·{" "}
              {sharedFollowUp.accepted_at ? (
                <>
                  Accepted{" "}
                  <time dateTime={sharedFollowUp.accepted_at}>
                    {stamp(sharedFollowUp.accepted_at, reportingTimezone)}
                  </time>
                </>
              ) : (
                "Awaiting acceptance"
              )}
            </p>
          </div>
          {sharedFollowUps.length > 1 && (
            <BriefLink location={{ section: "alerts" }} onNavigate={onNavigate}>
              See all shared follow-ups
            </BriefLink>
          )}
        </section>
      )}

      <div
        className={`morning-brief-personal${!decisions.length && !checkingAttention && !attention.isError && !personalRequests ? " has-no-decisions" : ""}`}
        aria-label="Your decisions and follow-ups"
      >
        <section aria-labelledby={`${heading}-decisions`}>
          <h2 tabIndex={-1} id={`${heading}-decisions`}>
            Decisions for you
          </h2>
          {checkingAttention ? (
            <p role="status">Checking your decision inbox…</p>
          ) : attention.isError ? (
            <>
              <p role="alert">
                {denied(attention.error)
                  ? "Decision inbox access is unavailable."
                  : "Your decision inbox could not be read."}
              </p>
              <button
                type="button"
                className="morning-brief-button"
                disabled={attention.isFetching}
                onClick={() => void attention.refetch()}
              >
                Retry decision inbox
              </button>
            </>
          ) : decisions.length ? (
            <ul className="morning-brief-decisions">
              {decisions.map(
                ({ item_id, title, detail, due_at, decisionId }) => (
                  <li key={item_id}>
                    <button
                      type="button"
                      onClick={() => onOpenDecision(decisionId)}
                    >
                      {title}
                      <ProductIcon name="forward" size={16} />
                    </button>
                    {detail && <p>{detail}</p>}
                    {due_at && (
                      <p className="morning-brief-meta">
                        Due <time dateTime={due_at}>{stamp(due_at)}</time>
                      </p>
                    )}
                  </li>
                ),
              )}
            </ul>
          ) : (
            <p>
              {actorId
                ? "No decisions are waiting for you."
                : "Personal decisions are unavailable for this session."}
            </p>
          )}
          {personalRequests > 0 && (
            <>
              <p>
                {personalRequests === 1
                  ? "You have another request to review."
                  : `You have ${personalRequests} other requests to review.`}
              </p>
              <BriefLink
                location={{ section: "alerts" }}
                onNavigate={onNavigate}
              >
                Open Needs my attention
              </BriefLink>
            </>
          )}
        </section>
        {sentFollowUps.length > 0 && (
          <section aria-labelledby={`${heading}-sent`}>
            <h2 tabIndex={-1} id={`${heading}-sent`}>
              Follow-ups you requested
            </h2>
            <ul className="morning-brief-decisions">
              {sentFollowUps.slice(0, 3).map((item) => (
                <FollowUpRow
                  key={item.item_id}
                  item={item}
                  onNavigate={onNavigate}
                  onOpenSource={onOpenSource}
                />
              ))}
            </ul>
            {sentFollowUps.length > 3 && (
              <BriefLink
                location={{ section: "alerts" }}
                onNavigate={onNavigate}
              >
                See all follow-ups
              </BriefLink>
            )}
          </section>
        )}
      </div>

      <div className="morning-brief-layout">
        <section
          className="morning-brief-agenda"
          aria-labelledby={`${heading}-agenda`}
        >
          <h2 id={`${heading}-agenda`}>Meeting agenda</h2>
          {facts.agenda.length > 0 && (
            <SignalList
              identity={identity}
              onOpenSource={onOpenSource}
              items={facts.agenda}
              bySubscription={bySubscription}
              onNavigate={onNavigate}
              dealerOrderCases={dealerOrderCases}
              compact
            />
          )}
          {checkingAgenda ? (
            <p role="status">Reading authorized workflow records…</p>
          ) : index.isError ? (
            <p role="alert">
              {denied(index.error)
                ? "Workflow access is unavailable."
                : "The workflow list could not be read."}
            </p>
          ) : facts.agenda.length === 0 ? (
            <p>
              {incomplete
                ? "No meeting items could be confirmed from the available records."
                : "The available records show no meeting items."}
            </p>
          ) : null}
          {facts.agenda.length > 0 && (
            <details className="morning-brief-disclosure morning-brief-agenda-context">
              <summary>Agenda context</summary>
              <dl>
                {facts.agenda.map((item) => {
                  const zone = bySubscription.get(
                    item.subscriptionId,
                  )?.reporting_timezone;
                  return (
                    <div key={item.key}>
                      <dt>{item.title}</dt>
                      <dd>{item.importance}</dd>
                      <dd className="morning-brief-meta">
                        {item.workflowTitle}
                        {item.asOf && (
                          <>
                            {" "}
                            · Read{" "}
                            <time dateTime={item.asOf}>
                              {stamp(item.asOf, zone)}
                            </time>
                          </>
                        )}
                        {item.dueAt && (
                          <>
                            {" "}
                            · Follow-up due{" "}
                            <time dateTime={item.dueAt}>
                              {stamp(item.dueAt, zone)}
                            </time>
                          </>
                        )}
                      </dd>
                    </div>
                  );
                })}
              </dl>
            </details>
          )}
          {briefOrders.length > 0 && (
            <section
              className="linked-dealer-orders"
              aria-labelledby={`${heading}-dealer-orders`}
            >
              <h2 id={`${heading}-dealer-orders`}>
                Collections and dealer orders
              </h2>
              <ul>
                {(showAllLinkedOrders ? linkedOrders : briefOrders).map(
                  (journey, index) => {
                    const origin = journey.origin_invoice_record;
                    return (
                      <li key={dealerOrderKey(journey)}>
                        <LinkedDealerOrder
                          journey={journey}
                          showOriginalInvoice
                          onNavigate={onNavigate}
                        />
                        {origin && index < briefOrders.length && (
                          <WorkflowReply
                            identity={identity}
                            kind="collections"
                            subscriptionId={origin.subscription_id}
                            caseId={origin.case_id}
                            reportingTimezone={reportingTimezone}
                            onOpenSource={onOpenSource}
                          />
                        )}
                      </li>
                    );
                  },
                )}
              </ul>
              {linkedOrders.length > briefOrders.length && (
                <button
                  type="button"
                  className="morning-brief-button"
                  aria-expanded={showAllLinkedOrders}
                  onClick={() => setShowAllLinkedOrders((show) => !show)}
                >
                  {showAllLinkedOrders
                    ? "Show fewer linked orders"
                    : "Show all linked orders"}
                </button>
              )}
            </section>
          )}
        </section>

        <aside
          className="morning-brief-side"
          aria-label="Decisions and visibility"
        >
          {featured.length > 0 && (
            <section aria-labelledby={`${heading}-position`}>
              <h2 id={`${heading}-position`}>Reviewed position</h2>
              <dl className="morning-brief-featured">
                {featured.map((metric) => (
                  <div key={metric.key}>
                    <dt>{metric.label}</dt>
                    <dd>
                      <strong>{metric.value}</strong>
                      {metric.partial && " · partial coverage"}
                      <small>
                        {metric.scopeLabel}
                        {stamp(metric.asOf, metric.timeZone) !==
                          latestSnapshot?.[0] && (
                          <>
                            {" "}
                            ·{" "}
                            <time dateTime={metric.asOf}>
                              {stamp(metric.asOf, metric.timeZone)}
                            </time>
                          </>
                        )}
                      </small>
                    </dd>
                    {metric === selectedCash &&
                      largestReviewedInvoice &&
                      largestReviewedWorkspace && (
                        <dd className="morning-brief-largest-invoice">
                          <small>Largest reviewed invoice balance</small>
                          <BriefLink
                            location={exactLocation(
                              largestReviewedWorkspace,
                              largestReviewedInvoice,
                            )}
                            onNavigate={onNavigate}
                            label={`Open largest reviewed balance: ${largestReviewedInvoice.title}. ${largestReviewedInvoice.headline}`}
                          >
                            <span>
                              {largestReviewedInvoice.title}
                              <br />
                              {largestReviewedInvoice.headline}
                            </span>
                          </BriefLink>
                          {!dealerOrderCases.has(
                            largestReviewedInvoice.key,
                          ) && (
                            <WorkflowReply
                              identity={identity}
                              kind="collections"
                              subscriptionId={
                                largestReviewedInvoice.subscriptionId
                              }
                              caseId={largestReviewedInvoice.caseId}
                              reportingTimezone={
                                largestReviewedWorkspace.reporting_timezone
                              }
                              onOpenSource={onOpenSource}
                            />
                          )}
                          {largestHasNoActiveFollowUp && (
                            <small>
                              Outside automatic collections follow-up.
                            </small>
                          )}
                        </dd>
                      )}
                  </div>
                ))}
              </dl>
            </section>
          )}
          <section aria-labelledby={`${heading}-limits`}>
            <h2 id={`${heading}-limits`} tabIndex={-1}>
              Visibility limits
            </h2>
            <p>
              Company-wide margin, cash targets and plant plans are unavailable
              in these records.
            </p>
            {visibilityGap && gapWorkspace ? (
              <>
                <p>
                  <strong>
                    {visibilityGap.title} — {visibilityGap.headline}.
                  </strong>{" "}
                  {visibilityGap.importance}
                </p>
                <BriefLink
                  location={exactLocation(gapWorkspace, visibilityGap)}
                  onNavigate={onNavigate}
                >
                  Open {visibilityGap.title}
                </BriefLink>
                {(gapWorkspace.kind === "dispatch" ||
                  (gapWorkspace.kind === "collections" &&
                    !dealerOrderCases.has(visibilityGap.key))) && (
                  <WorkflowReply
                    identity={identity}
                    kind={gapWorkspace.kind}
                    subscriptionId={visibilityGap.subscriptionId}
                    caseId={visibilityGap.caseId}
                    reportingTimezone={gapWorkspace.reporting_timezone}
                    onOpenSource={onOpenSource}
                  />
                )}
              </>
            ) : (
              <p>
                {checkingAgenda
                  ? "Coverage checks are in progress."
                  : incomplete
                    ? "Some workflow records or sources are missing, stale or outside this account’s access."
                    : "Each workflow covers its own installation and reporting period."}
              </p>
            )}
          </section>
        </aside>
      </div>

      {facts.outcomes.length > 0 && (
        <section
          className="morning-brief-support"
          aria-labelledby={`${heading}-outcomes`}
        >
          <h2 id={`${heading}-outcomes`}>Verified follow-up outcomes</h2>
          <SignalList
            identity={identity}
            onOpenSource={onOpenSource}
            items={facts.outcomes}
            bySubscription={bySubscription}
            onNavigate={onNavigate}
            dealerOrderCases={dealerOrderCases}
          />
        </section>
      )}

      <details className="morning-brief-support morning-brief-disclosure">
        <summary>Other cases and visibility</summary>
        {otherFollowUps.length > 0 && (
          <section aria-labelledby={`${heading}-follow-ups`}>
            <h2 id={`${heading}-follow-ups`}>Other follow-ups</h2>
            <SignalList
              identity={identity}
              onOpenSource={onOpenSource}
              items={otherFollowUps}
              bySubscription={bySubscription}
              onNavigate={onNavigate}
              dealerOrderCases={dealerOrderCases}
            />
          </section>
        )}
        <section aria-labelledby={`${heading}-coverage`}>
          <h2 id={`${heading}-coverage`}>Workflow coverage</h2>
          {reads.length === 0 && index.isSuccess && (
            <p>This account has no readable workflow installations.</p>
          )}
          {reads.map(({ target, query, checking, data }) => {
            const key = `${target.kind}/${target.id ?? "overview"}`;
            const id = data?.subscription_id;
            const scope = id ? coverageBySubscription.get(id) : undefined;
            const location: WorkspaceLocation = {
              section: "workflow",
              workflow: target.kind,
              subscriptionId: id ?? undefined,
              tab: "records",
            };
            const otherCases =
              data?.cases.filter(
                ({ case_id }) => !representedCases.get(id ?? "")?.has(case_id),
              ) ?? [];
            const otherMetrics = metrics.filter(
              (metric) =>
                metric.subscriptionId === id && !featured.includes(metric),
            );
            return (
              <section className="morning-brief-coverage" key={key}>
                <h3>{target.label}</h3>
                {checking ? (
                  <p>Reading the workflow…</p>
                ) : !data ? (
                  <>
                    <p>
                      {denied(query.error)
                        ? "Access unavailable."
                        : query.isError
                          ? "The workflow could not be read."
                          : "An exact installation could not be confirmed."}
                    </p>
                    <button
                      type="button"
                      className="morning-brief-button"
                      disabled={query.isFetching}
                      onClick={() => void query.refetch()}
                    >
                      Retry {target.label}
                    </button>
                  </>
                ) : (
                  <>
                    {(data.stale || data.coverage === "stale") && (
                      <p>Stale source snapshot.</p>
                    )}
                    {data.coverage === "unknown" && (
                      <p>Source coverage is incomplete or unknown.</p>
                    )}
                    {scope?.notes.map((note) => (
                      <p key={note}>{note}</p>
                    ))}
                    {otherMetrics.length > 0 && (
                      <dl className="morning-brief-snapshot">
                        {otherMetrics.map((metric) => (
                          <div key={metric.key}>
                            <dt>{metric.label}</dt>
                            <dd>
                              {metric.value}
                              {metric.partial && " (partial coverage)"}
                              <small>
                                {" "}
                                ·{" "}
                                <time dateTime={metric.asOf}>
                                  {stamp(metric.asOf, data.reporting_timezone)}
                                </time>
                              </small>
                            </dd>
                          </div>
                        ))}
                      </dl>
                    )}
                    {otherCases.length > 0 && (
                      <ul className="morning-brief-case-links">
                        {otherCases.map((item) => (
                          <li key={item.case_id}>
                            <BriefLink
                              location={{
                                section: "workflow",
                                workflow: target.kind,
                                subscriptionId: id ?? undefined,
                                caseId: item.case_id,
                              }}
                              onNavigate={onNavigate}
                            >
                              {item.key.join(" · ")}
                            </BriefLink>
                          </li>
                        ))}
                      </ul>
                    )}
                    {data.next_offset !== null && (
                      <div>
                        <p>There are more cases in the workflow.</p>
                        <BriefLink
                          location={{
                            ...location,
                            tab: data.management_delegation_available
                              ? "records"
                              : "overview",
                          }}
                          onNavigate={onNavigate}
                        >
                          Browse {target.label} cases
                        </BriefLink>
                      </div>
                    )}
                    <BriefLink location={location} onNavigate={onNavigate}>
                      Open {target.label}
                    </BriefLink>
                  </>
                )}
              </section>
            );
          })}
          {unconfigured.length > 0 && (
            <ul className="morning-brief-unavailable">
              {unconfigured.map(({ kind, setup }) => (
                <li key={kind}>
                  <strong>{workspaceWorkflowTitle(kind, false)}</strong> ·{" "}
                  {setup ? "Setup required" : "Unavailable to this account"}
                </li>
              ))}
            </ul>
          )}
        </section>
      </details>
    </section>
  );
}
