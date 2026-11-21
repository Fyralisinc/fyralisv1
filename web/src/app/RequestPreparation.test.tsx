import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { CapabilityRequests } from "./CapabilityRequests";

afterEach(() => vi.unstubAllGlobals());
it.each(["needs_clarification", "denied", "unavailable"])(
  "Request execution displays native %s instead of saved success",
  async (status) => {
    const record = {
      request_id: "r",
      version: 1,
      status: "in_progress",
      terms: {
        capability: { capability_id: "m", version: 1 },
        provider_object_id: "company",
        outcome: "Audit execution",
        quantity: "1",
        unit: "packet",
        destination: "local",
        specification: "Local",
        deliver_by: null,
        acceptance_criteria: ["Complete"],
      },
      requester_object_id: "actor",
      created_at: "2026-11-08T00:00:00Z",
      evidence_ids: [],
    };
    const context = {
      roles: ["execute"],
      actor_object_id: "actor",
      resources: [],
    };
    const json = (v: unknown) =>
      new Response(JSON.stringify(v), {
        headers: { "Content-Type": "application/json" },
      });
    const posts: Record<string, unknown>[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url, init) => {
        const path = String(url);
        if (path.endsWith("/r/work")) {
          const body = JSON.parse(init.body);
          posts.push(body);
          return body.values
            ? json({
                request: record,
                work: { request: { command_id: "native" } },
              })
            : json({
                request: record,
                preparation: {
                  status,
                  message: "Choose the current source",
                  slot: "source",
                  inputs: {
                    slots: [
                      { key: "source", type: "reference", required: true },
                    ],
                    values: {},
                    locked_values: {},
                    unknown_keys: [],
                  },
                },
              });
        }
        if (path.includes("/capabilities?")) return json({ items: [] });
        if (path.endsWith("/r"))
          return json({
            ...context,
            request: record,
            names: {},
            sources: [],
            work_available: true,
            work: [],
          });
        return json({ ...context, items: [record] });
      }),
    );
    const client = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    render(
      <QueryClientProvider client={client}>
        <CapabilityRequests
          providers={[{ object_id: "company", name: "Company" }]}
          actor="actor"
        />
      </QueryClientProvider>,
    );
    fireEvent.click(
      await screen.findByRole("button", { name: /Audit execution/ }),
    );
    fireEvent.click(
      await screen.findByRole("button", {
        name: "Execute the committed request",
      }),
    );
    expect(await screen.findByText("Choose the current source")).toBeVisible();
    expect(
      screen.queryByText("Saved to this request."),
    ).not.toBeInTheDocument();
    if (status === "needs_clarification") {
      fireEvent.change(screen.getByRole("textbox", { name: "source" }), {
        target: { value: "current-source" },
      });
      fireEvent.click(screen.getByRole("button", { name: "Use these inputs" }));
      expect(
        await screen.findByText(
          "Work started. Its progress is recorded below.",
        ),
      ).toBeVisible();
      expect(posts[1].values).toEqual({ source: "current-source" });
    }
    client.clear();
  },
);
