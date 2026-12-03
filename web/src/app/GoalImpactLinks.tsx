import { ProductIcon } from "./ProductIcon";
import { useState } from "react";
import type { GoalImpact } from "../model";

export function GoalImpactLinks({
  impacts,
  onOpenGoal,
  onOpenEvidence,
}: {
  impacts: GoalImpact[];
  onOpenGoal: (id: string) => void;
  onOpenEvidence?: (id: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const [limit, setLimit] = useState(4);
  if (!impacts.length)
    return (
      <p className="feed-coverage">
        No Goal impact established by a current assessment.
      </p>
    );
  return (
    <details
      className="feed-goal-impacts"
      onToggle={(event) => setOpen(event.currentTarget.open)}
    >
      <summary>
        Why this matters to {impacts.length}{" "}
        {impacts.length === 1 ? "Goal" : "Goals"}
      </summary>
      {open && (
        <div>
          <p className="feed-coverage">
            These completion checks cite this version of the update. The link
            alone does not establish progress.
          </p>
          {impacts.slice(0, limit).map((impact) => (
            <section key={impact.goal_id}>
              <button
                className="feed-goal"
                onClick={() => onOpenGoal(impact.goal_id)}
              >
                {impact.goal_title} <ProductIcon name="forward" size={16} />
              </button>
              <ul>
                {impact.conditions.map((check) => (
                  <li key={check.condition_id}>
                    <strong>{check.label}</strong>
                    <p>{check.summary}</p>
                    {onOpenEvidence &&
                      check.evidence_ids.map((id, index) => (
                        <button key={id} onClick={() => onOpenEvidence(id)}>
                          Check source {index + 1}{" "}
                          <ProductIcon name="external" size={16} />
                        </button>
                      ))}
                  </li>
                ))}
              </ul>
            </section>
          ))}
          {impacts.length > limit && (
            <button onClick={() => setLimit((value) => value + 12)}>
              Show more assessed Goals
            </button>
          )}
        </div>
      )}
    </details>
  );
}
