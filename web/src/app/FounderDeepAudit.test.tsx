import { getAskReturn } from "../test/askSurface";
import { findAskSurface } from "../test/askSurface";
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
) {
  const preview = createPreviewApi();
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

async function openAtlas(user: ReturnType<typeof userEvent.setup>) {
  await user.click(
    await screen.findByRole("button", {
      name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
    }),
  );
  await screen.findByRole("region", { name: "Where things stand" });
}
it("hands source questions out of a request review and restores its exact private draft", async () => {
  const { user, fetch } = setup();
  await openAtlas(user);
  await user.click(
    screen.getByRole("button", {
      name: /Review details: Confirm the release engineer/,
    }),
  );
  const review = await screen.findByRole("dialog", { name: "Review details" });
  await user.click(
    within(review).getByRole("button", { name: "Prepare follow-up" }),
  );
  const message = within(review).getByRole("textbox", {
    name: "Follow-up message",
  });
  fireEvent.change(message, {
    target: { value: "Keep Noah’s exact staffing question. 東京" },
  });
  await user.click(
    within(review).getByRole("button", { name: /Read original/ }),
  );
  await user.click(
    await screen.findByRole("button", { name: "Ask about this source" }),
  );
  expect(screen.queryByRole("dialog", { name: "Review details" })).toBeNull();
  const input = screen.getByRole("textbox", { name: "Ask Fyralis" });
  await waitFor(() => expect(input).toHaveFocus());
  fireEvent.change(input, { target: { value: "What is still unknown?" } });
  await user.click(screen.getByRole("button", { name: "Send to Fyralis" }));
  const answer = await findAskSurface();
  await waitFor(() =>
    expect(within(answer).queryByText(/Checking company records/)).toBeNull(),
  );
  expect(screen.queryByRole("dialog", { name: "Review details" })).toBeNull();
  await user.click(getAskReturn(/^← /));
  await user.click(await screen.findByRole("button", { name: "Close source" }));
  const restored = await screen.findByRole("dialog", {
    name: "Review details",
  });
  const restoredMessage = within(restored).getByRole("textbox", {
    name: "Follow-up message",
  });
  expect(restoredMessage).toHaveValue(
    "Keep Noah’s exact staffing question. 東京",
  );
  await waitFor(() => expect(restoredMessage).toHaveFocus());
  await user.keyboard("{Escape}");
  expect(screen.queryByRole("dialog", { name: "Review details" })).toBeNull();
  await waitFor(() =>
    expect(
      screen.getByRole("button", {
        name: /Review details: Confirm the release engineer/,
      }),
    ).toHaveFocus(),
  );
  expect(
    fetch.mock.calls.filter(
      ([url, init]) =>
        String(url).includes("/commit") && init?.method === "POST",
    ),
  ).toHaveLength(0);
});
it("returns keyboard focus to the current Goal decision action after an answer remounts it", async () => {
  const { user, fetch } = setup();
  await openAtlas(user);
  const actionName = /Review decision: Choose Atlas/;
  await user.click(screen.getByRole("button", { name: actionName }));
  await user.click(screen.getByRole("button", { name: "Decision source 1" }));
  await user.click(
    await screen.findByRole("button", { name: "Ask about this source" }),
  );
  fireEvent.change(screen.getByRole("textbox", { name: "Ask Fyralis" }), {
    target: { value: "Which approval is still separate?" },
  });
  await user.click(screen.getByRole("button", { name: "Send to Fyralis" }));
  const answer = await findAskSurface();
  await user.click(within(answer).getByRole("button", { name: /^← / }));
  await user.click(await screen.findByRole("button", { name: "Close source" }));
  await screen.findByRole("dialog", { name: "Decision workspace" });
  await user.keyboard("{Escape}");
  await waitFor(() =>
    expect(screen.getByRole("button", { name: actionName })).toHaveFocus(),
  );
  expect(
    fetch.mock.calls.filter(
      ([url, init]) =>
        String(url).includes("/commit") && init?.method === "POST",
    ),
  ).toHaveLength(0);
});
it("keeps an unconfirmed decision through source Ask and returns to the same choice", async () => {
  const { user, fetch } = setup();
  await openAtlas(user);
  await user.click(
    screen.getByRole("button", { name: /Review decision: Choose Atlas/ }),
  );
  const dialog = await screen.findByRole("dialog", {
    name: "Decision workspace",
  });
  await user.click(
    within(dialog).getByRole("button", {
      name: /Request a formal limited-launch exception review/,
    }),
  );
  const chosen = screen.getByRole("region", {
    name: "Review your choice",
  }).textContent;
  await user.click(
    within(dialog).getByRole("button", { name: "Decision source 1" }),
  );
  await user.click(
    await screen.findByRole("button", { name: "Ask about this source" }),
  );
  expect(
    screen.queryByRole("dialog", { name: "Decision workspace" }),
  ).toBeNull();
  await waitFor(() =>
    expect(screen.getByRole("textbox", { name: "Ask Fyralis" })).toHaveFocus(),
  );
  await user.click(getAskReturn(/^← /));
  const restoredSource = await screen.findByRole("dialog", {
    name: "Original source",
  });
  await waitFor(() =>
    expect(restoredSource).toContainElement(
      document.activeElement as HTMLElement,
    ),
  );
  await user.click(
    within(restoredSource).getByRole("button", { name: "Close source" }),
  );
  expect(
    await screen.findByRole("dialog", { name: "Decision workspace" }),
  ).toBeVisible();
  const confirmation = screen.getByRole("region", {
    name: "Review your choice",
  });
  expect(confirmation.textContent).toBe(chosen);
  await waitFor(() => expect(confirmation).toHaveFocus());
  expect(
    fetch.mock.calls.filter(
      ([url, init]) =>
        String(url).includes("/commit") && init?.method === "POST",
    ),
  ).toHaveLength(0);
});
it.each(["Close", "Escape"])(
  "returns an unsent source question to its exact source before its private draft via %s",
  async (close) => {
    const { user, fetch } = setup();
    await openAtlas(user);
    await user.click(
      screen.getByRole("button", {
        name: /Review details: Confirm the release engineer/,
      }),
    );
    const review = await screen.findByRole("dialog", {
      name: "Review details",
    });
    await user.click(
      within(review).getByRole("button", { name: "Prepare follow-up" }),
    );
    fireEvent.change(
      within(review).getByRole("textbox", { name: "Follow-up message" }),
      { target: { value: "Keep the exact staffing question. 東京" } },
    );
    await user.click(
      within(review).getByRole("button", { name: /Read original/ }),
    );
    const source = await screen.findByRole("dialog", {
      name: "Original source",
    });
    fireEvent.change(
      within(source).getByRole("searchbox", { name: "Find in this source" }),
      { target: { value: "rollback" } },
    );
    source.scrollTop = 137;
    await user.click(
      within(source).getByRole("button", { name: "Ask about this source" }),
    );
    fireEvent.change(screen.getByRole("textbox", { name: "Ask Fyralis" }), {
      target: { value: "What is still unknown?" },
    });
    if (close === "Close") await user.click(getAskReturn(/^← /));
    else await user.keyboard("{Escape}");
    const restored = await screen.findByRole("dialog", {
      name: "Original source",
    });
    expect(
      within(restored).getByRole("searchbox", { name: "Find in this source" }),
    ).toHaveValue("rollback");
    expect(restored.scrollTop).toBe(137);
    await waitFor(() =>
      expect(restored).toContainElement(document.activeElement as HTMLElement),
    );
    await user.click(
      within(restored).getByRole("button", { name: "Ask about this source" }),
    );
    expect(screen.getByRole("textbox", { name: "Ask Fyralis" })).toHaveValue(
      "What is still unknown?",
    );
    await user.click(getAskReturn(/^← /));
    await user.click(
      within(
        await screen.findByRole("dialog", { name: "Original source" }),
      ).getByRole("button", { name: "Close source" }),
    );
    const draft = await screen.findByRole("dialog", { name: "Review details" });
    expect(
      within(draft).getByRole("textbox", { name: "Follow-up message" }),
    ).toHaveValue("Keep the exact staffing question. 東京");
    expect(
      fetch.mock.calls.filter(
        ([url, init]) =>
          init?.method === "POST" && String(url) !== "/api/ask/threads/draft",
      ),
    ).toHaveLength(0);
  },
);
it("does not bring a suspended decision into a different main view", async () => {
  const { user } = setup();
  await openAtlas(user);
  await user.click(
    screen.getByRole("button", { name: /Review decision: Choose Atlas/ }),
  );
  await user.click(
    await screen.findByRole("button", { name: "Decision source 1" }),
  );
  await user.click(
    await screen.findByRole("button", { name: "Ask about this source" }),
  );
  await user.click(screen.getByRole("button", { name: "Company goals" }));
  expect(
    screen.queryByRole("dialog", { name: "Decision workspace" }),
  ).toBeNull();
  expect(
    screen.getByRole("main", { name: "Your company goals" }),
  ).toBeVisible();
});
it("keeps company-scoped Ask explicit when opened from updates over a Goal", async () => {
  const { user } = setup();
  await openAtlas(user);
  await user.click(screen.getByRole("button", { name: "Company updates" }));
  const update = await screen.findByRole("article", {
    name: "Atlas launch",
  });
  await user.click(
    within(update).getByRole("button", {
      name: "✦ Ask about this",
    }),
  );
  const input = screen.getByRole("textbox", { name: "Ask Fyralis" });
  const chat = input.closest("main")!;
  expect(
    within(chat).getByRole("button", { name: "← Your company" }),
  ).toBeVisible();
});
it("does not tell the founder to assess a Goal when assessment is not available", async () => {
  useUI.setState({
    section: "goals",
    selectedGoalId: "atlas",
    inspectorOpen: true,
  });
  const { user } = setup((p) => {
    const gap = p.data.focuses.atlas.gap;
    gap.assessment_id = null;
    gap.conditions = [];
    gap.freshness = "unassessed";
  });
  await screen.findByRole("region", { name: "Where things stand" });
  const position = screen.getByRole("region", { name: "Where things stand" });
  expect(position).not.toHaveTextContent("Assess this goal when you’re ready");
  expect(position).toHaveTextContent("Assessment updates aren’t enabled here.");
  expect(
    within(position).getByRole("button", { name: "Copy setup request" }),
  ).toBeVisible();
  expect(screen.queryByRole("button", { name: "Assess this goal" })).toBeNull();
});

it("keeps keyboard position when the completed decision row leaves the refreshed queue", async () => {
  const { user, preview, client } = setup();
  await user.click(await screen.findByRole("button", { name: "Decisions" }));
  const home = screen.getByRole("main", { name: "Your relevant goals" });
  const entry = await within(home).findByRole("button", {
    name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
  });
  act(() => entry.focus());
  expect(entry).toHaveFocus();
  await act(async () =>
    client.setQueryData(["waiting"], (previous: any[]) =>
      previous.filter((d) => !d.blocking_goal_ids.includes("atlas")),
    ),
  );
  await waitFor(() => expect(entry).not.toBeInTheDocument());
  expect(
    within(home).getByRole("button", { name: /Open (?:goal: )?Hire/ }),
  ).toHaveFocus();
});
it("keeps the pin control focused, prevents repeat save, and exposes only one Goal Ask entry", async () => {
  let release!: () => void;
  const pending = new Promise<void>((resolve) => {
    release = resolve;
  });
  let pinPreview!: ReturnType<typeof createPreviewApi>;
  const { user, fetch } = setup(
    (p) => {
      pinPreview = p;
    },
    (input, init) => {
      if (
        String(input).includes("/home-preference") &&
        init?.method === "PUT"
      ) {
        return pending.then(() => pinPreview.fetch(input, init));
      }
    },
  );
  await openAtlas(user);
  await user.click(screen.getByText("Goal options", { exact: true }));
  const pin = await screen.findByRole("button", {
    name: "Pin goal",
  });
  await user.click(pin);
  expect(pin).toHaveFocus();
  expect(pin).toHaveAttribute("aria-disabled", "true");
  await user.click(pin);
  expect(
    fetch.mock.calls.filter(
      ([url, init]) =>
        String(url).includes("/home-preference") && init?.method === "PUT",
    ),
  ).toHaveLength(1);
  await act(async () => release());
  await waitFor(() => expect(pin).toHaveTextContent("Unpin goal"));
  expect(pin).toHaveFocus();
  await user.click(screen.getByText("How we know", { exact: true }));
  expect(screen.queryByRole("button", { name: "Ask Fyralis" })).toBeNull();
  expect(
    screen.getAllByRole("button", { name: /Ask Fyralis about/ }),
  ).toHaveLength(1);
});

it("keeps failed confirmation writing and returns lost focus to actionable retry before native success", async () => {
  let release!: (response: Response) => void;
  let fail = true;
  const { user, fetch } = setup(undefined, (url, init) =>
    fail &&
    String(url).includes("/gap/clarifications") &&
    init?.method === "POST"
      ? new Promise<Response>((resolve) => {
          release = resolve;
        })
      : undefined,
  );
  await user.click(await screen.findByRole("button", { name: "Show 2 more" }));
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
  const input = screen.getByRole("textbox", { name: "Your answer" });
  fireEvent.change(input, {
    target: { value: "The date remains unknown; Maya is checking." },
  });
  await user.click(screen.getByRole("button", { name: "Save answer" }));
  act(() => (document.activeElement as HTMLElement).blur());
  await act(async () =>
    release(
      new Response(JSON.stringify({ error: "declared_save_failure" }), {
        status: 503,
      }),
    ),
  );
  const retry = await screen.findByRole("button", { name: "Try saving again" });
  await waitFor(() => expect(retry).toHaveFocus());
  expect(input).toHaveValue("The date remains unknown; Maya is checking.");
  fail = false;
  await user.click(retry);
  expect(await screen.findByText("Your answer is saved")).toBeVisible();
  expect(
    fetch.mock.calls.filter(
      ([url, init]) =>
        String(url).includes("/gap/clarifications") && init?.method === "POST",
    ),
  ).toHaveLength(2);
});

it("hands an investigated company change to source Ask and restores that exact investigation", async () => {
  let records!: ReturnType<typeof createPreviewApi>;
  const { user } = setup(
    (p) => {
      records = p;
    },
    (url, init) => {
      if (String(url).startsWith("/api/company/cards"))
        return records.fetch(url, init).then(async (response) => {
          const cards = await response.json();
          const context = await (
            await records.fetch("/api/company/context")
          ).json();
          cards.state_changes = context.state_changes;
          return new Response(JSON.stringify(cards), { status: 200 });
        });
    },
  );
  await user.click(
    await screen.findByRole("button", { name: "Company goals" }),
  );
  const row = await screen.findByRole("article", {
    name: "Launch Atlas for enterprise customers",
  });
  await user.click(within(row).getByText("Preview", { exact: true }));
  await user.click(
    within(row).getByRole("button", { name: "Recorded change" }),
  );
  const investigation = await screen.findByRole("dialog", {
    name: "Recorded State update",
  });
  await user.click(
    within(investigation).getByRole("button", {
      name: /Source 1.*Read original/,
    }),
  );
  await user.click(
    await screen.findByRole("button", { name: "Ask about this source" }),
  );
  expect(
    screen.queryByRole("dialog", { name: "Recorded State update" }),
  ).toBeNull();
  await waitFor(() =>
    expect(screen.getByRole("textbox", { name: "Ask Fyralis" })).toHaveFocus(),
  );
  await user.click(getAskReturn(/^← /));
  const restoredSource = await screen.findByRole("dialog", {
    name: "Original source",
  });
  await waitFor(() =>
    expect(restoredSource).toContainElement(
      document.activeElement as HTMLElement,
    ),
  );
  await user.click(
    within(restoredSource).getByRole("button", { name: "Close source" }),
  );
  const resumed = await screen.findByRole("dialog", {
    name: "Recorded State update",
  });
  expect(
    within(resumed).getByRole("heading", {
      name: "Recorded understanding changed",
    }),
  ).toBeVisible();
  expect(
    within(resumed).getByRole("button", { name: "Close investigation" }),
  ).toHaveFocus();
});

it("keeps a next-step adoption in a clear keyboard review and commits only after explicit confirmation", async () => {
  const { user, fetch } = setup();
  await user.click(
    await screen.findByRole(
      "button",
      {
        name: /^Open (?:goal: )?Keep Acme’s renewal on track$/,
      },
      { timeout: 5000 },
    ),
  );
  expect(
    await screen.findByRole("region", {
      name: "Suggested next action for this goal",
    }),
  ).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Review next step" }));
  await user.click(
    screen.getByRole("button", { name: "Adopt recommendation" }),
  );
  const confirmation = screen.getByRole("region", {
    name: "Confirm next step",
  });
  await waitFor(() => expect(confirmation).toHaveFocus());
  expect(
    confirmation.parentElement!.querySelector("[data-track-trigger]"),
  ).not.toBeVisible();
  expect(
    within(confirmation).getByRole("button", { name: "Adopt recommendation" }),
  ).toBeVisible();
  expect(
    fetch.mock.calls.filter(
      ([url, init]) =>
        String(url).includes("/next/") && init?.method === "POST",
    ),
  ).toHaveLength(0);
  await user.click(
    within(confirmation).getByRole("button", { name: "Cancel" }),
  );
  const trigger = screen.getByRole("button", { name: "Adopt recommendation" });
  await waitFor(() => expect(trigger).toHaveFocus());
  await user.click(trigger);
  await user.click(
    within(screen.getByRole("region", { name: "Confirm next step" })).getByRole(
      "button",
      { name: "Adopt recommendation" },
    ),
  );
  expect(await screen.findByText(/Recommendation saved/)).toBeVisible();
  expect(
    fetch.mock.calls.filter(
      ([url, init]) =>
        String(url).includes("/next/") && init?.method === "POST",
    ),
  ).toHaveLength(1);
});
// Composite route/focus recovery includes an explicitly held lost-response read.
// Keep its bounded scenario budget separate from component and browser latency gates.
it.each([
  { scope: "goal", newer: false },
  { scope: "company", newer: false },
  { scope: "goal", newer: true },
] as const)(
  "recovers the exact $scope follow-up, preserving newer writing=$newer",
  async ({ scope, newer }) => {
    let records!: ReturnType<typeof createPreviewApi>;
    let sends = 0;
    let saved: any;
    let receipt = "";
    let release!: () => void;
    const resumed = new Promise<void>((resolve) => {
      release = resolve;
    });
    const { user, fetch } = setup(
      (p) => {
        records = p;
      },
      (url, init) => {
        if (
          String(url) === "/api/ask" &&
          init?.method === "POST" &&
          ++sends === 2
        ) {
          receipt = "product-ask:" + JSON.parse(String(init.body)).request_id;
          return records.fetch(url, init).then(async (response) => {
            saved = await response.json();
            return new Response(
              JSON.stringify({ error: "declared_lost_response" }),
              { status: 503 },
            );
          });
        }
        if (
          receipt &&
          String(url).startsWith("/api/ask/threads/") &&
          !init?.method
        )
          return newer
            ? resumed.then(() => records.fetch(url, init))
            : records.fetch(url, init);
      },
    );
    if (scope === "goal") {
      await openAtlas(user);
      await user.click(
        screen.getByRole("button", { name: /Ask Fyralis about/ }),
      );
    } else
      await user.click(
        await screen.findByRole("button", { name: /Ask about your company/ }),
      );
    fireEvent.change(screen.getByRole("textbox", { name: "Ask Fyralis" }), {
      target: { value: "What is still unknown about Atlas?" },
    });
    await user.click(screen.getByRole("button", { name: "Send to Fyralis" }));
    await screen.findByText("What is still unknown about Atlas?", {
      selector: ".conversation-question",
    });
    await waitFor(() =>
      expect(document.querySelector(".conversation-answer")).not.toBeNull(),
    );
    fireEvent.change(screen.getByRole("textbox", { name: "Ask Fyralis" }), {
      target: { value: "What should I confirm first?" },
    });
    await user.click(screen.getByRole("button", { name: "Send to Fyralis" }));
    if (newer) {
      await waitFor(() =>
        expect(
          fetch.mock.calls.some(([url]) =>
            String(url).startsWith("/api/ask/threads/"),
          ),
        ).toBe(true),
      );
      fireEvent.change(screen.getByRole("textbox", { name: "Ask Fyralis" }), {
        target: { value: "Keep this newer thought." },
      });
      await act(async () => release());
    }
    const chat = await findAskSurface();
    expect(chat.querySelector(".conversation-header")).not.toHaveTextContent(
      "Reading context",
    );
    await waitFor(() =>
      expect(chat.querySelectorAll(".conversation-answer")).toHaveLength(2),
    );
    expect(
      await screen.findByText("What should I confirm first?", {
        selector: ".conversation-question",
      }),
    ).toBeVisible();
    expect(
      screen.getByRole("button", {
        name: scope === "goal" ? /^← Launch Atlas/ : "← Your company",
      }),
    ).toBeVisible();
    expect(screen.getByRole("textbox", { name: "Ask Fyralis" })).toHaveValue(
      newer ? "Keep this newer thought." : "",
    );
    expect(
      fetch.mock.calls.filter(
        ([url, init]) => String(url) === "/api/ask" && init?.method === "POST",
      ),
    ).toHaveLength(2);
    const issued = JSON.parse(
      String(
        fetch.mock.calls.filter(
          ([url, init]) =>
            String(url) === "/api/ask" && init?.method === "POST",
        )[1][1]?.body,
      ),
    );
    expect(issued.thread_id).toBeTruthy();
    expect(issued.parent_request_id).toBeTruthy();
    expect(issued.message_text).toBe("What should I confirm first?");
    expect(issued.goal_id).toBe(scope === "goal" ? "atlas" : undefined);
    fireEvent.change(screen.getByRole("textbox", { name: "Ask Fyralis" }), {
      target: { value: "Who should take it forward?" },
    });
    await user.click(screen.getByRole("button", { name: "Send to Fyralis" }));
    await screen.findByText("Who should take it forward?", {
      selector: ".conversation-question",
    });
    const continued = JSON.parse(
      String(
        fetch.mock.calls.filter(
          ([url, init]) =>
            String(url) === "/api/ask" && init?.method === "POST",
        )[2][1]?.body,
      ),
    );
    expect(continued.goal_id).toBe(scope === "goal" ? "atlas" : undefined);
    expect(continued.thread_id).toBe(issued.thread_id);
    expect(continued.parent_request_id).toBeTruthy();
  },
  8_000,
);
