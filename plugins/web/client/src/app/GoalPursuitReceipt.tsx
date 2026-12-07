import { useEffect, useRef } from "react";
import type { GoalPursuitProjection } from "../model";
import { assignmentStatus, useAssignment } from "./WorkAssignment";

export function GoalPursuitReceipt({
  initial,
  outcome,
  onRefresh,
  onOpenWork,
}: {
  initial: GoalPursuitProjection;
  onRefresh: () => void;
  onOpenWork?: (id: string) => void;
  outcome?: string;
}) {
  const read = useAssignment(initial.pursuit_id, true);
  const refresh = useRef(onRefresh);
  refresh.current = onRefresh;
  const detail = read.data;
  const assignment = detail?.assignment;
  const sameAssignment =
    assignment?.goal_id === initial.goal_id &&
    (assignment.assignment_id === initial.pursuit_id ||
      assignment.pursuit_id === initial.pursuit_id ||
      detail?.earlier_runs.some(
        (run) => run.pursuit_id === initial.pursuit_id,
      ));
  const current = !read.isError && sameAssignment ? assignment : undefined;
  const achieved = current?.status === "achieved";
  useEffect(() => {
    if (achieved) refresh.current();
  }, [achieved]);
  const failed = read.isError || (Boolean(detail) && !sameAssignment);
  return (
    <section className="ask-assignment-receipt" aria-label="Goal progress">
      {outcome && <p className="ask-assignment-outcome">{outcome}</p>}
      {failed ? (
        <div role="alert">
          <p>Current goal progress could not be read.</p>
          <button onClick={() => void read.refetch()}>
            Retry goal progress
          </button>
        </div>
      ) : (
        <>
          <p role="status">
            {current
              ? assignmentStatus(current)
              : "Checking assignment progress…"}
          </p>
          {current && detail?.blocker && (
            <>
              <p>{detail.blocker.reason}</p>
              <p>{detail.blocker.resolution}</p>
            </>
          )}
          {achieved && detail?.observation && (
            <p>{detail.observation.finding}</p>
          )}
        </>
      )}
      {onOpenWork && (
        <div className="ask-assignment-actions">
          <button
            onClick={() =>
              onOpenWork(current?.assignment_id ?? initial.pursuit_id)
            }
          >
            View work
          </button>
        </div>
      )}
    </section>
  );
}
