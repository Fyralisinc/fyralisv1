import type { AskResponse } from "../model";

type Reply = Pick<AskResponse, "segments" | "answer" | "coverage_statement"> &
  Partial<Pick<AskResponse, "message_receipt">>;
export type ConversationTurn = { question: string; answer?: Reply };

export function answerText(answer: Reply): string {
  if (answer.segments?.length)
    return answer.segments.map((segment) => segment.text).join("\n\n");
  const text = answer.answer ?? "";
  return answer.coverage_statement && text.endsWith(answer.coverage_statement)
    ? text.slice(0, -answer.coverage_statement.length).trim()
    : text;
}

// Context excerpts are explicitly incomplete. Never use this to shorten the displayed answer.
function excerpt(text: string, limit: number): string {
  if (text.length <= limit) return text;
  const omitted = "\n[Middle omitted from conversation context.]\n";
  if (limit <= omitted.length) return "[Context omitted]".slice(0, limit);
  const available = limit - omitted.length;
  const head = text.slice(0, Math.ceil(available / 2)).replace(/\s+\S*$/, "");
  const tail = text.slice(-Math.floor(available / 2)).replace(/^\S*\s+/, "");
  return head + omitted + tail;
}

export function conversationContext(
  turns: ConversationTurn[],
  selected?: string,
  limit = 2200,
): string {
  const recent = turns.filter((turn) => turn.answer).slice(-2);
  const parts: string[] = [];
  if (selected?.trim()) {
    parts.push(
      "Selected context:\n" +
        excerpt(selected.trim(), recent.length ? 800 : limit - 19),
    );
  }
  const questions = recent.map((turn) =>
    excerpt(turn.question.split("\n\nReading context (")[0].trim(), 300),
  );
  const overhead =
    parts.join("\n\n").length +
    questions.reduce(
      (sum, question) =>
        sum + question.length + "\n\nQuestion: \nAnswer: ".length,
      0,
    );
  let remaining = Math.max(0, limit - overhead);
  // Preserve both user messages before sharing the remaining space between reply prose.
  recent.forEach((turn, index) => {
    const workflow = turn.answer?.message_receipt?.workflow;
    const text =
      answerText(turn.answer!) +
      (workflow
        ? `\nSaved workflow reference (server must resolve): ${workflow.authoring_id}`
        : "");
    const allocation = Math.floor(remaining / (recent.length - index));
    const reply = excerpt(text, allocation);
    parts.push(`Question: ${questions[index]}\nAnswer: ${reply}`);
    remaining -= reply.length;
  });
  return parts.join("\n\n");
}
