import type { ReactNode } from "react";
import type { AskResponse } from "../model";

function readableText(text: string) {
  return text
    .split(/(\*\*[^*]+\*\*|`[^`]+`)/g)
    .map((part, index) =>
      part.startsWith("**") && part.endsWith("**") ? (
        <strong key={index}>{part.slice(2, -2)}</strong>
      ) : part.startsWith("`") && part.endsWith("`") ? (
        <code key={index}>{part.slice(1, -1)}</code>
      ) : (
        part
      ),
    );
}

export function CitedAnswer({
  segments,
  fallback,
  onOpenEvidence,
  relatedGoals,
}: {
  segments?: AskResponse["segments"];
  fallback?: string | null;
  onOpenEvidence: (id: string) => void;
  relatedGoals?: (ids: string[]) => ReactNode;
}) {
  const sourceIds = [
    ...new Set(
      segments?.flatMap((part) => part.citations.map((c) => c.evidence_id)),
    ),
  ];
  return segments?.length ? (
    <>
      {segments.map((segment, index) => (
        <div className="answer-segment" key={index}>
          <p>{readableText(segment.text)}</p>
          {segment.citations.length > 0 && (
            <div
              className="answer-sources"
              aria-label={`Sources for paragraph ${index + 1}`}
            >
              {segment.citations.map((citation) => (
                <button
                  key={citation.evidence_id}
                  className="source-open"
                  onClick={() => onOpenEvidence(citation.evidence_id)}
                >
                  {citation.document_title ??
                    `Source ${sourceIds.indexOf(citation.evidence_id) + 1}`}{" "}
                  ↗
                </button>
              ))}
            </div>
          )}
          {relatedGoals?.(
            segment.citations.map((citation) => citation.evidence_id),
          )}
        </div>
      ))}
    </>
  ) : fallback ? (
    <p className="answer-segment">{readableText(fallback)}</p>
  ) : null;
}
