import type { AnswerGoalRecord } from "./answerGoals";
import { goalTitle } from "./goalPresentation";

export function AnswerGoalLinks({
  records,
  onOpen,
}: {
  records: AnswerGoalRecord[];
  onOpen: (goalId: string, opener: HTMLButtonElement) => void;
}) {
  if (!records.length) return null;
  const link = ({ goal, gap }: AnswerGoalRecord) => (
    <button
      key={goal.goal_id}
      onClick={(event) => onOpen(goal.goal_id, event.currentTarget)}
      aria-label={`Open goal from answer: ${goalTitle(goal, gap)}`}
    >
      <span>{goalTitle(goal, gap)}</span>
      <span aria-hidden="true">→</span>
    </button>
  );
  return (
    <div className="answer-goal-links">
      <small>
        {records.length === 1
          ? "Goal using this evidence"
          : "Goals using this evidence"}
      </small>
      {records.slice(0, 2).map(link)}
      {records.length > 2 && (
        <details>
          <summary>
            {records.length - 2} more linked{" "}
            {records.length === 3 ? "goal" : "goals"}
          </summary>
          {records.slice(2).map(link)}
        </details>
      )}
      {records.length > 1 && (
        <small>
          A shared source may describe different work. Open a goal to review its
          own status.
        </small>
      )}
    </div>
  );
}
