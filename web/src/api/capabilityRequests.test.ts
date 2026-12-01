import { afterEach, expect, it, vi } from "vitest";
import { api } from "./client";
import { pendingOperation, sendOperation } from "./capabilityRequests";
afterEach(() => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
});
it("retains a lost-response command across reload and retries its exact body and ID", async () => {
  const operation = {
    path: "/capability-requests/r/commands",
    body: { command_id: "same-command", expected_version: 4, action: "commit" },
  };
  const fetch = vi
    .fn()
    .mockRejectedValueOnce(new TypeError("connection interrupted"))
    .mockResolvedValueOnce(
      new Response(
        JSON.stringify({ request: { request_id: "r" }, replayed: true }),
      ),
    );
  vi.stubGlobal("fetch", fetch);
  await expect(sendOperation("maya", operation)).rejects.toThrow("interrupted");
  const saved = pendingOperation("maya");
  expect(saved).toEqual(operation);
  await expect(
    sendOperation("maya", { ...operation, body: { command_id: "new" } }),
  ).rejects.toThrow("saved pending");
  expect(fetch).toHaveBeenCalledTimes(1);
  expect(await sendOperation("maya", saved!, true)).toMatchObject({
    replayed: true,
  });
  expect(fetch.mock.calls[0][1].body).toBe(fetch.mock.calls[1][1].body);
  expect(pendingOperation("maya")).toBeNull();
});
it("surfaces actionable conflicts and permits an explicitly corrected command", async () => {
  const fetch = vi
    .fn()
    .mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          error: "capability_request_conflict",
          message: "Declared resource is already booked; choose another window",
        }),
        { status: 409 },
      ),
    )
    .mockResolvedValueOnce(
      new Response(JSON.stringify({ request: { status: "committed" } })),
    );
  vi.stubGlobal("fetch", fetch);
  await expect(
    sendOperation("maya", {
      path: "/capability-requests/r/commands",
      body: { command_id: "bad-window" },
    }),
  ).rejects.toThrow("choose another window");
  expect(pendingOperation("maya")).toBeNull();
  await expect(
    sendOperation("maya", {
      path: "/capability-requests/r/commands",
      body: { command_id: "corrected-window" },
    }),
  ).resolves.toMatchObject({ request: { status: "committed" } });
});
it("clears saved operational payloads when the person signs out", async () => {
  sessionStorage.setItem(
    "fyralis.operation.maya",
    JSON.stringify({ body: { note: "private" } }),
  );
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(new Response('{"authenticated":false}')),
  );
  await api.logout();
  expect(pendingOperation("maya")).toBeNull();
});
