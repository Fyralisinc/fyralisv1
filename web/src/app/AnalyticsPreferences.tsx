import type { FormEvent } from "react";
import { useState } from "react";
import type {
  AnalyticsFinding,
  AnalyticsPreferences,
  PreferenceEdit,
} from "../api/analytics";
import { fromKathmandu, inKathmandu } from "./AnalyticsImport";

export function Watchlist({
  preferences,
  pending,
  onEdit,
}: {
  preferences: AnalyticsPreferences;
  pending: boolean;
  onEdit: (change: PreferenceEdit) => void;
}) {
  const [preset, choosePreset] = useState("");
  const [threshold, setThreshold] = useState("");
  const catalogEntry = preferences.presets.find(
    (entry) => entry.preset === preset,
  );
  const measures =
    catalogEntry?.units ?? (catalogEntry?.unit ? [catalogEntry.unit] : []);

  function watch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!catalogEntry || pending) return;
    const form = new FormData(event.currentTarget);
    const cutoff = threshold.trim();
    const unit = String(form.get("unit") ?? "") || measures[0];
    onEdit({
      operation: "watch",
      preset,
      threshold: cutoff || null,
      unit: cutoff ? unit : undefined,
    });
  }

  return (
    <section className="analytics-watchlist" aria-label="Personal watchlist">
      <h2>Watchlist</h2>
      {preferences.watchlist.length ? (
        <ul>
          {preferences.watchlist.map((item) => (
            <li key={item.preset}>
              <span>
                {preferences.presets.find(
                  (entry) => entry.preset === item.preset,
                )?.label ?? item.preset}
              </span>
              <span>
                {item.threshold === null
                  ? "Any open finding"
                  : [item.threshold, item.unit].filter(Boolean).join(" ")}
                {" · "}
                {item.matching_findings.length}{" "}
                {item.matching_findings.length === 1 ? "match" : "matches"}
              </span>
              <button
                aria-label={`Remove ${preferences.presets.find((entry) => entry.preset === item.preset)?.label ?? item.preset} watch`}
                className="analytics-secondary"
                type="button"
                disabled={pending}
                onClick={() =>
                  onEdit({ operation: "unwatch", preset: item.preset })
                }
              >
                Remove
              </button>
            </li>
          ))}
        </ul>
      ) : (
        <p className="analytics-support">No watches saved.</p>
      )}
      <form onSubmit={watch}>
        <fieldset disabled={pending}>
          <legend>Add or update a watch</legend>
          <div className="analytics-form-fields">
            <label>
              Monitor preset
              <select
                value={preset}
                onChange={(event) => {
                  choosePreset(event.target.value);
                  setThreshold("");
                }}
                required
              >
                <option value="">Choose a preset</option>
                {preferences.presets.map((entry) => (
                  <option key={entry.preset} value={entry.preset}>
                    {entry.label}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Optional threshold
              {measures.length === 1 ? ` (${measures[0]})` : ""}
              <input
                value={threshold}
                onChange={(event) => setThreshold(event.target.value)}
                inputMode="decimal"
              />
            </label>
            {measures.length > 1 && (
              <label>
                Threshold unit
                <select
                  key={preset}
                  name="unit"
                  required={Boolean(threshold.trim())}
                >
                  <option value="">Choose a unit</option>
                  {measures.map((unit) => (
                    <option key={unit}>{unit}</option>
                  ))}
                </select>
              </label>
            )}
            <button
              className="analytics-secondary"
              type="submit"
              disabled={!preset}
            >
              Save watch
            </button>
          </div>
        </fieldset>
      </form>
    </section>
  );
}

export function FindingActions({
  finding,
  saved,
  pending,
  onEdit,
}: {
  finding: AnalyticsFinding;
  saved?: AnalyticsPreferences["findings"][number];
  pending: boolean;
  onEdit: (change: PreferenceEdit) => void;
}) {
  function updateNote(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const note = String(
      new FormData(event.currentTarget).get("note") ?? "",
    ).trim();
    onEdit({
      operation: "note",
      finding_id: finding.finding_id,
      note: note || null,
    });
  }

  function schedule(
    event: FormEvent<HTMLFormElement>,
    operation: "snooze" | "remind",
  ) {
    event.preventDefault();
    const text = String(
      new FormData(event.currentTarget).get("local-time") ?? "",
    );
    const time = text ? fromKathmandu(text) : null;
    const finding_id = finding.finding_id;
    onEdit(
      operation === "snooze"
        ? { operation, finding_id, until: time }
        : { operation, finding_id, at: time },
    );
  }

  return (
    <details className="analytics-finding-actions">
      <summary>Personal note, snooze or reminder</summary>
      {saved?.due && <p role="status">Reminder due</p>}
      <form onSubmit={updateNote}>
        <fieldset disabled={pending}>
          <legend>Note</legend>
          <label>
            Personal note
            <textarea
              key={saved?.note ?? ""}
              name="note"
              maxLength={1000}
              defaultValue={saved?.note ?? ""}
              rows={2}
            />
          </label>
          <button type="submit" className="analytics-secondary">
            Save note
          </button>
        </fieldset>
      </form>
      <form onSubmit={(event) => schedule(event, "snooze")}>
        <fieldset disabled={pending}>
          <legend>Snooze</legend>
          <label>
            Snooze until (Kathmandu)
            <input
              key={saved?.snoozed_until ?? ""}
              name="local-time"
              type="datetime-local"
              defaultValue={
                saved?.snoozed_until ? inKathmandu(saved.snoozed_until) : ""
              }
            />
          </label>
          <button type="submit" className="analytics-secondary">
            Save snooze
          </button>
        </fieldset>
      </form>
      <form onSubmit={(event) => schedule(event, "remind")}>
        <fieldset disabled={pending}>
          <legend>Reminder</legend>
          <label>
            Remind at (Kathmandu)
            <input
              key={saved?.remind_at ?? ""}
              name="local-time"
              type="datetime-local"
              defaultValue={
                saved?.remind_at ? inKathmandu(saved.remind_at) : ""
              }
            />
          </label>
          <button type="submit" className="analytics-secondary">
            Save reminder
          </button>
        </fieldset>
      </form>
    </details>
  );
}
