import type { EvidenceSource } from "../model";

// Presentation only. Exact recorded bytes remain available in the source drawer.
export function sourceReading(source: EvidenceSource) {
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
  const title =
    source.kind === "ticket" && metadata.length
      ? lines.shift()?.trim()
      : undefined;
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
