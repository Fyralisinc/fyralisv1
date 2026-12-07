import type { GapRead } from "../model";
import "../design/goal-orientation.css";

type CheckStatus = GapRead["conditions"][number]["status"];
export function CheckIcon({ status }: { status: CheckStatus }) {
  return (
    <svg
      className="goal-check-icon"
      data-status={status}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      focusable="false"
      aria-hidden="true"
    >
      <circle cx="12" cy="12" r="9" />
      {status === "satisfied" ? (
        <path d="m8 12 3 3 5-6" />
      ) : status === "blocked" ? (
        <path d="M8 12h8" />
      ) : status === "unknown" ? (
        <>
          <path d="M9.5 9a2.5 2.5 0 1 1 3.4 2.3c-.9.4-.9 1-.9 1.7" />
          <path d="M12 16v.1" />
        </>
      ) : null}
    </svg>
  );
}
export function GoalCheckMap({
  conditions,
  selectedId,
  requestedIds,
  repliedIds,
  historical,
  panelId,
  onSelect,
}: {
  conditions: GapRead["conditions"];
  selectedId?: string;
  requestedIds: Set<string>;
  repliedIds: Set<string>;
  historical: boolean;
  panelId: (id: string) => string;
  onSelect: (condition: GapRead["conditions"][number]) => void;
}) {
  return (
    <div
      className="goal-check-picker"
      role="group"
      aria-label="Goal completion map"
      data-historical={historical}
    >
      {conditions.map((condition) => {
        const state =
          condition.status === "satisfied"
            ? "Met"
            : condition.status === "blocked"
              ? "Blocked"
              : condition.status === "unknown"
                ? ""
                : "Still needed";
        const requested = requestedIds.has(condition.condition_id);
        const replied = repliedIds.has(condition.condition_id);
        return (
          <button
            key={condition.condition_id}
            type="button"
            data-status={condition.status}
            aria-pressed={selectedId === condition.condition_id}
            aria-label={[
              replied ? "Reply saved" : requested ? "Input requested" : state,
              condition.label,
            ]
              .filter(Boolean)
              .join(" ")}
            aria-controls={panelId(condition.condition_id)}
            aria-description={
              state ? `${state}. ${condition.summary}` : condition.summary
            }
            onClick={() => onSelect(condition)}
          >
            <span className="goal-picker-state">
              {condition.status !== "unknown" && (
                <CheckIcon status={condition.status} />
              )}
            </span>
            <span className="goal-picker-content">
              <strong>{condition.label}</strong>
              {(replied || requested || state) && (
                <small className="goal-picker-label">
                  {replied
                    ? "Reply saved"
                    : requested
                      ? "Input requested"
                      : state}
                </small>
              )}
              {selectedId !== condition.condition_id && (
                <span className="goal-picker-summary" aria-hidden="true">
                  {condition.summary}
                </span>
              )}
            </span>
          </button>
        );
      })}
    </div>
  );
}
export function CheckProgress({
  conditions,
  historical = false,
  id,
}: {
  id?: string;
  conditions: GapRead["conditions"];
  historical?: boolean;
}) {
  if (!conditions.length) return null;
  const met = conditions.filter((c) => c.status === "satisfied").length;
  const unconfirmed = conditions.every(
    (condition) => condition.status === "unknown",
  );
  const count = unconfirmed
    ? `${conditions.length} ${conditions.length === 1 ? "requirement" : "requirements"}`
    : `${met} of ${conditions.length} checks met`;
  const label = `${historical ? "Earlier assessment · " : ""}${count}`;
  return (
    <span
      id={id}
      className="goal-check-progress"
      data-historical={historical}
      data-unconfirmed={unconfirmed}
      role="img"
      aria-label={label}
    >
      {!unconfirmed && (
        <span className="goal-check-track" aria-hidden="true">
          {[...conditions]
            .sort(
              (a, b) =>
                Number(b.status === "satisfied") -
                Number(a.status === "satisfied"),
            )
            .map((c) => (
              <span key={c.condition_id} data-status={c.status} />
            ))}
        </span>
      )}
      <span className="goal-check-count">{label}</span>
    </span>
  );
}
export function ForwardIcon({ down = false }: { down?: boolean }) {
  return (
    <svg
      className={`goal-forward-icon${down ? " down" : ""}`}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      focusable="false"
      aria-hidden="true"
    >
      <path d="m9 6 6 6-6 6" />
    </svg>
  );
}
