import { useState, type FormEvent } from "react";
import {
  analyticsApi,
  type AnalyticsFinding,
  type CollectionProgress,
  type PreferenceEdit,
} from "../api/analytics";
import { ApiError } from "../api/client";
import { ArtifactDownload } from "./ArtifactDownload";

const statuses: Record<CollectionProgress["state"], string> = {
  awaiting_payment: "Awaiting payment",
  checking_erp: "Waiting for ERP payment evidence",
  missed: "Promise overdue",
  part_paid: "Partly paid",
  paid: "Promise paid",
};

export function CollectionActions({
  finding,
  collection,
  revision,
  modelAvailable,
  pending,
  onSave,
}: {
  finding: AnalyticsFinding;
  collection?: CollectionProgress | null;
  revision: number;
  modelAvailable: boolean;
  pending: boolean;
  onSave: (change: PreferenceEdit) => Promise<unknown>;
}) {
  const [mode, setMode] = useState<"promise" | "follow_up">();
  const [note, setNote] = useState("");
  const [review, setReview] = useState(false);
  const [amount, setAmount] = useState("");
  const [date, setDate] = useState("");
  const [question, setQuestion] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reading, setReading] = useState(false);
  const finding_id = finding.finding_id;

  function changeMode(next?: typeof mode) {
    setMode(next);
    setNote("");
    setReview(false);
    setAmount("");
    setDate("");
    setQuestion(null);
    setError(null);
  }

  async function readUpdate() {
    setReading(true);
    setError(null);
    try {
      const result = await analyticsApi.previewPromise(finding_id, note.trim());
      setAmount(result.amount ?? "");
      setDate(result.due_date ?? "");
      setQuestion(result.question);
    } catch {
      setQuestion("Enter the promised amount and date below.");
    } finally {
      setReading(false);
      setReview(true);
    }
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    if (mode === "promise" && !review) {
      if (modelAvailable) await readUpdate();
      else setReview(true);
      return;
    }
    try {
      await onSave(
        mode === "follow_up"
          ? {
              operation: "collection_follow_up",
              finding_id,
              note: note.trim(),
              next_follow_up: date || null,
            }
          : {
              operation: "promise",
              finding_id,
              snapshot_revision: revision,
              note: note.trim(),
              amount,
              due_date: date,
            },
      );
      changeMode();
    } catch (failure) {
      setError(
        failure instanceof ApiError
          ? failure.message
          : "Refresh results and try saving the update again.",
      );
    }
  }

  return (
    <div className="analytics-finding-actions">
      {collection && (
        <>
          <p>
            <strong>{statuses[collection.state]}</strong>
            {" · "}
            {collection.promise.currency} {collection.verified_amount} verified
            {" of "}
            {collection.promise.amount} promised for{" "}
            {collection.promise.due_date}
          </p>
          <p>{collection.promise.note}</p>
          {collection.promise.follow_up_note && (
            <p>{collection.promise.follow_up_note}</p>
          )}
          {collection.state !== "paid" && (
            <p>
              {collection.follow_up_due ? "Follow-up due" : "Next follow-up"}
              {" · "}
              {collection.next_follow_up}
            </p>
          )}
          {collection.source_rows.length > 0 && (
            <ArtifactDownload
              file={collection.source}
              load={(signal) =>
                analyticsApi.original(
                  "receivables",
                  collection.snapshot_revision,
                  signal,
                )
              }
            >
              Download payment evidence (ERP rows{" "}
              {collection.source_rows.join(", ")})
            </ArtifactDownload>
          )}
        </>
      )}
      {!mode && (
        <>
          {finding.status === "open" && (
            <button
              type="button"
              className="analytics-secondary"
              onClick={() => changeMode("promise")}
            >
              {collection ? "Record new promise" : "Record payment promise"}
            </button>
          )}
          {collection && collection.state !== "paid" && (
            <button
              type="button"
              className="analytics-secondary"
              onClick={() => changeMode("follow_up")}
            >
              Log follow-up
            </button>
          )}
        </>
      )}
      {mode && (
        <form onSubmit={save}>
          <fieldset disabled={pending || reading}>
            <label>
              {mode === "promise" ? "Dealer’s promise" : "What happened?"}
              <textarea
                value={note}
                rows={2}
                required
                maxLength={1000}
                onChange={(event) => {
                  setNote(event.target.value);
                  if (review) {
                    setReview(false);
                    setAmount("");
                    setDate("");
                    setQuestion(null);
                  }
                }}
              />
            </label>
            {review && (
              <>
                {question && <p role="status">{question}</p>}
                <label>
                  Promised amount {finding.unit ? `(${finding.unit})` : ""}
                  <input
                    required
                    inputMode="decimal"
                    value={amount}
                    onChange={(event) => setAmount(event.target.value)}
                  />
                </label>
              </>
            )}
            {(review || mode === "follow_up") && (
              <label>
                {review
                  ? "Promised date"
                  : "Next follow-up (defaults to tomorrow)"}
                <input
                  type="date"
                  required={review}
                  value={date}
                  onChange={(event) => setDate(event.target.value)}
                />
              </label>
            )}
            {error && (
              <p role="alert" className="local-error">
                {error}
              </p>
            )}
            <button
              type="submit"
              className="analytics-secondary"
              disabled={!note.trim()}
            >
              {mode === "follow_up"
                ? "Save follow-up"
                : review
                  ? "Save promise"
                  : "Continue"}
            </button>
            {mode === "promise" && !review && modelAvailable && (
              <button
                type="button"
                className="analytics-secondary"
                onClick={() => setReview(true)}
              >
                Enter manually
              </button>
            )}
            <button
              type="button"
              className="analytics-secondary"
              onClick={() => changeMode()}
            >
              Cancel
            </button>
          </fieldset>
        </form>
      )}
    </div>
  );
}
