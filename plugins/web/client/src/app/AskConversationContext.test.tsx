import { findAskSurface } from "../test/askSurface";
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
import { beforeEach, afterEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { fixtureEvidence } from "../data/executiveFixture";
import { useUI } from "../state/ui";
import { createPreviewApi } from "../preview/api";

beforeEach(() => {
  window.history.replaceState({}, "", "/?view=company&goal=atlas");
  sessionStorage.clear();
  useUI.setState({
    section: "goals",
    selectedGoalId: "atlas",
    inspectorOpen: true,
    askOpen: false,
    utility: undefined,
  });
});
afterEach(() => vi.unstubAllGlobals());

it("sends readable prose and the depth preference through two actual follow-up submissions", async () => {
  const preview = createPreviewApi();
  preview.delay(0);
  let count = 0;
  const fetch = vi.fn(async (path: RequestInfo | URL, init?: RequestInit) => {
    if (String(path) !== "/api/ask" || init?.method !== "POST")
      return preview.fetch(path, init);
    const body = JSON.parse(String(init.body));
    const text =
      ++count === 1
        ? "An offer exists. " +
          "Prior detail. ".repeat(250) +
          " An active policy is not established."
        : "The records show an offer, not active insurance.";
    return new Response(
      JSON.stringify({
        conversation_id: `clarity-${count}`,
        query: body.message_text,
        status: "completed",
        goal_id: "atlas",
        answer_origin: "synthesis",
        semantic_calls: 1,
        answer:
          text + "\nCITATION_SERIALIZATION_DO_NOT_SEND\nINTERNAL_DIAGNOSTICS",
        coverage_statement: "INTERNAL_DIAGNOSTICS",
        segments: [
          {
            text,
            factual: true,
            citations: [
              {
                evidence_id: "original",
                document_title: "A lengthy source title",
              },
            ],
          },
        ],
      }),
      { status: 200, headers: { "Content-Type": "application/json" } },
    );
  });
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
  const user = userEvent.setup();
  await user.click(
    await screen.findByRole("button", { name: /Ask Fyralis about/ }),
  );
  let surface = await findAskSurface();
  for (const q of [
    "What is established about insurance?",
    "Explain it in two simple sentences.",
    "So are we insured?",
  ]) {
    fireEvent.change(
      within(surface).getByRole("textbox", { name: "Ask Fyralis" }),
      { target: { value: q } },
    );
    await user.click(
      within(surface).getByRole("button", { name: "Send to Fyralis" }),
    );
    surface = await findAskSurface();
    await within(surface).findByText(q, { selector: ".conversation-question" });
    await import("@testing-library/react").then(({ waitFor }) =>
      waitFor(() =>
        expect(within(surface).getByRole("textbox")).toHaveValue(""),
      ),
    );
  }
  const bodies = fetch.mock.calls
    .filter(([p]) => String(p) === "/api/ask")
    .map(([, init]) => JSON.parse(String(init?.body)));
  expect(bodies).toHaveLength(3);
  expect(bodies[1].thread_id).toBe(bodies[0].thread_id);
  expect(bodies[2].parent_request_id).toBe("clarity-2");
  expect(bodies[1].parent_request_id).toBe("clarity-1");
  for (const body of bodies.slice(1)) {
    expect(body.message_context).toBeUndefined();
    expect(body.question).not.toContain("CITATION_SERIALIZATION");
    expect(body.question).not.toContain("INTERNAL_DIAGNOSTICS");
  }
  expect(
    within(surface).getByText("An active policy is not established.", {
      exact: false,
    }),
  ).toBeVisible();
});

it("reopens each citation from a company Ask in the case that issued its original", async () => {
  const threadId = "morning-meeting";
  window.history.replaceState({}, "", "/?view=ask&thread=" + threadId);
  const preview = createPreviewApi();
  preview.delay(0);
  const citations = [
    {
      kind: "collections",
      artifact_id: "bank-allocations.csv",
      revision: 2,
      rows: [7],
      evidence_id: "bank-t940",
      scope: {
        case_id: "t940",
        subscription_id: "finance",
        snapshot_id: "dec7",
      },
    },
    {
      kind: "dispatch",
      artifact_id: "receiver-notes.csv",
      revision: 4,
      rows: [11],
      evidence_id: "note-w90",
      scope: {
        case_id: "w90",
        subscription_id: "dispatch",
        snapshot_id: "shift4",
      },
    },
  ];
  const answer = {
    conversation_id: "morning-answer",
    query: "What needs our attention?",
    mode: "quick_answer",
    status: "completed",
    goal_id: null,
    answer: "Cash and unsigned deliveries need attention.",
    workspace_sources: citations,
  };
  const requests: string[] = [];
  vi.stubGlobal("fetch", async (url: RequestInfo | URL, init?: RequestInit) => {
    const path = String(url);
    if (path === "/api/session") {
      const session = await (await preview.fetch(url, init)).json();
      return Response.json({
        ...session,
        operations: { ...session.operations, shaurya_workspace: true },
      });
    }
    if (path.split("?")[0] === "/api/ask/threads/" + threadId)
      return Response.json({
        thread_id: threadId,
        goal_id: null,
        title: answer.query,
        draft: "",
        draft_revision: 0,
        updated_at: "2026-12-07T12:00:00Z",
        messages: [answer],
      });
    if (path.endsWith("/work/staff-cases/workspace"))
      return Response.json({ workflows: [] });
    if (path.includes("/evidence/")) {
      requests.push(path);
      if (path.includes("/dispatch/cases/"))
        return Response.json({}, { status: 403 });
      return Response.json({
        ...fixtureEvidence["atlas-legal-review"],
        evidence_id: "bank-t940",
        source_locator: "workspace-artifact:bank:bank-allocations.csv:2",
        content:
          "bank-allocations.csv\nAccepted revision 2\n\nRow 7\nTamarind,T-940,TR-60,210000,NPR",
      });
    }
    return preview.fetch(url, init);
  });
  vi.stubGlobal(
    "EventSource",
    class extends EventTarget {
      close() {}
    },
  );
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <App />
    </QueryClientProvider>,
  );
  const user = userEvent.setup();
  const openBank = await screen.findByRole("button", {
    name: "Open bank-allocations.csv · Revision 2 · Rows 7",
  });
  await user.click(openBank);
  const bank = await screen.findByRole("dialog", { name: "Original source" });
  expect(
    await within(bank).findByText(/Tamarind,T-940,TR-60/, { selector: "p" }),
  ).toBeVisible();
  await user.click(within(bank).getByRole("button", { name: "Close source" }));
  await user.click(
    await screen.findByRole("button", {
      name: "Open receiver-notes.csv · Revision 4 · Rows 11",
    }),
  );
  const dispatch = await screen.findByRole("dialog", {
    name: "Original source",
  });
  expect(await within(dispatch).findByRole("alert")).toHaveTextContent(
    "not available with your current access",
  );
  expect(requests).toEqual([
    "/api/work/staff-cases/workspace/collections/cases/t940/evidence/bank-t940?subscription_id=finance&snapshot_id=dec7",
    "/api/work/staff-cases/workspace/dispatch/cases/w90/evidence/note-w90?subscription_id=dispatch&snapshot_id=shift4",
  ]);
});

it("returns from the brief's Ask source to the same answer across Close, Back and reload", async () => {
  window.history.pushState({}, "", "/?view=morning-brief");
  window.dispatchEvent(new PopStateEvent("popstate"));
  const preview = createPreviewApi();
  preview.delay(0);
  const question = "What should we discuss at this morning's meeting?";
  const responseText = "Tamarind has NPR 1,550,000 remaining overdue.";
  const source = {
    kind: "collections",
    artifact_id: "bank-allocations.csv",
    revision: 2,
    rows: [7],
    evidence_id: "bank-t940",
    scope: { case_id: "t940", subscription_id: "finance", snapshot_id: "dec7" },
  };
  let threadId: string | undefined;
  let savedAnswer: object | undefined;
  const fetched = vi.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
    const path = String(url);
    if (path === "/api/session") {
      const session = await (await preview.fetch(url, init)).json();
      return Response.json({
        ...session,
        operations: {
          ...session.operations,
          shaurya_workspace: true,
          shaurya_morning_brief: true,
        },
      });
    }
    if (path === "/api/ask" && init?.method === "POST") {
      const body = JSON.parse(String(init.body));
      threadId = body.thread_id;
      savedAnswer = {
        conversation_id: "morning-answer",
        thread_id: threadId,
        query: body.message_text,
        mode: "quick_answer",
        status: "completed",
        goal_id: null,
        answer: responseText,
        workspace_sources: [source],
      };
      return Response.json(savedAnswer);
    }
    if (savedAnswer && path.split("?")[0] === "/api/ask/threads/" + threadId)
      return Response.json({
        thread_id: threadId,
        goal_id: null,
        title: question,
        draft: "",
        draft_revision: 0,
        updated_at: "2026-12-07T12:00:00Z",
        messages: [savedAnswer],
      });
    if (path.endsWith("/work/staff-cases/workspace"))
      return Response.json({ workflows: [] });
    if (
      path.startsWith(
        "/api/work/staff-cases/workspace/collections/cases/t940/evidence/bank-t940?",
      )
    )
      return Response.json({
        ...fixtureEvidence["atlas-legal-review"],
        evidence_id: source.evidence_id,
        source_locator: "workspace-artifact:bank:bank-allocations.csv:2",
        content:
          "bank-allocations.csv\nAccepted revision 2\n\nRow 7\nTamarind,T-940,TR-60,210000,NPR",
      });
    return preview.fetch(url, init);
  });
  vi.stubGlobal("fetch", fetched);
  vi.stubGlobal(
    "EventSource",
    class extends EventTarget {
      close() {}
    },
  );
  const mount = () =>
    render(
      <QueryClientProvider
        client={
          new QueryClient({ defaultOptions: { queries: { retry: false } } })
        }
      >
        <App />
      </QueryClientProvider>,
    );
  const first = mount();
  const user = userEvent.setup();
  await screen.findByRole("main", { name: "Morning brief" });
  await user.click(screen.getByRole("button", { name: /^Ask Fyralis/ }));
  const composer = await findAskSurface();
  fireEvent.change(
    within(composer).getByRole("textbox", { name: "Ask Fyralis" }),
    { target: { value: question } },
  );
  await user.click(
    within(composer).getByRole("button", { name: "Send to Fyralis" }),
  );

  const openSource = async () => {
    await user.click(
      await screen.findByRole("button", {
        name: "Open bank-allocations.csv · Revision 2 · Rows 7",
      }),
    );
    const dialog = await screen.findByRole("dialog", {
      name: "Original source",
    });
    expect(
      await within(dialog).findByText(/TR-60/, { selector: "p" }),
    ).toBeVisible();
    return dialog;
  };
  await screen.findByText(responseText);
  expect(threadId).toBeTruthy();
  const bookmarked = window.location.search;
  expect(bookmarked).toBe("?view=morning-brief&thread=" + threadId);
  const dialog = await openSource();
  await user.click(
    within(dialog).getByRole("button", { name: "Close source" }),
  );
  await waitFor(() => expect(window.location.search).toBe(bookmarked));
  expect(screen.getByText(responseText)).toBeVisible();
  expect(screen.queryByRole("dialog", { name: "Original source" })).toBeNull();

  await openSource();
  await act(async () => {
    window.history.back();
    await waitFor(() => expect(window.location.search).toBe(bookmarked));
  });
  expect(screen.getByText(responseText)).toBeVisible();
  expect(screen.queryByRole("dialog", { name: "Original source" })).toBeNull();

  first.unmount();
  mount();
  expect(await screen.findByText(responseText)).toBeVisible();
  await user.click(screen.getByRole("link", { name: "Fyralis home" }));
  expect(window.location.search).toBe("?view=morning-brief");
  expect(
    await screen.findByRole("main", { name: "Morning brief" }),
  ).toBeVisible();
  expect(screen.queryByText(responseText)).toBeNull();
  expect(
    fetched.mock.calls.filter(
      ([url, init]) => String(url) === "/api/ask" && init?.method === "POST",
    ),
  ).toHaveLength(1);
});

it("opens a saved native citation and offers the exact accepted revision download", async () => {
  const thread = "finance-sources";
  const request = "product-ask:finance-source";
  const evidence = "aging-original";
  window.history.replaceState({}, "", "/?view=ask&thread=" + thread);
  const preview = createPreviewApi();
  preview.delay(0);
  const artifact = {
    resource_id: "aging",
    artifact_id: "aged-bills.csv",
    logical_revision: 3,
    byte_count: 82,
    sha256: "a".repeat(64),
    media_type: "text/csv",
    evidence_id: evidence,
  };
  const sourcePath = `/api/ask/${encodeURIComponent(request)}/evidence/${evidence}`;
  const downloadPath =
    "/api/artifacts/aging/aged-bills.csv?revision=3&download=1";
  const requests: string[] = [];
  vi.stubGlobal("fetch", async (url: RequestInfo | URL, init?: RequestInit) => {
    const path = String(url);
    if (path === "/api/session") {
      const session = await (await preview.fetch(url, init)).json();
      return Response.json({
        ...session,
        operations: { ...session.operations, shaurya_workspace: true },
      });
    }
    if (path.split("?")[0] === "/api/ask/threads/" + thread) {
      return Response.json({
        thread_id: thread,
        goal_id: null,
        title: "Original aging export",
        draft: "",
        draft_revision: 0,
        updated_at: "2026-12-12T12:00:00Z",
        messages: [
          {
            conversation_id: request,
            query: "Show the source for the aging export.",
            mode: "quick_answer",
            status: "completed",
            goal_id: null,
            answer: "Finance's accepted aging export.",
            segments: [
              {
                text: "Finance's accepted aging export.",
                factual: true,
                citations: [
                  {
                    evidence_id: evidence,
                    document_title: "Aging export",
                    source_locator: "workspace-artifact:aging:aged-bills.csv:3",
                  },
                ],
              },
            ],
          },
        ],
      });
    }
    if (path.endsWith("/work/staff-cases/workspace"))
      return Response.json({ workflows: [] });
    if (path === sourcePath) {
      requests.push(path);
      return Response.json({
        ...fixtureEvidence["atlas-legal-review"],
        evidence_id: evidence,
        artifact,
        source_locator: "workspace-artifact:aging:aged-bills.csv:3",
        content: "Accepted original · Revision 3",
      });
    }
    if (path === downloadPath) {
      requests.push(path);
      return new Response("account,bill\nTamarind,T-940\n", {
        headers: { "Content-Type": "text/csv" },
      });
    }
    return preview.fetch(url, init);
  });
  vi.stubGlobal(
    "EventSource",
    class extends EventTarget {
      close() {}
    },
  );
  vi.stubGlobal(
    "URL",
    class extends URL {
      static createObjectURL = vi.fn(() => "blob:accepted-aging");
      static revokeObjectURL = vi.fn();
    },
  );
  const click = vi
    .spyOn(HTMLAnchorElement.prototype, "click")
    .mockImplementation(() => {});
  try {
    const client = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    render(
      <QueryClientProvider client={client}>
        <App />
      </QueryClientProvider>,
    );
    const user = userEvent.setup();
    await user.click(await screen.findByText("How we know · 1 source"));
    await user.click(
      await screen.findByRole("button", { name: "Read original source ↗" }),
    );
    const dialog = await screen.findByRole("dialog", {
      name: "Original source",
    });
    expect(
      await within(dialog).findByRole("heading", {
        name: artifact.artifact_id,
      }),
    ).toBeVisible();
    expect(within(dialog).queryByText("Exact original text")).toBeNull();
    expect(
      new URLSearchParams(window.location.search).get("sourceAskRequest"),
    ).toBe(request);
    const download = within(dialog).getByRole("button", {
      name: "Download original · Revision 3",
    });
    await user.click(download);
    expect(requests).toEqual([sourcePath, downloadPath]);
    expect(click).toHaveBeenCalledOnce();
  } finally {
    click.mockRestore();
  }
});
