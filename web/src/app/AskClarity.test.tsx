import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { CitedAnswer } from "./CitedAnswer";
import { answerText, conversationContext } from "./answerContext";

const citation = (id: number) => ({
  evidence_id: `source-${id}`,
  document_title: `Original ${id}`,
});
const reply = (text: string) => ({
  segments: [{ text, factual: true, citations: [citation(1)] }],
  answer: `${text}\n[Original title and citation IDs repeated here.]\nInternal coverage`,
  coverage_statement: "Internal coverage",
});

describe("clear answers and continued conversation", () => {
  it("reflows a dense answer without losing or rewriting any words", () => {
    const text = [
      "The earlier proposal " +
        "retained its conditions, ".repeat(15) +
        "with approval still pending.",
      "The later plan " +
        "included additional work, ".repeat(15) +
        "without a confirmed launch.",
      "A separate risk remained unresolved.",
      "The final decision was not recorded.",
    ].join(" ");
    const { container } = render(
      <CitedAnswer fallback={text} onOpenEvidence={vi.fn()} />,
    );
    expect(container.querySelectorAll("p")).toHaveLength(2);
    expect(container.textContent).toBe(text);
  });
  it("keeps both user requests and latest conclusions without serialized source noise", () => {
    const first = reply(
      "Insurance is still proposed. " +
        "Earlier history. ".repeat(200) +
        " No agreed policy is recorded.",
    );
    const second = reply("The short answer: it is not yet agreed.");
    const context = conversationContext([
      { question: "What is established about insurance?", answer: first },
      { question: "Explain in two simple sentences.", answer: second },
    ]);
    expect(context.length).toBeLessThanOrEqual(2200);
    expect(context).toContain("What is established about insurance?");
    expect(context).toContain("Explain in two simple sentences.");
    expect(context).toContain("No agreed policy is recorded.");
    expect(context).toContain("The short answer: it is not yet agreed.");
    expect(context).toContain("[Middle omitted from conversation context.]");
    expect(context).not.toContain("Internal coverage");
    expect(context).not.toContain("citation IDs");
    expect(first.segments[0].text.length).toBeGreaterThan(2200);
  });

  it("bounds selected context plus two long turns and excludes inherited reading instructions", () => {
    const context = conversationContext(
      [1, 2].map((i) => ({
        question:
          `Question ${i} ` +
          "long ".repeat(100) +
          "\n\nReading context (old):\nold instructions",
        answer: reply(
          "Start " + "history ".repeat(1000) + ` Final position ${i}.`,
        ),
      })),
      "Selected passage. ".repeat(500),
    );
    expect(context.length).toBeLessThanOrEqual(2200);
    expect(context).toContain("Selected passage.");
    expect(context).toContain("Question 1");
    expect(context).toContain("Question 2");
    expect(context).toContain("Final position 1.");
    expect(context).toContain("Final position 2.");
    expect(context).not.toContain("old instructions");
    expect(
      conversationContext([], "long ".repeat(600)).length,
    ).toBeLessThanOrEqual(2200);
    expect(conversationContext([])).toBe("");
    expect(
      answerText({
        answer: "Old answer\nCoverage",
        coverage_statement: "Coverage",
      }),
    ).toBe("Old answer");
  });

  it("discloses every source and opens the original while preserving paragraph and list structure", () => {
    const open = vi.fn();
    render(
      <CitedAnswer
        segments={[
          {
            text: "**Still proposed.**\n\n- Price is unresolved.\n- Approval is not recorded.",
            factual: true,
            citations: [1, 2, 3, 4].map(citation),
          },
        ]}
        onOpenEvidence={open}
      />,
    );
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
    const disclosure = screen
      .getByText("4 supporting sources")
      .closest("details")!;
    expect(disclosure.open).toBe(false);
    fireEvent.click(screen.getByText("4 supporting sources"));
    expect(disclosure.open).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Original 4 ↗" }));
    expect(open).toHaveBeenCalledWith("source-4", {
      title: "Original 4",
      claim:
        "**Still proposed.**\n\n- Price is unresolved.\n- Approval is not recorded.",
    });
  });

  it("shows the supported saved brief with the full record available intact", () => {
    const summary = {
      text: "Approval is still pending.",
      factual: true,
      citations: [citation(1)],
    };
    const detail = {
      text: "The full assessment includes the deployment conditions.",
      factual: true,
      citations: [citation(2)],
    };
    render(
      <CitedAnswer
        summary={summary}
        segments={[detail]}
        fallback="Duplicate serialization"
        onOpenEvidence={vi.fn()}
      />,
    );
    expect(screen.getByText(summary.text)).toBeVisible();
    expect(screen.getByText(detail.text)).not.toBeVisible();
    fireEvent.click(screen.getByText("Read full answer"));
    expect(screen.getByText(detail.text)).toBeVisible();
    expect(screen.queryByText("Duplicate serialization")).toBeNull();
  });
});

it("retains every citation when a supported summary repeats a full segment's exact words", () => {
  const text = "A route choice does not itself authorize launch.";
  const onOpenEvidence = vi.fn();
  render(
    <CitedAnswer
      summary={{ text, factual: true, citations: [citation(1)] }}
      segments={[{ text, factual: true, citations: [citation(2)] }]}
      onOpenEvidence={onOpenEvidence}
    />,
  );
  fireEvent.click(screen.getByRole("button", { name: "Original 2 ↗" }));
  expect(onOpenEvidence).toHaveBeenCalledWith("source-2", {
    title: "Original 2",
    claim: text,
  });
  expect(screen.getByRole("button", { name: "Original 1 ↗" })).toBeVisible();
  expect(screen.getAllByText(text)).toHaveLength(1);
});
