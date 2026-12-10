import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import type { OperationRequest } from "../api/capabilityRequests";
import { CapabilityRequests } from "./CapabilityRequests";
import { GoalDraftProvider, useDraftRecovery } from "./GoalDrafts";
import { DraftRecovery } from "./DraftRecovery";
import { App } from "./App";
import { api } from "../api/client";
import { createPreviewApi } from "../preview/api";
import { founder } from "../preview/scenario";
import { useUI } from "../state/ui";

vi.mock("./WorkReceipt", () => ({
  WorkReceipt: () => <p>Native work receipt</p>,
}));
const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
const deferred = <T,>() => {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((done) => {
    resolve = done;
  });
  return { promise, resolve };
};
const record = (id: string): OperationRequest => ({
  request_id: id,
  version: 1,
  status: "in_progress",
  requester_object_id: "actor",
  created_at: "2026-11-08T00:00:00Z",
  evidence_ids: [`source-${id}`],
  commitment: {
    promised_by: "2026-11-10T00:00:00Z",
    actor_object_id: "actor",
    reservation_reference: `reservation-${id}`,
  },
  terms: {
    capability: { capability_id: "method", version: 1 },
    provider_object_id: "company",
    outcome: `Request ${id}`,
    quantity: "1",
    unit: "packet",
    destination: "local",
    specification: `Specification ${id}`,
    deliver_by: "2026-11-10T00:00:00Z",
    acceptance_criteria: ["Review complete"],
  },
});
beforeEach(() => {
  sessionStorage.clear();
  HTMLElement.prototype.scrollIntoView = vi.fn();
});
afterEach(() => vi.unstubAllGlobals());
function setup(
  override?: (
    path: string,
    init?: RequestInit,
  ) => Response | Promise<Response> | undefined,
) {
  const records = [record("A"), record("B")];
  const context = {
    roles: ["request", "execute"],
    actor_object_id: "actor",
    actor_name: "Alex",
    resources: [],
  };
  const fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const path = String(input),
      result = override?.(path, init);
    if (result) return result;
    if (path.includes("/capabilities?"))
      return json({
        items: [
          {
            record: {
              capability_id: "method",
              version: 1,
              status: "active",
              definition: { name: "Packet method" },
            },
            needs_review: false,
          },
        ],
      });
    for (const request of records) {
      const root = `/api/capability-requests/${request.request_id}`;
      if (path === root)
        return json({
          ...context,
          request,
          names: {},
          sources: [
            {
              evidence_id: `source-${request.request_id}`,
              label: `Read source ${request.request_id}`,
            },
          ],
          work_available: true,
          work: [
            {
              request: {
                command_id: `work-${request.request_id}`,
                outcome: "Review packet",
              },
              status: "waiting",
              version: 1,
              wait: null,
              pending: null,
              messages: [],
              results: [],
              inputs: [
                {
                  kind: "evidence",
                  reference: `captured-${request.request_id}`,
                },
              ],
            },
          ],
        });
      if (
        path.includes(`${root}/evidence?`) ||
        path.includes(`${root}/work-evidence?`)
      )
        return json({
          content: `Source content ${request.request_id}`,
          source_locator: `request-${request.request_id}`,
          recorded_at: "2026-11-08T00:00:00Z",
        });
      if (path === `${root}/history`)
        return json({
          items: [{ ...request, version: request.request_id === "A" ? 8 : 9 }],
        });
      if (path === `${root}/work`)
        return json({ request, work: { request: { command_id: "started" } } });
      if (path === `${root}/commands`)
        return json({ request, replayed: false });
    }
    return json({ ...context, items: records });
  });
  vi.stubGlobal("fetch", fetch);
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  function Recovery() {
    const { entries } = useDraftRecovery();
    return (
      <aside aria-label="Recovery entries">
        {entries.map(([key, draft]) => (
          <p key={key}>{draft.recovery?.content}</p>
        ))}
      </aside>
    );
  }
  const ui = (
    mounted = true,
    openRequest?: { providerId: string; requestId: string; request: number },
    onOpenRequestHandled?: (request: number) => void,
    recovering = false,
    resumeWritingRequest?: number,
  ) => (
    <QueryClientProvider client={client}>
      <GoalDraftProvider>
        {mounted && (
          <CapabilityRequests
            providers={[{ object_id: "company", name: "Company" }]}
            actor="actor"
            openRequest={openRequest}
            onOpenRequestHandled={onOpenRequestHandled}
            resumeWritingRequest={resumeWritingRequest}
          />
        )}
        <Recovery />
        {recovering && (
          <DraftRecovery onClose={() => {}} onOpenGoal={() => {}} />
        )}
      </GoalDraftProvider>
    </QueryClientProvider>
  );
  const view = render(ui());
  return { fetch, client, records, view, ui, user: userEvent.setup() };
}
async function select(id: string) {
  await userEvent
    .setup()
    .click(
      await screen.findByRole("button", { name: new RegExp(`Request ${id}`) }),
    );
  return screen.findByRole("heading", { name: `Request ${id}` });
}
async function read(kind: "original" | "work" | "history", id: string) {
  if (kind === "work")
    return userEvent
      .setup()
      .click(screen.getByRole("button", { name: "Read captured original 1" }));
  const details = screen
    .getByText("Original evidence and history")
    .closest("details")!;
  if (!details.open)
    await userEvent
      .setup()
      .click(screen.getByText("Original evidence and history"));
  await userEvent.setup().click(
    screen.getByRole("button", {
      name: kind === "history" ? "Read version history" : `Read source ${id}`,
    }),
  );
}

it.each(["original", "work", "history"] as const)(
  "discards a late %s read after switching Request and then reads the new Request successfully",
  async (kind) => {
    const late = deferred<Response>();
    setup((path) =>
      path.startsWith(
        `/api/capability-requests/A/${kind === "original" ? "evidence?" : kind === "work" ? "work-evidence?" : "history"}`,
      )
        ? late.promise
        : undefined,
    );
    await select("A");
    await read(kind, "A");
    await select("B");
    await act(async () =>
      late.resolve(
        kind === "history"
          ? json({ items: [{ ...record("A"), version: 8 }] })
          : json({
              content: "Source content A",
              source_locator: "request-A",
              recorded_at: "2026-11-08T00:00:00Z",
            }),
      ),
    );
    expect(
      screen.queryByText(
        kind === "history" ? /Revision 8:/ : "Source content A",
      ),
    ).toBeNull();
    await read(kind, "B");
    expect(
      await screen.findByText(
        kind === "history" ? /Revision 9:/ : "Source content B",
      ),
    ).toBeVisible();
  },
);

it("hides denied cached details/source/actions, restores exact private writing, and starts Work only after an authorized retry", async () => {
  let denied = false;
  const { fetch, records } = setup((path) =>
    denied && path === "/api/capability-requests/A"
      ? json({ error: "request_read_denied" }, 403)
      : undefined,
  );
  await select("A");
  await read("original", "A");
  await screen.findByText("Source content A");
  await userEvent
    .setup()
    .click(screen.getByText("Add information from a person or record"));
  fireEvent.change(
    screen.getByRole("textbox", { name: "Attributed information" }),
    { target: { value: "Exact private note — 東京" } },
  );
  denied = true;
  await userEvent
    .setup()
    .click(screen.getByRole("button", { name: "Refresh work and answers" }));
  await screen.findByText(/Records could not be loaded/);
  expect(screen.queryByRole("heading", { name: "Request A" })).toBeNull();
  expect(screen.queryByText("Source content A")).toBeNull();
  expect(
    screen.queryByRole("button", { name: "Execute the committed request" }),
  ).toBeNull();
  expect(
    screen.getByRole("complementary", { name: "Recovery entries" }),
  ).toHaveTextContent("Exact private note — 東京");
  denied = false;
  records[0].version = 2;
  await userEvent
    .setup()
    .click(screen.getByRole("button", { name: "Retry loading" }));
  await screen.findByRole("heading", { name: "Request A" });
  const note = await screen.findByRole("textbox", {
    name: "Attributed information",
    hidden: true,
  });
  expect(note).toHaveValue("Exact private note — 東京");
  await waitFor(() => expect(note).toHaveFocus());
  await userEvent
    .setup()
    .click(
      screen.getByRole("button", { name: "Execute the committed request" }),
    );
  await screen.findByText("Work started. Its progress is recorded below.");
  const post = fetch.mock.calls.find(
    ([path, init]) =>
      String(path).endsWith("/A/work") && init?.method === "POST",
  );
  expect(JSON.parse(String(post?.[1]?.body))).toMatchObject({
    expected_version: 2,
    purpose: "fulfillment",
  });
});

it("restores selected Request, exact note fields and unsaved protection after its component remounts with a fresh read cache", async () => {
  const { view, ui, client } = setup();
  await select("A");
  await userEvent
    .setup()
    .click(screen.getByText("Add information from a person or record"));
  fireEvent.change(
    screen.getByRole("textbox", { name: "Attributed information" }),
    { target: { value: "Keep this attributed report" } },
  );
  fireEvent.change(
    screen.getByRole("textbox", {
      name: "Person / paper / voice recording reference",
    }),
    { target: { value: "Paper 42" } },
  );
  view.rerender(ui(false));
  client.clear();
  expect(
    screen.getByRole("complementary", { name: "Recovery entries" }),
  ).toHaveTextContent("Keep this attributed report");
  view.rerender(ui(true));
  await screen.findByRole("heading", { name: "Request A" });
  const note = screen.getByRole("textbox", {
    name: "Attributed information",
    hidden: true,
  });
  expect(note).toHaveValue("Keep this attributed report");
  expect(
    screen.getByRole("textbox", {
      name: "Person / paper / voice recording reference",
      hidden: true,
    }),
  ).toHaveValue("Paper 42");
  await userEvent
    .setup()
    .click(screen.getByRole("button", { name: /Request B/ }));
  expect(
    await screen.findByText("You have unsaved changes to this request."),
  ).toBeVisible();
});

it("keeps the latest same-Request source, clears denied rereads and does not reopen a source closed during its read", async () => {
  const first = deferred<Response>(),
    third = deferred<Response>();
  let count = 0,
    denied = false;
  setup((path) => {
    if (!path.includes("/A/evidence?")) return;
    count++;
    if (denied) return json({ error: "source_read_denied" }, 403);
    if (count === 1) return first.promise;
    if (count === 3) return third.promise;
    return json({
      content: "Current A source",
      source_locator: "source-A",
      recorded_at: "2026-11-08T00:00:00Z",
    });
  });
  await select("A");
  await read("original", "A");
  await read("original", "A");
  await screen.findByText("Current A source");
  await act(async () =>
    first.resolve(
      json({
        content: "Old A source",
        source_locator: "old-A",
        recorded_at: "2026-11-08T00:00:00Z",
      }),
    ),
  );
  expect(screen.queryByText("Old A source")).toBeNull();
  await read("original", "A");
  await userEvent
    .setup()
    .click(screen.getByRole("button", { name: "Close source" }));
  await act(async () =>
    third.resolve(
      json({
        content: "Closed A source",
        source_locator: "closed-A",
        recorded_at: "2026-11-08T00:00:00Z",
      }),
    ),
  );
  expect(screen.queryByText("Closed A source")).toBeNull();
  await read("original", "A");
  await screen.findByText("Current A source");
  denied = true;
  await read("original", "A");
  await screen.findByText(/source_read_denied/);
  expect(screen.queryByText("Current A source")).toBeNull();
  denied = false;
  await read("original", "A");
  expect(await screen.findByText("Current A source")).toBeVisible();
});

it("does not restore a pre-denial source that completes after permission is restored", async () => {
  const old = deferred<Response>();
  let denied = false,
    held = true;
  setup((path) => {
    if (denied && path === "/api/capability-requests/A")
      return json({ error: "request_read_denied" }, 403);
    if (held && path.includes("/A/evidence?")) {
      held = false;
      return old.promise;
    }
  });
  await select("A");
  await read("original", "A");
  denied = true;
  await userEvent
    .setup()
    .click(screen.getByRole("button", { name: "Refresh work and answers" }));
  await screen.findByText(/Records could not be loaded/);
  denied = false;
  await userEvent
    .setup()
    .click(screen.getByRole("button", { name: "Retry loading" }));
  await screen.findByRole("heading", { name: "Request A" });
  await act(async () =>
    old.resolve(
      json({
        content: "Pre-denial source",
        source_locator: "old-A",
        recorded_at: "2026-11-08T00:00:00Z",
      }),
    ),
  );
  expect(screen.queryByText("Pre-denial source")).toBeNull();
  await read("original", "A");
  expect(await screen.findByText("Source content A")).toBeVisible();
});

it("acknowledges Home navigation once, honors Keep editing, then explicitly discards and opens the exact fresh Request", async () => {
  const { view, ui, fetch } = setup();
  const handled = vi.fn();
  await select("A");
  await userEvent
    .setup()
    .click(screen.getByText("Add information from a person or record"));
  fireEvent.change(
    screen.getByRole("textbox", { name: "Attributed information" }),
    { target: { value: "Keep this request note" } },
  );
  const intent = { providerId: "company", requestId: "B", request: 1 };
  view.rerender(ui(true, intent, handled));
  await screen.findByText("You have unsaved changes to this request.");
  expect(handled).toHaveBeenCalledExactlyOnceWith(1);
  await userEvent
    .setup()
    .click(screen.getByRole("button", { name: "Keep editing" }));
  view.rerender(ui(true, intent, handled));
  expect(
    screen.queryByText("You have unsaved changes to this request."),
  ).toBeNull();
  expect(
    screen.getByRole("textbox", { name: "Attributed information" }),
  ).toHaveValue("Keep this request note");
  view.rerender(ui(true, { ...intent, request: 2 }, handled));
  await userEvent
    .setup()
    .click(
      await screen.findByRole("button", { name: "Discard changes and switch" }),
    );
  const heading = await screen.findByRole("heading", { name: "Request B" });
  await waitFor(() => expect(heading).toHaveFocus());
  expect(
    fetch.mock.calls.some(
      ([path]) => String(path) === "/api/capability-requests/B",
    ),
  ).toBe(true);
  expect(
    screen.getByRole("textbox", {
      name: "Attributed information",
      hidden: true,
    }),
  ).toHaveValue("");
});

it("keeps a new Request's exact fields across fresh-cache remount and can review, correct and create it", async () => {
  let created: Record<string, unknown> | undefined;
  const { view, ui, client } = setup((path, init) => {
    if (path === "/api/capability-requests" && init?.method === "POST") {
      created = JSON.parse(String(init.body));
      return json({ request: record("A"), replayed: false });
    }
  });
  await userEvent
    .setup()
    .click(await screen.findByRole("button", { name: "New request" }));
  await userEvent
    .setup()
    .selectOptions(
      screen.getByRole("combobox", { name: "Capability" }),
      "method",
    );
  fireEvent.change(screen.getByRole("textbox", { name: "Requested outcome" }), {
    target: { value: "My exact new outcome" },
  });
  await userEvent.setup().click(screen.getByText("Delivery details"));
  for (const [label, value] of [
    ["Quantity", "1.50"],
    ["Exact unit", "packets"],
    ["Destination", "Reviewed folder"],
    ["Specification", "Original multiline\nrequirements"],
  ])
    fireEvent.change(screen.getByLabelText(label), { target: { value } });
  fireEvent.change(
    screen.getByLabelText("Acceptance criteria (one per line)"),
    { target: { value: "Verify all sources\nHuman reviews result" } },
  );
  view.rerender(ui(false));
  client.clear();
  view.rerender(ui(true));
  await waitFor(() =>
    expect(screen.getByRole("combobox", { name: "Capability" })).toHaveValue(
      "method",
    ),
  );
  expect(
    screen.getByRole("textbox", { name: "Requested outcome" }),
  ).toHaveValue("My exact new outcome");
  expect(screen.getByLabelText("Quantity")).toHaveValue(1.5);
  expect(screen.getByRole("textbox", { name: "Specification" })).toHaveValue(
    "Original multiline\nrequirements",
  );
  await userEvent
    .setup()
    .click(screen.getByRole("button", { name: "Review request" }));
  await screen.findByRole("region", { name: "Review work request" });
  await userEvent
    .setup()
    .click(screen.getByRole("button", { name: "Edit request" }));
  fireEvent.change(screen.getByRole("textbox", { name: "Requested outcome" }), {
    target: { value: "Explicitly corrected outcome" },
  });
  await userEvent
    .setup()
    .click(screen.getByRole("button", { name: "Review request" }));
  await userEvent
    .setup()
    .click(screen.getByRole("button", { name: "Create request" }));
  await screen.findByText(
    "Request created. No delivery commitment has been made yet.",
  );
  expect(created?.terms).toMatchObject({
    outcome: "Explicitly corrected outcome",
    quantity: "1.50",
    specification: "Original multiline\nrequirements",
  });
});

it("preserves report time and completion choice across a fresh-cache remount and submits the exact declared report", async () => {
  const { view, ui, client, fetch } = setup();
  await select("A");
  fireEvent.change(
    screen.getByRole("spinbutton", { name: "Total delivered (packet)" }),
    { target: { value: "2" } },
  );
  const report = screen
    .getByRole("button", { name: "Save delivery report" })
    .closest("form")!;
  fireEvent.change(report.querySelector('[name="observed"]')!, {
    target: { value: "2026-11-09T10:30" },
  });
  fireEvent.change(
    screen.getByRole("textbox", {
      name: "What happened / paper or voice reference",
    }),
    { target: { value: "Two packets reviewed; original note preserved." } },
  );
  await userEvent
    .setup()
    .click(screen.getByRole("checkbox", { name: "Completion reported" }));
  view.rerender(ui(false));
  client.clear();
  view.rerender(ui(true));
  await screen.findByRole("heading", { name: "Request A" });
  const restored = screen
    .getByRole("button", { name: "Save delivery report" })
    .closest("form")!;
  expect(restored.querySelector('[name="observed"]')).toHaveValue(
    "2026-11-09T10:30",
  );
  expect(
    screen.getByRole("checkbox", { name: "Completion reported" }),
  ).toBeChecked();
  await userEvent
    .setup()
    .click(screen.getByRole("button", { name: "Save delivery report" }));
  await screen.findByText("Saved to this request.");
  const sent = fetch.mock.calls.find(
    ([path, init]) =>
      String(path).endsWith("/A/commands") && init?.method === "POST",
  );
  expect(JSON.parse(String(sent?.[1]?.body))).toMatchObject({
    expected_version: 1,
    action: "report",
    report: {
      quantity: "2",
      unit: "packet",
      completed: true,
      note: "Two packets reviewed; original note preserved.",
      observed_at: new Date("2026-11-09T10:30").toISOString(),
    },
  });
});

it("holds an exact pending command through denied reads and role loss, then allows the same-ID retry after current authority returns", async () => {
  let denied = false,
    roleLost = false;
  const posts: Record<string, unknown>[] = [];
  const { records } = setup((path, init) => {
    if (denied && path === "/api/capability-requests/A")
      return json({ error: "request_read_denied" }, 403);
    if (roleLost && path === "/api/capability-requests/A")
      return json({
        actor_object_id: "actor",
        roles: [],
        resources: [],
        request: { ...record("A"), version: 2 },
        names: {},
        sources: [],
        work: [],
        work_available: false,
      });
    if (
      path === "/api/capability-requests/A/commands" &&
      init?.method === "POST"
    ) {
      const body = JSON.parse(String(init.body));
      posts.push(body);
      if (posts.length === 1)
        return Promise.reject(
          new TypeError("Transport interrupted after contact"),
        );
      return json({ request: { ...record("A"), version: 2 }, replayed: true });
    }
  });
  await select("A");
  await userEvent
    .setup()
    .click(screen.getByText("Add information from a person or record"));
  fireEvent.change(
    screen.getByRole("textbox", { name: "Attributed information" }),
    { target: { value: "Exact report awaiting acknowledgement" } },
  );
  fireEvent.change(
    screen.getByRole("textbox", {
      name: "Person / paper / voice recording reference",
    }),
    { target: { value: "Original paper" } },
  );
  const form = screen
    .getByRole("button", { name: "Save attributed information" })
    .closest("form")!;
  fireEvent.change(form.querySelector('[name="observed"]')!, {
    target: { value: "2026-11-09T10:30" },
  });
  await userEvent
    .setup()
    .click(screen.getByRole("button", { name: "Save attributed information" }));
  await screen.findByText(/Transport interrupted after contact/);
  const pending = sessionStorage.getItem("fyralis.operation.actor");
  expect(pending).not.toBeNull();
  denied = true;
  await userEvent
    .setup()
    .click(screen.getByRole("button", { name: "Refresh work and answers" }));
  await screen.findByText(/Records could not be loaded/);
  const retry = screen.getByRole("button", { name: "Retry saved command" });
  expect(retry).toBeDisabled();
  await userEvent.setup().click(retry);
  expect(posts).toHaveLength(1);
  expect(sessionStorage.getItem("fyralis.operation.actor")).toBe(pending);
  denied = false;
  roleLost = true;
  records[0].version = 2;
  await userEvent
    .setup()
    .click(screen.getByRole("button", { name: "Retry loading" }));
  await screen.findByRole("heading", { name: "Request A" });
  expect(retry).toBeDisabled();
  expect(posts).toHaveLength(1);
  expect(sessionStorage.getItem("fyralis.operation.actor")).toBe(pending);
  roleLost = false;
  await userEvent
    .setup()
    .click(screen.getByRole("button", { name: "Recheck request access" }));
  await waitFor(() => expect(retry).toBeEnabled());
  await userEvent.setup().click(retry);
  await screen.findByText(
    "Your information is saved with its attribution and source reference.",
  );
  expect(posts).toHaveLength(2);
  expect(posts[1]).toEqual(posts[0]);
  expect(sessionStorage.getItem("fyralis.operation.actor")).toBeNull();
});

it("honors Copy draft safety without losing kept fields, then protects a new edit again", async () => {
  const { view, ui } = setup();
  const user = userEvent.setup();
  vi.spyOn(navigator.clipboard, "writeText").mockResolvedValue();
  await select("A");
  await user.click(screen.getByText("Add information from a person or record"));
  fireEvent.change(
    screen.getByRole("textbox", { name: "Attributed information" }),
    { target: { value: "Private note to copy" } },
  );
  const dirty = new Event("beforeunload", { cancelable: true });
  window.dispatchEvent(dirty);
  expect(dirty.defaultPrevented).toBe(true);
  view.rerender(ui(true, undefined, undefined, true));
  await user.click(screen.getByRole("button", { name: "Copy draft" }));
  await screen.findByText("Draft copied. Nothing was sent.");
  const copied = new Event("beforeunload", { cancelable: true });
  window.dispatchEvent(copied);
  expect(copied.defaultPrevented).toBe(false);
  view.rerender(ui());
  const note = screen.getByRole("textbox", { name: "Attributed information" });
  expect(note).toHaveValue("Private note to copy");
  fireEvent.change(note, { target: { value: "New edit after copying" } });
  const edited = new Event("beforeunload", { cancelable: true });
  window.dispatchEvent(edited);
  expect(edited.defaultPrevented).toBe(true);
  view.rerender(ui(true, undefined, undefined, true));
  await user.click(screen.getByRole("button", { name: "Discard draft" }));
  await user.click(screen.getByRole("button", { name: "Confirm discard" }));
  expect(note).toHaveValue("");
  const discarded = new Event("beforeunload", { cancelable: true });
  window.dispatchEvent(discarded);
  expect(discarded.defaultPrevented).toBe(false);
});

it("restores typed preparation input after fresh-cache remount and completes explicit correction with the latest version", async () => {
  const posts: Record<string, unknown>[] = [];
  const { view, ui, client, records } = setup((path, init) => {
    if (path !== "/api/capability-requests/A/work") return;
    const body = JSON.parse(String(init?.body));
    posts.push(body);
    return body.values
      ? json({
          request: record("A"),
          work: { request: { command_id: "corrected-work" } },
        })
      : json({
          request: record("A"),
          preparation: {
            status: "needs_clarification",
            message: "Choose the current source",
            inputs: {
              slots: [{ key: "source", type: "reference", required: true }],
              values: {},
              locked_values: {},
              unknown_keys: [],
            },
          },
        });
  });
  await select("A");
  await userEvent
    .setup()
    .click(
      screen.getByRole("button", { name: "Execute the committed request" }),
    );
  fireEvent.change(await screen.findByRole("textbox", { name: "source" }), {
    target: { value: "Exact current source R2" },
  });
  view.rerender(ui(false));
  client.clear();
  records[0].version = 2;
  view.rerender(ui(true));
  await waitFor(() =>
    expect(screen.getByRole("textbox", { name: "source" })).toHaveValue(
      "Exact current source R2",
    ),
  );
  view.rerender(ui(true, undefined, undefined, true));
  await userEvent
    .setup()
    .click(screen.getByRole("button", { name: "Discard draft" }));
  await userEvent
    .setup()
    .click(screen.getByRole("button", { name: "Confirm discard" }));
  view.rerender(ui());
  expect(screen.getByRole("textbox", { name: "source" })).toHaveValue("");
  fireEvent.change(screen.getByRole("textbox", { name: "source" }), {
    target: { value: "Explicitly corrected source R3" },
  });
  await userEvent
    .setup()
    .click(screen.getByRole("button", { name: "Use these inputs" }));
  await screen.findByText("Work started. Its progress is recorded below.");
  expect(posts).toHaveLength(2);
  expect(posts[1]).toMatchObject({
    expected_version: 2,
    purpose: "fulfillment",
    values: { source: "Explicitly corrected source R3" },
  });
});

it("does not resurrect a discarded creation review when returning from recovery after unmount", async () => {
  const { view, ui, fetch } = setup();
  const user = userEvent.setup();
  await user.click(await screen.findByRole("button", { name: "New request" }));
  await user.selectOptions(
    screen.getByRole("combobox", { name: "Capability" }),
    "method",
  );
  fireEvent.change(screen.getByRole("textbox", { name: "Requested outcome" }), {
    target: { value: "Private discarded outcome" },
  });
  await user.click(screen.getByText("Delivery details"));
  for (const [name, value] of [
    ["Quantity", "1"],
    ["Exact unit", "packet"],
    ["Destination", "Private folder"],
    ["Specification", "Private discarded specification"],
    ["Acceptance criteria (one per line)", "Human review"],
  ])
    fireEvent.change(screen.getByLabelText(name), { target: { value } });
  await user.click(screen.getByRole("button", { name: "Review request" }));
  await screen.findByRole("region", { name: "Review work request" });
  view.rerender(ui(false, undefined, undefined, true));
  await user.click(screen.getByRole("button", { name: "Discard draft" }));
  await user.click(screen.getByRole("button", { name: "Confirm discard" }));
  view.rerender(ui());
  await screen.findByRole("heading", { name: "Define a request" });
  expect(
    screen.queryByRole("region", { name: "Review work request" }),
  ).toBeNull();
  expect(
    screen.getByRole("textbox", { name: "Requested outcome" }),
  ).toHaveValue("");
  expect(screen.getByLabelText("Specification")).toHaveValue("");
  expect(
    fetch.mock.calls.filter(([, init]) => init?.method === "POST"),
  ).toHaveLength(0);
});

it("restores multiple inventory selections and submits only an explicit human commitment", async () => {
  let sent: Record<string, unknown> | undefined;
  const ready: OperationRequest = {
    ...record("A"),
    status: "ready",
    commitment: null,
    assessment: {
      learning_run_id: "assessment-current",
      assessment: {
        capability: { capability_id: "method", version: 1 },
        status: "ready",
        summary: "Human confirmation required",
        missing_conditions: [],
      },
    },
  };
  const { view, ui, client } = setup((path, init) => {
    if (path === "/api/capability-requests/A")
      return json({
        actor_object_id: "actor",
        roles: ["plan"],
        resources: [{ object_id: "resource-A", name: "Resource A" }],
        request: ready,
        names: {},
        sources: [
          { evidence_id: "inventory-1", label: "Inventory one" },
          { evidence_id: "inventory-2", label: "Inventory two" },
        ],
        work_available: false,
        work: [],
      });
    if (path === "/api/capability-requests/A/commands") {
      sent = JSON.parse(String(init?.body));
      return json({
        request: { ...ready, status: "committed" },
        replayed: false,
      });
    }
  });
  await select("A");
  fireEvent.change(
    screen.getByLabelText("Stock / scheduling reservation reference"),
    { target: { value: "Human reservation 42" } },
  );
  for (const [label, value] of [
    ["Promised delivery by (your local time)", "2026-11-10T12:00"],
    ["Booking starts (your local time)", "2026-11-10T09:00"],
    ["Booking ends (your local time)", "2026-11-10T12:00"],
  ])
    fireEvent.change(screen.getByLabelText(label), { target: { value } });
  await userEvent
    .setup()
    .selectOptions(screen.getByLabelText("Inventory evidence"), [
      "inventory-1",
      "inventory-2",
    ]);
  await userEvent
    .setup()
    .selectOptions(screen.getByLabelText("Exclusive resource"), "resource-A");
  view.rerender(ui(false));
  client.clear();
  view.rerender(ui(true));
  await waitFor(() =>
    expect(screen.getByLabelText("Inventory evidence")).toHaveValue([
      "inventory-1",
      "inventory-2",
    ]),
  );
  expect(sent).toBeUndefined();
  await userEvent
    .setup()
    .click(screen.getByRole("button", { name: "Confirm human commitment" }));
  await screen.findByText("Saved to this request.");
  expect(sent).toMatchObject({
    expected_version: 1,
    action: "commit",
    commitment: {
      assessment_run_id: "assessment-current",
      reservation_reference: "Human reservation 42",
      inventory_evidence_ids: ["inventory-1", "inventory-2"],
      resources: [{ resource_object_id: "resource-A" }],
    },
  });
});

it("resumes the exact Request answer field through actual App reauthentication and recovery with a fresh read and no write", async () => {
  window.history.replaceState({}, "", "/?view=requests");
  useUI.setState({
    section: "requests",
    homeFilter: "all",
    selectedGoalId: undefined,
    selectedWorkId: undefined,
    inspectorOpen: false,
    askOpen: false,
    selectedDecisionId: undefined,
    utility: undefined,
  });
  const preview = createPreviewApi();
  preview.delay(0);
  let expired = false;
  const request: OperationRequest = {
    ...record("A"),
    requester_object_id: founder,
    status: "needs_information",
    commitment: null,
    assessment: {
      learning_run_id: "native-question",
      assessment: {
        capability: { capability_id: "method", version: 1 },
        status: "needs_information",
        summary: "Reviewer needs current timing",
        missing_conditions: ["Confirm timing"],
      },
      human_question: {
        question: "What timing did the sponsor confirm?",
        recipient_object_id: founder,
        routing_reason: "The founder holds the original reply",
      },
    },
  };
  const context = {
    actor_object_id: founder,
    roles: ["request"],
    resources: [],
  };
  const fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const path = String(input);
    if (path === "/api/session") {
      if (init?.method === "POST") expired = false;
      if (expired) return json({ error: "authentication_required" }, 401);
      const response = await preview.fetch(input, init),
        session = await response.json();
      return json({
        ...session,
        operations: { ...session.operations, capability_requests: true },
        capability_provider_options: [
          { object_id: "company", name: "Company" },
        ],
      });
    }
    if (expired) return json({ error: "authentication_required" }, 401);
    if (path.startsWith("/api/capability-requests?"))
      return json({ ...context, items: [request] });
    if (path === "/api/capability-requests/A")
      return json({
        ...context,
        request,
        names: {},
        sources: [],
        work: [],
        work_available: false,
      });
    if (path.startsWith("/api/capabilities?")) return json({ items: [] });
    return preview.fetch(input, init);
  });
  vi.stubGlobal("fetch", fetch);
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <App />
    </QueryClientProvider>,
  );
  const user = userEvent.setup();
  await user.click(await screen.findByRole("button", { name: /Request A/ }));
  fireEvent.change(
    await screen.findByRole("textbox", {
      name: "Your answer or transcription",
    }),
    { target: { value: "The sponsor confirmed Tuesday — exact draft" } },
  );
  expired = true;
  await act(async () => {
    await expect(api.company()).rejects.toMatchObject({ status: 401 });
  });
  await screen.findByRole("heading", { name: "Open Fyralis" });
  fireEvent.change(screen.getByLabelText("Operator access secret"), {
    target: { value: "same-person" },
  });
  await user.click(screen.getByRole("button", { name: "Continue" }));
  await screen.findByRole("button", { name: "Today" });
  await user.click(screen.getByRole("button", { name: "Today" }));
  await user.click(screen.getByRole("button", { name: /Unsent writing/ }));
  const recovery = await screen.findByRole("dialog", {
    name: "Unsent writing",
  });
  const readsBefore = fetch.mock.calls.filter(
    ([path]) => String(path) === "/api/capability-requests/A",
  ).length;
  await user.click(
    screen.getByRole("button", { name: "Resume delivery request" }),
  );
  await waitFor(() => expect(recovery).not.toBeInTheDocument());
  const answer = await screen.findByRole("textbox", {
    name: "Your answer or transcription",
  });
  expect(answer).toHaveValue("The sponsor confirmed Tuesday — exact draft");
  await waitFor(() => expect(answer).toHaveFocus());
  expect(
    fetch.mock.calls.filter(
      ([path]) => String(path) === "/api/capability-requests/A",
    ).length,
  ).toBeGreaterThan(readsBefore);
  expect(
    fetch.mock.calls.filter(
      ([path, init]) =>
        String(path) !== "/api/session" && init?.method === "POST",
    ),
  ).toHaveLength(0);
}, 15000);

it.each(["moved", "denied"] as const)(
  "does not steal focus or reveal stale writing when an explicit resume read is %s",
  async (outcome) => {
    let held = false;
    const pending = deferred<Response>();
    const { view, ui, client, fetch } = setup((path) =>
      held && path === "/api/capability-requests/A"
        ? pending.promise
        : undefined,
    );
    await select("A");
    await userEvent
      .setup()
      .click(screen.getByText("Add information from a person or record"));
    fireEvent.change(
      screen.getByRole("textbox", { name: "Attributed information" }),
      { target: { value: "Kept private context" } },
    );
    fireEvent.change(
      screen.getByRole("textbox", {
        name: "Person / paper / voice recording reference",
      }),
      { target: { value: "Most recently edited paper reference" } },
    );
    const before = fetch.mock.calls.filter(
      ([path]) => String(path) === "/api/capability-requests/A",
    ).length;
    held = true;
    view.rerender(ui(true, undefined, undefined, false, 1));
    await waitFor(() =>
      expect(
        fetch.mock.calls.filter(
          ([path]) => String(path) === "/api/capability-requests/A",
        ).length,
      ).toBeGreaterThan(before),
    );
    const provider = screen.getByRole("combobox", { name: "Provider" });
    if (outcome === "moved") await userEvent.setup().click(provider);
    else provider.focus();
    await act(async () =>
      pending.resolve(
        outcome === "denied"
          ? json({ error: "request_read_denied" }, 403)
          : json({
              actor_object_id: "actor",
              roles: ["request", "execute"],
              resources: [],
              request: record("A"),
              names: {},
              sources: [],
              work_available: false,
              work: [],
            }),
      ),
    );
    await waitFor(() => expect(client.isFetching()).toBe(0));
    await act(async () => {
      await new Promise<void>((done) =>
        requestAnimationFrame(() => requestAnimationFrame(() => done())),
      );
    });
    expect(provider).toHaveFocus();
    if (outcome === "denied") {
      expect(
        screen.queryByRole("textbox", { name: "Attributed information" }),
      ).toBeNull();
      expect(
        screen.getByRole("complementary", { name: "Recovery entries" }),
      ).toHaveTextContent("Most recently edited paper reference");
    }
    expect(
      fetch.mock.calls.filter(([, init]) => init?.method === "POST"),
    ).toHaveLength(0);
  },
);

it("recovers the original uncertain answer acknowledgement after reassessment removes the question, without another answer effect", async () => {
  let denied = false,
    foreignActor = false,
    effects = 0;
  const posts: Record<string, unknown>[] = [];
  let current: OperationRequest = {
    ...record("A"),
    status: "needs_information",
    commitment: null,
    assessment: {
      learning_run_id: "question-review",
      assessment: {
        capability: { capability_id: "method", version: 1 },
        status: "needs_information",
        summary: "Current sponsor timing is needed",
        missing_conditions: ["Timing"],
      },
      human_question: {
        question: "What did the sponsor confirm?",
        recipient_object_id: "actor",
        routing_reason: "This person holds the reply",
      },
    },
  };
  const { fetch } = setup((path, init) => {
    if (path === "/api/capability-requests/A")
      return denied
        ? json({ error: "request_read_denied" }, 403)
        : json({
            actor_object_id: foreignActor ? "another-actor" : "actor",
            roles: [],
            resources: [],
            request: current,
            names: {},
            sources: [],
            work: [],
            work_available: false,
          });
    if (
      path === "/api/capability-requests/A/answer" &&
      init?.method === "POST"
    ) {
      const body = JSON.parse(String(init.body));
      posts.push(body);
      if (posts.length === 1) {
        effects++;
        current = {
          ...current,
          version: 2,
          status: "ready",
          assessment: {
            learning_run_id: "answered-review",
            assessment: {
              capability: { capability_id: "method", version: 1 },
              status: "ready",
              summary: "The original answer has been processed",
              missing_conditions: [],
            },
            human_question: null,
          },
        };
        return Promise.reject(
          new TypeError("Answer accepted but acknowledgement lost"),
        );
      }
      // Native _before_review reauthorizes and returns the same principal-bound
      // receipt before checking the now-absent question or old expected version.
      if (denied || foreignActor)
        return json({ error: "request_read_denied" }, 403);
      if (JSON.stringify(body) !== JSON.stringify(posts[0]))
        return json({ error: "command_payload_changed" }, 409);
      return json({ request: current, replayed: true });
    }
  });
  await select("A");
  fireEvent.change(
    screen.getByRole("textbox", { name: "Your answer or transcription" }),
    { target: { value: "Sponsor confirmed Tuesday; exact original reply" } },
  );
  await userEvent
    .setup()
    .click(screen.getByRole("button", { name: "Submit answer and reassess" }));
  await screen.findByText(/Answer accepted but acknowledgement lost/);
  await screen.findByText(/revision 2/);
  expect(
    screen.queryByRole("textbox", { name: "Your answer or transcription" }),
  ).toBeNull();
  const pending = sessionStorage.getItem("fyralis.operation.actor");
  expect(pending).not.toBeNull();
  const retry = screen.getByRole("button", { name: "Retry saved command" });
  await waitFor(() => expect(retry).toBeEnabled());
  denied = true;
  await userEvent
    .setup()
    .click(screen.getByRole("button", { name: "Reload current records" }));
  await screen.findByText(/Records could not be loaded/);
  expect(retry).toBeDisabled();
  expect(posts).toHaveLength(1);
  expect(sessionStorage.getItem("fyralis.operation.actor")).toBe(pending);
  denied = false;
  foreignActor = true;
  await userEvent
    .setup()
    .click(screen.getByRole("button", { name: "Retry loading" }));
  await screen.findByRole("heading", { name: "Request A" });
  expect(retry).toBeDisabled();
  expect(posts).toHaveLength(1);
  foreignActor = false;
  await userEvent
    .setup()
    .click(screen.getByRole("button", { name: "Recheck request access" }));
  await waitFor(() => expect(retry).toBeEnabled());
  await userEvent.setup().click(retry);
  await screen.findByText("Saved to this request.");
  expect(posts).toHaveLength(2);
  expect(posts[1]).toEqual(posts[0]);
  expect(posts[1]).toMatchObject({
    expected_version: 1,
    response_text: "Sponsor confirmed Tuesday; exact original reply",
  });
  expect(effects).toBe(1);
  expect(sessionStorage.getItem("fyralis.operation.actor")).toBeNull();
  expect(
    fetch.mock.calls.filter(
      ([path, init]) =>
        init?.method === "POST" &&
        String(path) !== "/api/capability-requests/A/answer",
    ),
  ).toHaveLength(0);
});
