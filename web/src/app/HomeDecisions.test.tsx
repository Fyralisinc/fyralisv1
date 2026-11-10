import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { createPreviewApi } from "../preview/api";
import { useUI } from "../state/ui";

beforeEach(() => {
  window.history.replaceState({}, "", "/");
  useUI.setState({
    section: "home",
    homeFilter: "all",
    selectedGoalId: undefined,
    inspectorOpen: false,
    askOpen: false,
    selectedDecisionId: undefined,
    utility: undefined,
  });
});
afterEach(() => vi.unstubAllGlobals());
const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
function setup(
  override?: (path: string) => Response | Promise<Response> | undefined,
) {
  const preview = createPreviewApi();
  preview.delay(0);
  const fetch = vi.fn(
    (input: Parameters<typeof preview.fetch>[0], init?: RequestInit) =>
      override?.(new URL(String(input), location.origin).pathname) ??
      preview.fetch(input, init),
  );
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
  return { user: userEvent.setup(), preview, fetch, client };
}
async function decisions(user: ReturnType<typeof userEvent.setup>) {
  await user.click(
    within(await screen.findByRole("group", { name: "Filter Home" })).getByRole(
      "button",
      { name: "Decisions" },
    ),
  );
  return screen.getByRole("main", { name: "Your relevant goals" });
}
it("filters Goal rows, keeps source and Goal return, and completes the same explicit decision", async () => {
  const { user } = setup();
  await screen.findByText("Choose Atlas’s certification route");
  expect(
    within(document.querySelector<HTMLElement>("header.topbar")!).queryByRole(
      "button",
      { name: /decision requests/i },
    ),
  ).toBeNull();
  const home = await decisions(user);
  expect(window.location.search).toBe("?home=decisions");
  expect(
    within(home).queryByRole("button", {
      name: /^Open (?:goal: )?Keep Acme’s renewal on track$/,
    }),
  ).toBeNull();
  const openGoal = within(home).getByRole("button", {
    name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
  });
  await user.click(openGoal);
  const review = await screen.findByRole("button", {
    name: "Review decision: Choose Atlas’s certification route",
  });
  await user.click(review);
  let dialog = await screen.findByRole("dialog", {
    name: "Decision workspace",
  });
  expect(
    within(dialog).getByText(
      "Noah and Legal need a route before they can schedule the final launch work.",
    ),
  ).toBeVisible();
  await user.click(
    within(dialog).getByRole("button", { name: "Decision source 1 ↗" }),
  );
  await screen.findByRole("dialog", { name: "Original source" });
  await user.click(screen.getByRole("button", { name: "Close source" }));
  expect(dialog).toBeVisible();
  await user.click(
    within(dialog).getByRole("button", { name: "Close decision workspace" }),
  );
  await waitFor(() => expect(review).toHaveFocus());
  await user.click(screen.getByRole("button", { name: "Back to Home" }));
  expect(screen.getByRole("button", { name: "Decisions" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  expect(home).toBeVisible();
  expect(window.location.search).toBe("?home=decisions");
  await user.click(
    within(home).getByRole("button", {
      name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
    }),
  );
  await user.click(
    await screen.findByRole("button", {
      name: "Review decision: Choose Atlas’s certification route",
    }),
  );
  dialog = await screen.findByRole("dialog", { name: "Decision workspace" });
  await user.click(
    within(dialog).getByRole("button", {
      name: /Request a formal limited-launch exception review/,
    }),
  );
  expect(
    screen.getByRole("region", { name: "Review your choice" }),
  ).toHaveFocus();
  await user.click(
    within(dialog).getByRole("button", { name: "Confirm choice" }),
  );
  expect(
    await screen.findByRole("status", { name: "Decision recorded" }),
  ).toHaveTextContent("No message was sent");
  await user.click(screen.getByRole("button", { name: "Back to Home" }));
  await waitFor(() =>
    expect(within(home).getAllByRole("article")).toHaveLength(1),
  );
  expect(screen.getByRole("button", { name: "Decisions" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await user.click(screen.getByRole("button", { name: "All" }));
  expect(
    await screen.findByText(
      "Review Maya’s recovery commitments before the October 20 renewal call.",
    ),
  ).toBeVisible();
  expect(window.location.search).toBe("");
});

it.each(["missing", "failed"])(
  "keeps every request independent with %s personal context, including same-worded and unlinked requests",
  async (personalRead) => {
    const { user, preview, fetch, client } = setup((path) =>
      path === "/api/company/personal-goals"
        ? personalRead === "failed"
          ? json({ error: "personal_unavailable" }, 503)
          : json({ configured: false, view: null })
        : undefined,
    );
    const original = structuredClone(preview.data.decisions[0]);
    preview.data.decisions.push(
      { ...original, decision_id: "linked-copy" },
      { ...original, decision_id: "unlinked-copy", related_goal_ids: [] },
    );
    await client.invalidateQueries({ queryKey: ["waiting"] });
    const queue = await decisions(user);
    await user.click(
      await within(queue).findByRole("button", {
        name: "Show more requests (1)",
      }),
    );
    const entries = within(queue).getAllByRole("article");
    expect(entries).toHaveLength(4);
    expect(
      entries.flatMap((entry) =>
        within(entry).queryAllByText(original.question, { selector: "strong" }),
      ),
    ).toHaveLength(3);
    const unlinked = entries.at(-1)!;
    expect(
      within(unlinked).queryByRole("button", { name: /Open linked goal/ }),
    ).toBeNull();
    await user.click(
      within(unlinked).getByRole("button", {
        name: `Open decision: ${original.question}`,
      }),
    );
    await screen.findByRole("dialog", { name: "Decision workspace" });
    expect(
      fetch.mock.calls.some(([url]) =>
        String(url).endsWith("/decisions/unlinked-copy"),
      ),
    ).toBe(true);
  },
);

it("keeps pending and failed reads distinct from empty and recovers through explicit retry", async () => {
  let release!: (value: Response) => void;
  let failed = true;
  let first = true;
  const { user } = setup((path) => {
    if (path !== "/api/waiting-on-you") return;
    if (first) {
      first = false;
      return new Promise<Response>((resolve) => {
        release = resolve;
      });
    }
    return failed ? json({ error: "unavailable" }, 503) : undefined;
  });
  await decisions(user);
  expect(screen.getByRole("status")).toHaveTextContent(
    "Reading recorded decision requests",
  );
  expect(
    screen.queryByText("No decisions are recorded as waiting on you."),
  ).toBeNull();
  await act(async () => release(json({ error: "unavailable" }, 503)));
  const queue = screen.getByRole("main", { name: "Your relevant goals" });
  expect(await within(queue).findByRole("alert")).toHaveTextContent(
    "Decision requests couldn’t be loaded",
  );
  failed = false;
  await user.click(within(queue).getByRole("button", { name: "Try again" }));
  expect(
    await within(queue).findByRole("button", {
      name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
    }),
  ).toBeVisible();
});

it("offers All needs from an empty decision filter", async () => {
  const { user } = setup((path) =>
    path === "/api/waiting-on-you" ? json({ items: [] }) : undefined,
  );
  await decisions(user);
  expect(
    await screen.findByText("No decisions are recorded as waiting on you."),
  ).toBeVisible();
  await user.click(screen.getByRole("button", { name: "All" }));
  expect(
    await screen.findByText(
      "Review Maya’s recovery commitments before the October 20 renewal call.",
    ),
  ).toBeVisible();
});

it("retains expanded Goal coverage when filtering decisions and returning", async () => {
  const { user } = setup();
  await user.click(await screen.findByRole("button", { name: "Show 2 more" }));
  const home = screen.getByRole("main", { name: "Your relevant goals" });
  expect(within(home).getAllByRole("article")).toHaveLength(5);
  await decisions(user);
  await user.click(screen.getByRole("button", { name: "All" }));
  expect(within(home).getAllByRole("article")).toHaveLength(5);
  const atlas = within(home).getByRole("article", {
    name: "Launch Atlas for enterprise customers",
  });
  expect(within(atlas).getByText("2 requests")).toBeVisible();
  await user.click(
    within(atlas).getByRole("button", {
      name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
    }),
  );
  expect(
    await screen.findByRole("button", {
      name: /Review details: Confirm the release engineer/,
    }),
  ).toBeVisible();
});
