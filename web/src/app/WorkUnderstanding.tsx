import { useState } from "react";
import { api, request } from "../api/client";
import {
  understanding,
  type WorkUnderstanding as Reading,
} from "../api/humanReports";
import type { AskResponse } from "../model";
import { useGoalDraft } from "./GoalDrafts";
import { HumanContextFields } from "./HumanContextFields";
import { HumanReportComposer } from "./HumanReportComposer";
import { CitedAnswer } from "./CitedAnswer";
export function WorkUnderstanding({
  onOpenEvidence,
  canAsk,
  canReport,
}: {
  onOpenEvidence: (id: string) => void;
  canAsk: boolean;
  canReport: boolean;
}) {
  const [opened, setOpened] = useState(false);
  return (
    <details
      className="human-questions"
      onToggle={(e) => setOpened(e.currentTarget.open)}
    >
      <summary>Understand this work</summary>
      {opened && <ReadingPanel {...{ onOpenEvidence, canAsk, canReport }} />}
    </details>
  );
}
function ReadingPanel({
  onOpenEvidence,
  canAsk,
  canReport,
}: {
  onOpenEvidence: (id: string) => void;
  canAsk: boolean;
  canReport: boolean;
}) {
  const [draft, setDraft] = useGoalDraft(
    "work-understanding",
    { owner: "", subject: "", since: "", question: "", answerId: "" },
    (v) => !!v.question,
  );
  const [reading, setReading] = useState<Reading | null>(null);
  const [answer, setAnswer] = useState<AskResponse | null>(null);
  const [observation, setObservation] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  async function load(offset = 0) {
    setBusy(true);
    setMessage("");
    setAnswer(null);
    try {
      const params = new URLSearchParams({
        owner_object_id: draft.owner,
        offset: String(offset),
        ...(draft.subject ? { subject_object_id: draft.subject } : {}),
        ...(draft.since ? { since: new Date(draft.since).toISOString() } : {}),
      });
      setReading(
        understanding.parse(await request(`/understanding?${params}`)),
      );
    } catch {
      setReading(null);
      setMessage(
        "Understanding is unavailable. Check the context and current access, then try again.",
      );
    } finally {
      setBusy(false);
    }
  }
  async function ask(recover = false) {
    setBusy(true);
    setAnswer(null);
    setMessage("");
    try {
      const result = recover
        ? await api.resumeAsk(draft.answerId, "work-understanding")
        : await api.ask(
            draft.question,
            undefined,
            "quick_answer",
            {
              understanding_context: {
                owner_object_id: draft.owner,
                ...(draft.subject ? { subject_object_id: draft.subject } : {}),
                ...(draft.since
                  ? { since: new Date(draft.since).toISOString() }
                  : {}),
              },
            },
            "work-understanding",
          );
      setAnswer(result);
      setDraft({ ...draft, answerId: result.conversation_id, question: "" });
    } catch {
      setMessage(
        "The answer is unavailable. Your question is preserved. Use the saved answer link to recover an accepted request.",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <div>
      <HumanContextFields
        path="/understanding"
        value={draft}
        onChange={(v) => {
          setDraft({ ...draft, ...v });
          setReading(null);
          setAnswer(null);
          setObservation(null);
        }}
        disabled={busy}
      />
      <label>
        Understanding updated since (optional)
        <input
          type="date"
          value={draft.since}
          disabled={busy}
          onChange={(e) => {
            setDraft({ ...draft, since: e.target.value });
            setReading(null);
            setAnswer(null);
          }}
        />
      </label>
      <button disabled={busy || !draft.owner} onClick={() => load()}>
        Read current understanding
      </button>
      {reading && (
        <>
          <h3>{reading.subject_name}</h3>
          <p>{reading.coverage}</p>
          {!reading.entries.length && (
            <p>
              No visible entries in this period. This does not mean nothing
              happened.
            </p>
          )}
          {reading.entries.map((e) => (
            <article key={e.entry_version_id}>
              <p>{e.statement}</p>
              <p>
                {e.formation === "observed"
                  ? "Reported observation"
                  : "Synthesized account"}{" "}
                · Updated {new Date(e.updated_at).toLocaleString()}
              </p>
              {e.effective_at && (
                <p>
                  Reported effective time:{" "}
                  {new Date(e.effective_at).toLocaleString()}
                </p>
              )}
              {e.evidence_ids.map((id, index) => (
                <button key={id} onClick={() => onOpenEvidence(id)}>
                  Open original {index + 1}
                </button>
              ))}
            </article>
          ))}
          {reading.next_offset !== null && (
            <button disabled={busy} onClick={() => load(reading.next_offset!)}>
              Next entries
            </button>
          )}
          {reading.practices.map((p) => (
            <article key={p.capability_id}>
              <h4>{p.name}</h4>
              <p>{p.outcome}</p>
              <p>{p.needs_review ? "Needs review" : "Descriptive practice"}</p>
              <ol>
                {p.steps.map((step) => (
                  <li key={step.key}>
                    {step.action} — {step.role}
                  </li>
                ))}
              </ol>
              {p.handoffs.map((h, index) => (
                <p key={index}>
                  Handoff ({h.source_step} → {h.target_step}): {h.transferred}.
                  When: {h.condition}
                </p>
              ))}
              {p.episodes.map((e) => (
                <p key={e.key}>Reported case: {e.summary}</p>
              ))}
              {p.conditions.map((c) => (
                <p key={c}>Condition: {c}</p>
              ))}
              {p.exclusions.map((c) => (
                <p key={c}>Does not cover: {c}</p>
              ))}
              {p.unknowns.map((c) => (
                <p key={c}>Unknown: {c}</p>
              ))}
            </article>
          ))}
          {reading.inquiries.map((q) => (
            <article key={q.investigation_id}>
              <p>{q.working_state}</p>
              <p>
                Still to understand:{" "}
                {q.next_needed ?? "No next evidence recorded."}
              </p>
              {canReport && (
                <button onClick={() => setObservation(q.investigation_id)}>
                  Record what happened
                </button>
              )}
            </article>
          ))}
          {observation && (
            <HumanReportComposer
              key={observation}
              investigationId={observation}
              initialOwner={reading.owner_object_id}
              initialSubject={reading.subject_object_id}
            />
          )}
        </>
      )}
      {canAsk && (
        <>
          <label>
            Ask about this context
            <textarea
              value={draft.question}
              disabled={busy}
              onChange={(e) => setDraft({ ...draft, question: e.target.value })}
            />
          </label>
          <button
            disabled={busy || !draft.owner || !draft.question.trim()}
            onClick={() => ask()}
          >
            Ask Fyralis
          </button>
        </>
      )}
      {draft.answerId && (
        <button disabled={busy} onClick={() => ask(true)}>
          Reopen saved answer
        </button>
      )}
      {answer && (
        <CitedAnswer
          segments={answer.segments}
          fallback={answer.answer}
          onOpenEvidence={onOpenEvidence}
        />
      )}
      <p role="status">{message}</p>
    </div>
  );
}
