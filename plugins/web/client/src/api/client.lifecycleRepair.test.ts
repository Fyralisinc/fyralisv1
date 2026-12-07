import { afterEach, beforeEach, expect, it, vi } from "vitest";
import type { WorkflowProjection } from "./workflows";

const session = (principal = "person-a", context = "context-a") => ({
  schema_version: "product-browser-session-v1",
  authenticated: true,
  csrf_token: "csrf-a",
  session_context: context,
  context_required: true,
  release_id: null,
  actor_object_id: "person-a",
  identity: {
    tenant_id: "team",
    principal_id: principal,
    actor_object_id: "person-a",
    policy_revision: "1",
  },
  operations: { ask: false },
  goal_owner_options: [],
  capability_provider_options: [],
});
const json = (body: unknown, status = 200, context = "context-a") =>
  new Response(JSON.stringify(body), {
    status,
    headers: {
      "Content-Type": "application/json",
      "X-Fyralis-Session-Context": context,
    },
  });
const frame = (sequence: number) =>
  new Response(
    `event: invalidate\ndata: {"publication_sequence":${sequence}}\n\n`,
    {
      headers: { "X-Fyralis-Session-Context": "context-a" },
    },
  );
const remember = () => {
  window.history.replaceState({}, "", "/?ask=product-ask%3Asaved");
  sessionStorage.setItem("fyralis.pendingAskRequest", "pending-global");
  sessionStorage.setItem("fyralis.pendingAskRequest:goal-a", "pending-goal");
};
beforeEach(() => {
  vi.resetModules();
  sessionStorage.clear();
  window.history.replaceState({}, "", "/");
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

it("keeps exact Ask recovery and restarts current-session events after failed logout, then signs out successfully", async () => {
  vi.useFakeTimers();
  let failLogout = true;
  let events = 0;
  let finishOldRead!: (response: Response) => void;
  const oldRead = new Promise<Response>((resolve) => {
    finishOldRead = resolve;
  });
  const signals: AbortSignal[] = [];
  const fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const path = String(input);
    if (path === "/api/session")
      return init?.method === "DELETE"
        ? failLogout
          ? json({ error: "logout_unavailable" }, 503)
          : json({ authenticated: false })
        : json(session());
    if (path === "/api/events") {
      signals.push(init!.signal!);
      return frame(++events);
    }
    if (path === "/api/old-read") return oldRead;
    if (path === "/api/ask/product-ask%3Asaved")
      return json({
        status: "completed",
        conversation_id: "product-ask:saved",
      });
    throw new Error(`Unexpected dispatch: ${path}`);
  });
  vi.stubGlobal("fetch", fetch);
  const {
    api,
    request,
    subscribeProductEvents,
    savedAskRequest,
    pendingAskRequest,
  } = await import("./client");
  await api.session();
  remember();
  const sequences = vi.fn();
  const stop = subscribeProductEvents(sequences);
  try {
    await vi.advanceTimersByTimeAsync(0);
    expect(sequences).toHaveBeenCalledWith("1");
    const pending = request("/old-read");
    const rejected = expect(pending).rejects.toMatchObject({
      code: "session_changed",
    });
    await expect(api.logout()).rejects.toMatchObject({ status: 503 });
    finishOldRead(json({ private_text: "started before logout" }));
    await rejected;
    expect(savedAskRequest()).toBe("product-ask:saved");
    expect(pendingAskRequest()).toBe("pending-global");
    expect(pendingAskRequest("goal-a")).toBe("pending-goal");
    expect(signals[0].aborted).toBe(true);
    await vi.advanceTimersByTimeAsync(0);
    expect(sequences).toHaveBeenCalledWith("2");
    await vi.advanceTimersByTimeAsync(15_000);
    expect(sequences).toHaveBeenCalledWith("3");
    expect((await api.resumeAsk(savedAskRequest()!)).conversation_id).toBe(
      "product-ask:saved",
    );
    expect(pendingAskRequest()).toBe("pending-global");
    failLogout = false;
    await api.logout();
    expect(savedAskRequest()).toBeNull();
    expect(pendingAskRequest()).toBeNull();
    expect(pendingAskRequest("goal-a")).toBeNull();
    expect(signals.at(-1)!.aborted).toBe(true);
    const settledEvents = events;
    await vi.advanceTimersByTimeAsync(30_000);
    expect(events).toBe(settledEvents);
    expect(
      fetch.mock.calls.filter(([, init]) => init?.method === "POST"),
    ).toHaveLength(0);
  } finally {
    stop();
  }
});

it.each(["principal", "context"])(
  "does not reconnect failed logout under a changed %s even when the Person is unchanged",
  async (changed) => {
    vi.useFakeTimers();
    let reads = 0;
    let events = 0;
    const fetch = vi.fn(
      async (input: RequestInfo | URL, init?: RequestInit) => {
        if (String(input) === "/api/session") {
          if (init?.method === "DELETE")
            return json({ error: "logout_unavailable" }, 503);
          reads += 1;
          return json(
            reads === 1
              ? session()
              : changed === "principal"
                ? session("other-principal")
                : session("person-a", "context-b"),
          );
        }
        if (String(input) === "/api/events") return frame(++events);
        throw new Error("No native command may dispatch");
      },
    );
    vi.stubGlobal("fetch", fetch);
    const { api, request, subscribeProductEvents, watchSessionChanges } =
      await import("./client");
    await api.session();
    const expired = vi.fn();
    const unwatch = watchSessionChanges(expired);
    const stop = subscribeProductEvents(vi.fn());
    try {
      await vi.advanceTimersByTimeAsync(0);
      await expect(api.logout()).rejects.toMatchObject({ status: 503 });
      expect(expired).toHaveBeenCalledOnce();
      await expect(
        request("/native-command", { method: "POST" }),
      ).rejects.toMatchObject({ code: "session_changed" });
      await vi.advanceTimersByTimeAsync(30_000);
      expect(events).toBe(1);
      expect(
        fetch.mock.calls.filter(([, init]) => init?.method === "POST"),
      ).toHaveLength(0);
    } finally {
      stop();
      unwatch();
    }
  },
);

it("suspends rather than restoring an unverified session after logout and session reads both fail", async () => {
  let reads = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === "DELETE")
        return json({ error: "logout_unavailable" }, 503);
      if (++reads === 1) return json(session());
      throw new TypeError("session offline");
    }),
  );
  const { api, request, watchSessionChanges, savedAskRequest } =
    await import("./client");
  await api.session();
  remember();
  const expired = vi.fn();
  const stop = watchSessionChanges(expired);
  try {
    await expect(api.logout()).rejects.toMatchObject({ status: 503 });
    expect(expired).toHaveBeenCalledOnce();
    expect(savedAskRequest()).toBe("product-ask:saved");
    await expect(
      request("/native-command", { method: "POST" }),
    ).rejects.toMatchObject({ code: "session_changed" });
  } finally {
    stop();
  }
});

it("releases native workflow correction guidance through shared decoding and permits an explicit corrected command", async () => {
  const commands: unknown[] = [];
  const workflow: WorkflowProjection = {
    format_version: 1,
    authoring_id: "native-a",
    revision: 8,
    phase: "needs_input",
    instruction: "Use the corrected current example.",
    feedback: [],
    values: {},
    can_author: false,
    can_continue: true,
    selection_only: true,
    can_promote: false,
    sources: [],
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (String(input) === "/api/session") return json(session());
      commands.push(JSON.parse(String(init?.body)));
      return commands.length === 1
        ? json(
            {
              error: "workflow_needs_correction",
              detail: "Select the current example revision",
            },
            422,
          )
        : json({ workflow });
    }),
  );
  const { api } = await import("./client");
  const { workflowsApi } = await import("./workflows");
  await api.session();
  const command = {
    command_id: "mistaken-example",
    expected_revision: 7,
    operation: "answer" as const,
    payload: { message: "Use the selected current example." },
  };
  await expect(workflowsApi.command("native-a", command)).rejects.toMatchObject(
    {
      status: 422,
      code: "workflow_needs_correction",
      message: "Select the current example revision",
    },
  );
  const corrected = {
    ...command,
    command_id: "explicit-current-example",
    payload: { message: "Use the corrected current example." },
  };
  expect(
    (await workflowsApi.command("native-a", corrected)).workflow,
  ).toMatchObject({ authoring_id: "native-a", revision: 8 });
  expect(commands).toEqual([command, corrected]);
});

it.each([
  [
    "/workflows/authoring/native-a/commands",
    500,
    "internal_failure",
    "secret internal exception",
  ],
  [
    "/workflows/authoring/native-a/commands",
    422,
    "unknown_error",
    "secret internal exception",
  ],
  [
    "/other-service",
    422,
    "workflow_needs_correction",
    "secret internal exception",
  ],
])(
  "does not expose arbitrary detail from %s status %s code %s",
  async (path, status, code, detail) => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(json({ error: code, detail }, Number(status))),
    );
    const { request } = await import("./client");
    await expect(
      request(String(path), { method: "POST" }),
    ).rejects.toMatchObject({ code, message: code });
  },
);

it("uses safe correction guidance instead of surfacing a raw multiline native validation dump", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      json(
        {
          error: "workflow_needs_correction",
          detail:
            "1 validation error for WorkflowCommand\npayload\n  input_value={'secret': 'private'}, input_type=dict",
        },
        422,
      ),
    ),
  );
  const { request } = await import("./client");
  await expect(
    request("/workflows/authoring/native-a/commands", { method: "POST" }),
  ).rejects.toMatchObject({
    code: "workflow_needs_correction",
    message:
      "Review the named inputs and current example revisions before trying again.",
  });
});

it.each([200, 503])(
  "does not clear or suspend a newer accepted identity when the old logout settles with %s",
  async (status) => {
    let finishLogout!: (response: Response) => void;
    const pendingLogout = new Promise<Response>((resolve) => {
      finishLogout = resolve;
    });
    let initial = true;
    const fetch = vi.fn(
      async (input: RequestInfo | URL, init?: RequestInit) => {
        if (String(input) === "/api/session") {
          if (init?.method === "DELETE") return pendingLogout;
          if (init?.method === "POST")
            return json(session("person-b", "context-b"));
          if (initial) {
            initial = false;
            return json(session());
          }
          throw new Error(
            "Old logout must not revalidate or overwrite the newer identity",
          );
        }
        expect(
          (init?.headers as Headers).get("X-Fyralis-Session-Context"),
        ).toBe("context-b");
        return json({ current_principal: "person-b" }, 200, "context-b");
      },
    );
    vi.stubGlobal("fetch", fetch);
    const { api, request, watchSessionChanges } = await import("./client");
    await api.session();
    const expired = vi.fn();
    const stop = watchSessionChanges(expired);
    try {
      const old = api.logout();
      const rejected = expect(old).rejects.toMatchObject(
        status === 200 ? { code: "session_changed" } : { status: 503 },
      );
      await api.login("explicit-new-person");
      finishLogout(
        status === 200
          ? json({ authenticated: false })
          : json({ error: "logout_unavailable" }, 503),
      );
      await rejected;
      expect(await request("/current-person")).toEqual({
        current_principal: "person-b",
      });
      expect(expired).not.toHaveBeenCalled();
    } finally {
      stop();
    }
  },
);
