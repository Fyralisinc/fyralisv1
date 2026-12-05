import type { AnalyticsAskContext, InvoiceAskContext } from "../model";

export interface ReadingContext {
  text: string;
  label: string;
  goalId?: string;
  goalVersionId?: string;
  evidenceId?: string;
  workId?: string;
  invoice?: InvoiceAskContext;
  analytics?: AnalyticsAskContext;
}

// A quotation helps interpret the question; native retrieval still supplies factual support.
export function questionWithContext(
  question: string,
  context?: ReadingContext,
) {
  if (!context?.text.trim()) return question;
  return `${question}\n\nReading context (${context.label}${context.evidenceId ? `; source ${context.evidenceId}` : ""}; a quoted passage, not independent evidence):\n${context.text.slice(0, 2200)}\n\nUse the authorized goal, State and sources to explain or check this passage. Preserve uncertainty and cite factual claims.`;
}

export function selectedPassage(
  container: HTMLElement,
  selection: Selection | null,
) {
  if (!selection || selection.isCollapsed || selection.rangeCount !== 1) return;
  const range = selection.getRangeAt(0);
  const inPassage = (node: Node) => {
    const element =
      node.nodeType === Node.ELEMENT_NODE
        ? (node as Element)
        : node.parentElement;
    const passage = element?.closest("[data-ask-passage]");
    return passage && container.contains(passage);
  };
  if (!inPassage(range.startContainer) || !inPassage(range.endContainer))
    return;
  const text = selection.toString().trim();
  if (!text || text.length > 2200) return;
  return { text, rect: range.getBoundingClientRect() };
}
