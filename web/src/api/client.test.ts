import { afterEach, describe, expect, it, vi } from "vitest";
import { fixtureCompany, fixtureGoals, fixtureFocus } from "../data/fixture";
import { activateBrowserSession, ApiError, api } from "./client";
import { workApi } from "./work";

const json = (body: unknown) =>
  new Response(JSON.stringify(body), {
    status: 200,
    headers: { "Content-Type": "application/json" },
  });

const readBlobText = (blob: Blob) =>
  new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.addEventListener("load", () => resolve(String(reader.result)));
    reader.addEventListener("error", () => reject(reader.error));
    reader.readAsText(blob);
  });

describe("product API client", () => {
  afterEach(async () => {
    // Each case owns a separate browser lifetime, including a prior suspended session.
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(json({ authenticated: false })),
    );
    await api.logout();
    vi.unstubAllGlobals();
  });

  it("downloads the exact artifact revision using the active browser session context", async () => {
    activateBrowserSession({
      authenticated: true,
      csrf_token: "csrf",
      actor_object_id: "requester",
      session_context: "bound-file",
      context_required: true,
    });
    const fetch = vi.fn().mockResolvedValue(
      new Response("approved bytes", {
        headers: { "X-Fyralis-Session-Context": "bound-file" },
      }),
    );
    vi.stubGlobal("fetch", fetch);
    const file = await workApi.download(
      {
        resource_id: "files",
        artifact_id: "case:release.md",
        logical_revision: 2,
        sha256: "digest",
        media_type: "text/markdown",
        byte_count: 14,
      },
      new AbortController().signal,
    );
    expect(await readBlobText(file)).toBe("approved bytes");
    const [path, init] = fetch.mock.calls[0];
    expect(path).toBe(
      "/api/artifacts/files/case%3Arelease.md?revision=2&download=1",
    );
    expect(init.credentials).toBe("same-origin");
    expect(init.headers.get("X-Fyralis-Session-Context")).toBe("bound-file");
  });

  it("withholds a download if the operator changes while the bytes arrive", async () => {
    activateBrowserSession({
      authenticated: true,
      csrf_token: "csrf",
      actor_object_id: "requester",
      session_context: "first-file",
      context_required: true,
    });
    const response = new Response("private bytes", {
      headers: { "X-Fyralis-Session-Context": "first-file" },
    });
    const blob = vi.spyOn(response, "blob").mockImplementation(async () => {
      activateBrowserSession({
        authenticated: true,
        csrf_token: "csrf-new",
        actor_object_id: "another",
        session_context: "second-file",
        context_required: true,
      });
      return new Blob(["private bytes"]);
    });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response));
    await expect(
      workApi.download(
        {
          resource_id: "files",
          artifact_id: "brief.md",
          logical_revision: 1,
          sha256: "digest",
          media_type: "text/markdown",
          byte_count: 13,
        },
        new AbortController().signal,
      ),
    ).rejects.toMatchObject({ status: 401, code: "session_changed" });
    expect(blob).toHaveBeenCalledOnce();
  });

  it("refreshes a shared-cookie CSRF mismatch once and replays the identical unexecuted command", async () => {
    const denied = () =>
      new Response(JSON.stringify({ error: "csrf_required" }), { status: 403 });
    const fetch = vi
      .fn()
      .mockResolvedValueOnce(
        json({ authenticated: true, csrf_token: "first-tab" }),
      )
      .mockResolvedValueOnce(denied())
      .mockResolvedValueOnce(
        json({ authenticated: true, csrf_token: "current-cookie" }),
      )
      .mockResolvedValueOnce(
        json({
          status: "completed",
          conversation_id: "same-command",
          answer: "Saved answer",
        }),
      );
    vi.stubGlobal("fetch", fetch);
    await api.session();
    expect((await api.ask("Show saved assessment", "atlas")).answer).toBe(
      "Saved answer",
    );
    const posts = fetch.mock.calls.filter(([path]) => path === "/api/ask");
    expect(posts).toHaveLength(2);
    expect(posts[1][1]?.body).toBe(posts[0][1]?.body);
    expect((posts[0][1]?.headers as Headers).get("X-Fyralis-CSRF")).toBe(
      "first-tab",
    );
    expect((posts[1][1]?.headers as Headers).get("X-Fyralis-CSRF")).toBe(
      "current-cookie",
    );
  });

  it.each(["goal_read_denied", "csrf_required"])(
    "preserves %s rejection without an unbounded session retry",
    async (code) => {
      const denied = () =>
        new Response(JSON.stringify({ error: code }), { status: 403 });
      const fetch = vi
        .fn()
        .mockImplementation(async (path) =>
          path === "/api/session"
            ? json({ authenticated: true, csrf_token: "current" })
            : denied(),
        );
      vi.stubGlobal("fetch", fetch);
      await expect(api.setGoalPinned("atlas", true)).rejects.toMatchObject({
        status: 403,
        code,
      });
      expect(
        fetch.mock.calls.filter(([path]) => path !== "/api/session"),
      ).toHaveLength(code === "csrf_required" ? 2 : 1);
      expect(
        fetch.mock.calls.filter(([path]) => path === "/api/session"),
      ).toHaveLength(code === "csrf_required" ? 1 : 0);
    },
  );

  it("does not replay a rejected command under a different person", async () => {
    const fetch = vi
      .fn()
      .mockResolvedValueOnce(
        json({
          authenticated: true,
          actor_object_id: "person-a",
          csrf_token: "first",
        }),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ error: "csrf_required" }), {
          status: 403,
        }),
      )
      .mockResolvedValueOnce(
        json({
          authenticated: true,
          actor_object_id: "person-b",
          csrf_token: "next",
        }),
      );
    vi.stubGlobal("fetch", fetch);
    await api.session();
    await expect(api.setGoalPinned("atlas", true)).rejects.toMatchObject({
      status: 401,
      code: "session_changed",
    });
    expect(
      fetch.mock.calls.filter(([path]) => path !== "/api/session"),
    ).toHaveLength(1);
  });

  it("reads one catalog page and preserves continuation for explicit load-more", async () => {
    const first = {
      ...fixtureCompany,
      goal_index: {
        goals: fixtureGoals.slice(0, 1),
        next_cursor: "frozen cursor/2",
      },
    };
    const fetch = vi
      .fn()
      .mockResolvedValueOnce(json(first))
      .mockResolvedValueOnce(json(fixtureCompany));
    vi.stubGlobal("fetch", fetch);
    expect(await api.company({ q: "audit target", pinned: true })).toEqual(
      first,
    );
    expect(fetch).toHaveBeenCalledOnce();
    expect(fetch.mock.calls[0][0]).toBe(
      "/api/company/cards?limit=20&q=audit+target&pinned=true",
    );
    await api.company({
      cursor: first.goal_index.next_cursor,
      q: "audit target",
      pinned: true,
    });
    expect(fetch.mock.calls[1][0]).toBe(
      "/api/company/cards?limit=20&cursor=frozen+cursor%2F2&q=audit+target&pinned=true",
    );
  });
  it("preserves outcome pagination and actual effect meaning", async () => {
    const page = {
      items: [
        {
          expectation: { expectation_id: "e1" },
          latest_assessment: {
            status: "completed",
            answer: {
              goal_outcome: {
                parent_effect: {
                  status: "not_supported",
                  summary: "No benefit supported",
                },
              },
            },
          },
        },
      ],
      next_cursor: "next",
      complete: false,
    };
    const fetch = vi.fn().mockResolvedValue(json(page));
    vi.stubGlobal("fetch", fetch);
    expect(await api.outcomes("goal/1")).toEqual(page);
    expect(fetch.mock.calls[0][0]).toBe(
      "/api/goals/goal%2F1/expectations?limit=20",
    );
  });
  it("reads the brief without eagerly requesting full State history", async () => {
    const focus = fixtureFocus("atlas");
    const brief = { ...focus, trajectory: null };
    const fetch = vi
      .fn()
      .mockResolvedValueOnce(json(brief))
      .mockResolvedValueOnce(json(focus));
    vi.stubGlobal("fetch", fetch);
    expect(await api.focus("atlas")).toEqual(brief);
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(fetch.mock.calls[0][0]).toBe("/api/goals/atlas/focus?context=brief");
  });

  it("ends a stalled brief request and allows an explicit retry", async () => {
    const controller = new AbortController();
    const deadline = vi
      .spyOn(AbortSignal, "timeout")
      .mockReturnValue(controller.signal);
    const focus = fixtureFocus("atlas");
    const fetch = vi
      .fn()
      .mockImplementationOnce(
        (_url, options: RequestInit) =>
          new Promise((_resolve, reject) => {
            options.signal!.addEventListener("abort", () =>
              reject(options.signal!.reason),
            );
          }),
      )
      .mockResolvedValueOnce(json(focus));
    vi.stubGlobal("fetch", fetch);
    try {
      const pending = api.focus("atlas");
      const failure = expect(pending).rejects.toMatchObject({
        name: "TimeoutError",
      });
      controller.abort(new DOMException("The read timed out", "TimeoutError"));
      await failure;
      expect(deadline).toHaveBeenCalledWith(45_000);
      deadline.mockReturnValue(new AbortController().signal);
      expect(await api.focus("atlas")).toEqual(focus);
      expect(fetch).toHaveBeenCalledTimes(2);
    } finally {
      deadline.mockRestore();
    }
  });

  it("ends a stalled context request and allows a fresh explicit retry", async () => {
    const controller = new AbortController();
    const deadline = vi
      .spyOn(AbortSignal, "timeout")
      .mockReturnValue(controller.signal);
    const context = {
      state_changes: [],
      capabilities: [],
      trajectory: null,
      complete: true,
      next_cursor: null,
    };
    const fetch = vi
      .fn()
      .mockImplementationOnce(
        (_url, options: RequestInit) =>
          new Promise((_resolve, reject) => {
            options.signal!.addEventListener("abort", () =>
              reject(options.signal!.reason),
            );
          }),
      )
      .mockResolvedValueOnce(json(context));
    vi.stubGlobal("fetch", fetch);
    try {
      const pending = api.context("goal/1", "next/page");
      const failure = expect(pending).rejects.toMatchObject({
        name: "TimeoutError",
      });
      controller.abort(
        new DOMException("Context read timed out", "TimeoutError"),
      );
      await failure;
      expect(deadline).toHaveBeenCalledWith(45_000);
      deadline.mockReturnValue(new AbortController().signal);
      expect(await api.context("goal/1", "next/page")).toEqual(context);
      expect(fetch.mock.calls[1][0]).toBe(
        "/api/goals/goal%2F1/context?limit=20&cursor=next%2Fpage",
      );
    } finally {
      deadline.mockRestore();
    }
  });

  it("cancels context on navigation without waiting for its deadline", async () => {
    const controller = new AbortController();
    vi.stubGlobal(
      "fetch",
      vi.fn(
        (_url, options: RequestInit) =>
          new Promise((_resolve, reject) => {
            options.signal!.addEventListener("abort", () =>
              reject(options.signal!.reason),
            );
          }),
      ),
    );
    const pending = api.context(undefined, undefined, controller.signal);
    const failure = expect(pending).rejects.toMatchObject({
      name: "AbortError",
    });
    controller.abort();
    await failure;
  });

  it("preserves content type and adds session CSRF to JSON mutations", async () => {
    const fetch = vi
      .fn()
      .mockResolvedValueOnce(
        json({ authenticated: true, csrf_token: "session-csrf" }),
      )
      .mockResolvedValueOnce(
        json({ answer: "Grounded answer", goal_id: "goal-1", replayed: false }),
      );
    vi.stubGlobal("fetch", fetch);

    await api.login("operator-secret");
    await api.ask("Why is Atlas blocked?", "goal-1");

    const headers = new Headers(fetch.mock.calls[1][1]?.headers);
    expect(headers.get("Content-Type")).toBe("application/json");
    expect(headers.get("X-Fyralis-CSRF")).toBe("session-csrf");
    expect(fetch.mock.calls[1][1]?.credentials).toBe("same-origin");
    expect(JSON.parse(fetch.mock.calls[1][1]?.body as string)).toEqual({
      question: "Why is Atlas blocked?",
      goal_id: "goal-1",
      mode: "auto",
      request_id: expect.any(String),
    });
  });

  it("resolves Next against the exact Goal and Gap versions", async () => {
    const fetch = vi.fn().mockResolvedValue(
      json({
        goal_id: "goal-1",
        goal_version_id: "goal-1-v2",
        gap_assessment_id: "gap-3",
        run_id: "next-1",
        status: "completed",
        freshness: "current",
        replayed: false,
      }),
    );
    vi.stubGlobal("fetch", fetch);
    vi.spyOn(crypto, "randomUUID").mockReturnValue(
      "00000000-0000-4000-8000-000000000001",
    );

    await api.resolveNext("goal-1", "goal-1-v2", "gap-3");

    expect(fetch.mock.calls[0][0]).toBe("/api/goals/goal-1/next/resolve");
    expect(JSON.parse(fetch.mock.calls[0][1]?.body as string)).toEqual({
      command_id: "00000000-0000-4000-8000-000000000001",
      expected_goal_version_id: "goal-1-v2",
      expected_gap_assessment_id: "gap-3",
    });
  });

  it("accepts the exact released Next proposal", async () => {
    const next = {
      goal_id: "goal-1",
      goal_version_id: "goal-1-v2",
      gap_assessment_id: "gap-3",
      run_id: "next/1",
      status: "completed" as const,
      freshness: "current" as const,
      proposal_digest: "proposal-7",
      replayed: false,
    };
    const fetch = vi.fn().mockResolvedValue(json(next));
    vi.stubGlobal("fetch", fetch);
    vi.spyOn(crypto, "randomUUID").mockReturnValue(
      "00000000-0000-4000-8000-000000000002",
    );

    await api.acceptNext(next);

    expect(fetch.mock.calls[0][0]).toBe(
      "/api/goals/goal-1/next/runs/next%2F1/accept",
    );
    expect(JSON.parse(fetch.mock.calls[0][1]?.body as string)).toEqual({
      command_id: "00000000-0000-4000-8000-000000000002",
      expected_goal_version_id: "goal-1-v2",
      expected_gap_assessment_id: "gap-3",
      proposal_digest: "proposal-7",
    });
  });

  it("updates a Goal pin through the protected product preference route", async () => {
    const fetch = vi
      .fn()
      .mockResolvedValue(json({ goal_id: "goal-1", pinned: true }));
    vi.stubGlobal("fetch", fetch);

    await api.setGoalPinned("goal-1", true);

    expect(fetch.mock.calls[0][0]).toBe("/api/goals/goal-1/home-preference");
    expect(fetch.mock.calls[0][1]?.method).toBe("PUT");
    expect(JSON.parse(fetch.mock.calls[0][1]?.body as string)).toEqual({
      goal_id: "goal-1",
      pinned: true,
    });
  });
});

describe("Ask surface ownership", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    sessionStorage.clear();
  });
  it("keeps inline pending recovery and cancellation separate from the global Ask", async () => {
    const { pendingAskRequest } = await import("./client");
    sessionStorage.setItem("fyralis.pendingAskRequest", "global-pending");
    const scope = "goal-reading:atlas:atlas-v1";
    let requestId = "";
    const fetch = vi.fn(
      async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url === "/api/ask") {
          requestId = `product-ask:${JSON.parse(String(init?.body)).request_id}`;
          return json({ status: "pending", conversation_id: requestId });
        }
        if (url.endsWith("/events")) throw new TypeError("stream disconnected");
        if (url.endsWith("/cancel")) return json({ status: "cancelled" });
        return json({
          status: "completed",
          conversation_id: requestId,
          mode: "quick_answer",
          query: "Explain",
          goal_id: "atlas",
          answer: "The original is still required.",
        });
      },
    );
    vi.stubGlobal("fetch", fetch);
    await expect(
      api.ask("Explain", "atlas", "quick_answer", undefined, scope),
    ).rejects.toThrow("stream disconnected");
    expect(pendingAskRequest(scope)).toBe(requestId);
    expect(pendingAskRequest()).toBe("global-pending");
    await api.cancelAsk(scope);
    expect(fetch.mock.calls.at(-1)?.[0]).toBe(
      `/api/ask/${encodeURIComponent(requestId)}/cancel`,
    );
    const answer = await api.resumeAsk(requestId, scope);
    expect(answer.answer).toContain("original");
    expect(pendingAskRequest(scope)).toBeNull();
    expect(pendingAskRequest()).toBe("global-pending");
    expect(
      fetch.mock.calls.filter(([url]) => String(url) === "/api/ask"),
    ).toHaveLength(1);
    expect(JSON.parse(String(fetch.mock.calls[0][1]?.body))).not.toHaveProperty(
      "pendingScope",
    );
  });
});
