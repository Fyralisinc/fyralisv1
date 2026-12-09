import { useId, useState } from "react";

export type PreparationInputs = {
  slots: {
    key: string;
    description?: string | null;
    type: string;
    reference_kind?: string | null;
    required: boolean;
    many?: boolean;
    max_items?: number;
    max_length?: number;
    minimum?: string | null;
    maximum?: string | null;
  }[];
  values: Record<string, unknown>;
  locked_values: Record<string, unknown>;
  unknown_keys: string[];
};
export type PreparationFeedback = {
  status: "needs_clarification" | "denied" | "unavailable";
  message: string;
  slot?: string | null;
  alternatives?: string[];
  inputs?: PreparationInputs | null;
};

// The same native input contract serves workflow, Goal and Request correction. These fields
// serialize literal proposals only; the server still checks identity, bounds and authority.
export function PreparationFields({
  feedback,
  disabled,
  onSubmit,
  draft,
  onDraft,
  submitLabel = "Use these inputs",
}: {
  feedback: PreparationFeedback;
  disabled?: boolean;
  onSubmit: (values: Record<string, unknown>) => void;
  draft?: string;
  onDraft?: (draft: string) => void;
  submitLabel?: string;
}) {
  const inputs = feedback.inputs;
  const formId = useId();
  const [local, setLocal] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const [invalidKey, setInvalidKey] = useState<string>();
  let edited = local;
  if (draft) {
    try {
      const parsed = JSON.parse(draft);
      if (parsed?.inputFields) edited = parsed.inputFields;
    } catch {
      /* Existing prose writing remains intact. */
    }
  }
  const raw = (key: string, many?: boolean) =>
    edited[key] ??
    (inputs?.values[key] === undefined
      ? ""
      : many && Array.isArray(inputs.values[key])
        ? (inputs.values[key] as unknown[]).map(String).join("\n")
        : String(inputs?.values[key]));
  const update = (key: string, value: string) => {
    const next = { ...edited, [key]: value };
    setLocal(next);
    onDraft?.(JSON.stringify({ inputFields: next }));
    setError("");
    setInvalidKey(undefined);
  };
  return (
    <section aria-label="Work inputs">
      <p role="status">{feedback.message}</p>
      {!!feedback.alternatives?.length && (
        <ul
          aria-label={
            feedback.slot
              ? `Current choices for ${feedback.slot.replaceAll("_", " ")}`
              : "Current choices"
          }
        >
          {feedback.alternatives.map((choice) => (
            <li key={choice}>{choice}</li>
          ))}
        </ul>
      )}
      {feedback.status === "needs_clarification" && inputs && (
        <form
          noValidate
          onSubmit={(event) => {
            event.preventDefault();
            if (disabled) return;
            let currentKey: string | undefined;
            try {
              const values: Record<string, unknown> = {};
              for (const slot of inputs.slots) {
                if (Object.hasOwn(inputs.locked_values, slot.key)) continue;
                currentKey = slot.key;
                const label = slot.key.replaceAll("_", " ");
                const text = raw(slot.key, slot.many).trim();
                if (!text && !slot.required) continue;
                if (!text) throw new Error(`Provide ${label}.`);
                const items = slot.many
                  ? text
                      .split(/\r?\n/)
                      .map((s) => s.trim())
                      .filter(Boolean)
                  : [text];
                if (slot.many && items.length > (slot.max_items ?? 64))
                  throw new Error(
                    `Provide at most ${slot.max_items ?? 64} values for ${label}.`,
                  );
                const parsed = items.map((item) => {
                  if (slot.type === "integer") {
                    const numeric = Number(item);
                    if (!Number.isSafeInteger(numeric))
                      throw new Error(`Provide a whole number for ${label}.`);
                    if (slot.minimum != null && numeric < Number(slot.minimum))
                      throw new Error(
                        `Use at least ${slot.minimum} for ${label}.`,
                      );
                    if (slot.maximum != null && numeric > Number(slot.maximum))
                      throw new Error(
                        `Use at most ${slot.maximum} for ${label}.`,
                      );
                    return numeric;
                  }
                  if (slot.type === "boolean") {
                    if (!["true", "false"].includes(item))
                      throw new Error(
                        slot.many
                          ? `Use true or false for each ${label} value.`
                          : `Choose Yes or No for ${label}.`,
                      );
                    return item === "true";
                  }
                  if (
                    slot.type === "string" &&
                    [...item].length > (slot.max_length ?? 4000)
                  )
                    throw new Error(
                      `Use at most ${slot.max_length ?? 4000} characters for ${label}.`,
                    );
                  return item;
                });
                values[slot.key] = slot.many ? parsed : parsed[0];
              }
              setError("");
              setInvalidKey(undefined);
              onSubmit(values);
            } catch (problem) {
              setInvalidKey(currentKey);
              setError(
                problem instanceof Error
                  ? problem.message
                  : "Review the inputs.",
              );
              const control =
                currentKey &&
                event.currentTarget.elements.namedItem(currentKey);
              if (control instanceof HTMLElement) control.focus();
            }
          }}
        >
          {!!inputs.unknown_keys.length && (
            <p>
              The earlier proposal used unrecognized inputs:{" "}
              {inputs.unknown_keys.join(", ")}. Confirm their meaning in the
              named fields below.
            </p>
          )}
          {inputs.slots
            .filter((slot) => !Object.hasOwn(inputs.locked_values, slot.key))
            .map((slot, index) => {
              const labelId = `${formId}-${index}-label`;
              const hintId = `${formId}-${index}-hint`;
              const hints = [
                slot.description,
                slot.type === "reference"
                  ? `Enter a current ${(slot.reference_kind ?? "company reference").replaceAll("_", " ")} name or ID. Access is checked before work starts.`
                  : slot.type === "integer"
                    ? "Use a whole number."
                    : slot.type === "decimal"
                      ? "Use a number, including decimals if needed."
                      : slot.type === "datetime"
                        ? "Include the date, time and time zone, for example 2026-11-09T17:00:00Z."
                        : slot.type === "boolean" && slot.many
                          ? "Use true for Yes or false for No."
                          : undefined,
                slot.minimum != null ? `Minimum: ${slot.minimum}.` : undefined,
                slot.maximum != null ? `Maximum: ${slot.maximum}.` : undefined,
                slot.type === "string"
                  ? `At most ${slot.max_length ?? 4000} characters.`
                  : undefined,
                slot.many
                  ? `One value per line; at most ${slot.max_items ?? 64} values.`
                  : undefined,
              ]
                .filter(Boolean)
                .join(" ");
              const attributes = {
                name: slot.key,
                "aria-labelledby": labelId,
                "aria-describedby": hints ? hintId : undefined,
                "aria-invalid": invalidKey === slot.key || undefined,
                disabled,
                required: slot.required,
              };
              return (
                <label key={slot.key}>
                  <span id={labelId}>
                    {slot.key.replaceAll("_", " ")}
                    {!slot.required ? " (optional)" : ""}
                  </span>
                  {hints && <small id={hintId}>{hints}</small>}
                  {slot.many ? (
                    <textarea
                      {...attributes}
                      value={raw(slot.key, true)}
                      onChange={(event) => update(slot.key, event.target.value)}
                    />
                  ) : slot.type === "boolean" ? (
                    <select
                      {...attributes}
                      value={raw(slot.key)}
                      onChange={(event) => update(slot.key, event.target.value)}
                    >
                      <option value="">Choose</option>
                      <option value="true">Yes</option>
                      <option value="false">No</option>
                    </select>
                  ) : (
                    <input
                      {...attributes}
                      type={slot.type === "integer" ? "number" : "text"}
                      inputMode={
                        slot.type === "decimal" ? "decimal" : undefined
                      }
                      step={slot.type === "integer" ? "1" : undefined}
                      min={slot.minimum ?? undefined}
                      max={slot.maximum ?? undefined}
                      value={raw(slot.key)}
                      onChange={(event) => update(slot.key, event.target.value)}
                    />
                  )}
                </label>
              );
            })}
          {error && <p role="alert">{error}</p>}
          <button disabled={disabled}>{submitLabel}</button>
        </form>
      )}
    </section>
  );
}
