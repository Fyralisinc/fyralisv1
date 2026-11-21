import { useEffect, useRef, useState } from "react";
import type { AdditionDraft, LocalAddition } from "./additions";

export type Placement = {
  value: string;
  label: string;
  parent_item_id: string | null;
  attachment: AdditionDraft["attachment"];
};
export type GoalChoice = { id: string; key: string; title: string };
export function additionTitle(value: string) {
  const first = value.trim().split("\n")[0];
  return first.length > 110 ? first.slice(0, 110) + "…" : first;
}
export function AdditionEditor({
  draft,
  onDraft,
  onSave,
  onClose,
  goals,
  placements,
  error,
}: {
  draft: AdditionDraft;
  onDraft: (draft: AdditionDraft) => void;
  onSave: () => void;
  onClose: () => void;
  goals: GoalChoice[];
  placements: Placement[];
  error: string;
}) {
  const input = useRef<HTMLTextAreaElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const [validation, setValidation] = useState("");
  useEffect(() => {
    if (draft.step === "write") input.current?.focus();
    else heading.current?.focus({ preventScroll: true });
    if (window.innerWidth <= 760)
      heading.current?.scrollIntoView?.({ block: "start" });
  }, [draft.step, draft.editing_id]);
  const placement = draft.parent_item_id
    ? "local:" + draft.parent_item_id
    : draft.attachment
      ? "native:" + draft.attachment.condition_id
      : "goal";
  const action = draft.editing_id
    ? "Save addition"
    : draft.kind === "requirement"
      ? "Add requirement"
      : draft.kind === "action"
        ? "Add action"
        : draft.linked_goal_id
          ? "Link supporting goal"
          : "Create goal draft";
  return (
    <section
      className="lp-addition-editor"
      aria-label={
        draft.step === "write" ? "Add something missing" : "Review addition"
      }
    >
      <button className="lp-back" onClick={onClose}>
        ← Back to goal requirements
      </button>
      <h2 ref={heading} tabIndex={-1}>
        {draft.step === "write"
          ? draft.editing_id
            ? "Edit your addition"
            : "What’s missing?"
          : "Review addition"}
      </h2>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          if (!draft.text.trim()) {
            setValidation("Describe what else matters for this goal.");
            input.current?.focus();
            return;
          }
          setValidation("");
          if (draft.step === "write") onDraft({ ...draft, step: "review" });
          else onSave();
        }}
      >
        {draft.step === "write" ? (
          <label>
            What else matters for this goal?
            <textarea
              ref={input}
              rows={4}
              aria-label="What else matters for this goal?"
              aria-invalid={Boolean(validation)}
              aria-describedby={
                validation ? "lp-addition-validation" : "lp-addition-hint"
              }
              value={draft.text}
              placeholder="Describe a requirement, an outcome to pursue, or something to do…"
              onChange={(event) => {
                setValidation("");
                onDraft({ ...draft, text: event.target.value });
              }}
            />
            <small id="lp-addition-hint">
              Your wording stays intact. You’ll review how it fits next.
            </small>
          </label>
        ) : (
          <>
            <p className="lp-addition-wording">{draft.text}</p>
            <button
              type="button"
              className="lp-text-button"
              onClick={() => onDraft({ ...draft, step: "write" })}
            >
              Edit wording
            </button>
            <fieldset>
              <legend>Use this as</legend>
              {(
                [
                  ["requirement", "Required for success"],
                  ["goal", "A supporting goal"],
                  ["action", "A next action"],
                ] as const
              ).map(([kind, label]) => (
                <label key={kind}>
                  <input
                    type="radio"
                    name="addition-kind"
                    checked={draft.kind === kind}
                    onChange={() => onDraft({ ...draft, kind })}
                  />
                  {label}
                </label>
              ))}
            </fieldset>
            <p className="lp-addition-effect">
              {draft.kind === "requirement"
                ? "A condition to satisfy before this goal is complete."
                : draft.kind === "goal"
                  ? "An outcome with its own requirements and progress."
                  : "Something to do next. Saving it does not assign anyone or start work."}
            </p>
            {draft.kind === "goal" && (
              <>
                <label>
                  Supporting goal
                  <select
                    aria-label="Supporting goal"
                    value={draft.linked_goal_id ?? ""}
                    onChange={(event) =>
                      onDraft({
                        ...draft,
                        linked_goal_id: event.target.value || null,
                      })
                    }
                  >
                    <option value="">New goal draft from this text</option>
                    {goals.map((goal) => (
                      <option key={goal.id} value={goal.id}>
                        {goal.title}
                      </option>
                    ))}
                  </select>
                </label>
                <fieldset>
                  <legend>Relationship</legend>
                  <label>
                    <input
                      type="radio"
                      name="goal-relationship"
                      checked={draft.relation === "required"}
                      onChange={() =>
                        onDraft({ ...draft, relation: "required" })
                      }
                    />
                    Required
                  </label>
                  <label>
                    <input
                      type="radio"
                      name="goal-relationship"
                      checked={draft.relation === "helpful"}
                      onChange={() =>
                        onDraft({ ...draft, relation: "helpful" })
                      }
                    />
                    Helpful
                  </label>
                </fieldset>
                <p className="lp-addition-effect">
                  {draft.relation === "required"
                    ? "This outcome is necessary for the item it supports."
                    : "This outcome helps; it is not a prerequisite."}
                </p>
              </>
            )}
            <label>
              Supports
              <select
                aria-label="Supports"
                value={placement}
                onChange={(event) => {
                  const target = placements.find(
                    (item) => item.value === event.target.value,
                  )!;
                  onDraft({
                    ...draft,
                    parent_item_id: target.parent_item_id,
                    attachment: target.attachment,
                  });
                }}
              >
                {placements.map((item) => (
                  <option key={item.value} value={item.value}>
                    {item.label}
                  </option>
                ))}
              </select>
            </label>
            <p className="lp-addition-effect">
              Saved only in this browser’s prototype. Company goals and requests
              stay unchanged.
            </p>
          </>
        )}
        {validation && (
          <p id="lp-addition-validation" role="alert">
            {validation}
          </p>
        )}
        {error && <p role="alert">{error}</p>}
        <div className="lp-addition-actions">
          <button type="submit" className="lp-addition-save">
            {draft.step === "write" ? "Review addition" : action}
          </button>
          <button type="button" onClick={onClose}>
            Keep for later
          </button>
        </div>
      </form>
    </section>
  );
}

export function LocalAdditionDetail({
  item,
  children,
  goals,
  versionId,
  attachmentCurrent,
  backLabel,
  onBack,
  onEdit,
  onRemove,
  onOpen,
  onAdd,
  onOpenGoal,
}: {
  item: LocalAddition;
  children: LocalAddition[];
  goals: GoalChoice[];
  versionId: string;
  attachmentCurrent: boolean;
  backLabel: string;
  onBack: () => void;
  onEdit: () => void;
  onRemove: () => void;
  onOpen: (id: string) => void;
  onAdd: () => void;
  onOpenGoal: (key: string) => void;
}) {
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    heading.current?.focus({ preventScroll: true });
    if (window.innerWidth <= 760)
      heading.current?.scrollIntoView?.({ block: "start" });
  }, [item.id]);
  const title = additionTitle(item.text);
  const linked = goals.find((goal) => goal.id === item.linked_goal_id);
  return (
    <section aria-label="Your addition" className="lp-local-detail">
      <button className="lp-back" onClick={onBack}>
        ← Back to {backLabel}
      </button>
      <h2 ref={heading} id="lp-local-detail-heading" tabIndex={-1}>
        {title}
      </h2>
      <p className="lp-local-state">
        {item.kind === "requirement"
          ? "Requirement · Not assessed"
          : item.kind === "action"
            ? "Action idea · Nobody assigned"
            : `${item.relation === "required" ? "Required" : "Helpful"} supporting goal · ${item.linked_goal_id ? "Proposed link" : "Local draft"}`}
      </p>
      {title !== item.text && (
        <p className="lp-addition-wording">{item.text}</p>
      )}
      <small>Saved in this browser</small>
      {item.goal_version_id !== versionId && (
        <p className="lp-addition-effect">
          The goal definition changed since this was added. Review whether the
          wording still fits.
        </p>
      )}
      {item.attachment && (
        <p className="lp-addition-effect">
          {attachmentCurrent ? "Supports: " : "Previous assessment item: "}
          {item.attachment.label}
          {!attachmentCurrent &&
            ". Review its fit before linking it to a current item."}
        </p>
      )}
      {linked ? (
        <p>
          <a
            href={"/?goal=" + linked.key}
            onClick={(event) => {
              if (
                !event.metaKey &&
                !event.ctrlKey &&
                !event.shiftKey &&
                !event.altKey
              ) {
                event.preventDefault();
                onOpenGoal(linked.key);
              }
            }}
          >
            Open {linked.title}
          </a>
        </p>
      ) : item.kind === "goal" && item.linked_goal_id ? (
        <p className="lp-addition-effect">
          Linked goal unavailable · saved link preserved. Edit this addition to
          choose another goal.
        </p>
      ) : item.kind === "goal" ? (
        <p className="lp-addition-effect">
          This goal draft has no assessment yet. Completing its items does not
          automatically complete the parent goal.
        </p>
      ) : null}
      {children.length > 0 && (
        <div className="lp-local-children">
          <h3>
            {item.kind === "goal" && !item.linked_goal_id
              ? "What this goal draft needs"
              : "Your supporting additions"}
          </h3>
          {children.map((child) => (
            <button key={child.id} onClick={() => onOpen(child.id)}>
              <span>{additionTitle(child.text)}</span>
              <small>
                {child.kind === "goal" ? `${child.relation} goal` : child.kind}
              </small>
            </button>
          ))}
        </div>
      )}
      {item.kind !== "action" && !item.linked_goal_id && (
        <button className="lp-draft-trigger" onClick={onAdd}>
          {item.kind === "goal"
            ? "Add to this goal draft"
            : "Add supporting work"}
        </button>
      )}
      <div className="lp-local-tools">
        <button onClick={onEdit}>Edit addition</button>
        <button onClick={onRemove}>Remove from this goal</button>
      </div>
      {children.length > 0 && (
        <small>
          Removing this also hides its nested additions. Restore it under
          Removed additions.
        </small>
      )}
      {item.history.length > 0 && (
        <details>
          <summary>Earlier wording</summary>
          {item.history.map((record, index) => (
            <p className="lp-addition-wording" key={index}>
              {record.text}
            </p>
          ))}
        </details>
      )}
    </section>
  );
}
