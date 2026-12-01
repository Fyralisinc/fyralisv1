import { useState } from "react";
import { request } from "../api/client";
import { useGoalDraft } from "./GoalDrafts";
import { MediaAttachments, useMediaAttachments } from "./MediaAttachments";
import { submitMedia, uploadMedia } from "../api/media";
import { HumanContextFields } from "./HumanContextFields";
export type Correction = {
  evidence_id: string;
  owner_object_id: string | null;
  subject_object_ids: string[];
  occurred_at: string | null;
};
export function HumanReportComposer({
  correction,
  mediaCorrection,
  investigationId,
  initialOwner = "",
  initialSubject = "",
}: {
  correction?: Correction;
  mediaCorrection?: {
    submission_id: string;
    owner_object_id: string | null;
    subject_object_ids: string[];
    occurred_at: string | null;
  };
  investigationId?: string;
  initialOwner?: string;
  initialSubject?: string;
}) {
  const [draft, setDraft] = useGoalDraft(
    `human-explanation:${mediaCorrection?.submission_id ?? correction?.evidence_id ?? investigationId ?? "new"}`,
    {
      text: "",
      command: crypto.randomUUID(),
      owner:
        mediaCorrection?.owner_object_id ??
        correction?.owner_object_id ??
        initialOwner,
      subject:
        mediaCorrection?.subject_object_ids[0] ??
        correction?.subject_object_ids[0] ??
        initialSubject,
      occurredAt: mediaCorrection?.occurred_at ?? correction?.occurred_at ?? "",
      timeEdited: false,
    },
    (v) => !!v.text,
  );
  const media = useMediaAttachments(
    `report:${mediaCorrection?.submission_id ?? correction?.evidence_id ?? investigationId ?? "new"}`,
    draft,
    setDraft,
  );
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [saved, setSaved] = useState(false);
  const edit = (patch: Partial<typeof draft>) => {
    setSaved(false);
    setDraft({ ...draft, ...patch, command: crypto.randomUUID() });
  };
  async function save() {
    if (
      busy ||
      media.recording ||
      !draft.owner ||
      (!draft.text.trim() && !media.files.length) ||
      !media.ready
    )
      return;
    setBusy(true);
    try {
      if (media.files.length || mediaCorrection) {
        await submitMedia({
          command_id: draft.command,
          kind: "report",
          caption: draft.text,
          upload_ids: await uploadMedia(draft.command, media.files),
          owner_object_id: draft.owner,
          subject_object_ids: draft.subject ? [draft.subject] : [],
          ...(draft.occurredAt
            ? {
                occurred_at: draft.timeEdited
                  ? new Date(draft.occurredAt).toISOString()
                  : draft.occurredAt,
              }
            : {}),
          ...(correction
            ? { corrects_evidence_id: correction.evidence_id }
            : {}),
          ...(mediaCorrection
            ? { corrects_submission_id: mediaCorrection.submission_id }
            : {}),
        });
      } else
        await request("/ask/feedback", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            command_id: draft.command,
            text: draft.text,
            kind: correction ? "correction" : "update",
            owner_object_id: draft.owner,
            subject_object_ids:
              correction && draft.subject === correction.subject_object_ids[0]
                ? correction.subject_object_ids
                : draft.subject
                  ? [draft.subject]
                  : [],
            ...(draft.occurredAt
              ? {
                  occurred_at: draft.timeEdited
                    ? new Date(draft.occurredAt).toISOString()
                    : draft.occurredAt,
                }
              : {}),
            ...(correction
              ? { corrects_evidence_id: correction.evidence_id }
              : {}),
            ...(investigationId ? { investigation_id: investigationId } : {}),
          }),
        });
      setSaved(true);
      media.update([]);
      setDraft({ ...draft, text: "", command: crypto.randomUUID() });
      setMessage(
        "Your explanation is saved for review. It has not yet been adopted as company understanding.",
      );
    } catch {
      setMessage(
        "Saving could not be confirmed. Your writing is here; retry the same submission.",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="human-explanation">
      <p>
        Explain one recent example: what you did, what guided your decision, and
        when it works differently. Uncertainty is useful too.
      </p>
      {correction && (
        <p>This adds a correction. Your original report stays available.</p>
      )}
      <HumanContextFields
        value={draft}
        onChange={(v) => edit(v)}
        disabled={busy}
      />
      <label>
        When it happened (optional)
        <input
          type="datetime-local"
          disabled={busy}
          value={draft.timeEdited ? draft.occurredAt : ""}
          onChange={(e) =>
            edit({ occurredAt: e.target.value, timeEdited: true })
          }
        />
      </label>
      {draft.occurredAt && !draft.timeEdited && (
        <p>Original event time: {draft.occurredAt}</p>
      )}
      <label>
        Your explanation
        <textarea
          value={draft.text}
          maxLength={20000}
          disabled={busy}
          onChange={(e) => edit({ text: e.target.value })}
        />
      </label>
      <MediaAttachments
        files={media.files}
        onChange={(files) => {
          media.update(files);
          edit({});
        }}
        disabled={busy}
        recoveryIssue={media.recoveryIssue}
        onRecordingChange={media.setRecording}
      />
      <button
        type="button"
        onClick={save}
        disabled={
          busy ||
          media.recording ||
          saved ||
          !draft.owner ||
          !media.ready ||
          (!draft.text.trim() && !media.files.length)
        }
        aria-busy={busy}
      >
        {correction || mediaCorrection ? "Save correction" : "Save explanation"}
      </button>
      <p role="status">{message}</p>
    </div>
  );
}
