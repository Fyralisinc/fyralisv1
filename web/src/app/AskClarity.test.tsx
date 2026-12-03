import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { AnswerSources, CitedAnswer } from "./CitedAnswer";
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

it("combines summary and paragraph evidence once while retaining every supported claim", () => {
  const open = vi.fn();
  const summary = {
    text: "The launch needs approval.",
    factual: true,
    citations: [citation(1)],
  };
  const first = {
    text: "Security is ready.",
    factual: true,
    citations: [citation(1), citation(2), citation(3)],
  };
  const second = {
    text: "A wider rollout remains separate.",
    factual: true,
    citations: [citation(3), citation(4)],
  };
  const answer = {
    status: "completed" as const,
    mode: "quick_answer" as const,
    query: "What remains?",
    conversation_id: "unified-proof",
    goal_id: null,
    summary_segment: summary,
    segments: [first, second],
    coverage_statement: "Based on the saved launch records.",
  };
  const { container } = render(
    <>
      <CitedAnswer
        showSources={false}
        summary={summary}
        segments={answer.segments}
        onOpenEvidence={open}
      />
      <AnswerSources answer={answer} onOpenEvidence={open} />
    </>,
  );
  expect(screen.queryByText(/supporting sources/)).toBeNull();
  const basis = screen.getByText("How we know · 4 sources").closest("details")!;
  expect(basis).not.toHaveAttribute("open");
  fireEvent.click(screen.getByText("How we know · 4 sources"));
  expect(screen.getByText(answer.coverage_statement)).toBeVisible();
  expect(basis.querySelectorAll("article")).toHaveLength(4);
  expect(container.querySelectorAll(".answer-sources-disclosure")).toHaveLength(
    0,
  );
  fireEvent.click(basis.querySelectorAll("button")[2]);
  expect(open).toHaveBeenCalledWith("source-3", {
    title: "Original 3",
    claim: first.text + "\n\n" + second.text,
  });
  expect(
    within(container.querySelector(".answer-detail") as HTMLElement).getByText(
      second.text,
    ),
  ).not.toBeVisible();
  fireEvent.click(screen.getByText("Read full answer"));
  expect(
    within(container.querySelector(".answer-detail") as HTMLElement).getByText(
      second.text,
    ),
  ).toBeVisible();
});

it("keeps coverage without inventing sources and omits an empty basis", () => {
  const answer = {
    status: "completed" as const,
    mode: "quick_answer" as const,
    query: "What remains?",
    conversation_id: "coverage-proof",
    goal_id: null,
    coverage_statement: "The saved record is incomplete.",
  };
  const { rerender } = render(
    <AnswerSources answer={answer} onOpenEvidence={vi.fn()} />,
  );
  fireEvent.click(screen.getByText("How we know"));
  expect(screen.getByText(answer.coverage_statement)).toBeVisible();
  expect(
    screen.queryByRole("button", { name: "Read original source ↗" }),
  ).toBeNull();
  rerender(
    <AnswerSources
      answer={{ ...answer, coverage_statement: undefined }}
      onOpenEvidence={vi.fn()}
    />,
  );
  expect(screen.queryByText("How we know")).toBeNull();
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

it("groups exact document links while preserving each cited original and claim", async () => {
  const open = vi.fn();
  const answer: import("../model").AskResponse = {
    conversation_id: "grouped-sources",
    query: "What matters?",
    mode: "quick_answer",
    goal_id: null,
    segments: [
      {
        text: "Liquidity needs a commitment.",
        factual: true,
        citations: [
          {
            evidence_id: "passage-a",
            document_title: "Liquidity review",
            source_locator: "https://example.com/meeting",
          },
          {
            evidence_id: "passage-b",
            document_title: "Liquidity review",
            source_locator: "https://example.com/meeting",
          },
        ],
      },
    ],
  };
  render(<AnswerSources answer={answer} onOpenEvidence={open} />);
  fireEvent.click(screen.getByText("How we know · 1 source"));
  expect(screen.getAllByText("Liquidity review")).toHaveLength(1);
  expect(
    screen.queryByRole("button", { name: "Read original source ↗" }),
  ).toBeNull();
  fireEvent.click(screen.getByText("2 cited passages"));
  const buttons = screen.getAllByRole("button", {
    name: "Read original source ↗",
  });
  fireEvent.click(buttons[0]);
  fireEvent.click(buttons[1]);
  expect(open.mock.calls).toEqual([
    [
      "passage-a",
      { title: "Liquidity review", claim: "Liquidity needs a commitment." },
    ],
    [
      "passage-b",
      { title: "Liquidity review", claim: "Liquidity needs a commitment." },
    ],
  ]);
});
