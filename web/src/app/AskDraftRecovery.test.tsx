import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { api, ApiError, type AskThreadView } from "../api/client";
import { renderProduct } from "../test/render";
import { AskConversation } from "./AskConversation";
import { GoalDraftProvider } from "./GoalDrafts";

afterEach(() => vi.restoreAllMocks());

it("resumes the revision saved while the Goal composer was closing and protects a later edit from another tab", async () => {
  const id = "thread-private-writing";
  const initial = "Check the receiving record — 東京.";
  const replacement = "What do the records say about invoice B-042?";
  const view: AskThreadView = {
    thread_id: id,
    goal_id: "goal-manufacturing",
    title: "",
    updated_at: "",
    draft_revision: 0,
    draft: "",
    messages: [],
  };
  let finish!: () => void;
  const saving = new Promise<void>((resolve) => {
    finish = resolve;
  });
  vi.spyOn(api, "askDraft").mockImplementation(async () => ({ ...view }));
  const save = vi
    .spyOn(api, "saveAskDraft")
    .mockImplementation(async (_id, _goal, text, revision) => {
      if (text === initial) await saving;
      if (revision !== view.draft_revision)
        throw new ApiError(409, "draft_changed");
      view.draft = text;
      return { draft_revision: ++view.draft_revision };
    });
  const renderEntry = (key?: string) => (
    <GoalDraftProvider>
      {key && (
        <AskConversation
          key={key}
          entry={{
            key,
            title: "Manufacturing",
            goalId: view.goal_id!,
            threadId: id,
            composeOnly: true,
            localThread: true,
            recoveredDraft: key === "reopened" ? { text: initial } : undefined,
          }}
          onClose={() => {}}
          onOpenEvidence={() => {}}
          onRefresh={() => {}}
          onOpenGoal={() => {}}
          goalTitle={() => "Manufacturing"}
        />
      )}
    </GoalDraftProvider>
  );
  const page = renderProduct(renderEntry("first"));
  fireEvent.change(
    await screen.findByRole("textbox", { name: "Ask Fyralis" }),
    { target: { value: initial } },
  );
  page.rerender(renderEntry());
  expect(save).toHaveBeenCalledTimes(1);
  page.rerender(renderEntry("reopened"));
  await act(async () => finish());
  const field = await screen.findByRole("textbox", { name: "Ask Fyralis" });
  expect(field).toHaveValue(initial);
  fireEvent.change(field, { target: { value: replacement } });
  await waitFor(() => expect(save).toHaveBeenCalledTimes(2));
  expect(
    save.mock.calls.map(([, , text, revision]) => [text, revision]),
  ).toEqual([
    [initial, 0],
    [replacement, 1],
  ]);
  expect(view.draft).toBe(replacement);
  expect(screen.queryByLabelText("Review saved writing")).toBeNull();

  view.draft = "Independent colleague's writing in another tab.";
  view.draft_revision++;
  fireEvent.change(field, {
    target: { value: "My intentionally distinct edit." },
  });
  const review = await screen.findByRole("region", {
    name: "Review saved writing",
  });
  expect(review).toHaveTextContent(view.draft);
  expect(field).toHaveValue("My intentionally distinct edit.");
  expect(view.draft_revision).toBe(3);
  fireEvent.click(
    screen.getByRole("button", { name: "Replace saved draft with my writing" }),
  );
  await waitFor(() =>
    expect(view.draft).toBe("My intentionally distinct edit."),
  );
  expect(view.draft_revision).toBe(4);
});
