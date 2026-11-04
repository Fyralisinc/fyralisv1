import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ReactNode } from "react";
import { ApiError, api } from "../api/client";
import { fixtureCompany } from "../data/fixture";
import { useCompany, useSetGoalPinned } from "./useProductData";
function setup() {
  window.history.replaceState({}, "", "/");
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>{children}</QueryClientProvider>
  );
  return { client, wrapper };
}
describe("bounded catalog continuity", () => {
  afterEach(() => vi.restoreAllMocks());
  it("loads the next page only when requested and retains visible goals", async () => {
    const { client, wrapper } = setup();
    const goals = fixtureCompany.goal_index.goals;
    const first = {
      ...fixtureCompany,
      goal_index: { goals: goals.slice(0, 1), next_cursor: "next" },
    };
    const second = {
      ...fixtureCompany,
      goal_index: { goals: goals.slice(1), next_cursor: null },
    };
    const read = vi
      .spyOn(api, "company")
      .mockResolvedValueOnce(first)
      .mockResolvedValueOnce(second);
    const { result, unmount } = renderHook(() => useCompany(true, "audit"), {
      wrapper,
    });
    await waitFor(() => expect(result.current.data).toBeDefined());
    expect(read).toHaveBeenCalledOnce();
    expect(result.current.data?.goal_index.goals).toHaveLength(1);
    await act(async () => {
      await result.current.fetchNextPage();
    });
    await waitFor(() =>
      expect(result.current.data?.goal_index.goals).toHaveLength(goals.length),
    );
    expect(read.mock.calls[1][0]).toMatchObject({ cursor: "next", q: "audit" });
    unmount();
    client.clear();
  });
  it("hides cached company reads when authorization is revoked", async () => {
    const { client, wrapper } = setup();
    client.setQueryData(["company", "", false], {
      pages: [fixtureCompany],
      pageParams: [null],
    });
    vi.spyOn(api, "company").mockRejectedValue(
      new ApiError(403, "not_authorized"),
    );
    const { result, unmount } = renderHook(() => useCompany(), { wrapper });
    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(result.current.data).toBeUndefined();
    unmount();
    client.clear();
  });
  it("cancels frozen catalog reads before applying a saved pin change", async () => {
    const { client, wrapper } = setup();
    client.setQueryData(["company", "", false], {
      pages: [fixtureCompany],
      pageParams: [null],
    });
    let signal: AbortSignal | undefined;
    vi.spyOn(api, "company")
      .mockImplementationOnce((options) => {
        signal = options?.signal;
        return new Promise(() => {});
      })
      .mockResolvedValue(fixtureCompany);
    vi.spyOn(api, "setGoalPinned").mockResolvedValue({
      goal_id: "atlas",
      pinned: false,
    });
    const { result, unmount } = renderHook(
      () => ({ company: useCompany(), pin: useSetGoalPinned() }),
      { wrapper },
    );
    await waitFor(() => expect(signal).toBeDefined());
    await act(async () => {
      await result.current.pin.mutateAsync({ goalId: "atlas", pinned: false });
    });
    expect(signal!.aborted).toBe(true);
    unmount();
    client.clear();
  });
});
