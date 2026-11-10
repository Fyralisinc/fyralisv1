import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within, waitFor } from "@testing-library/react";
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
    inspectorOpen: false,
    askOpen: false,
    selectedDecisionId: undefined,
    utility: undefined,
  });
});
afterEach(() => vi.unstubAllGlobals());
function setup(
  configure?: (preview: ReturnType<typeof createPreviewApi>) => void,
) {
  const preview = createPreviewApi();
  preview.delay(0);
  configure?.(preview);
  const fetch = vi.fn(preview.fetch);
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
  return { user: userEvent.setup(), fetch, preview };
}

it("has one Goal Ask entry at the sticky bar and preserves the Goal conversation", async () => {
  const { user, fetch } = setup();
  await user.click(
    await screen.findByRole("button", {
      name: /^Open (?:goal: )?Keep Acme’s renewal on track$/,
    }),
  );
  const position = await screen.findByRole("region", {
    name: "Where things stand",
  });
  expect(
    within(position).queryByRole("button", { name: "Ask a follow-up" }),
  ).toBeNull();
  await user.click(
    screen.getByRole("button", {
      name: "Ask Fyralis about Keep Acme’s renewal on track",
    }),
  );
  const input = screen.getByRole("textbox", { name: "Ask Fyralis" });
  expect(input.closest(".ask-dock")).not.toBeNull();
  await user.type(input, "What is holding this renewal back?{Enter}");
  const turn = await screen.findByRole("main", { name: "Ask result" });
  expect(turn).toHaveTextContent("What is holding this renewal back?");
  const request = fetch.mock.calls.find(
    ([url, init]) => String(url) === "/api/ask" && init?.method === "POST",
  )!;
  expect(JSON.parse(String(request[1]?.body))).toMatchObject({
    goal_id: "acme",
    goal_version_id: "acme-v1",
    message_text: "What is holding this renewal back?",
  });
  await user.type(
    within(turn).getByRole("textbox", { name: "Ask Fyralis" }),
    "What should I do first?{Enter}",
  );
  await waitFor(() =>
    expect(
      fetch.mock.calls.filter(
        ([url, init]) => String(url) === "/api/ask" && init?.method === "POST",
      ),
    ).toHaveLength(2),
  );
  expect(
    JSON.parse(
      String(
        fetch.mock.calls.filter(
          ([url, init]) =>
            String(url) === "/api/ask" && init?.method === "POST",
        )[1][1]?.body,
      ),
    ).question,
  ).toContain("What is holding this renewal back?");
});
it("keeps the blocker and the exact personal action in one progress thread", async () => {
  const { user } = setup();
  await user.click(
    await screen.findByRole("button", {
      name: /^Open (?:goal: )?Keep Acme’s renewal on track$/,
    }),
  );
  const thread = await screen.findByRole("article", {
    name: "Executive commitment",
  });
  expect(
    within(thread).getByRole("button", { name: /Review blocker: Review Maya/ }),
  ).toBeVisible();
  expect(
    screen.queryByRole("heading", { name: "How you can help" }),
  ).toBeNull();
  const position = screen.getByRole("region", { name: "Where things stand" });
  expect(
    within(position).queryByRole("button", { name: /Review blocker/ }),
  ).toBeNull();
  await user.click(
    within(thread).getByText("Details & sources", { exact: true }),
  );
  expect(
    within(thread).getByText(
      "The customer is waiting for executive backing of the recovery commitments.",
    ),
  ).toBeVisible();
  await user.click(
    within(thread).getByRole("button", { name: /Review blocker: Review Maya/ }),
  );
  expect(
    await screen.findByRole("dialog", { name: "Review details" }),
  ).toBeVisible();
});

it("carries a selected Goal passage through the sole Ask entry without replacing the draft", async () => {
  const { user, fetch } = setup();
  await user.click(
    await screen.findByRole("button", {
      name: /^Open (?:goal: )?Keep Acme’s renewal on track$/,
    }),
  );
  await user.click(screen.getByRole("button", { name: /Ask Fyralis about/ }));
  await user.type(
    screen.getByRole("textbox", { name: "Ask Fyralis" }),
    "Help me understand this",
  );
  await user.click(screen.getByRole("button", { name: "Close Ask Fyralis" }));
  const passage = screen
    .getByRole("region", { name: "Where things stand" })
    .querySelector("[data-ask-passage]")!;
  const range = document.createRange();
  range.selectNodeContents(passage);
  Object.defineProperty(range, "getBoundingClientRect", {
    value: () => ({ left: 20, bottom: 100 }),
  });
  window.getSelection()!.removeAllRanges();
  window.getSelection()!.addRange(range);
  const selectedText = window.getSelection()!.toString().trim();
  expect(selectedText).toBe(passage.textContent!.trim());
  await user.click(screen.getByRole("button", { name: /Ask Fyralis about/ }));
  const input = screen.getByRole("textbox", { name: "Ask Fyralis" });
  expect(input).toHaveValue("Help me understand this");
  expect(screen.getByText("Selected goal passage")).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Send to Fyralis" }));
  await screen.findByRole("main", { name: "Ask result" });
  const request = fetch.mock.calls.find(
    ([url, init]) => String(url) === "/api/ask" && init?.method === "POST",
  )!;
  const body = JSON.parse(String(request[1]?.body));
  expect(body.message_text).toBe("Help me understand this");
  expect(body.question).toContain(selectedText);
  expect(body.question).toContain("not independent evidence");
});
