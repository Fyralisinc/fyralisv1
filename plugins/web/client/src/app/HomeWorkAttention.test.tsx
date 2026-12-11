import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { HomeReplyHandoff, HomeWorkAttention } from "./HomeWorkAttention";
import { createPreviewApi } from "../preview/api";
import { api } from "../api/client";
import type { Assignment } from "../api/work";
import type { WorkFrame } from "../model";
import type { OperationRequest } from "../api/capabilityRequests";
const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
const frame = (
  id: string,
  reason: "human_decision" | "external_event" = "human_decision",
): WorkFrame => ({
  request: { command_id: id, outcome: `Work ${id}` },
  status: "waiting",
  version: 1,
  wait: { key: id, question: `Question ${id}`, reason },
  pending: null,
  messages: [],
  results: [],
});
const delivery = (id: string, recipient = "actor"): OperationRequest => ({
  request_id: id,
  version: 1,
  status: "needs_information",
  terms: {
    capability: { capability_id: "cap", version: 1 },
    provider_object_id: "company",
    outcome: `Delivery ${id}`,
    quantity: "1",
    unit: "packet",
    destination: "inbox",
    specification: "Reviewed brief",
    deliver_by: null,
    acceptance_criteria: ["Reviewer can use it"],
  },
  requester_object_id: "actor",
  created_at: "2026-11-09T12:00:00Z",
  evidence_ids: [],
  assessment: {
    learning_run_id: "saved",
    assessment: {
      capability: { capability_id: "cap", version: 1 },
      status: "needs_information",
      summary: "Missing review scope",
      missing_conditions: ["Review scope"],
    },
    human_question: {
      question: `What scope for ${id}?`,
      recipient_object_id: recipient,
      routing_reason: "Explicit recipient",
    },
  },
});
beforeEach(() => {
  sessionStorage.clear();
  window.history.replaceState({}, "", "/");
});
afterEach(() => vi.unstubAllGlobals());
it("opens the owning assignment from the committed reply shown on Home", async () => {
  const preview = createPreviewApi();
  preview.delay(0);
  vi.stubGlobal("fetch", async (url: RequestInfo | URL, init?: RequestInit) => {
    const path = String(url);
    if (path.includes("/api/work/replies/latest"))
      return json({
        handoff: {
          work_id: "saved-native-step",
          pursuit_id: "goal-pursuit:renewal",
          outcome: "Prepare the renewal brief",
          current_version: 9,
          status: "running",
          last_reply: {
            message: "Mira is the reviewer.",
            committed_version: 8,
          },
        },
      });
    if (
      path.startsWith("/api/work?") ||
      path.startsWith("/api/work/assignments")
    )
      return json({ items: [], next_cursor: null });
    return preview.fetch(url, init);
  });
  await api.session();
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const open = vi.fn();
  render(
    <QueryClientProvider client={client}>
      <HomeReplyHandoff actor="actor" onOpenWork={open} />
    </QueryClientProvider>,
  );
  const receipt = await screen.findByRole("link", {
    name: /Prepare the renewal brief/,
  });
  expect(receipt).toHaveTextContent("Reply saved");
  expect(receipt).toHaveTextContent("Fyralis is working on this.");
  expect(receipt).toHaveAttribute(
    "href",
    expect.stringContaining("work=goal-pursuit%3Arenewal"),
  );
  fireEvent.click(receipt);
  expect(open).toHaveBeenCalledWith("goal-pursuit:renewal");
});

async function setup(
  items = [delivery("mine"), delivery("someone-else", "other")],
  assignments: Assignment[] = [],
) {
  const preview = createPreviewApi(true);
  preview.delay(0);
  let fail = false;
  let replied = false;
  const fetch = vi.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
    const path = String(url);
    if (path.startsWith("/api/work/assignments"))
      return fail
        ? json({ error: "denied" }, 403)
        : json({ items: assignments, next_cursor: null });
    if (path.startsWith("/api/work?"))
      return fail
        ? json({ error: "offline" }, 503)
        : json({
            items: path.includes("needs_attention")
              ? []
              : replied
                ? []
                : [
                    frame("owned"),
                    frame("external", "external_event"),
                    {
                      ...frame("authorization"),
                      wait: {
                        ...frame("authorization").wait!,
                        native_decision_id: "exact-approval",
                      },
                    },
                    {
                      ...frame("goal work"),
                      request: {
                        ...frame("goal work").request,
                        goal_step: {
                          pursuit_id: "goal-pursuit:goal-work",
                        } as NonNullable<WorkFrame["request"]["goal_step"]>,
                      },
                    },
                  ],
            next_cursor: null,
          });
    if (path.startsWith("/api/capability-requests?"))
      return fail
        ? json({ error: "denied" }, 403)
        : json({
            roles: ["accept"],
            actor_object_id: "actor",
            resources: [],
            items,
          });
    return preview.fetch(url, init);
  });
  vi.stubGlobal("fetch", fetch);
  await api.session();
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const onOpenWork = vi.fn();
  const onOpenRequest = vi.fn();
  render(
    <QueryClientProvider client={client}>
      <HomeWorkAttention
        actor="actor"
        workAvailable
        providers={[{ object_id: "company", name: "Company" }]}
        active
        onOpenWork={onOpenWork}
        onOpenRequest={onOpenRequest}
      />
    </QueryClientProvider>,
  );
  return {
    client,
    fetch,
    onOpenWork,
    onOpenRequest,
    deny: () => {
      fail = true;
    },
    restore: () => {
      fail = false;
    },
    reply: () => {
      replied = true;
    },
  };
}
it("shows a stopped assessment separately from requests for input and opens the same assignment", async () => {
  const assignment: Assignment = {
    assignment_id: "goal-pursuit:blocked",
    pursuit_id: "goal-pursuit:blocked",
    goal_id: "goal",
    goal_version: "v1",
    title: "Review the renewal brief",
    instruction: "Complete this goal.",
    phase: "assess",
    status: "needs_attention",
    version: 3,
    wait_reason: "CodexCliProtocolError",
    current_goal: true,
  };
  const s = await setup(
    [],
    [
      assignment,
      {
        ...assignment,
        assignment_id: "goal-pursuit:historical",
        title: "Earlier assignment",
        current_goal: false,
      },
      {
        ...assignment,
        assignment_id: "goal-pursuit:approval",
        title: "Pending review",
        next_action: "approval",
      },
    ],
  );
  const stopped = within(
    await screen.findByRole("region", { name: "Work that stopped" }),
  );
  const open = stopped.getByRole("button", {
    name: /Review the renewal brief.*Assessment stopped before approval/,
  });
  expect(stopped.queryByText("Earlier assignment")).toBeNull();
  expect(stopped.queryByText("Pending review")).toBeNull();
  expect(
    within(
      screen.getByRole("region", { name: "Work needing your input" }),
    ).queryByText(assignment.title),
  ).toBeNull();
  fireEvent.click(open);
  expect(s.onOpenWork).toHaveBeenCalledWith(assignment.assignment_id);

  s.deny();
  await s.client.invalidateQueries({ queryKey: ["assignments"] });
  await waitFor(() =>
    expect(
      screen.queryByRole("region", { name: "Work that stopped" }),
    ).toBeNull(),
  );
});
it("UX01 shows only owned human Work and explicitly routed delivery input, opens exact targets and reconciles after reply", async () => {
  const s = await setup();
  const work = await screen.findByRole("button", {
    name: /Work owned.*Question owned/,
  });
  const delivery = await screen.findByRole("button", {
    name: /Delivery mine.*What scope for mine/,
  });
  expect(screen.queryByText("Work external")).toBeNull();
  expect(screen.queryByText("Work authorization")).toBeNull();
  expect(screen.queryByText("Delivery someone-else")).toBeNull();
  fireEvent.click(work);
  expect(s.onOpenWork).toHaveBeenCalledWith("owned");
  fireEvent.click(screen.getByRole("button", { name: /Work goal work/ }));
  expect(s.onOpenWork).toHaveBeenLastCalledWith("goal-pursuit:goal-work");
  fireEvent.click(delivery);
  expect(s.onOpenRequest).toHaveBeenCalledWith({
    providerId: "company",
    requestId: "mine",
  });
  s.reply();
  await s.client.invalidateQueries({ queryKey: ["work-attention"] });
  await waitFor(() => expect(screen.queryByText("Work owned")).toBeNull());
  expect(delivery).toBeVisible();
  expect(
    s.fetch.mock.calls.every(
      ([, init]) => !init?.method || init.method === "GET",
    ),
  ).toBe(true);
});
it("opens a reported delivery from the acceptor’s Home when another person requested it", async () => {
  const request: OperationRequest = {
    ...delivery("reported"),
    requester_object_id: "customer",
    status: "awaiting_acceptance",
    commitment: {
      actor_object_id: "planner",
      promised_by: "2026-11-09T20:00:00Z",
      reservation_reference: "Booking 31",
    },
    report: {
      actor_object_id: "loader",
      completed: true,
      evidence_id: "weighbridge-ticket",
      note: "Delivered to the agreed destination",
      observed_at: "2026-11-09T14:00:00Z",
      quantity: "1",
      unit: "packet",
    },
  };
  const { onOpenRequest } = await setup([request]);
  const review = await screen.findByRole("button", { name: /Review delivery/ });
  fireEvent.click(review);
  expect(onOpenRequest).toHaveBeenCalledExactlyOnceWith({
    providerId: "company",
    requestId: request.request_id,
  });
});
it("UX01/14 suppresses denied cached attention, identifies incompleteness and explicitly retries to restore current inputs", async () => {
  const s = await setup();
  await screen.findByText("Work owned");
  await screen.findByText("Delivery mine");
  s.deny();
  await s.client.invalidateQueries();
  const error = await screen.findByRole("alert");
  expect(error).toHaveTextContent("attention list may be incomplete");
  expect(screen.queryByText("Work owned")).toBeNull();
  expect(screen.queryByText("Delivery mine")).toBeNull();
  s.restore();
  fireEvent.click(
    within(error).getByRole("button", { name: "Check work again" }),
  );
  expect(await screen.findByText("Work owned")).toBeVisible();
  expect(await screen.findByText("Delivery mine")).toBeVisible();
  await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
});
