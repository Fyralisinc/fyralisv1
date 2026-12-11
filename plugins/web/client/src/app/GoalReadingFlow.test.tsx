import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { renderProduct as render } from "../test/render";
import { createScenario, founder } from "../preview/scenario";
import { GoalBrief } from "./GoalBrief";
import { GoalDraftProvider } from "./GoalDrafts";

const handlers = {
  personId: founder,
  loading: false,
  failed: false,
  waiting: [],
  onOpenEvidence: vi.fn(),
  onOpenDecision: vi.fn(),
  onRetry: vi.fn(),
};

it("states the outcome once and preserves distinct scope, literal situation points and uncertainty", async () => {
  const focus = createScenario().focuses.atlas;
  focus.gap.brief!.title = "Launch Atlas";
  focus.goal.desired_state =
    "Launch Atlas. Validate version 1.8.0 before launch. Approval is still required.";
  focus.gap.brief!.position =
    "Rollback is verified on version 1.8.0. Launch approval is unconfirmed. This does not authorize launch.";
  render(<GoalBrief {...handlers} goal={focus.goal} focus={focus} />);
  expect(
    screen.getByRole("heading", { level: 1, name: "Launch Atlas" }),
  ).toBeVisible();
  expect(screen.queryByText("Launch Atlas.", { exact: true })).toBeNull();
  const position = screen.getByRole("region", { name: "Where things stand" });
  expect(
    within(position)
      .getAllByRole("listitem")
      .map((item) => item.textContent?.trim()),
  ).toEqual([
    "Rollback is verified on version 1.8.0.",
    "Launch approval is unconfirmed.",
    "This does not authorize launch.",
  ]);
  const success = screen.getByRole("region", {
    name: "What success looks like",
  });
  expect(
    success.compareDocumentPosition(position) &
      Node.DOCUMENT_POSITION_FOLLOWING,
  ).toBeTruthy();
  expect(
    within(success).getByText("Validate version 1.8.0 before launch."),
  ).toBeVisible();
  expect(
    within(success).getByText("Approval is still required."),
  ).toBeVisible();
});

it("keeps the outcome in view and reveals long success criteria verbatim on request", async () => {
  const focus = createScenario().focuses.atlas;
  const outcome = "Publish the exact release note.";
  const criterion =
    "Get approval for the release note from a separate reviewer, post the approved text once to the release thread, preserve the saved message identifier, and independently read the same message before recording completion.";
  focus.goal.desired_state = outcome + " " + criterion;
  render(<GoalBrief {...handlers} goal={focus.goal} focus={focus} />);
  const success = within(
    screen.getByRole("region", { name: "What success looks like" }),
  );
  expect(success.getByText(outcome, { exact: true })).toBeVisible();
  expect(success.getByText(criterion, { exact: true })).not.toBeVisible();
  await userEvent.click(
    success.getByText("Full success criteria", { exact: true }),
  );
  expect(success.getByText(criterion, { exact: true })).toBeVisible();
});

it("shows declared success criteria beside a saved assessment with no individual check results", () => {
  const focus = createScenario().focuses.atlas;
  focus.goal.desired_state =
    "Document the supported CLI release. Keep the existing install command intact. Verify the published guide independently.";
  focus.gap.brief!.title = "Document the supported CLI release";
  focus.gap.brief!.position =
    "The guide is missing the supported release link.";
  focus.gap.conditions = [];
  focus.workstreams = [];
  focus.execution_coverage = [];
  render(<GoalBrief {...handlers} goal={focus.goal} focus={focus} />);

  const success = screen.getByRole("region", {
    name: "What success looks like",
  });
  const assessment = screen.getByRole("region", { name: "Where things stand" });
  expect(
    within(success).getByText("Keep the existing install command intact."),
  ).toBeVisible();
  expect(
    within(success).getByText("Verify the published guide independently."),
  ).toBeVisible();
  expect(
    within(assessment).getByRole("heading", { name: "Where things stand" }),
  ).toBeVisible();
  expect(
    within(assessment).getByText(
      "The guide is missing the supported release link.",
    ),
  ).toBeVisible();
  expect(
    within(assessment).getByText(
      "Individual check results are missing from this assessment.",
    ),
  ).toBeVisible();
  expect(
    screen.queryByRole("heading", { name: "Completion checks" }),
  ).toBeNull();
});

it("finishes a check with its draft action and preserves private writing across checks and source reading", async () => {
  const focus = createScenario().focuses.atlas;
  focus.gap.conditions.forEach((check) => {
    check.interventions = [];
  });
  const check = focus.gap.conditions.find((c) => c.status === "blocked")!;
  check.summary =
    "The certificate is missing. The recorded owner must confirm issuance.";
  const source = vi.fn();
  render(
    <GoalDraftProvider>
      <GoalBrief
        {...handlers}
        goal={focus.goal}
        focus={focus}
        onOpenEvidence={source}
      />
    </GoalDraftProvider>,
  );
  const detail = screen.getByRole("article", { name: check.label });
  const action = within(detail).getByRole("button", {
    name: `Draft follow-up for ${check.label}`,
  });
  expect(
    detail.querySelector(".brief-condition-content")?.lastElementChild,
  ).toContainElement(action);
  const user = userEvent.setup();
  await user.click(action);
  let dialog = await screen.findByRole("dialog");
  const writing = within(dialog).getByRole("textbox", {
    name: "Follow-up message",
  });
  await user.clear(writing);
  await user.type(
    writing,
    "Please confirm issuance before launch.\nKeep the owner’s qualification.",
  );
  await user.click(within(dialog).getByRole("button", { name: /Close/ }));
  await user.click(within(detail).getByRole("button", { name: "Source" }));
  expect(source).toHaveBeenCalledWith(check.evidence_ids[0], {
    claim: check.summary,
  });
  const map = screen.getByRole("group", { name: "Goal completion map" });
  await user.click(
    within(map).getByRole("button", { name: /Rollback verification/ }),
  );
  await user.click(
    within(map).getByRole("button", { name: new RegExp(check.label) }),
  );
  await user.click(action);
  dialog = await screen.findByRole("dialog");
  expect(
    within(dialog).getByRole("textbox", { name: "Follow-up message" }),
  ).toHaveValue(
    "Please confirm issuance before launch.\nKeep the owner’s qualification.",
  );
});

it("keeps the full cited assessment and all source IDs in one disclosure, independent of conversation", async () => {
  const focus = createScenario().focuses.atlas;
  const position = focus.gap.brief!.position;
  focus.gap.answer = {
    segments: [
      {
        text: position,
        factual: true,
        citations: [{ evidence_id: "cited-position" }],
      },
    ],
  };
  const source = vi.fn();
  render(
    <GoalBrief
      {...handlers}
      goal={focus.goal}
      focus={focus}
      onOpenEvidence={source}
    />,
  );
  const reading = screen.getByRole("region", {
    name: "How we know",
  });
  expect(within(reading).queryByText("Sources & assessment date")).toBeNull();
  await userEvent
    .setup()
    .click(within(reading).getByText("How we know", { exact: true }));
  const full = screen.getByRole("region", { name: "Full saved assessment" });
  expect(full).toHaveTextContent(position);
  const buttons = within(full).getAllByRole("button", { name: /Source/ });
  for (const button of buttons) await userEvent.setup().click(button);
  expect(source.mock.calls.map(([id]) => id)).toContain("cited-position");
  expect(
    screen.queryByRole("region", { name: "Conversation about this goal" }),
  ).toBeNull();
});
