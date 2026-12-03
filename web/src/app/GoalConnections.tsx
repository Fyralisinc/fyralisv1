import type {
  GoalSummary,
  GraphSnapshot,
  PersonalGoals,
  GapRead,
} from "../model";
import { goalTitle } from "./goalPresentation";
import { ForwardIcon } from "./GoalVisuals";
import { ReadingArrow } from "./ReadingArrow";

export function GoalConnections({
  goal,
  goals,
  graph,
  personal,
  onOpenGoal,
  onOpenSource,
  mode = "all",
  gaps = [],
}: {
  goal: GoalSummary;
  goals: GoalSummary[];
  graph?: GraphSnapshot;
  personal?: PersonalGoals;
  onOpenGoal: (id: string) => void;
  onOpenSource: (id: string) => void;
  mode?: "all" | "purpose" | "related";
  gaps?: { goal_id: string; gap: GapRead }[];
}) {
  const links =
    graph?.relations.filter(
      (link) =>
        link.status === "active" &&
        (link.parent_goal_id === goal.goal_id ||
          link.child_goal_id === goal.goal_id),
    ) ?? [];
  const item = personal?.core?.items.find(
    (item) => item.goal.version_id === goal.version_id,
  );
  const saved =
    personal?.view?.freshness === "current"
      ? personal.view.cards.find(
          (card) => card.goal_version_id === goal.version_id,
        )
      : undefined;
  const visibleLinks = links.filter(
    (link) =>
      mode === "all" ||
      (mode === "purpose"
        ? link.child_goal_id === goal.goal_id
        : link.parent_goal_id === goal.goal_id),
  );
  if (!visibleLinks.length && (!item || mode === "related")) return null;
  return (
    <section
      className={
        mode === "purpose"
          ? "goal-connections goal-purpose"
          : "goal-connections"
      }
      aria-label={
        mode === "purpose" ? "Why this goal matters" : "Goal connections"
      }
    >
      {mode === "purpose" && saved?.priority_reason && (
        <p>{saved.priority_reason}</p>
      )}
      {item && mode !== "related" && (
        <details>
          <summary>Why this matters to you</summary>
          {saved ? (
            <>
              <p>{saved.relationship}</p>
              <p>Suggested priority: {saved.priority_reason}</p>
              {saved.relationship_support.map((source, i) => (
                <button
                  key={i}
                  onClick={() => onOpenSource(source.evidence_id)}
                >
                  Read relationship source {i + 1} <ReadingArrow />
                </button>
              ))}
            </>
          ) : (
            <>
              {item.recorded_reason && <p>{item.recorded_reason}</p>}
              {item.relevance.map((reason, index) => (
                <p key={index}>
                  {reason.kind === "owner"
                    ? "You are the recorded owner of this goal."
                    : reason.kind === "participant"
                      ? "Your involvement is recorded on this goal. A more specific role and personal priority haven’t been assessed."
                      : reason.rationale}
                </p>
              ))}
              {(goal.source_evidence_ids ?? []).map((id, i) => (
                <button key={id} onClick={() => onOpenSource(id)}>
                  Read goal source {i + 1} <ReadingArrow />
                </button>
              ))}
            </>
          )}
        </details>
      )}
      {visibleLinks.length > 0 && (
        <>
          {mode !== "purpose" && <h2>Related goals</h2>}
          {visibleLinks.map((link) => {
            const child = link.parent_goal_id === goal.goal_id;
            const id = child ? link.child_goal_id : link.parent_goal_id;
            const related = goals.find((item) => item.goal_id === id);
            if (!related) return null;
            const gap = gaps.find(
              (item) =>
                item.goal_id === id &&
                item.gap.goal_version_id === related.version_id,
            )?.gap;
            const checks = gap?.conditions ?? [];
            const progress = checks.length
              ? `${checks.filter((check) => check.status === "satisfied").length} of ${checks.length} checks met${checks.some((check) => check.status === "blocked") ? " · Blocked" : ""}`
              : undefined;
            return (
              <button
                key={link.relation_id}
                className="goal-connection"
                onClick={() => onOpenGoal(id)}
              >
                <small>
                  {child
                    ? link.relation_type === "required_for"
                      ? "Required supporting goal"
                      : "Contributing goal"
                    : link.relation_type === "required_for"
                      ? "Required for"
                      : "Contributes to"}
                </small>{" "}
                <strong>{goalTitle(related)}</strong>
                {mode !== "purpose" && <span>{link.rationale}</span>}
                {mode !== "purpose" && progress && (
                  <span className="goal-connection-status">
                    {gap?.freshness !== "current"
                      ? "Earlier assessment · "
                      : ""}
                    {progress}
                  </span>
                )}
                <ForwardIcon />
              </button>
            );
          })}
        </>
      )}
    </section>
  );
}
