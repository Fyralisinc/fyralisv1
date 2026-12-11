import { ProductIcon, FyralisMark } from "./ProductIcon";
import { useEffect, useRef } from "react";
import { ApiError } from "../api/client";
import { useGoalDraft } from "./GoalDrafts";
import type { CompanyProjection, GoalImpact } from "../model";
import { useOperation, useStateContext } from "./useProductData";
import { briefDate, goalTitle, recordExcerpt } from "./goalPresentation";
import type { ReadingContext } from "./readingContext";
import "../design/company-feed.css";
import { GoalImpactLinks } from "./GoalImpactLinks";

type Props = {
  company?: CompanyProjection;
  onOpenEvidence?: (id: string) => void;
  onAsk?: (context: ReadingContext) => void;
  hasMore?: boolean;
  onLoadMore?: () => void;
  onOpenGoal: (id: string) => void;
  onRead: (id: string) => void;
  saving?: string;
  failed: boolean;
  loading?: boolean;
  readError?: Error | null;
  onRetry?: () => void;
};

type FeedItem = {
  id: string;
  kind: "company" | "goal";
  headline: string;
  body: string;
  date: string;
  goals: string[];
  impacts: GoalImpact[];
  sources: string[];
  previous?: string | null;
  unread?: boolean;
  recordOnly?: boolean;
  history?: CompanyProjection["material_changes"];
};

function unavailable(error: Error | null | undefined) {
  return (
    error instanceof ApiError && (error.status === 403 || error.status === 404)
  );
}

export function GoalUpdates({
  company: companyProjection,
  onOpenGoal,
  onRead,
  saving,
  failed,
  loading = false,
  readError,
  onRetry,
  onOpenEvidence,
  onAsk,
  hasMore = false,
  onLoadMore,
}: Props) {
  const [visible, setVisible] = useGoalDraft("company-feed:visible", 12);
  const [filter, setFilter] = useGoalDraft<"all" | "company" | "goal">(
    "company-feed:filter",
    "all",
  );
  const [search, setSearch] = useGoalDraft("company-feed:search", "");
  const searchRef = useRef<HTMLInputElement>(null);
  const context = useStateContext(undefined, filter !== "goal");
  const canWrite = useOperation("company_write");
  const goalsUnavailable = unavailable(readError);
  const contextUnavailable = unavailable(context.error);
  const company = goalsUnavailable ? undefined : companyProjection;
  const goals = new Map(
    company?.goal_index.goals.map((goal) => [goal.goal_id, goal]),
  );
  const groups = new Map<string, CompanyProjection["material_changes"]>();
  for (const change of company?.material_changes ?? []) {
    const key = change.goal_id ?? change.change_id;
    groups.set(key, [...(groups.get(key) ?? []), change]);
  }
  const developments = context.isError
    ? []
    : (context.data?.state_changes ?? []);
  const items: FeedItem[] = [
    ...developments.map((change) => ({
      id: `company:${change.change_id}`,
      kind: "company" as const,
      headline: change.object_name,
      body: change.current_statement,
      date: change.occurred_at,
      goals: [],
      impacts: change.goal_impacts,
      sources: change.evidence_ids,
      previous: change.previous_statement,
    })),
    ...[...groups.values()].map((group) => {
      const history = [...group].sort((a, b) =>
        b.occurred_at.localeCompare(a.occurred_at),
      );
      const latest = history[0];
      const goal = goals.get(latest.goal_id);
      return {
        id: latest.change_id,
        recordOnly: Boolean(
          goal && latest.summary.trim() === goal.desired_state.trim(),
        ),
        kind: "goal" as const,
        headline: goal
          ? goalTitle(
              goal,
              company?.goal_gaps?.find(
                (entry) => entry.goal_id === goal.goal_id,
              )?.gap,
            )
          : "Goal record updated",
        body:
          goal && latest.summary.trim() === goal.desired_state.trim()
            ? "The goal record has been updated. Open the goal to see its current position."
            : latest.summary,
        date: latest.occurred_at,
        goals: latest.goal_id ? [latest.goal_id] : [],
        impacts: [],
        sources: goal?.source_evidence_ids ?? [],
        unread: latest.unread,
        history: history.slice(1),
      };
    }),
  ].sort((a, b) => b.date.localeCompare(a.date) || a.id.localeCompare(b.id));
  const [readingOrder, setReadingOrder] = useGoalDraft<string[]>(
    "company-feed:order",
    [],
  );
  const ready = !context.isLoading && (!loading || Boolean(company));
  useEffect(() => {
    if (ready)
      setReadingOrder((ids) => [
        ...ids,
        ...items.map((item) => item.id).filter((id) => !ids.includes(id)),
      ]);
  }, [ready, items.map((item) => item.id).join("|")]);
  const order = new Map(readingOrder.map((id, i) => [id, i]));
  const filtered = items.filter(
    (item) =>
      (filter === "all" ? !item.recordOnly : item.kind === filter) &&
      `${item.headline} ${item.body}`
        .toLocaleLowerCase()
        .includes(search.trim().toLocaleLowerCase()),
  );
  filtered.sort(
    (a, b) =>
      (order.get(a.id) ?? Number.MAX_SAFE_INTEGER) -
      (order.get(b.id) ?? Number.MAX_SAFE_INTEGER),
  );
  const feedItems = ready ? filtered.slice(0, visible) : [];
  if (goalsUnavailable && contextUnavailable) {
    return (
      <p role="status">Company updates are unavailable for this account.</p>
    );
  }
  return (
    <div className="company-feed">
      <p className="feed-intro">Recorded changes and the goals they affect.</p>
      <div className="feed-search">
        <input
          ref={searchRef}
          aria-label="Find company updates"
          placeholder="Find a topic in loaded updates…"
          value={search}
          onChange={(event) => {
            setSearch(event.target.value);
            setVisible(12);
          }}
        />
        {search && (
          <button
            onClick={() => {
              setSearch("");
              searchRef.current?.focus();
            }}
          >
            Clear search
          </button>
        )}
      </div>
      <div
        className="feed-filters"
        role="group"
        aria-label="Filter company updates"
      >
        {(
          [
            ["all", "All updates"],
            ["company", "Company records"],
            ["goal", "Goal updates"],
          ] as const
        ).map(([value, label]) => (
          <button
            key={value}
            aria-pressed={filter === value}
            onClick={() => {
              setFilter(value);
              setVisible(12);
            }}
          >
            {label}
          </button>
        ))}
      </div>
      {readError && (
        <p role="alert">
          {goalsUnavailable
            ? "Goal updates are unavailable for this account."
            : "Goal updates could not be loaded."}{" "}
          {!goalsUnavailable && onRetry && (
            <button onClick={onRetry}>Try again</button>
          )}
        </p>
      )}
      {context.isError && (
        <p role="alert">
          {contextUnavailable
            ? "Company records are unavailable for this account."
            : "Company records could not be read."}{" "}
          {!contextUnavailable && (
            <button onClick={() => void context.refetch()}>Try again</button>
          )}
        </p>
      )}
      {(loading || context.isLoading) && (
        <p className="feed-status" role="status">
          Reading company updates…
        </p>
      )}
      <div
        role="feed"
        aria-label="Company updates feed"
        aria-busy={loading || context.isLoading}
      >
        {feedItems.map((item, index) => {
          const excerpt = recordExcerpt(item.body, 340);
          const goal =
            item.goals.length === 1 ? goals.get(item.goals[0]) : undefined;
          return (
            <article
              className="feed-card"
              key={item.id}
              aria-label={item.headline}
              aria-posinset={index + 1}
              aria-setsize={
                hasMore || context.hasNextPage ? -1 : filtered.length
              }
            >
              <div className="feed-meta">
                <span className={`feed-kind ${item.kind}`}>
                  {item.kind === "company"
                    ? item.previous
                      ? "Updated company record"
                      : "Saved company record"
                    : "Goal update"}
                </span>
                <time dateTime={item.date}>
                  Added to Fyralis {briefDate(item.date)}
                </time>
                {item.unread && <span className="feed-unread">Unread</span>}
                {Boolean(item.history?.length) && (
                  <span>{item.history!.length + 1} recorded updates</span>
                )}
              </div>
              <h2>
                {item.kind === "company" &&
                !item.body.startsWith("Authenticated local execution of ")
                  ? recordExcerpt(item.body, 120)
                  : item.headline}
              </h2>
              {item.kind === "company" &&
              !item.body.startsWith("Authenticated local execution of ") ? (
                <p className="feed-subject">{item.headline}</p>
              ) : item.kind !== "company" ? (
                <p className="feed-body">{excerpt}</p>
              ) : null}
              {(item.kind === "company" ||
                excerpt !== item.body ||
                item.previous ||
                Boolean(item.history?.length)) && (
                <details className="feed-details">
                  <summary>Read full update</summary>
                  {(item.kind === "company" || excerpt !== item.body) && (
                    <p>{item.body}</p>
                  )}
                  {item.previous && (
                    <div>
                      <small>Previously recorded</small>
                      <p>{item.previous}</p>
                    </div>
                  )}
                  {Boolean(item.history?.length) && (
                    <div>
                      <small>Earlier updates to this goal</small>
                      {item.history!.map((change) => (
                        <div key={change.change_id}>
                          <time dateTime={change.occurred_at}>
                            {briefDate(change.occurred_at)}
                          </time>
                          <p>{change.summary}</p>
                        </div>
                      ))}
                    </div>
                  )}
                </details>
              )}
              {item.kind === "company" && item.impacts.length > 0 && (
                <GoalImpactLinks
                  impacts={item.impacts}
                  onOpenGoal={onOpenGoal}
                  onOpenEvidence={onOpenEvidence}
                />
              )}
              <div className="feed-actions">
                {item.kind === "goal" && item.goals[0] && (
                  <button
                    className="feed-goal"
                    onClick={() => onOpenGoal(item.goals[0])}
                  >
                    Open goal <ProductIcon name="forward" size={16} />
                  </button>
                )}
                {onAsk && (
                  <button
                    onClick={() =>
                      onAsk({
                        text: item.body.slice(0, 2200),
                        label: item.headline,
                        goalId: goal?.goal_id,
                        goalVersionId: goal?.version_id,
                      })
                    }
                  >
                    <FyralisMark size={16} /> Ask about this
                  </button>
                )}
                {onOpenEvidence && item.sources.length > 0 && (
                  <button onClick={() => onOpenEvidence(item.sources[0])}>
                    Read source <ProductIcon name="external" size={16} />
                  </button>
                )}
                {onOpenEvidence && item.sources.length > 1 && (
                  <details className="feed-more-sources">
                    <summary>
                      {item.sources.length - 1} more{" "}
                      {item.sources.length === 2 ? "source" : "sources"}
                    </summary>
                    {item.sources.slice(1).map((id, i) => (
                      <button key={id} onClick={() => onOpenEvidence(id)}>
                        Source {i + 2} <ProductIcon name="external" size={16} />
                      </button>
                    ))}
                  </details>
                )}
                {item.unread && (
                  <button
                    className="feed-mark-read"
                    disabled={!canWrite || saving === item.id}
                    onClick={() => onRead(item.id)}
                  >
                    {saving === item.id ? "Saving…" : "Mark latest read"}
                  </button>
                )}
              </div>
            </article>
          );
        })}
      </div>
      {!loading &&
        !context.isLoading &&
        !readError &&
        !context.isError &&
        !filtered.length && (
          <p className="feed-empty">
            {search.trim()
              ? `No matches for “${search.trim()}” in the loaded `
              : "No "}
            {filter === "company"
              ? "company developments"
              : filter === "goal"
                ? "goal updates"
                : "updates"}{" "}
            are visible in the loaded records.
          </p>
        )}
      <div className="feed-pagination">
        {filtered.length > visible && (
          <button onClick={() => setVisible((value) => value + 12)}>
            Show more updates
          </button>
        )}
        {context.hasNextPage && filter !== "goal" && (
          <button
            disabled={context.isFetchingNextPage}
            onClick={() => void context.fetchNextPage()}
          >
            Load more developments
          </button>
        )}
        {hasMore && !goalsUnavailable && filter !== "company" && (
          <button disabled={loading} onClick={onLoadMore}>
            Load more goal updates
          </button>
        )}
      </div>
      {filter !== "goal" && Boolean(context.data?.capabilities.length) && (
        <details className="feed-details">
          <summary>
            Capabilities in this loaded context ·{" "}
            {context.data!.capabilities.length}
          </summary>
          {context.data!.capabilities.map((capability, i) => (
            <article key={`${capability.object_id}:${i}`}>
              <p>{capability.statement}</p>
              <small>
                {capability.strength} · {capability.confidence} confidence
              </small>
              {capability.evidence_ids.map((id, n) => (
                <button key={id} onClick={() => onOpenEvidence?.(id)}>
                  Read capability source {n + 1}{" "}
                  <ProductIcon name="external" size={16} />
                </button>
              ))}
            </article>
          ))}
        </details>
      )}
      {(hasMore || context.data?.complete === false) && (
        <p className="feed-coverage">
          Showing loaded records. More company history is available.
        </p>
      )}
      <p className="feed-coverage">
        Goal links appear when a current assessment establishes the impact.
        Dates show when the account was recorded.
      </p>
      {failed && (
        <p role="alert">The read status could not be saved. Try again.</p>
      )}
    </div>
  );
}
