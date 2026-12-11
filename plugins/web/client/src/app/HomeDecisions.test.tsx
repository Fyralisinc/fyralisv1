import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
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
it("returns to the exact Home decision after a pointer click without native focus", async () => {
  const { user, fetch } = setup();
  const home = await screen.findByRole("main", { name: "Your relevant goals" });
  const opener = await within(home).findByRole("button", {
    name: "Review decision: Choose Atlas’s certification route",
  });
  home.focus();
  fireEvent.click(opener);
  const dialog = await screen.findByRole("dialog", {
    name: "Decision workspace",
  });
  await user.click(
    within(dialog).getByRole("button", { name: "Close decision workspace" }),
  );
  await waitFor(() => expect(opener).toHaveFocus());
  expect(
    fetch.mock.calls.filter(([, init]) => init?.method === "POST"),
  ).toHaveLength(0);
});

it("sets expectations on Home when a waiting decision can only be viewed", async () => {
  const preview = createPreviewApi();
  const { user } = setup((path) =>
    path === "/api/session"
      ? preview.fetch(path).then(async (response) => {
          const session = await response.json();
          return json({
            ...session,
            operations: { ...session.operations, decision_commit: false },
          });
        })
      : undefined,
  );
  const opener = await screen.findByRole("button", {
    name: "View decision: Choose Atlas’s certification route",
  });
  expect(opener).toHaveAccessibleDescription(
    /Recording a choice is unavailable here/,
  );
  await user.click(
    screen.getByRole("button", {
      name: "Open goal: Launch Atlas for enterprise customers",
    }),
  );
  expect(
    await screen.findByRole("button", {
      name: "View decision: Choose Atlas’s certification route",
    }),
  ).toBeVisible();
});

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
    within(dialog).getByRole("button", { name: "Decision source 1" }),
  );
  await screen.findByRole("dialog", { name: "Original source" });
  await user.click(screen.getByRole("button", { name: "Close source" }));
  expect(dialog).toBeVisible();
  await user.click(
    within(dialog).getByRole("button", { name: "Close decision workspace" }),
  );
  await waitFor(() => expect(review).toHaveFocus());
  await user.click(screen.getByRole("button", { name: "Back to Today" }));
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
  await user.click(screen.getByRole("button", { name: "Back to Today" }));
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

it("opens the exact decision from the Home card and restores focus there", async () => {
  const { user } = setup();
  const home = await decisions(user);
  const review = await within(home).findByRole("button", {
    name: "Review decision: Choose Atlas’s certification route",
  });
  await user.click(review);
  const dialog = await screen.findByRole("dialog", {
    name: "Decision workspace",
  });
  expect(
    await within(dialog).findByRole("heading", {
      name: "Choose Atlas’s certification route",
    }),
  ).toBeVisible();
  expect(window.location.search).toBe("?home=decisions");
  await user.keyboard("{Escape}");
  await waitFor(() => expect(review).toHaveFocus());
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

it("reads an exact Work approval as a brief and confirms the original decision version", async () => {
  const { user, preview, fetch, client } = setup();
  const digest = "a".repeat(64);
  const id = `work-decision:${digest}`;
  const revision = "d".repeat(40);
  const brief =
    "# PR #19 review brief\n\n**Release call.** Hold the merge.\n\n- Check the pinned revision.";
  const raw =
    "Exact action and result basis: " +
    JSON.stringify({
      action: {
        tool: { tool_id: "pilot.pr19_publish_brief", version: 1 },
        arguments_json: JSON.stringify({
          artifact_id: "pr-19-review-brief.md",
          resource_id: "company-files",
          revision,
          text: brief,
        }),
      },
      inputs: [{ content_json: "internal frozen input" }],
      results: [],
    });
  preview.data.decisions.push({
    ...preview.data.decisions[0],
    decision_id: id,
    question: `Approve this exact pilot.pr19_publish_brief action for Goal goal:example? Digest ${digest}.`,
    blocking_reason:
      "This exact action is pending and has not been dispatched.",
    required_scope: "approval",
    related_goal_ids: [],
    status: "open",
    chosen_option_id: null,
    version: 3,
    constraints: [raw],
    options: [
      {
        option_id: "approve",
        description: "Approve this exact action and result basis.",
      },
      {
        option_id: "revise",
        description: "Revise the result before proceeding.",
      },
    ],
  });
  await client.invalidateQueries({ queryKey: ["waiting"] });
  await decisions(user);
  await user.click(
    await screen.findByRole("button", {
      name: /Open decision: PR #19 · Publish brief/,
    }),
  );
  const dialog = within(
    await screen.findByRole("dialog", { name: "Decision workspace" }),
  );
  expect(
    await dialog.findByRole("heading", { name: "PR #19 review brief" }),
  ).toBeVisible();
  expect(dialog.getByText("Release call.")).toBeVisible();
  expect(dialog.getByText("pr-19-review-brief.md")).toBeVisible();
  expect(dialog.getByText("Company files")).toBeVisible();
  expect(dialog.getByText(revision.slice(0, 7))).toBeVisible();
  expect(dialog.getByText(raw)).not.toBeVisible();
  await user.click(dialog.getByText("Exact approval record"));
  expect(dialog.getByText(raw)).toBeVisible();
  await user.click(dialog.getByText("Exact approval record"));

  await user.click(dialog.getByRole("button", { name: "Request revision" }));
  expect(
    dialog.getByRole("region", { name: "Review your choice" }),
  ).toHaveFocus();
  await user.click(dialog.getByRole("button", { name: "Cancel" }));
  await waitFor(() =>
    expect(
      dialog.getByRole("button", { name: "Request revision" }),
    ).toHaveFocus(),
  );
  const submitted = () =>
    fetch.mock.calls.find(([url]) =>
      String(url).endsWith(`/decisions/${encodeURIComponent(id)}/commit`),
    );
  expect(submitted()).toBeUndefined();
  await user.click(dialog.getByRole("button", { name: "Approve publication" }));
  expect(submitted()).toBeUndefined();
  const changedDecision = preview.data.decisions.find(
    (item) => item.decision_id === id,
  )!;
  changedDecision.version = 4;
  await act(async () => {
    await client.invalidateQueries({ queryKey: ["decision", id] });
  });
  await waitFor(() => {
    expect(
      screen.getByText(/The decision changed while you were reviewing it/),
    ).toBeVisible();
    expect(
      screen.getByRole("button", { name: "Confirm approval" }),
    ).toBeDisabled();
  });
  expect(submitted()).toBeUndefined();
  await user.click(dialog.getByRole("button", { name: "Cancel" }));
  await user.click(dialog.getByRole("button", { name: "Approve publication" }));
  await user.click(dialog.getByRole("button", { name: "Confirm approval" }));
  const recorded = await screen.findByRole("status", {
    name: "Decision recorded",
  });
  expect(recorded).toHaveTextContent(
    "Fyralis will use this choice when the assignment continues.",
  );
  expect(JSON.parse(String(submitted()?.[1]?.body))).toMatchObject({
    expected_version: 4,
    chosen_option_id: "approve",
  });
});

it("explains the exact Alpen logging patch before asking for approval", async () => {
  const { user, preview, fetch, client } = setup();
  const digest = "b".repeat(64);
  const id = `work-decision:${digest}`;
  const revision = "e".repeat(64);
  const edits = [
    {
      path: "erpc/projects.go",
      before:
        'lg.Info().Err(err).Msgf("failed to forward request for network")',
      after:
        'if !common.HasErrorCode(err, common.ErrCodeNetworkMethodIgnored) {\nlg.Info().Err(err).Msgf("failed to forward request for network")\n}',
    },
    {
      path: "erpc/http_server.go",
      before: "if common.HasErrorCode(",
      after:
        'if common.HasErrorCode(err, common.ErrCodeNetworkMethodIgnored) {\nlogger.Info().Str("code", string(common.ErrCodeNetworkMethodIgnored)).Msg("method ignored by every configured upstream")\n}',
    },
  ];
  const record =
    "Exact action and result basis: " +
    JSON.stringify({
      action: {
        tool: { tool_id: "alpen.patch_source", version: 1 },
        arguments_json: JSON.stringify({
          resource_id: "company-files",
          source_revision: revision,
          edits,
        }),
      },
    });
  preview.data.decisions.push({
    ...preview.data.decisions[0],
    decision_id: id,
    question: `Approve this exact alpen.patch_source action for Goal goal:example? Digest ${digest}.`,
    required_scope: "approval",
    related_goal_ids: [],
    status: "open",
    chosen_option_id: null,
    version: 2,
    constraints: [record],
    options: [
      { option_id: "approve", description: "Approve this exact action." },
      {
        option_id: "revise",
        description: "Revise the result before proceeding.",
      },
    ],
  });
  await client.invalidateQueries({ queryKey: ["waiting"] });
  await decisions(user);
  await user.click(
    await screen.findByRole("button", {
      name: /Open decision: Review Alpen source patch/,
    }),
  );
  const dialog = within(
    await screen.findByRole("dialog", { name: "Decision workspace" }),
  );
  expect(
    await dialog.findByRole("heading", {
      name: "Reduce duplicate logs for unsupported RPC requests",
    }),
  ).toBeVisible();
  expect(
    dialog.getByText(/repeated error logs overwhelmed the alert query/i),
  ).toBeVisible();
  expect(
    dialog.getByText(/check that a real error triggers an alert/i),
  ).toBeVisible();
  expect(dialog.getByText("Isolated Alpen replay")).toBeVisible();
  expect(dialog.getByText(revision.slice(0, 7))).toHaveAttribute(
    "title",
    revision,
  );

  await user.click(dialog.getByText("View exact code edits"));
  await user.click(dialog.getByText(edits[0].path));
  expect(dialog.getByText(edits[0].before)).toBeVisible();
  expect(
    dialog.getByText(edits[0].after, { normalizer: (text) => text }),
  ).toBeVisible();
  await user.click(dialog.getByRole("button", { name: "Approve change" }));
  expect(
    dialog.getByRole("region", { name: "Review your choice" }),
  ).toHaveFocus();
  await user.click(dialog.getByRole("button", { name: "Cancel" }));
  expect(
    fetch.mock.calls.some(([url]) => String(url).endsWith("/commit")),
  ).toBe(false);
});

it("links the approval view to Work without enabling its local Work controls", async () => {
  const session = await (await createPreviewApi().fetch("/api/session")).json();
  setup((path) =>
    path === "/api/session"
      ? json({
          ...session,
          operations: {
            ...session.operations,
            work: false,
            work_navigation: true,
          },
        })
      : undefined,
  );
  const nav = within(
    await screen.findByRole("navigation", { name: "Main views" }),
  );
  expect(nav.getByRole("link", { name: "Work" })).toHaveAttribute(
    "href",
    "/?view=work",
  );
  expect(nav.queryByRole("button", { name: "Work" })).toBeNull();
  expect(nav.queryByRole("link", { name: "Decisions" })).toBeNull();
});

it("keeps the native Work tab and links back to the approval view", async () => {
  const session = await (await createPreviewApi().fetch("/api/session")).json();
  setup((path) =>
    path === "/api/session"
      ? json({
          ...session,
          operations: {
            ...session.operations,
            work: true,
            decisions_navigation: true,
          },
        })
      : undefined,
  );
  const nav = within(
    await screen.findByRole("navigation", { name: "Main views" }),
  );
  expect(nav.getByRole("button", { name: "Work" })).toBeVisible();
  expect(nav.getByRole("link", { name: "Decisions" })).toHaveAttribute(
    "href",
    "/?home=decisions",
  );
});

it.each([
  { authorized: true, separateWorkHost: false },
  { authorized: false, separateWorkHost: false },
  { authorized: true, separateWorkHost: true },
  { authorized: false, separateWorkHost: true },
])(
  "opens only queued approvals (authorized=$authorized, separate Work host=$separateWorkHost)",
  async ({ authorized, separateWorkHost }) => {
    const initial = createPreviewApi();
    const session = await (await initial.fetch("/api/session")).json();
    const expected = initial.data.decisions[0];
    const id = authorized ? expected.decision_id : "another-review";
    window.history.replaceState(
      {},
      "",
      `/?home=decisions&approval=${encodeURIComponent(id)}`,
    );
    useUI.setState({ homeFilter: "decisions" });
    const { fetch } = setup((path) =>
      path === "/api/session"
        ? json({
            ...session,
            operations: {
              ...session.operations,
              work: false,
              ask: false,
              decision_commit: true,
              ...(separateWorkHost ? { work_navigation: true } : {}),
            },
          })
        : undefined,
    );
    await waitFor(() => expect(window.location.search).toBe("?home=decisions"));
    const nav = within(screen.getByRole("navigation", { name: "Main views" }));
    expect(nav.queryByRole("button", { name: "Work" })).toBeNull();
    if (!separateWorkHost)
      expect(nav.queryByRole("link", { name: "Work" })).toBeNull();
    expect(
      fetch.mock.calls.some(([url]) =>
        /^\/api\/work(?:\/|\?|$)/.test(String(url)),
      ),
    ).toBe(false);
    if (authorized) {
      const dialog = await screen.findByRole("dialog", {
        name: "Decision workspace",
      });
      expect(
        await within(dialog).findByRole("heading", { name: expected.question }),
      ).toBeVisible();
    } else {
      expect(
        screen.queryByRole("dialog", { name: "Decision workspace" }),
      ).toBeNull();
      expect(
        fetch.mock.calls.some(([url]) =>
          String(url).includes("another-review"),
        ),
      ).toBe(false);
    }
    expect(
      fetch.mock.calls.some(
        ([url, init]) =>
          init?.method === "POST" && String(url).endsWith("/commit"),
      ),
    ).toBe(false);
  },
);
