import { useEffect, useState } from "react";
import { HumanReportComposer } from "./HumanReportComposer";
import { contribution, type Contribution } from "../api/humanReports";
import { z } from "zod";
import { request } from "../api/client";
import { SavedMediaContributions } from "./MediaOriginal";
import "../design/human-questions.css";

import {
  QuestionReply,
  CurrentUnderstanding,
  type Question,
} from "./QuestionReply";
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
      <SavedMediaContributions />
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
