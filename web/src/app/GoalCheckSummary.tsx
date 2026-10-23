import type { GapRead, GoalSummary } from "../model";
import { currentGoalConditions } from "./goalStructure";

export function GoalCheckSummary({
  goal,
  gap,
}: {
  goal: GoalSummary;
  gap?: GapRead;
}) {
  const checks = currentGoalConditions(goal, gap);
  if (!checks.length) return null;
  const blocked = checks.filter((check) => check.status === "blocked");
  const unknown = checks.filter((check) => check.status === "unknown");
  return (
    <span className="goal-check-summary">
      <span>
        {checks.filter((check) => check.status === "satisfied").length} of{" "}
        {checks.length} checks met
      </span>
      {blocked.length > 0 ? (
        <strong className="goal-check-blocked">
          Blocked · {blocked[0].label}
          {blocked.length > 1 ? ` (+${blocked.length - 1} more)` : ""}
        </strong>
      ) : unknown.length > 0 ? (
        <strong>
          {unknown.length}{" "}
          {unknown.length === 1 ? "check needs" : "checks need"} verification
        </strong>
      ) : null}
    </span>
  );
}
