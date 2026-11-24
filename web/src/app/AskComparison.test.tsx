import { render, screen, within } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { CitedAnswer } from "./CitedAnswer";

it("renders a comparison as a readable table while retaining its source and exact qualifications", () => {
  render(
    <CitedAnswer
      segments={[
        {
          text: "| Option | Tradeoff |\n| --- | --- |\n| **Wait** | Approval remains uncertain |\n| Reduce scope | Requires founder review |",
          factual: true,
          citations: [
            { evidence_id: "source", document_title: "Review record" },
          ],
        },
      ]}
      onOpenEvidence={vi.fn()}
    />,
  );
  const table = screen.getByRole("table");
  expect(
    within(table).getByRole("columnheader", { name: "Tradeoff" }),
  ).toBeVisible();
  expect(
    within(table).getByRole("cell", { name: "Approval remains uncertain" }),
  ).toBeVisible();
  expect(screen.getByRole("button", { name: /Review record/ })).toBeVisible();
});

it("retains the original numbering across separately cited answer segments", () => {
  render(
    <CitedAnswer
      segments={[
        {
          text: "1. Start here: liquidity",
          factual: true,
          citations: [{ evidence_id: "one", document_title: "Liquidity plan" }],
        },
        {
          text: "2. Upgrade readiness",
          factual: true,
          citations: [{ evidence_id: "two", document_title: "Upgrade design" }],
        },
        {
          text: "3. Review ownership\n5. A deliberately numbered later item",
          factual: false,
          citations: [],
        },
      ]}
      onOpenEvidence={vi.fn()}
    />,
  );
  expect(
    screen.getAllByRole("list").map((list) => list.getAttribute("start")),
  ).toEqual(["1", "2", "3"]);
  expect(
    screen.getAllByRole("listitem").map((item) => item.getAttribute("value")),
  ).toEqual(["1", "2", "3", "5"]);
  expect(screen.getByRole("button", { name: /Upgrade design/ })).toBeVisible();
});
