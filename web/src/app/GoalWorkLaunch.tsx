import { useEffect, useRef, useState } from "react";
import { api, ApiError, request } from "../api/client";
import type { GoalNextRun, WorkFrame } from "../model";
import { WorkReceipt } from "./WorkReceipt";
import { useSession } from "./useProductData";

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
type Feedback = {
  status: string;
  message: string;
  slot?: string | null;
  alternatives?: string[];
};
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

export function GoalWorkLaunch({ next }: { next: GoalNextRun }) {
  const session = useSession();
  const actor = session.isError ? undefined : session.data?.actor_object_id;
  return actor ? (
    <ActorGoalWorkLaunch key={actor} next={next} actor={actor} />
  ) : null;
}

function ActorGoalWorkLaunch({
  next,
  actor,
}: {
  next: GoalNextRun;
  actor: string;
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

  const launch = async () => {
    if (!next.proposal_digest || busy || denied) return;
    const token = epoch.current;
    setBusy(true);
    setError("");
    try {
      const values: unknown = JSON.parse(valuesText);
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
          {feedback && (
            <p role="status">
              {feedback.message}
              {feedback.slot ? ` (${feedback.slot})` : ""}
              {feedback.alternatives?.length
                ? ` Options: ${feedback.alternatives.join(", ")}`
                : ""}
            </p>
          )}
          {(feedback?.status === "needs_clarification" || unconfirmed) && (
            <label>
              Requested parameters
              <textarea
                value={valuesText}
                disabled={busy || denied}
                onChange={(e) => setValuesText(e.target.value)}
              />
            </label>
          )}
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
