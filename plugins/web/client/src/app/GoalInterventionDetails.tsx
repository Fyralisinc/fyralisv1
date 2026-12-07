import { ProductIcon } from "./ProductIcon";
import type { ReactNode } from "react";
import { ForwardIcon } from "./GoalVisuals";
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
  reviewLabel,
  checkContext,
  contextEvidenceIds = [],
  requestKey,
}: {
  intervention: GoalIntervention;
  onOpenSource: (id: string) => void;
  onPrepare?: () => void;
  compact?: boolean;
  showAction?: boolean;
  replySaved?: boolean;
  updateMessage?: string;
  secondary?: boolean;
  reviewLabel?: string;
  checkContext?: ReactNode;
  contextEvidenceIds?: string[];
  requestKey?: string;
}) {
  const evidenceLinks = [...new Set(intervention.evidence_ids)]
    .filter((id) => !contextEvidenceIds.includes(id))
    .map((id, index) => (
      <button
        className="brief-source"
        key={id}
        onClick={() => onOpenSource(id)}
      >
        Intervention source {index + 1}{" "}
        <ProductIcon name="external" size={16} />
      </button>
    ));
  const label = replySaved
    ? "Review reply"
    : (reviewLabel ??
      (intervention.kind === "confirm"
        ? "Review confirmation"
        : "Review details"));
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
          data-goal-request-key={requestKey}
          aria-label={`Review reply: ${intervention.action}`}
          onClick={onPrepare}
        >
          Review reply <ProductIcon name="forward" size={16} />
        </button>
        <details>
          <summary>Request you replied to</summary>
          <p>{intervention.action}</p>
          {checkContext}
          <p>{intervention.reason}</p>
          {evidenceLinks}
        </details>
      </div>
    );
  if (compact)
    return (
      <div className="home-intervention intervention-compact brief-request-row">
        {showAction && (
          <p className="brief-request-title">{intervention.action}</p>
        )}
        <button
          className={`brief-request-action ${secondary ? "brief-secondary" : "brief-primary"}`}
          data-goal-request-key={requestKey}
          aria-label={`${label}: ${intervention.action}`}
          onClick={onPrepare}
        >
          <span>{label}</span>
          <ForwardIcon />
        </button>
        <details className="brief-request-context">
          <summary>
            {checkContext ? "Details & sources" : "Why this needs you"}
          </summary>
          {checkContext}
          <p>{intervention.reason}</p>
          <p>{intervention.intended_effect}</p>
          <p>{intervention.priority_reason}</p>
          {evidenceLinks}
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
          data-goal-request-key={requestKey}
          aria-label={`${label}: ${intervention.action}`}
          onClick={onPrepare}
        >
          {label} <ProductIcon name="forward" size={16} />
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
        {evidenceLinks}
      </details>
    </div>
  );
}
