import { useEffect, useState } from "react";
import { loadContext } from "../api/humanReports";
export type ContextSelection = { owner: string; subject: string };
export function HumanContextFields({
  value,
  onChange,
  path = "/human-reports",
  disabled = false,
}: {
  value: ContextSelection;
  onChange: (v: ContextSelection) => void;
  path?: string;
  disabled?: boolean;
}) {
  const [options, setOptions] = useState<Awaited<
    ReturnType<typeof loadContext>
  > | null>(null);
  const [query, setQuery] = useState("");
  const [error, setError] = useState(false);
  const [refresh, setRefresh] = useState(0);
  useEffect(() => {
    let active = true;
    loadContext(path, query, value.subject)
      .then((result) => {
        if (active) {
          setOptions(result);
          setError(false);
        }
      })
      .catch(() => {
        if (active) {
          setOptions(null);
          setError(true);
        }
      });
    return () => {
      active = false;
    };
  }, [path, query, value.subject, refresh]);
  useEffect(() => {
    if (options?.owners.length === 1 && !value.owner)
      onChange({ ...value, owner: options.owners[0].object_id });
  }, [options, value, onChange]);
  return (
    <fieldset disabled={disabled}>
      <legend>Context</legend>
      {error && (
        <p role="alert">
          Context is unavailable.{" "}
          <button type="button" onClick={() => setRefresh((v) => v + 1)}>
            Retry context
          </button>
        </p>
      )}
      <label>
        Reporting scope
        <select
          value={value.owner}
          onChange={(e) => onChange({ ...value, owner: e.target.value })}
        >
          <option value="">Choose a scope</option>
          {options?.owners.map((o) => (
            <option key={o.object_id} value={o.object_id}>
              {o.name}
            </option>
          ))}
        </select>
      </label>
      <label>
        Find a person, process or system (optional)
        <input value={query} onChange={(e) => setQuery(e.target.value)} />
      </label>
      <label>
        Subject
        <select
          value={value.subject}
          onChange={(e) => onChange({ ...value, subject: e.target.value })}
        >
          <option value="">Whole reporting scope</option>
          {options?.subjects.map((o) => (
            <option key={o.object_id} value={o.object_id}>
              {o.name}
            </option>
          ))}
        </select>
      </label>
    </fieldset>
  );
}
