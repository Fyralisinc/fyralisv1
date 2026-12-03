import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import {
  render as renderBase,
  screen,
  within,
  waitFor,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { fixtureFocus, fixtureWaiting } from "../data/fixture";
import type { GoalFocus } from "../model";
import { GoalBrief } from "./GoalBrief";
import { GoalDraftProvider } from "./GoalDrafts";
import { goalTitle } from "./goalPresentation";

function render(node: ReactNode) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return renderBase(node, {
    wrapper: ({ children }) => (
      <QueryClientProvider client={client}>
        <GoalDraftProvider>{children}</GoalDraftProvider>
      </QueryClientProvider>
    ),
  });
}

function focus(): GoalFocus {
  const original = fixtureFocus("atlas");
  return {
    ...original,
    gap: {
      goal_version_id: original.goal.version_id,
      assessment_id: "assessed",
      brief: {
        title: "Launch Atlas",
        position: "Certificate issuance remains blocked; launch is unverified.",
        evidence_ids: ["certificate-source"],
      },
      text: "Full assessment in supporting detail.",
      freshness: "current",
      refresh_state: "idle",
      assessed_at: "2026-10-13T12:00:00Z",
      conditions: [
        {
          condition_id: "certificate",
          label: "Certificate issued",
          summary: "The issuer has not issued it.",
          status: "blocked",
          evidence_ids: ["certificate-source"],
          interventions: [
            {
              person_id: "founder",
              kind: "confirm",
              action: "Check Certificate issued.",
              reason: "The certificate owner needs to confirm issuance.",
              intended_effect:
                "Establish whether the launch prerequisite is met.",
              priority: "next",
              priority_reason: "Issuance remains unconfirmed.",
              evidence_ids: ["certificate-source"],
            },
          ],
        },
      ],
    },
    latest_next: null,
    workstreams: [],
    execution_coverage: [],
    trajectory: null,
  };
}
const props = {
  loading: false,
  failed: false,
  waiting: [],
  personId: "founder",
  onOpenEvidence: vi.fn(),
  onOpenDecision: vi.fn(),
  onRetry: vi.fn(),
};

describe("a generated founder Goal brief", () => {
  it("establishes the goal position before the person's recorded need without executing it", async () => {
    const data = focus();
    const onOpenDecision = vi.fn();
    render(
      <GoalBrief
        {...props}
        goal={data.goal}
        focus={data}
        waiting={fixtureWaiting}
        onOpenDecision={onOpenDecision}
      />,
    );
    const need = screen.getByRole("region", { name: "Path to completion" });
    expect(
      within(need).queryByText("Decision for this goal"),
    ).not.toBeInTheDocument();
    expect(need.querySelectorAll(".brief-primary")).toHaveLength(1);
    expect(
      within(need).getByRole("button", {
        name: "Review confirmation: Check Certificate issued.",
      }),
    ).toHaveClass("brief-secondary");
    expect(
      screen.getByRole("heading", { name: "Launch Atlas", level: 1 }),
    ).toBeVisible();
    const position = screen.getByRole("region", { name: "Where things stand" });
    expect(
      position.compareDocumentPosition(need) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    expect(onOpenDecision).not.toHaveBeenCalled();
    await userEvent
      .setup()
      .click(
        within(need).getByRole("button", { name: /^Review decision(?::| →)/ }),
      );
    expect(onOpenDecision).toHaveBeenCalledWith(fixtureWaiting[0].item_id);
  });

  it("identifies a decision on supporting work and opens the same decision", async () => {
    const data = focus();
    const onOpenDecision = vi.fn();
    render(
      <GoalBrief
        {...props}
        goal={data.goal}
        focus={data}
        waiting={[
          { ...fixtureWaiting[0], blocking_goal_ids: ["supporting-goal"] },
        ]}
        onOpenDecision={onOpenDecision}
      />,
    );
    const need = screen.getByRole("region", { name: "Path to completion" });
    expect(within(need).getByText("Decision on supporting work")).toBeVisible();
    await userEvent
      .setup()
      .click(
        within(need).getByRole("button", { name: /^Review decision(?::| →)/ }),
      );
    expect(onOpenDecision).toHaveBeenCalledWith(fixtureWaiting[0].item_id);
  });

  it("keeps preparation focused, restores its opener, and withdraws a replaced or failed assessment", async () => {
    const data = focus();
    const user = userEvent.setup();
    const element = (current = data, failed = false) => (
      <GoalDraftProvider>
        <GoalBrief
          {...props}
          goal={current.goal}
          focus={current}
          failed={failed}
        />
      </GoalDraftProvider>
    );
    const view = render(element());
    const open = screen.getByRole("button", {
      name: "Review confirmation: Check Certificate issued.",
    });
    await user.click(open);
    expect(
      screen.getByRole("dialog", { name: "Review confirmation" }),
    ).toBeVisible();
    await user.click(screen.getByText("Draft a message"));
    await user.clear(screen.getByLabelText("Follow-up message"));
    await user.type(
      screen.getByLabelText("Follow-up message"),
      "Can I help with the review?",
    );
    await user.keyboard("{Escape}");
    await waitFor(() => expect(open).toHaveFocus());
    await user.click(open);
    expect(screen.getByLabelText("Follow-up message")).toHaveValue(
      "Can I help with the review?",
    );
    const newer = { ...data, gap: { ...data.gap, assessment_id: "newer" } };
    view.rerender(element(newer));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    await user.click(open);
    expect(screen.getByLabelText("Follow-up message")).not.toHaveValue(
      "Can I help with the review?",
    );
    view.rerender(element(newer, true));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    view.rerender(element(newer));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    await user.click(
      screen.getByRole("button", {
        name: "Review confirmation: Check Certificate issued.",
      }),
    );
    expect(
      screen.getByRole("dialog", { name: "Review confirmation" }),
    ).toBeVisible();
  });

  it.each([
    ["pending", "Assessment queued", "A new assessment is queued."],
    ["running", "Updating assessment", "The assessment is being updated."],
    ["failed", "Assessment stopped", "The latest assessment could not finish."],
  ] as const)(
    "shows a %s assessment without requiring refresh permission or releasing unavailable advice",
    (refreshState, label, message) => {
      const data = focus();
      data.gap = {
        goal_version_id: data.goal.version_id,
        freshness: "unavailable",
        refresh_state: refreshState,
        text: null,
        conditions: [],
      };
      render(
        <GoalBrief {...props} waiting={[]} goal={data.goal} focus={data} />,
      );
      expect(screen.getByText(label)).toBeVisible();
      expect(screen.getByRole("status")).toHaveTextContent(message);
      expect(
        screen.queryByText("Assessment unavailable"),
      ).not.toBeInTheDocument();
      expect(
        screen.queryByRole("button", { name: "Assess this Goal" }),
      ).not.toBeInTheDocument();
      expect(
        screen.queryByRole("region", { name: "Your next move" }),
      ).not.toBeInTheDocument();
    },
  );

  it("keeps an earlier assessment qualified while its replacement is prepared", async () => {
    const data = focus();
    data.gap.freshness = "stale";
    data.gap.refresh_state = "running";
    render(<GoalBrief {...props} goal={data.goal} focus={data} />);
    expect(screen.getByText("Updating assessment")).toBeVisible();
    expect(screen.getByText(data.gap.brief!.position)).toBeVisible();
    expect(screen.queryByText(/May be out of date/)).not.toBeInTheDocument();
    await userEvent
      .setup()
      .click(screen.getByText("How we know", { exact: true }));
    expect(screen.getByText(/This is the last known position/)).toBeVisible();
    expect(screen.queryByText("Update needed")).not.toBeInTheDocument();
  });

  it("keeps the matching card overview during loading, then hides it on a failed read and recovers", () => {
    const data = focus();
    const view = render(
      <GoalBrief
        {...props}
        goal={data.goal}
        savedOverview={data.gap}
        loading
      />,
    );
    expect(screen.getByText(data.gap.brief!.position)).toBeVisible();
    expect(screen.getByRole("status")).toHaveTextContent(
      "Loading related work",
    );
    expect(
      screen.getByRole("button", {
        name: "Review confirmation: Check Certificate issued.",
      }),
    ).toBeVisible();
    view.rerender(
      <GoalBrief {...props} goal={data.goal} savedOverview={data.gap} failed />,
    );
    expect(
      screen.queryByText(data.gap.brief!.position),
    ).not.toBeInTheDocument();
    view.rerender(<GoalBrief {...props} goal={data.goal} focus={data} />);
    expect(screen.getByText(data.gap.brief!.position)).toBeVisible();
    expect(
      screen.getByRole("button", {
        name: "Review confirmation: Check Certificate issued.",
      }),
    ).toBeVisible();
  });

  it("keeps an edited follow-up open when the richer Focus and Next arrive", async () => {
    const data = focus();
    const user = userEvent.setup();
    const view = render(
      <GoalBrief
        {...props}
        goal={data.goal}
        savedOverview={data.gap}
        loading
      />,
    );
    await user.click(
      screen.getByRole("button", {
        name: "Review confirmation: Check Certificate issued.",
      }),
    );
    await user.click(screen.getByText("Draft a message"));
    const message = screen.getByLabelText("Follow-up message");
    await user.clear(message);
    await user.type(message, "Can I help with the certificate review?");
    const enriched = {
      ...data,
      latest_next: fixtureFocus("atlas").latest_next,
    };
    view.rerender(<GoalBrief {...props} goal={data.goal} focus={enriched} />);
    expect(screen.getByLabelText("Follow-up message")).toBeVisible();
    expect(screen.getByLabelText("Follow-up message")).toHaveValue(
      "Can I help with the certificate review?",
    );
    await user.click(screen.getByText("More context"));
    await user.click(
      screen.getByRole("button", { name: "Read original update 1 ↗" }),
    );
    expect(props.onOpenEvidence).toHaveBeenCalledWith("certificate-source");
  });

  it("does not show a different version's card overview while loading", () => {
    const data = focus();
    render(
      <GoalBrief
        {...props}
        goal={{ ...data.goal, version_id: "revised" }}
        savedOverview={data.gap}
        loading
      />,
    );
    expect(
      screen.queryByText(data.gap.brief!.position),
    ).not.toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent(
      "Opening the latest assessment",
    );
  });

  it("opens a follow-up on the selected condition and preserves edits across condition changes", async () => {
    const data = focus();
    data.gap.conditions.push({
      condition_id: "review",
      label: "Review finished",
      status: "unknown",
      summary: "Review confirmation is missing.",
      evidence_ids: [],
      interventions: [
        {
          person_id: "founder",
          kind: "confirm",
          action: "Check Review finished.",
          reason: "The reviewer needs to confirm completion.",
          intended_effect: "Establish whether the review prerequisite is met.",
          priority: "next",
          priority_reason: "Review completion is unconfirmed.",
          evidence_ids: [],
        },
      ],
    });
    const user = userEvent.setup();
    render(
      <GoalBrief
        {...props}
        goal={{
          ...data.goal,
          standing: "declared",
          creation_method: "automatically_extracted",
        }}
        focus={data}
      />,
    );
    expect(screen.getByRole("heading", { name: "Launch Atlas" })).toBeVisible();
    expect(screen.queryByText("Proposed goal")).not.toBeInTheDocument();
    await user.click(
      within(
        screen.getByRole("group", { name: "Goal completion map" }),
      ).getByRole("button", { name: /Review finished/ }),
    );
    await user.click(
      screen.getByRole("button", {
        name: "Review confirmation: Check Review finished.",
      }),
    );
    expect(screen.getByLabelText("What to check")).toHaveValue("review");
    await user.click(screen.getByText("Draft a message"));
    await user.clear(screen.getByLabelText("Follow-up message"));
    await user.type(
      screen.getByLabelText("Follow-up message"),
      "Can you confirm the review date?",
    );
    await user.click(screen.getByRole("button", { name: "Done" }));
    await user.click(
      within(
        screen.getByRole("group", { name: "Goal completion map" }),
      ).getByRole("button", { name: /Certificate issued/ }),
    );
    await user.click(
      screen.getByRole("button", {
        name: "Review confirmation: Check Certificate issued.",
      }),
    );
    expect(screen.getByLabelText("What to check")).toHaveValue("certificate");
    await user.click(screen.getByRole("button", { name: "Done" }));
    await user.click(
      within(
        screen.getByRole("group", { name: "Goal completion map" }),
      ).getByRole("button", { name: /Review finished/ }),
    );
    await user.click(
      screen.getByRole("button", {
        name: "Review confirmation: Check Review finished.",
      }),
    );
    expect(screen.getByLabelText("Follow-up message")).toHaveValue(
      "Can you confirm the review date?",
    );
  });
  it.each(["loading", "failed"] as const)(
    "keeps independent decisions available while the assessment is %s",
    async (state) => {
      const data = focus();
      const open = vi.fn();
      const user = userEvent.setup();
      render(
        <GoalBrief
          {...props}
          goal={data.goal}
          focus={state === "failed" ? data : undefined}
          loading={state === "loading"}
          failed={state === "failed"}
          waiting={fixtureWaiting}
          onOpenDecision={open}
        />,
      );
      await user.click(
        screen.getByRole("button", { name: /^Review decision(?::| →)/ }),
      );
      expect(open).toHaveBeenCalledWith(fixtureWaiting[0].item_id);
      expect(
        screen.queryByText(data.gap.brief!.position),
      ).not.toBeInTheDocument();
    },
  );

  it("loads a saved assessment without flashing missing progress or an assessment command", async () => {
    const data = focus();
    const refresh = vi.fn();
    const user = userEvent.setup();
    const { rerender } = render(
      <GoalBrief
        {...props}
        goal={data.goal}
        loading
        refresh={{ pending: false, run: refresh }}
      />,
    );
    expect(screen.getByRole("status")).toHaveTextContent(
      "Opening the latest assessment",
    );
    expect(screen.queryByText("Not assessed yet")).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Assess this Goal" }),
    ).not.toBeInTheDocument();
    rerender(<GoalBrief {...props} goal={data.goal} focus={data} />);
    const reading = screen.getByRole("region", {
      name: "How we know",
    });
    await user.click(within(reading).getByText("How we know", { exact: true }));
    expect(
      within(
        screen.getByRole("region", { name: "Where things stand" }),
      ).getByText(data.gap.brief!.position),
    ).toBeVisible();
    expect(refresh).not.toHaveBeenCalled();
  });
  it("states missing assessment once and keeps the actual goal source accessible", async () => {
    const data = focus();
    const source = vi.fn();
    const user = userEvent.setup();
    render(
      <GoalBrief
        {...props}
        goal={{ ...data.goal, source_evidence_ids: ["goal-source"] }}
        waiting={[]}
        onOpenEvidence={source}
      />,
    );
    expect(screen.getByText("Not assessed yet")).toBeVisible();
    expect(
      screen.queryByRole("region", { name: "Path to completion" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("region", { name: "Your next move" }),
    ).not.toBeInTheDocument();
    await user.click(screen.getByText(/How we know/));
    await user.click(screen.getByRole("button", { name: "Goal source 1" }));
    expect(source).toHaveBeenCalledWith("goal-source");
  });
  it("lets the founder review an existing decision even when a Next is missing", async () => {
    const data = focus();
    const decision = vi.fn();
    const user = userEvent.setup();
    render(
      <GoalBrief
        {...props}
        goal={data.goal}
        focus={data}
        waiting={[
          {
            ...fixtureWaiting[0],
            item_id: "decision",
            type: "decision",
            title: "Choose release scope",
            why: "The release needs a scope decision.",
            blocking_goal_ids: [data.goal.goal_id],
          },
        ]}
        onOpenDecision={decision}
      />,
    );
    await user.click(
      screen.getByRole("button", { name: /^Review decision(?::| →)/ }),
    );
    expect(decision).toHaveBeenCalledWith("decision");
  });
  it("shows a saved failed attempt without presenting its rejected draft", () => {
    const data = focus();
    data.latest_next = {
      goal_id: data.goal.goal_id,
      goal_version_id: data.goal.version_id,
      gap_assessment_id: "assessed",
      run_id: "failed-next",
      status: "failed",
      freshness: "current",
      replayed: false,
      answer: null,
    };
    render(
      <GoalBrief
        {...props}
        personId={undefined}
        waiting={[]}
        goal={data.goal}
        focus={data}
      />,
    );
    const next = document.querySelector(".brief-optional-next")!;
    expect(next).toHaveTextContent(
      "The last attempt could not produce a next move.",
    );
    expect(next).not.toHaveTextContent("has not been generated");
    expect(
      screen.queryByRole("button", { name: "Review next step" }),
    ).not.toBeInTheDocument();
  });
  it("shows assessed conditions and sources and starts an explicit refresh", async () => {
    const data = focus();
    const refresh = vi.fn();
    const source = vi.fn();
    const user = userEvent.setup();
    render(
      <GoalBrief
        {...props}
        goal={data.goal}
        focus={data}
        onOpenEvidence={source}
        refresh={{ pending: false, run: refresh }}
      />,
    );
    expect(screen.getByRole("heading", { name: "Launch Atlas" })).toBeVisible();
    const checkMap = screen.getByRole("group", { name: "Goal completion map" });
    expect(within(checkMap).getAllByRole("button")).toHaveLength(1);
    expect(
      within(checkMap).queryByRole("button", { name: /^Met / }),
    ).toBeNull();
    expect(
      within(checkMap).getByRole("button", {
        name: "Input requested Certificate issued",
      }),
    ).toBeVisible();
    expect(
      within(checkMap).getByRole("button", {
        name: "Input requested Certificate issued",
      }),
    ).toHaveAccessibleDescription("Blocked. The issuer has not issued it.");
    const reading = screen.getByRole("region", {
      name: "How we know",
    });
    await user.click(within(reading).getByText("How we know", { exact: true }));
    expect(
      within(
        screen.getByRole("region", { name: "Where things stand" }),
      ).getByText(data.gap.brief!.position),
    ).toBeVisible();
    expect(screen.getByRole("button", { name: "1 blocked" })).toBeVisible();
    await user.click(screen.getByText("Details & sources"));
    await user.click(
      within(
        screen.getByRole("region", { name: "Path to completion" }),
      ).getByRole("button", { name: "Source" }),
    );
    expect(source).toHaveBeenCalledWith("certificate-source", {
      claim: data.gap.conditions[0].summary,
    });
    await user.click(screen.getByRole("button", { name: "Update assessment" }));
    expect(refresh).toHaveBeenCalledOnce();
  });
  it("drafts the generated Question and permits editing and copying", async () => {
    const data = focus();
    data.latest_next = {
      goal_id: data.goal.goal_id,
      goal_version_id: data.goal.version_id,
      gap_assessment_id: "assessed",
      run_id: "next",
      status: "completed",
      freshness: "current",
      replayed: false,
      answer: {
        goal_next: {
          status: "ready",
          recommendation: {
            type: "question",
            purpose: "factual",
            question: "When will the certificate be issued?",
            rationale: "Issuance determines readiness.",
            resolution_need: "A dated issuer confirmation.",
          },
        },
      },
    };
    const user = userEvent.setup();
    const copy = vi.spyOn(navigator.clipboard, "writeText").mockResolvedValue();
    render(
      <GoalBrief
        {...props}
        personId={undefined}
        waiting={[]}
        goal={data.goal}
        focus={data}
      />,
    );
    expect(
      screen.getByRole("region", {
        name: "Suggested next action for this goal",
      }),
    ).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Review next step" }));
    await user.click(screen.getByText("Prepare a message to share"));
    const draft = screen.getByRole("textbox");
    expect(draft).toHaveValue(
      "When will the certificate be issued?\n\nIssuance determines readiness.\n\nA dated issuer confirmation.",
    );
    await user.clear(draft);
    await user.type(draft, "Please send the signed issuance record.");
    await user.click(screen.getByRole("button", { name: "Copy draft" }));
    expect(copy).toHaveBeenCalledWith(
      "Please send the signed issuance record.",
    );
  });
  it("keeps intent and mismatched assessments separate from progress", () => {
    const data = focus();
    const goal = {
      ...data.goal,
      version_id: "new-version",
      desired_state:
        "Refactor transactions. Verify that all alarms were accepted before rollout.",
    };
    render(<GoalBrief {...props} goal={goal} focus={data} />);
    expect(
      screen.getByRole("region", { name: "Where things stand" }),
    ).toHaveTextContent("Not assessed yet");
    expect(screen.queryByText("Certificate issued")).not.toBeInTheDocument();
    expect(
      screen.queryByText(data.gap.brief!.position),
    ).not.toBeInTheDocument();
    expect(goalTitle(goal, data.gap)).toBe("Refactor transactions");
  });
  it("hides a cached brief after its authorized read fails", () => {
    const data = focus();
    render(<GoalBrief {...props} goal={data.goal} focus={data} failed />);
    expect(
      screen.queryByText(data.gap.brief!.position),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { name: "Launch Atlas" }),
    ).not.toBeInTheDocument();
  });
  it("preserves stale labels and connection and survivor navigation", async () => {
    const data = focus();
    data.gap.freshness = "stale";
    data.goal = {
      ...data.goal,
      status: "closed",
      close_reason: "superseded",
      superseded_by_goal_id: "survivor",
    };
    data.connections = [
      {
        connection_id: "connection",
        goal_version_id: data.goal.version_id,
        relation: "context",
        reason: "Certificate evidence informs review.",
        evidence_ids: ["certificate-source"],
        object_ids: [],
        state_entry_version_ids: [],
        recorded_at: "2026-10-13T12:00:00Z",
      },
    ];
    const source = vi.fn();
    const goal = vi.fn();
    const user = userEvent.setup();
    render(
      <GoalBrief
        {...props}
        goal={data.goal}
        focus={data}
        onOpenGoal={goal}
        onOpenEvidence={source}
      />,
    );
    expect(
      within(
        screen.getByRole("region", { name: "Where things stand" }),
      ).getByRole("button", { name: "Where things stand" }),
    ).toHaveAccessibleDescription(/Last assessed/);
    await user.click(screen.getByText("Connected evidence and State"));
    await user.click(
      within(
        screen.getByText("Connected evidence and State").closest("details")!,
      ).getByRole("button"),
    );
    expect(source).toHaveBeenCalledWith("certificate-source");
    await user.click(
      screen.getByRole("button", { name: "Open the consolidated Goal" }),
    );
    expect(goal).toHaveBeenCalledWith("survivor");
  });
  it("uses the canonical current inquiry in its draft without rewriting the saved proposal", async () => {
    const data = focus();
    data.gap.freshness = "stale";
    data.gap.conditions = [];
    data.latest_next = {
      goal_id: data.goal.goal_id,
      goal_version_id: data.goal.version_id,
      gap_assessment_id: "assessed",
      run_id: "current-next",
      proposal_digest: "preserved-digest",
      status: "completed",
      freshness: "historical",
      replayed: false,
      current_inquiry: {
        investigation_id: "canonical-inquiry",
        status: "open",
        question: "What explains the later cohort?",
        working_state: "A later cohort is now reported.",
        next_needed: "Compare the later cohort's composition.",
      },
      answer: {
        goal_next: {
          status: "ready",
          recommendation: {
            type: "question",
            purpose: "factual",
            question: "What explains the later cohort?",
            rationale: "This comparison informs this Goal.",
            resolution_need: "No later cohort is reported.",
          },
        },
      },
    };
    const user = userEvent.setup();
    const copy = vi.spyOn(navigator.clipboard, "writeText").mockResolvedValue();
    render(
      <GoalBrief
        {...props}
        personId={undefined}
        waiting={[]}
        goal={data.goal}
        focus={data}
        acceptNext={{ pending: false, run: vi.fn() }}
      />,
    );
    await user.click(screen.getByText("How we know"));
    await user.click(screen.getByText("Earlier next step"));
    await user.click(screen.getByRole("button", { name: "Review next step" }));
    await user.click(screen.getByText("Prepare a message to share"));
    expect(screen.getByRole("textbox")).toHaveValue(
      "What explains the later cohort?\n\nThis comparison informs this Goal.\n\nCompare the later cohort's composition.",
    );
    await user.click(screen.getByRole("button", { name: "Copy draft" }));
    expect(copy).toHaveBeenCalledWith(
      expect.stringContaining("Compare the later cohort's composition."),
    );
    expect(data.latest_next.answer?.goal_next?.recommendation).toHaveProperty(
      "resolution_need",
      "No later cohort is reported.",
    );
    expect(
      screen.queryByRole("button", { name: "Open question" }),
    ).not.toBeInTheDocument();
  });

  it("shows what achieved the goal and links its closure evidence", async () => {
    const saved = focus();
    const goal = {
      ...saved.goal,
      desired_state: "Publish the approved release brief.",
      status: "closed",
      close_reason: "achieved",
      source_evidence_ids: ["original-request", "publication-proof"],
    };
    const data = {
      ...saved,
      goal,
      completion: {
        reason:
          "A separate read matched the published brief to the approved version.",
        recorded_at: "2026-10-14T12:00:00Z",
        evidence_ids: ["publication-proof"],
      },
    };
    const onOpenEvidence = vi.fn();
    render(
      <GoalBrief
        {...props}
        goal={goal}
        focus={data}
        onOpenEvidence={onOpenEvidence}
      />,
    );
    const completion = within(
      screen.getByRole("region", { name: "Goal completion" }),
    );
    expect(
      screen.queryByRole("region", { name: "Where things stand" }),
    ).not.toBeInTheDocument();
    expect(
      completion.getByText(
        "A separate read matched the published brief to the approved version.",
      ),
    ).toBeVisible();
    expect(completion.getByText("Oct 14, 2026")).toBeVisible();
    await userEvent.click(
      completion.getByRole("button", { name: "Read completion evidence" }),
    );
    expect(onOpenEvidence).toHaveBeenCalledWith("publication-proof");
  });
});

it("offers assessment recovery beside unavailable status and keeps history explicitly separate", async () => {
  const data = focus();
  data.gap = {
    goal_version_id: data.goal.version_id,
    freshness: "unavailable",
    refresh_state: "idle",
    text: null,
    conditions: [],
  };
  const run = vi.fn();
  render(
    <GoalBrief
      {...props}
      goal={data.goal}
      focus={data}
      refresh={{ pending: false, run, message: "Assessment updated." }}
    />,
  );
  expect(screen.getByText("Assessment unavailable")).toBeVisible();
  expect(screen.getByText("Read an earlier assessment")).toBeVisible();
  const button = screen.getByRole("button", { name: "Assess this goal" });
  expect(button).toBeVisible();
  expect(button).toHaveAccessibleDescription(/check the latest evidence/i);
  expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
  expect(button.closest("details")).toBeNull();
  expect(screen.queryByText("Assessment updated.")).not.toBeInTheDocument();
  expect(
    screen.queryByRole("region", { name: "Your next move" }),
  ).not.toBeInTheDocument();
  const user = userEvent.setup();
  await user.hover(button);
  expect(screen.getByRole("tooltip")).toHaveTextContent(
    /Company records have changed or this saved assessment cannot be reauthorized/,
  );
  await user.unhover(button);
  expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
  await user.tab();
  expect(button).toHaveFocus();
  expect(screen.getByRole("tooltip")).toBeVisible();
  await user.keyboard("{Escape}");
  expect(button).toHaveFocus();
  expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
  await user.keyboard("{Enter}");
  expect(run).toHaveBeenCalledOnce();
});
