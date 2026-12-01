import { useState } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { createPreviewApi } from "../preview/api";
import { api } from "../api/client";
import type { GoalFocus } from "../model";
import { FactualClarifications, GoalOutcomes } from "./GoalFeedback";
import { GoalDraftProvider, useUnsavedGoalDrafts } from "./GoalDrafts";

afterEach(() => vi.unstubAllGlobals());

function Journey({ focus }: { focus?: GoalFocus }) {
  const [open, setOpen] = useState(true);
  const unsaved = useUnsavedGoalDrafts();
  return (
    <>
      <button onClick={() => setOpen(!open)}>Leave or return</button>
      <span>{unsaved ? "Unsent draft" : "Safe to leave"}</span>
      {open &&
        (focus ? (
          <FactualClarifications
            goal={focus.goal}
            gap={focus.gap}
            onRefresh={() => {}}
            onOpenEvidence={() => {}}
          />
        ) : (
          <GoalOutcomes goalId="retention" onOpenEvidence={() => {}} />
        ))}
    </>
  );
}
async function setup(goal?: string) {
  window.history.replaceState({}, "", "/");
  const preview = createPreviewApi();
  preview.delay(0);
  const fetch = vi.fn(preview.fetch);
  vi.stubGlobal("fetch", fetch);
  const focus = goal ? await api.focus(goal) : undefined;
  render(
    <QueryClientProvider
      client={
        new QueryClient({
          defaultOptions: {
            queries: { retry: false },
            mutations: { retry: false },
          },
        })
      }
    >
      <GoalDraftProvider>
        <Journey focus={focus} />
      </GoalDraftProvider>
    </QueryClientProvider>,
  );
  return { user: userEvent.setup(), fetch, preview };
}

it("remembers an acknowledged answer through remount and permits an edited update", async () => {
  const { user, fetch } = await setup("onboarding");
  const answer = await screen.findByRole("textbox", {
    name: "Your contribution (optional)",
  });
  await waitFor(() => expect(answer).toBeEnabled());
  await user.type(answer, "The date is still unknown.");
  await user.click(screen.getByRole("button", { name: "Save contribution" }));
  await screen.findByText("Your answer is saved");
  await user.click(screen.getByText("Leave or return"));
  await user.click(screen.getByText("Leave or return"));
  expect(
    screen.queryByRole("button", { name: "Save contribution" }),
  ).toBeNull();
  expect(screen.getByText("Safe to leave")).toBeVisible();
  expect(
    screen.queryByRole("textbox", { name: "Your contribution (optional)" }),
  ).toBeNull();
  await user.click(screen.getByText("Your answer is saved"));
  await user.click(screen.getByRole("button", { name: "Edit answer" }));
  await user.type(
    screen.getByRole("textbox", { name: "Your contribution (optional)" }),
    " Maya will confirm.",
  );
  expect(screen.getByText("Unsent draft")).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Save contribution" }));
  await waitFor(() =>
    expect(
      screen.queryByRole("button", { name: "Save contribution" }),
    ).toBeNull(),
  );
  expect(
    fetch.mock.calls.filter(
      ([path, init]) =>
        String(path).endsWith("/gap/clarifications") && init?.method === "POST",
    ),
  ).toHaveLength(2);
});

it("retains an observation receipt and completes an explicitly targeted correction", async () => {
  const { user, fetch } = await setup();
  await user.click(
    await screen.findByRole("button", { name: "Report what happened" }),
  );
  await user.type(
    screen.getByRole("textbox", { name: "What did you observe?" }),
    "The review happened.",
  );
  await user.click(screen.getByRole("button", { name: "Save observation" }));
  await screen.findByRole("button", { name: "Read saved report" });
  await user.click(screen.getByText("Leave or return"));
  await user.click(screen.getByText("Leave or return"));
  await user.click(
    await screen.findByRole("button", { name: "Report what happened" }),
  );
  expect(screen.queryByRole("button", { name: "Save observation" })).toBeNull();
  await user.click(screen.getByText("Correct an earlier report"));
  const reports = await screen.findByRole("combobox", {
    name: "Report to correct",
  });
  await user.selectOptions(
    reports,
    screen.getByRole("option", { name: /Alex Morgan.*The review happened/ }),
  );
  expect(screen.getByText("Unsent draft")).toBeVisible();
  await user.clear(
    screen.getByRole("textbox", { name: "What did you observe?" }),
  );
  await user.type(
    screen.getByRole("textbox", { name: "What did you observe?" }),
    "Correction: the review is tomorrow.",
  );
  await user.click(screen.getByRole("button", { name: "Save observation" }));
  await screen.findByText(
    "This observation is saved. Edit it to report something new.",
  );
  expect(screen.getByText("Safe to leave")).toBeVisible();
  const submissions = fetch.mock.calls.filter(
    ([path, init]) =>
      String(path).endsWith("/observations") && init?.method === "POST",
  );
  expect(submissions).toHaveLength(2);
  expect(
    JSON.parse(String(submissions[1][1]?.body)).corrects_evidence_id,
  ).toBeTruthy();
});

it("keeps pending and failed saves through remount, then completes a successful retry", async () => {
  const { user, fetch, preview } = await setup("onboarding");
  let release!: () => void;
  const gate = new Promise<void>((resolve) => {
    release = resolve;
  });
  let hold = true;
  fetch.mockImplementation(async (path, init) => {
    if (
      hold &&
      String(path).endsWith("/gap/clarifications") &&
      init?.method === "POST"
    ) {
      hold = false;
      await gate;
    }
    return preview.fetch(path, init);
  });
  preview.failNextReport();
  const answer = await screen.findByRole("textbox", {
    name: "Your contribution (optional)",
  });
  await waitFor(() => expect(answer).toBeEnabled());
  await user.type(answer, "The date is still unknown.");
  await user.click(screen.getByRole("button", { name: "Save contribution" }));
  await user.click(screen.getByText("Leave or return"));
  await user.click(screen.getByText("Leave or return"));
  expect(
    screen.getByRole("textbox", { name: "Your contribution (optional)" }),
  ).toBeDisabled();
  expect(screen.getByRole("button", { name: "Saving…" })).toBeDisabled();
  release();
  await screen.findByRole("alert");
  await user.click(screen.getByText("Leave or return"));
  await user.click(screen.getByText("Leave or return"));
  expect(screen.getByRole("alert")).toHaveTextContent("could not be saved");
  await user.click(screen.getByRole("button", { name: "Try saving again" }));
  await screen.findByText("Your answer is saved");
  expect(
    screen.queryByRole("button", { name: "Save contribution" }),
  ).toBeNull();
  expect(screen.getByText("Safe to leave")).toBeVisible();
});
