import { useState } from "react";
import type { CompanyProjection } from "../model";
import { useOperation, useStateContext } from "./useProductData";
import { briefDate, goalTitle, recordExcerpt } from "./goalPresentation";

export function GoalUpdates({
  company,
  onOpenGoal,
  onRead,
  saving,
  failed,
  loading = false,
  readFailed = false,
  onRetry,
  onOpenEvidence,
  hasMore = false,
  onLoadMore,
}: {
  company?: CompanyProjection;
  onOpenEvidence?: (id: string) => void;
  hasMore?: boolean;
  onLoadMore?: () => void;
  onOpenGoal: (id: string) => void;
  onRead: (id: string) => void;
  saving?: string;
  failed: boolean;
  loading?: boolean;
  readFailed?: boolean;
  onRetry?: () => void;
}) {
  const [visible, setVisible] = useState(8);
  const context = useStateContext();
  const canWrite = useOperation("company_write");
  const goals = new Map(
    company?.goal_index.goals.map((goal) => [goal.goal_id, goal]),
  );
  const groups = new Map<
    string,
    NonNullable<CompanyProjection>["material_changes"]
  >();
  for (const change of company?.material_changes ?? []) {
    const key = change.goal_id ?? change.change_id;
    groups.set(key, [...(groups.get(key) ?? []), change]);
  }
  // Preserve server record order as pages arrive; never move the target under the pointer.
  const updates = [...groups.values()].map((items) =>
    [...items].sort((a, b) => b.occurred_at.localeCompare(a.occurred_at)),
  );
  return (
    <div className="goal-updates">
      <p>
        Recorded company updates, grouped by goal. These are not a personal
        to-do list or a measure of progress.
      </p>
      {readFailed && (
        <p role="alert">
          Company updates could not be loaded. Retry to see the saved changes.
          {onRetry && <button onClick={onRetry}>Try again</button>}
        </p>
      )}
      {loading && (
        <p role="status">
          {company && !company.goal_index.next_cursor
            ? "Checking for updates. The previous saved view remains available."
            : "More company records are loading. Updates cover the records available so far."}
        </p>
      )}
      <section className="goal-feedback">
        <h3>Company developments</h3>
        {context.isLoading && <p>Reading saved company developments…</p>}
        {context.isError && (
          <p role="alert">
            Company developments could not be read.
            <button onClick={() => void context.refetch()}>Try again</button>
          </p>
        )}
        {context.data?.state_changes.map((change) => (
          <article key={change.change_id}>
            <strong>{change.object_name}</strong>
            <p>{change.current_statement}</p>
            <small>{briefDate(change.occurred_at)}</small>
            {change.related_goal_ids.map((id) => (
              <button key={id} onClick={() => onOpenGoal(id)}>
                Open related goal
              </button>
            ))}
            {onOpenEvidence &&
              change.evidence_ids.map((id, index) => (
                <button key={id} onClick={() => onOpenEvidence(id)}>
                  Read source {index + 1}
                </button>
              ))}
          </article>
        ))}
        {context.data && !context.data.state_changes.length && (
          <p>No developments are visible in this saved context.</p>
        )}
        {context.hasNextPage && (
          <button
            disabled={context.isFetchingNextPage}
            onClick={() => void context.fetchNextPage()}
          >
            Load more developments
          </button>
        )}
        {context.data && !context.data.complete && (
          <p className="brief-scope-note">
            More company context is available. This page is a bounded view.
          </p>
        )}
      </section>
      <h3>Goal record updates</h3>
      <div className="record-list">
        {updates.slice(0, visible).map((items) => {
          const latest = items[0];
          const goal = goals.get(latest.goal_id ?? "");
          const detail =
            goal && latest.summary.trim() === goal.desired_state.trim()
              ? "Goal record updated"
              : latest.summary;
          return (
            <article key={latest.goal_id ?? latest.change_id}>
              <div>
                <strong>{goal ? goalTitle(goal) : "Goal update"}</strong>
                <p>
                  {recordExcerpt(detail, 240)} · {briefDate(latest.occurred_at)}
                </p>
                {items.length > 1 && (
                  <small>
                    {items.length} recorded updates · showing the latest
                  </small>
                )}
              </div>
              <div className="row-actions">
                {latest.goal_id && (
                  <button
                    className="primary"
                    onClick={() => onOpenGoal(latest.goal_id!)}
                  >
                    Open goal
                  </button>
                )}
                {latest.unread && (
                  <button
                    disabled={!canWrite || saving === latest.change_id}
                    onClick={() => onRead(latest.change_id)}
                  >
                    {saving === latest.change_id
                      ? "Saving…"
                      : "Mark latest read"}
                  </button>
                )}
              </div>
            </article>
          );
        })}
      </div>
      {!loading && !readFailed && updates.length === 0 && (
        <p>No recorded updates are visible in this view.</p>
      )}
      {updates.length > visible && (
        <button onClick={() => setVisible((value) => value + 8)}>
          Show more goal updates
        </button>
      )}
      {hasMore && (
        <button disabled={loading} onClick={onLoadMore}>
          Load more goal updates
        </button>
      )}
      {failed && (
        <p role="alert">
          The read status could not be saved. Your goal records are unchanged;
          try again.
        </p>
      )}
    </div>
  );
}
