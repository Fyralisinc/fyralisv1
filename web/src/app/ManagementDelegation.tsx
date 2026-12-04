import { useId, useState } from "react";
import { useInfiniteQuery } from "@tanstack/react-query";
import { request } from "../api/client";
import "../design/management-delegation.css";

const states = {
  needs_attention: "Needs attention",
  queued: "Queued",
  running: "Running",
  active: "Active",
  waiting: "Waiting",
  paused: "Paused",
  completed: "Completed",
  achieved: "Goal achieved",
  failed: "Failed",
  cancelled: "Cancelled",
} as const;

type Status = keyof typeof states;

type Assignment = {
  id: string;
  kind: "work" | "goal_assignment";
  title: string;
  instruction: string;
  status: Status;
  work_id: string | null;
  goal_id: string | null;
  request_id: string | null;
  thread_id: string | null;
  deadline: string | null;
  created_at: string | null;
  updated_at: string | null;
  wait_kind: "human" | "external" | "source" | "verification" | "other" | null;
  next_action: string | null;
  needs_my_input: boolean;
  verified: boolean;
};

type DelegationPage = {
  scope: "personal";
  as_of: string;
  items: Assignment[];
  next_work_cursor: string | null;
  next_goal_cursor: string | null;
};

type Cursor = { work?: string; goal?: string };
type Filter = "all" | "open" | "input" | "waiting" | "verified" | "overdue";

const statusOrder = Object.keys(states) as Status[];

const waitLabels = {
  human: "Waiting for input",
  external: "Waiting for a reply",
  source: "Waiting for records",
  verification: "Waiting for verification",
  other: "Blocked",
};

const date = new Intl.DateTimeFormat(undefined, {
  dateStyle: "medium",
  timeStyle: "short",
});

function Time({ value }: { value: string }) {
  return <time dateTime={value}>{date.format(new Date(value))}</time>;
}

function isOpen(status: Status) {
  return (
    status !== "completed" &&
    status !== "achieved" &&
    status !== "failed" &&
    status !== "cancelled"
  );
}

export function ManagementDelegation({
  actorId,
  onStartWork,
  onOpenWork,
  onOpenConversation,
  relatedWork,
}: {
  actorId: string;
  onStartWork?: () => void;
  onOpenWork: (id: string) => void;
  onOpenConversation?: (requestId: string, threadId?: string) => void;
  relatedWork?: (
    workId: string,
  ) => { label: string; open: () => void } | undefined;
}) {
  const headingId = useId();
  const [filter, setFilter] = useState<Filter>("all");
  const listing = useInfiniteQuery({
    queryKey: ["management-delegations", actorId],
    queryFn: ({ pageParam, signal }) => {
      const params = new URLSearchParams();
      if (pageParam.work) params.set("work_cursor", pageParam.work);
      if (pageParam.goal) params.set("goal_cursor", pageParam.goal);
      const query = params.size ? `?${params}` : "";
      return request<DelegationPage>("/work/management-delegations" + query, {
        signal,
      });
    },
    initialPageParam: {} as Cursor,
    getNextPageParam: (last, pages, _param, params): Cursor | undefined => {
      if (last.next_work_cursor) return { work: last.next_work_cursor };
      const goal = params.some((param) => param.goal)
        ? last.next_goal_cursor
        : pages[0].next_goal_cursor;
      return goal ? { goal } : undefined;
    },
    refetchInterval: 15_000,
    retry: false,
  });
  const pages = listing.data?.pages ?? [];
  const rows = [
    ...new Map(
      pages.flatMap((page) => page.items).map((row) => [row.id, row]),
    ).values(),
  ].sort(
    (left, right) =>
      Number(right.needs_my_input) - Number(left.needs_my_input) ||
      statusOrder.indexOf(left.status) - statusOrder.indexOf(right.status),
  );
  const asOf = pages[0]?.as_of;
  const open = rows.filter((row) => isOpen(row.status));
  const input = rows.filter((row) => row.needs_my_input);
  const waiting = rows.filter((row) => row.wait_kind);
  const verified = rows.filter((row) => row.verified);
  const overdue = asOf
    ? open.filter(
        (row) => row.deadline && Date.parse(row.deadline) < Date.parse(asOf),
      )
    : [];
  const filters: { id: Filter; label: string; rows: Assignment[] }[] = [
    { id: "all", label: "All assignments", rows },
    { id: "open", label: "Open", rows: open },
    { id: "input", label: "Needs my input", rows: input },
    { id: "waiting", label: "Waiting or blocked", rows: waiting },
    { id: "verified", label: "Verified", rows: verified },
    { id: "overdue", label: "Overdue", rows: overdue },
  ];
  const shown = filters.find(({ id }) => id === filter)?.rows ?? [];
  return (
    <section className="management-delegation" aria-labelledby={headingId}>
      <div className="management-delegation__header">
        <h2 id={headingId}>Your assignments</h2>
        {onStartWork && (
          <button
            type="button"
            className="workflow-workspace__button workflow-workspace__button--primary"
            onClick={onStartWork}
          >
            Delegate work
          </button>
        )}
      </div>
      {listing.isPending && <p role="status">Loading assignments…</p>}
      {listing.isError ? (
        <div className="management-delegation__empty">
          <p role="alert">Couldn’t load your assignments.</p>
          <button
            type="button"
            className="workflow-workspace__button"
            onClick={() => void listing.refetch()}
          >
            Retry assignments
          </button>
        </div>
      ) : (
        asOf && (
          <>
            {rows.length > 0 && (
              <label className="management-delegation__filter">
                Show assignments
                <select
                  value={filter}
                  onChange={(event) => setFilter(event.target.value as Filter)}
                >
                  {filters.map(({ id, label, rows: matching }) => (
                    <option key={id} value={id}>
                      {label}
                      {listing.hasNextPage ? "" : ` (${matching.length})`}
                    </option>
                  ))}
                </select>
              </label>
            )}
            {shown.length > 0 ? (
              <ul className="management-delegation__list">
                {shown.map((row) => {
                  const related = row.work_id
                    ? relatedWork?.(row.work_id)
                    : undefined;
                  const requestId = row.request_id;
                  const openLabel =
                    row.kind === "goal_assignment"
                      ? "Open assignment"
                      : "Open work";
                  const state =
                    row.status === "waiting" &&
                    row.wait_kind &&
                    !row.needs_my_input
                      ? waitLabels[row.wait_kind]
                      : states[row.status];
                  const hasOriginal = row.instruction !== row.title;
                  return (
                    <li
                      className="management-delegation__assignment"
                      key={row.id}
                    >
                      <div className="management-delegation__row-head">
                        <h3>{row.title}</h3>
                        <span className="management-delegation__status">
                          {state}
                          {row.needs_my_input && " · Needs your input"}
                          {row.verified && " · Verified"}
                        </span>
                      </div>
                      {row.next_action && (
                        <p className="management-delegation__next">
                          {row.next_action}
                        </p>
                      )}
                      {row.deadline && (
                        <p className="management-delegation__meta">
                          Due <Time value={row.deadline} />
                        </p>
                      )}
                      <div className="workflow-workspace__actions">
                        <button
                          type="button"
                          className="workflow-workspace__button"
                          aria-label={`${openLabel} for ${row.title}`}
                          onClick={() => onOpenWork(row.id)}
                        >
                          {openLabel}
                        </button>
                        {onOpenConversation && requestId && (
                          <button
                            type="button"
                            className="workflow-workspace__button management-delegation__secondary"
                            onClick={() =>
                              onOpenConversation(
                                requestId,
                                row.thread_id ?? undefined,
                              )
                            }
                          >
                            Open conversation
                          </button>
                        )}
                        {related && (
                          <button
                            type="button"
                            className="workflow-workspace__button management-delegation__secondary"
                            onClick={related.open}
                          >
                            {related.label}
                          </button>
                        )}
                      </div>
                      {(hasOriginal || row.updated_at) && (
                        <details className="management-delegation__details">
                          <summary>Assignment details</summary>
                          {hasOriginal && <p>{row.instruction}</p>}
                          {row.updated_at && (
                            <p className="management-delegation__meta">
                              Updated <Time value={row.updated_at} />
                            </p>
                          )}
                        </details>
                      )}
                    </li>
                  );
                })}
              </ul>
            ) : (
              <div className="management-delegation__empty" role="status">
                {rows.length > 0 ? (
                  <p>
                    {listing.hasNextPage
                      ? "No matching assignments loaded yet."
                      : "No assignments match this filter."}
                  </p>
                ) : listing.hasNextPage ? (
                  <p>No assignments on this page.</p>
                ) : (
                  <>
                    <p className="management-delegation__empty-title">
                      No assignments yet.
                    </p>
                    {onStartWork && (
                      <p>Select Delegate work to give Fyralis an assignment.</p>
                    )}
                  </>
                )}
              </div>
            )}
            {listing.hasNextPage && (
              <button
                type="button"
                className="workflow-workspace__button management-delegation__more"
                disabled={listing.isFetchingNextPage}
                onClick={() => void listing.fetchNextPage()}
              >
                {listing.isFetchingNextPage
                  ? "Loading assignments…"
                  : "Load more assignments"}
              </button>
            )}
          </>
        )
      )}
    </section>
  );
}
