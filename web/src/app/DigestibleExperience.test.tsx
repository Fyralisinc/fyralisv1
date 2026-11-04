import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, afterEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { useUI } from "../state/ui";
import { createPreviewApi } from "../preview/api";
import { sourceReading, SourceReading } from "./SourceReading";

beforeEach(() => {
  window.history.replaceState({}, "", "/?view=company&goal=atlas");
  sessionStorage.clear();
  useUI.setState({
    section: "goals",
    selectedGoalId: "atlas",
    inspectorOpen: true,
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
  return { user: userEvent.setup(), fetch, client, preview };
}
it("keeps cited answers and follow-up in one view across two turns", async () => {
  const { user, fetch, preview } = setup();
  await user.click(
    await screen.findByRole("button", { name: /Ask about this goal/ }),
  );
  const dialog = screen.getByRole("dialog", { name: "Ask Fyralis" });
  fireEvent.change(within(dialog).getByRole("textbox"), {
    target: { value: "What prevents launch?" },
  });
  expect(
    within(dialog).queryByRole("button", { name: "Pin this goal" }),
  ).not.toBeInTheDocument();
  await user.click(
    within(dialog).getByRole("button", { name: "Send to Fyralis" }),
  );
  const result = await screen.findByRole("region", { name: "Ask result" });
  expect(
    screen.queryByRole("dialog", { name: "Ask Fyralis" }),
  ).not.toBeInTheDocument();
  fireEvent.change(
    within(result).getByRole("textbox", { name: "Ask Fyralis" }),
    { target: { value: "What should happen next?" } },
  );
  const sourceInventory = result.querySelector(
    ".answer-source-inventory summary",
  )!;
  const priorSources = sourceInventory.textContent;
  expect(sourceInventory).toHaveTextContent(/All [1-9]/);
  preview.delay(150);
  await user.click(
    within(result).getByRole("button", { name: "Send to Fyralis" }),
  );
  expect(
    within(result).getByRole("button", { name: "Working…" }),
  ).toBeDisabled();
  expect(
    result.querySelector(".answer-source-inventory summary")?.textContent,
  ).toBe(priorSources);
  await within(result).findByRole("heading", {
    name: "What should happen next?",
  });
  expect(
    within(result).getByText("What prevents launch?", {
      selector: ".ask-earlier-turn > summary",
    }),
  ).toBeVisible();
  expect(
    within(result).getAllByRole("button", { name: /team update/ }).length,
  ).toBeGreaterThan(0);
  const sent = fetch.mock.calls.filter(
    ([path, init]) => String(path) === "/api/ask" && init?.method === "POST",
  );
  const second = JSON.parse(String(sent.at(-1)?.[1]?.body));
  expect(second.message_text).toBe("What should happen next?");
  expect(second.message_context).toContain("What prevents launch?");
});
it("resumes the original Ask draft directly", async () => {
  const { user } = setup();
  await user.click(
    await screen.findByRole("button", { name: /Ask about this goal/ }),
  );
  fireEvent.change(screen.getByRole("textbox", { name: "Ask Fyralis" }), {
    target: { value: "Keep this unfinished thought" },
  });
  await user.click(screen.getByRole("button", { name: "Close Ask Fyralis" }));
  await user.click(document.querySelector<HTMLButtonElement>(".drafts-entry")!);
  const recovery = screen.getByRole("dialog", { name: "Unsent writing" });
  expect(
    within(recovery).getByRole("heading", { name: /Launch Atlas/ }),
  ).toBeVisible();
  await user.click(
    within(recovery).getByRole("button", { name: "Resume conversation" }),
  );
  expect(screen.getByRole("textbox", { name: "Ask Fyralis" })).toHaveValue(
    "Keep this unfinished thought",
  );
});
it("resumes inline Goal writing without a new Ask dialog", async () => {
  const { user } = setup();
  await user.click(
    await screen.findByRole("button", { name: "✦ Explain more" }),
  );
  fireEvent.change(
    screen.getByRole("textbox", { name: "Follow up about this goal" }),
    { target: { value: "My inline follow-up" } },
  );
  await user.click(document.querySelector<HTMLButtonElement>(".drafts-entry")!);
  await user.click(
    within(screen.getByRole("dialog", { name: "Unsent writing" })).getByRole(
      "button",
      { name: "Resume conversation" },
    ),
  );
  expect(
    screen.queryByRole("dialog", { name: "Ask Fyralis" }),
  ).not.toBeInTheDocument();
  expect(
    screen.getByRole("textbox", { name: "Follow up about this goal" }),
  ).toHaveValue("My inline follow-up");
  await waitFor(() =>
    expect(
      screen.getByRole("textbox", { name: "Follow up about this goal" }),
    ).toHaveFocus(),
  );
});
it("opens Updates as a reading destination with source return and normal navigation", async () => {
  const { user } = setup();
  await user.click(
    (await screen.findAllByRole("button", { name: "Company updates" }))[0],
  );
  const feed = await screen.findByRole("main", { name: "Company updates" });
  await waitFor(() =>
    expect(within(feed).getAllByRole("article").length).toBeGreaterThan(0),
  );
  await user.click(
    within(feed).getAllByRole("button", { name: /Read source/ })[0],
  );
  await screen.findByRole("dialog", { name: "Original source" });
  await user.click(screen.getByRole("button", { name: "Close source" }));
  expect(feed).toBeVisible();
  expect(window.location.search).toContain("panel=updates");
  await user.click(screen.getByRole("button", { name: "Company goals" }));
  expect(
    screen.queryByRole("main", { name: "Company updates" }),
  ).not.toBeInTheDocument();
  expect(window.location.search).not.toContain("panel=updates");
});
it("prioritizes actionable catalog filters and keeps custom sizing behind disclosure", async () => {
  const { user } = setup();
  await user.click(
    await screen.findByRole("button", { name: "Company goals" }),
  );
  const catalog = await screen.findByRole("main", {
    name: "Your company goals",
  });
  expect(
    within(catalog).getByRole("textbox", { name: "Search Goals" }),
  ).toBeVisible();
  expect(
    within(catalog).getByRole("button", { name: "Zoom in Goals" }),
  ).not.toBeVisible();
  expect(
    within(catalog).getByRole("button", { name: "Grouped" }),
  ).toBeVisible();
  expect(
    within(catalog).getByRole("button", { name: "Blocked" }),
  ).toBeVisible();
  expect(
    within(catalog).getByRole("button", { name: "Needs verification" }),
  ).toBeVisible();
  await user.click(within(catalog).getByText("More filters", { exact: true }));
  expect(
    within(catalog).getByRole("button", { name: "Needs your decision" }),
  ).toBeVisible();
});
it("formats source headings and code without executing source markup", () => {
  const source = {
    content:
      "Jira issue: STR-1\nJira status: Draft\n\nActual ticket title\n\nh3. Primary ask\n\nReturn {{-32601}}. <script>bad()</script>",
    kind: "ticket",
    evidence_id: "e",
    source_locator: "jira:test",
    source_item_key: "1",
    source_created_at: null,
    recorded_at: "2026-10-23",
  };
  const reading = sourceReading(source);
  expect(reading.ticket).toBe("STR-1");
  expect(reading.title).toBe("Actual ticket title");
  render(<SourceReading text={reading.body} />);
  expect(screen.getByRole("heading", { name: "Primary ask" })).toBeVisible();
  expect(screen.getByText("-32601").tagName).toBe("CODE");
  expect(screen.getByText(/<script>bad/)).toBeVisible();
  expect(source.content).toContain("Jira status: Draft");
});

it("starts a company-scoped Ask from Updates even with a Goal open underneath", async () => {
  const { user, fetch } = setup();
  await user.click(
    (await screen.findAllByRole("button", { name: "Company updates" }))[0],
  );
  await screen.findByRole("main", { name: "Company updates" });
  await user.click(
    screen.getByRole("button", { name: /⌕ Ask about your company/ }),
  );
  const dialog = screen.getByRole("dialog", { name: "Ask Fyralis" });
  expect(within(dialog).getByText(/Asking about: your company/)).toBeVisible();
  fireEvent.change(within(dialog).getByRole("textbox"), {
    target: { value: "What needs attention?" },
  });
  await user.click(
    within(dialog).getByRole("button", { name: "Send to Fyralis" }),
  );
  expect(
    await screen.findByRole("region", { name: "Ask result" }),
  ).toBeVisible();
  const sent = fetch.mock.calls.filter(
    ([path, init]) => String(path) === "/api/ask" && init?.method === "POST",
  );
  expect(JSON.parse(String(sent.at(-1)?.[1]?.body)).goal_id).toBeUndefined();
});
