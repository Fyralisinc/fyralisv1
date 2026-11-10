import { useRef, useState } from "react";
import {
  act,
  fireEvent,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { renderProduct as render } from "../test/render";
import { createPreviewApi } from "../preview/api";
import { createScenario, founder } from "../preview/scenario";
import type { GoalFocus } from "../model";
import { savedGoalAssessment as savedFocus } from "../test/savedGoalAssessment";
import { GoalBrief } from "./GoalBrief";
import { GoalConversation } from "./GoalConversation";
import { GoalDraftProvider } from "./GoalDrafts";
import { GoalEditor } from "./GoalFeedback";
import { useFocus } from "./useProductData";
import { useDialogFocus } from "./useDialogFocus";

beforeEach(() => {
  window.history.replaceState({}, "", "/");
  HTMLElement.prototype.scrollIntoView = vi.fn();
});
afterEach(() => vi.unstubAllGlobals());

const handlers = {
  loading: false,
  failed: false,
  waiting: [],
  personId: founder,
  onOpenEvidence: vi.fn(),
  onOpenDecision: vi.fn(),
  onRetry: vi.fn(),
};

function GoalEditorScene() {
  const [open, setOpen] = useState(false);
  const [saved, setSaved] = useState("");
  return (
    <>
      <button onClick={() => setOpen(true)}>Add goal</button>
      {saved && <p role="status">Saved {saved}</p>}
      {open && (
        <GoalEditor
          onClose={() => setOpen(false)}
          onSaved={(id) => {
            setSaved(id);
            setOpen(false);
          }}
        />
      )}
    </>
  );
}

it("keeps the actual Goal editor keyboard layer while saving, then corrects a failed save and returns to its opener", async () => {
  const preview = createPreviewApi();
  preview.delay(0);
  let release!: () => void;
  const held = new Promise<void>((resolve) => {
    release = resolve;
  });
  let saves = 0;
  const fetch = vi.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
    if (String(url) === "/api/goals" && init?.method === "POST") {
      saves++;
      if (saves === 1) {
        await held;
        return new Response(
          JSON.stringify({ error: "temporary_save_failure" }),
          {
            status: 503,
            headers: { "Content-Type": "application/json" },
          },
        );
      }
    }
    return preview.fetch(url, init);
  });
  vi.stubGlobal("fetch", fetch);
  const user = userEvent.setup();
  render(
    <GoalDraftProvider>
      <GoalEditorScene />
    </GoalDraftProvider>,
  );
  const opener = screen.getByRole("button", { name: "Add goal" });
  await user.click(opener);
  const dialog = screen.getByRole("dialog", { name: "Add goal" });
  const field = within(dialog).getByRole("textbox");
  await user.type(field, "Every trial owner can see their next step.");
  await user.click(within(dialog).getByRole("button", { name: "Save goal" }));
  expect(
    within(dialog).getByRole("button", { name: "Saving…" }),
  ).toBeDisabled();
  expect(field).toBeDisabled();
  const close = within(dialog).getByRole("button", {
    name: "Close goal editor",
  });
  await waitFor(() => expect(close).toHaveFocus());
  await user.tab();
  expect(close).toHaveFocus();
  await user.tab({ shift: true });
  expect(close).toHaveFocus();
  await act(async () => release());
  await within(dialog).findByRole("alert");
  expect(field).toHaveValue("Every trial owner can see their next step.");
  await user.click(within(dialog).getByRole("button", { name: "Save goal" }));
  await screen.findByText(/^Saved synthetic-added-/);
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(opener).toHaveFocus();
  expect(saves).toBe(2);
});

function ChangedFocusDialog({
  mode,
}: {
  mode: "disabled" | "removed" | "panel" | "handoff";
}) {
  const ref = useRef<HTMLElement>(null);
  const elsewhere = useRef<HTMLInputElement>(null);
  const [pending, setPending] = useState(false);
  useDialogFocus(ref, true, () => {});
  return (
    <>
      <section
        role="dialog"
        aria-label="Changing review"
        ref={ref}
        tabIndex={-1}
      >
        {mode !== "panel" && <button>Close changing review</button>}
        {!(pending && mode === "removed") && (
          <button
            disabled={pending}
            onClick={() => {
              if (mode === "handoff") elsewhere.current?.focus();
              setPending(true);
            }}
          >
            Begin saving
          </button>
        )}
      </section>
      <section role="dialog" aria-label="Other review">
        <input ref={elsewhere} aria-label="Intentional handoff" />
      </section>
    </>
  );
}

it.each(["disabled", "removed", "panel", "handoff"] as const)(
  "recovers a %s focused modal control without stealing another dialog's explicit handoff",
  async (mode) => {
    render(<ChangedFocusDialog mode={mode} />);
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Begin saving" }));
    const target =
      mode === "handoff"
        ? screen.getByRole("textbox", { name: "Intentional handoff" })
        : mode === "panel"
          ? screen.getByRole("dialog", { name: "Changing review" })
          : screen.getByRole("button", { name: "Close changing review" });
    await waitFor(() => expect(target).toHaveFocus());
    if (mode !== "handoff") {
      await user.tab();
      expect(target).toHaveFocus();
      await user.tab({ shift: true });
      expect(target).toHaveFocus();
    }
  },
);

function AvailabilityDialog() {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLElement>(null);
  useDialogFocus(ref, open, () => setOpen(false));
  return (
    <>
      <button onClick={() => setOpen(true)}>Open availability review</button>
      {open && (
        <section
          role="dialog"
          aria-label="Availability review"
          ref={ref}
          tabIndex={-1}
        >
          <input
            disabled
            data-dialog-initial-focus
            aria-label="Disabled initial field"
          />
          <button onClick={() => setOpen(false)}>Close review</button>
          <fieldset disabled>
            <input aria-label="Disabled by fieldset" />
          </fieldset>
          <details>
            <summary>Closed depth</summary>
            <details>
              <summary>Nested hidden summary</summary>
              <button>Hidden nested action</button>
            </details>
          </details>
          <input hidden aria-label="Hidden input" />
          <div inert>
            <button>Inert action</button>
          </div>
          <div aria-hidden="true">
            <button>Unexposed action</button>
          </div>
          <div style={{ display: "none" }}>
            <button>CSS hidden action</button>
          </div>
        </section>
      )}
    </>
  );
}

it("uses only operable modal targets, including fieldsets, hidden/inert content and nested closed disclosures", async () => {
  const user = userEvent.setup();
  render(<AvailabilityDialog />);
  const opener = screen.getByRole("button", {
    name: "Open availability review",
  });
  await user.click(opener);
  const close = screen.getByRole("button", { name: "Close review" });
  expect(close).toHaveFocus();
  await user.tab();
  expect(screen.getByText("Closed depth")).toHaveFocus();
  await user.tab();
  expect(close).toHaveFocus();
  await user.tab({ shift: true });
  expect(screen.getByText("Closed depth")).toHaveFocus();
  await user.keyboard("{Escape}");
  expect(opener).toHaveFocus();
});

it("renders the exact saved assessment once across newline encodings while retaining every cited source", async () => {
  const focus = savedFocus as unknown as GoalFocus;
  const segments = focus.gap.answer!.segments!;
  expect(segments.map((part) => part.text.trim()).join("\n")).toBe(
    focus.gap.text!.trim(),
  );
  const openSource = vi.fn();
  vi.stubGlobal("fetch", vi.fn());
  render(
    <GoalDraftProvider>
      <GoalConversation
        goal={focus.goal}
        gap={focus.gap}
        canAsk={false}
        onOpenEvidence={openSource}
        onRefresh={vi.fn()}
      />
    </GoalDraftProvider>,
  );
  await userEvent
    .setup()
    .click(screen.getByText("Assessment & sources", { exact: true }));
  const region = screen.getByRole("region", { name: "Full saved assessment" });
  for (const segment of segments)
    expect((region.textContent ?? "").split(segment.text).length - 1).toBe(1);
  for (const disclosure of region.querySelectorAll<HTMLDetailsElement>(
    "details",
  ))
    fireEvent.click(disclosure.querySelector("summary")!);
  for (const source of within(region).getAllByRole("button"))
    await userEvent.setup().click(source);
  expect(new Set(openSource.mock.calls.map(([id]) => id))).toEqual(
    new Set(
      segments.flatMap((part) =>
        part.citations.map((source) => source.evidence_id),
      ),
    ),
  );
  expect(fetch).not.toHaveBeenCalled();
});

it("keeps genuinely distinct fallback assessment prose and unavailable-source boundaries", async () => {
  const focus = structuredClone(savedFocus) as unknown as GoalFocus;
  const extra =
    "A distinct recorded qualification remains part of the saved assessment.";
  focus.gap.text = extra;
  const page = (current: GoalFocus) => (
    <GoalDraftProvider>
      <GoalConversation
        goal={current.goal}
        gap={current.gap}
        canAsk={false}
        onOpenEvidence={vi.fn()}
        onRefresh={vi.fn()}
      />
    </GoalDraftProvider>
  );
  vi.stubGlobal("fetch", vi.fn());
  const view = render(page(focus));
  await userEvent
    .setup()
    .click(screen.getByText("Assessment & sources", { exact: true }));
  expect(screen.getByText(extra)).toBeVisible();
  view.rerender(
    page({ ...focus, gap: { ...focus.gap, freshness: "unavailable" } }),
  );
  expect(screen.queryByText(extra)).toBeNull();
  expect(
    screen.queryByRole("region", { name: "Full saved assessment" }),
  ).toBeNull();
});

it("preserves the visible Draft follow-up command in its name and opens the exact private check draft", async () => {
  const focus = structuredClone(savedFocus) as unknown as GoalFocus;
  const openSource = vi.fn();
  const preview = createPreviewApi();
  preview.delay(0);
  vi.stubGlobal("fetch", preview.fetch);
  render(
    <GoalDraftProvider>
      <GoalBrief
        {...handlers}
        goal={focus.goal}
        focus={focus}
        onOpenEvidence={openSource}
      />
    </GoalDraftProvider>,
  );
  const trigger = screen.getByRole("button", { name: /^Draft follow-up for / });
  expect(trigger).toHaveTextContent("Draft follow-up");
  await userEvent.setup().click(trigger);
  const dialog = await screen.findByRole("dialog", { name: "Draft follow-up" });
  expect(
    (
      within(dialog).getByRole("textbox", {
        name: "Follow-up message",
      }) as HTMLTextAreaElement
    ).value,
  ).toContain(focus.gap.conditions[0].label);
  expect(within(dialog).getByText(/Nothing is sent/)).toBeVisible();
  await userEvent
    .setup()
    .click(within(dialog).getByRole("button", { name: "Done" }));
  expect(trigger).toHaveFocus();
});

function CurrentBirchBrief() {
  const focus = useFocus("onboarding");
  return focus.data ? (
    <GoalBrief
      {...handlers}
      goal={focus.data.goal}
      focus={focus.data}
      onRetry={() => void focus.refetch()}
    />
  ) : (
    <p>Reading Birch</p>
  );
}

it.each([false, true])(
  "retains the same Birch check after a corrected successful report makes only freshness stale; explicit selection=%s",
  async (explicit) => {
    const preview = createPreviewApi();
    preview.delay(0);
    let reports = 0;
    const sent: string[] = [];
    const fetch = vi.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
      if (
        String(url) === "/api/goals/onboarding/gap/clarifications" &&
        init?.method === "POST"
      ) {
        reports++;
        sent.push(String(init.body));
        if (reports === 1)
          return new Response(
            JSON.stringify({ error: "temporary_report_failure" }),
            { status: 503, headers: { "Content-Type": "application/json" } },
          );
      }
      return preview.fetch(url, init);
    });
    vi.stubGlobal("fetch", fetch);
    const before = structuredClone(createScenario().focuses.onboarding);
    render(
      <GoalDraftProvider>
        <CurrentBirchBrief />
      </GoalDraftProvider>,
    );
    const user = userEvent.setup();
    const birch = () =>
      within(
        screen.getByRole("group", { name: "Goal completion map" }),
      ).getByRole("button", { name: /Birch time to first value$/ });
    await waitFor(() =>
      expect(birch()).toHaveAttribute("aria-pressed", "true"),
    );
    if (explicit) await user.click(birch());
    await user.click(
      screen.getByRole("button", { name: /^Review confirmation:/ }),
    );
    const dialog = await screen.findByRole("dialog", { name: /confirmation$/ });
    const answer = within(dialog).getByRole("textbox", { name: "Your answer" });
    const text = "The sponsor has not confirmed Birch’s first-value date yet.";
    await user.type(answer, text);
    await user.click(
      within(dialog).getByRole("button", { name: "Save answer" }),
    );
    await within(dialog).findByRole("alert");
    expect(answer).toHaveValue(text);
    await user.click(
      within(dialog).getByRole("button", { name: "Try saving again" }),
    );
    await waitFor(() =>
      expect(
        screen.queryByRole("dialog", { name: /confirmation$/ }),
      ).toBeNull(),
    );
    expect(birch()).toHaveAttribute("aria-pressed", "true");
    expect(
      screen.getByText(
        "Maya is waiting for the customer timing Alex offered to confirm.",
        { exact: true },
      ),
    ).toBeVisible();
    expect(
      screen.queryByRole("button", { name: /^Review confirmation:/ }),
    ).toBeNull();
    const after = (await (
      await preview.fetch("/api/goals/onboarding/focus")
    ).json()) as GoalFocus;
    expect(after.gap.freshness).toBe("stale");
    expect(after.goal.version_id).toBe(before.goal.version_id);
    expect(after.gap.assessment_id).toBe(before.gap.assessment_id);
    expect(after.gap.conditions).toEqual(before.gap.conditions);
    expect(after.gap.clarification_replies?.at(-1)?.text).toBe(text);
    expect(reports).toBe(2);
    expect(sent[1]).toBe(sent[0]);
  },
);

it("falls back when the pinned check disappears without restoring its historical request", async () => {
  const focus = structuredClone(createScenario().focuses.onboarding);
  const preview = createPreviewApi();
  preview.delay(0);
  vi.stubGlobal("fetch", preview.fetch);
  const page = (current: GoalFocus) => (
    <GoalDraftProvider>
      <GoalBrief {...handlers} goal={current.goal} focus={current} />
    </GoalDraftProvider>
  );
  const view = render(page(focus));
  const user = userEvent.setup();
  await user.click(
    screen.getByRole("button", { name: /^Review confirmation:/ }),
  );
  expect(
    await screen.findByRole("dialog", { name: "Review confirmation" }),
  ).toBeVisible();
  view.rerender(
    page({
      ...focus,
      gap: {
        ...focus.gap,
        freshness: "stale",
        conditions: focus.gap.conditions.filter(
          (check) => check.status === "satisfied",
        ),
      },
    }),
  );
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(
    within(
      screen.getByRole("group", { name: "Goal completion map" }),
    ).getByRole("button", { name: "Met Checklist adopted" }),
  ).toHaveAttribute("aria-pressed", "true");
  expect(
    within(
      screen.getByRole("group", { name: "Goal completion map" }),
    ).queryByRole("button", { name: /Birch time to first value$/ }),
  ).toBeNull();
  expect(
    screen.queryByRole("button", { name: /^Review confirmation:/ }),
  ).toBeNull();
});
