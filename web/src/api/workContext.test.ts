import { afterEach, expect, it, vi } from "vitest";
import { workApi } from "./work";

afterEach(() => vi.unstubAllGlobals());

it("rejects the native empty context before rendering and accepts explicitly corrected host context", async () => {
  const fetch = vi
    .fn()
    .mockResolvedValueOnce(
      new Response(JSON.stringify({ improvement_available: false })),
    )
    .mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          actor_object_id: "operator",
          provider_object_id: "company",
          workspace_ids: ["company-files"],
          improvement_available: false,
        }),
      ),
    );
  vi.stubGlobal("fetch", fetch);
  await expect(workApi.context()).rejects.toThrow("Work context is incomplete");
  await expect(workApi.context()).resolves.toEqual({
    actor_object_id: "operator",
    provider_object_id: "company",
    workspace_ids: ["company-files"],
    improvement_available: false,
  });
  expect(fetch).toHaveBeenCalledTimes(2);
});

it.each([
  null,
  {
    actor_object_id: "operator",
    provider_object_id: null,
    workspace_ids: [],
  },
  {
    actor_object_id: "operator",
    provider_object_id: "company",
    workspace_ids: null,
  },
  {
    actor_object_id: "operator",
    provider_object_id: "company",
    workspace_ids: [42],
  },
])("keeps malformed native workspace data out of Work (%j)", async (value) => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(new Response(JSON.stringify(value))),
  );
  await expect(workApi.context()).rejects.toThrow("Work context is incomplete");
});
