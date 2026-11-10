import type { ReactNode } from "react";
import type { AskResponse } from "../model";
import type { SourceContext } from "./SourceReading";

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

function readableBlocks(text: string) {
  return text.split(/\n\s*\n/).map((block, index) => {
    const lines = block.trim().split("\n");
    if (lines.every((line) => /^\s*[-*]\s+/.test(line)))
      return (
        <ul key={index}>
          {lines.map((line, i) => (
            <li key={i}>{readableText(line.replace(/^\s*[-*]\s+/, ""))}</li>
          ))}
        </ul>
      );
    if (lines.every((line) => /^\s*\d+[.)]\s+/.test(line)))
      return (
        <ol key={index}>
          {lines.map((line, i) => (
            <li key={i}>{readableText(line.replace(/^\s*\d+[.)]\s+/, ""))}</li>
          ))}
        </ol>
      );
    // Models sometimes return a long narrative despite a request for short points.
    // Reflow it without summarizing, deleting words or changing the citation group.
    const sentences = Array.from(
      new Intl.Segmenter("en", { granularity: "sentence" }).segment(block),
      (part) => part.segment,
    );
    if (block.length > 650 && sentences.length > 2) {
      const paragraphs: string[] = [];
      for (let i = 0; i < sentences.length; i += 2)
        paragraphs.push(sentences.slice(i, i + 2).join(""));
      return (
        <div key={index}>
          {paragraphs.map((paragraph, i) => (
            <p key={i}>{readableText(paragraph)}</p>
          ))}
        </div>
      );
    }
    return (
      <p key={index} style={{ whiteSpace: "pre-line" }}>
        {readableText(block)}
      </p>
    );
  });
}

export function CitedAnswer({
  segments,
  fallback,
  onOpenEvidence,
  relatedGoals,
  summary,
}: {
  segments?: AskResponse["segments"];
  fallback?: string | null;
  onOpenEvidence: (id: string, context?: SourceContext) => void;
  relatedGoals?: (ids: string[]) => ReactNode;
  summary?: AskResponse["summary_segment"];
}) {
  const sourceIds = [
    ...new Set(
      segments?.flatMap((part) => part.citations.map((c) => c.evidence_id)),
    ),
  ];
  if (summary) {
    const detail = segments?.filter(
      (segment) => segment.text.trim() !== summary.text.trim(),
    );
    // Identical wording can have independent evidence; disclose all of it once.
    const summaryCitations = [
      ...new Map(
        [
          ...summary.citations,
          ...(segments
            ?.filter((segment) => segment.text.trim() === summary.text.trim())
            .flatMap((segment) => segment.citations) ?? []),
        ].map((citation) => [citation.evidence_id, citation] as const),
      ).values(),
    ];
    const detailFallback =
      segments?.length || fallback === summary.text ? undefined : fallback;
    return (
      <>
        <div className="answer-summary">
          <CitedAnswer
            segments={[{ ...summary, citations: summaryCitations }]}
            onOpenEvidence={onOpenEvidence}
            relatedGoals={relatedGoals}
          />
        </div>
        {(!!detail?.length || !!detailFallback) && (
          <details className="answer-detail">
            <summary>Read full answer</summary>
            <CitedAnswer
              segments={detail}
              fallback={detailFallback}
              onOpenEvidence={onOpenEvidence}
              relatedGoals={relatedGoals}
            />
          </details>
        )}
      </>
    );
  }
  return segments?.length ? (
    <>
      {segments.map((segment, index) => (
        <div className="answer-segment" key={index}>
          {readableBlocks(segment.text)}
          {segment.citations.length > 0 && (
            <div
              className="answer-sources"
              role="group"
              aria-label={`Sources for paragraph ${index + 1}`}
            >
              <SourceDisclosure count={segment.citations.length}>
                {segment.citations.map((citation) => (
                  <button
                    key={citation.evidence_id}
                    className="source-open"
                    onClick={() =>
                      onOpenEvidence(citation.evidence_id, {
                        title: citation.document_title ?? undefined,
                        claim: segment.text,
                      })
                    }
                  >
                    {citation.document_title ??
                      `Source ${sourceIds.indexOf(citation.evidence_id) + 1}`}{" "}
                    ↗
                  </button>
                ))}
              </SourceDisclosure>
            </div>
          )}
          {relatedGoals?.(
            segment.citations.map((citation) => citation.evidence_id),
          )}
        </div>
      ))}
    </>
  ) : fallback ? (
    <div className="answer-segment">{readableBlocks(fallback)}</div>
  ) : null;
}

function SourceDisclosure({
  count,
  children,
}: {
  count: number;
  children: ReactNode;
}) {
  return count > 2 ? (
    <details className="answer-sources-disclosure">
      <summary>{count} supporting sources</summary>
      <div className="answer-source-buttons">{children}</div>
    </details>
  ) : (
    <>{children}</>
  );
}
