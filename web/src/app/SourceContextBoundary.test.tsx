import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, expect, it, vi } from "vitest";
import {
  useEvidence,
  useProductEvents,
  useStateContext,
} from "./useProductData";

const wrapper =
  (client: QueryClient) =>
  ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>{children}</QueryClientProvider>
  );
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

it("an open source follows access revocation and restoration on product events", async () => {
  vi.useFakeTimers();
  window.history.replaceState({}, "", "/");
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: Infinity } },
  });
  let allowed = true;
  let release!: (response: Response) => void;
  const firstEvent = new Promise<Response>((resolve) => {
    release = resolve;
  });
  let eventReads = 0;
  const frame = (sequence: string) =>
    new Response(
      `event: invalidate\ndata: {"publication_sequence":"${sequence}"}\n\n`,
      { headers: { "Content-Type": "text/event-stream" } },
    );
  const source = {
    evidence_id: "source",
    content: "Authorized source passage",
    source_created_at: "2026-06-09T12:00:00Z",
    source_updated_at: "2026-07-21T12:00:00Z",
    recorded_at: "2026-09-20T12:00:00Z",
  };
  const fetch = vi.fn(async (url: RequestInfo | URL) =>
    String(url) === "/api/events"
      ? ++eventReads === 1
        ? firstEvent
        : frame("restored")
      : new Response(
          JSON.stringify(allowed ? source : { error: "source_not_found" }),
          { status: allowed ? 200 : 404 },
        ),
  );
  vi.stubGlobal("fetch", fetch);
  const view = renderHook(
    () => {
      useProductEvents();
      return useEvidence("source");
    },
    { wrapper: wrapper(client) },
  );
  await vi.waitFor(() => expect(view.result.current.data).toEqual(source));
  await act(async () => {
    allowed = false;
    release(frame("revoked"));
    await vi.advanceTimersByTimeAsync(0);
  });
  await vi.waitFor(() => expect(view.result.current.isError).toBe(true));
  expect(view.result.current.data).toBeUndefined();
  await act(async () => {
    allowed = true;
    await vi.advanceTimersByTimeAsync(15_000);
  });
  await vi.waitFor(() => expect(view.result.current.data).toEqual(source));
  expect(
    fetch.mock.calls.filter(([url]) => String(url) === "/api/evidence/source"),
  ).toHaveLength(3);
  expect(eventReads).toBe(2);
  view.unmount();
  client.clear();
});

it("closing context cancels the pending read and reopening completes a fresh read", async () => {
  window.history.replaceState({}, "", "/");
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  let signal: AbortSignal | undefined;
  const page = {
    state_changes: [],
    capabilities: [],
    trajectory: null,
    next_cursor: null,
    complete: true,
  };
  const fetch = vi
    .fn()
    .mockImplementationOnce(
      (_url, init: RequestInit) =>
        new Promise((_resolve, reject) => {
          signal = init.signal!;
          signal.addEventListener("abort", () => reject(signal!.reason));
        }),
    )
    .mockResolvedValueOnce(new Response(JSON.stringify(page), { status: 200 }));
  vi.stubGlobal("fetch", fetch);
  const view = renderHook(({ open }) => useStateContext("goal", open), {
    initialProps: { open: true },
    wrapper: wrapper(client),
  });
  await waitFor(() => expect(signal).toBeDefined());
  view.rerender({ open: false });
  await waitFor(() => expect(signal!.aborted).toBe(true));
  expect(view.result.current.data).toBeUndefined();
  view.rerender({ open: true });
  await waitFor(() => expect(view.result.current.data?.complete).toBe(true));
  expect(fetch).toHaveBeenCalledTimes(2);
  view.unmount();
  client.clear();
});
