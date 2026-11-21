import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { renderProduct as render } from "../test/render";
import { createScenario, founder } from "../preview/scenario";
import { GoalBrief } from "./GoalBrief";
import { replyRequestKey } from "./goalReplies";

const handlers = {
  loading: false,
  failed: false,
  waiting: [],
  personId: founder,
  onOpenDecision: vi.fn(),
  onRetry: vi.fn(),
};

it("starts a partly met goal on remaining work while keeping an explicit completed-check choice", async () => {
  const focus = createScenario().focuses.atlas;
  focus.gap.conditions.forEach((check, index) => {
    check.status = index === 0 ? "satisfied" : "unknown";
    check.interventions = [];
  });
  render(
    <GoalBrief
      {...handlers}
      goal={focus.goal}
      focus={focus}
      onOpenEvidence={vi.fn()}
    />,
  );
  const map = screen.getByRole("group", { name: "Goal completion map" });
  const firstOpen = within(map).getByRole("button", {
    name: focus.gap.conditions[1].label,
  });
  const completed = within(map).getByRole("button", {
    name: `Met ${focus.gap.conditions[0].label}`,
  });
  expect(firstOpen).toHaveAttribute("aria-pressed", "true");
  expect(completed).toHaveAttribute("aria-pressed", "false");
  expect(
    screen.getByRole("article", { name: focus.gap.conditions[1].label }),
  ).toBeVisible();
  await userEvent.setup().click(completed);
  expect(completed).toHaveAttribute("aria-pressed", "true");
  expect(firstOpen).toHaveAttribute("aria-pressed", "false");
  expect(screen.getByText(focus.gap.conditions[0].summary)).toBeVisible();
  await userEvent.setup().click(firstOpen);
  expect(firstOpen).toHaveAttribute("aria-pressed", "true");
});

it("keeps all requirements reachable without an uncertainty status", async () => {
  const focus = createScenario().focuses.atlas;
  focus.gap.conditions.forEach((check) => {
    check.status = "unknown";
  });
  focus.gap.text = "The full saved assessment preserves its original wording.";
  render(
    <GoalBrief
      {...handlers}
      goal={focus.goal}
      focus={focus}
      onOpenEvidence={vi.fn()}
    />,
  );
  const position = screen.getByRole("region", { name: "Where things stand" });
  const map = screen.getByRole("group", { name: "Goal completion map" });
  expect(within(map).getAllByRole("button")).toHaveLength(4);
  expect(screen.queryByRole("button", { name: "4 unconfirmed" })).toBeNull();
  expect(
    within(position).queryByRole("img", { name: /checks unconfirmed/ }),
  ).toBeNull();
  const user = userEvent.setup();
  const reading = screen.getByRole("region", {
    name: "How we know",
  });
  await user.click(
    within(reading).getByText("How we know", { exact: true }),
  );
  expect(
    screen.getByRole("region", { name: "Full saved assessment" }),
  ).toBeVisible();
  expect(within(reading).queryByText("Sources & assessment date")).toBeNull();
  await user.click(
    within(map).getByRole("button", { name: focus.gap.conditions[0].label }),
  );
  expect(screen.getByText(focus.gap.conditions[0].summary)).toBeVisible();
});

it("does not present an orphaned timestamp as an assessment on an unassessed goal", () => {
  const focus = createScenario().focuses.acme;
  focus.gap = {
    ...focus.gap,
    assessment_id: null,
    freshness: "unassessed",
    conditions: [],
    brief: undefined,
    text: "",
  };
  const onOpenEvidence = vi.fn();
  render(
    <GoalBrief
      {...handlers}
      goal={focus.goal}
      focus={focus}
      onOpenEvidence={onOpenEvidence}
    />,
  );
  const position = screen.getByRole("region", { name: "Where things stand" });
  expect(within(position).getByText("Not assessed yet")).toBeVisible();
  const reading = screen.getByRole("region", {
    name: "How we know",
  });
  expect(reading.querySelector(".brief-assessment-date")).toBeNull();
  expect(within(reading).getByText("How we know")).toBeVisible();
});

it.each([false, true])(
  "keeps each distinct context source reachable once, including saved reply=%s",
  async (saved) => {
    const focus = createScenario().focuses.acme;
    const check = focus.gap.conditions.find((item) =>
      item.interventions?.some((request) => request.person_id === founder),
    )!;
    check.evidence_ids = ["shared", "check-only", "check-only"];
    check.interventions![0].evidence_ids = [
      "shared",
      "request-only",
      "request-only",
    ];
    if (saved) {
      focus.gap.inquiry_admission = {
        status: "admitted",
        questions: [
          {
            investigation_id: "review",
            question: "What changed?",
            resolution_need: "Renewal",
            materiality: "Blocked",
          },
        ],
      };
      focus.gap.clarification_replies = [
        {
          question_id: "review",
          text: "Review scheduled.",
          evidence_id: "reply",
          reported_at: "2026-11-03T10:00:00Z",
          request_key: replyRequestKey(check.condition_id, 0),
        },
      ];
    }
    const onOpenEvidence = vi.fn();
    render(
      <GoalBrief
        {...handlers}
        goal={focus.goal}
        focus={focus}
        onOpenEvidence={onOpenEvidence}
      />,
    );
    const thread = screen.getByRole("article", {
      name: "Executive commitment",
    });
    const user = userEvent.setup();
    await user.click(
      within(thread).getByText(
        saved ? "Request you replied to" : "Details & sources",
        { exact: true },
      ),
    );
    const sources = within(thread).getAllByRole("button", {
      name: /source/i,
    });
    expect(sources).toHaveLength(3);
    for (const source of sources) await user.click(source);
    expect(onOpenEvidence.mock.calls.map(([id]) => id).sort()).toEqual([
      "check-only",
      "request-only",
      "shared",
    ]);
    expect(
      within(thread).getByRole("button", {
        name: saved ? /^Review reply:/ : /^Review blocker:/,
      }),
    ).toHaveAttribute(
      "data-goal-request-key",
      replyRequestKey(check.condition_id, 0),
    );
  },
);

it("opens a read-only blocked check directly without pretending there is a separate personal review", async () => {
  const focus = createScenario().focuses.atlas;
  render(
    <GoalBrief
      {...handlers}
      goal={focus.goal}
      focus={focus}
      onOpenEvidence={vi.fn()}
    />,
  );
  await userEvent
    .setup()
    .click(screen.getByRole("button", { name: "1 blocked" }));
  const thread = screen.getByRole("article", {
    name: "Certification route chosen",
  });
  expect(
    within(thread).queryByText("Review blocker", { exact: true }),
  ).toBeNull();
  expect(within(thread).getByText("Blocked")).toBeVisible();
  expect(
    within(thread).getByText(
      focus.gap.conditions.find(
        (c) => c.label === "Certification route chosen",
      )!.summary,
    ),
  ).toBeVisible();
  await userEvent
    .setup()
    .click(
      within(
        screen.getByRole("group", { name: "Goal completion map" }),
      ).getByRole("button", { name: /Rollback verification/ }),
    );
  expect(
    screen.getByRole("button", {
      name: /^Review details: Confirm the release engineer/,
    }),
  ).toBeVisible();
});
