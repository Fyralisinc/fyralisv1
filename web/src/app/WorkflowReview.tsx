import { useEffect, useRef, useState } from "react";
import { ApiError, currentSessionVersion } from "../api/client";
import {
  workflowsApi,
  type WorkflowCommand,
  type WorkflowOperation,
  type WorkflowProjection,
  type WorkflowSource,
} from "../api/workflows";
import type { ArtifactRef } from "../api/work";
import { WorkReceipt } from "./WorkReceipt";
import "../design/workflow-review.css";

const fileKey = (file: ArtifactRef) =>
  `${file.resource_id}:${file.artifact_id}:${file.logical_revision}:${file.sha256}`;
const denied = (problem: unknown) =>
  problem instanceof ApiError && [401, 403, 404].includes(problem.status);
const problemMessage = (problem: unknown) =>
  problem instanceof Error
    ? problem.message
    : "The action could not be confirmed.";
const sourceLabel: Record<WorkflowSource["kind"], string> = {
  instruction: "Your instruction",
  reported_practice: "Reported practice",
  example: "Shared example",
  hypothesis: "Proposed interpretation",
  unknown: "Unconfirmed source",
};
const phaseLabel: Record<WorkflowProjection["phase"], string> = {
  drafting: "Ready to make a plan",
  needs_input: "One thing to clarify",
  review: "Review this proposed method",
  trial: "Trying the reviewed method",
  verification: "Check the result",
  save_review: "Ready for your future-use review",
  promotion: "Saving the reviewed method",
  reusable: "Available for future work",
  blocked: "Needs attention",
  cancelled: "Teaching cancelled",
};

function TextList({ values }: { values: string[] }) {
  return values.length ? (
    <ul>
      {values.map((value, index) => (
        <li key={index}>{value}</li>
      ))}
    </ul>
  ) : null;
}

/** One native authoring journal, with explicit effects and read-only recovery. */
export function WorkflowReview({
  initial,
  onOpenEvidence,
  onChange,
  actorId,
  artifacts = [],
  onChooseExample,
}: {
  initial: WorkflowProjection;
  onOpenEvidence?: (id: string) => void;
  onChange?: (workflow: WorkflowProjection) => void;
  actorId?: string;
  artifacts?: ArtifactRef[];
  onChooseExample?: () => void;
}) {
  const sessionVersion = currentSessionVersion();
  const identity = `${initial.authoring_id}:${actorId ?? ""}:${sessionVersion}`;
  const identityRef = useRef(identity);
  identityRef.current = identity;
  const callbacks = useRef({ onChange, onOpenEvidence });
  callbacks.current = { onChange, onOpenEvidence };
  const [saved, setSaved] = useState<{
    identity: string;
    workflow: WorkflowProjection;
  }>();
  const latest = useRef<WorkflowProjection | undefined>(undefined);
  const [readState, setReadState] = useState<
    "loading" | "current" | "stale" | "denied"
  >("loading");
  const [refreshing, setRefreshing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const messageRef = useRef("");
  const [correctionOpen, setCorrectionOpen] = useState(false);
  const [correctionScope, setCorrectionScope] = useState<
    "case" | "method" | ""
  >("");
  const [examplesOpen, setExamplesOpen] = useState(false);
  const [selectedFiles, setSelectedFiles] = useState(new Set<string>());
  const [reuseScope, setReuseScope] = useState("");
  const scopeEdited = useRef(false);
  const [pending, setPending] = useState<WorkflowCommand>();
  const [readRetry, setReadRetry] = useState(0);
  const mounted = useRef(false);
  const sequence = useRef(0);

  const clearPrivate = () => {
    latest.current = undefined;
    setSaved(undefined);
    setMessage("");
    messageRef.current = "";
    setPending(undefined);
    setSelectedFiles(new Set());
    setReuseScope("");
    setCorrectionScope("");
    setBusy(false);
    setRefreshing(false);
    setReadState("denied");
  };
  const current = (owner: string, version: number, token: number) => {
    if (
      !mounted.current ||
      identityRef.current !== owner ||
      sequence.current !== token
    )
      return false;
    if (currentSessionVersion() !== version) {
      clearPrivate();
      return false;
    }
    return true;
  };
  const accept = (incoming: WorkflowProjection, owner: string) => {
    if (incoming.authoring_id !== initial.authoring_id)
      throw new ApiError(502, "workflow_reference_mismatch");
    const prior = latest.current;
    if (
      prior &&
      prior.authoring_id === incoming.authoring_id &&
      prior.revision > incoming.revision
    )
      return;
    latest.current = incoming;
    setSaved({ identity: owner, workflow: incoming });
    setReadState("current");
    if (!scopeEdited.current) setReuseScope(incoming.draft?.limits.scope ?? "");
    callbacks.current.onChange?.(incoming);
  };

  useEffect(() => {
    mounted.current = true;
    latest.current = undefined;
    setSaved(undefined);
    setReadState("loading");
    setPending(undefined);
    setBusy(false);
    setError("");
    setMessage("");
    messageRef.current = "";
    setCorrectionOpen(false);
    setExamplesOpen(false);
    setCorrectionScope("");
    setSelectedFiles(new Set());
    setReuseScope("");
    scopeEdited.current = false;
    const owner = identity;
    const version = sessionVersion;
    const token = ++sequence.current;
    setRefreshing(true);
    void workflowsApi
      .read(initial.authoring_id)
      .then(({ workflow }) => {
        if (current(owner, version, token)) accept(workflow, owner);
      })
      .catch((problem: unknown) => {
        if (!current(owner, version, token)) return;
        if (denied(problem)) clearPrivate();
        else {
          setReadState("stale");
          setError(
            "The current method could not be read. Your saved work has not been changed.",
          );
        }
      })
      .finally(() => {
        if (current(owner, version, token)) setRefreshing(false);
      });
    return () => {
      mounted.current = false;
      ++sequence.current;
    };
  }, [identity, readRetry]);

  const workflow = saved?.identity === identity ? saved.workflow : undefined;
  // Polling reads actual Work progress only. It never advances authoring or starts a trial.
  useEffect(() => {
    if (!workflow || workflow.phase !== "trial" || busy) return;
    const owner = identity;
    const version = sessionVersion;
    const timer = setTimeout(() => {
      const token = ++sequence.current;
      void workflowsApi
        .read(initial.authoring_id)
        .then(({ workflow: incoming }) => {
          if (current(owner, version, token)) accept(incoming, owner);
        })
        .catch((problem: unknown) => {
          if (!current(owner, version, token)) return;
          if (denied(problem)) clearPrivate();
          else {
            setReadState("stale");
            setError(
              "Progress could not be refreshed. Read the current method before changing it.",
            );
          }
        });
    }, 3000);
    return () => clearTimeout(timer);
  }, [workflow, identity, busy]);

  const refresh = async () => {
    const owner = identity;
    const version = sessionVersion;
    const token = ++sequence.current;
    setRefreshing(true);
    try {
      const result = await workflowsApi.read(initial.authoring_id);
      if (current(owner, version, token)) {
        accept(result.workflow, owner);
        setError("");
      }
    } catch (problem) {
      if (!current(owner, version, token)) return;
      if (denied(problem)) clearPrivate();
      else {
        setReadState("stale");
        setError(problemMessage(problem));
      }
    } finally {
      if (current(owner, version, token)) setRefreshing(false);
    }
  };

  useEffect(() => {
    if (latest.current && initial.revision > latest.current.revision)
      void refresh();
  }, [initial.revision]);

  const send = async (command: WorkflowCommand) => {
    const owner = identity;
    const version = sessionVersion;
    const token = ++sequence.current;
    setBusy(true);
    setError("");
    setPending(command);
    try {
      const result = await workflowsApi.command(initial.authoring_id, command);
      if (!current(owner, version, token)) return;
      accept(result.workflow, owner);
      setPending(undefined);
      if (command.payload.message === messageRef.current) {
        setMessage("");
        messageRef.current = "";
      }
      setCorrectionOpen(false);
      setExamplesOpen(false);
      setSelectedFiles(new Set());
    } catch (problem) {
      if (!current(owner, version, token)) return;
      if (denied(problem)) clearPrivate();
      else if (problem instanceof ApiError && problem.status === 409) {
        setPending(undefined);
        setReadState("stale");
        setError(
          "This method changed before your action. Your text is still here. Refresh and review the current plan.",
        );
      } else if (
        problem instanceof ApiError &&
        [400, 422].includes(problem.status)
      ) {
        setPending(undefined);
        setError(problemMessage(problem));
      } else {
        setReadState("stale");
        setError(
          "The action could not be confirmed. Retry the same action to recover its recorded result.",
        );
      }
    } finally {
      if (current(owner, version, token)) setBusy(false);
    }
  };

  const command = (
    operation: WorkflowOperation,
    payload: WorkflowCommand["payload"] = {},
  ) => {
    if (!workflow || busy || readState !== "current" || pending) return;
    void send({
      command_id: crypto.randomUUID(),
      expected_revision: workflow.revision,
      operation,
      ...(workflow.review_digest
        ? { target_digest: workflow.review_digest }
        : {}),
      payload,
    });
  };

  if (!workflow || readState === "denied")
    return (
      <section className="workflow-review" aria-label="Workflow teaching">
        <p role={readState === "denied" ? "alert" : "status"}>
          {readState === "denied"
            ? "This method is unavailable under your current access."
            : readState === "loading"
              ? "Reading the current method…"
              : error || "The current method is unavailable."}
        </p>
        {readState !== "loading" && (
          <button
            disabled={refreshing}
            onClick={() => setReadRetry((value) => value + 1)}
          >
            Read the current method
          </button>
        )}
      </section>
    );

  const draft = workflow.draft;
  const review = workflow.review;
  const question = workflow.question ?? review?.question ?? draft?.question;
  const disabled = busy || refreshing || readState !== "current" || !!pending;
  const canContinue =
    (workflow.can_continue ?? workflow.can_author) &&
    !disabled &&
    workflow.phase !== "cancelled";
  const canEdit =
    workflow.can_author && canContinue && !workflow.pending_control;
  const canAnswer =
    canEdit ||
    (!!workflow.selection_only && canContinue && !workflow.pending_control);
  const canRun =
    canEdit &&
    workflow.phase === "review" &&
    !!workflow.review_digest &&
    !!review &&
    !question &&
    !workflow.feedback.length &&
    review.draft_digest === draft?.digest;
  const canSave =
    workflow.can_promote &&
    !disabled &&
    !workflow.pending_control &&
    workflow.phase === "save_review" &&
    workflow.trial_work?.status === "completed" &&
    !!workflow.trial_work_id &&
    !!workflow.review_digest &&
    !!reuseScope.trim() &&
    reuseScope === draft?.limits.scope;
  const selected = artifacts.filter((file) => selectedFiles.has(fileKey(file)));
  const sources = workflow.sources.length
    ? workflow.sources
    : (review?.sources ?? draft?.context.sources ?? []);
  const savedWorkStatus =
    workflow.phase === "trial" && !draft ? workflow.trial_work?.status : null;
  return (
    <section
      className="workflow-review"
      data-phase={workflow.phase}
      aria-label="Workflow teaching"
    >
      <div className="workflow-review-heading">
        <div>
          <p className="eyebrow">
            {workflow.selection_only || (workflow.method && !draft)
              ? "Saved company method"
              : workflow.phase === "reusable"
                ? "Your company's method"
                : "Proposed method"}
          </p>
          <h3>
            {review?.name ??
              draft?.name ??
              workflow.trial_work?.request.outcome ??
              (workflow.selection_only || (workflow.method && !draft)
                ? "Use a saved company method"
                : "Teach Fyralis through this work")}
          </h3>
        </div>
        <span className="workflow-phase" role="status">
          {workflow.selection_only && workflow.phase === "drafting"
            ? "Find an applicable saved method"
            : savedWorkStatus
              ? `Work ${savedWorkStatus.replaceAll("_", " ")}`
              : phaseLabel[workflow.phase]}
        </span>
      </div>
      {readState === "stale" && (
        <p className="workflow-notice">
          Showing the last confirmed version. Refresh it before another action.
        </p>
      )}
      {error && (
        <p role="alert" className="workflow-notice">
          {error}
        </p>
      )}
      {workflow.message && <p>{workflow.message}</p>}
      {review && (
        <div className="workflow-approach">
          <p className="workflow-outcome">{review.outcome}</p>
          <ol>
            {review.actions.map((action, index) => (
              <li key={index}>{action}</li>
            ))}
          </ol>
          <p className="workflow-boundary">{review.boundary}</p>
        </div>
      )}
      {question && (
        <p className="workflow-question">
          <strong>{question}</strong>
        </p>
      )}
      {workflow.feedback.length > 0 && (
        <details className="workflow-feedback">
          <summary>The plan needs a correction</summary>
          {workflow.feedback.map((item, index) => (
            <div key={`${item.path}:${index}`}>
              <p>{item.message}</p>
              <p>{item.correction}</p>
            </div>
          ))}
        </details>
      )}
      {draft && (
        <details className="workflow-details">
          <summary>Full method and sources</summary>
          <section aria-label="Workflow outcome">
            <h4>Outcome</h4>
            <p>{draft.outcome.description}</p>
            <TextList values={draft.outcome.outputs} />
          </section>
          <section aria-label="Workflow context">
            <h4>Context</h4>
            <TextList values={draft.context.applicability} />
            {draft.preparation.slots.length > 0 && (
              <>
                <p>Inputs</p>
                <ul>
                  {draft.preparation.slots.map((slot) => (
                    <li key={slot.key}>
                      {slot.key} ({slot.many ? "multiple " : ""}
                      {slot.type}
                      {slot.required ? "; required" : "; optional"})
                    </li>
                  ))}
                </ul>
              </>
            )}
            {draft.context.exclusions.length > 0 && (
              <>
                <p>Outside this method</p>
                <TextList values={draft.context.exclusions} />
              </>
            )}
            <TextList values={draft.context.required_roles} />
            <TextList values={draft.context.unknowns} />
          </section>
          <section aria-label="Workflow method">
            <h4>Method</h4>
            <ol>
              {draft.method.steps.map((step) => (
                <li key={step.key}>{step.action}</li>
              ))}
            </ol>
            <TextList
              values={draft.method.rules.map((rule) => rule.description)}
            />
          </section>
          <section aria-label="Workflow checks">
            <h4>Checks</h4>
            <TextList
              values={draft.preparation.checks.map(
                (check) => check.description,
              )}
            />
          </section>
          <section aria-label="Workflow limits">
            <h4>Limits</h4>
            <p>{draft.limits.scope}</p>
            <TextList values={draft.limits.stop_conditions} />
            <TextList values={draft.limits.escalations} />
          </section>
          {Object.keys(workflow.values).length > 0 && (
            <section aria-label="Reviewed case inputs">
              <h4>This case</h4>
              <dl>
                {Object.entries(workflow.values).map(([key, value]) => (
                  <div key={key}>
                    <dt>{key}</dt>
                    <dd>
                      {typeof value === "string" ||
                      typeof value === "number" ||
                      typeof value === "boolean"
                        ? String(value)
                        : Array.isArray(value)
                          ? `${value.length} selected inputs`
                          : "Selected company reference"}
                    </dd>
                  </div>
                ))}
              </dl>
            </section>
          )}
          {sources.length > 0 && (
            <section aria-label="Workflow sources">
              <h4>Sources</h4>
              <ul>
                {sources.map((source, index) => (
                  <li key={`${source.reference}:${index}`}>
                    <span>
                      {sourceLabel[source.kind]}
                      {source.revision ? ` · revision ${source.revision}` : ""}
                    </span>
                    {onOpenEvidence && (
                      <button
                        className="source-open"
                        onClick={() => onOpenEvidence(source.reference)}
                      >
                        Read source {index + 1} ↗
                      </button>
                    )}
                    {source.passage && (
                      <blockquote>{source.passage}</blockquote>
                    )}
                  </li>
                ))}
              </ul>
            </section>
          )}
        </details>
      )}
      {workflow.trial_work && (
        <WorkReceipt
          key={workflow.trial_work.request.command_id}
          initial={workflow.trial_work}
        />
      )}
      <div className="workflow-actions">
        {workflow.pending_control && (
          <button
            className="workflow-primary"
            disabled={!canContinue}
            onClick={() => command("advance")}
          >
            Continue recorded instruction
          </button>
        )}
        {workflow.phase === "drafting" && !workflow.pending_control && (
          <button
            className="workflow-primary"
            disabled={!canContinue}
            onClick={() => command("advance")}
          >
            {workflow.selection_only ? "Find saved method" : "Create plan"}
          </button>
        )}
        {workflow.phase === "review" && !workflow.pending_control && (
          <button
            className="workflow-primary"
            disabled={!canRun}
            onClick={() =>
              command("approve_trial", { values: workflow.values })
            }
          >
            {busy ? "Starting…" : "Run this plan"}
          </button>
        )}
        {workflow.phase === "trial" && draft && (
          <button
            disabled={!canEdit || workflow.trial_work?.status !== "completed"}
            onClick={() => command("advance")}
          >
            Check the result
          </button>
        )}
        {(["verification", "promotion"] as string[]).includes(
          workflow.phase,
        ) && (
          <button
            disabled={!canContinue || !workflow.can_promote}
            onClick={() => command("advance")}
          >
            Finish saving the method
          </button>
        )}
        {workflow.phase === "blocked" && (
          <button
            disabled={
              !(
                canEdit ||
                (canContinue && workflow.selection_only && workflow.method)
              )
            }
            onClick={() => command("advance")}
          >
            Recover the recorded step
          </button>
        )}
        {!(["drafting", "cancelled", "promotion"] as string[]).includes(
          workflow.phase,
        ) && (
          <>
            <button
              disabled={!canEdit}
              onClick={() => setCorrectionOpen((value) => !value)}
            >
              Change the approach
            </button>
            <button
              disabled={!canEdit}
              onClick={() => {
                setCorrectionOpen(true);
                setExamplesOpen(true);
                onChooseExample?.();
              }}
            >
              Use this example
            </button>
          </>
        )}
        <button disabled={busy || refreshing} onClick={() => void refresh()}>
          {refreshing ? "Reading…" : "Refresh method"}
        </button>
      </div>
      {(correctionOpen || workflow.phase === "needs_input") && (
        <form
          className="workflow-correction"
          onSubmit={(event) => {
            event.preventDefault();
            if (!message.trim()) return;
            if (workflow.phase === "needs_input")
              command("answer", {
                message,
                ...(selected.length ? { artifacts: selected } : {}),
              });
            else if (correctionScope)
              command(
                correctionScope === "case" ? "revise_case" : "revise_method",
                {
                  message,
                  ...(selected.length ? { artifacts: selected } : {}),
                },
              );
          }}
        >
          <label>
            {workflow.phase === "needs_input"
              ? "Your answer"
              : "What should Fyralis do differently?"}
            <textarea
              value={message}
              maxLength={8000}
              disabled={busy}
              onChange={(event) => {
                setMessage(event.target.value);
                messageRef.current = event.target.value;
              }}
            />
          </label>
          {workflow.phase !== "needs_input" && (
            <fieldset disabled={busy}>
              <legend>Where should this apply?</legend>
              <label>
                <input
                  type="radio"
                  name={`correction-${workflow.authoring_id}`}
                  checked={correctionScope === "case"}
                  onChange={() => setCorrectionScope("case")}
                />
                This case only
              </label>
              <label>
                <input
                  type="radio"
                  name={`correction-${workflow.authoring_id}`}
                  checked={correctionScope === "method"}
                  onChange={() => setCorrectionScope("method")}
                />
                Future cases in this scope
              </label>
            </fieldset>
          )}
          {examplesOpen && (
            <fieldset disabled={busy}>
              <legend>Shared example</legend>
              <p>
                Explain what this example should teach in your message above.
              </p>
              {artifacts.length ? (
                artifacts.map((file) => (
                  <label key={fileKey(file)}>
                    <input
                      type="checkbox"
                      checked={selectedFiles.has(fileKey(file))}
                      onChange={(event) =>
                        setSelectedFiles((old) => {
                          const next = new Set(old);
                          if (event.target.checked) next.add(fileKey(file));
                          else next.delete(fileKey(file));
                          return next;
                        })
                      }
                    />
                    {file.artifact_id} · revision {file.logical_revision}
                  </label>
                ))
              ) : (
                <p>Add an example in Work → Files, then select it here.</p>
              )}
              {onChooseExample && (
                <button type="button" onClick={onChooseExample}>
                  Choose in Files
                </button>
              )}
            </fieldset>
          )}
          <button
            className="workflow-primary"
            disabled={
              !(workflow.phase === "needs_input" ? canAnswer : canEdit) ||
              !message.trim() ||
              (workflow.phase !== "needs_input" && !correctionScope)
            }
          >
            {workflow.phase === "needs_input"
              ? "Answer question"
              : "Review the revised plan"}
          </button>
        </form>
      )}
      {workflow.phase === "save_review" && (
        <section className="workflow-save" aria-label="Save for future work">
          <p>
            The trial is complete. Saving this method needs your separate
            approval of its future scope.
          </p>
          <label>
            Use this method when
            <input
              value={reuseScope}
              disabled={busy || !workflow.can_author}
              maxLength={2000}
              onChange={(event) => {
                scopeEdited.current = true;
                setReuseScope(event.target.value);
              }}
            />
          </label>
          {reuseScope !== draft?.limits.scope && (
            <>
              <p>
                A different future scope needs its own method review and trial.
              </p>
              <button
                disabled={!canEdit || !reuseScope.trim()}
                onClick={() =>
                  command("revise_method", { message: reuseScope })
                }
              >
                Review this future scope
              </button>
            </>
          )}
          <button
            className="workflow-primary"
            disabled={!canSave}
            onClick={() =>
              command("save_method", {
                scope: reuseScope,
                trial_work_id: workflow.trial_work_id!,
              })
            }
          >
            Use this method next time
          </button>
          {!workflow.can_promote && (
            <p>Your current role cannot publish this method for future use.</p>
          )}
        </section>
      )}
      {workflow.phase === "reusable" && (
        <p className="workflow-saved">
          This exact method is available for applicable future requests. New
          work gets its own inputs and permissions.
        </p>
      )}
      {pending && !busy && (
        <button className="workflow-primary" onClick={() => void send(pending)}>
          Retry the same action
        </button>
      )}
      {workflow.can_author &&
        !(["cancelled", "reusable"] as string[]).includes(workflow.phase) && (
          <button
            className="workflow-cancel"
            disabled={disabled}
            onClick={() => command("cancel")}
          >
            Cancel teaching
          </button>
        )}
    </section>
  );
}
