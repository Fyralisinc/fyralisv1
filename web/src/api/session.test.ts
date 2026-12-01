import { afterEach, expect, it, vi } from "vitest";
import { api, request, subscribeProductEvents } from "./client";
import { privateWritingIdentity, sessionIdentity } from "./session";
import type { ProductSession } from "../model";

const view = (person: string) => ({
  schema_version: "product-browser-session-v1",
  authenticated: true,
  csrf_token: `csrf-${person}`,
  session_context: `context-${person}`,
  context_required: true,
  release_id: null,
  actor_object_id: person,
  identity: {
    tenant_id: "team",
    principal_id: person,
    actor_object_id: person,
    policy_revision: "1",
  },
  operations: { ask: false },
  goal_owner_options: [],
  capability_provider_options: [],
});
const json = (body: unknown, context?: string) =>
  new Response(JSON.stringify(body), {
    headers: context ? { "X-Fyralis-Session-Context": context } : {},
  });
afterEach(() => vi.unstubAllGlobals());

it("retains same-person writing ownership across a policy change while request identity still changes", () => {
  const original = view("a") as ProductSession;
  const changed = {
    ...original,
    identity: { ...original.identity!, policy_revision: "2" },
  };
  expect(privateWritingIdentity(changed)).toBe(
    privateWritingIdentity(original),
  );
  expect(sessionIdentity(changed)).not.toBe(sessionIdentity(original));
  expect(privateWritingIdentity(view("b") as ProductSession)).not.toBe(
    privateWritingIdentity(original),
  );
});

it.each(["GET", "POST"])(
  "discards a delayed %s reply after a principal switch with the same Person",
  async (method) => {
    let finish!: (value: Response) => void;
    const delayed = new Promise<Response>((resolve) => {
      finish = resolve;
    });
    const fetch = vi
      .fn()
      .mockResolvedValueOnce(json(view("a")))
      .mockReturnValueOnce(delayed)
      .mockResolvedValueOnce(
        json({
          ...view("b"),
          actor_object_id: "a",
          identity: { ...view("b").identity, actor_object_id: "a" },
        }),
      );
    vi.stubGlobal("fetch", fetch);
    await api.login("a");
    const pending = request(
      method === "GET"
        ? "/company/personal-goals"
        : "/goals/native/gap/feedback",
      {
        method,
        ...(method === "POST"
          ? { body: JSON.stringify({ command_id: "a-native-command" }) }
          : {}),
      },
    );
    await api.login("b");
    finish(json({ private_content: "belongs to A" }, "context-a"));
    await expect(pending).rejects.toMatchObject({
      status: 401,
      code: "session_changed",
    });
  },
);

it("aborts and discards a late Ask event after an account switch", async () => {
  let emit!: ReadableStreamDefaultController<Uint8Array>;
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      emit = controller;
    },
  });
  const fetch = vi
    .fn()
    .mockResolvedValueOnce(json(view("a")))
    .mockResolvedValueOnce(
      json({ status: "pending", conversation_id: "a-saved" }, "context-a"),
    )
    .mockResolvedValueOnce(
      new Response(body, {
        headers: { "X-Fyralis-Session-Context": "context-a" },
      }),
    )
    .mockResolvedValueOnce(json(view("b")));
  vi.stubGlobal("fetch", fetch);
  await api.login("a");
  const pending = api.resumeAsk("a-saved");
  const rejected = expect(pending).rejects.toMatchObject({
    code: "session_changed",
  });
  await vi.waitFor(() => expect(fetch).toHaveBeenCalledTimes(3));
  await api.login("b");
  expect(fetch.mock.calls[2][1].signal.aborted).toBe(true);
  emit.enqueue(
    new TextEncoder().encode(
      'data: {"status":"completed","conversation_id":"a-saved","private_content":"A only"}\n\n',
    ),
  );
  await rejected;
});

it("drops stale product events and delivers a new identity's publication sequence", async () => {
  let emit!: ReadableStreamDefaultController<Uint8Array>;
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      emit = controller;
    },
  });
  const frame = (sequence: number) =>
    `event: invalidate\ndata: {"publication_sequence":${sequence}}\n\n`;
  const fetch = vi
    .fn()
    .mockResolvedValueOnce(json(view("a")))
    .mockResolvedValueOnce(
      new Response(body, {
        headers: { "X-Fyralis-Session-Context": "context-a" },
      }),
    )
    .mockResolvedValueOnce(json(view("b")))
    .mockResolvedValueOnce(
      new Response(frame(22), {
        headers: { "X-Fyralis-Session-Context": "context-b" },
      }),
    );
  vi.stubGlobal("fetch", fetch);
  await api.login("a");
  const oldSequence = vi.fn();
  const stopOld = subscribeProductEvents(oldSequence);
  await vi.waitFor(() => expect(fetch).toHaveBeenCalledTimes(2));
  await api.login("b");
  expect(fetch.mock.calls[1][1].signal.aborted).toBe(true);
  emit.enqueue(new TextEncoder().encode(frame(11)));
  emit.close();
  const currentSequence = vi.fn();
  const stopCurrent = subscribeProductEvents(currentSequence);
  try {
    await vi.waitFor(() => expect(currentSequence).toHaveBeenCalledWith("22"));
    expect(oldSequence).not.toHaveBeenCalled();
  } finally {
    stopOld();
    stopCurrent();
  }
});

it("binds ordinary reads to the issued context and rejects a foreign response", async () => {
  const fetch = vi
    .fn()
    .mockResolvedValueOnce(json(view("a")))
    .mockResolvedValueOnce(json({ private_content: "B" }, "context-b"));
  vi.stubGlobal("fetch", fetch);
  await api.login("a");
  await expect(request("/company/personal-goals")).rejects.toMatchObject({
    code: "session_changed",
  });
  expect(
    (fetch.mock.calls[1][1].headers as Headers).get(
      "X-Fyralis-Session-Context",
    ),
  ).toBe("context-a");
});

it("rejects malformed final session metadata instead of trusting a TypeScript cast", async () => {
  vi.stubGlobal(
    "fetch",
    vi
      .fn()
      .mockResolvedValue(json({ ...view("a"), operations: { ask: "yes" } })),
  );
  await expect(api.login("a")).rejects.toMatchObject({
    code: "invalid_session",
  });
});
