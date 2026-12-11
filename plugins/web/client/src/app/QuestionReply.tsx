import { useState } from "react";
import { request } from "../api/client";
import { useGoalDraft } from "./GoalDrafts";
import { MediaAttachments, useMediaAttachments } from "./MediaAttachments";
import { submitMedia, uploadMedia, type MediaStatus } from "../api/media";
export type Question = {
  question_id: string;
  question: string;
  resolution_need: string;
  revision: number;
  human_question: {
    routing_reason: string;
    observation_to_record?: string;
    work_kind?: "field_observation" | "finance_review";
  };
};
type Receipt = { evidence_id: string; status: string } | MediaStatus;
type Understanding = {
  investigation_id: string;
  working_state: string | null;
  next_needed: string | null;
};
export function CurrentUnderstanding({ items }: { items: Understanding[] }) {
  return (
    <>
      {items.map((item) => (
        <div key={item.investigation_id}>
          {item.working_state && (
            <p>
              <strong>Current understanding:</strong> {item.working_state}
            </p>
          )}
          {item.next_needed && (
            <p>
              <strong>Still to understand:</strong> {item.next_needed}
            </p>
          )}
        </div>
      ))}
    </>
  );
}
export function QuestionReply({
  item,
  refresh,
  initialCorrection,
  initialMediaCorrection,
}: {
  item: Question;
  refresh: () => void;
  initialCorrection?: string;
  initialMediaCorrection?: string;
}) {
  const [draft, setDraft] = useGoalDraft(
    `human-question:${item.question_id}:${initialMediaCorrection ?? initialCorrection ?? "initial"}`,
    { text: "", command: crypto.randomUUID() },
    (v) => !!v.text,
  );
  const media = useMediaAttachments(
    `question:${item.question_id}:${initialMediaCorrection ?? initialCorrection ?? "initial"}`,
    draft,
    setDraft,
  );
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [receipt, setReceipt] = useState<Receipt | null>(null);
  const [correctionId, setCorrectionId] = useState(initialCorrection);
  const [mediaCorrectionId, setMediaCorrectionId] = useState(
    initialMediaCorrection,
  );
  const [revision, setRevision] = useState(item.revision);
  const [understanding, setUnderstanding] = useState<Understanding[]>([]);
  const observation = item.human_question.observation_to_record;
  async function send() {
    if (
      busy ||
      media.recording ||
      (!draft.text.trim() && !media.files.length) ||
      !media.ready
    )
      return;
    setBusy(true);
    setMessage("");
    try {
      const saved: Receipt =
        media.files.length || mediaCorrectionId
          ? await submitMedia({
              command_id: draft.command,
              kind: "answer",
              question_id: item.question_id,
              expected_revision: revision,
              caption: draft.text,
              upload_ids: await uploadMedia(draft.command, media.files),
              ...(correctionId ? { corrects_evidence_id: correctionId } : {}),
              ...(mediaCorrectionId
                ? { corrects_submission_id: mediaCorrectionId }
                : {}),
            })
          : await request<Receipt>(
              `/human-questions/${encodeURIComponent(item.question_id)}/replies`,
              {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                  command_id: draft.command,
                  response_text: draft.text,
                  ...(correctionId
                    ? { corrects_evidence_id: correctionId }
                    : {}),
                }),
              },
            );
      setReceipt(saved);
      media.update([]);
      setDraft({ text: "", command: crypto.randomUUID() });
      setMessage(
        observation
          ? "Your result is saved. Fyralis will review it when processing is available."
          : "Your answer is saved. Fyralis will review it when processing is available.",
      );
    } catch {
      setMessage(
        "Your answer could not be confirmed. Your writing is here; retry to check the same submission.",
      );
    } finally {
      setBusy(false);
    }
  }
  async function action(action: "snooze" | "decline") {
    setBusy(true);
    try {
      await request(
        `/human-questions/${encodeURIComponent(item.question_id)}/actions`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            command_id: crypto.randomUUID(),
            expected_revision: item.revision,
            action,
          }),
        },
      );
      refresh();
    } catch {
      setMessage(
        "This question may have changed. Refresh the questions and try again. Your writing is preserved.",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <article>
      {observation && (
        <p>
          {item.human_question.work_kind === "finance_review"
            ? "Finance task"
            : "Field assignment"}
        </p>
      )}
      <h3>{item.question}</h3>
      <p>{item.human_question.routing_reason}</p>
      {observation && (
        <p>
          <strong>Result to record</strong> {observation}
        </p>
      )}
      {!receipt && (
        <>
          <label>
            {observation ? "Your result" : "Your answer"}
            <textarea
              value={draft.text}
              maxLength={20000}
              onChange={(e) =>
                setDraft({ text: e.target.value, command: crypto.randomUUID() })
              }
              disabled={busy}
            />
          </label>
          <MediaAttachments
            files={media.files}
            onChange={(files) => {
              media.update(files);
              setDraft({ ...draft, command: crypto.randomUUID() });
            }}
            disabled={busy}
            recoveryIssue={media.recoveryIssue}
            onRecordingChange={media.setRecording}
          />
          <div>
            <button
              onClick={send}
              disabled={
                busy ||
                media.recording ||
                !media.ready ||
                (!draft.text.trim() && !media.files.length)
              }
              aria-busy={busy}
            >
              {observation ? "Save result" : "Save answer"}
            </button>{" "}
            <button
              disabled={busy}
              onClick={() =>
                setDraft({
                  text: "I don't know. Please keep the uncertainty open.",
                  command: crypto.randomUUID(),
                })
              }
            >
              I don’t know
            </button>{" "}
            <button
              disabled={busy}
              onClick={() =>
                setDraft({
                  text: "Someone else may know: ",
                  command: crypto.randomUUID(),
                })
              }
            >
              Suggest someone else
            </button>{" "}
            <button disabled={busy} onClick={() => action("snooze")}>
              Ask me later
            </button>{" "}
            <button disabled={busy} onClick={() => action("decline")}>
              Decline
            </button>
          </div>
        </>
      )}
      <p role="status">{message}</p>
      <CurrentUnderstanding items={understanding} />
      {receipt && (
        <button
          onClick={async () => {
            if ("submission_id" in receipt) {
              try {
                const card = await request<Question>(
                  `/human-questions/${encodeURIComponent(item.question_id)}`,
                );
                setRevision(card.revision);
              } catch {
                setMessage(
                  "The original question is unavailable. Your saved answer remains unchanged.",
                );
                return;
              }
              setMediaCorrectionId(receipt.submission_id);
              setCorrectionId(undefined);
            } else setCorrectionId(receipt.evidence_id);
            setReceipt(null);
            setMessage(
              "Add your correction. Both reports will remain attributed to you.",
            );
          }}
        >
          Add a correction
        </button>
      )}
      {receipt && (
        <button
          onClick={async () => {
            try {
              const status = await request<{
                status?: string;
                understanding_state?: string;
                current: Understanding[];
              }>(
                "submission_id" in receipt
                  ? `/media/contributions/${encodeURIComponent(receipt.submission_id)}`
                  : `/human-reports/${encodeURIComponent(receipt.evidence_id)}/status`,
              );
              setUnderstanding(status.current ?? []);
              setMessage(
                (status.understanding_state ?? status.status) === "complete"
                  ? "Your answer has been reviewed. Ask Fyralis about this situation to read the current understanding."
                  : "Your answer is saved and waiting for review.",
              );
            } catch {
              setMessage(
                "The review status is unavailable. Your saved answer has not been resubmitted.",
              );
            }
          }}
        >
          Check review
        </button>
      )}
    </article>
  );
}
