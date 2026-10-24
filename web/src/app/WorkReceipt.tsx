import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { WorkFrame } from "../model";

export function WorkReceipt({ initial }: { initial: WorkFrame }) {
  const [work, setWork] = useState(initial);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    setWork(initial);
  }, [initial]);
  useEffect(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const refresh = async () => {
      try {
        const result = await api.readWork(initial.request.command_id);
        if (!active) return;
        setWork(result.work);
        if (["queued", "running", "waiting"].includes(result.work.status))
          timer = setTimeout(() => void refresh(), 3000);
      } catch {
        if (active)
          setError(
            "Progress could not be refreshed. Your work is still recorded.",
          );
      }
    };
    void refresh();
    return () => {
      active = false;
      if (timer) clearTimeout(timer);
    };
  }, [initial.request.command_id, work.status]);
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
      setWork(result.work);
      setMessage("");
    } catch {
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
  return (
    <section aria-label="Work progress">
      <p>
        <strong>{work.request.outcome}</strong>
      </p>
      <p role="status">{work.status.replaceAll("_", " ")}</p>
      {work.wait && <p>{work.wait.question}</p>}
      {work.messages.slice(-3).map((text, index) => (
        <p key={index}>{text}</p>
      ))}
      <ul>
        {work.results.map((result) => (
          <li key={result.command_id}>
            {result.tool.tool_id}: {result.status}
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
          <button disabled={busy} onClick={() => void control("reconcile")}>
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
              disabled={busy || !message.trim()}
              onClick={() => void control("reply")}
            >
              Send reply
            </button>
          )}
          {work.status === "needs_attention" && (
            <button disabled={busy} onClick={() => void control("resume")}>
              Resume with remaining allowance
            </button>
          )}
          {!work.pending && (
            <button
              disabled={busy || !message.trim()}
              onClick={() => void control("steer")}
            >
              Update direction
            </button>
          )}
          <button disabled={busy} onClick={() => void control("cancel")}>
            Stop work
          </button>
        </>
      )}
      {error && <p role="alert">{error}</p>}
    </section>
  );
}

function WorkResult({ value }: { value: string }) {
  let content = value;
  let label = "View confirmed result";
  try {
    const parsed: unknown = JSON.parse(value);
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
      <pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
        {content}
      </pre>
    </details>
  );
}
