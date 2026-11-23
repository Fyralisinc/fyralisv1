import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import native from "../api/fixtures/native-goal-work-queued.json";
import { WorkHub } from "./WorkHub";

afterEach(() => vi.unstubAllGlobals());

it("keeps the real Work view recoverable across incomplete context, then opens the existing native Goal job", async () => {
  let corrected = false;
  const json = (value: unknown) =>
    new Response(JSON.stringify(value), {
      headers: { "Content-Type": "application/json" },
    });
  const fetch = vi.fn(async (input: RequestInfo | URL, _init?: RequestInit) => {
    const url = new URL(String(input), "http://localhost");
    if (url.pathname === "/api/work/context")
      return json(
        corrected
          ? {
              actor_object_id: "operator",
              provider_object_id: "company",
              workspace_ids: ["company-files"],
            }
          : { improvement_available: false },
      );
    if (url.pathname === "/api/work")
      return json({ items: [native.work], next_cursor: null });
    if (url.pathname === "/api/work/tools") return json({ tools: [] });
    if (url.pathname === `/api/work/${native.work.request.command_id}`)
      return json(native);
    if (url.pathname === "/api/artifacts")
      return json({
        index: {
          resource_id: "company-files",
          artifacts: [],
          next_offset: null,
          complete: true,
        },
      });
    throw new Error("Unexpected native route " + url.pathname);
  });
  vi.stubGlobal("fetch", fetch);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <WorkHub selectedWorkId={native.work.request.command_id} />
    </QueryClientProvider>,
  );
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Work context is incomplete",
  );
  corrected = true;
  await userEvent
    .setup()
    .click(screen.getByRole("button", { name: "Refresh work" }));
  const receipt = await screen.findByRole("region", { name: "Work progress" });
  expect(within(receipt).getByText(native.work.request.outcome)).toBeVisible();
  expect(within(receipt).getByRole("status")).toHaveTextContent("queued");
  expect(
    fetch.mock.calls.every(
      ([, init]) =>
        !init ||
        !(init as RequestInit).method ||
        (init as RequestInit).method === "GET",
    ),
  ).toBe(true);
});
