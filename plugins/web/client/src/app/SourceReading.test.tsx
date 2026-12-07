import { render, screen, within } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { SourceFinder, SourceReading } from "./SourceReading";

const original =
  "* Confirm {{targetRevision}} against staging.\n* A human promotes after validation.\n\nSeparate original paragraph.";

it("keeps matching original lists and code readable without exposing Jira markup", () => {
  render(
    <SourceFinder text={original} query="human" onQuery={vi.fn()}>
      <SourceReading text={original} />
    </SourceFinder>,
  );
  const matches = screen.getByRole("region", {
    name: "Matching original passages",
  });
  expect(within(matches).getByRole("status")).toHaveTextContent(
    "1 matching passage",
  );
  expect(within(matches).getAllByRole("listitem")).toHaveLength(2);
  expect(matches.querySelector("code")).toHaveTextContent("targetRevision");
  expect(matches).not.toHaveTextContent("{{targetRevision}}");
  expect(matches).toHaveTextContent("A human promotes after validation.");
  expect(matches).not.toHaveTextContent("Separate original paragraph.");
});

it("recovers a mistaken search into the complete original reading", () => {
  const view = (query: string) => (
    <SourceFinder text={original} query={query} onQuery={vi.fn()}>
      <SourceReading text={original} />
    </SourceFinder>
  );
  const { rerender } = render(view("missing phrase"));
  expect(screen.getByRole("status")).toHaveTextContent(
    "No exact matches. Try a shorter phrase.",
  );
  rerender(view(""));
  expect(
    screen.queryByRole("region", { name: "Matching original passages" }),
  ).toBeNull();
  expect(screen.getByText("Separate original paragraph.")).toBeVisible();
  expect(screen.getAllByRole("listitem")).toHaveLength(2);
});
