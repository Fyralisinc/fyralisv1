import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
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
function setup() {
  const preview = createPreviewApi();
  preview.delay(0);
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
it("opens Ask at the workspace edge without a modal or focus trap and preserves writing on fold/reopen", async () => {
  const { user } = setup();
  const trigger = await screen.findByRole("button", {
    name: /Ask about your company/,
  });
  await user.click(trigger);
  const entry = screen.getByRole("region", { name: "Ask Fyralis" });
  expect(entry.closest("footer")).not.toBeNull();
  expect(screen.queryByRole("dialog", { name: "Ask Fyralis" })).toBeNull();
  expect(trigger).not.toHaveAttribute("aria-haspopup");
  const input = within(entry).getByRole("textbox", { name: "Ask Fyralis" });
  expect(input).toHaveFocus();
  fireEvent.change(input, {
    target: { value: "My exact thought — 東京 / مرحبا" },
  });
  const send = within(entry).getByRole("button", { name: "Send to Fyralis" });
  send.focus();
  await user.tab();
  expect(entry.contains(document.activeElement)).toBe(false);
  await user.tab({ shift: true });
  expect(send).toHaveFocus();
  fireEvent.keyDown(input, { key: "k", metaKey: true });
  expect(input).toHaveFocus();
  fireEvent.keyDown(input, { key: "Escape" });
  expect(screen.queryByRole("region", { name: "Ask Fyralis" })).toBeNull();
  expect(trigger).toHaveFocus();
  await user.click(trigger);
  expect(
    within(screen.getByRole("region", { name: "Ask Fyralis" })).getByRole(
      "textbox",
    ),
  ).toHaveValue("My exact thought — 東京 / مرحبا");
  await user.click(screen.getByRole("button", { name: "Company goals" }));
  expect(screen.queryByRole("region", { name: "Ask Fyralis" })).toBeNull();
  await user.click(
    screen.getByRole("button", { name: /Ask about your company/ }),
  );
  expect(screen.getByRole("textbox", { name: "Ask Fyralis" })).toHaveValue(
    "My exact thought — 東京 / مرحبا",
  );
});

it("folds on a direct Goal link and returns each subject's exact writing without borrowing context", async () => {
  const { user, fetch } = setup();
  await user.click(
    await screen.findByRole("button", { name: /Ask about your company/ }),
  );
  fireEvent.change(screen.getByRole("textbox", { name: "Ask Fyralis" }), {
    target: { value: "Company question — keep this exact wording." },
  });
  await user.click(
    screen.getByRole("button", {
      name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
    }),
  );
  expect(screen.queryByRole("region", { name: "Ask Fyralis" })).toBeNull();
  await screen.findByRole("region", { name: "Where things stand" });
  await user.click(screen.getByRole("button", { name: /Ask Fyralis about/ }));
  const goalEntry = screen.getByRole("region", { name: "Ask Fyralis" });
  expect(
    within(goalEntry).getByText(/Asking about: Launch Atlas/),
  ).toBeVisible();
  const goalInput = within(goalEntry).getByRole("textbox");
  expect(goalInput).toHaveValue("");
  fireEvent.change(goalInput, {
    target: { value: "Atlas question — separate writing." },
  });
  await user.click(screen.getByRole("button", { name: "Home" }));
  await user.click(
    screen.getByRole("button", { name: /Ask about your company/ }),
  );
  expect(screen.getByRole("textbox", { name: "Ask Fyralis" })).toHaveValue(
    "Company question — keep this exact wording.",
  );
  await user.click(screen.getByRole("button", { name: "Send to Fyralis" }));
  await screen.findByRole("heading", {
    name: "Company question — keep this exact wording.",
  });
  const post = fetch.mock.calls.find(
    ([url, init]) => String(url) === "/api/ask" && init?.method === "POST",
  );
  const sent = JSON.parse(String(post?.[1]?.body));
  expect(sent.goal_id).toBeUndefined();
  expect(sent.question).toBe("Company question — keep this exact wording.");
  await user.click(screen.getByRole("button", { name: "Home" }));
  await user.click(
    screen.getByRole("button", {
      name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
    }),
  );
  await user.click(screen.getByRole("button", { name: /Ask Fyralis about/ }));
  expect(screen.getByRole("textbox", { name: "Ask Fyralis" })).toHaveValue(
    "Atlas question — separate writing.",
  );
});
