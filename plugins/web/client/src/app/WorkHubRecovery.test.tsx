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
import { api } from "../api/client";
import type { WorkFrame } from "../model";
import { createPreviewApi } from "../preview/api";
import { useUI } from "../state/ui";
import { App } from "./App";

vi.setConfig({ testTimeout: 15000 });

beforeEach(() => {
  window.history.replaceState({}, "", "/?view=work");
  sessionStorage.clear();
  useUI.setState({
    section: "work",
    homeFilter: "all",
    selectedGoalId: undefined,
    selectedWorkId: undefined,
    workResource: undefined,
    inspectorOpen: false,
    askOpen: false,
    utility: undefined,
  });
});
afterEach(() => vi.unstubAllGlobals());

async function workspace(
  handle?: (
    path: string,
    init?: RequestInit,
  ) =>
    | { body: unknown; status?: number }
    | undefined
    | Promise<{ body: unknown; status?: number } | undefined>,
  staleTime = 0,
) {
  const preview = createPreviewApi();
  preview.delay(0);
  let person = "alice";
  let context = "alice-0";
  let expired = false;
  let serial = 0;
  const response = (body: unknown, status = 200) =>
    new Response(JSON.stringify(body), {
      status,
      headers: {
        "Content-Type": "application/json",
        "X-Fyralis-Session-Context": context,
      },
    });
  const fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const path = String(input);
    const method = init?.method ?? "GET";
    if (path === "/api/session") {
      if (method === "DELETE") {
        expired = true;
        return response({ authenticated: false });
      }
      if (method === "POST") {
        person = new Headers(init?.headers)
          .get("Authorization")
          ?.includes("bob")
          ? "bob"
          : "alice";
        context = `${person}-${++serial}`;
        expired = false;
      }
      if (expired) return response({ error: "authentication_required" }, 401);
      const original = await (await preview.fetch(input, init)).json();
      return response({
        ...original,
        actor_object_id: person,
        identity: {
          tenant_id: "test",
          principal_id: person,
          actor_object_id: person,
          policy_revision: "1",
        },
        context_required: true,
        session_context: context,
        operations: { ...original.operations, work: true },
      });
    }
    if (
      expired ||
      new Headers(init?.headers).get("X-Fyralis-Session-Context") !== context
    )
      return response({ error: "session_changed" }, 401);
    const handled = await handle?.(path, init);
    if (handled) return response(handled.body, handled.status);
    if (path === "/api/work/context")
      return response({
        actor_object_id: person,
        provider_object_id: "company",
        workspace_ids: ["company-files"],
      });
    if (path.startsWith("/api/work?"))
      return response({ items: [], next_cursor: null });
    if (path === "/api/work/tools")
      return response({
        tools: [
          {
            tool: { tool_id: "artifact.list", version: 1 },
            description: "List permitted files",
            effect: "read",
            input_schema_json: "{}",
            output_schema_json: "{}",
          },
        ],
      });
    if (path.startsWith("/api/artifacts?"))
      return response({
        index: {
          resource_id: "company-files",
          artifacts: [
            {
              resource_id: "company-files",
              artifact_id: "example.csv",
              logical_revision: 1,
              sha256: "a".repeat(64),
              media_type: "text/csv",
              byte_count: 8,
            },
          ],
          next_offset: null,
          complete: true,
        },
      });
    const original = await preview.fetch(input, init);
    const headers = new Headers(original.headers);
    headers.set("X-Fyralis-Session-Context", context);
    return new Response(await original.text(), {
      status: original.status,
      headers,
    });
  });
  vi.stubGlobal("fetch", fetch);
  // Bind this test session before mounting the shared module-level client.
  await api.login("alice");
  const client = new QueryClient({
    defaultOptions: {
      queries: { retry: false, staleTime },
      mutations: { retry: false },
    },
  });
  render(
    <QueryClientProvider client={client}>
      <App />
    </QueryClientProvider>,
  );
  const user = userEvent.setup();
  return {
    client,
    fetch,
    user,
    expire: async () => {
      expired = true;
      await act(async () => {
        await expect(api.company()).rejects.toMatchObject({ status: 401 });
      });
      await screen.findByRole("heading", { name: "Open Fyralis" });
    },
    signIn: async (key: string) => {
      fireEvent.change(screen.getByLabelText("Operator access secret"), {
        target: { value: key },
      });
      await user.click(screen.getByRole("button", { name: "Continue" }));
    },
  };
}

const teachingText = [
  ["What work does this apply to?", "Only supplier exceptions"],
  ["What did you do?", "Compared the exact current source"],
  ["Why this method?", "Keep uncertain deliveries explicit"],
  ["Explain the example", "Alice's detailed private company practice"],
  ["Earlier demonstration to correct (optional)", "earlier-demo"],
  ["What needs correcting?", "Keep its original date and scope"],
] as const;

async function openResource(name: string) {
  if (!screen.queryByRole("navigation", { name: "Work resources" }))
    fireEvent.click(
      await screen.findByRole("link", { name: "Work resources" }),
    );
  fireEvent.click(await screen.findByRole("link", { name }));
}

async function showTeaching() {
  await openResource("Teach a method");
  const summary = await screen.findByText("Import a walkthrough", {
    exact: true,
  });
  if (!summary.closest("details")!.open) fireEvent.click(summary);
}

async function openTeaching() {
  await showTeaching();
  fireEvent.click(screen.getByRole("button", { name: "Start teaching" }));
  fireEvent.click(screen.getByRole("button", { name: "Stop recording" }));
  await screen.findByRole("textbox", { name: "Explain the example" });
}

it("restores exact Work teaching, selected examples, comparison and tool writing after same-person expiry without dispatch", async () => {
  const app = await workspace();
  await openTeaching();
  for (const [label, value] of teachingText)
    fireEvent.change(screen.getByLabelText(label), { target: { value } });
  fireEvent.click(
    screen.getByRole("checkbox", { name: "Include example.csv, revision 1" }),
  );
  await openResource("Compare methods");
  fireEvent.change(screen.getByLabelText("Installed comparison"), {
    target: { value: "reviewed-evaluation" },
  });
  await openResource("Run a tool");
  fireEvent.change(await screen.findByRole("combobox", { name: "Operation" }), {
    target: { value: "artifact.list@1" },
  });
  fireEvent.change(screen.getByLabelText("Arguments"), {
    target: { value: '{"resource_id":"company-files","note":"private"}' },
  });
  await app.expire();
  await app.signIn("alice");
  await openResource("Run a tool");
  expect(await screen.findByLabelText("Arguments")).toHaveValue(
    '{"resource_id":"company-files","note":"private"}',
  );
  expect(screen.getByRole("combobox", { name: "Operation" })).toHaveValue(
    "artifact.list@1",
  );
  await openResource("Compare methods");
  expect(await screen.findByLabelText("Installed comparison")).toHaveValue(
    "reviewed-evaluation",
  );
  await showTeaching();
  await waitFor(() =>
    expect(screen.getByLabelText("Explain the example")).toHaveValue(
      teachingText[3][1],
    ),
  );
  for (const [label, value] of teachingText)
    expect(screen.getByLabelText(label)).toHaveValue(value);
  expect(
    screen.getByRole("checkbox", { name: "Include example.csv, revision 1" }),
  ).toBeChecked();
  expect(screen.getByRole("button", { name: "Unsent writing" })).toBeVisible();
  expect(
    app.fetch.mock.calls.filter(
      ([path, init]) => init?.method === "POST" && path !== "/api/session",
    ),
  ).toHaveLength(0);
}, 15000);

it("guards sign-out and resumes the exact Work field from Home without sending it", async () => {
  const app = await workspace();
  await openTeaching();
  fireEvent.change(screen.getByLabelText("Explain the example"), {
    target: { value: teachingText[3][1] },
  });
  await app.user.click(
    screen.getByText("Account", { selector: ".account-label" }),
  );
  await app.user.click(screen.getByRole("button", { name: "Sign out" }));
  expect(
    await screen.findByRole("dialog", { name: "Unsent drafts" }),
  ).toBeVisible();
  expect(
    app.fetch.mock.calls.filter(([, init]) => init?.method === "DELETE"),
  ).toHaveLength(0);
  await app.user.click(screen.getByRole("button", { name: "Keep working" }));
  expect(screen.getByLabelText("Explain the example")).toHaveValue(
    teachingText[3][1],
  );
  await app.user.click(screen.getByRole("button", { name: "Today" }));
  await app.user.click(screen.getByRole("button", { name: "Unsent writing" }));
  const recovery = await screen.findByRole("dialog", {
    name: "Unsent writing",
  });
  expect(
    within(recovery).getByLabelText(
      "Saved writing: Work · teaching, tools and comparisons",
    ),
  ).toHaveValue(`Explain the example\n${teachingText[3][1]}`);
  await app.user.click(
    within(recovery).getByRole("button", { name: "Resume Work writing" }),
  );
  await waitFor(() =>
    expect(screen.getByLabelText("Explain the example")).toHaveFocus(),
  );
  expect(screen.getByLabelText("Explain the example")).toHaveValue(
    teachingText[3][1],
  );
  expect(
    app.fetch.mock.calls.filter(
      ([path, init]) => init?.method === "POST" && path !== "/api/session",
    ),
  ).toHaveLength(0);
});

it("rereads fresh-cached Home attention immediately after an acknowledged Work reply and preserves another wait", async () => {
  let owned = {
    ...waiting,
    request: { ...waiting.request, outcome: "Review packet A" },
  };
  const unrelated: WorkFrame = {
    ...waiting,
    request: { command_id: "packet-b", outcome: "Review packet B" },
    wait: {
      key: "reviewer-b",
      question: "Who should review packet B?",
      reason: "human_decision",
    },
  };
  const app = await workspace((path, init) => {
    if (path.startsWith("/api/work?"))
      return {
        body: {
          items: path.includes("needs_attention")
            ? []
            : [owned, unrelated].filter(
                (work) =>
                  !path.includes("waiting") || work.status === "waiting",
              ),
          next_cursor: null,
        },
      };
    if (path === "/api/work/packet-review") return { body: { work: owned } };
    if (path === "/api/work/packet-review/control") {
      owned = { ...owned, status: "completed", wait: null, version: 4 };
      return { body: { work: owned } };
    }
  }, 60000);
  await app.user.click(await screen.findByRole("button", { name: "Today" }));
  const attention = await screen.findByRole("region", {
    name: "Work needing your input",
  });
  const homeOwned = await within(attention).findByRole("button", {
    name: /Review packet A.*Who should review packet A/,
  });
  expect(
    within(attention).getByRole("button", { name: /Review packet B/ }),
  ).toBeVisible();
  expect(
    app.client.getQueryState(["work-attention", "alice", "waiting"])
      ?.isInvalidated,
  ).toBe(false);
  const readsBefore = app.fetch.mock.calls.filter(([path]) =>
    String(path).includes("/api/work?status=waiting"),
  ).length;
  await app.user.click(homeOwned);
  const selected = await screen.findByRole("region", { name: "Selected work" });
  fireEvent.change(within(selected).getByLabelText("Your reply"), {
    target: { value: "Mira should review packet A." },
  });
  await app.user.click(
    within(selected).getByRole("button", { name: "Send reply" }),
  );
  await within(selected).findByText("completed");
  await app.user.click(screen.getByRole("button", { name: "Today" }));
  const returned = await screen.findByRole("region", {
    name: "Work needing your input",
  });
  await waitFor(() =>
    expect(
      within(returned).queryByRole("button", { name: /Review packet A/ }),
    ).not.toBeInTheDocument(),
  );
  expect(
    within(returned).getByRole("button", { name: /Review packet B/ }),
  ).toBeVisible();
  expect(
    app.fetch.mock.calls.filter(([path]) =>
      String(path).includes("/api/work?status=waiting"),
    ).length,
  ).toBeGreaterThan(readsBefore);
});

it("rereads active Home attention when a Work reply is acknowledged after returning Home", async () => {
  let owned: WorkFrame = waiting;
  const unrelated: WorkFrame = {
    ...waiting,
    request: { command_id: "packet-b", outcome: "Review packet B" },
    wait: {
      key: "reviewer-b",
      question: "Who should review packet B?",
      reason: "human_decision",
    },
  };
  let release!: () => void;
  const held = new Promise<void>((resolve) => {
    release = resolve;
  });
  const app = await workspace(async (path, init) => {
    if (path.startsWith("/api/work?"))
      return {
        body: {
          items: path.includes("needs_attention")
            ? []
            : [owned, unrelated].filter(
                (work) =>
                  !path.includes("waiting") || work.status === "waiting",
              ),
          next_cursor: null,
        },
      };
    if (path === "/api/work/packet-review") return { body: { work: owned } };
    if (path === "/api/work/packet-review/control" && init?.method === "POST") {
      await held;
      owned = { ...owned, status: "completed", wait: null, version: 4 };
      return { body: { work: owned } };
    }
  }, 60000);
  await app.user.click(await screen.findByRole("button", { name: "Today" }));
  const attention = await screen.findByRole("region", {
    name: "Work needing your input",
  });
  await app.user.click(
    await within(attention).findByRole("button", {
      name: /Review packet A.*Who should review packet A/,
    }),
  );
  const selected = await screen.findByRole("region", { name: "Selected work" });
  fireEvent.change(within(selected).getByLabelText("Your reply"), {
    target: { value: "Mira should review packet A." },
  });
  await app.user.click(
    within(selected).getByRole("button", { name: "Send reply" }),
  );
  await waitFor(() =>
    expect(
      app.fetch.mock.calls.some(
        ([path]) => path === "/api/work/packet-review/control",
      ),
    ).toBe(true),
  );
  await app.user.click(screen.getByRole("button", { name: "Today" }));
  const returned = await screen.findByRole("region", {
    name: "Work needing your input",
  });
  expect(
    await within(returned).findByRole("button", { name: /Review packet A/ }),
  ).toBeVisible();
  await waitFor(() =>
    expect(app.client.isFetching({ queryKey: ["work-attention"] })).toBe(0),
  );
  const readsBefore = app.fetch.mock.calls.filter(([path]) =>
    String(path).includes("/api/work?status=waiting"),
  ).length;
  await act(async () => {
    release();
  });
  await waitFor(() =>
    expect(
      within(returned).queryByRole("button", { name: /Review packet A/ }),
    ).not.toBeInTheDocument(),
  );
  expect(
    within(returned).getByRole("button", { name: /Review packet B/ }),
  ).toBeVisible();
  expect(
    app.fetch.mock.calls.filter(([path]) =>
      String(path).includes("/api/work?status=waiting"),
    ).length,
  ).toBeGreaterThan(readsBefore);
});

it("keeps Work writing private across a different-person sign-in and discards only on explicit agreement", async () => {
  const app = await workspace();
  await openTeaching();
  fireEvent.change(screen.getByLabelText("Explain the example"), {
    target: { value: teachingText[3][1] },
  });
  await app.expire();
  await app.signIn("bob");
  await screen.findByRole("heading", { name: "Sign in as another person?" });
  expect(
    screen.queryByDisplayValue(teachingText[3][1]),
  ).not.toBeInTheDocument();
  await app.user.click(screen.getByRole("button", { name: "Cancel sign-in" }));
  await screen.findByRole("heading", { name: "Open Fyralis" });
  await app.signIn("alice");
  await waitFor(() =>
    expect(screen.getByLabelText("Explain the example")).toHaveValue(
      teachingText[3][1],
    ),
  );
  await app.expire();
  await app.signIn("bob");
  await app.user.click(
    await screen.findByRole("button", { name: "Discard writing and continue" }),
  );
  await app.user.click(await screen.findByRole("button", { name: "Work" }));
  await openTeaching();
  expect(screen.getByLabelText("Explain the example")).toHaveValue("");
  expect(
    screen.queryByRole("button", { name: "Unsent writing" }),
  ).not.toBeInTheDocument();
});

it("retains an uncertain teaching capture for an explicit same-command retry after sign-in", async () => {
  const captures: unknown[] = [];
  const app = await workspace((path, init) => {
    if (path !== "/api/demonstrations/capture") return;
    captures.push(JSON.parse(String(init?.body)));
    return captures.length === 1
      ? { body: { error: "capture_unconfirmed" }, status: 503 }
      : {
          body: { evidence_id: "saved-example", status: "saved_for_learning" },
        };
  });
  await openTeaching();
  for (const [label, value] of teachingText)
    fireEvent.change(screen.getByLabelText(label), { target: { value } });
  fireEvent.click(
    screen.getByRole("checkbox", { name: "Include example.csv, revision 1" }),
  );
  await app.user.click(
    screen.getByRole("button", { name: "Save demonstration" }),
  );
  await screen.findByRole("button", { name: "Retry the same capture" });
  expect(captures).toHaveLength(1);
  await app.expire();
  await app.signIn("alice");
  await screen.findByRole("button", { name: "Retry the same capture" });
  expect(captures).toHaveLength(1);
  await app.user.click(
    screen.getByRole("button", { name: "Retry the same capture" }),
  );
  await screen.findByText("saved-example");
  expect(captures).toHaveLength(2);
  expect(captures[1]).toEqual(captures[0]);
  expect(captures[1]).toMatchObject({
    narration: teachingText[3][1],
    correction: teachingText[5][1],
    corrects_evidence_id: "earlier-demo",
    steps: [
      expect.objectContaining({
        action: teachingText[1][1],
        rationale: teachingText[2][1],
      }),
    ],
  });
  expect(
    screen.queryByRole("button", { name: "Unsent writing" }),
  ).not.toBeInTheDocument();
});

const waiting: WorkFrame = {
  request: { command_id: "packet-review", outcome: "Review packet A" },
  version: 3,
  status: "waiting",
  wait: {
    key: "reviewer",
    question: "Who should review packet A?",
    reason: "human_decision",
  },
  pending: null,
  messages: [],
  results: [],
};

it("retains an uncertain tool's reconciliation mode across same-person reauthentication", async () => {
  const invocations: Record<string, unknown>[] = [];
  const app = await workspace((path, init) => {
    if (path !== "/api/work/tools/invoke") return;
    const body = JSON.parse(String(init?.body));
    invocations.push(body);
    return {
      body: {
        result: {
          command_id: body.command_id,
          tool: body.tool,
          status: invocations.length === 1 ? "uncertain" : "completed",
          feedback: null,
          data_json: "{}",
        },
      },
    };
  });
  await openResource("Run a tool");
  fireEvent.change(await screen.findByRole("combobox", { name: "Operation" }), {
    target: { value: "artifact.list@1" },
  });
  fireEvent.change(screen.getByLabelText("Arguments"), {
    target: { value: '{"resource_id":"company-files"}' },
  });
  await app.user.click(
    screen.getByRole("button", { name: "Run permitted operation" }),
  );
  await screen.findByRole("button", {
    name: "Reconcile the uncertain operation",
  });
  await app.expire();
  await app.signIn("alice");
  const reconcile = await screen.findByRole("button", {
    name: "Reconcile the uncertain operation",
  });
  expect(invocations).toHaveLength(1);
  await app.user.click(reconcile);
  await waitFor(() =>
    expect(
      screen.queryByRole("button", {
        name: "Reconcile the uncertain operation",
      }),
    ).not.toBeInTheDocument(),
  );
  expect(invocations).toEqual([
    expect.not.objectContaining({ reconcile: true }),
    { ...invocations[0], reconcile: true },
  ]);
  expect(
    screen.queryByRole("button", { name: "Unsent writing" }),
  ).not.toBeInTheDocument();
});

it("sends a text-only human answer through the current wait without requiring an upload", async () => {
  let work = waiting;
  const replies: unknown[] = [];
  const app = await workspace((path, init) => {
    if (path.startsWith("/api/work?"))
      return { body: { items: [work], next_cursor: null } };
    if (path === "/api/work/packet-review") return { body: { work } };
    if (path === "/api/work/packet-review/control") {
      replies.push(JSON.parse(String(init?.body)));
      work = { ...work, status: "completed", wait: null, version: 4 };
      return { body: { work } };
    }
  });
  await app.user.click(
    await screen.findByRole("button", { name: /Review packet A · waiting/ }),
  );
  const selected = screen.getByRole("region", { name: "Selected work" });
  const reply = within(selected).getByLabelText("Your reply");
  const optionalFiles = within(selected)
    .getByText("Add a file if needed")
    .closest("details")!;
  expect(optionalFiles.open).toBe(false);
  expect(
    reply.compareDocumentPosition(optionalFiles) &
      Node.DOCUMENT_POSITION_FOLLOWING,
  ).toBeTruthy();
  expect(
    within(selected).queryByText(/Save the requested file here/),
  ).not.toBeInTheDocument();
  fireEvent.change(reply, {
    target: { value: "Mira should review packet A." },
  });
  await app.user.click(
    within(selected).getByRole("button", { name: "Send reply" }),
  );
  await within(selected).findByText("completed");
  expect(replies).toEqual([
    expect.objectContaining({
      kind: "reply",
      expected_version: 3,
      wait_key: "reviewer",
      message: "Mira should review packet A.",
    }),
  ]);
  expect(
    app.fetch.mock.calls.filter(
      ([path, init]) => path === "/api/artifacts" && init?.method === "POST",
    ),
  ).toHaveLength(0);
});

it("keeps an explicitly requested original file available as an optional reply attachment", async () => {
  let work: WorkFrame = {
    ...waiting,
    wait: {
      ...waiting.wait!,
      question: "Who should review packet A? Please include the original CSV.",
    },
  };
  const uploads: unknown[] = [];
  const replies: unknown[] = [];
  const ref = {
    resource_id: "company-files",
    artifact_id: "example.csv",
    logical_revision: 1,
    sha256: "a".repeat(64),
    media_type: "text/csv",
    byte_count: 8,
  };
  const app = await workspace((path, init) => {
    if (path.startsWith("/api/work?"))
      return { body: { items: [work], next_cursor: null } };
    if (path === "/api/work/packet-review") return { body: { work } };
    if (path === "/api/artifacts/company-files/example.csv")
      return { body: { preview: { ref } } };
    if (path === "/api/artifacts" && init?.method === "POST") {
      uploads.push(JSON.parse(String(init.body)));
      return { body: { artifact: { ...ref, logical_revision: 2 } } };
    }
    if (path === "/api/work/packet-review/control") {
      replies.push(JSON.parse(String(init?.body)));
      work = {
        ...work,
        status: "completed",
        wait: null,
        version: 4,
      };
      return { body: { work } };
    }
  });
  await app.user.click(
    await screen.findByRole("button", { name: /Review packet A · waiting/ }),
  );
  const selected = screen.getByRole("region", { name: "Selected work" });
  await app.user.click(within(selected).getByText("Add a file if needed"));
  const file = new File(["original"], "example.csv", { type: "text/csv" });
  Object.defineProperty(file, "arrayBuffer", {
    value: async () => new TextEncoder().encode("original").buffer,
  });
  fireEvent.change(within(selected).getByLabelText(/Upload original file/), {
    target: { files: [file] },
  });
  await within(selected).findByText("File saved with its native receipt.");
  expect(uploads).toEqual([
    expect.objectContaining({
      resource_id: "company-files",
      artifact_id: "example.csv",
      expected_revision: 1,
      data_base64: "b3JpZ2luYWw=",
    }),
  ]);
  expect(replies).toHaveLength(0);
  fireEvent.change(within(selected).getByLabelText("Your reply"), {
    target: { value: "Mira. Original: company-files/example.csv revision 2." },
  });
  await app.user.click(
    within(selected).getByRole("button", { name: "Send reply" }),
  );
  await within(selected).findByText("completed");
  expect(replies).toEqual([
    expect.objectContaining({
      wait_key: "reviewer",
      expected_version: 3,
      message: "Mira. Original: company-files/example.csv revision 2.",
    }),
  ]);
});
