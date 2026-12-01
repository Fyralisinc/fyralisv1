import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
const session = (actor = "person-a", csrf = "csrf-a") => ({
  authenticated: true,
  actor_object_id: actor,
  csrf_token: csrf,
});
const receipt = (id: string, status = "waiting") => ({
  status: "completed",
  conversation_id: id,
  mode: "quick_answer",
  query: "Prepare the confidential audit packet",
  goal_id: null,
  message_receipt: {
    work: {
      request: { command_id: "work-a", outcome: "Confidential audit packet" },
      status,
      version: 7,
      model_calls_used: 3,
    },
  },
});
function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((done) => {
    resolve = done;
  });
  return { promise, resolve };
}

beforeEach(() => {
  vi.resetModules();
  sessionStorage.clear();
  window.history.replaceState({}, "", "/?view=company&goal=atlas");
});
afterEach(() => vi.unstubAllGlobals());

describe("saved work receipt recovery", () => {
  it.each([undefined, "goal-reading:atlas:atlas-v1"])(
    "saves only the native ID after a completed %s Ask, independently of generation cancellation",
    async (scope) => {
      const { api, pendingAskRequest, savedAskRequest } =
        await import("./client");
      let id = "";
      const fetch = vi.fn(
        async (input: RequestInfo | URL, init?: RequestInit) => {
          if (String(input) === "/api/session") return json(session());
          id = `product-ask:${JSON.parse(String(init?.body)).request_id}`;
          return json(receipt(id));
        },
      );
      vi.stubGlobal("fetch", fetch);
      await api.session();
      if (scope)
        sessionStorage.setItem("fyralis.pendingAskRequest", "global-pending");
      await api.ask(
        "Prepare the confidential audit packet",
        undefined,
        "auto",
        undefined,
        scope,
      );
      expect(savedAskRequest()).toBe(id);
      expect(pendingAskRequest(scope)).toBeNull();
      if (scope) expect(pendingAskRequest()).toBe("global-pending");
      expect(window.location.search).toContain("goal=atlas");
      expect(window.location.search).not.toContain("confidential");
      expect(JSON.stringify({ ...sessionStorage })).not.toContain(
        "Confidential",
      );
      expect(
        fetch.mock.calls.filter(([url]) => String(url) === "/api/ask"),
      ).toHaveLength(1);
    },
  );

  it.each(["waiting", "completed", "cancelled"])(
    "recovers the same %s work after a module reload using GET only",
    async (status) => {
      const id = "product-ask:saved-a";
      window.history.replaceState({}, "", `/?ask=${encodeURIComponent(id)}`);
      const fetch = vi.fn(async (input: RequestInfo | URL) =>
        String(input) === "/api/session"
          ? json(session())
          : json(receipt(id, status)),
      );
      vi.stubGlobal("fetch", fetch);
      const { api, savedAskRequest, pendingAskRequest } =
        await import("./client");
      await api.session();
      const answer = await api.resumeAsk(savedAskRequest()!);
      expect(answer.message_receipt?.work).toMatchObject({
        request: { command_id: "work-a" },
        status,
        version: 7,
        model_calls_used: 3,
      });
      expect(savedAskRequest()).toBe(id);
      expect(pendingAskRequest()).toBeNull();
      expect(fetch.mock.calls.map(([url]) => String(url))).toEqual([
        "/api/session",
        `/api/ask/${encodeURIComponent(id)}`,
      ]);
    },
  );

  it("retains a denied opaque bookmark and retries the exact native read after source access returns", async () => {
    const id = "product-ask:access-a";
    window.history.replaceState({}, "", `/?ask=${encodeURIComponent(id)}`);
    let allowed = false;
    const fetch = vi.fn(
      async (input: RequestInfo | URL, _init?: RequestInit) => {
        if (String(input) === "/api/session") return json(session());
        return allowed
          ? json(receipt(id))
          : json({ error: "source_read_denied" }, 403);
      },
    );
    vi.stubGlobal("fetch", fetch);
    const { api, savedAskRequest } = await import("./client");
    await api.session();
    await expect(api.resumeAsk(id)).rejects.toMatchObject({ status: 403 });
    expect(savedAskRequest()).toBe(id);
    allowed = true;
    expect(
      (await api.resumeAsk(id)).message_receipt?.work?.request.command_id,
    ).toBe("work-a");
    expect(
      fetch.mock.calls
        .filter(([url]) => String(url) !== "/api/session")
        .map(([url, init]) => [url, init?.method ?? "GET"]),
    ).toEqual([
      [`/api/ask/${encodeURIComponent(id)}`, "GET"],
      [`/api/ask/${encodeURIComponent(id)}`, "GET"],
    ]);
  });

  it("clears the bookmark and rejects a completed answer arriving after logout", async () => {
    const delayed = deferred<Response>();
    const fetch = vi.fn(
      async (input: RequestInfo | URL, init?: RequestInit) => {
        if (String(input) === "/api/session")
          return init?.method === "DELETE"
            ? json({ authenticated: false })
            : json(session());
        return delayed.promise;
      },
    );
    vi.stubGlobal("fetch", fetch);
    const { api, pendingAskRequest, savedAskRequest } =
      await import("./client");
    await api.session();
    const pending = api.ask("Prepare the confidential audit packet");
    const id = pendingAskRequest()!;
    sessionStorage.setItem(
      "fyralis.pendingAskRequest:goal-reading:atlas:v1",
      "other-pending",
    );
    window.history.replaceState({}, "", "/?ask=older-receipt");
    await api.logout();
    delayed.resolve(json(receipt(id)));
    await expect(pending).rejects.toMatchObject({
      status: 401,
      code: "session_changed",
    });
    expect(savedAskRequest()).toBeNull();
    expect(
      Object.keys(sessionStorage).filter((key) =>
        key.startsWith("fyralis.pendingAskRequest"),
      ),
    ).toEqual([]);
  });

  it("rejects a delayed saved receipt after an authenticated actor change", async () => {
    const id = "product-ask:person-a";
    const delayed = deferred<Response>();
    let actor = "person-a";
    const fetch = vi.fn(async (input: RequestInfo | URL) =>
      String(input) === "/api/session" ? json(session(actor)) : delayed.promise,
    );
    vi.stubGlobal("fetch", fetch);
    const { api, savedAskRequest } = await import("./client");
    await api.session();
    window.history.replaceState({}, "", `/?ask=${id}`);
    const pending = api.resumeAsk(id);
    actor = "person-b";
    await api.session();
    delayed.resolve(json(receipt(id)));
    await expect(pending).rejects.toMatchObject({
      status: 401,
      code: "session_changed",
    });
    expect(savedAskRequest()).toBeNull();
  });

  it("never retries an old command under a new actor when its CSRF rejection arrives late", async () => {
    const delayed = deferred<Response>();
    let actor = "person-a";
    let posts = 0;
    const fetch = vi.fn(async (input: RequestInfo | URL) => {
      if (String(input) === "/api/session") return json(session(actor));
      posts += 1;
      return posts === 1
        ? delayed.promise
        : json(receipt("unexpected-new-owner"));
    });
    vi.stubGlobal("fetch", fetch);
    const { api } = await import("./client");
    await api.session();
    const pending = api.ask("Original person's instruction");
    actor = "person-b";
    await api.session();
    delayed.resolve(json({ error: "csrf_required" }, 403));
    await expect(pending).rejects.toMatchObject({
      status: 401,
      code: "session_changed",
    });
    expect(posts).toBe(1);
  });

  it("allows same-person CSRF refresh without discarding the original saved receipt", async () => {
    const id = "product-ask:same-person";
    const delayed = deferred<Response>();
    let csrf = "first";
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) =>
        String(input) === "/api/session"
          ? json(session("person-a", csrf))
          : delayed.promise,
      ),
    );
    const { api, savedAskRequest } = await import("./client");
    await api.session();
    window.history.replaceState({}, "", `/?ask=${id}`);
    const pending = api.resumeAsk(id);
    csrf = "rotated";
    await api.session();
    delayed.resolve(json(receipt(id)));
    expect((await pending).conversation_id).toBe(id);
    expect(savedAskRequest()).toBe(id);
  });

  it("cannot let an older Ask replace a newer receipt or clear its pending generation", async () => {
    const first = deferred<Response>();
    const second = deferred<Response>();
    let posts = 0;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        if (String(input) === "/api/session") return json(session());
        posts += 1;
        return posts === 1 ? first.promise : second.promise;
      }),
    );
    const { api, pendingAskRequest, savedAskRequest } =
      await import("./client");
    await api.session();
    const older = api.ask("Older audit work");
    const olderId = pendingAskRequest()!;
    const newer = api.ask("New audit work");
    const newerId = pendingAskRequest()!;
    first.resolve(json(receipt(olderId)));
    await older;
    expect(pendingAskRequest()).toBe(newerId);
    expect(savedAskRequest()).toBeNull();
    second.resolve(json(receipt(newerId)));
    await newer;
    expect(savedAskRequest()).toBe(newerId);
  });

  it("dismisses only the bookmark without issuing a cancellation or persisting company text", async () => {
    window.history.replaceState(
      {},
      "",
      "/?view=company&goal=atlas&ask=product-ask%3Asaved",
    );
    const fetch = vi.fn();
    vi.stubGlobal("fetch", fetch);
    const { clearSavedAskRequest, savedAskRequest } = await import("./client");
    clearSavedAskRequest();
    expect(savedAskRequest()).toBeNull();
    expect(new URLSearchParams(window.location.search).get("goal")).toBe(
      "atlas",
    );
    expect(fetch).not.toHaveBeenCalled();
    expect(sessionStorage.length).toBe(0);
  });
});

it.each([undefined, "goal-reading:atlas:atlas-v1"])(
  "reopens an ordinary %s answer after reload through the same authorized GET without regeneration",
  async (scope) => {
    let savedId = "";
    const answer = () => ({
      status: "completed",
      conversation_id: savedId,
      mode: "quick_answer",
      query: "What needs my decision?",
      goal_id: "atlas",
      answer: "Confirm the revised launch scope.",
      segments: [{ text: "Confirm the revised launch scope.", citations: [] }],
    });
    const fetch = vi.fn(
      async (input: RequestInfo | URL, init?: RequestInit) => {
        if (String(input) === "/api/session") return json(session());
        if (String(input) === "/api/ask" && init?.method === "POST") {
          savedId = `product-ask:${JSON.parse(String(init.body)).request_id}`;
          return json(answer());
        }
        if (String(input) === `/api/ask/${encodeURIComponent(savedId)}`)
          return json(answer());
        throw new Error(`Unexpected dispatch: ${String(input)}`);
      },
    );
    vi.stubGlobal("fetch", fetch);
    const first = await import("./client");
    await first.api.session();
    const original = await first.api.ask(
      "What needs my decision?",
      undefined,
      "auto",
      undefined,
      scope,
    );
    expect(first.savedAskRequest()).toBe(savedId);
    expect(first.pendingAskRequest(scope)).toBeNull();
    expect(window.location.search).toContain("goal=atlas");
    expect(window.location.search).not.toContain("decision");
    expect(JSON.stringify({ ...sessionStorage })).not.toContain("launch scope");
    vi.resetModules();
    const recovered = await import("./client");
    await recovered.api.session();
    expect(await recovered.api.resumeAsk(recovered.savedAskRequest()!)).toEqual(
      original,
    );
    expect(
      fetch.mock.calls.filter(([, init]) => init?.method === "POST"),
    ).toHaveLength(1);
    expect(fetch.mock.calls.at(-1)?.[0]).toBe(
      `/api/ask/${encodeURIComponent(savedId)}`,
    );
  },
);

it("bookmarks an admitted Goal pursuit for reload without saving company text", async () => {
  const { api, savedAskRequest } = await import("./client");
  const fetch = vi.fn(async (input: RequestInfo | URL) =>
    String(input) === "/api/session"
      ? json(session())
      : json({
          status: "completed",
          conversation_id: "ask-goal",
          mode: "quick_answer",
          query: "Complete this goal.",
          goal_id: "atlas",
          message_receipt: {
            goal_pursuit: {
              pursuit_id: "pursuit-a",
              goal_id: "atlas",
              goal_version: "v1",
              version: 1,
              phase: "assess",
              status: "active",
              work_id: null,
              wait_reason: null,
              message: null,
            },
          },
        }),
  );
  vi.stubGlobal("fetch", fetch);
  await api.session();
  await api.ask(
    "Complete this goal.",
    "atlas",
    "auto",
    undefined,
    "goal-reading:atlas:v1",
  );
  expect(savedAskRequest()).toBe("ask-goal");
  expect(window.location.search).toContain("goal=atlas");
  expect(JSON.stringify({ ...sessionStorage })).not.toContain(
    "Complete this goal",
  );
});

it.each([
  {
    scope: "thread:planning",
    options: { thread_id: "planning" },
    bookmarkReply: true,
  },
  {
    scope: "goal-start:atlas:v1",
    options: { goal_version_id: "v1" },
    bookmarkReply: false,
  },
])(
  "recovers accepted Work from $scope without changing the open conversation",
  async ({ scope, options, bookmarkReply }) => {
    const { api, pendingAskRequest } = await import("./client");
    const id = "product-ask:accepted";
    const location = "/?view=work&thread=planning";
    window.history.replaceState({}, "", location);
    const onAccepted = vi.fn();
    const fetch = vi.fn(
      async (input: RequestInfo | URL, init?: RequestInit) => {
        const path = String(input);
        if (path === "/api/session") return json(session());
        if (path === "/api/ask" && init?.method === "POST") {
          expect(JSON.parse(String(init.body))).toMatchObject(options);
          return json({ conversation_id: id, status: "pending" });
        }
        if (path === `/api/ask/${encodeURIComponent(id)}/events`)
          return new Response("");
        if (path === `/api/ask/${encodeURIComponent(id)}`)
          return json(receipt(id));
        throw new Error(`Unexpected dispatch: ${path}`);
      },
    );
    vi.stubGlobal("fetch", fetch);
    await api.session();
    await expect(
      api.ask(
        "Complete this goal.",
        "atlas",
        "auto",
        options,
        scope,
        onAccepted,
        bookmarkReply,
      ),
    ).rejects.toMatchObject({ code: "answer_stream_interrupted" });
    expect(onAccepted).toHaveBeenCalledOnce();
    expect(pendingAskRequest(scope)).toBe(id);
    vi.resetModules();
    const recovered = await import("./client");
    await recovered.api.session();
    const answer = await recovered.api.resumeAsk(
      recovered.pendingAskRequest(scope)!,
      scope,
      bookmarkReply,
    );
    expect(answer.message_receipt?.work?.status).toBe("waiting");
    expect(recovered.pendingAskRequest(scope)).toBeNull();
    expect(window.location.pathname + window.location.search).toBe(location);
    expect(
      fetch.mock.calls.filter(([, init]) => init?.method === "POST"),
    ).toHaveLength(1);
  },
);
