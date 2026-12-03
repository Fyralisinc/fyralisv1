import type {
  CurrentInquiry,
  GapRead,
  GoalNextRecommendation,
  GoalSummary,
} from "../model";

export function recordExcerpt(text: string, limit: number) {
  if (text.length <= limit) return text;
  return (
    text
      .slice(0, limit - 1)
      .replace(/\s+\S*$/, "")
      .trimEnd() + "…"
  );
}

export function recordSentences(text: string): string[] {
  return text
    .trim()
    .split(/(?<=[.!?])\s+(?=[A-Z])/)
    .filter(Boolean);
}

// Processing and the freshness of a saved result are separate facts.
export function goalAssessmentUpdate(goal: GoalSummary, gap?: GapRead) {
  if (goal.status !== "active" || gap?.goal_version_id !== goal.version_id)
    return undefined;
  switch (gap.refresh_state) {
    case "pending":
      return {
        label: "Assessment queued",
        message: "A new assessment is queued.",
      };
    case "running":
      return {
        label: "Updating assessment",
        message: "The assessment is being updated.",
      };
    case "failed":
      return {
        label: "Assessment stopped",
        message: "The latest assessment could not finish.",
      };
    default:
      return undefined;
  }
}

// Keep headings as excerpts. The complete outcome remains available in the record.
export function goalTitle(goal: GoalSummary, gap?: GapRead): string {
  if (
    gap &&
    gap.goal_version_id === goal.version_id &&
    gap.assessment_id &&
    gap.brief
  )
    return gap.brief.title;
  const first = recordSentences(goal.desired_state)[0] ?? goal.desired_state;
  const clause = first.split(
    /,\s+(?:then|while|including|combining|especially)\b/,
  )[0];
  const words = clause.split(/\s+/);
  if (words.length <= 14 && clause.length <= 112)
    return clause.replace(/[.]$/, "");
  let title = "";
  for (const word of words.slice(0, 14)) {
    if ((title + " " + word).trim().length > 108) break;
    title = (title + " " + word).trim();
  }
  return title.replace(/[,;:]$/, "") + "…";
}

export function briefDate(value: string): string {
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
  }).format(new Date(value));
}

// The admission is as-assessed history; an attached canonical view owns current need.
export function currentSupportingQuestions(gap?: GapRead) {
  const questions =
    gap?.inquiry_admission?.status === "admitted"
      ? gap.inquiry_admission.questions
      : [];
  return questions.flatMap((question) => {
    const current = question.current;
    if (!current) return [question]; // Unlinked historical/preview payload.
    if (current.status !== "open" || !current.question) return [];
    return [
      {
        ...question,
        question: current.question,
        resolution_need: current.next_needed ?? "",
      },
    ];
  });
}

export function nextDraft(
  next?: GoalNextRecommendation | null,
  current?: CurrentInquiry | null,
): string {
  if (!next || (current && current.status !== "open")) return "";
  const title =
    next.type === "question"
      ? (current?.question ?? next.question)
      : next.type === "action"
        ? next.statement
        : next.desired_state;
  const need =
    next.type === "question"
      ? current
        ? current.next_needed
        : next.resolution_need
      : next.type === "action"
        ? next.intended_effect
        : undefined;
  return [title, next.rationale, need].filter(Boolean).join("\n\n");
}
