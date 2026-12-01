import { findAskSurface } from "../test/askSurface";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  fireEvent,
  render,
  screen,
  within,
  waitFor,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, afterEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { createPreviewApi } from "../preview/api";
import { useUI } from "../state/ui";
import { savedAskRequest } from "../api/client";
const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
beforeEach(() => {
  window.history.replaceState({}, "", "/");
  sessionStorage.clear();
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
it("UX07 retries the same saved receipt without permission to create a new Ask", async () => {
  const id = "product-ask:audit-read-only-recovery";
  const path = `/api/ask/${encodeURIComponent(id)}`;
  window.history.replaceState({}, "", `/?ask=${encodeURIComponent(id)}`);
  const preview = createPreviewApi();
  preview.delay(0);
  let reads = 0;
  const work = {
    request: {
      command_id: "audit-saved-work",
      outcome: "Read a saved audit receipt",
    },
    status: "waiting",
    version: 1,
    wait: {
      key: "reviewer",
      reason: "external_event",
      question: "Waiting for the reviewer",
    },
    pending: null,
    messages: [],
    results: [],
  };
  const fetch = vi.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
    if (String(url) === path) {
      reads++;
      return reads === 1
        ? json({ error: "audit_transient_saved_read_failure" }, 503)
        : json({
            status: "completed",
            conversation_id: id,
            mode: "quick_answer",
            query: "Read a saved audit receipt",
            goal_id: null,
            answer: "Saved answer remains readable without new Ask permission.",
            message_receipt: { work },
          });
    }
    if (String(url) === "/api/work/audit-saved-work") return json({ work });
    const response = await preview.fetch(url, init);
    if (String(url) !== "/api/session") return response;
    const session = await response.json();
    return json({
      ...session,
      operations: { ...session.operations, ask: false },
    });
  });
  vi.stubGlobal("fetch", fetch);
  const mount = () =>
    render(
      <QueryClientProvider
        client={
          new QueryClient({
            defaultOptions: {
              queries: { retry: false },
              mutations: { retry: false },
            },
          })
        }
      >
        <App />
      </QueryClientProvider>,
    );
  mount();
  await screen.findByRole("alert", { name: "Saved work unavailable" });
  const retry = screen.getByRole("button", { name: "Retry saved work" });
  expect(retry).toBeEnabled();
  expect(reads).toBe(1);
  await userEvent.setup().click(retry);
  await waitFor(() => expect(reads).toBe(2));
  expect(savedAskRequest()).toBe(id);
  await screen.findByRole("complementary", { name: "Your saved answer" });
  fireEvent.click(screen.getByRole("button", { name: /Return to answer/ }));
  expect(
    await screen.findByText(
      "Saved answer remains readable without new Ask permission.",
    ),
  ).toBeVisible();
  expect(reads).toBe(2);
  expect(
    fetch.mock.calls.filter(([, init]) => init?.method === "POST"),
  ).toHaveLength(0);
});
it("UX22 returns visibly to the same answer after a Home and Updates detour", async () => {
  const preview = createPreviewApi();
  preview.delay(0);
  const fetch = vi.fn(preview.fetch);
  vi.stubGlobal("fetch", fetch);
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  const user = userEvent.setup();
  render(
    <QueryClientProvider client={client}>
      <App />
    </QueryClientProvider>,
  );
  await user.click(
    (
      await screen.findAllByRole("button", { name: /Ask about your company/ })
    )[0],
  );
  fireEvent.change(screen.getByRole("textbox", { name: "Ask Fyralis" }), {
    target: { value: "What prevents Atlas launch?" },
  });
  await user.click(screen.getByRole("button", { name: "Send to Fyralis" }));
  const answer = await findAskSurface();
  expect(
    await within(answer).findByText("What prevents Atlas launch?", {
      selector: ".conversation-question",
    }),
  ).toBeVisible();
  await user.click(
    screen.getAllByRole("button", { name: "Company updates" })[0],
  );
  expect(
    await screen.findByRole("main", { name: "Company updates" }),
  ).toBeVisible();
  await user.click(
    screen.getByRole("button", { name: "Close notifications workspace" }),
  );
  await user.click(
    screen.getByRole("button", { name: /Return to conversation/ }),
  );
  expect(await findAskSurface()).toBeVisible();
  // A real Home navigation establishes the saved-answer exploration state.
  await user.click(screen.getByRole("button", { name: "Home" }));
  expect(
    await screen.findByRole("button", { name: /Return to conversation/ }),
  ).toBeVisible();
  await user.click(
    screen.getAllByRole("button", { name: "Company updates" })[0],
  );
  const updates = await screen.findByRole("main", { name: "Company updates" });
  expect(updates).toBeVisible();
  await user.click(
    screen.getByRole("button", { name: /Return to conversation/ }),
  );
  expect(
    screen.queryByRole("button", { name: /Return to conversation/ }),
  ).toBeNull();
  expect(updates).not.toBeVisible();
  expect(new URLSearchParams(window.location.search).get("panel")).toBeNull();
  expect(useUI.getState().utility).toBeUndefined();
  expect(screen.queryByRole("main", { name: "Company updates" })).toBeNull();
  expect(await findAskSurface()).toBeVisible();
  expect(
    fetch.mock.calls.filter(
      ([path, init]) => String(path) === "/api/ask" && init?.method === "POST",
    ),
  ).toHaveLength(1);
}, 10000);

it.each(["work", "requests"])(
  "UX06 explains unavailable %s deep links and returns Home",
  async (section) => {
    window.history.replaceState({}, "", `/?view=${section}`);
    useUI.setState({ section: section as "work" | "requests" });
    const preview = createPreviewApi();
    preview.delay(0);
    vi.stubGlobal(
      "fetch",
      async (url: RequestInfo | URL, init?: RequestInit) => {
        const response = await preview.fetch(url, init);
        if (String(url) !== "/api/session") return response;
        const data = await response.json();
        return json({
          ...data,
          operations: {
            ...data.operations,
            work: false,
            capability_requests: false,
          },
        });
      },
    );
    render(
      <QueryClientProvider
        client={
          new QueryClient({ defaultOptions: { queries: { retry: false } } })
        }
      >
        <App />
      </QueryClientProvider>,
    );
    const main = await screen.findByRole("main", {
      name: "Feature unavailable",
    });
    expect(main).toHaveTextContent("isn’t available in this workspace");
    await userEvent
      .setup()
      .click(within(main).getByRole("button", { name: "Go to Home" }));
    expect(
      await screen.findByRole("main", { name: "Your relevant goals" }),
    ).toBeVisible();
    expect(useUI.getState().section).toBe("home");
  },
);

it("keeps exact Ask writing readable when the viewport changes its wrapped height", async () => {
  const preview = createPreviewApi();
  preview.delay(0);
  vi.stubGlobal("fetch", preview.fetch);
  render(
    <QueryClientProvider
      client={
        new QueryClient({ defaultOptions: { queries: { retry: false } } })
      }
    >
      <App />
    </QueryClientProvider>,
  );
  await userEvent
    .setup()
    .click(
      (
        await screen.findAllByRole("button", { name: /Ask about your company/ })
      )[0],
    );
  const input = screen.getByRole("textbox", { name: "Ask Fyralis" });
  let wrappedHeight = 44;
  Object.defineProperty(input, "scrollHeight", {
    configurable: true,
    get: () => wrappedHeight,
  });
  fireEvent.change(input, {
    target: { value: "Keep this exact company question while its lines wrap." },
  });
  expect(input).toHaveStyle({ height: "44px" });
  wrappedHeight = 96;
  fireEvent(window, new Event("resize"));
  expect(input).toHaveStyle({ height: "96px" });
  expect(input).toHaveValue(
    "Keep this exact company question while its lines wrap.",
  );
  wrappedHeight = 44;
  fireEvent(window, new Event("resize"));
  expect(input).toHaveStyle({ height: "44px" });
});
