import { readFileSync } from "node:fs";
import { homedir } from "node:os";
import { resolve } from "node:path";
import {
  render,
  screen,
  within,
  waitFor,
  cleanup,
  fireEvent,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { snapshotSchema } from "./snapshot";
import { GoalLandscapePrototype } from "./prototype";
import {
  additionsKey,
  readAdditions,
  writeAdditions,
  newAdditionDraft,
  commitAddition,
  emptyAdditions,
} from "./additions";

const saved = () =>
  snapshotSchema.parse(
    JSON.parse(
      readFileSync(
        resolve(
          homedir(),
          ".local/share/fyralis/previews/goal-landscape-20261108/snapshot.json",
        ),
        "utf8",
      ),
    ),
  );
const prefix = "fyralis:goal-landscape:local-additions:v1:";
const scope = (snapshot) => ({
  tenant: snapshot.tenant_id,
  person: snapshot.person_id,
});
async function review(user, text, trigger = "Add something missing") {
  await user.click(screen.getByRole("button", { name: trigger }));
  fireEvent.change(
    screen.getByRole("textbox", { name: "What else matters for this goal?" }),
    { target: { value: text } },
  );
  await user.click(screen.getByRole("button", { name: "Review addition" }));
}
async function requirement(user, text) {
  await review(user, text);
  await user.click(screen.getByRole("button", { name: "Add requirement" }));
}
function clearOwnData() {
  for (const key of Object.keys(localStorage))
    if (key.startsWith(prefix)) localStorage.removeItem(key);
}
beforeEach(() => {
  clearOwnData();
  window.history.replaceState({}, "", "/?goal=docs");
  HTMLElement.prototype.scrollIntoView = vi.fn();
  window.scrollTo = vi.fn();
});

it("keeps a draft supporting goal, its requirement and action together through editing, removal, restore and reload", async () => {
  const snapshot = saved();
  const original = structuredClone(snapshot);
  const user = userEvent.setup();
  const view = render(<GoalLandscapePrototype snapshot={snapshot} />);
  await review(user, "Deliver mobile documentation");
  await user.click(screen.getByRole("radio", { name: "A supporting goal" }));
  await user.click(
    screen.getByRole("radio", { name: "Required", exact: true }),
  );
  await user.click(screen.getByRole("button", { name: "Create goal draft" }));
  expect(
    screen.getByRole("region", { name: "Your addition" }),
  ).toHaveTextContent("Required supporting goal · Local draft");
  await review(
    user,
    "Every page is readable on a phone.",
    "Add to this goal draft",
  );
  await user.click(screen.getByRole("button", { name: "Add requirement" }));
  await review(user, "Review the mobile layout.", "Add supporting work");
  await user.click(screen.getByRole("button", { name: "Add action" }));
  expect(
    screen.getByRole("region", { name: "Your addition" }),
  ).toHaveTextContent("Nobody assigned");
  await user.click(screen.getByRole("button", { name: "Edit addition" }));
  fireEvent.change(
    screen.getByRole("textbox", { name: "What else matters for this goal?" }),
    { target: { value: "Review the mobile layout with the docs owner." } },
  );
  await user.click(screen.getByRole("button", { name: "Review addition" }));
  await user.click(screen.getByRole("button", { name: "Save addition" }));
  await waitFor(() =>
    expect(
      screen.getByRole("heading", {
        name: "Review the mobile layout with the docs owner.",
      }),
    ).toHaveFocus(),
  );
  await user.click(screen.getByText("Earlier wording"));
  expect(screen.getByText("Review the mobile layout.")).toBeVisible();
  const before = readAdditions(scope(snapshot)).data;
  const action = before.entries.find((item) => item.kind === "action");
  await user.click(
    screen.getByRole("button", { name: "Remove from this goal" }),
  );
  await user.click(screen.getByText("Removed additions (1)"));
  await user.click(
    screen.getByRole("button", { name: /Restore Review the mobile layout/ }),
  );
  expect(screen.getByRole("heading", { name: action.text })).toBeVisible();
  expect(
    readAdditions(scope(snapshot)).data.entries.find(
      (item) => item.id === action.id,
    ).parent_item_id,
  ).toBe(action.parent_item_id);
  view.unmount();
  render(<GoalLandscapePrototype snapshot={saved()} />);
  await user.click(
    screen.getByRole("button", { name: /Deliver mobile documentation/ }),
  );
  await user.click(
    screen.getByRole("button", { name: /Every page is readable on a phone/ }),
  );
  await user.click(
    screen.getByRole("button", {
      name: /Review the mobile layout with the docs owner/,
    }),
  );
  expect(screen.getByRole("heading", { name: action.text })).toBeVisible();
  expect(snapshot).toEqual(original);
});

it("links an existing saved goal with a clear return and preserves an unavailable link as a link", async () => {
  const snapshot = saved();
  const user = userEvent.setup();
  const view = render(<GoalLandscapePrototype snapshot={snapshot} />);
  await review(user, "Use the existing ERPC outcome as supporting work.");
  await user.click(screen.getByRole("radio", { name: "A supporting goal" }));
  const target = snapshot.goals.find((item) => item.key === "erpc");
  await user.selectOptions(
    screen.getByRole("combobox", { name: "Supporting goal" }),
    target.focus.goal.goal_id,
  );
  await user.click(
    screen.getByRole("button", { name: "Link supporting goal" }),
  );
  expect(
    screen.getByRole("region", { name: "Your addition" }),
  ).toHaveTextContent("Helpful supporting goal · Proposed link");
  await user.click(
    screen.getByRole("link", { name: "Open " + target.copy.title }),
  );
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
    target.copy.title,
  );
  await user.click(
    screen.getByRole("button", { name: /Back to Make Testnet III/ }),
  );
  expect(
    screen.getByRole("heading", {
      name: "Use the existing ERPC outcome as supporting work.",
    }),
  ).toBeVisible();
  view.unmount();
  const unavailable = saved();
  unavailable.goals = unavailable.goals.filter((item) => item.key !== "erpc");
  render(<GoalLandscapePrototype snapshot={unavailable} />);
  await user.click(
    screen.getByRole("button", { name: /Use the existing ERPC outcome/ }),
  );
  expect(
    screen.getByText(/Linked goal unavailable · saved link preserved/),
  ).toBeVisible();
  expect(
    screen.queryByRole("button", { name: "Add to this goal draft" }),
  ).toBeNull();
  expect(screen.queryByText(/This goal draft has no assessment/)).toBeNull();
  expect(readAdditions(scope(snapshot)).data.entries[0].linked_goal_id).toBe(
    target.focus.goal.goal_id,
  );
});

it("retains failed-save wording and review choices, then saves once after retry without a network send", async () => {
  const snapshot = saved();
  const user = userEvent.setup();
  const network = vi.fn();
  vi.stubGlobal("fetch", network);
  const writes = vi.spyOn(Storage.prototype, "setItem");
  render(<GoalLandscapePrototype snapshot={snapshot} />);
  const wording = "Keep every qualification — 東京.\nDo not lose this line.";
  await review(user, wording);
  writes.mockImplementationOnce(() => {
    throw new DOMException("Full", "QuotaExceededError");
  });
  await user.click(screen.getByRole("button", { name: "Add requirement" }));
  expect(screen.getByRole("alert")).toHaveTextContent(
    "Your text is still here",
  );
  expect(
    screen.getByRole("region", { name: "Review addition" }),
  ).toHaveTextContent("Keep every qualification");
  expect(readAdditions(scope(snapshot)).data.entries).toHaveLength(0);
  await user.click(screen.getByRole("button", { name: "Add requirement" }));
  expect(readAdditions(scope(snapshot)).data.entries).toHaveLength(1);
  expect(readAdditions(scope(snapshot)).data.entries[0].text).toBe(wording);
  expect(writes.mock.calls.every(([key]) => key.startsWith(prefix))).toBe(true);
  expect(network).not.toHaveBeenCalled();
});

it("isolates saved additions by canonical tenant, person and goal", async () => {
  const snapshot = saved();
  const user = userEvent.setup();
  const view = render(<GoalLandscapePrototype snapshot={snapshot} />);
  await requirement(user, "Only this founder and goal should show this.");
  await user.selectOptions(
    screen.getByRole("combobox", { name: "Choose a saved goal" }),
    "erpc",
  );
  expect(
    screen.queryByRole("button", { name: /Only this founder/ }),
  ).toBeNull();
  view.unmount();
  for (const change of [
    { tenant_id: "another-canonical-tenant" },
    { person_id: "another-person" },
  ]) {
    const other = { ...saved(), ...change };
    const mounted = render(<GoalLandscapePrototype snapshot={other} />);
    expect(
      screen.queryByRole("button", { name: /Only this founder/ }),
    ).toBeNull();
    expect(readAdditions(scope(snapshot)).data.entries).toHaveLength(1);
    mounted.unmount();
  }
});

it("keeps unreadable browser data untouched and recovers without clearing the new draft", async () => {
  const snapshot = saved();
  const key = additionsKey(scope(snapshot));
  localStorage.setItem(key, "{broken-original");
  const user = userEvent.setup();
  render(<GoalLandscapePrototype snapshot={snapshot} />);
  expect(screen.getByRole("alert")).toHaveTextContent(
    "Existing browser data was left untouched",
  );
  await review(user, "Retain my new requirement during recovery.");
  await user.click(screen.getByRole("button", { name: "Add requirement" }));
  expect(localStorage.getItem(key)).toBe("{broken-original");
  localStorage.setItem(key, JSON.stringify(emptyAdditions(scope(snapshot))));
  await user.click(
    screen.getByRole("button", { name: "Retry saved additions" }),
  );
  expect(
    screen.getByRole("textbox", { name: "What else matters for this goal?" }),
  ).toHaveValue("Retain my new requirement during recovery.");
  await user.click(screen.getByRole("button", { name: "Review addition" }));
  await user.click(screen.getByRole("button", { name: "Add requirement" }));
  expect(readAdditions(scope(snapshot)).data.entries).toHaveLength(1);
});

it("qualifies old assessment attachments instead of relinking equal labels", async () => {
  const snapshot = saved();
  const user = userEvent.setup();
  const view = render(<GoalLandscapePrototype snapshot={snapshot} />);
  await review(user, "A clarification attached to the original requirement.");
  const original = snapshot.goals[0].focus.gap.conditions[0];
  await user.selectOptions(
    screen.getByRole("combobox", { name: "Supports" }),
    "native:" + original.condition_id,
  );
  await user.click(screen.getByRole("button", { name: "Add requirement" }));
  const stored = readAdditions(scope(snapshot)).data.entries[0];
  expect(stored.attachment.goal_version_id).toBe(
    snapshot.goals[0].focus.goal.version_id,
  );
  view.unmount();
  const changed = saved();
  changed.goals[0].focus.gap.assessment_id = "new-assessment";
  changed.goals[0].focus.gap.conditions[0].condition_id =
    "different-id-same-label";
  render(<GoalLandscapePrototype snapshot={changed} />);
  await user.click(
    screen.getByRole("button", { name: /A clarification attached/ }),
  );
  expect(screen.getByText(/Previous assessment item:/)).toBeVisible();
  expect(readAdditions(scope(snapshot)).data.entries[0].attachment).toEqual(
    stored.attachment,
  );
});

it("corrects a loop-producing link before saving a local draft", async () => {
  const snapshot = saved();
  const user = userEvent.setup();
  render(<GoalLandscapePrototype snapshot={snapshot} />);
  const docs = snapshot.goals[0].focus.goal.goal_id;
  const erpc = snapshot.goals.find((item) => item.key === "erpc").focus.goal
    .goal_id;
  await review(user, "A local supporting link.");
  await user.click(screen.getByRole("radio", { name: "A supporting goal" }));
  await user.selectOptions(
    screen.getByRole("combobox", { name: "Supporting goal" }),
    erpc,
  );
  await user.click(
    screen.getByRole("button", { name: "Link supporting goal" }),
  );
  await user.selectOptions(
    screen.getByRole("combobox", { name: "Choose a saved goal" }),
    "erpc",
  );
  await review(user, "A second supporting outcome.");
  await user.click(screen.getByRole("radio", { name: "A supporting goal" }));
  await user.selectOptions(
    screen.getByRole("combobox", { name: "Supporting goal" }),
    docs,
  );
  await user.click(
    screen.getByRole("button", { name: "Link supporting goal" }),
  );
  expect(screen.getByRole("alert")).toHaveTextContent("creates a loop");
  expect(readAdditions(scope(snapshot)).data.entries).toHaveLength(1);
  await user.selectOptions(
    screen.getByRole("combobox", { name: "Supporting goal" }),
    "",
  );
  await user.click(screen.getByRole("button", { name: "Create goal draft" }));
  expect(readAdditions(scope(snapshot)).data.entries).toHaveLength(2);
});

it("recovers from a competing-tab update without overwriting either addition", async () => {
  const snapshot = saved();
  const user = userEvent.setup();
  render(<GoalLandscapePrototype snapshot={snapshot} />);
  await review(user, "My pending requirement.");
  const external = readAdditions(scope(snapshot)).data;
  const draft = {
    ...newAdditionDraft(),
    text: "The other tab’s saved requirement.",
  };
  writeAdditions(
    scope(snapshot),
    commitAddition(external, draft, snapshot.goals[0].focus.goal),
  );
  await user.click(screen.getByRole("button", { name: "Add requirement" }));
  expect(screen.getByRole("alert")).toHaveTextContent("changed in another tab");
  expect(readAdditions(scope(snapshot)).data.entries[0].text).toBe(draft.text);
  await user.click(
    screen.getByRole("button", { name: "Retry saved additions" }),
  );
  expect(
    screen.getByRole("textbox", { name: "What else matters for this goal?" }),
  ).toHaveValue("My pending requirement.");
  await user.click(screen.getByRole("button", { name: "Review addition" }));
  await user.click(screen.getByRole("button", { name: "Add requirement" }));
  expect(
    readAdditions(scope(snapshot)).data.entries.map((item) => item.text),
  ).toEqual([draft.text, "My pending requirement."]);
});

it("does not resurrect an unchanged draft that another tab already committed", async () => {
  const snapshot = saved();
  const localScope = scope(snapshot);
  const existing = {
    ...newAdditionDraft(),
    text: "Shared draft before tab A finishes it.",
  };
  let document = emptyAdditions(localScope);
  document.drafts[snapshot.goals[0].focus.goal.goal_id] = existing;
  writeAdditions(localScope, document);
  const user = userEvent.setup();
  render(<GoalLandscapePrototype snapshot={snapshot} />);
  let current = readAdditions(localScope).data;
  const accepted = { ...existing, text: "Tab A’s final accepted wording." };
  writeAdditions(
    localScope,
    commitAddition(current, accepted, snapshot.goals[0].focus.goal),
  );
  await user.selectOptions(
    screen.getByRole("combobox", { name: "Choose a saved goal" }),
    "erpc",
  );
  await review(user, "Tab B’s separate requirement.");
  await user.click(
    screen.getByRole("button", { name: "Retry saved additions" }),
  );
  await user.click(screen.getByRole("button", { name: "Review addition" }));
  await user.click(screen.getByRole("button", { name: "Add requirement" }));
  current = readAdditions(localScope).data;
  expect(current.drafts[snapshot.goals[0].focus.goal.goal_id]).toBeUndefined();
  expect(current.entries.find((item) => item.id === accepted.id).text).toBe(
    accepted.text,
  );
  expect(current.entries).toHaveLength(2);
});

it("does not restore a child under an action and completes recovery after correcting the parent", async () => {
  const snapshot = saved();
  const user = userEvent.setup();
  render(<GoalLandscapePrototype snapshot={snapshot} />);
  await requirement(user, "A parent requirement.");
  const parent = readAdditions(scope(snapshot)).data.entries[0];
  await review(user, "An action under the requirement.", "Add supporting work");
  await user.click(screen.getByRole("button", { name: "Add action" }));
  const child = readAdditions(scope(snapshot)).data.entries.find(
    (item) => item.parent_item_id === parent.id,
  );
  await user.click(
    screen.getByRole("button", { name: "Remove from this goal" }),
  );
  await user.click(
    screen.getByRole("button", { name: /A parent requirement/ }),
  );
  await user.click(screen.getByRole("button", { name: "Edit addition" }));
  await user.click(screen.getByRole("button", { name: "Review addition" }));
  await user.click(screen.getByRole("radio", { name: "A next action" }));
  await user.click(screen.getByRole("button", { name: "Save addition" }));
  await user.click(screen.getByText("Removed additions (1)"));
  await user.click(
    screen.getByRole("button", { name: /Restore An action under/ }),
  );
  expect(screen.getByRole("alert")).toHaveTextContent(
    /parent.*requirement|parent.*local goal draft/,
  );
  expect(
    readAdditions(scope(snapshot)).data.entries.find(
      (item) => item.id === child.id,
    ).archived,
  ).toBe(true);
  await user.click(screen.getByRole("button", { name: "Edit addition" }));
  await user.click(screen.getByRole("button", { name: "Review addition" }));
  await user.click(screen.getByRole("radio", { name: "Required for success" }));
  await user.click(screen.getByRole("button", { name: "Save addition" }));
  await user.click(
    screen.getByRole("button", { name: /Restore An action under/ }),
  );
  expect(
    readAdditions(scope(snapshot)).data.entries.find(
      (item) => item.id === child.id,
    ),
  ).toMatchObject({
    archived: false,
    text: child.text,
    parent_item_id: parent.id,
  });
});
afterEach(() => {
  cleanup();
  clearOwnData();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

it("adds a reviewed requirement and retains it after reopening and a different assessment", async () => {
  const snapshot = saved();
  const original = structuredClone(snapshot);
  const user = userEvent.setup();
  const view = render(<GoalLandscapePrototype snapshot={snapshot} />);
  await user.click(
    screen.getByRole("button", { name: "Add something missing" }),
  );
  const input = screen.getByRole("textbox", {
    name: "What else matters for this goal?",
  });
  await user.type(input, "The docs must work on mobile.");
  await user.click(screen.getByRole("button", { name: "Review addition" }));
  expect(
    screen.getByRole("region", { name: "Review addition" }),
  ).toHaveTextContent("Required for success");
  await user.click(screen.getByRole("button", { name: "Add requirement" }));
  expect(
    screen.getByRole("heading", { name: "The docs must work on mobile." }),
  ).toBeVisible();
  expect(screen.getByText("Saved in this browser")).toBeVisible();
  expect(snapshot).toEqual(original);
  view.unmount();
  const refreshed = saved();
  refreshed.goals[0].focus.gap.assessment_id = "refreshed-assessment";
  refreshed.goals[0].focus.gap.conditions = [];
  render(<GoalLandscapePrototype snapshot={refreshed} />);
  await user.click(
    screen.getByRole("button", { name: /The docs must work on mobile/ }),
  );
  expect(
    screen.getByRole("heading", { name: "The docs must work on mobile." }),
  ).toBeVisible();
  expect(screen.getByRole("region", { name: "Your part" })).toHaveTextContent(
    "No input is requested from you",
  );
});

it("keeps native follow-up, Ask and pending addition writing across source and goal detours", async () => {
  const snapshot = saved();
  const original = structuredClone(snapshot);
  const user = userEvent.setup();
  const network = vi.fn(
    async (url) =>
      new Response(
        JSON.stringify({
          evidence_id: decodeURIComponent(url.split("/").pop()),
          content: "Original saved source.\n\nExact support remains readable.",
          kind: "document",
          source_locator: "saved",
          source_item_key: "saved",
          source_created_at: null,
          recorded_at: "2026-11-08T12:00:00Z",
        }),
        { status: 200 },
      ),
  );
  vi.stubGlobal("fetch", network);
  render(<GoalLandscapePrototype snapshot={snapshot} />);
  await user.click(screen.getByRole("button", { name: "Draft a follow-up" }));
  fireEvent.change(screen.getByRole("textbox", { name: "Follow-up message" }), {
    target: { value: "Original follow-up — 東京.\nRetain the second line." },
  });
  await user.click(screen.getByRole("button", { name: /Ask Fyralis/ }));
  fireEvent.change(screen.getByRole("textbox", { name: "Ask Fyralis" }), {
    target: { value: "Keep my original question." },
  });
  await user.click(screen.getByRole("button", { name: "Close Ask Fyralis" }));
  await user.click(
    screen.getByRole("button", { name: "Add something missing" }),
  );
  fireEvent.change(
    screen.getByRole("textbox", { name: "What else matters for this goal?" }),
    { target: { value: "My pending context — preserve this." } },
  );
  await user.click(screen.getByRole("button", { name: "Keep for later" }));
  await user.click(screen.getByRole("button", { name: "How we know" }));
  const assessment = screen.getByRole("region", { name: "How we know" });
  await user.click(within(assessment).getByText("Original goal definition"));
  expect(assessment).toHaveTextContent(
    snapshot.goals[0].focus.goal.desired_state,
  );
  const citation = assessment.querySelector(".source-open");
  const disclosure = citation.closest("details");
  if (disclosure && !disclosure.open)
    await user.click(disclosure.querySelector("summary"));
  await user.click(citation);
  await screen.findByText("Exact support remains readable.");
  await user.click(screen.getByRole("button", { name: /Back to How we know/ }));
  await user.click(
    within(assessment).getByRole("button", { name: /Back to overview/ }),
  );
  await user.selectOptions(
    screen.getByRole("combobox", { name: "Choose a saved goal" }),
    "erpc",
  );
  await user.selectOptions(
    screen.getByRole("combobox", { name: "Choose a saved goal" }),
    "docs",
  );
  await user.click(
    screen.getByRole("button", { name: "Add something missing" }),
  );
  expect(
    screen.getByRole("textbox", { name: "What else matters for this goal?" }),
  ).toHaveValue("My pending context — preserve this.");
  await user.click(screen.getByRole("button", { name: "Keep for later" }));
  expect(
    screen.getByRole("textbox", { name: "Follow-up message" }),
  ).toHaveValue("Original follow-up — 東京.\nRetain the second line.");
  await user.click(screen.getByRole("button", { name: /Ask Fyralis/ }));
  expect(screen.getByRole("textbox", { name: "Ask Fyralis" })).toHaveValue(
    "Keep my original question.",
  );
  expect(network).toHaveBeenCalledTimes(1);
  expect(network.mock.calls[0][0]).toMatch(/^\/api\/evidence\//);
  expect(snapshot).toEqual(original);
});

it("preserves supporting children when an existing-goal link is corrected back to a local draft", async () => {
  const snapshot = saved();
  const user = userEvent.setup();
  const view = render(<GoalLandscapePrototype snapshot={snapshot} />);
  await review(user, "A supporting outcome with its own requirements.");
  await user.click(screen.getByRole("radio", { name: "A supporting goal" }));
  await user.click(screen.getByRole("button", { name: "Create goal draft" }));
  await review(
    user,
    "Keep this child requirement intact.",
    "Add to this goal draft",
  );
  await user.click(screen.getByRole("button", { name: "Add requirement" }));
  await user.click(
    screen.getByRole("button", { name: /Back to A supporting outcome/ }),
  );
  await user.click(screen.getByRole("button", { name: "Edit addition" }));
  await user.click(screen.getByRole("button", { name: "Review addition" }));
  const target = snapshot.goals.find((item) => item.key === "erpc");
  await user.selectOptions(
    screen.getByRole("combobox", { name: "Supporting goal" }),
    target.focus.goal.goal_id,
  );
  await user.click(screen.getByRole("button", { name: "Save addition" }));
  expect(screen.getByRole("alert")).toHaveTextContent(
    "Move or remove supporting additions",
  );
  await user.selectOptions(
    screen.getByRole("combobox", { name: "Supporting goal" }),
    "",
  );
  await user.click(screen.getByRole("button", { name: "Save addition" }));
  expect(
    screen.getByRole("button", { name: /Keep this child requirement/ }),
  ).toBeVisible();
  view.unmount();
  const doc = readAdditions(scope(snapshot)).data;
  const parent = doc.entries.find((item) => item.kind === "goal");
  parent.linked_goal_id = target.focus.goal.goal_id;
  localStorage.setItem(additionsKey(scope(snapshot)), JSON.stringify(doc));
  render(<GoalLandscapePrototype snapshot={snapshot} />);
  await user.click(
    screen.getByRole("button", { name: /A supporting outcome with/ }),
  );
  expect(
    screen.getByRole("heading", { name: "Your supporting additions" }),
  ).toBeVisible();
  expect(
    screen.getByRole("button", { name: /Keep this child requirement/ }),
  ).toBeVisible();
  expect(
    screen.queryByRole("button", { name: "Add to this goal draft" }),
  ).toBeNull();
  await user.click(screen.getByRole("button", { name: "Edit addition" }));
  await user.click(screen.getByRole("button", { name: "Review addition" }));
  await user.selectOptions(
    screen.getByRole("combobox", { name: "Supporting goal" }),
    "",
  );
  await user.click(screen.getByRole("button", { name: "Save addition" }));
  expect(
    readAdditions(scope(snapshot)).data.entries.find(
      (item) => item.id === parent.id,
    ).linked_goal_id,
  ).toBeNull();
  expect(
    readAdditions(scope(snapshot)).data.entries.find(
      (item) => item.parent_item_id === parent.id,
    ).text,
  ).toBe("Keep this child requirement intact.");
});
