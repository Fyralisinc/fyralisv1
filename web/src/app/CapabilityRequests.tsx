import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  operationApi,
  pendingOperation,
  sendOperation,
  type OperationRequest,
  type Terms,
} from "../api/capabilityRequests";
import "../design/capability-requests.css";
import { WorkReceipt } from "./WorkReceipt";
const label = (value: string) => value.replaceAll("_", " ");
const localTime = (value: string) => new Date(value).toLocaleString();
const iso = (value: FormDataEntryValue | null) =>
  new Date(String(value)).toISOString();
const value = (form: FormData, key: string) =>
  String(form.get(key) ?? "").trim();
const lines = (text: string) =>
  text
    .split("\n")
    .map((x) => x.trim())
    .filter(Boolean);
function Field({
  name,
  title,
  type = "text",
  initial,
  required = true,
}: {
  name: string;
  title: string;
  type?: string;
  initial?: string;
  required?: boolean;
}) {
  return (
    <label>
      {title}
      <input
        name={name}
        type={type}
        defaultValue={initial}
        required={required}
        step={type === "number" ? "any" : undefined}
      />
    </label>
  );
}
export function CapabilityRequests({
  providers,
  actor,
  onUnsavedChange,
}: {
  providers: { object_id: string; name: string }[];
  actor: string;
  onUnsavedChange?: (unsaved: boolean) => void;
}) {
  const client = useQueryClient();
  const [unsaved, setUnsaved] = useState(false);
  const [pendingNavigation, setPendingNavigation] = useState<() => void>();
  const lastEdited = useRef<HTMLElement | null>(null);
  const changedForms = useRef(new Set<HTMLFormElement>());
  const formBaselines = useRef(new WeakMap<HTMLFormElement, string>());
  const snapshot = (form: HTMLFormElement) =>
    JSON.stringify([...new FormData(form).entries()]);
  const rememberForm = (event: React.FocusEvent<HTMLElement>) => {
    const form = (event.target as HTMLElement).closest("form");
    if (form && !formBaselines.current.has(form))
      formBaselines.current.set(form, snapshot(form));
  };
  const trackWriting = (event: React.FormEvent<HTMLElement>) => {
    const form = (event.target as HTMLElement).closest("form");
    if (!form) return;
    lastEdited.current = event.target as HTMLElement;
    if (snapshot(form) === formBaselines.current.get(form))
      changedForms.current.delete(form);
    else changedForms.current.add(form);
    setUnsaved(changedForms.current.size > 0);
  };
  const navigate = (change: () => void) => {
    if (unsaved) setPendingNavigation(() => change);
    else change();
  };
  useEffect(() => {
    onUnsavedChange?.(unsaved);
    return () => onUnsavedChange?.(false);
  }, [unsaved, onUnsavedChange]);
  useEffect(() => {
    if (!unsaved) setPendingNavigation(undefined);
  }, [unsaved]);
  useEffect(() => {
    if (!unsaved) return;
    const protect = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = "";
    };
    window.addEventListener("beforeunload", protect);
    return () => window.removeEventListener("beforeunload", protect);
  }, [unsaved]);
  const [provider, setProvider] = useState(providers[0]?.object_id ?? "");
  const [selected, setSelected] = useState<string>();
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [pending, setPending] = useState(() => pendingOperation(actor));
  const records = useQuery({
    queryKey: ["operations", actor, provider],
    queryFn: () => operationApi.list(provider),
    enabled: !!provider,
  });
  const catalog = useQuery({
    queryKey: ["capabilityChoices", actor, provider],
    queryFn: () => operationApi.catalog(provider),
    enabled: !!provider,
  });
  const detail = useQuery({
    queryKey: ["operation", actor, selected],
    queryFn: () => operationApi.detail(selected!),
    enabled: !!selected,
  });
  const [source, setSource] = useState<{
    content: string;
    source_locator: string;
    recorded_at: string;
  }>();
  const [history, setHistory] = useState<OperationRequest[]>();
  const refresh = async () => {
    await Promise.all([
      client.invalidateQueries({ queryKey: ["operations", actor] }),
      client.invalidateQueries({ queryKey: ["operation", actor] }),
      client.invalidateQueries({ queryKey: ["capabilityChoices", actor] }),
    ]);
  };
  const submit = async (
    path: string,
    body: Record<string, unknown>,
    retry = false,
  ) => {
    setBusy(true);
    setError("");
    try {
      const result = await sendOperation(actor, { path, body }, retry);
      setSelected(result.request.request_id);
      setCreating(false);
      await refresh();
      return true;
    } catch (e) {
      setError(
        e instanceof Error
          ? e.message
          : "The command could not be completed. Reload the request before correcting it.",
      );
      return false;
    } finally {
      setBusy(false);
      setPending(pendingOperation(actor));
    }
  };
  const command = (action: string, payload: Record<string, unknown> = {}) =>
    selected && detail.data
      ? submit(`/capability-requests/${selected}/commands`, {
          command_id: crypto.randomUUID(),
          expected_version: detail.data.request.version,
          action,
          ...payload,
        })
      : Promise.resolve(false);
  const review = (action: string, payload: Record<string, unknown> = {}) =>
    selected && detail.data
      ? submit(`/capability-requests/${selected}/${action}`, {
          command_id: crypto.randomUUID(),
          expected_version: detail.data.request.version,
          ...payload,
        })
      : Promise.resolve(false);
  const terms = (form: FormData): Terms => {
    const chosen = catalog.data?.items.find(
      (c) => c.record.capability_id === value(form, "capability"),
    )?.record;
    if (!chosen) throw new Error("Choose an available capability.");
    return {
      capability: {
        capability_id: chosen.capability_id,
        version: chosen.version,
      },
      provider_object_id: provider,
      outcome: value(form, "outcome"),
      quantity: value(form, "quantity"),
      unit: value(form, "unit"),
      destination: value(form, "destination"),
      specification: value(form, "specification"),
      deliver_by: value(form, "deliver_by")
        ? iso(form.get("deliver_by"))
        : null,
      acceptance_criteria: lines(value(form, "criteria")),
    };
  };
  const onForm = async (
    event: React.FormEvent<HTMLFormElement>,
    run: (form: FormData) => Promise<boolean> | undefined,
  ) => {
    event.preventDefault();
    const form = event.currentTarget;
    const submitted = new FormData(form);
    const submittedSnapshot = JSON.stringify([...submitted.entries()]);
    try {
      if (await run(submitted)) {
        changedForms.current.delete(form);
        formBaselines.current.set(form, submittedSnapshot);
        setUnsaved(changedForms.current.size > 0);
      }
    } catch (e) {
      setError((e as Error).message);
    }
  };
  const r = detail.data?.request;
  const roles = detail.data?.roles ?? records.data?.roles ?? [];
  const terminal = r && ["fulfilled", "failed", "cancelled"].includes(r.status);
  const names = detail.data?.names ?? {};
  return (
    <main
      className="capability-workspace"
      onFocusCapture={rememberForm}
      onChangeCapture={trackWriting}
    >
      <header>
        <div>
          <h1>Work requests</h1>
          <p>Agree on what will be delivered and how you’ll accept it.</p>
        </div>
        <label>
          Provider
          <select
            aria-label="Provider"
            value={provider}
            disabled={busy}
            onChange={(e) => {
              const next = e.target.value;
              navigate(() => {
                setProvider(next);
                setSelected(undefined);
                setCreating(false);
              });
            }}
          >
            {providers.map((p) => (
              <option key={p.object_id} value={p.object_id}>
                {p.name}
              </option>
            ))}
          </select>
        </label>
      </header>
      {pendingNavigation && (
        <aside className="request-unsaved" role="alert">
          <p>You have unsaved changes to this request.</p>
          <button
            onClick={() => {
              setPendingNavigation(undefined);
              if (lastEdited.current?.isConnected) lastEdited.current.focus();
            }}
          >
            Keep editing
          </button>
          <button
            onClick={() => {
              changedForms.current.clear();
              formBaselines.current = new WeakMap();
              setUnsaved(false);
              setPendingNavigation(undefined);
              pendingNavigation();
            }}
          >
            Discard changes and switch
          </button>
        </aside>
      )}
      {records.data && (
        <p>
          Signed in as {records.data.actor_name} ·{" "}
          {roles.map(label).join(", ") || "read access"}
        </p>
      )}
      {error && (
        <p role="alert" className="local-error">
          {error}{" "}
          <button onClick={() => void refresh()}>Reload current records</button>
        </p>
      )}
      {pending && (
        <aside role="status">
          <strong>A command is awaiting confirmation.</strong>
          <p>
            Retry sends the same saved command. It cannot create a second
            commitment or repeat a completed review.
          </p>
          <button
            disabled={busy}
            onClick={() => void submit(pending.path, pending.body, true)}
          >
            Retry saved command
          </button>
        </aside>
      )}
      {(records.isError || catalog.isError || detail.isError) && (
        <p role="alert">
          Records could not be loaded.{" "}
          <button onClick={() => void refresh()}>Retry loading</button>
        </p>
      )}
      <div className="operation-layout">
        <aside>
          <button
            disabled={!roles.includes("request") || busy || !!pending}
            onClick={() => {
              if (creating) return;
              navigate(() => {
                setCreating(true);
                setSelected(undefined);
                setSource(undefined);
                setHistory(undefined);
              });
            }}
          >
            New request
          </button>
          {records.isFetching && <p>Loading requests…</p>}
          {records.data?.items.length === 0 && <p>No requests yet.</p>}
          {records.data?.items.map((item) => (
            <button
              className={selected === item.request_id ? "selected" : ""}
              key={item.request_id}
              disabled={busy}
              onClick={() => {
                if (selected === item.request_id && !creating) return;
                navigate(() => {
                  setSelected(item.request_id);
                  setCreating(false);
                  setSource(undefined);
                  setHistory(undefined);
                });
              }}
            >
              <strong>{item.terms.outcome}</strong>
              <small>
                {item.terms.quantity} {item.terms.unit} · {label(item.status)}
              </small>
            </button>
          ))}
        </aside>
        <section aria-label="Request details" aria-busy={busy}>
          <fieldset
            className="request-editing-scope"
            disabled={busy}
            aria-label="Current work request"
          >
            {creating && (
              <form
                onSubmit={(e) =>
                  onForm(e, (f) =>
                    submit("/capability-requests", {
                      command_id: crypto.randomUUID(),
                      terms: terms(f),
                    }),
                  )
                }
              >
                <h2>Define a request</h2>
                <TermsFields choices={catalog.data?.items ?? []} />
                <button disabled={busy || !!pending}>Create request</button>
              </form>
            )}
            {!creating && !r && (
              <p>
                Select a request or create one from the company’s evidenced
                capabilities.
              </p>
            )}
            {!creating && r && detail.data && (
              <>
                <h2>{r.terms.outcome}</h2>
                <p>
                  <strong>{label(r.status)}</strong> · revision {r.version}
                </p>
                <p>
                  {r.terms.quantity} {r.terms.unit} · {r.terms.specification} ·{" "}
                  {r.terms.destination}
                </p>
                <p>
                  Requested by{" "}
                  {names[r.requester_object_id] ?? "authorized requester"}; due{" "}
                  {r.terms.deliver_by
                    ? localTime(r.terms.deliver_by)
                    : "Unknown — human confirmation required before commitment"}
                  .
                </p>
                <ul>
                  {r.terms.acceptance_criteria.map((c) => (
                    <li key={c}>{c}</li>
                  ))}
                </ul>
                {r.last_reason && <p>{r.last_reason}</p>}
                <ReviewCard title="Feasibility" review={r.assessment} />
                {r.assessment?.human_question && (
                  <aside>
                    <h3>
                      Question for{" "}
                      {names[r.assessment.human_question.recipient_object_id] ??
                        "the named person"}
                    </h3>
                    <p>{r.assessment.human_question.question}</p>
                    <p>{r.assessment.human_question.routing_reason}</p>
                    {actor ===
                      r.assessment.human_question.recipient_object_id &&
                      !terminal && (
                        <form
                          onSubmit={(e) =>
                            onForm(e, (f) =>
                              review("answer", {
                                response_text: value(f, "answer"),
                              }),
                            )
                          }
                        >
                          <label>
                            Your answer or transcription
                            <textarea
                              name="answer"
                              required
                              maxLength={20000}
                            />
                          </label>
                          <button disabled={busy || !!pending}>
                            Submit answer and reassess
                          </button>
                        </form>
                      )}
                  </aside>
                )}
                {!terminal &&
                  roles.includes("plan") &&
                  !["in_progress", "awaiting_acceptance"].includes(
                    r.status,
                  ) && (
                    <button
                      disabled={busy || !!pending}
                      onClick={() => void review("assess")}
                    >
                      Assess current request
                    </button>
                  )}
                {!terminal &&
                  !r.commitment &&
                  roles.includes("request") &&
                  r.requester_object_id === actor && (
                    <details>
                      <summary>Revise request terms</summary>
                      <form
                        onSubmit={(e) =>
                          onForm(e, (f) =>
                            command("revise", { terms: terms(f) }),
                          )
                        }
                      >
                        <TermsFields
                          initial={r.terms}
                          choices={catalog.data?.items ?? []}
                        />
                        <button disabled={busy || !!pending}>
                          Save revised terms
                        </button>
                      </form>
                    </details>
                  )}
                {!terminal &&
                  roles.includes("plan") &&
                  ["ready", "needs_reconfirmation", "committed"].includes(
                    r.status,
                  ) &&
                  r.assessment && (
                    <details open>
                      <summary>Commit to delivery</summary>
                      <form
                        onSubmit={(e) =>
                          onForm(e, (f) =>
                            command("commit", {
                              commitment: {
                                assessment_run_id:
                                  r.assessment!.learning_run_id,
                                capability: r.assessment!.assessment.capability,
                                promised_by: iso(f.get("promised")),
                                reservation_reference: value(f, "reservation"),
                                inventory_evidence_ids: f.getAll("inventory"),
                                resources: [
                                  {
                                    resource_object_id: value(f, "resource"),
                                    starts_at: iso(f.get("start")),
                                    ends_at: iso(f.get("end")),
                                  },
                                ],
                              },
                            }),
                          )
                        }
                      >
                        <p>
                          Confirm the real stock reservation and exclusive
                          resource booking. Fyralis checks overlapping declared
                          bookings; the planner checks stock sufficiency.
                        </p>
                        <Field
                          name="reservation"
                          title="Stock / scheduling reservation reference"
                        />
                        <Field
                          name="promised"
                          title="Promised delivery by (your local time)"
                          type="datetime-local"
                        />
                        <label>
                          Inventory evidence
                          <select name="inventory" multiple required>
                            {detail.data.sources.map((s) => (
                              <option key={s.evidence_id} value={s.evidence_id}>
                                {s.label}
                              </option>
                            ))}
                          </select>
                        </label>
                        <label>
                          Exclusive resource
                          <select name="resource" required>
                            <option value="">Choose resource</option>
                            {detail.data.resources.map((x) => (
                              <option key={x.object_id} value={x.object_id}>
                                {x.name}
                              </option>
                            ))}
                          </select>
                        </label>
                        <Field
                          name="start"
                          title="Booking starts (your local time)"
                          type="datetime-local"
                        />
                        <Field
                          name="end"
                          title="Booking ends (your local time)"
                          type="datetime-local"
                        />
                        <button disabled={busy || !!pending}>
                          Confirm human commitment
                        </button>
                      </form>
                    </details>
                  )}
                {r.commitment && (
                  <p>
                    Committed by{" "}
                    {names[r.commitment.actor_object_id] ??
                      "authorized planner"}{" "}
                    · promised {localTime(r.commitment.promised_by)} ·{" "}
                    {r.commitment.reservation_reference}
                  </p>
                )}
                {r.status === "committed" && roles.includes("execute") && (
                  <button
                    disabled={busy || !!pending}
                    onClick={() => void command("start")}
                  >
                    Record work started
                  </button>
                )}
                {!terminal && detail.data.work_available && (
                  <section aria-label="Request execution">
                    {r.status === "needs_information" &&
                      roles.includes("plan") && (
                        <button
                          disabled={busy || !!pending}
                          onClick={() =>
                            void review("work", { purpose: "gap" })
                          }
                        >
                          Gather the missing information
                        </button>
                      )}
                    {r.status === "in_progress" &&
                      roles.includes("execute") && (
                        <button
                          disabled={busy || !!pending}
                          onClick={() =>
                            void review("work", { purpose: "fulfillment" })
                          }
                        >
                          Execute the committed request
                        </button>
                      )}
                    <button onClick={() => void refresh()}>
                      Refresh work and answers
                    </button>
                  </section>
                )}
                {detail.data.work?.map((work) => (
                  <div key={work.request.command_id}>
                    <WorkReceipt initial={work} />
                    {work.inputs
                      .filter((i) => i.kind === "evidence")
                      .map((i, index) => (
                        <button
                          key={i.reference}
                          onClick={() => {
                            void operationApi
                              .workSource(
                                r.request_id,
                                work.request.command_id,
                                i.reference,
                              )
                              .then(setSource)
                              .catch((e) => setError(String(e)));
                          }}
                        >
                          Read captured original {index + 1}
                        </button>
                      ))}
                    {!terminal &&
                      roles.includes("plan") &&
                      work.inputs.some((i) => i.kind === "evidence") && (
                        <form
                          onSubmit={(e) =>
                            onForm(e, (f) =>
                              review("work-learn", {
                                work_id: work.request.command_id,
                                evidence_id: value(f, "work_evidence"),
                              }),
                            )
                          }
                        >
                          <label>
                            Original answer to learn from
                            <select name="work_evidence" required>
                              <option value="">Select captured evidence</option>
                              {work.inputs
                                .filter((i) => i.kind === "evidence")
                                .map((i, index) => (
                                  <option key={i.reference} value={i.reference}>
                                    Captured original {index + 1}
                                  </option>
                                ))}
                            </select>
                          </label>
                          <button disabled={busy || !!pending}>
                            Learn and reassess this request
                          </button>
                        </form>
                      )}
                  </div>
                ))}
                {r.report && (
                  <article>
                    <h3>Latest reported delivery</h3>
                    <p>
                      {r.report.quantity} {r.report.unit} · observed{" "}
                      {localTime(r.report.observed_at)} ·{" "}
                      {names[r.report.actor_object_id] ?? "authorized operator"}
                    </p>
                    <p>{r.report.note}</p>
                    <p>
                      {r.report.completed
                        ? "Completion reported; acceptance is separate."
                        : "Partial progress reported."}
                    </p>
                  </article>
                )}
                {["in_progress", "awaiting_acceptance"].includes(r.status) &&
                  roles.includes("execute") && (
                    <form
                      onSubmit={(e) =>
                        onForm(e, (f) =>
                          command("report", {
                            report: {
                              quantity: value(f, "quantity"),
                              unit: r.terms.unit,
                              observed_at: iso(f.get("observed")),
                              completed: f.has("completed"),
                              note: value(f, "report"),
                              ...(f.has("correct")
                                ? {
                                    corrects_evidence_id: r.report?.evidence_id,
                                  }
                                : {}),
                            },
                          }),
                        )
                      }
                    >
                      <h3>Report cumulative delivery</h3>
                      <Field
                        name="quantity"
                        title={`Total delivered (${r.terms.unit})`}
                        type="number"
                      />
                      <Field
                        name="observed"
                        title="Observed at (your local time)"
                        type="datetime-local"
                      />
                      <label>
                        What happened / paper or voice reference
                        <textarea name="report" required maxLength={2000} />
                      </label>
                      <label>
                        <input name="completed" type="checkbox" /> Completion
                        reported
                      </label>
                      {r.report && (
                        <label>
                          <input name="correct" type="checkbox" /> Correct the
                          latest report; preserve its history
                        </label>
                      )}
                      <button disabled={busy || !!pending}>
                        Save delivery report
                      </button>
                    </form>
                  )}
                {r.status === "awaiting_acceptance" &&
                  roles.includes("accept") &&
                  r.report && (
                    <form
                      onSubmit={(e) =>
                        onForm(e, (f) =>
                          command("accept", {
                            acceptance: {
                              report_evidence_id: r.report!.evidence_id,
                              confirmed_criteria: f.getAll("criterion"),
                              destination_confirmed: f.has("destination"),
                              specification_confirmed: f.has("specification"),
                              note: value(f, "acceptance"),
                            },
                          }),
                        )
                      }
                    >
                      <h3>Accept the result</h3>
                      {r.terms.acceptance_criteria.map((c) => (
                        <label key={c}>
                          <input
                            name="criterion"
                            value={c}
                            type="checkbox"
                            required
                          />
                          {c}
                        </label>
                      ))}
                      <label>
                        <input name="destination" type="checkbox" required />{" "}
                        Correct destination
                      </label>
                      <label>
                        <input name="specification" type="checkbox" required />{" "}
                        Agreed specification met
                      </label>
                      <Field name="acceptance" title="Acceptance note" />
                      <button disabled={busy || !!pending}>
                        Accept this exact delivery report
                      </button>
                    </form>
                  )}
                {r.acceptance && (
                  <p>
                    Accepted by{" "}
                    {names[r.acceptance.actor_object_id] ??
                      "authorized acceptor"}
                    : {r.acceptance.note}
                  </p>
                )}
                {!terminal &&
                  (roles.includes("plan") ||
                    (r.status === "awaiting_acceptance" &&
                      roles.includes("accept")) ||
                    (!r.commitment && r.requester_object_id === actor)) && (
                    <form
                      onSubmit={(e) =>
                        onForm(e, (f) =>
                          command(value(f, "action"), {
                            reason: value(f, "reason"),
                          }),
                        )
                      }
                    >
                      <h3>Exception or withdrawal</h3>
                      <label>
                        Action
                        <select name="action" required>
                          <option value="">Choose action</option>
                          {r.status === "awaiting_acceptance" &&
                            roles.includes("accept") && (
                              <option value="reject">
                                Reject completion / request rework
                              </option>
                            )}
                          {roles.includes("plan") && (
                            <option value="fail">Record failure</option>
                          )}
                          {(roles.includes("plan") ||
                            (!r.commitment &&
                              r.requester_object_id === actor)) && (
                            <option value="cancel">Cancel request</option>
                          )}
                        </select>
                      </label>
                      <Field name="reason" title="Reason" />
                      <button disabled={busy || !!pending}>
                        Record exception
                      </button>
                    </form>
                  )}
                {roles.length > 0 && (
                  <details>
                    <summary>Add information from a person or record</summary>
                    <form
                      onSubmit={(e) =>
                        onForm(e, (f) =>
                          command("note", {
                            note: {
                              text: value(f, "text"),
                              reference: value(f, "reference"),
                              observed_at: iso(f.get("observed")),
                            },
                          }),
                        )
                      }
                    >
                      <label>
                        Attributed information
                        <textarea name="text" required maxLength={2000} />
                      </label>
                      <Field
                        name="reference"
                        title="Person / paper / voice recording reference"
                      />
                      <Field
                        name="observed"
                        title="Observed at (your local time)"
                        type="datetime-local"
                      />
                      <button disabled={busy || !!pending}>
                        Save attributed information
                      </button>
                    </form>
                  </details>
                )}
                {roles.includes("plan") && (
                  <form
                    onSubmit={(e) =>
                      onForm(e, (f) =>
                        review("learn", { evidence_id: value(f, "evidence") }),
                      )
                    }
                  >
                    <h3>Learn and reassess</h3>
                    <p>
                      Select this request’s saved note, delivery or acceptance
                      report. Learning keeps attributed reports separate from
                      independently verified performance.
                    </p>
                    <label>
                      Original evidence
                      <select name="evidence" required>
                        <option value="">Choose a source</option>
                        {detail.data.sources
                          .filter((s) => r.evidence_ids.includes(s.evidence_id))
                          .map((s) => (
                            <option key={s.evidence_id} value={s.evidence_id}>
                              {s.label}
                            </option>
                          ))}
                      </select>
                    </label>
                    <button disabled={busy || !!pending}>
                      Ingest evidence and reassess
                    </button>
                  </form>
                )}
                <ReviewCard title="Outcome learning" review={r.feedback} />
                <details>
                  <summary>Original evidence and history</summary>
                  {detail.data.sources.map((s) => (
                    <button
                      key={s.evidence_id}
                      onClick={() =>
                        void operationApi
                          .source(r.request_id, s.evidence_id)
                          .then(setSource)
                          .catch((e) => setError(e.message))
                      }
                    >
                      {s.label}
                    </button>
                  ))}
                  <button
                    onClick={() =>
                      void operationApi
                        .history(r.request_id)
                        .then((h) => setHistory(h.items))
                        .catch((e) => setError(e.message))
                    }
                  >
                    Read version history
                  </button>
                  {history && (
                    <ol>
                      {history.map((h) => (
                        <li key={h.version}>
                          Revision {h.version}: {label(h.status)}
                          {h.report
                            ? ` · ${h.report.quantity} ${h.report.unit}`
                            : ""}
                        </li>
                      ))}
                    </ol>
                  )}
                </details>
              </>
            )}
            {source && (
              <article className="operation-source">
                <h3>Original source</h3>
                <p>
                  {source.source_locator} · recorded{" "}
                  {localTime(source.recorded_at)}
                </p>
                <pre>{source.content}</pre>
                <button onClick={() => setSource(undefined)}>
                  Close source
                </button>
              </article>
            )}
          </fieldset>
        </section>
      </div>
    </main>
  );
}
function ReviewCard({
  title,
  review,
}: {
  title: string;
  review: OperationRequest["assessment"];
}) {
  return review ? (
    <article>
      <h3>
        {title}: {label(review.assessment.status)}
      </h3>
      <p>{review.assessment.summary}</p>
      {review.assessment.missing_conditions.length > 0 && (
        <ul>
          {review.assessment.missing_conditions.map((c) => (
            <li key={c}>{c}</li>
          ))}
        </ul>
      )}
    </article>
  ) : null;
}
function TermsFields({
  choices,
  initial,
}: {
  choices: {
    record: {
      capability_id: string;
      status: string;
      definition: { name: string };
    };
    needs_review: boolean;
  }[];
  initial?: Terms;
}) {
  return (
    <>
      <label>
        Capability
        <select
          name="capability"
          required
          defaultValue={initial?.capability.capability_id}
        >
          <option value="">Choose capability</option>
          {choices
            .filter((c) => c.record.status === "active")
            .map((c) => (
              <option
                key={c.record.capability_id}
                value={c.record.capability_id}
              >
                {c.record.definition.name}
                {c.needs_review ? " (needs review)" : ""}
              </option>
            ))}
        </select>
      </label>
      {choices.length === 0 && (
        <p>
          No evidenced capabilities yet. Ingest company records and run native
          Learning before creating a request.
        </p>
      )}
      <Field
        name="outcome"
        title="Requested outcome"
        initial={initial?.outcome}
      />
      <Field
        name="quantity"
        title="Quantity"
        type="number"
        initial={initial?.quantity}
      />
      <Field name="unit" title="Exact unit" initial={initial?.unit} />
      <Field
        name="destination"
        title="Destination"
        initial={initial?.destination}
      />
      <Field
        name="specification"
        title="Specification"
        initial={initial?.specification}
      />
      <Field
        name="deliver_by"
        title="Delivery deadline (your local time; leave blank if unknown)"
        type="datetime-local"
        required={false}
        initial={
          initial?.deliver_by
            ? new Date(
                new Date(initial.deliver_by).getTime() -
                  new Date(initial.deliver_by).getTimezoneOffset() * 60000,
              )
                .toISOString()
                .slice(0, 16)
            : undefined
        }
      />
      <label>
        Acceptance criteria (one per line)
        <textarea
          name="criteria"
          required
          defaultValue={initial?.acceptance_criteria.join("\n")}
        />
      </label>
    </>
  );
}
