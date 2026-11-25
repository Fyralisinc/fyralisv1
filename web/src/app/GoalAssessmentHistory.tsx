import { ProductIcon } from "./ProductIcon";
import { useEffect, useRef, useState } from "react";
import { currentSessionVersion, request } from "../api/client";
import type { GapRead } from "../model";
import { briefDate } from "./goalPresentation";

/** Explicit history never supplies current checks, recommendations or execution authority. */
export function GoalAssessmentHistory({
  goalId,
  goalVersionId,
  onOpenEvidence,
}: {
  goalId: string;
  goalVersionId: string;
  onOpenEvidence: (id: string) => void;
}) {
  const [assessment, setAssessment] = useState<GapRead>();
  const [busy, setBusy] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState("");
  const [cursor, setCursor] = useState<string | null>(null);
  const epoch = useRef(0);
  useEffect(
    () => () => {
      ++epoch.current;
    },
    [],
  );
  const read = async (nextCursor?: string) => {
    const token = ++epoch.current;
    const session = currentSessionVersion();
    setBusy(true);
    setLoaded(true);
    setError("");
    setAssessment(undefined);
    try {
      const query = new URLSearchParams({ limit: "1" });
      if (nextCursor) query.set("cursor", nextCursor);
      const page = await request<{
        assessments: GapRead[];
        next_cursor: string | null;
      }>(`/goals/${encodeURIComponent(goalId)}/gap/history?${query}`);
      if (token !== epoch.current || session !== currentSessionVersion())
        return;
      setAssessment(page.assessments[0]);
      setCursor(page.next_cursor);
    } catch {
      if (token !== epoch.current || session !== currentSessionVersion())
        return;
      setCursor(null);
      setError(
        "The earlier assessment could not be read under your current access.",
      );
    } finally {
      if (token === epoch.current && session === currentSessionVersion())
        setBusy(false);
    }
  };
  return (
    <details
      className="brief-assessment-history"
      onToggle={(event) => {
        if (event.currentTarget.open && !loaded && !busy) void read();
      }}
    >
      <summary>Read an earlier assessment</summary>
      <p className="brief-scope-note">
        Historical context only. It does not establish current progress or
        authorize work.
      </p>
      {busy && <p role="status">Reading the authorized saved assessment…</p>}
      {error && (
        <p role="alert">
          {error} <button onClick={() => void read()}>Try again</button>
        </p>
      )}
      {!busy && !error && loaded && !assessment && (
        <p>No earlier assessment is available under your current access.</p>
      )}
      {!busy && assessment && (
        <article aria-label="Earlier assessment">
          <strong>{assessment.brief?.title ?? "Saved assessment"}</strong>
          <small>
            {assessment.assessed_at
              ? `Assessed ${briefDate(assessment.assessed_at)} · `
              : ""}
            {assessment.goal_version_id !== goalVersionId
              ? "Earlier goal version"
              : "Earlier assessment"}
          </small>
          <p>{assessment.brief?.position ?? assessment.text}</p>
          {(assessment.brief?.evidence_ids ?? []).map((id, index) => (
            <button key={id} onClick={() => onOpenEvidence(id)}>
              Earlier source {index + 1}{" "}
              <ProductIcon name="external" size={16} />
            </button>
          ))}
        </article>
      )}
      {!busy && cursor && (
        <button onClick={() => void read(cursor)}>Read older assessment</button>
      )}
    </details>
  );
}
