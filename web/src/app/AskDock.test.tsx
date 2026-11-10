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
it("keeps Ask outside navigation and puts the follow-up at the same workspace edge", async () => {
  const { user } = setup();
  const trigger = await screen.findByRole("button", {
    name: /Ask about your company/,
  });
  expect(trigger.closest("footer")).not.toBeNull();
  expect(trigger.closest("header")).toBeNull();
  await user.click(trigger);
  const entry = screen.getByRole("region", { name: "Ask Fyralis" });
  expect(entry.closest("footer")).not.toBeNull();
  fireEvent.change(within(entry).getByRole("textbox"), {
    target: { value: "What does Atlas need from me?" },
  });
  await user.click(
    within(entry).getByRole("button", { name: "Send to Fyralis" }),
  );
  const answer = await screen.findByRole("main", { name: "Ask result" });
  await within(answer).findByRole("heading", {
    name: "What does Atlas need from me?",
  });
  const followup = within(answer).getByRole("textbox", { name: "Ask Fyralis" });
  expect(followup.closest("footer")).not.toBeNull();
  expect(followup.closest(".ask-result-content")).toBeNull();
  fireEvent.keyDown(document, { key: "k", metaKey: true });
  expect(followup).toHaveFocus();
  expect(screen.getAllByRole("textbox", { name: "Ask Fyralis" })).toHaveLength(
    1,
  );
});
it("opens and folds immediately through the keyboard without losing writing", async () => {
  const { user } = setup();
  await screen.findByRole("button", { name: /Ask about your company/ });
  fireEvent.keyDown(document, { key: "k", metaKey: true });
  const entry = screen.getByRole("region", { name: "Ask Fyralis" });
  expect(entry.closest("footer")).toHaveAttribute("data-motion", "instant");
  const input = within(entry).getByRole("textbox");
  fireEvent.change(input, {
    target: { value: "Keep my exact thought — 東京" },
  });
  fireEvent.keyDown(input, { key: "Escape" });
  expect(screen.queryByRole("region", { name: "Ask Fyralis" })).toBeNull();
  fireEvent.keyDown(document, { key: "k", metaKey: true });
  expect(screen.getByRole("textbox", { name: "Ask Fyralis" })).toHaveValue(
    "Keep my exact thought — 東京",
  );
});

it("returns visible focus immediately when the Close button is activated by keyboard", async () => {
  const { user } = setup();
  const trigger = await screen.findByRole("button", {
    name: /Ask about your company/,
  });
  await user.click(trigger);
  const input = screen.getByRole("textbox", { name: "Ask Fyralis" });
  fireEvent.change(input, {
    target: { value: "Keep this thought when I close Ask." },
  });
  const close = screen.getByRole("button", { name: "Close Ask Fyralis" });
  close.focus();
  await user.keyboard("{Enter}");
  expect(trigger).toHaveFocus();
  expect(trigger.closest("footer")).toHaveAttribute("data-motion", "instant");
  await user.click(trigger);
  expect(screen.getByRole("textbox", { name: "Ask Fyralis" })).toHaveValue(
    "Keep this thought when I close Ask.",
  );
});
