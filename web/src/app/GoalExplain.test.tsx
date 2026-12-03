import { getAskReturn } from "../test/askSurface";
import { findAskSurface, getAskSurface } from "../test/askSurface";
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
  override?: (
    input: RequestInfo | URL,
    init?: RequestInit,
    preview?: ReturnType<typeof createPreviewApi>,
  ) => Response | Promise<Response> | undefined,
  configure?: (preview: ReturnType<typeof createPreviewApi>) => void,
) {
  const preview = createPreviewApi();
  preview.delay(0);
  configure?.(preview);
  const fetch = vi.fn(
    (input: RequestInfo | URL, init?: RequestInit) =>
      override?.(input, init, preview) ?? preview.fetch(input, init),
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
  return { user: userEvent.setup(), fetch, preview, client };
}
const posts = (fetch: ReturnType<typeof setup>["fetch"]) =>
  fetch.mock.calls.filter(
    ([url, init]) => String(url) === "/api/ask" && init?.method === "POST",
  );
async function atlas(user: ReturnType<typeof userEvent.setup>) {
  await user.click(
    await screen.findByRole("button", {
      name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
    }),
  );
  return screen.findByRole("region", { name: "Where things stand" });
}
it("explains the exact item in one read-only Ask and keeps the Goal draft and every request", async () => {
  const { user, fetch, preview } = setup();
  await atlas(user);
  await user.click(screen.getByRole("button", { name: "1 blocked" }));
  await user.click(
    screen.getByRole("button", {
      name: "Ask Fyralis about Launch Atlas for enterprise customers",
    }),
  );
  fireEvent.change(screen.getByRole("textbox", { name: "Ask Fyralis" }), {
    target: { value: "Keep my private staffing question." },
  });
  await user.click(getAskReturn(/^← /));
  const opener = screen.getByRole("button", {
    name: "Explain more: Certification route chosen",
  });
  await user.hover(opener);
  expect(
    document.getElementById(opener.getAttribute("aria-describedby")!),
  ).toHaveTextContent("Explain more");
  await user.click(opener);
  const answer = await findAskSurface();
  await waitFor(() =>
    expect(within(answer).queryByText(/Checking company records/)).toBeNull(),
  );
  await waitFor(() => expect(posts(fetch)).toHaveLength(1));
  expect(JSON.parse(String(posts(fetch)[0][1]?.body))).toMatchObject({
    goal_id: "atlas",
    mode: "quick_answer",
  });
  expect(JSON.parse(String(posts(fetch)[0][1]?.body)).question).toContain(
    preview.data.focuses.atlas.gap.conditions.find(
      (c) => c.label === "Certification route chosen",
    )!.summary,
  );
  expect(JSON.parse(String(posts(fetch)[0][1]?.body)).question).not.toContain(
    "Keep my private staffing question.",
  );
  expect(
    within(answer).getByRole("textbox", { name: "Ask Fyralis" }),
  ).toHaveValue("Keep my private staffing question.");
  await waitFor(() =>
    expect(within(answer).getByRole("textbox")).toHaveFocus(),
  );
  expect(
    within(answer).getByText("Explain Certification route chosen", {
      selector: ".conversation-question",
    }),
  ).toBeVisible();
  await user.click(getAskReturn(/^← /));
  expect(
    screen.getByRole("button", { name: /Review decision: Choose Atlas/ }),
  ).toBeVisible();
  await user.click(
    within(
      screen.getByRole("group", { name: "Goal completion map" }),
    ).getByRole("button", { name: /Rollback verification/ }),
  );
  expect(
    screen.getByRole("button", {
      name: /Review details: Confirm the release engineer/,
    }),
  ).toBeVisible();
  await user.click(
    screen.getByRole("button", {
      name: "Ask Fyralis about Launch Atlas for enterprise customers",
    }),
  );
  expect(screen.getByRole("textbox", { name: "Ask Fyralis" })).toHaveValue(
    "Keep my private staffing question.",
  );
}, 15_000);
it("uses the check map to reveal the real check, with no review or command", async () => {
  const { user, fetch } = setup();
  await atlas(user);
  await user.click(screen.getByRole("button", { name: "1 blocked" }));
  const thread = screen.getByRole("article", {
    name: "Certification route chosen",
  });
  expect(thread).toHaveAttribute("data-attention-target", "true");
  expect(
    within(thread).getByText(/Noah.*certification|certification.*route/i),
  ).toBeVisible();
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(
    fetch.mock.calls.filter(([, init]) => init?.method === "POST"),
  ).toHaveLength(0);
});

it.each([
  "This goal",
  "Where things stand",
  "Path to completion",
  "What’s done",
  "Next steps",
])(
  "explains %s with the selected Goal context and no decision or write",
  async (label) => {
    const { user, fetch } = setup();
    await atlas(user);
    if (label === "What’s done")
      await user.click(screen.getByRole("button", { name: "1 met" }));
    await user.click(
      screen.getByRole("button", { name: `Explain more: ${label}` }),
    );
    await waitFor(() => expect(posts(fetch)).toHaveLength(1));
    const body = JSON.parse(String(posts(fetch)[0][1]?.body));
    expect(body).toMatchObject({ goal_id: "atlas", mode: "quick_answer" });
    expect(body.question).toContain("Goal version: atlas-v1");
    expect(body.question).toContain(`Reading context (${label}`);
    if (label === "Path to completion")
      expect(body.question).toContain("Choose Atlas’s certification route");
    expect(
      fetch.mock.calls.filter(
        ([url, init]) => init?.method === "POST" && String(url) !== "/api/ask",
      ),
    ).toHaveLength(0);
  },
);

it("keeps the exact item and answer in a follow-up without borrowing an earlier draft context", async () => {
  const { user, fetch, preview } = setup();
  await atlas(user);
  await user.click(screen.getByRole("button", { name: "1 blocked" }));
  await user.click(
    screen.getByRole("button", {
      name: "Explain more: Certification route chosen",
    }),
  );
  const answer = await findAskSurface();
  const input = await within(answer).findByRole("textbox", {
    name: "Ask Fyralis",
  });
  await user.type(input, "What would resolve this?{Enter}");
  await waitFor(() => expect(posts(fetch)).toHaveLength(2));
  const body = JSON.parse(String(posts(fetch)[1][1]?.body));
  expect(body).toMatchObject({
    goal_id: "atlas",
    goal_version_id: "atlas-v1",
    message_text: "What would resolve this?",
  });
  const first = JSON.parse(String(posts(fetch)[0][1]?.body));
  expect(first.question).toContain("Certification route chosen");
  expect(first.question).toContain(
    preview.data.focuses.atlas.gap.conditions.find(
      (c) => c.label === "Certification route chosen",
    )!.summary,
  );
  expect(body.thread_id).toBe(first.thread_id);
  expect(body.parent_request_id).toBeTruthy();
  expect(body.message_context).toBeUndefined(); // Native history supplies the original item and answer.
});

it("does not take the founder back to a late explanation after returning to write", async () => {
  let release!: (value: Response) => void;
  const deferred = new Promise<Response>((resolve) => {
    release = resolve;
  });
  let submitted: [RequestInfo | URL, RequestInit?] | undefined;
  const { user, fetch, preview } = setup((url, init) => {
    if (String(url) === "/api/ask" && init?.method === "POST") {
      submitted = [url, init];
      return deferred;
    }
  });
  await atlas(user);
  await user.dblClick(
    screen.getByRole("button", { name: "Explain more: Where things stand" }),
  );
  await waitFor(() => expect(posts(fetch)).toHaveLength(1));
  await user.click(getAskReturn(/^← /));
  await user.click(
    screen.getByRole("button", {
      name: "Ask Fyralis about Launch Atlas for enterprise customers",
    }),
  );
  const input = screen.getByRole("textbox", { name: "Ask Fyralis" });
  await user.type(input, "Keep working on my staffing question.");
  await act(async () => {
    release(await preview.fetch(...submitted!));
  });
  await waitFor(() => expect(getAskSurface()).toBeVisible());
  expect(input).toHaveValue("Keep working on my staffing question.");
  expect(input).toHaveFocus();
  expect(screen.getAllByRole("textbox", { name: "Ask Fyralis" })).toHaveLength(
    1,
  );
  expect(posts(fetch)).toHaveLength(1);
});

it("recovers a lost accepted explanation through its native receipt without resubmitting", async () => {
  let saved: unknown;
  let receipt = "";
  const { user, fetch, preview } = setup((url, init) => {
    if (String(url) === "/api/ask" && init?.method === "POST") {
      return (async () => {
        saved = await (await preview.fetch(url, init)).json();
        receipt = "product-ask:" + JSON.parse(String(init.body)).request_id;
        return new Response(
          JSON.stringify({ error: "declared_lost_response" }),
          {
            status: 503,
            headers: { "Content-Type": "application/json" },
          },
        );
      })();
    }
    if (receipt && String(url) === "/api/ask/" + encodeURIComponent(receipt))
      return new Response(JSON.stringify(saved), {
        headers: { "Content-Type": "application/json" },
      });
  });
  await atlas(user);
  await user.click(
    screen.getByRole("button", { name: "Explain more: Where things stand" }),
  );
  await waitFor(() =>
    expect(document.querySelector(".conversation-answer")).not.toBeNull(),
  );
  expect(posts(fetch)).toHaveLength(1);
  const answer = await findAskSurface();
  // The accepted turn is in the native journal even when its response was lost.
  await waitFor(() =>
    expect(answer.querySelector(".conversation-answer")).not.toBeNull(),
  );
  await user.click(within(answer).getByRole("button", { name: /^← / }));
  await user.click(
    screen.getByRole("button", { name: /Return to conversation/ }),
  );
  const restored = await findAskSurface();
  expect(await within(restored).findByRole("textbox")).toBeVisible();
  await waitFor(() =>
    expect(restored.querySelector(".conversation-answer")).not.toBeNull(),
  );
  expect(posts(fetch)).toHaveLength(1);
  expect(
    fetch.mock.calls.some(([url]) =>
      String(url).startsWith("/api/ask/threads/"),
    ),
  ).toBe(true);
});

it("keeps the selected item and native references when the goal explanation is long", async () => {
  const { user, fetch, preview } = setup(undefined, (preview) => {
    preview.data.focuses.atlas.goal.desired_state =
      "Long recorded goal. ".repeat(180);
  });
  await atlas(user);
  await user.click(screen.getByRole("button", { name: "1 blocked" }));
  await user.click(
    screen.getByRole("button", {
      name: "Explain more: Certification route chosen",
    }),
  );
  await waitFor(() => expect(posts(fetch)).toHaveLength(1));
  const body = JSON.parse(String(posts(fetch)[0][1]?.body));
  expect(body.question).toContain("Goal version: atlas-v1");
  expect(body.question).toContain(
    preview.data.focuses.atlas.gap.conditions.find(
      (c) => c.label === "Certification route chosen",
    )!.summary,
  );
  expect(body.question.length).toBeLessThan(4000);
});

it("explains the visible saved choice without treating the earlier assessment as updated", async () => {
  const { user, fetch } = setup();
  await atlas(user);
  await user.click(
    screen.getByRole("button", { name: /Review decision: Choose Atlas/ }),
  );
  await user.click(
    await screen.findByRole("button", {
      name: /Wait for full certification before setting the launch date/,
    }),
  );
  await user.click(screen.getByRole("button", { name: "Confirm choice" }));
  await screen.findByRole("heading", { name: "Your decision is recorded" });
  await user.click(
    screen.getByRole("button", { name: "Explain more: Where things stand" }),
  );
  await waitFor(() => expect(posts(fetch)).toHaveLength(1));
  const body = JSON.parse(String(posts(fetch)[0][1]?.body));
  expect(body.question).toContain(
    "Recorded choice: Wait for full certification before setting the launch date.",
  );
  expect(body.question).toContain("The assessment has not yet been updated.");
});

it("keeps recovered assessment reading after the position when returning to a Goal", async () => {
  const detail = "Detailed saved explanation about certification.";
  const { user, preview } = setup(undefined, (p) => {
    p.data.focuses.atlas.gap.text = detail;
  });
  await atlas(user);
  await user.click(screen.getByText("How we know", { exact: true }));
  await user.click(screen.getByRole("button", { name: "Back to Home" }));
  await atlas(user);
  const summary = screen
    .getByRole("region", { name: "Where things stand" })
    .querySelector(".brief-answer")!;
  expect(summary).toHaveTextContent(
    preview.data.focuses.atlas.gap.brief!.position,
  );
  const reading = screen.getByText(detail);
  expect(reading).toBeVisible();
  expect(
    summary.compareDocumentPosition(reading) & Node.DOCUMENT_POSITION_FOLLOWING,
  ).toBeTruthy();
});

it("keeps explanation read-only and unavailable when native Ask admission is disabled", async () => {
  const { user, fetch } = setup((url, init, preview) => {
    if (String(url) === "/api/session")
      return (async () => {
        const session = await (await preview!.fetch(url, init)).json();
        session.operations.ask = false;
        return new Response(JSON.stringify(session), {
          headers: { "Content-Type": "application/json" },
        });
      })();
  });
  await atlas(user);
  const explain = screen.getByRole("button", {
    name: "Explain more: Where things stand",
  });
  expect(explain).toHaveAttribute("aria-disabled", "true");
  await user.click(explain);
  expect(posts(fetch)).toHaveLength(0);
  expect(screen.getByRole("main", { name: "Goal detail" })).toBeVisible();
  expect(
    screen.getByRole("button", { name: /Review decision: Choose Atlas/ }),
  ).toBeVisible();
});
