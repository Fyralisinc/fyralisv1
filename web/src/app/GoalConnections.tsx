import type { GoalSummary, GraphSnapshot, PersonalGoals } from "../model";
import { goalTitle } from "./goalPresentation";

export function GoalConnections({
  goal,
  goals,
  graph,
  personal,
  onOpenGoal,
  onOpenSource,
}: {
  goal: GoalSummary;
  goals: GoalSummary[];
  graph?: GraphSnapshot;
  personal?: PersonalGoals;
  onOpenGoal: (id: string) => void;
  onOpenSource: (id: string) => void;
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
  if (!links.length && !item) return null;
  return (
    <section className="goal-connections" aria-label="Goal connections">
      {item && (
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
                  Read relationship source {i + 1} ↗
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
                  Read goal source {i + 1} ↗
                </button>
              ))}
            </>
          )}
        </details>
      )}
      {links.length > 0 && (
        <>
          <h2>Related goals</h2>
          {links.map((link) => {
            const child = link.parent_goal_id === goal.goal_id;
            const id = child ? link.child_goal_id : link.parent_goal_id;
            const related = goals.find((item) => item.goal_id === id);
            if (!related) return null;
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
                <span>{link.rationale}</span>
              </button>
            );
          })}
        </>
      )}
    </section>
  );
}
