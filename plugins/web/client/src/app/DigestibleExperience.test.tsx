import { getAskReturn } from "../test/askSurface";
import { findAskSurface, getAskSurface } from "../test/askSurface";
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
    await screen.findByRole("button", { name: /Ask Fyralis about/ }),
  );
  const dialog = getAskSurface();
  fireEvent.change(within(dialog).getByRole("textbox"), {
    target: { value: "What prevents launch?" },
  });
  expect(
    within(dialog).queryByRole("button", { name: "Pin this goal" }),
  ).not.toBeInTheDocument();
  await user.click(
    within(dialog).getByRole("button", { name: "Send to Fyralis" }),
  );
  const result = await findAskSurface();
  expect(result.tagName).toBe("MAIN");
  expect(
    within(result).getByText("What prevents launch?", {
      selector: ".conversation-question",
    }),
  ).toBeVisible();
  expect(screen.getAllByRole("textbox", { name: "Ask Fyralis" })).toHaveLength(
    1,
  );
  fireEvent.change(
    within(result).getByRole("textbox", { name: "Ask Fyralis" }),
    { target: { value: "What should happen next?" } },
  );
  const sourceInventory = result.querySelector(
    ".answer-source-inventory summary",
  )!;
  const priorSources = sourceInventory.textContent;
  expect(sourceInventory).toHaveTextContent(/How we know · [1-9]/);
  preview.delay(150);
  await user.click(
    within(result).getByRole("button", { name: "Send to Fyralis" }),
  );
  expect(
    within(result).getByRole("button", { name: "Send to Fyralis" }),
  ).toBeDisabled();
  expect(
    result.querySelector(".answer-source-inventory summary")?.textContent,
  ).toBe(priorSources);
  await within(result).findByText("What should happen next?", {
    selector: ".conversation-question",
  });
  const earlier = within(result).getByText("What prevents launch?", {
    selector: ".conversation-question",
  });
  expect(earlier).toBeVisible();
  await user.click(
    within(earlier.closest("article")!).getByText(/How we know/),
  );
  expect(
    within(earlier.closest("article")!).getByText(/team update/),
  ).toBeVisible();
  expect(
    within(earlier.closest("article")!).getByRole("button", {
      name: "Read original source ↗",
    }),
  ).toBeVisible();
  expect(
    within(result).getAllByRole("button", { name: "Read original source ↗" })
      .length,
  ).toBeGreaterThan(0);
  const sent = fetch.mock.calls.filter(
    ([path, init]) => String(path) === "/api/ask" && init?.method === "POST",
  );
  const second = JSON.parse(String(sent.at(-1)?.[1]?.body));
  expect(second.message_text).toBe("What should happen next?");
  expect(second.thread_id).toBe(JSON.parse(String(sent[0][1]?.body)).thread_id);
  expect(second.parent_request_id).toBeTruthy();
});
it("keeps the inline conversation and next thought visible when a reply finishes", async () => {
  const { user, fetch, preview } = setup();
  await user.click(
    await screen.findByRole("button", { name: /Ask Fyralis about/ }),
  );
  fireEvent.change(screen.getByRole("textbox", { name: "Ask Fyralis" }), {
    target: { value: "What prevents launch?" },
  });
  await user.click(screen.getByRole("button", { name: "Send to Fyralis" }));
  const result = await findAskSurface();
  await within(result).findByText("What prevents launch?", {
    selector: ".conversation-question",
  });
  const input = within(result).getByRole("textbox", { name: "Ask Fyralis" });
  fireEvent.change(input, { target: { value: "What should happen next?" } });
  let releaseReply!: () => void;
  const pendingReply = new Promise<void>((resolve) => {
    releaseReply = resolve;
  });
  fetch.mockImplementation(async (input, init) => {
    if (String(input) === "/api/ask" && init?.method === "POST")
      await pendingReply;
    return preview.fetch(input, init);
  });
  await user.click(
    within(result).getByRole("button", { name: "Send to Fyralis" }),
  );
  await user.click(input);
  fireEvent.change(input, {
    target: { value: "Keep this next thought while I read." },
  });
  expect(
    within(result).getByRole("button", { name: "Send to Fyralis" }),
  ).toBeDisabled();
  releaseReply();
  await waitFor(() =>
    expect(
      within(result).getByRole("button", { name: "Send to Fyralis" }),
    ).not.toBeDisabled(),
  );
  await within(result).findByText("What should happen next?", {
    selector: ".conversation-question",
  });
  expect(result).toBeVisible();
  expect(input).toBeVisible();
  expect(input).toHaveValue("Keep this next thought while I read.");
  expect(input).toHaveFocus();
  expect(
    fetch.mock.calls.filter(
      ([path, init]) => String(path) === "/api/ask" && init?.method === "POST",
    ),
  ).toHaveLength(2);
});

it("resumes the original Ask draft directly", async () => {
  const { user } = setup();
  await user.click(
    await screen.findByRole("button", { name: /Ask Fyralis about/ }),
  );
  fireEvent.change(screen.getByRole("textbox", { name: "Ask Fyralis" }), {
    target: { value: "Keep this unfinished thought" },
  });
  await user.click(getAskReturn(/^← /));
  await user.click(screen.getByRole("button", { name: /Ask Fyralis about/ }));
  expect(screen.getByRole("textbox", { name: "Ask Fyralis" })).toHaveValue(
    "Keep this unfinished thought",
  );
});
it("resumes Goal writing in the single dock without a new Ask dialog", async () => {
  const { user } = setup();
  await user.click(
    await screen.findByRole("button", { name: /Ask Fyralis about/ }),
  );
  fireEvent.change(screen.getByRole("textbox", { name: "Ask Fyralis" }), {
    target: { value: "My inline follow-up" },
  });
  await user.click(getAskReturn(/^← /));
  await user.click(screen.getByRole("button", { name: /Ask Fyralis about/ }));
  expect(screen.getAllByRole("textbox", { name: "Ask Fyralis" })).toHaveLength(
    1,
  );
  expect(screen.getByRole("textbox", { name: "Ask Fyralis" })).toHaveValue(
    "My inline follow-up",
  );
  await waitFor(() =>
    expect(screen.getByRole("textbox", { name: "Ask Fyralis" })).toHaveFocus(),
  );
  await user.clear(screen.getByRole("textbox", { name: "Ask Fyralis" }));
  await user.click(getAskReturn(/^← /));
  await waitFor(() =>
    expect(
      screen.getByRole("button", { name: /Ask Fyralis about/ }),
    ).toHaveFocus(),
  );
});
it("opens Updates as a reading destination with source return and normal navigation", async () => {
  const { user } = setup();
  await user.click(
    await screen.findByRole("button", { name: "Company updates" }),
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
  await user.click(screen.getByRole("button", { name: "Company" }));
  expect(
    screen.queryByRole("main", { name: "Company updates" }),
  ).not.toBeInTheDocument();
  expect(window.location.search).not.toContain("panel=updates");
});
it("starts with finding goals and recorded grouping while keeping specialist filters in the view selector", async () => {
  const { user } = setup();
  await user.click(await screen.findByRole("button", { name: "Company" }));
  const catalog = await screen.findByRole("main", {
    name: "Your company goals",
  });
  expect(
    within(catalog).getByRole("textbox", { name: "Search Goals" }),
  ).toBeVisible();
  expect(
    within(catalog).queryByRole("button", { name: "Zoom in Goals" }),
  ).not.toBeInTheDocument();
  const filter = within(catalog).getByRole("combobox", {
    name: "Filter company goals",
  });
  expect(filter).toBeVisible();
  for (const name of ["All goals", "Pinned", "Grouped", "Needs your decision"])
    expect(within(filter).getByRole("option", { name })).toBeInTheDocument();
  expect(
    within(filter).getAllByRole("option", { name: "Grouped" }),
  ).toHaveLength(1);
  for (const name of [/^Blocked/, /^Needs verification/])
    expect(within(filter).getByRole("option", { name })).toBeInTheDocument();
  await user.selectOptions(filter, "grouped");
  expect(filter).toHaveValue("grouped");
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
    await screen.findByRole("button", { name: "Company updates" }),
  );
  await screen.findByRole("main", { name: "Company updates" });
  await user.click(
    screen.getByRole("button", { name: /Ask about your company/ }),
  );
  const dialog = getAskSurface();
  expect(within(dialog).getByText("About your company")).toBeVisible();
  fireEvent.change(within(dialog).getByRole("textbox"), {
    target: { value: "What needs attention?" },
  });
  await user.click(
    within(dialog).getByRole("button", { name: "Send to Fyralis" }),
  );
  expect(await findAskSurface()).toBeVisible();
  const sent = fetch.mock.calls.filter(
    ([path, init]) => String(path) === "/api/ask" && init?.method === "POST",
  );
  expect(JSON.parse(String(sent.at(-1)?.[1]?.body)).goal_id).toBeUndefined();
});
