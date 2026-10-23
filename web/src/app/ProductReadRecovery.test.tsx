import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  fixtureDecision,
  fixtureDelegations,
  fixtureFocus,
  fixtureScenarios,
  fixtureWaiting,
} from "../data/fixture";
import { fixtureEvidence } from "../data/executiveFixture";
import {
  useDecision,
  useDelegations,
  useEvidence,
  useFocus,
  useOutcomes,
  usePersonalGoals,
  useScenarios,
  useWaiting,
} from "./useProductData";

const personal = { configured: false, view: null };
const source = fixtureEvidence["atlas-legal-review"];
const cases = [
  {
    name: "personal goals",
    key: ["personal-goals"],
    read: () => usePersonalGoals(),
    saved: personal,
    body: personal,
  },
  {
    name: "recorded requests",
    key: ["waiting"],
    read: () => useWaiting(),
    saved: fixtureWaiting,
    body: { items: fixtureWaiting },
  },
  {
    name: "goal details",
    key: ["focus", "atlas"],
    read: () => useFocus("atlas"),
    saved: fixtureFocus("atlas"),
    body: fixtureFocus("atlas"),
  },
  {
    name: "source",
    key: ["evidence", "atlas-legal-review"],
    read: () => useEvidence("atlas-legal-review"),
    saved: source,
    body: source,
  },
  {
    name: "decision",
    key: ["decision", "atlas-route"],
    read: () => useDecision("atlas-route"),
    saved: fixtureDecision,
    body: fixtureDecision,
  },
  {
    name: "outcome contracts",
    key: ["outcomes", "atlas"],
    read: () => useOutcomes("atlas"),
    saved: [],
    body: { items: [] },
  },
  {
    name: "routes",
    key: ["scenarios"],
    read: () => useScenarios(),
    saved: fixtureScenarios,
    body: fixtureScenarios,
  },
  {
    name: "authority",
    key: ["delegations"],
    read: () => useDelegations(),
    saved: fixtureDelegations,
    body: { items: fixtureDelegations },
  },
];

describe("successful detail reads", () => {
  afterEach(() => vi.unstubAllGlobals());
  it.each(cases)(
    "hides cached $name after failure and releases a successful explicit retry",
    async (entry) => {
      window.history.replaceState({}, "", "/");
      const client = new QueryClient({
        defaultOptions: { queries: { retry: false, staleTime: Infinity } },
      });
      const cached =
        entry.key[0] === "outcomes"
          ? {
              pages: [
                { items: entry.saved, next_cursor: null, complete: true },
              ],
              pageParams: [null],
            }
          : entry.saved;
      client.setQueryData(entry.key, cached);
      const fetch = vi
        .fn()
        .mockResolvedValueOnce(
          new Response(JSON.stringify({ error: "unavailable" }), {
            status: 503,
          }),
        )
        .mockResolvedValueOnce(
          new Response(JSON.stringify(entry.body), { status: 200 }),
        );
      vi.stubGlobal("fetch", fetch);
      const { result, unmount } = renderHook(() => entry.read(), {
        wrapper: ({ children }: { children: ReactNode }) => (
          <QueryClientProvider client={client}>{children}</QueryClientProvider>
        ),
      });
      expect(result.current.data).toEqual(entry.saved);
      await act(async () => {
        await result.current.refetch();
      });
      await waitFor(() => expect(result.current.isError).toBe(true));
      expect(client.getQueryData(entry.key)).toEqual(cached);
      expect(result.current.data).toBeUndefined();
      await act(async () => {
        await result.current.refetch();
      });
      await waitFor(() => expect(result.current.isSuccess).toBe(true));
      expect(result.current.data).toEqual(entry.saved);
      expect(fetch).toHaveBeenCalledTimes(2);
      unmount();
      client.clear();
    },
  );
});
