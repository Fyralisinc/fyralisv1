import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  render,
  screen,
  within,
  waitFor,
  act,
  fireEvent,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, afterEach, expect, it, vi } from "vitest";
import { App } from "./App";
import type { Assignment } from "../api/work";
import { useUI } from "../state/ui";
import { createPreviewApi } from "../preview/api";
beforeEach(() => {
  window.history.replaceState({}, "", "/");
  HTMLElement.prototype.scrollIntoView = vi.fn();
  useUI.setState({
    section: "home",
    homeFilter: "all",
    selectedGoalId: undefined,
    selectedWorkId: undefined,
    inspectorOpen: false,
    askOpen: false,
    selectedDecisionId: undefined,
    utility: undefined,
  });
});
afterEach(() => vi.unstubAllGlobals());
function setup(
  configure?: (preview: ReturnType<typeof createPreviewApi>) => void,
  override?: (
    input: RequestInfo | URL,
    init?: RequestInit,
  ) => Response | Promise<Response> | undefined,
  founderHandoff = false,
) {
  const preview = createPreviewApi(founderHandoff);
  preview.delay(0);
  configure?.(preview);
  const fetch = vi.fn(
    (input: RequestInfo | URL, init?: RequestInit) =>
      override?.(input, init) ?? preview.fetch(input, init),
  );
  vi.stubGlobal("fetch", fetch);
  vi.stubGlobal(
    "EventSource",
    class extends EventTarget {
      close() {}
    },
  );
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <App />
    </QueryClientProvider>,
  );
  return { user: userEvent.setup(), preview, fetch, client };
}
it("uses one Goal entry and arrives at its exact blocker before any review or write", async () => {
  const { user, fetch } = setup();
  const home = await screen.findByRole("main", { name: "Your relevant goals" });
  const row = await within(home).findByRole("article", {
    name: "Keep Acme’s renewal on track",
  });
  expect(
    within(row).getAllByRole("button", { name: /^Open goal:/ }),
  ).toHaveLength(1);
  expect(
    within(row).queryByRole("button", {
      name: /Review details|Review confirmation|Review decision/,
    }),
  ).toBeNull();
  const opener = within(row).getByRole("button", {
    name: /^Open (?:goal: )?Keep Acme’s renewal on track$/,
  });
  vi.spyOn(opener, "getClientRects").mockReturnValue([
    { width: 700, height: 112 },
  ] as unknown as DOMRectList);
  await user.click(opener);
  const thread = await screen.findByRole("article", {
    name: "Executive commitment",
  });
  const action = within(thread).getByRole("button", {
    name: /Review blocker: Review Maya/,
  });
  await waitFor(() => expect(action).toHaveFocus());
  expect(thread).toHaveAttribute("data-attention-target", "true");
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(
    fetch.mock.calls.filter(
      ([url, init]) =>
        init?.method === "POST" && String(url) !== "/api/ask/threads/draft",
    ),
  ).toHaveLength(0);
  await user.click(action);
  expect(
    await screen.findByRole("dialog", { name: "Review details" }),
  ).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Close follow-up" }));
  await user.click(screen.getByRole("button", { name: "Back to Today" }));
  expect(row).toBeVisible();
  expect(
    within(row).getByRole("button", {
      name: /^Open (?:goal: )?Keep Acme’s renewal on track$/,
    }),
  ).toHaveFocus();
});
it("uses Goal rows in the Decisions filter and retains independent requests inside the Goal", async () => {
  const { user } = setup();
  await screen.findByText("Choose Atlas’s certification route");
  await user.click(screen.getByRole("button", { name: /^Decisions/ }));
  const home = screen.getByRole("main", { name: "Your relevant goals" });
  const row = within(home)
    .getAllByRole("article", { name: "Launch Atlas for enterprise customers" })
    .find((el) => el.closest("[hidden]") === null)!;
  expect(
    within(row).getByRole("button", {
      name: "Review decision: Choose Atlas’s certification route",
    }),
  ).toBeVisible();
  await user.click(
    within(row).getByRole("button", {
      name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
    }),
  );
  const action = await screen.findByRole("button", {
    name: "Review decision: Choose Atlas’s certification route",
  });
  await waitFor(() => expect(action).toHaveFocus());
  expect(action.closest("article")).toHaveAttribute(
    "data-attention-target",
    "true",
  );
  expect(
    screen.getByRole("button", {
      name: /Review details: Confirm the release engineer/,
    }),
  ).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Back to Today" }));
  expect(screen.getByRole("button", { name: /^Decisions/ })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  expect(window.location.search).toBe("?home=decisions");
});
it("puts requests for the founder ahead of suggestions and opens the same delegated Work", async () => {
  const { user, fetch } = setup(undefined, undefined, true);
  const home = await screen.findByRole("main", { name: "Your relevant goals" });
  const requests = await within(home).findByRole("article", {
    name: "Launch Atlas for enterprise customers",
  });
  expect(
    within(requests).getByText("Choose Atlas’s certification route"),
  ).toBeVisible();
  const suggestions = await within(home).findByRole("region", {
    name: "Suggested next steps",
  });
  expect(
    requests.compareDocumentPosition(suggestions) &
      Node.DOCUMENT_POSITION_FOLLOWING,
  ).toBeTruthy();
  expect(
    within(suggestions).queryByRole("button", { name: /Review decision/ }),
  ).toBeNull();
  const suggestion = within(suggestions).getByRole("button", {
    name: "Open goal: Keep enterprise retention above 95%",
  });
  expect(suggestion).toHaveAccessibleDescription(
    /Maya can compare the latest 96%/,
  );
  await user.click(suggestion);
  const next = await screen.findByRole("region", {
    name: "Suggested next action for this goal",
  });
  await waitFor(() =>
    expect(
      screen.getByRole("heading", {
        name: "Keep enterprise retention above 95%",
      }),
    ).toHaveFocus(),
  );
  const start = await within(next).findByRole("button", {
    name: "Start work on this goal",
  });
  const writes = () =>
    fetch.mock.calls.filter(([, init]) => init?.method === "POST");
  expect(writes()).toHaveLength(0);
  await user.click(start);
  const open = await screen.findByRole("button", { name: "Open work" });
  expect(writes()).toHaveLength(1);
  expect(JSON.parse(String(writes()[0][1]?.body))).toMatchObject({
    question: "Complete this goal.",
    message_text: "Complete this goal.",
    goal_id: "retention",
    goal_version_id: "retention-v1",
  });
  expect(new URLSearchParams(location.search).has("ask")).toBe(false);
  await user.click(open);
  expect(new URLSearchParams(location.search).get("work")).toBe(
    "goal-pursuit:synthetic-retention",
  );
  expect(
    await screen.findByRole("heading", {
      name: "Keep enterprise retention above 95%",
    }),
  ).toBeVisible();
  expect(writes()).toHaveLength(1);
});
it("shows the saved assignment step and blocker on the Goal after its assessment becomes stale", async () => {
  const id = "goal-pursuit:retention-handoff";
  const item: Assignment = {
    assignment_id: id,
    pursuit_id: id,
    goal_id: "retention",
    goal_version: "retention-v1",
    title: "Review the retention handover",
    instruction: "Verify the approved handover.",
    status: "waiting",
    phase: "execute",
    wait_reason: "owner_choice",
    version: 2,
    current_goal: true,
    next_action: "external_reply",
  };
  const blocker = {
    reason: "Review requires confirmation of the target account.",
    resolution: "Confirm the account before applying the change.",
  };
  let handoff: { handoff_step: string; blocker: typeof blocker } | undefined = {
    handoff_step: "Check the handover account",
    blocker,
  };
  let operator!: ReturnType<typeof createPreviewApi>;
  const { user, fetch, client, preview } = setup(
    (configured) => {
      operator = configured;
    },
    (input, init) => {
      const path = decodeURIComponent(
        new URL(String(input), location.origin).pathname,
      );
      if (path === "/api/session")
        return operator.fetch(input, init).then(async (response) => {
          const session = await response.json();
          return Response.json({
            ...session,
            operations: { ...session.operations, decision_commit: false },
          });
        });
      if (path === "/api/work/assignments")
        return Response.json({ items: [item], next_cursor: null });
      if (path === `/api/work/assignments/${id}`)
        return Response.json({
          assignment: item,
          ...handoff,
          earlier_runs: [],
          jobs: [],
          active_work_id: null,
          decision_id: null,
          baseline: null,
          observation: null,
          history_limited: false,
        });
    },
    true,
  );
  await user.click(
    await screen.findByRole("button", {
      name: "Open goal: Keep enterprise retention above 95%",
    }),
  );
  const initialProgress = within(
    await screen.findByRole("region", { name: "Work toward this goal" }),
  );
  expect(await initialProgress.findByText("Waiting for a reply")).toBeVisible();
  expect(
    await within(
      initialProgress.getByRole("region", { name: "Current step" }),
    ).findByText("Check the handover account"),
  ).toBeVisible();
  expect(
    within(initialProgress.getByRole("region", { name: "Blocker" })).getByText(
      blocker.reason,
    ),
  ).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Open work" }));
  expect(new URLSearchParams(location.search).get("work")).toBe(id);

  item.next_action = "approval";
  preview.data.focuses.retention.gap.freshness = "stale";
  await act(async () => {
    await client.invalidateQueries({ queryKey: ["focus", "retention"] });
    await client.invalidateQueries({ queryKey: ["assignments"] });
  });
  await user.click(await screen.findByRole("button", { name: /Open goal ↗/ }));
  const progress = await screen.findByRole("region", {
    name: "Work toward this goal",
  });
  expect(
    await within(progress).findByText("Waiting for approval"),
  ).toBeVisible();
  expect(
    within(within(progress).getByRole("region", { name: "Blocker" })).getByText(
      blocker.resolution,
    ),
  ).toBeVisible();
  expect(
    screen.queryByRole("region", {
      name: "Suggested next action for this goal",
    }),
  ).toBeNull();
  expect(
    screen.queryByRole("button", { name: /approve|start work/i }),
  ).toBeNull();
  await user.click(within(progress).getByRole("button", { name: "Open work" }));
  expect(new URLSearchParams(location.search).get("work")).toBe(id);
  item.status = "needs_attention";
  item.phase = "assess";
  item.wait_reason = "CodexCliProtocolError";
  item.version += 1;
  delete item.next_action;
  handoff = undefined;
  await act(async () => {
    await client.invalidateQueries({ queryKey: ["assignments"] });
    await client.invalidateQueries({ queryKey: ["assignment"] });
  });

  const reason =
    "Fyralis couldn’t validate the model’s response for this step.";
  const assertAssessmentBlocker = async (
    surface: ReturnType<typeof within>,
  ) => {
    const step = within(
      await surface.findByRole("region", { name: "Current step" }),
    );
    expect(await step.findByText("Assessing the goal")).toBeVisible();
    const blocked = within(
      await surface.findByRole("region", { name: "Blocker" }),
    );
    expect(await blocked.findByText(reason)).toBeVisible();
  };
  await user.click(await screen.findByRole("button", { name: /Open goal ↗/ }));
  const reopened = within(
    await screen.findByRole("region", { name: "Work toward this goal" }),
  );
  await assertAssessmentBlocker(reopened);
  await user.click(reopened.getByRole("button", { name: "Open work" }));
  await assertAssessmentBlocker(within(document.body));
  expect(new URLSearchParams(location.search).get("work")).toBe(id);
  expect(
    fetch.mock.calls.filter(([, init]) => init?.method === "POST"),
  ).toHaveLength(0);
});
it("checks the saved Goal request after an interrupted reply without sending again", async () => {
  let original: RequestInit | undefined;
  let requestId: string | undefined;
  let simulator: ReturnType<typeof createPreviewApi>;
  const { user, fetch } = setup(
    (preview) => {
      simulator = preview;
    },
    (input, init) => {
      const path = new URL(String(input), location.origin).pathname;
      if (path === "/api/ask" && init?.method === "POST") {
        original = init;
        requestId = JSON.parse(String(init.body)).request_id;
        return Promise.reject(new TypeError("Response interrupted"));
      }
      if (
        requestId &&
        decodeURIComponent(path) === `/api/ask/product-ask:${requestId}`
      )
        return simulator.fetch("/api/ask", original);
    },
    true,
  );
  await user.click(
    await screen.findByRole("button", {
      name: "Open goal: Keep enterprise retention above 95%",
    }),
  );
  await user.click(
    await screen.findByRole("button", { name: "Start work on this goal" }),
  );
  expect(await screen.findByText(/The reply was interrupted/)).toBeVisible();
  await user.click(
    screen.getByRole("button", { name: "Check original request" }),
  );
  await user.click(await screen.findByRole("button", { name: "Open work" }));
  expect(
    await screen.findByRole("heading", {
      name: "Keep enterprise retention above 95%",
    }),
  ).toBeVisible();
  expect(
    fetch.mock.calls.filter(([, init]) => init?.method === "POST"),
  ).toHaveLength(1);
  expect(
    fetch.mock.calls.some(
      ([input, init]) =>
        decodeURIComponent(String(input)).endsWith(
          `/api/ask/product-ask:${requestId}`,
        ) && !init?.method,
    ),
  ).toBe(true);
});
it("shows the latest Goal rather than targeting a condition from an obsolete assessment", async () => {
  const { user, preview } = setup();
  const entry = await screen.findByRole("button", {
    name: /^Open (?:goal: )?Keep Acme’s renewal on track$/,
  });
  preview.data.focuses.acme.gap.assessment_id = "newer-acme-assessment";
  await user.click(entry);
  expect(
    await screen.findByText(
      "This goal has changed since Home was loaded. You’re seeing its latest state.",
    ),
  ).toBeVisible();
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(
    screen.getByRole("heading", {
      name: "Keep Acme’s renewal on track",
      level: 1,
    }),
  ).toBeVisible();
});

it("retains a decision linked to a closed Goal and opens its exact native request", async () => {
  const { user } = setup((p) => {
    p.data.focuses.atlas.goal.status = "closed";
    p.data.goals.find((g) => g.goal_id === "atlas")!.status = "closed";
  });
  await user.click(await screen.findByRole("button", { name: "Decisions" }));
  await user.click(
    await screen.findByRole("button", {
      name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
    }),
  );
  const action = await screen.findByRole("button", {
    name: "Review decision: Choose Atlas’s certification route",
  });
  await waitFor(() => expect(action).toHaveFocus());
  await user.click(action);
  expect(
    await screen.findByRole("dialog", { name: "Decision workspace" }),
  ).toBeVisible();
});
it("keeps confirmation writing and saves it against the exact request after Home-to-Goal navigation", async () => {
  const { user, fetch } = setup();
  await user.click(await screen.findByRole("button", { name: "Show 2 more" }));
  const open = screen.getByRole("button", {
    name: /^Open (?:goal: )?Get new customers to value in seven days$/,
  });
  await user.click(open);
  const action = await screen.findByRole("button", {
    name: /Review confirmation: Confirm Birch/,
  });
  await waitFor(() => expect(action).toHaveFocus());
  await user.click(action);
  const dialog = await screen.findByRole("dialog", {
    name: "Record confirmation",
  });
  fireEvent.change(
    within(dialog).getByRole("textbox", { name: "Your answer" }),
    { target: { value: "The date is still unknown; Maya is checking." } },
  );
  await user.click(screen.getByRole("button", { name: "Close follow-up" }));
  await user.click(screen.getByRole("button", { name: "Back to Today" }));
  await user.click(
    screen.getByRole("button", {
      name: /^Open (?:goal: )?Get new customers to value in seven days$/,
    }),
  );
  await user.click(
    await screen.findByRole("button", {
      name: /Review confirmation: Confirm Birch/,
    }),
  );
  expect(screen.getByRole("textbox", { name: "Your answer" })).toHaveValue(
    "The date is still unknown; Maya is checking.",
  );
  await user.click(screen.getByRole("button", { name: "Save answer" }));
  await screen.findByText("Your answer is saved");
  const writes = fetch.mock.calls.filter(
    ([path, init]) =>
      String(path).includes("/gap/clarifications") && init?.method === "POST",
  );
  expect(writes).toHaveLength(1);
  expect(JSON.parse(String(writes[0][1]?.body))).toMatchObject({
    goal_version_id: "onboarding-v1",
    assessment_id: "onboarding-assessment-1",
    request_key: "onboarding-check-1:0",
    response_text: "The date is still unknown; Maya is checking.",
  });
});
it("recovers a failed native Goal read before revealing the requested action", async () => {
  let fail = true;
  const { user } = setup(undefined, (url) =>
    String(url).includes("/goals/acme/focus") && fail
      ? new Response(JSON.stringify({ error: "declared_read_failure" }), {
          status: 503,
          headers: { "Content-Type": "application/json" },
        })
      : undefined,
  );
  await user.click(
    await screen.findByRole("button", {
      name: /^Open (?:goal: )?Keep Acme’s renewal on track$/,
    }),
  );
  await screen.findByText("The saved assessment couldn’t be loaded");
  expect(
    screen.queryByRole("button", { name: /Review blocker: Review Maya/ }),
  ).toBeNull();
  fail = false;
  await user.click(screen.getByRole("button", { name: "Try again" }));
  const action = await screen.findByRole("button", {
    name: /Review blocker: Review Maya/,
  });
  await waitFor(() => expect(action).toHaveFocus());
  expect(screen.queryByRole("dialog")).toBeNull();
});
it.each(["current", "changed"] as const)(
  "does not take focus or writing from Ask when the Goal target becomes %s or refreshes",
  async (mode) => {
    let release!: (response: Response) => void;
    let first = true;
    const { user, preview, client, fetch } = setup(undefined, (url) => {
      if (String(url).includes("/goals/acme/focus") && first) {
        first = false;
        return new Promise<Response>((resolve) => {
          release = resolve;
        });
      }
    });
    await user.click(
      await screen.findByRole("button", {
        name: /^Open (?:goal: )?Keep Acme’s renewal on track$/,
      }),
    );
    await user.click(
      screen.getByRole("button", {
        name: "Ask Fyralis about Keep Acme’s renewal on track",
      }),
    );
    const input = screen.getByRole("textbox", { name: "Ask Fyralis" });
    fireEvent.change(input, {
      target: { value: "Keep this thought while the Goal opens." },
    });
    if (mode === "changed")
      preview.data.focuses.acme.gap.assessment_id = "updated-while-writing";
    await act(async () =>
      release(await preview.fetch("/api/goals/acme/focus?context=brief")),
    );
    await waitFor(() =>
      expect(
        screen.getByRole("button", {
          name: /Review blocker: Review Maya/,
          hidden: true,
        }),
      ).toBeInTheDocument(),
    );
    expect(input).toHaveFocus();
    expect(input).toHaveValue("Keep this thought while the Goal opens.");
    await act(async () => {
      await client.invalidateQueries({ queryKey: ["focus"] });
    });
    expect(input).toHaveFocus();
    expect(input).toHaveValue("Keep this thought while the Goal opens.");
    expect(
      fetch.mock.calls.filter(
        ([url, init]) =>
          init?.method === "POST" && String(url) !== "/api/ask/threads/draft",
      ),
    ).toHaveLength(0);
  },
);

it.each(["matches-home", "changed"] as const)(
  "waits for a cached Goal's native refetch before reconciling %s attention",
  async (mode) => {
    let hold = false;
    let release!: (response: Response) => void;
    const { user, preview, client, fetch } = setup(undefined, (url) =>
      String(url).includes("/goals/acme/focus") && hold
        ? new Promise<Response>((resolve) => {
            release = resolve;
          })
        : undefined,
    );
    await user.click(
      await screen.findByRole("button", {
        name: /^Open (?:goal: )?Keep Acme’s renewal on track$/,
      }),
    );
    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: /Review blocker: Review Maya/ }),
      ).toHaveFocus(),
    );
    await user.click(screen.getByRole("button", { name: "Back to Today" }));
    preview.data.focuses.acme.gap.assessment_id = "acme-a2";
    const updatedAction = "Review Maya’s updated recovery commitments.";
    preview.data.focuses.acme.gap.conditions.find(
      (c) => c.condition_id === "acme-check-1",
    )!.interventions![0].action = updatedAction;
    if (mode === "matches-home") {
      await act(async () => {
        await client.invalidateQueries({ queryKey: ["personal-goals"] });
      });
      await screen.findByText(updatedAction);
    }
    hold = true;
    fireEvent.click(
      screen.getByRole("button", {
        name: /^Open (?:goal: )?Keep Acme’s renewal on track$/,
      }),
    );
    await waitFor(() => expect(release).toBeTypeOf("function"));
    expect(
      screen.queryByText(
        "This goal has changed since Home was loaded. You’re seeing its latest state.",
      ),
    ).toBeNull();
    expect(
      screen.getByRole("button", { name: /Review blocker: Review Maya/ }),
    ).not.toHaveFocus();
    hold = false;
    await act(async () =>
      release(await preview.fetch("/api/goals/acme/focus?context=brief")),
    );
    if (mode === "matches-home") {
      await waitFor(() =>
        expect(
          screen.getByRole("button", { name: /Review blocker: Review Maya/ }),
        ).toHaveFocus(),
      );
      expect(
        screen.queryByText(
          "This goal has changed since Home was loaded. You’re seeing its latest state.",
        ),
      ).toBeNull();
    } else
      expect(
        await screen.findByText(
          "This goal has changed since Home was loaded. You’re seeing its latest state.",
        ),
      ).toBeVisible();
    expect(
      fetch.mock.calls.filter(
        ([url, init]) =>
          init?.method === "POST" && String(url) !== "/api/ask/threads/draft",
      ),
    ).toHaveLength(0);
  },
);

it("does not substitute another control when the exact personal request is withdrawn", async () => {
  const { user, preview, fetch } = setup();
  const opener = await screen.findByRole("button", {
    name: /^Open (?:goal: )?Keep Acme’s renewal on track$/,
  });
  preview.data.focuses.acme.gap.conditions.find(
    (c) => c.condition_id === "acme-check-1",
  )!.interventions = [];
  await user.click(opener);
  expect(
    await screen.findByText(
      "This goal has changed since Home was loaded. You’re seeing its latest state.",
    ),
  ).toBeVisible();
  expect(
    screen.queryByRole("button", { name: /Review blocker: Review Maya/ }),
  ).toBeNull();
  expect(
    within(
      screen.getByRole("article", { name: "Executive commitment" }),
    ).getByText("Executive commitment"),
  ).toBeVisible();
  expect(
    fetch.mock.calls.filter(
      ([url, init]) =>
        init?.method === "POST" && String(url) !== "/api/ask/threads/draft",
    ),
  ).toHaveLength(0);
});
