import { ProductIcon } from "./ProductIcon";
import type { GoalFocus } from "../model";
import { briefDate } from "./goalPresentation";
import { ForwardIcon } from "./GoalVisuals";

/** Reading only: these are native work records, never a new assignment. */
export function GoalRecordedWork({
  works,
  onOpenEvidence,
  conditionLabel,
  compact = false,
  coverageNote,
}: {
  works: GoalFocus["workstreams"];
  onOpenEvidence: (id: string) => void;
  conditionLabel?: string;
  compact?: boolean;
  coverageNote?: string;
}) {
  if (!works.length) return null;
  const heading = (work: GoalFocus["workstreams"][number]) => (
    <div className="goal-recorded-work-heading" key={work.workstream_id}>
      {work.title !== conditionLabel && <strong>{work.title}</strong>}
      <span data-work-status={work.status}>
        {work.status === "moving"
          ? "In progress"
          : work.status === "unknown"
            ? "Status unconfirmed"
            : work.status === "complete"
              ? "Complete"
              : work.status === "blocked"
                ? "Blocked"
                : "Waiting"}
      </span>
    </div>
  );
  const history = (work: GoalFocus["workstreams"][number]) =>
    work.evolution_available &&
    work.evolution.map((event) => (
      <div key={event.event_id}>
        <p>
          {event.summary} ·{" "}
          <time dateTime={event.occurred_at}>
            {briefDate(event.occurred_at)}
          </time>
        </p>
        {[...new Set(event.evidence_ids)].map((id, index, ids) => (
          <button
            className="brief-source"
            key={id}
            onClick={() => onOpenEvidence(id)}
          >
            Work source{ids.length > 1 ? ` ${index + 1}` : ""}{" "}
            <ProductIcon name="external" size={16} />
          </button>
        ))}
      </div>
    ));
  if (compact)
    return (
      <div className="goal-recorded-work-compact">
        {works.map(heading)}
        <details>
          <summary>
            Work details & sources <ForwardIcon down />
          </summary>
          {works.map((work) => (
            <article
              className="goal-recorded-work-item"
              key={work.workstream_id}
            >
              {works.length > 1 && <strong>{work.title}</strong>}
              <p data-ask-passage>{work.summary}</p>
              {history(work)}
            </article>
          ))}
          {coverageNote && <p className="goal-coverage-note">{coverageNote}</p>}
        </details>
      </div>
    );
  return works.map((work) => (
    <article className="goal-recorded-work-item" key={work.workstream_id}>
      {heading(work)}
      <p data-ask-passage>{work.summary}</p>
      {work.evolution_available && work.evolution.length > 0 && (
        <details>
          <summary>
            Work history & sources <ForwardIcon down />
          </summary>
          {history(work)}
        </details>
      )}
    </article>
  ));
}
