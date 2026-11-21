import { useEffect, useRef, useState } from "react";
import { api, ApiError, request } from "../api/client";
import type { GoalNextRun, WorkFrame } from "../model";
import { WorkReceipt } from "./WorkReceipt";
import {
  PreparationFields,
  type PreparationFeedback,
} from "./PreparationFields";
import { workApi } from "../api/work";
import { useSession } from "./useProductData";
import { workTitle } from "./workPresentation";

type Command = {
  format_version: 1;
  command_id: string;
  proposal_digest: string;
  values: Record<string, unknown>;
};
type Pointer = {
  command_id: string;
  proposal_digest: string;
  values_digest: string;
};
type Feedback = PreparationFeedback;
const canonical = (value: unknown): unknown =>
  Array.isArray(value)
    ? value.map(canonical)
    : value && typeof value === "object"
      ? Object.fromEntries(
          Object.entries(value)
            .sort(([a], [b]) => a.localeCompare(b))
            .map(([key, item]) => [key, canonical(item)]),
        )
      : value;
async function digest(values: Record<string, unknown>) {
  const bytes = await crypto.subtle.digest(
    "SHA-256",
    new TextEncoder().encode(JSON.stringify(canonical(values))),
  );
  return [...new Uint8Array(bytes)]
    .map((v) => v.toString(16).padStart(2, "0"))
    .join("");
}

export function GoalWorkLaunch({
  goalId,
  goalVersionId,
  next,
  onOpenWork,
}: {
  goalId?: string;
  goalVersionId?: string;
  next?: GoalNextRun;
  onOpenWork?: (id: string) => void;
}) {
  const session = useSession();
  const actor = session.isError ? undefined : session.data?.actor_object_id;
  const id = goalId ?? next?.goal_id;
  return actor && id && session.data?.operations?.work === true ? (
    <GoalWorkOverview
      key={`${actor}:${id}`}
      goalId={id}
      goalVersionId={goalVersionId}
      next={next}
      onOpenWork={onOpenWork}
      actor={actor}
    />
  ) : null;
}

function GoalWorkOverview({
  goalId,
  goalVersionId,
  next,
  actor,
  onOpenWork,
}: {
  goalId: string;
  goalVersionId?: string;
  next?: GoalNextRun;
  actor: string;
  onOpenWork?: (id: string) => void;
}) {
  const [jobs, setJobs] = useState<WorkFrame[]>([]);
  const [selected, setSelected] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [cursor, setCursor] = useState<string | null>(null);
  const [separate, setSeparate] = useState(false);
  const alive = useRef(true);
  const reading = useRef(false);
  const refresh = async (more = false) => {
    if (reading.current) return;
    reading.current = true;
    try {
      const page = await workApi.list(
        "",
        more ? (cursor ?? undefined) : undefined,
        goalId,
      );
      if (!alive.current) return;
      setJobs((old) =>
        more
          ? [
              ...new Map(
                [...old, ...page.items.filter((job) => !job.request.goal_step)].map((item) => [
                  item.request.command_id,
                  item,
                ]),
              ).values(),
            ]
          : page.items.filter((job) => !job.request.goal_step),
      );
      setCursor(page.next_cursor);
      setError("");
    } catch (problem) {
      if (!alive.current) return;
      if (
        problem instanceof ApiError &&
        [401, 403, 404].includes(problem.status)
      ) {
        setJobs([]);
        setSelected("");
      }
      setError(
        "Related work could not be read under current access. Retry before starting another case.",
      );
    } finally {
      if (alive.current) setLoading(false);
      reading.current = false;
    }
  };
  useEffect(() => {
    alive.current = true;
    void refresh();
    const timer = setInterval(() => void refresh(), 10000);
    return () => {
      alive.current = false;
      clearInterval(timer);
    };
  }, [goalId, actor]);
  const active = jobs.filter(
    (job) => !["completed", "cancelled", "failed"].includes(job.status),
  );
  const chosen =
    jobs.find((job) => job.request.command_id === selected) ??
    active[0] ??
    jobs[0];
  const recommendation = next?.answer?.goal_next?.recommendation;
  const canStart =
    !!next?.proposal_digest &&
    next.freshness === "current" &&
    next.status === "completed" &&
    recommendation?.type === "action" &&
    "execution" in recommendation &&
    !!recommendation.execution;
  if (loading)
    return <p role="status">Checking existing work for this goal…</p>;
  if (error)
    return (
      <section className="goal-work-overview" aria-label="Work for this goal">
        <p role="alert">{error}</p>
        <button onClick={() => void refresh()}>Retry related work</button>
      </section>
    );
  if (!jobs.length && !canStart) return null;
  return (
    <section className="goal-work-overview" aria-label="Work for this goal">
      {jobs.length > 0 && (
        <>
          <div className="goal-work-heading">
            <h3>
              {active.length
                ? "Work already underway"
                : "Saved work for this goal"}
            </h3>
            <button onClick={() => void refresh()}>Refresh related work</button>
          </div>
          {jobs.length > 1 && (
            <div className="goal-work-choices">
              {[...active, ...jobs.filter((job) => !active.includes(job))].map(
                (job) => (
                  <button
                    key={job.request.command_id}
                    aria-pressed={
                      chosen?.request.command_id === job.request.command_id
                    }
                    onClick={() => setSelected(job.request.command_id)}
                  >
                    {job.request.outcome.length > 85
                      ? job.request.outcome.slice(0, 82) + "…"
                      : job.request.outcome}{" "}
                    · {job.status} · {job.request.command_id.slice(-6)}
                  </button>
                ),
              )}
            </div>
          )}
          {chosen && (
            <>
              {goalVersionId &&
                chosen.request.goal_version &&
                chosen.request.goal_version !== goalVersionId && (
                  <p className="brief-scope-note">
                    This job started under an earlier version of this goal. Its
                    original scope still applies.
                  </p>
                )}
              <div
                className="goal-work-summary"
                aria-label="Related job summary"
              >
                <strong>{workTitle(chosen)}</strong>
                <span className="goal-work-status">
                  {chosen.status.replaceAll("_", " ")}
                </span>
                {chosen.wait?.question && <p>{chosen.wait.question}</p>}
              </div>
              <details
                className="goal-work-controls"
                key={chosen.request.command_id}
              >
                <summary>Details and controls</summary>
                <WorkReceipt initial={chosen} compact />
              </details>
              {onOpenWork && (
                <button
                  className="goal-work-open"
                  onClick={() => onOpenWork(chosen.request.command_id)}
                >
                  Open this job in Work
                </button>
              )}
            </>
          )}
          {cursor && (
            <button onClick={() => void refresh(true)}>
              More related work
            </button>
          )}
          {canStart && !separate && (
            <button
              className="goal-work-separate"
              onClick={() => setSeparate(true)}
            >
              Start a separate case
            </button>
          )}
        </>
      )}
      {canStart && (!jobs.length || separate) && next && (
        <>
          {separate && (
            <p>
              This creates a separate job. The saved job and its controls remain
              above.
            </p>
          )}
          <ActorGoalWorkLaunch
            key={next.run_id}
            next={next}
            actor={actor}
            onStarted={(frame) => {
              setJobs((old) => [
                frame,
                ...old.filter(
                  (item) =>
                    item.request.command_id !== frame.request.command_id,
                ),
              ]);
              setSelected(frame.request.command_id);
              setSeparate(false);
            }}
          />
          {separate && (
            <button onClick={() => setSeparate(false)}>
              Keep the existing job
            </button>
          )}
        </>
      )}
    </section>
  );
}

function ActorGoalWorkLaunch({
  next,
  actor,
  onStarted,
}: {
  next: GoalNextRun;
  actor: string;
  onStarted?: (frame: WorkFrame) => void;
}) {
  const storageKey = `fyralis.goalWork:${actor}:${next.goal_id}:${next.run_id}`;
  const [work, setWork] = useState<WorkFrame>();
  const [valuesText, setValuesText] = useState("{}");
  const [feedback, setFeedback] = useState<Feedback>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [unconfirmed, setUnconfirmed] = useState<Pointer>();
  const [denied, setDenied] = useState(false);
  const epoch = useRef(0);
  const recommendation = next.answer?.goal_next?.recommendation;
  const executable =
    recommendation?.type === "action" &&
    "execution" in recommendation &&
    !!recommendation.execution;

  const read = async (pointer: Pointer, token = epoch.current) => {
    try {
      const result = await api.readWork(pointer.command_id);
      if (token !== epoch.current) return;
      setWork(result.work);
      setUnconfirmed(undefined);
      setDenied(false);
      setError("");
    } catch (problem) {
      if (token !== epoch.current) return;
      setWork(undefined);
      if (problem instanceof ApiError && [401, 403].includes(problem.status)) {
        setDenied(true);
        setError("Work is unavailable under your current access.");
      } else {
        setUnconfirmed(pointer);
        setError(
          "The saved launch is not confirmed here. Retry its original command; it will not create another copy.",
        );
      }
    }
  };
  useEffect(() => {
    const token = ++epoch.current;
    setWork(undefined);
    setFeedback(undefined);
    setError("");
    setUnconfirmed(undefined);
    setDenied(false);
    try {
      const raw = sessionStorage.getItem(storageKey);
      if (raw) {
        const pointer: Pointer = JSON.parse(raw);
        if (pointer.proposal_digest === next.proposal_digest)
          void read(pointer, token);
      }
    } catch {
      sessionStorage.removeItem(storageKey);
    }
    return () => {
      ++epoch.current;
    };
  }, [storageKey, next.proposal_digest]);

  const launch = async (supplied?: Record<string, unknown>) => {
    if (!next.proposal_digest || busy || denied) return;
    const token = epoch.current;
    setBusy(true);
    setError("");
    try {
      const values: unknown = supplied ?? JSON.parse(valuesText);
      if (!values || typeof values !== "object" || Array.isArray(values))
        throw new Error("Enter the requested parameter object.");
      const typed = values as Record<string, unknown>;
      const valuesDigest = await digest(typed);
      if (token !== epoch.current) return;
      if (unconfirmed && unconfirmed.values_digest !== valuesDigest)
        throw new Error(
          "Re-enter the original parameters to retry the unconfirmed command.",
        );
      const pointer: Pointer = unconfirmed ?? {
        command_id: crypto.randomUUID(),
        proposal_digest: next.proposal_digest,
        values_digest: valuesDigest,
      };
      const command: Command = {
        format_version: 1,
        command_id: pointer.command_id,
        proposal_digest: pointer.proposal_digest,
        values: typed,
      };
      // Store only opaque identity/digests; business values and WorkFrame stay off browser storage.
      sessionStorage.setItem(storageKey, JSON.stringify(pointer));
      setUnconfirmed(pointer);
      const result = await request<{
        work?: WorkFrame;
        preparation?: Feedback;
      }>(
        `/goals/${encodeURIComponent(next.goal_id)}/next/${encodeURIComponent(next.run_id)}/work`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(command),
        },
      );
      if (token !== epoch.current) return;
      if (result.work) {
        setWork(result.work);
        onStarted?.(result.work);
        setUnconfirmed(undefined);
        setFeedback(undefined);
      } else if (result.preparation) {
        setFeedback(result.preparation);
        setUnconfirmed(undefined);
        sessionStorage.removeItem(storageKey);
      } else
        throw new Error(
          "The server did not return a work or preparation receipt.",
        );
    } catch (problem) {
      if (token !== epoch.current) return;
      if (
        problem instanceof ApiError &&
        [400, 409, 422].includes(problem.status)
      ) {
        setUnconfirmed(undefined);
        sessionStorage.removeItem(storageKey);
      }
      if (
        problem instanceof ApiError &&
        [401, 403, 404].includes(problem.status)
      ) {
        setDenied(true);
        setWork(undefined);
        setValuesText("{}");
      }
      setError(
        problem instanceof Error
          ? problem.message
          : "Launch could not be confirmed.",
      );
    } finally {
      if (token === epoch.current) setBusy(false);
    }
  };
  if (!executable || !next.proposal_digest) return null;
  return (
    <section aria-label="Execute recommended work">
      {work ? (
        <WorkReceipt initial={work} />
      ) : (
        <>
          <p>Run this recommendation using its issued company ability.</p>
          {feedback?.inputs ? (
            <PreparationFields
              feedback={feedback as PreparationFeedback}
              disabled={busy || denied}
              draft={valuesText}
              onDraft={setValuesText}
              onSubmit={(values) => void launch(values)}
            />
          ) : (
            feedback && (
              <p role="status">
                {feedback.message}
                {feedback.slot ? ` (${feedback.slot})` : ""}
                {feedback.alternatives?.length
                  ? ` Options: ${feedback.alternatives.join(", ")}`
                  : ""}
              </p>
            )
          )}
          {!feedback?.inputs &&
            (feedback?.status === "needs_clarification" || unconfirmed) && (
              <label>
                Requested parameters
                <textarea
                  value={valuesText}
                  disabled={busy || denied}
                  onChange={(e) => setValuesText(e.target.value)}
                />
              </label>
            )}
          {!feedback?.inputs && (
            <button
              disabled={
                busy ||
                denied ||
                next.freshness !== "current" ||
                next.status !== "completed"
              }
              onClick={() => void launch()}
            >
              {unconfirmed ? "Retry the same launch" : "Start this work"}
            </button>
          )}
        </>
      )}
      {error && <p role="alert">{error}</p>}
      {(denied || unconfirmed) && (
        <button
          disabled={busy}
          onClick={() => {
            const raw = sessionStorage.getItem(storageKey);
            if (raw) void read(JSON.parse(raw));
          }}
        >
          Retry reading saved work
        </button>
      )}
    </section>
  );
}
