import type { ReactNode } from "react";
import type { AskResponse } from "../model";
import type { SourceContext } from "./SourceReading";
import "../design/answer-comparison.css";
import { ReadingArrow } from "./ReadingArrow";
import { ProductIcon } from "./ProductIcon";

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
    const cells = (line: string) =>
      line
        .trim()
        .replace(/^\||\|$/g, "")
        .split(/(?<!\\)\|/)
        .map((value) => value.trim().replace(/\\\|/g, "|"));
    if (
      lines.length >= 3 &&
      lines[0].includes("|") &&
      cells(lines[1]).every((cell) => /^:?-{3,}:?$/.test(cell))
    ) {
      const headings = cells(lines[0]);
      const rows = lines.slice(2).map(cells);
      if (
        cells(lines[1]).length === headings.length &&
        rows.every((row) => row.length === headings.length)
      )
        return (
          <div
            className="answer-comparison"
            key={index}
            role="region"
            aria-label="Comparison table"
            tabIndex={0}
          >
            <table>
              <thead>
                <tr>
                  {headings.map((heading, i) => (
                    <th key={i} scope="col">
                      {readableText(heading)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((row, i) => (
                  <tr key={i}>
                    {row.map((cell, j) => (
                      <td key={j}>{readableText(cell)}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        );
    }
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
        <ol key={index} start={Number.parseInt(lines[0], 10)}>
          {lines.map((line, i) => (
            <li key={i} value={Number.parseInt(line, 10)}>
              {readableText(line.replace(/^\s*\d+[.)]\s+/, ""))}
            </li>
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
  showSources = true,
}: {
  segments?: AskResponse["segments"];
  fallback?: string | null;
  onOpenEvidence: (id: string, context?: SourceContext) => void;
  relatedGoals?: (ids: string[]) => ReactNode;
  summary?: AskResponse["summary_segment"];
  showSources?: boolean;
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
            showSources={showSources}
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
              showSources={showSources}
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
          {showSources && segment.citations.length > 0 && (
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
                    aria-label={`${citation.document_title ?? `Source ${sourceIds.indexOf(citation.evidence_id) + 1}`} ↗`}
                    onClick={() =>
                      onOpenEvidence(citation.evidence_id, {
                        title: citation.document_title ?? undefined,
                        claim: segment.text,
                      })
                    }
                  >
                    {citation.document_title ??
                      `Source ${sourceIds.indexOf(citation.evidence_id) + 1}`}{" "}
                    <ReadingArrow />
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

export function AnswerSources({
  answer,
  onOpenEvidence,
}: {
  answer: AskResponse;
  onOpenEvidence: (id: string, context?: SourceContext) => void;
}) {
  const passages = [
    ...(answer.summary_segment ? [answer.summary_segment] : []),
    ...(answer.segments ?? []),
  ];
  const citations = [
    ...new Map(
      passages.flatMap((passage) =>
        passage.citations.map(
          (citation) => [citation.evidence_id, citation] as const,
        ),
      ),
    ).values(),
  ];
  if (!citations.length && !answer.coverage_statement) return null;
  const documents = new Map<string, typeof citations>();
  for (const citation of citations) {
    const key = citation.source_locator || citation.evidence_id;
    documents.set(key, [...(documents.get(key) ?? []), citation]);
  }
  const claimsFor = (ids: Set<string>) =>
    [
      ...new Set(
        passages
          .filter((p) => p.citations.some((c) => ids.has(c.evidence_id)))
          .map((p) => p.text),
      ),
    ].join("\n\n");
  const sourceButton = (
    citation: (typeof citations)[number],
    index?: number,
  ) => (
    <button
      key={citation.evidence_id}
      type="button"
      className="source-open"
      aria-label="Read original source ↗"
      onClick={() =>
        onOpenEvidence(citation.evidence_id, {
          title: citation.document_title ?? undefined,
          claim: claimsFor(new Set([citation.evidence_id])),
        })
      }
    >
      {index === undefined
        ? "Read original source"
        : `Read passage ${index + 1}`}{" "}
      <ReadingArrow />
    </button>
  );
  return (
    <details
      key={answer.conversation_id}
      className="conversation-basis answer-source-inventory"
    >
      <summary>
        How we know
        {citations.length
          ? ` · ${documents.size} ${documents.size === 1 ? "source" : "sources"}`
          : ""}
      </summary>
      {answer.coverage_statement &&
        (/watermark|canonical semantic|semantic processing|deferred.*search/i.test(
          answer.coverage_statement,
        ) ? (
          <>
            <p>This answer has limits in the company context it covers.</p>
            <details className="answer-diagnostics">
              <summary>Coverage details</summary>
              <p>{answer.coverage_statement}</p>
            </details>
          </>
        ) : (
          <p>{answer.coverage_statement}</p>
        ))}
      <div className="evidence-list">
        {[...documents.entries()].map(([key, items], index) => {
          const title =
            items[0].document_title ??
            items[0].source_locator ??
            `Source ${index + 1}`;
          const claim = claimsFor(new Set(items.map((c) => c.evidence_id)));
          const preview =
            claim.length > 180
              ? claim.slice(
                  0,
                  claim.lastIndexOf(" ", 180) > 100
                    ? claim.lastIndexOf(" ", 180)
                    : 180,
                ) + "…"
              : claim;
          return (
            <article key={key}>
              <div className="source-identity">
                <ProductIcon name="document" size={16} />
                <strong>{title}</strong>
              </div>
              <p className="source-claim-preview">{preview}</p>
              {items.length === 1 ? (
                sourceButton(items[0])
              ) : (
                <details className="source-passages">
                  <summary>{items.length} cited passages</summary>
                  <div>
                    {items.map((citation, i) => sourceButton(citation, i))}
                  </div>
                </details>
              )}
            </article>
          );
        })}
      </div>
    </details>
  );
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
