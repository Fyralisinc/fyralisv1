import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { createPreviewApi } from "../preview/api";
import {
  GoalDraftProvider,
  useGoalDraft,
  useWritingPersistence,
  useUnsavedGoalDrafts,
} from "./GoalDrafts";

afterEach(() => vi.unstubAllGlobals());
const key = "follow-up:company:atlas:atlas-v1:assessment";
function Writing() {
  const [draft, setDraft] = useGoalDraft(
    key,
    {
      conditionId: "certificate",
      recipient: "",
      copiedRecipient: "",
      materialRequest: false,
      edits: {} as Record<string, string>,
      copies: {} as Record<string, string>,
    },
    (value) => Boolean(value.edits.note),
    (value) => ({
      title: "Atlas follow-up",
      goalId: "atlas",
      versionId: "atlas-v1",
      resume: "follow-up",
      content: value.edits.note ?? "",
    }),
  );
  const saving = useWritingPersistence(key),
    protectedWriting = useUnsavedGoalDrafts();
  return (
    <>
      <label>
        Follow-up
        <textarea
          value={draft.edits.note ?? ""}
          onChange={(event) =>
            setDraft((s) => ({ ...s, edits: { note: event.target.value } }))
          }
        />
      </label>
      <p>{protectedWriting ? "Needs protection" : "Safe to leave"}</p>
      <p>{saving.status?.state}</p>
      <button onClick={() => saving.retry()}>Retry save</button>
    </>
  );
}
it("cold restores exact private follow-up writing without storing company text in the browser", async () => {
  const preview = createPreviewApi();
  preview.delay(0);
  vi.stubGlobal("fetch", vi.fn(preview.fetch));
  const text = "  Keep my question — 東京\nOne thing at a time.  ";
  const node = () => (
    <GoalDraftProvider owner="founder">
      <Writing />
    </GoalDraftProvider>
  );
  const first = render(node());
  fireEvent.change(screen.getByRole("textbox"), { target: { value: text } });
  await screen.findByText("saved");
  expect(screen.getByText("Safe to leave")).toBeVisible();
  expect(localStorage.length).toBe(0);
  first.unmount();
  render(node());
  await waitFor(() => expect(screen.getByRole("textbox")).toHaveValue(text));
  expect(screen.getByText("Safe to leave")).toBeVisible();
});
it("keeps the leave guard until an exact private save receipt and allows explicit retry", async () => {
  const preview = createPreviewApi();
  preview.delay(0);
  let fail = true;
  vi.stubGlobal(
    "fetch",
    vi.fn((url, init) =>
      String(url) === "/api/ask/follow-up-drafts" &&
      init?.method === "POST" &&
      fail
        ? Promise.resolve(new Response("{}", { status: 503 }))
        : preview.fetch(url, init),
    ),
  );
  render(
    <GoalDraftProvider owner="founder">
      <Writing />
    </GoalDraftProvider>,
  );
  fireEvent.change(screen.getByRole("textbox"), {
    target: { value: "My exact draft" },
  });
  await screen.findByText("failed");
  expect(screen.getByText("Needs protection")).toBeVisible();
  fail = false;
  fireEvent.click(screen.getByRole("button", { name: "Retry save" }));
  await screen.findByText("saved");
  expect(screen.getByRole("textbox")).toHaveValue("My exact draft");
  expect(screen.getByText("Safe to leave")).toBeVisible();
});
