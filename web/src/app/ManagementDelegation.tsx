import { useState } from "react";
import { useInfiniteQuery } from "@tanstack/react-query";
import { request } from "../api/client";
import "../design/management-delegation.css";

const states = {
  queued: "Queued",
  running: "Running",
  active: "Active",
  waiting: "Waiting",
  paused: "Paused",
  needs_attention: "Needs attention",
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

const board = [
  { name: "Needs attention", statuses: ["needs_attention"] },
  { name: "In progress", statuses: ["queued", "running", "active"] },
  { name: "Waiting", statuses: ["waiting", "paused"] },
  { name: "Done", statuses: ["completed", "achieved"] },
  { name: "Archived", statuses: ["failed", "cancelled"] },
];

const waitLabels = {
  human: "Human input",
  external: "External reply",
  source: "Source evidence",
  verification: "Verification",
  other: "Other blocker",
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
  ];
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
    { id: "all", label: "All", rows },
    { id: "open", label: "Open", rows: open },
    { id: "input", label: "Needs my input", rows: input },
    { id: "waiting", label: "Waiting or blocked", rows: waiting },
    { id: "verified", label: "Verified outcomes", rows: verified },
    { id: "overdue", label: "Overdue", rows: overdue },
  ];
  const shown = filters.find(({ id }) => id === filter)?.rows ?? [];
  return (
    <section className="management-delegation" aria-label="Your assignments">
      <div className="management-delegation__header">
        <div>
          <h2>Your assignments</h2>
          {asOf && !listing.isError && (
            <p>
              Personal scope · as of <Time value={asOf} />
            </p>
          )}
        </div>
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
        <div role="alert">
          <p>Your assignments could not be read.</p>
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
            <div
              aria-label="Filter assignments"
              className="management-delegation__filters"
            >
              {filters.map(({ id, label, rows: matching }) => (
                <button
                  key={id}
                  type="button"
                  className="management-delegation__filter"
                  aria-pressed={filter === id}
                  onClick={() => setFilter(id)}
                >
                  {label} <span>{matching.length}</span>
                </button>
              ))}
            </div>
            {listing.hasNextPage && (
              <p className="management-delegation__hint">
                Counts reflect the assignments loaded on this page.
              </p>
            )}
            {shown.length === 0 && (
              <p role="status">
                {rows.length
                  ? "No loaded assignments match this filter."
                  : listing.hasNextPage
                    ? "This page has no assignments you can open."
                    : "You have no saved assignments yet."}
              </p>
            )}
            {board.map(({ name, statuses }) => {
              const group = shown.filter((row) =>
                statuses.includes(row.status),
              );
              if (!group.length) return null;
              return (
                <section
                  className="management-delegation__group"
                  aria-label={name}
                  key={name}
                >
                  <h3>{name}</h3>
                  <ul>
                    {group.map((row) => {
                      const related = row.work_id
                        ? relatedWork?.(row.work_id)
                        : undefined;
                      const requestId = row.request_id;
                      return (
                        <li key={row.id}>
                          <div className="management-delegation__assignment">
                            <div>
                              <h4>{row.title}</h4>
                              <p>
                                {row.kind === "goal_assignment"
                                  ? "Goal assignment"
                                  : "Work"}{" "}
                                · Requested by you
                              </p>
                            </div>
                            <span className="management-delegation__status">
                              {states[row.status]}
                            </span>
                          </div>
                          {row.instruction !== row.title && (
                            <details>
                              <summary>Original instruction</summary>
                              <p>{row.instruction}</p>
                            </details>
                          )}
                          {row.next_action && (
                            <p className="management-delegation__next">
                              {row.next_action}
                            </p>
                          )}
                          <div className="management-delegation__details">
                            {row.wait_kind && (
                              <span>{waitLabels[row.wait_kind]}</span>
                            )}
                            {row.needs_my_input && (
                              <span>Your input is requested</span>
                            )}
                            {row.verified && (
                              <span>Verified by native checks</span>
                            )}
                            {row.deadline && (
                              <span>
                                Due <Time value={row.deadline} />
                              </span>
                            )}
                            {row.updated_at && (
                              <span>
                                Updated <Time value={row.updated_at} />
                              </span>
                            )}
                          </div>
                          <div className="workflow-workspace__actions">
                            <button
                              type="button"
                              className="workflow-workspace__button"
                              aria-label={`Open ${row.kind === "goal_assignment" ? "assignment" : "work"} for ${row.title}`}
                              onClick={() => onOpenWork(row.id)}
                            >
                              {row.kind === "goal_assignment"
                                ? "Open assignment"
                                : "Open work"}
                            </button>
                            {onOpenConversation && requestId && (
                              <button
                                type="button"
                                className="workflow-workspace__button"
                                onClick={() =>
                                  onOpenConversation(
                                    requestId,
                                    row.thread_id ?? undefined,
                                  )
                                }
                              >
                                Open original instruction
                              </button>
                            )}
                            {related && (
                              <button
                                type="button"
                                className="workflow-workspace__button"
                                onClick={related.open}
                              >
                                {related.label}
                              </button>
                            )}
                          </div>
                        </li>
                      );
                    })}
                  </ul>
                </section>
              );
            })}
            {listing.hasNextPage && (
              <button
                type="button"
                className="workflow-workspace__button"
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
