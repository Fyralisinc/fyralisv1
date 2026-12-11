import type { EvidenceSource } from "../model";
import type { ReactNode } from "react";
import type { WorkflowEvidenceScope } from "../api/workflowEvidence";

export interface SourceContext {
  title?: string;
  claim?: string;
  humanReport?: boolean;
  workflowEvidence?: WorkflowEvidenceScope;
  askRequestId?: string;
}

export function workflowOriginal(
  source: EvidenceSource,
  scope?: WorkflowEvidenceScope,
) {
  if (
    !scope ||
    (!scope.coverage && scope.caseId === undefined) ||
    !source.source_locator.startsWith("workspace-artifact:")
  )
    return undefined;
  // The signed case and coverage reads send the accepted artifact and revision
  // before the permitted rows (or the reason no rows were returned).
  const headerEnd = source.content.indexOf("\n\n");
  if (headerEnd < 0) return undefined;
  const header = /^([^\n]+)\n(Accepted revision [0-9]+)$/.exec(
    source.content.slice(0, headerEnd),
  );
  if (!header) return undefined;
  return {
    artifact: header[1],
    revision: header[2],
    body: source.content.slice(headerEnd + 2),
  };
}

export function matchingSourcePassages(text: string, query: string) {
  const needle = query.trim().toLocaleLowerCase();
  return needle
    ? text
        .split(/\n\s*\n/)
        .filter((block) => block.toLocaleLowerCase().includes(needle))
    : [];
}

export function SourceFinder({
  text,
  query,
  onQuery,
  children,
}: {
  text: string;
  query: string;
  onQuery: (query: string) => void;
  children?: ReactNode;
}) {
  const needle = query.trim().toLocaleLowerCase();
  const matches = matchingSourcePassages(text, query);
  return (
    <div className="source-finder">
      <label>
        Find in this source
        <input
          type="search"
          value={query}
          placeholder="Search the original text…"
          onChange={(event) => onQuery(event.target.value)}
        />
      </label>
      {needle && (
        <section aria-label="Matching original passages">
          <p role="status">
            {matches.length
              ? `${matches.length} matching passage${matches.length === 1 ? "" : "s"}`
              : "No exact matches. Try a shorter phrase."}
          </p>
          {matches.map((block, index) => (
            <blockquote key={index}>
              <SourceReading text={block} />
            </blockquote>
          ))}
        </section>
      )}
      {!needle && children}
    </div>
  );
}

// Presentation only. Exact recorded bytes remain available in the source drawer.
export function sourceReading(source: EvidenceSource, humanReport = false) {
  if (humanReport) {
    const [body, ...quoted] = source.content.split(
      "\n\nQuoted reading context (not independently verified):\n",
    );
    return {
      title: "Your update",
      ticket: undefined,
      metadata: quoted.length
        ? [
            "Quoted earlier context (not independently verified):",
            quoted.join("\n\n"),
          ]
        : [],
      body,
    };
  }
  const lines = source.content.split("\n");
  const metadata: string[] = [];
  while (lines.length && (!lines[0].trim() || /^Jira [^:]+:/.test(lines[0]))) {
    const line = lines.shift()!;
    if (line.trim()) metadata.push(line);
  }
  const ticket = metadata
    .find((line) => line.startsWith("Jira issue:"))
    ?.slice(11)
    .trim();
  const documentHeading =
    source.kind === "document"
      ? /^#{1,6}\s+(.+)$/.exec(lines[0]?.trim() ?? "")
      : null;
  if (documentHeading) {
    lines.shift();
    while (lines.length && /^Participants:/.test(lines[0]))
      metadata.push(lines.shift()!);
  }
  const title =
    documentHeading?.[1] ??
    (source.kind === "ticket" && metadata.length
      ? lines.shift()?.trim()
      : undefined);
  return {
    title:
      title ||
      (source.kind === "message"
        ? "Message"
        : source.kind === "ticket"
          ? "Ticket"
          : source.kind === "document"
            ? "Document"
            : "Source"),
    ticket,
    metadata,
    body: lines.join("\n").trim() || source.content,
  };
}

function inline(text: string) {
  return text
    .split(/(\{\{[^}]+\}\}|`[^`]+`)/g)
    .map((part, i) =>
      part.startsWith("{{") && part.endsWith("}}") ? (
        <code key={i}>{part.slice(2, -2)}</code>
      ) : part.startsWith("`") && part.endsWith("`") ? (
        <code key={i}>{part.slice(1, -1)}</code>
      ) : (
        part
      ),
    );
}
export function SourceReading({ text }: { text: string }) {
  return (
    <>
      {text.split(/\n\s*\n/).map((block, i) => {
        const heading = /^h[1-6]\.\s+(.+)$/.exec(block.trim());
        if (heading) return <h3 key={i}>{heading[1]}</h3>;
        const lines = block.split("\n");
        if (lines.every((line) => /^\*\s+/.test(line)))
          return (
            <ul key={i}>
              {lines.map((line, n) => (
                <li key={n}>{inline(line.slice(2))}</li>
              ))}
            </ul>
          );
        return <p key={i}>{inline(block)}</p>;
      })}
    </>
  );
}
