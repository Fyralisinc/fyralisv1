import { useEffect, useState } from "react";
import { HumanReportComposer } from "./HumanReportComposer";
import { contribution, type Contribution } from "../api/humanReports";
import { z } from "zod";
import { request } from "../api/client";
import { useGoalDraft } from "./GoalDrafts";
import "../design/human-questions.css";

type Question = {
  question_id: string;
  question: string;
  resolution_need: string;
  revision: number;
  human_question: { routing_reason: string };
};
type Receipt = { evidence_id: string; status: string };
type Understanding = {
  investigation_id: string;
  working_state: string | null;
  next_needed: string | null;
};
function CurrentUnderstanding({ items }: { items: Understanding[] }) {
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
function QuestionReply({
  item,
  refresh,
  initialCorrection,
}: {
  item: Question;
  refresh: () => void;
  initialCorrection?: string;
}) {
  const [draft, setDraft] = useGoalDraft(
    `human-question:${item.question_id}:${initialCorrection ?? "initial"}`,
    { text: "", command: crypto.randomUUID() },
    (v) => !!v.text,
  );
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [receipt, setReceipt] = useState<Receipt | null>(null);
  const [correctionId, setCorrectionId] = useState(initialCorrection);
  const [understanding, setUnderstanding] = useState<Understanding[]>([]);
  async function send() {
    if (busy || !draft.text.trim()) return;
    setBusy(true);
    setMessage("");
    try {
      const saved = await request<Receipt>(
        `/human-questions/${encodeURIComponent(item.question_id)}/replies`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            command_id: draft.command,
            response_text: draft.text,
            ...(correctionId ? { corrects_evidence_id: correctionId } : {}),
          }),
        },
      );
      setReceipt(saved);
      setDraft({ text: "", command: crypto.randomUUID() });
      setMessage(
        "Your answer is saved. Fyralis will review it when processing is available.",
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
      <h3>{item.question}</h3>
      <p>{item.human_question.routing_reason}</p>
      {!receipt && (
        <>
          <label>
            Your answer
            <textarea
              value={draft.text}
              maxLength={20000}
              onChange={(e) =>
                setDraft({ text: e.target.value, command: crypto.randomUUID() })
              }
              disabled={busy}
            />
          </label>
          <div>
            <button
              onClick={send}
              disabled={busy || !draft.text.trim()}
              aria-busy={busy}
            >
              Save answer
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
          onClick={() => {
            setCorrectionId(receipt.evidence_id);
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
                status: string;
                current: Understanding[];
              }>(
                `/human-reports/${encodeURIComponent(receipt.evidence_id)}/status`,
              );
              setUnderstanding(status.current ?? []);
              setMessage(
                status.status === "complete"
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
export function HumanQuestions({
  showAttention = false,
}: {
  showAttention?: boolean;
}) {
  const [attention, setAttention] = useState(0);
  useEffect(() => {
    if (!showAttention) return;
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    async function refreshAttention() {
      setAttention(0);
      try {
        const r = await request<{ count: number; refresh_at: string | null }>(
          "/human-questions/attention",
        );
        if (!active) return;
        setAttention(r.count);
        if (r.refresh_at)
          timer = setTimeout(
            () => {
              setAttention(0);
              void refreshAttention();
            },
            Math.max(1000, new Date(r.refresh_at).getTime() - Date.now()),
          );
      } catch {
        if (active) setAttention(0);
      }
    }
    void refreshAttention();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [showAttention]);
  const [items, setItems] = useState<Question[]>([]);
  const [state, setState] = useState("loading");
  async function refresh() {
    setState("loading");
    try {
      const result = await request<{ items: Question[] }>("/human-questions");
      setItems(result.items);
      setState("ready");
    } catch {
      setState("error");
    }
  }
  useEffect(() => {
    let active = true;
    request<{ items: Question[] }>("/human-questions")
      .then((r) => {
        if (active) {
          setItems(r.items);
          setState("ready");
        }
      })
      .catch(() => {
        if (active) setState("error");
      });
    return () => {
      active = false;
    };
  }, []);
  return (
    <details className="human-questions">
      <summary>
        Questions for you
        {attention > 0 ? ` · ${attention} ready during your agreed window` : ""}
      </summary>
      {state === "loading" && <p role="status">Loading your questions…</p>}
      {state === "error" && (
        <p role="alert">
          Your questions couldn’t be loaded.{" "}
          <button onClick={refresh}>Retry</button>
        </p>
      )}
      {state === "ready" && !items.length && (
        <p>
          No questions need your answer. You can share an observation below.
        </p>
      )}
      {items.map((item) => (
        <QuestionReply key={item.question_id} item={item} refresh={refresh} />
      ))}
      <button onClick={refresh}>Refresh questions</button>
      <VoluntaryObservation />
      <SavedContributions />
    </details>
  );
}

function VoluntaryObservation() {
  const [opened, setOpened] = useState(false);
  return (
    <details onToggle={(e) => setOpened(e.currentTarget.open)}>
      <summary>Explain this work or share an observation</summary>
      {opened && <HumanReportComposer />}
    </details>
  );
}
function SavedContributions() {
  const [items, setItems] = useState<Contribution[]>([]);
  const [reportCorrection, setReportCorrection] = useState<Contribution | null>(
    null,
  );
  const [message, setMessage] = useState("");
  const [correction, setCorrection] = useState<{
    card: Question;
    evidenceId: string;
  } | null>(null);
  return (
    <details>
      <summary>Saved contributions</summary>
      <button
        onClick={async () => {
          try {
            const result = await request<{ items: typeof items }>(
              "/human-reports",
            );
            setItems(z.array(contribution).parse(result.items));
            setMessage(
              result.items.length
                ? ""
                : "No saved contributions are available.",
            );
          } catch {
            setMessage("Saved contributions couldn’t be loaded. Try again.");
          }
        }}
      >
        Load saved contributions
      </button>
      <p role="status">{message}</p>
      {items.map((item) => (
        <article key={item.evidence_id}>
          <p style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
            {item.text}
          </p>
          <p>
            {item.status === "complete"
              ? "Reviewed"
              : item.issue
                ? item.issue.message
                : "Saved; review pending"}
          </p>
          <CurrentUnderstanding items={item.current ?? []} />
          {!item.question_id && item.owner_object_id && (
            <button onClick={() => setReportCorrection(item)}>
              Correct this report
            </button>
          )}
          {item.issue && (
            <button
              onClick={async () => {
                try {
                  await request(
                    `/human-reports/${encodeURIComponent(item.evidence_id)}/reconsider`,
                    { method: "POST" },
                  );
                  setMessage(
                    "Review requested. Completed intake will be reused.",
                  );
                } catch {
                  setMessage(
                    "Review is unavailable. Your saved report remains unchanged.",
                  );
                }
              }}
            >
              Request review again
            </button>
          )}
          {item.question_id && (
            <button
              onClick={async () => {
                try {
                  const card = await request<Question>(
                    `/human-questions/${encodeURIComponent(item.question_id!)}`,
                  );
                  setCorrection({ card, evidenceId: item.evidence_id });
                } catch {
                  setMessage(
                    "This answer is no longer available for correction.",
                  );
                }
              }}
            >
              Correct this answer
            </button>
          )}
        </article>
      ))}
      {reportCorrection && (
        <HumanReportComposer
          key={reportCorrection.evidence_id}
          correction={reportCorrection}
        />
      )}
      {correction && (
        <QuestionReply
          key={correction.evidenceId}
          item={correction.card}
          initialCorrection={correction.evidenceId}
          refresh={() => setCorrection(null)}
        />
      )}
    </details>
  );
}
