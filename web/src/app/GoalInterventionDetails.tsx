import type { GoalIntervention } from "../model";

export function GoalInterventionDetails({
  intervention,
  onOpenSource,
  onPrepare,
  compact = false,
  showAction = true,
  replySaved = false,
  updateMessage,
  secondary = false,
}: {
  intervention: GoalIntervention;
  onOpenSource: (id: string) => void;
  onPrepare?: () => void;
  compact?: boolean;
  showAction?: boolean;
  replySaved?: boolean;
  updateMessage?: string;
  secondary?: boolean;
}) {
  const label = replySaved
    ? "Review reply"
    : intervention.kind === "confirm"
      ? "Review confirmation"
      : "Review details";
  if (replySaved)
    return (
      <div className="home-intervention reply-acknowledged" role="status">
        <strong>Your reply is saved</strong>
        <p>{updateMessage ?? "No assessment update is scheduled."}</p>
        <button
          className={
            compact
              ? "home-request-action"
              : secondary
                ? "brief-secondary"
                : "brief-primary"
          }
          aria-label={`Review reply: ${intervention.action}`}
          onClick={onPrepare}
        >
          Review reply →
        </button>
        <details>
          <summary>Request you replied to</summary>
          <p>{intervention.action}</p>
          <p>{intervention.reason}</p>
        </details>
      </div>
    );
  if (compact)
    return (
      <div className="home-intervention intervention-compact brief-request-row">
        <button
          className={`brief-request-action ${secondary ? "brief-secondary" : "brief-primary"}`}
          aria-label={`${label}: ${intervention.action}`}
          onClick={onPrepare}
        >
          <span>{showAction ? intervention.action : label}</span>
          <span aria-hidden="true">→</span>
        </button>
        <details className="brief-request-context">
          <summary>Why this needs you</summary>
          <p>{intervention.reason}</p>
          <p>{intervention.intended_effect}</p>
          <p>{intervention.priority_reason}</p>
          {intervention.evidence_ids.map((id, index) => (
            <button key={id} onClick={() => onOpenSource(id)}>
              Intervention source {index + 1} ↗
            </button>
          ))}
        </details>
      </div>
    );

  return (
    <div className="home-intervention">
      {showAction && (
        <p className="intervention-action">
          <strong>{intervention.action}</strong>
        </p>
      )}
      <p>{intervention.reason}</p>
      {onPrepare && (
        <button
          className={secondary ? "brief-secondary" : "brief-primary"}
          aria-label={`${label}: ${intervention.action}`}
          onClick={onPrepare}
        >
          {label} →
        </button>
      )}
      <details>
        <summary>
          {intervention.priority === "uncertain"
            ? "Timing uncertain"
            : `Suggested ${intervention.priority}`}{" "}
          · evidence
        </summary>
        <p>{intervention.priority_reason}</p>
        <p>{intervention.intended_effect}</p>
        {intervention.evidence_ids.map((id, index) => (
          <button key={id} onClick={() => onOpenSource(id)}>
            Intervention source {index + 1} ↗
          </button>
        ))}
      </details>
    </div>
  );
}
