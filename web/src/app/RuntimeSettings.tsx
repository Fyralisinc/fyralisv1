import { ProductIcon } from "./ProductIcon";
import { useEffect, useRef, useState } from "react";
import { ApiError } from "../api/client";
import {
  runtimeSettingsApi,
  type RuntimeSettingsDocument,
  type SettingSchema,
} from "../api/runtimeSettings";
import { useDialogFocus } from "./useDialogFocus";
import "../design/draft-recovery.css";
import "../design/runtime-settings.css";

type Changes = Record<string, number | boolean>;
const message = (problem: unknown) =>
  problem instanceof Error
    ? problem.message
    : "Settings could not be confirmed.";
const title = (name: string) => name.replaceAll("_", " ");

export function RuntimeSettingsDialog({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  const ref = useRef<HTMLElement>(null);
  const [document, setDocument] = useState<RuntimeSettingsDocument>();
  const [changes, setChanges] = useState<Changes>({});
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);
  useDialogFocus(ref, open, onClose);
  const load = async () => {
    setBusy(true);
    setError("");
    try {
      const current = await runtimeSettingsApi.read();
      if (alive.current) setDocument(current);
    } catch (problem) {
      if (alive.current) {
        setError(message(problem));
        if (problem instanceof ApiError && [401, 403].includes(problem.status))
          setDocument(undefined);
      }
    } finally {
      if (alive.current) setBusy(false);
    }
  };
  useEffect(() => {
    if (open) void load();
  }, [open]);
  if (!open) return null;

  const field = (
    path: string,
    value: unknown,
    schema: SettingSchema,
    label: string,
  ) => {
    const selected = changes[path] ?? value;
    const active = path
      .split(".")
      .reduce<unknown>(
        (part, key) => (part as Record<string, unknown> | undefined)?.[key],
        document?.active_settings,
      );
    return (
      <label className="runtime-setting" key={path}>
        <span>
          {schema.title ?? title(path.split(".").at(-1)!)}
          {schema.description && <small>{schema.description}</small>}
          <small>
            Active: {String(active)}
            {schema.minimum !== undefined ? ` · minimum ${schema.minimum}` : ""}
            {schema.maximum !== undefined ? ` · maximum ${schema.maximum}` : ""}
          </small>
        </span>
        {typeof value === "boolean" ? (
          <input
            type="checkbox"
            aria-label={label}
            checked={Boolean(selected)}
            disabled={busy}
            onChange={(event) =>
              setChanges((old) => ({
                ...old,
                [path]: event.target.checked,
              }))
            }
          />
        ) : (
          <input
            type="number"
            aria-label={label}
            value={
              typeof selected === "number" && Number.isNaN(selected)
                ? ""
                : (selected as number)
            }
            min={schema.minimum ?? schema.exclusiveMinimum}
            max={schema.maximum}
            step={schema.type === "integer" ? 1 : "any"}
            disabled={busy}
            required
            onChange={(event) => {
              const next = event.target.valueAsNumber;
              setChanges((old) => ({ ...old, [path]: next }));
            }}
          />
        )}
      </label>
    );
  };
  const groups = document && [
    ...["automation", "assimilation", "provider", "learning", "work"].map(
      (name) => {
        const property = document.schema.properties?.[name];
        const schema = property?.$ref
          ? document.schema.$defs?.[property.$ref.split("/").at(-1)!]
          : property;
        const label = (
          {
            automation: "Automatic work",
            assimilation: "Assimilation batches",
            provider: "Model and native limits",
            learning: "Learning frontier",
            work: "Work limits",
          } as Record<string, string>
        )[name];
        return {
          name,
          label,
          values: document.settings[name] as Record<string, unknown>,
          fields: schema?.properties ?? {},
        };
      },
    ),
    ...Object.entries(
      document.settings.semantics as Record<string, Record<string, number>>,
    ).map(([stage, values]) => ({
      name: `semantics.${stage}`,
      label: `${stage === "ask" ? "Ask" : stage[0].toUpperCase() + stage.slice(1)} search and reasoning`,
      values,
      fields: document.semantic_fields,
    })),
  ];
  return (
    <div className="draft-recovery-backdrop">
      <section
        className="draft-recovery runtime-settings"
        role="dialog"
        aria-modal="true"
        aria-label="Pilot settings"
        ref={ref}
        tabIndex={-1}
      >
        <header>
          <div>
            <h2>Pilot settings</h2>
            <p>
              Configure automatic work, search, context and run limits. Saved
              changes apply at the next explicit host startup.
            </p>
          </div>
          <button onClick={onClose} aria-label="Close pilot settings">
            <ProductIcon name="close" size={18} />
          </button>
        </header>
        <p>
          Saving does not start processing, resume paused batches or renew a
          model allowance.
        </p>
        {document && (
          <p>Automatic work: {title(document.automation_status.status)}.</p>
        )}
        {error && <p role="alert">{error}</p>}
        {notice && <p role="status">{notice}</p>}
        {!document && !error && <p role="status">Loading settings…</p>}
        {document?.restart_required && (
          <p role="status">
            Saved revision {document.revision} is pending restart. Active
            revision: {document.active_revision}.
          </p>
        )}
        <form
          onSubmit={async (event) => {
            event.preventDefault();
            if (!document) return;
            setBusy(true);
            setError("");
            setNotice("");
            try {
              const saved = await runtimeSettingsApi.update(
                document.revision,
                changes,
              );
              if (alive.current) {
                setDocument(saved);
                setChanges({});
                setNotice(
                  "Settings saved. Restart the pilot host to apply these defaults. Existing requests retain their original limits.",
                );
              }
            } catch (problem) {
              if (alive.current) setError(message(problem));
            } finally {
              if (alive.current) setBusy(false);
            }
          }}
        >
          {groups?.map((group) => (
            <details key={group.name} open={group.name === "automation"}>
              <summary>{group.label}</summary>
              {Object.entries(group.values).map(([name, value]) =>
                field(
                  `${group.name}.${name}`,
                  value,
                  group.fields[name] ?? {},
                  `${group.label} · ${group.fields[name]?.title ?? title(name)}`,
                ),
              )}
            </details>
          ))}
          <footer>
            <button
              type="submit"
              disabled={
                busy ||
                !Object.keys(changes).length ||
                Object.values(changes).some(
                  (value) =>
                    typeof value === "number" && !Number.isFinite(value),
                )
              }
            >
              {busy ? "Working…" : "Save settings"}
            </button>
            <button type="button" disabled={busy} onClick={() => void load()}>
              Reload current settings
            </button>
          </footer>
        </form>
      </section>
    </div>
  );
}
