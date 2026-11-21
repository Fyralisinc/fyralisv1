import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { renderProduct as render } from "../test/render";
import { createScenario, founder } from "../preview/scenario";
import { GoalBrief } from "./GoalBrief";
import { GoalDraftProvider } from "./GoalDrafts";

const handlers = {
  loading: false,
  failed: false,
  waiting: [],
  personId: founder,
  onOpenEvidence: vi.fn(),
  onOpenDecision: vi.fn(),
  onRetry: vi.fn(),
};

it("starts with the exact personal request and switches checks without losing its review identity", async () => {
  const focus = createScenario().focuses.acme;
  render(<GoalBrief {...handlers} goal={focus.goal} focus={focus} />);
  const user = userEvent.setup();
  const request = screen.getByRole("button", { name: /^Review blocker:/ });
  const key = request.getAttribute("data-goal-request-key");
  const map = screen.getByRole("group", { name: "Goal completion map" });
  await user.click(within(map).getByRole("button", { name: /Renewal signed/ }));
  expect(request).not.toBeVisible();
  expect(request).toBeInTheDocument();
  const selected = within(map).getByRole("button", { name: /Renewal signed/ });
  expect(selected).toHaveAttribute("aria-pressed", "true");
  await user.click(
    within(map).getByRole("button", { name: /Executive commitment/ }),
  );
  expect(request).toBeVisible();
  expect(request).toHaveAttribute("data-goal-request-key", key);
});

it("can reveal a different check through native count navigation and keep its literal evidence", async () => {
  const focus = createScenario().focuses.acme;
  const evidence = vi.fn();
  render(
    <GoalBrief
      {...handlers}
      goal={focus.goal}
      focus={focus}
      onOpenEvidence={evidence}
    />,
  );
  await userEvent
    .setup()
    .click(screen.getByRole("button", { name: "1 still needed" }));
  const check = focus.gap.conditions.find(
    (item) => item.status === "unsatisfied",
  )!;
  const panel = screen.getByRole("article", { name: check.label });
  expect(within(panel).getByText(check.summary)).toBeVisible();
  await userEvent
    .setup()
    .click(within(panel).getByRole("button", { name: "Source ↗" }));
  expect(evidence).toHaveBeenCalledWith(check.evidence_ids[0]);
});

it("keeps the phone's exact request visible and closes check browsing after a selection", async () => {
  vi.stubGlobal(
    "matchMedia",
    vi.fn((query: string) => ({
      matches: true,
      media: query,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    })),
  );
  try {
    const focus = createScenario().focuses.acme;
    render(<GoalBrief {...handlers} goal={focus.goal} focus={focus} />);
    const user = userEvent.setup();
    const request = screen.getByRole("button", { name: /^Review blocker:/ });
    const map = screen
      .getByText("All completion checks", { exact: true })
      .closest("details")!
      .querySelector<HTMLElement>(".goal-check-picker")!;
    expect(map).not.toBeVisible();
    expect(request).toBeVisible();
    await user.click(
      screen.getByText("All completion checks", { exact: true }),
    );
    expect(map).toBeVisible();
    expect(screen.getByRole("group", { name: "Goal completion map" })).toBe(
      map,
    );
    await user.click(
      within(map).getByRole("button", { name: /Renewal signed/ }),
    );
    expect(map).not.toBeVisible();
    expect(
      screen.getByRole("article", { name: "Renewal signed" }),
    ).toBeVisible();
    expect(request).toBeInTheDocument();
    await user.click(
      screen.getByText("All completion checks", { exact: true }),
    );
    await user.click(
      within(map).getByRole("button", { name: /Executive commitment/ }),
    );
    expect(request).toBeVisible();
    expect(map).not.toBeVisible();
  } finally {
    vi.unstubAllGlobals();
  }
});

it("remembers the exact check through another goal without carrying it into a new assessment", async () => {
  const scenario = createScenario();
  const acme = scenario.focuses.acme;
  const atlas = scenario.focuses.atlas;
  const page = (focus: typeof acme) => (
    <GoalDraftProvider>
      <GoalBrief {...handlers} goal={focus.goal} focus={focus} />
    </GoalDraftProvider>
  );
  const view = render(page(acme));
  const user = userEvent.setup();
  const map = () => screen.getByRole("group", { name: "Goal completion map" });
  await user.click(
    within(map()).getByRole("button", { name: /Renewal signed/ }),
  );
  view.rerender(page(atlas));
  await user.click(
    within(map()).getByRole("button", { name: /Legal launch approval/ }),
  );
  view.rerender(page(acme));
  expect(
    within(map()).getByRole("button", { name: /Renewal signed/ }),
  ).toHaveAttribute("aria-pressed", "true");
  view.rerender(
    page({ ...acme, gap: { ...acme.gap, assessment_id: "new-assessment" } }),
  );
  expect(
    within(map()).getByRole("button", { name: /Executive commitment/ }),
  ).toHaveAttribute("aria-pressed", "true");
});

it("opens every distinct native source of the focused check without duplicate links", async () => {
  const focus = createScenario().focuses.acme;
  const check = focus.gap.conditions.find((item) => item.status === "blocked")!;
  check.interventions = [];
  check.evidence_ids = ["first-source", "second-source", "first-source"];
  const evidence = vi.fn();
  render(
    <GoalBrief
      {...handlers}
      goal={focus.goal}
      focus={focus}
      onOpenEvidence={evidence}
    />,
  );
  const panel = screen.getByRole("article", { name: check.label });
  const links = within(panel).getAllByRole("button", { name: /^Source.*↗$/ });
  expect(links).toHaveLength(2);
  for (const link of links) await userEvent.setup().click(link);
  expect(evidence.mock.calls.map(([id]) => id)).toEqual([
    "first-source",
    "second-source",
  ]);
});

it("retains every distinct assessment source beyond the first three", async () => {
  const focus = createScenario().focuses.acme;
  focus.gap.brief!.evidence_ids = ["a", "b", "c", "d", "e", "a"];
  const evidence = vi.fn();
  render(
    <GoalBrief
      {...handlers}
      goal={focus.goal}
      focus={focus}
      onOpenEvidence={evidence}
    />,
  );
  const summary = screen.getByText("Assessment & sources", {
    exact: true,
  });
  await userEvent.setup().click(summary);
  const links = within(
    summary.closest("details")!.querySelector(".brief-basis")!,
  ).getAllByRole("button", {
    name: /^Source.*↗$/,
  });
  expect(links).toHaveLength(5);
  for (const link of links) await userEvent.setup().click(link);
  expect(evidence.mock.calls.map(([id]) => id)).toEqual([
    "a",
    "b",
    "c",
    "d",
    "e",
  ]);
});
