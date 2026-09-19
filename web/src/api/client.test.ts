import { afterEach, describe, expect, it, vi } from "vitest";
import { fixtureCompany, fixtureGoals } from "../data/fixture";
import { ApiError, api } from "./client";

const json = (body: unknown) =>
  new Response(JSON.stringify(body), {
    status: 200,
    headers: { "Content-Type": "application/json" },
  });

describe("product API client", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("loads every frozen company page using the existing batch size of 20", async () => {
    const first = {
      ...fixtureCompany,
      goal_index: {
        goals: fixtureGoals.slice(0, 1),
        next_cursor: "frozen cursor/2",
      },
      review_queue: {
        items: fixtureCompany.review_queue.items.slice(0, 1),
        next_cursor: "frozen cursor/2",
      },
    };
    const second = {
      ...fixtureCompany,
      goal_index: { goals: fixtureGoals.slice(1), next_cursor: null },
      review_queue: {
        items: fixtureCompany.review_queue.items.slice(1),
        next_cursor: null,
      },
    };
    const fetch = vi
      .fn()
      .mockResolvedValueOnce(json(first))
      .mockResolvedValueOnce(json(second));
    vi.stubGlobal("fetch", fetch);

    const company = await api.company();

    expect(company.goal_index.goals).toHaveLength(fixtureGoals.length);
    expect(company.review_queue.items).toHaveLength(
      fixtureCompany.review_queue.items.length,
    );
    expect(fetch).toHaveBeenNthCalledWith(
      1,
      "/api/company/home?limit=20",
      expect.anything(),
    );
    expect(fetch.mock.calls[1][0]).toBe(
      "/api/company/home?limit=20&cursor=frozen%20cursor%2F2",
    );
  });

  it("fails closed if a server repeats a pagination cursor", async () => {
    const repeated = {
      ...fixtureCompany,
      goal_index: { ...fixtureCompany.goal_index, next_cursor: "same" },
    };
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(() => json(repeated)),
    );

    await expect(api.company()).rejects.toEqual(
      new ApiError(502, "invalid_pagination"),
    );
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
  });
});
