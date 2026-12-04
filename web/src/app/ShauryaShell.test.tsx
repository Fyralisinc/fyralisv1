import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { createPreviewApi } from "../preview/api";
import { App } from "./App";

beforeEach(() => {
  window.history.replaceState({}, "", "/");
  window.dispatchEvent(new PopStateEvent("popstate"));
  HTMLElement.prototype.scrollIntoView = vi.fn();
});
afterEach(() => vi.unstubAllGlobals());

function openApp(workspace = true, attentionAvailable = true) {
  const preview = createPreviewApi();
  preview.delay(0);
  const fetch = vi.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
    const response = await preview.fetch(url, init);
    if (workspace && String(url).endsWith("/session")) {
      const session = await response.json();
      return Response.json({ ...session, company_name: "Shaurya Steel", operations: { ...session.operations, shaurya_workspace: true } });
    }
    if (String(url).endsWith("/work/staff-cases/workspace")) return Response.json({ workflows: [
      { kind: "collections", label: "Collections", status: "available", setup_available: false },
      { kind: "orders", label: "Dealer orders", status: "setup_required", setup_available: true },
      { kind: "management", label: "Management", status: "available", setup_available: false, management_delegation_available: false },
      { kind: "dispatch", label: "Dispatch", status: "unavailable", setup_available: false },
    ] });
    if (String(url).endsWith("/workspace/attention")) return attentionAvailable ? Response.json({ items: [
      { item_id: "one", target: { kind: "work", work_id: "native-work" }, title: "Verify the allocation", detail: null,
        due_at: null, state: "unresolved", unread: true },
    ] }) : Response.json({ error: "unavailable" }, { status: 503 });
    return response;
  });
  vi.stubGlobal("fetch", fetch);
  vi.stubGlobal("EventSource", class extends EventTarget { close() {} });
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><App /></QueryClientProvider>);
  return { fetch, user: userEvent.setup() };
}

it("opens a native Ask composer for the opted-in session without submitting a question", async () => {
  const { user, fetch } = openApp();
  expect(await screen.findByRole("heading", { name: "Ask Fyralis" })).toBeVisible();
  expect(await screen.findByRole("textbox", { name: "Ask Fyralis" })).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Workspace menu" }));
  expect(screen.getByRole("link", { name: "Ask" })).toHaveAttribute("aria-current", "page");
  expect(screen.getByText("Shaurya Steel")).toBeVisible();
  expect(await screen.findByRole("link", { name: "Site electricity" })).toBeVisible();
  expect(await screen.findByRole("link", { name: "Payment collections" })).toBeVisible();
  expect(screen.getByRole("link", { name: "Dealer orders" })).toBeVisible();
  expect(screen.getByRole("link", { name: "Needs my attention" })).toHaveAccessibleDescription("1 unread");
  await user.type(screen.getByRole("searchbox", { name: "Filter workflows" }), "order");
  expect(screen.queryByRole("link", { name: "Payment collections" })).toBeNull();
  expect(screen.getByRole("link", { name: "Dealer orders" })).toBeVisible();
  expect(screen.queryByRole("link", { name: "Dispatch & delivery" })).toBeNull();
  expect(fetch.mock.calls.some(([url, init]) => String(url).endsWith("/ask") && init?.method === "POST")).toBe(false);
});

it("keeps a signed session without the workspace option in the legacy shell", async () => {
  const { fetch } = openApp(false);
  expect(await screen.findByRole("button", { name: "Home" })).toHaveAttribute("aria-current", "page");
  expect(screen.queryByRole("link", { name: "Payment collections" })).toBeNull();
  expect(fetch.mock.calls.some(([url]) => /workspace(\/attention)?$/.test(String(url)))).toBe(false);
});

it("returns from native Goals to the Ask landing with browser Back", async () => {
  const { user } = openApp();
  await user.click(await screen.findByRole("button", { name: "Workspace menu" }));
  await user.click(await screen.findByText("Company workspace"));
  await user.click(screen.getByRole("link", { name: "Company goals" }));
  expect(window.location.search).toBe("?view=company");
  act(() => window.history.back());
  await waitFor(() => expect(window.location.search).toBe(""));
  expect(await screen.findByRole("textbox", { name: "Ask Fyralis" })).toBeVisible();
});

it("opens native history and a saved thread as separate browser entries", async () => {
  const { user, fetch } = openApp();
  const composer = await screen.findByRole("region", { name: "Ask Fyralis" });
  const input = await within(composer).findByRole("textbox", { name: "Ask Fyralis" });
  fireEvent.change(input, { target: { value: "What should I focus on first?" } });
  await user.click(within(composer).getByRole("button", { name: "Send to Fyralis" }));
  const conversation = await screen.findByRole("main", { name: "Ask Fyralis conversation" });
  expect(within(conversation).getByRole("textbox", { name: "Ask Fyralis" })).toBe(input);
  await waitFor(() => expect(new URLSearchParams(window.location.search).has("thread")).toBe(true));
  await user.click(within(conversation).getByRole("button", { name: "Conversations" }));
  expect(await screen.findByRole("heading", { name: "Conversations" })).toBeVisible();
  expect(window.location.search).toBe("?view=ask&mode=history");
  act(() => window.history.back());
  await waitFor(() => expect(new URLSearchParams(window.location.search).has("thread")).toBe(true));
  expect(await screen.findByText("What should I focus on first?", { selector: ".conversation-question" })).toBeVisible();
  expect(fetch.mock.calls.filter(([url, init]) => String(url).endsWith("/ask") && init?.method === "POST")).toHaveLength(1);
});

it("leaves the notification count absent when the authorized read fails", async () => {
  const { user } = openApp(true, false);
  expect(await screen.findByText("Your inbox could not be loaded.")).toBeVisible();
  await user.click(await screen.findByRole("button", { name: "Workspace menu" }));
  expect(screen.getByRole("link", { name: "Needs my attention" })).not.toHaveAttribute("aria-describedby");
});
