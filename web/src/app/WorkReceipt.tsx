import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "../api/client";
import type { WorkFrame } from "../model";

export function WorkReceipt({ initial }: { initial: WorkFrame }) {
  const [work, setWork] = useState(initial);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [readState, setReadState] = useState<"current" | "stale" | "denied">(
    "current",
  );
  const [refreshing, setRefreshing] = useState(false);
  const [readRetry, setReadRetry] = useState(0);
  const latestWork = useRef(initial);
  const acceptFrame = useCallback((incoming: WorkFrame) => {
    const accepted = newestFrame(latestWork.current, incoming);
    latestWork.current = accepted;
    setWork(accepted);
    return accepted;
  }, []);
  useEffect(() => {
    acceptFrame(initial);
  }, [initial, acceptFrame]);
  useEffect(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const refresh = async () => {
      if (active) setRefreshing(true);
      try {
        const result = await api.readWork(initial.request.command_id);
        if (!active) return;
        const accepted = acceptFrame(result.work);
        setReadState("current");
        setError("");
        if (["queued", "running", "waiting"].includes(accepted.status))
          timer = setTimeout(() => void refresh(), 3000);
      } catch (readError) {
        if (!active) return;
        if (
          readError instanceof ApiError &&
          [401, 403, 404].includes(readError.status)
        ) {
          setReadState("denied");
        } else {
          setReadState("stale");
          timer = setTimeout(() => void refresh(), 3000);
        }
      } finally {
        if (active) setRefreshing(false);
      }
    };
    void refresh();
    return () => {
      active = false;
      if (timer) clearTimeout(timer);
    };
  }, [initial.request.command_id, work.status, readRetry, acceptFrame]);
  const control = async (
    kind: "cancel" | "resume" | "reply" | "steer" | "reconcile",
  ) => {
    setBusy(true);
    setError("");
    try {
      const result = await api.controlWork(work.request.command_id, {
        command_id: crypto.randomUUID(),
        expected_version: work.version,
        kind,
        message,
        wait_key: kind === "reply" ? (work.wait?.key ?? null) : null,
      });
      acceptFrame(result.work);
      setMessage("");
    } catch (controlError) {
      setReadState(
        controlError instanceof ApiError &&
          [401, 403, 404].includes(controlError.status)
          ? "denied"
          : "stale",
      );
      setError(
        "The change could not be confirmed. Refresh the current work before retrying.",
      );
    } finally {
      setBusy(false);
    }
  };
  const terminal = ["completed", "failed", "cancelled"].includes(work.status);
  const canReply =
    work.status === "waiting" && work.wait?.reason === "human_decision";
  const plan = work.plan_history?.at(-1);
  const activeStep = plan?.steps.find(
    (step) => step.key === work.active_step_key,
  );
  const invalidated = new Set(work.invalidated_commands ?? []);
  const retryRead = () => setReadRetry((value) => value + 1);
  const controlsDisabled = busy || readState !== "current";
  if (readState === "denied")
    return (
      <section className="work-receipt" aria-label="Work progress">
        <p role="alert">
          Work details are unavailable under your current access.
        </p>
        <button disabled={refreshing} onClick={retryRead}>
          Retry reading work
        </button>
      </section>
    );
  return (
    <section
      className="work-receipt"
      data-status={work.status}
      aria-label="Work progress"
    >
      {readState === "stale" && (
        <>
          <p role="alert">
            Showing last known progress. Refresh it before changing work.
          </p>
          <button disabled={refreshing} onClick={retryRead}>
            Retry reading work
          </button>
        </>
      )}
      <p className="work-receipt-title">
        <strong>{work.request.outcome}</strong>
      </p>
      <p className="work-status" data-status={work.status} role="status">
        {work.status.replaceAll("_", " ")}
      </p>
      {plan && (
        <section aria-label="Saved work plan">
          <p>
            <strong>Plan {plan.version}</strong>
          </p>
          <p>{plan.reason}</p>
          <ol>
            {plan.steps.map((step) => (
              <li key={step.key}>{step.action}</li>
            ))}
          </ol>
          {activeStep && (
            <p>
              {terminal || work.plan_needs_revision
                ? "Last selected step"
                : "Current step"}
              : {activeStep.action}
            </p>
          )}
          {plan.unknowns.length > 0 && (
            <details>
              <summary>Open questions</summary>
              <ul>
                {plan.unknowns.map((unknown, index) => (
                  <li key={index}>{unknown}</li>
                ))}
              </ul>
            </details>
          )}
        </section>
      )}
      {!plan && work.plan_history && <p>No work plan has been saved yet.</p>}
      {work.plan_needs_revision && (
        <p>The plan needs revision before work continues.</p>
      )}
      {work.outcome && (
        <section aria-label="Assessed work outcome">
          <p>
            <strong>
              {terminal ? "Last assessed outcome" : "Assessed outcome"}:{" "}
              {work.outcome.condition.replaceAll("_", " ")}
            </strong>
          </p>
          {work.outcome.reasons.map((reason, index) => (
            <p key={index}>{reason}</p>
          ))}
          {work.outcome.observations.map((observation) => (
            <section
              key={`${observation.subject_id ?? observation.finding_id}:${observation.check_key ?? "review"}`}
              aria-label={`Recorded checks for ${observation.subject_id ?? observation.finding_id}`}
            >
              <p>
                <strong>
                  {observation.subject_id ?? observation.finding_id}
                </strong>
              </p>
              {observation.subject_id ? (
                <>
                  <p>
                    {observation.check_key}: recorded{" "}
                    {reviewStatus(observation.status)}.{" "}
                    {observation.reason_code}
                  </p>
                  <p>
                    Current assessment:{" "}
                    {work.outcome?.condition.replaceAll("_", " ")}. Recorded
                    source checks may be historical.
                  </p>
                  {observation.sources?.map((source) => (
                    <p key={source.evidence_id}>
                      Source revision: {source.revision_key}
                    </p>
                  ))}
                </>
              ) : (
                <>
                  <p>
                    Fix revision: {observation.fix_revision ?? "Unknown"};
                    executed revision:{" "}
                    {observation.executed_revision ?? "Unknown"}
                  </p>
                  <p>
                    Recorded packet readiness:{" "}
                    {observation.complete
                      ? reviewStatus(observation.readiness_status)
                      : "Unknown"}
                  </p>
                  <p>
                    Recorded reviewer acceptance:{" "}
                    {observation.complete
                      ? reviewStatus(observation.acceptance_status)
                      : "Unknown"}
                  </p>
                  {observation.accepted_revision && (
                    <p>
                      Recorded accepted revision:{" "}
                      {observation.accepted_revision}
                    </p>
                  )}
                </>
              )}
              {!observation.complete && <p>Source coverage is incomplete.</p>}
              <p>
                Observed:{" "}
                <time dateTime={observation.observed_at}>
                  {new Date(observation.observed_at).toLocaleString()}
                </time>
              </p>
            </section>
          ))}
        </section>
      )}
      {!terminal && work.wait && <p>{work.wait.question}</p>}
      {work.messages.slice(-3).map((text, index) => (
        <p key={index}>{text}</p>
      ))}
      <ul aria-label="Recorded operations">
        {work.results.map((result) => (
          <li key={result.command_id}>
            {result.tool.tool_id}: {result.status}
            {invalidated.has(result.command_id) && (
              <p>Historical result — no longer valid for current completion.</p>
            )}
            {result.feedback && ` — ${result.feedback.message}`}
            {result.data_json && <WorkResult value={result.data_json} />}
          </li>
        ))}
      </ul>
      {Boolean(work.pending) && (
        <p>
          An operation remains recorded. Cancellation does not undo effects
          already sent.
        </p>
      )}
      {Boolean(work.pending) &&
        ["needs_attention", "cancelled"].includes(work.status) && (
          <button
            disabled={controlsDisabled}
            onClick={() => void control("reconcile")}
          >
            Check the recorded operation
          </button>
        )}
      {!terminal && (
        <>
          <label>
            {canReply ? "Reply or steer this work" : "Steer this work"}
            <textarea
              value={message}
              maxLength={4000}
              onChange={(event) => setMessage(event.target.value)}
            />
          </label>
          {canReply && (
            <button
              disabled={controlsDisabled || !message.trim()}
              onClick={() => void control("reply")}
            >
              Send reply
            </button>
          )}
          {work.status === "needs_attention" && (
            <button
              disabled={controlsDisabled}
              onClick={() => void control("resume")}
            >
              Resume with remaining allowance
            </button>
          )}
          {!work.pending && (
            <button
              disabled={controlsDisabled || !message.trim()}
              onClick={() => void control("steer")}
            >
              Update direction
            </button>
          )}
          <button
            disabled={controlsDisabled}
            onClick={() => void control("cancel")}
          >
            Stop work
          </button>
        </>
      )}
      {error && <p role="alert">{error}</p>}
    </section>
  );
}

function newestFrame(current: WorkFrame, incoming: WorkFrame): WorkFrame {
  return current.request.command_id === incoming.request.command_id &&
    current.version > incoming.version
    ? current
    : incoming;
}

function reviewStatus(
  status: "satisfied" | "unsatisfied" | "unknown" | null | undefined,
) {
  if (status === "satisfied") return "Satisfied";
  if (status === "unsatisfied") return "Not satisfied";
  return "Unknown";
}

function WorkResult({ value }: { value: string }) {
  let content = value;
  let label = "View confirmed result";
  let artifacts: {
    resource_id: string;
    artifact_id: string;
    logical_revision: number;
  }[] = [];
  try {
    const parsed: unknown = JSON.parse(value);
    if (
      parsed &&
      typeof parsed === "object" &&
      "artifacts" in parsed &&
      Array.isArray(parsed.artifacts)
    ) {
      artifacts = parsed.artifacts.filter(
        (
          item,
        ): item is {
          resource_id: string;
          artifact_id: string;
          logical_revision: number;
        } =>
          Boolean(
            item &&
            typeof item === "object" &&
            typeof item.resource_id === "string" &&
            typeof item.artifact_id === "string" &&
            Number.isInteger(item.logical_revision),
          ),
      );
    }
    if (
      parsed &&
      typeof parsed === "object" &&
      "text" in parsed &&
      typeof parsed.text === "string"
    ) {
      content = parsed.text;
      if ("path" in parsed && typeof parsed.path === "string")
        label = parsed.path;
    } else content = JSON.stringify(parsed, null, 2);
  } catch {
    // Older receipts remain readable even if their payload is plain text.
  }
  return (
    <details>
      <summary>{label}</summary>
      {artifacts.map((ref) => (
        <p key={`${ref.artifact_id}:${ref.logical_revision}`}>
          <a
            href={`/api/artifacts/${encodeURIComponent(ref.resource_id)}/${encodeURIComponent(ref.artifact_id)}?revision=${ref.logical_revision}&download=1`}
          >
            Download {ref.artifact_id} revision {ref.logical_revision}
          </a>
        </p>
      ))}
      <pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
        {content}
      </pre>
    </details>
  );
}
