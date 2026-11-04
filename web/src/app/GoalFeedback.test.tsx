import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, waitFor } from "@testing-library/react";
import { useState } from "react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import { fixtureFocus } from "../data/fixture";
import { GoalDraftProvider } from "./GoalDrafts";
import { GoalEditor } from "./GoalFeedback";

describe("goal revision correction", () => {
  afterEach(() => vi.restoreAllMocks());
  it("locks the draft to its original version until the user explicitly reviews an external change", async () => {
    window.history.replaceState({}, "", "/");
    const client = new QueryClient({
      defaultOptions: {
        queries: { retry: false, staleTime: Infinity },
        mutations: { retry: false },
      },
    });
    client.setQueryData(["session"], {
      authenticated: true,
      csrf_token: "test",
      operations: { goal_revise: true },
    });
    const first = {
      ...fixtureFocus("atlas").goal,
      version_id: "v1",
      desired_state: "Original goal",
    };
    const next = {
      ...first,
      version_id: "v2",
      desired_state: "Another person revised this goal",
    };
    const save = vi.spyOn(api, "reviseGoal").mockResolvedValue({
      goal: {
        ...next,
        version_id: "v3",
        desired_state: "My unfinished draft",
      },
    });
    const saved = vi.fn();
    const element = (goal: typeof first) => (
      <QueryClientProvider client={client}>
        <GoalDraftProvider>
          <GoalEditor goal={goal} onClose={() => {}} onSaved={saved} />
        </GoalDraftProvider>
      </QueryClientProvider>
    );
    const view = render(element(first));
    const user = userEvent.setup();
    await user.clear(view.getByRole("textbox"));
    await user.type(view.getByRole("textbox"), "My unfinished draft");
    await act(async () => view.rerender(element(next)));
    expect(view.getByRole("textbox")).toHaveValue("My unfinished draft");
    expect(view.getByRole("button", { name: "Save goal" })).toBeDisabled();
    expect(save).not.toHaveBeenCalled();
    await user.click(
      view.getByRole("button", {
        name: "Use latest version and keep my draft",
      }),
    );
    await user.click(view.getByRole("button", { name: "Save goal" }));
    await waitFor(() => expect(saved).toHaveBeenCalledWith(first.goal_id));
    expect(save).toHaveBeenCalledWith(
      next,
      "My unfinished draft",
      expect.any(String),
    );
    view.unmount();
    client.clear();
  });

  it("recovers the chosen owner and requires explicit replacement if current owner access changes", async () => {
    const client = new QueryClient({
      defaultOptions: {
        queries: { retry: false, staleTime: Infinity },
        mutations: { retry: false },
      },
    });
    client.setQueryData(["session"], {
      authenticated: true,
      csrf_token: "test",
      operations: { goal_create: true },
      goal_owner_options: [
        { object_id: "company-a", name: "Company A" },
        { object_id: "team-b", name: "Team B" },
      ],
    });
    const created = {
      ...fixtureFocus("atlas").goal,
      goal_id: "new-goal",
      owner_object_id: "team-b",
      desired_state: "The operating review is ready.",
    };
    const save = vi
      .spyOn(api, "createGoal")
      .mockResolvedValue({
        goal: { ...created, owner_object_id: "company-a" },
      });
    const saved = vi.fn();
    function Editing() {
      const [open, setOpen] = useState(true);
      return (
        <GoalDraftProvider>
          <button onClick={() => setOpen((value) => !value)}>
            Toggle editor
          </button>
          {open && (
            <GoalEditor onClose={() => setOpen(false)} onSaved={saved} />
          )}
        </GoalDraftProvider>
      );
    }
    const view = render(
      <QueryClientProvider client={client}>
        <Editing />
      </QueryClientProvider>,
    );
    const user = userEvent.setup();
    await user.selectOptions(
      view.getByRole("combobox", { name: "Goal owner" }),
      "team-b",
    );
    await user.type(
      view.getByRole("textbox"),
      "The operating review is ready.",
    );
    await user.click(view.getByRole("button", { name: "Toggle editor" }));
    await user.click(view.getByRole("button", { name: "Toggle editor" }));
    expect(view.getByRole("combobox", { name: "Goal owner" })).toHaveValue(
      "team-b",
    );
    expect(view.getByRole("textbox")).toHaveValue(
      "The operating review is ready.",
    );
    await act(async () =>
      client.setQueryData(["session"], {
        authenticated: true,
        csrf_token: "test",
        operations: { goal_create: true },
        goal_owner_options: [{ object_id: "company-a", name: "Company A" }],
      }),
    );
    await waitFor(() =>
      expect(view.getByRole("button", { name: "Save goal" })).toBeDisabled(),
    );
    expect(save).not.toHaveBeenCalled();
    await user.selectOptions(
      view.getByRole("combobox", { name: "Goal owner" }),
      "company-a",
    );
    await user.click(view.getByRole("button", { name: "Save goal" }));
    await waitFor(() => expect(saved).toHaveBeenCalledWith("new-goal"));
    expect(save).toHaveBeenCalledWith(
      expect.objectContaining({
        owner_object_id: "company-a",
        desired_state: "The operating review is ready.",
      }),
    );
    view.unmount();
    client.clear();
  });
});
