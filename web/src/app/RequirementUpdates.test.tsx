import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  fireEvent,
  render,
  screen,
  within,
  waitFor,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { createPreviewApi } from "../preview/api";
import { founder } from "../preview/scenario";
import { GoalBrief } from "./GoalBrief";
import { GoalDraftProvider } from "./GoalDrafts";
afterEach(() => vi.unstubAllGlobals());
function setup() {
  const preview = createPreviewApi();
  preview.delay(0);
  const fetch = vi.fn(preview.fetch);
  vi.stubGlobal("fetch", fetch);
  const focus = structuredClone(preview.data.focuses.atlas);
  focus.gap.freshness = "stale";
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  const handlers = {
    personId: founder,
    loading: false,
    failed: false,
    waiting: [],
    canUpdate: true,
    onOpenEvidence: vi.fn(),
    onOpenDecision: vi.fn(),
    onRetry: vi.fn(),
  };
  const node = (data = focus) => (
    <GoalBrief {...handlers} goal={data.goal} focus={data} />
  );
  const wrapper = ({ children }: { children: React.ReactNode }) => (
    <QueryClientProvider client={client}>
      <GoalDraftProvider>{children}</GoalDraftProvider>
    </QueryClientProvider>
  );
  const view = render(node(), { wrapper });
  return { preview, focus, fetch, view, node, user: userEvent.setup() };
}
it("removes uncertainty statuses and lets the founder update a requirement directly", async () => {
  const { user, fetch, focus } = setup();
  expect(screen.queryByText(/unconfirmed/i)).toBeNull();
  const map = screen.getByRole("group", { name: "Goal completion map" });
  const unknown = focus.gap.conditions.find((c) => c.status === "unknown")!;
  await user.click(within(map).getByRole("button", { name: unknown.label }));
  await user.click(
    screen.getByRole("button", {
      name: "Update or correct this requirement",
    }),
  );
  const text =
    "  The certificate is ready — 東京.\nKeep the remaining rollout separate.  ";
  fireEvent.change(
    screen.getByRole("textbox", { name: "Your update or correction" }),
    { target: { value: text } },
  );
  expect(screen.queryByRole("radio")).toBeNull();
  await user.click(screen.getByRole("button", { name: "Save update" }));
  expect(await screen.findByText("Update saved")).toBeVisible();
  await waitFor(() =>
    expect(
      screen.getByRole("button", { name: "Edit your update" }),
    ).toHaveFocus(),
  );
  const sent = fetch.mock.calls.find(
    ([path, init]) =>
      String(path) === "/api/ask/feedback" && init?.method === "POST",
  )!;
  const body = JSON.parse(String(sent[1]?.body));
  expect(body.text).toBe(text);
  expect(body.kind).toBe("update");
  expect(body.goal_id).toBe(focus.goal.goal_id);
  expect(body.goal_version_id).toBe(focus.goal.version_id);
  expect(body.context).toContain(unknown.condition_id);
  expect(
    screen.getByText(/Goal progress hasn’t been reassessed/),
  ).toBeVisible();
  expect(fetch.mock.calls.some(([path]) => String(path) === "/api/ask")).toBe(
    false,
  );
});
it("preserves the exact draft across close, selection, failure and an explicit corrected retry", async () => {
  const { user, fetch, focus } = setup();
  const base = fetch.getMockImplementation()!;
  let fail = true;
  fetch.mockImplementation((path, init) =>
    String(path) === "/api/ask/feedback" && fail
      ? ((fail = false), Promise.resolve(new Response("{}", { status: 503 })))
      : base(path, init),
  );
  await user.click(
    screen.getByRole("button", {
      name: "Update or correct this requirement",
    }),
  );
  fireEvent.change(
    screen.getByRole("textbox", { name: "Your update or correction" }),
    { target: { value: "Keep this thought — 東京" } },
  );
  await user.click(screen.getByRole("button", { name: "Close update" }));
  const map = screen.getByRole("group", { name: "Goal completion map" });
  const selected = map.querySelector('[aria-pressed="true"]')!;
  const label = selected.querySelector("strong")!.textContent!;
  const other = focus.gap.conditions.find((c) => c.label !== label)!;
  await user.click(
    within(map).getByRole("button", { name: new RegExp(other.label) }),
  );
  await user.click(
    within(map).getByRole("button", { name: new RegExp(label) }),
  );
  await user.click(
    screen.getByRole("button", {
      name: "Update or correct this requirement",
    }),
  );
  expect(
    screen.getByRole("textbox", { name: "Your update or correction" }),
  ).toHaveValue("Keep this thought — 東京");
  await user.click(screen.getByRole("button", { name: "Save update" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "couldn’t be saved",
  );
  expect(
    screen.getByRole("textbox", { name: "Your update or correction" }),
  ).toHaveValue("Keep this thought — 東京");
  fireEvent.change(
    screen.getByRole("textbox", { name: "Your update or correction" }),
    { target: { value: "Corrected update — 東京" } },
  );
  await user.click(screen.getByRole("button", { name: "Save update" }));
  expect(await screen.findByText("Update saved")).toBeVisible();
});
it("reviews the latest Goal version and explicitly corrects the save without losing the draft", async () => {
  const { user, fetch, focus, preview, view, node } = setup();
  await user.click(
    screen.getByRole("button", { name: "Update or correct this requirement" }),
  );
  fireEvent.change(
    screen.getByRole("textbox", { name: "Your update or correction" }),
    { target: { value: "The same exact correction — 東京" } },
  );
  const latest = structuredClone(focus);
  latest.goal.version_id = "atlas-updated-version";
  latest.gap.goal_version_id = latest.goal.version_id;
  preview.data.focuses.atlas.goal.version_id = latest.goal.version_id;
  await user.click(screen.getByRole("button", { name: "Save update" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("goal changed");
  view.rerender(node(latest));
  await user.click(screen.getByRole("button", { name: "Use latest version" }));
  expect(
    screen.getByRole("textbox", { name: "Your update or correction" }),
  ).toHaveValue("The same exact correction — 東京");
  await user.click(screen.getByRole("button", { name: "Save update" }));
  expect(await screen.findByText("Update saved")).toBeVisible();
  const posts = fetch.mock.calls
    .filter(
      ([path, init]) =>
        String(path) === "/api/ask/feedback" && init?.method === "POST",
    )
    .map(([, init]) => JSON.parse(String(init?.body)));
  expect(posts).toHaveLength(2);
  expect(posts[0].goal_version_id).toBe(focus.goal.version_id);
  expect(posts[1].goal_version_id).toBe(latest.goal.version_id);
  expect(posts[1].text).toBe(posts[0].text);
  expect(posts[1].command_id).not.toBe(posts[0].command_id);
});
it("keeps writing and allows an explicit retry when a successful HTTP response has no save receipt", async () => {
  const { user, fetch } = setup();
  const base = fetch.getMockImplementation()!;
  let bad = true;
  fetch.mockImplementation((path, init) =>
    String(path) === "/api/ask/feedback" && bad
      ? ((bad = false), Promise.resolve(new Response("{}", { status: 200 })))
      : base(path, init),
  );
  await user.click(
    screen.getByRole("button", { name: "Update or correct this requirement" }),
  );
  fireEvent.change(
    screen.getByRole("textbox", { name: "Your update or correction" }),
    { target: { value: "Keep the exact report — 東京" } },
  );
  await user.click(screen.getByRole("button", { name: "Save update" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "couldn’t be saved",
  );
  expect(screen.queryByText("Update saved")).toBeNull();
  expect(
    screen.getByRole("textbox", { name: "Your update or correction" }),
  ).toHaveValue("Keep the exact report — 東京");
  await user.click(screen.getByRole("button", { name: "Save update" }));
  expect(await screen.findByText("Update saved")).toBeVisible();
});
it("keeps the correction reachable when the latest Goal has no assessed requirements", async () => {
  const { user, focus, preview, view, node, fetch } = setup();
  await user.click(
    screen.getByRole("button", { name: "Update or correct this requirement" }),
  );
  const text = "Keep the exact correction after revision — 東京";
  fireEvent.change(
    screen.getByRole("textbox", { name: "Your update or correction" }),
    { target: { value: text } },
  );
  const latest = structuredClone(focus);
  latest.goal.version_id = "atlas-unassessed-version";
  latest.gap.goal_version_id = latest.goal.version_id;
  latest.gap.conditions = [];
  latest.gap.freshness = "unavailable";
  latest.gap.assessment_id = null;
  preview.data.focuses.atlas.goal.version_id = latest.goal.version_id;
  await user.click(screen.getByRole("button", { name: "Save update" }));
  await screen.findByRole("alert");
  view.rerender(node(latest));
  expect(
    await screen.findByRole("textbox", { name: "Your update or correction" }),
  ).toHaveValue(text);
  await user.click(screen.getByRole("button", { name: "Use latest version" }));
  await user.click(screen.getByRole("button", { name: "Save update" }));
  expect(await screen.findByText("Update saved")).toBeVisible();
  const posts = fetch.mock.calls
    .filter(
      ([path, init]) =>
        String(path) === "/api/ask/feedback" && init?.method === "POST",
    )
    .map(([, init]) => JSON.parse(String(init?.body)));
  expect(posts).toHaveLength(2);
  expect(posts[1].text).toBe(text);
  expect(posts[1].goal_version_id).toBe(latest.goal.version_id);
  expect(JSON.parse(posts[1].context)).not.toHaveProperty("condition_id");
});
it("retains pending custody and the eventual receipt while the requirement unmounts and reopens", async () => {
  const { user, fetch, view, node } = setup();
  const base = fetch.getMockImplementation()!;
  let deliver: (() => void) | undefined;
  fetch.mockImplementation(async (path, init) => {
    const response = await base(path, init);
    if (String(path) === "/api/ask/feedback")
      return new Promise<Response>((resolve) => {
        deliver = () => resolve(response);
      });
    return response;
  });
  await user.click(
    screen.getByRole("button", { name: "Update or correct this requirement" }),
  );
  fireEvent.change(
    screen.getByRole("textbox", { name: "Your update or correction" }),
    { target: { value: "Keep this exact pending update — 東京" } },
  );
  await user.click(screen.getByRole("button", { name: "Save update" }));
  await screen.findByRole("button", { name: "Saving…" });
  view.rerender(<p>Another part of the workspace</p>);
  view.rerender(node());
  expect(
    await screen.findByRole("textbox", { name: "Your update or correction" }),
  ).toHaveValue("Keep this exact pending update — 東京");
  expect(screen.getByRole("button", { name: "Saving…" })).toBeDisabled();
  await import("@testing-library/react").then(({ act }) =>
    act(async () => deliver!()),
  );
  expect(await screen.findByText("Update saved")).toBeVisible();
  expect(
    fetch.mock.calls.filter(
      ([path, init]) =>
        String(path) === "/api/ask/feedback" && init?.method === "POST",
    ),
  ).toHaveLength(1);
});
