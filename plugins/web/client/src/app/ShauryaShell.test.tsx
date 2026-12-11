import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import type { DealerOrderJourney } from "../api/dealerOrderJourneys";
import type { SharedFollowUp } from "../api/recordFollowUps";
import { fixtureEvidence } from "../data/executiveFixture";
import { fixtureDecision } from "../data/fixture";
import { createPreviewApi } from "../preview/api";
import { useUI } from "../state/ui";
import { App } from "./App";

beforeEach(() => {
  // Start a new entry so a queued traversal from a previous test cannot overwrite this route.
  window.history.pushState({}, "", "/");
  window.dispatchEvent(new PopStateEvent("popstate"));
  HTMLElement.prototype.scrollIntoView = vi.fn();
});
afterEach(() => vi.unstubAllGlobals());

async function traverseHistory(delta: -1 | 1, search: string) {
  await act(async () => {
    window.history.go(delta);
    await waitFor(() => expect(window.location.search).toBe(search));
  });
}

function openApp(
  workspace = true,
  attentionAvailable = true,
  workflowHome = false,
  fetchWorkflows?: () => Response | Promise<Response>,
  {
    morningBrief = false,
    sessionReady,
    addressedDecision = false,
    followUp = false,
    sharedFollowUps,
    routeResponse,
  }: {
    morningBrief?: boolean;
    sessionReady?: Promise<void>;
    addressedDecision?: boolean;
    followUp?: boolean;
    sharedFollowUps?: () => SharedFollowUp[];
    routeResponse?: (url: string) => Response | undefined;
  } = {},
) {
  const preview = createPreviewApi();
  preview.delay(0);
  const fetch = vi.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
    const overridden = routeResponse?.(String(url));
    if (overridden) return overridden;
    const response = await preview.fetch(url, init);
    if (workspace && String(url).endsWith("/session")) {
      await sessionReady;
      const session = await response.json();
      return Response.json({
        ...session,
        company_name: "Shaurya Steel",
        operations: {
          ...session.operations,
          shaurya_workspace: true,
          ...(workflowHome ? { shaurya_workflow_home: true } : {}),
          ...(morningBrief ? { shaurya_morning_brief: true } : {}),
          ...(addressedDecision ? { decision_commit: false } : {}),
        },
      });
    }
    if (String(url).endsWith("/work/staff-cases/workspace"))
      return fetchWorkflows
        ? fetchWorkflows()
        : Response.json({
            workflows: [
              {
                kind: "collections",
                label: "Collections",
                status: "available",
                setup_available: false,
              },
              {
                kind: "orders",
                label: "Dealer orders",
                status: "setup_required",
                setup_available: true,
              },
              {
                kind: "management",
                label: "Management",
                status: "available",
                setup_available: false,
                management_delegation_available: false,
              },
              {
                kind: "dispatch",
                label: "Dispatch",
                status: "unavailable",
                setup_available: false,
              },
            ],
          });
    if (sharedFollowUps && String(url).endsWith("/workspace/follow-ups/shared"))
      return Response.json({ items: sharedFollowUps() });
    if (
      sharedFollowUps &&
      String(url).includes("/workspace/follow-ups/shared/")
    ) {
      const item = sharedFollowUps().find(({ id }) =>
        String(url).endsWith(`/shared/${id}`),
      );
      return item ? Response.json(item) : Response.json({}, { status: 404 });
    }
    if (String(url).endsWith("/workspace/attention"))
      return attentionAvailable
        ? Response.json({
            items: sharedFollowUps
              ? []
              : [
                  {
                    item_id: "one",
                    target: { kind: "work", work_id: "native-work" },
                    title: "Verify the allocation",
                    detail: null,
                    due_at: null,
                    state: "unresolved",
                    unread: true,
                  },
                  ...(addressedDecision
                    ? [
                        {
                          item_id: fixtureDecision.decision_id,
                          title: fixtureDecision.question,
                          target: {
                            kind: "decision",
                            decision_id: fixtureDecision.decision_id,
                          },
                          detail: fixtureDecision.blocking_reason,
                          due_at: null,
                          state: "unresolved",
                          unread: true,
                        },
                      ]
                    : []),
                  ...(followUp ? [invoiceFollowUp] : []),
                ],
          })
        : Response.json({ error: "unavailable" }, { status: 503 });
    if (followUp && String(url) === bankEvidencePath)
      return Response.json({
        ...fixtureEvidence["atlas-legal-review"],
        evidence_id: bankOriginal.evidence_id,
        source_locator: "workspace-artifact:bank:bank-allocations.csv:2",
        content:
          "bank-allocations.csv\nAccepted revision 2\n\nRow 7\nReed,F-71,BANK-R71-0801,75000,NPR",
      });
    if (
      addressedDecision &&
      String(url).endsWith("/decisions/" + fixtureDecision.decision_id)
    )
      return Response.json(fixtureDecision);
    if (
      addressedDecision &&
      String(url).endsWith("/evidence/atlas-legal-review")
    )
      return Response.json(fixtureEvidence["atlas-legal-review"]);
    return response;
  });
  vi.stubGlobal("fetch", fetch);
  vi.stubGlobal(
    "EventSource",
    class extends EventTarget {
      close() {}
    },
  );
  const ui = render(
    <QueryClientProvider
      client={
        new QueryClient({ defaultOptions: { queries: { retry: false } } })
      }
    >
      <App />
    </QueryClientProvider>,
  );
  return { ...ui, fetch, user: userEvent.setup() };
}

const bankOriginal = {
  evidence_id: "reed-bank-original",
  resource_id: "bank",
  artifact_id: "bank-allocations.csv",
  logical_revision: 2,
  row_numbers: [7],
  subscription_id: "finance-collections",
  snapshot_id: "finance-morning-two",
  case_id: "reed-71",
};
const bankEvidencePath =
  "/api/work/staff-cases/workspace/collections/cases/reed-71/evidence/" +
  "reed-bank-original?subscription_id=finance-collections&snapshot_id=finance-morning-two";
const invoiceFollowUp = {
  item_id: "reed-follow-up",
  target: {
    kind: "record_follow_up",
    workflow: "collections",
    direction: "sent",
    follow_up_id: "request-71",
    due_date: "2026-12-09",
  },
  title: "Reed / F-71",
  detail: "Accepted by Rita Shah (Sales)",
  due_at: null,
  state: "follow_up_accepted",
  unread: true,
  follow_up: {
    owner_label: "Rita Shah (Sales)",
    local_date: "2026-12-08",
    days_overdue: 0,
    accepted_at: "2026-12-07T09:00:00+05:45",
    accepted_local_date: "2026-12-07",
    reporting_timezone: "Asia/Kathmandu",
    latest_update: null,
    finance: {
      currency: "NPR",
      overdue_balance: "200000",
      net_posted_since_request: "75000",
      bank_source: bankOriginal,
      balance_source: { ...bankOriginal, evidence_id: "reed-aged-original" },
    },
  },
};

it("puts a signed shared follow-up before the agenda and cold-opens its exact read-only destination", async () => {
  const shared: SharedFollowUp = {
    id: "review-reed-71",
    record_label: "Reed / F-71",
    owner_label: "Rita Shah (Sales)",
    due_date: "2026-12-09",
    requested_at: "2026-12-05T09:00:00+05:45",
    accepted_at: "2026-12-07T09:00:00+05:45",
    status: "accepted",
    source: null,
    bank_source: null,
    finance: null,
  };
  let revoked = false;
  const open = () =>
    openApp(true, true, false, () => Response.json({ workflows: [] }), {
      morningBrief: true,
      sharedFollowUps: () => (revoked ? [] : [shared]),
    });
  const app = open();
  const brief = await screen.findByRole("main", { name: "Morning brief" });
  const section = await within(brief).findByRole("region", {
    name: "Follow-ups shared with you",
  });
  const agenda = within(brief).getByRole("heading", { name: "Meeting agenda" });
  expect(
    section.compareDocumentPosition(agenda) & Node.DOCUMENT_POSITION_FOLLOWING,
  ).toBeTruthy();
  expect(section).toHaveTextContent(/Rita Shah \(Sales\).*Accepted/);
  expect(section.querySelector("time")).toHaveAttribute(
    "datetime",
    shared.accepted_at,
  );
  const link = within(section).getByRole("link", { name: shared.record_label });
  const href = link.getAttribute("href")!;
  expect(new URL(href).search).toBe(
    "?view=alerts&sharedFollowUp=review-reed-71",
  );
  await app.user.click(link);
  const inbox = await screen.findByRole("region", {
    name: "Follow-ups shared with you",
  });
  expect(
    within(inbox).getByRole("button", {
      name: `View shared follow-up for ${shared.record_label}`,
    }),
  ).toHaveAttribute("aria-expanded", "true");
  await within(inbox).findByText(/originals require current access/i);
  expect(app.fetch.mock.calls.map(([url]) => String(url))).not.toContain(
    "/api/workspace/follow-ups/" + shared.id,
  );
  app.unmount();

  window.history.replaceState({}, "", href);
  window.dispatchEvent(new PopStateEvent("popstate"));
  const cold = open();
  await screen.findByText(/originals require current access/i);
  await cold.user.click(screen.getByRole("link", { name: "Fyralis home" }));
  const returned = await screen.findByRole("main", { name: "Morning brief" });
  await within(returned).findByRole("link", { name: shared.record_label });
  revoked = true;
  await cold.user.click(
    within(returned).getByRole("button", { name: "Refresh brief" }),
  );
  await waitFor(() =>
    expect(
      within(returned).queryByRole("region", {
        name: "Follow-ups shared with you",
      }),
    ).toBeNull(),
  );
  cold.unmount();

  window.history.replaceState({}, "", href);
  window.dispatchEvent(new PopStateEvent("popstate"));
  open();
  expect(
    await screen.findByText("Nothing needs your attention right now."),
  ).toBeVisible();
  expect(screen.queryByText(shared.record_label)).toBeNull();
});

it("signs into the executive front door without flashing a legacy page, and returns from a workflow", async () => {
  let resolveSession!: () => void;
  const sessionReady = new Promise<void>((resolve) => {
    resolveSession = resolve;
  });
  const { user, fetch } = openApp(true, true, true, undefined, {
    morningBrief: true,
    sessionReady,
  });
  expect(screen.getByText("Opening Fyralis…")).toBeVisible();
  expect(screen.queryByRole("button", { name: "Today" })).toBeNull();
  expect(screen.queryByRole("main", { name: "Work" })).toBeNull();
  expect(screen.queryByRole("main", { name: "Morning brief" })).toBeNull();
  resolveSession();
  expect(
    await screen.findByRole("main", { name: "Morning brief" }),
  ).toBeVisible();
  expect(screen.queryByRole("main", { name: "Workflows" })).toBeNull();
  await user.click(screen.getByRole("button", { name: "Workspace menu" }));
  const navigation = within(
    screen.getByRole("navigation", { name: "Main views" }),
  );
  const brief = navigation.getByRole("link", { name: "Today" });
  expect(brief).toHaveAttribute("aria-current", "page");
  expect(brief.getAttribute("href")).toMatch(/\?view=morning-brief$/);
  await user.click(
    await navigation.findByRole("link", { name: "Payment collections" }),
  );
  expect(window.location.search).toBe("?view=workflow&workflow=collections");
  expect(
    await screen.findByRole("link", { name: "Back to morning brief" }),
  ).toBeVisible();
  await traverseHistory(-1, "");
  expect(screen.getByRole("main", { name: "Morning brief" })).toBeVisible();
  await traverseHistory(1, "?view=workflow&workflow=collections");
  await user.click(screen.getByRole("link", { name: "Back to morning brief" }));
  expect(window.location.search).toBe("?view=morning-brief");
  expect(
    await screen.findByRole("main", { name: "Morning brief" }),
  ).toBeVisible();
  expect(
    fetch.mock.calls.every(
      ([, init]) => !init?.method || init.method === "GET",
    ),
  ).toBe(true);
});

it("opens Ask directly from the executive brief and sends without opening the menu", async () => {
  window.history.replaceState({}, "", "/?view=morning-brief");
  window.dispatchEvent(new PopStateEvent("popstate"));
  const { user, fetch } = openApp(true, true, false, undefined, {
    morningBrief: true,
  });
  expect(
    await screen.findByRole("main", { name: "Morning brief" }),
  ).toBeVisible();
  expect(window.location.search).toBe("?view=morning-brief");
  await user.click(screen.getByRole("button", { name: /^Ask Fyralis/ }));
  expect(screen.getByRole("main", { name: "Morning brief" })).toBeVisible();
  const composer = await screen.findByRole("region", { name: "Ask Fyralis" });
  fireEvent.change(
    within(composer).getByRole("textbox", { name: "Ask Fyralis" }),
    { target: { value: "What should I focus on first?" } },
  );
  await user.click(
    within(composer).getByRole("button", { name: "Send to Fyralis" }),
  );
  await screen.findByRole("main", { name: "Ask Fyralis conversation" });
  expect(
    fetch.mock.calls.filter(
      ([url, init]) => String(url).endsWith("/ask") && init?.method === "POST",
    ),
  ).toHaveLength(1);
  await user.click(screen.getByRole("link", { name: "Fyralis home" }));
  expect(window.location.search).toBe("?view=morning-brief");
  expect(
    await screen.findByRole("main", { name: "Morning brief" }),
  ).toBeVisible();
});

it("gives signed Finance staff an exact linked order review from Dealer Orders without a morning brief", async () => {
  window.history.replaceState({}, "", "/?view=workflow&workflow=orders");
  window.dispatchEvent(new PopStateEvent("popstate"));
  const subscription = { subscription_id: "finance-orders", status: "active" };
  const orders = {
    kind: "orders",
    label: "Dealer orders",
    status: "available",
    setup_available: false,
    subscriptions: [subscription],
  };
  const review: DealerOrderJourney = {
    dealer: "Amber Cement Store",
    order_number: "SO-53",
    order_line: "1",
    status: "ready_for_finance",
    hold_reason: "Overdue invoice INV-42",
    owner_label: "Finance desk",
    due_date: null,
    next_action: "Review the held order with the posted partial payment.",
    origin_invoice_number: "INV-42",
    origin_invoice_balance: "500000",
    origin_invoice_net_posted: "1500000",
    disputed_balance: "300000",
    undisputed_balance: "200000",
    signed_delivery_reference: null,
    issued_invoice_number: null,
    issued_invoice_balance: null,
    currency: "NPR",
    evidence_ids: ["approved-order-register"],
    origin_invoice_record: {
      subscription_id: "finance-collections",
      case_id: "invoice-case",
    },
    order_record: { subscription_id: "finance-orders", case_id: "order-case" },
  };
  const { user } = openApp(
    true,
    true,
    true,
    () => Response.json({ workflows: [orders] }),
    {
      routeResponse: (url) => {
        if (url.endsWith("/workspace/attention"))
          return Response.json({
            items: [],
            dealer_order_journeys: [
              review,
              {
                ...review,
                order_number: "SO-54",
                status: "evidence_requested",
              },
              { ...review, order_number: "SO-55", status: "released" },
              {
                ...review,
                order_number: "SO-56",
                order_record: {
                  subscription_id: "other-installation",
                  case_id: "order-case",
                },
              },
            ],
          });
        const path = new URL(url, "http://localhost");
        if (path.pathname.endsWith("/work/staff-cases/workspace/orders")) {
          const selected = path.searchParams.get("case_id");
          if (
            selected &&
            (selected !== "order-case" ||
              path.searchParams.get("subscription_id") !==
                subscription.subscription_id)
          ) {
            return Response.json({}, { status: 403 });
          }
          return Response.json({
            ...orders,
            scope_label: "My workflow subscriptions",
            management_delegation_available: false,
            subscription_id: subscription.subscription_id,
            snapshot_id: "orders-head",
            as_of: null,
            source_revision: "rev-1",
            stale: false,
            coverage: "current",
            sources: [],
            active_case_ids: [],
            selected_case: selected
              ? {
                  case_id: selected,
                  key: ["Amber Cement Store", "SO-53", "1"],
                  status: "open",
                  due_at: null,
                  work_ids: [],
                  work_links: [],
                  evidence: [],
                  reports: [],
                  measures: [],
                  next_actor: "Finance desk",
                  reply_review_available: false,
                  reply_waiting_for_source_refresh: false,
                  understanding: null,
                }
              : null,
            cases: [],
            selected_record: null,
            selection_id: selected,
            offset: 0,
            next_offset: null,
            domain: null,
            reporting_timezone: "Asia/Kathmandu",
            local_date: null,
            monitor: null,
            analytics: null,
          });
        }
      },
    },
  );
  const section = await screen.findByRole("region", {
    name: "Orders in Finance review",
  });
  expect(screen.queryByRole("main", { name: "Morning brief" })).toBeNull();
  expect(within(section).getByText("Ready for Finance review")).toBeVisible();
  expect(within(section).getByText("Waiting for more evidence")).toBeVisible();
  expect(within(section).queryByText(/SO-55|SO-56/)).toBeNull();
  await user.click(
    within(section).getByRole("link", { name: "Open order SO-53" }),
  );
  const current = new URLSearchParams(window.location.search);
  expect(current.get("workflow")).toBe("orders");
  expect(current.get("subscription")).toBe("finance-orders");
  expect(current.get("case")).toBe("order-case");
  expect(
    await screen.findByRole("region", {
      name: "Amber Cement Store · SO-53 · 1",
    }),
  ).toBeVisible();
});

it("keeps the default executive brief under its original bank evidence and returns to the opener", async () => {
  const { user, fetch } = openApp(true, true, true, undefined, {
    morningBrief: true,
    followUp: true,
  });
  const brief = await screen.findByRole("main", { name: "Morning brief" });
  expect(window.location.search).toBe("");
  const opener = await within(brief).findByRole("link", {
    name: "Open matched bank evidence for Reed / F-71",
  });
  await user.click(opener);
  const drawer = await screen.findByRole("dialog", { name: "Original source" });
  await within(drawer).findByText(/BANK-R71-0801/, { selector: "p" });
  expect(brief).toBeVisible();
  expect(window.location.href).toBe(opener.getAttribute("href"));
  expect(fetch.mock.calls.some(([url]) => url === bankEvidencePath)).toBe(true);
  expect(screen.queryByRole("main", { name: "Workflows" })).toBeNull();

  await user.click(
    within(drawer).getByRole("button", { name: "Close source" }),
  );
  await waitFor(() => expect(window.location.search).toBe(""));
  expect(brief).toBeVisible();
  expect(opener).toHaveFocus();

  await user.keyboard("{Enter}");
  await screen.findByRole("dialog", { name: "Original source" });
  act(() => window.history.back());
  await waitFor(() =>
    expect(
      screen.queryByRole("dialog", { name: "Original source" }),
    ).toBeNull(),
  );
  expect(window.location.search).toBe("");
  expect(brief).toBeVisible();
  expect(opener).toHaveFocus();
});

it("closes an executive decision original back to the same decision and restores each opener", async () => {
  const { user, fetch } = openApp(true, true, true, undefined, {
    morningBrief: true,
    addressedDecision: true,
  });
  const brief = await screen.findByRole("main", { name: "Morning brief" });
  const decisionOpener = await within(brief).findByRole("button", {
    name: fixtureDecision.question,
  });
  await user.click(decisionOpener);
  const decision = await screen.findByRole("dialog", {
    name: "Decision workspace",
  });
  const sourceOpener = await within(decision).findByRole("button", {
    name: "Decision source 1",
  });
  expect(
    within(decision).getByText(
      "Review only. Bring your preferred option to the meeting.",
    ),
  ).toBeVisible();
  expect(
    within(decision).getByRole("button", {
      name: fixtureDecision.options[0].description,
    }),
  ).toBeDisabled();
  await user.click(sourceOpener);
  const source = await screen.findByRole("dialog", { name: "Original source" });
  await within(source).findByText(
    fixtureEvidence["atlas-legal-review"].content,
    { selector: "p" },
  );
  expect(brief).toBeVisible();
  expect(screen.queryByRole("main", { name: "Workflows" })).toBeNull();
  const decisionSelections: (string | undefined)[] = [];
  const unsubscribe = useUI.subscribe((current, previous) => {
    if (current.selectedDecisionId !== previous.selectedDecisionId)
      decisionSelections.push(current.selectedDecisionId);
  });
  try {
    await user.click(
      within(source).getByRole("button", { name: "Close source" }),
    );
    await waitFor(() =>
      expect(new URLSearchParams(window.location.search).has("source")).toBe(
        false,
      ),
    );
    expect(decisionSelections).toEqual([]);
  } finally {
    unsubscribe();
  }
  expect(decision).toBeVisible();
  expect(sourceOpener).toHaveFocus();
  await user.click(sourceOpener);
  await screen.findByRole("dialog", { name: "Original source" });
  act(() => window.history.back());
  await waitFor(() =>
    expect(
      screen.queryByRole("dialog", { name: "Original source" }),
    ).toBeNull(),
  );
  expect(decision).toBeVisible();
  expect(sourceOpener).toHaveFocus();
  await user.click(
    within(decision).getByRole("button", { name: "Close decision workspace" }),
  );
  await waitFor(() =>
    expect(
      screen.queryByRole("dialog", { name: "Decision workspace" }),
    ).toBeNull(),
  );
  expect(decisionOpener).toHaveFocus();
  expect(brief).toBeVisible();
  expect(
    fetch.mock.calls.every(
      ([, init]) => !init?.method || init.method === "GET",
    ),
  ).toBe(true);
});

it("denies an executive bookmark for an ordinary workspace account and keeps its existing front door", async () => {
  window.history.replaceState({}, "", "/?view=morning-brief");
  window.dispatchEvent(new PopStateEvent("popstate"));
  const { user } = openApp(true, true, true);
  expect(
    await screen.findByText("Morning brief is unavailable for this account."),
  ).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Workspace menu" }));
  expect(screen.queryByRole("link", { name: "Today" })).toBeNull();
  await user.click(screen.getByRole("link", { name: "Workflows" }));
  expect(await screen.findByRole("main", { name: "Workflows" })).toBeVisible();
});

it("opens indexed workflows from the provider-free landing without sending an Ask", async () => {
  const { user, fetch } = openApp(true, true, true);
  const landing = await screen.findByRole("main", { name: "Workflows" });
  expect(
    within(landing).getByRole("heading", { name: "Workflows" }),
  ).toBeVisible();
  expect(
    within(landing).queryByRole("textbox", { name: "Ask Fyralis" }),
  ).toBeNull();
  expect(
    within(landing).queryByRole("link", { name: "Dispatch & delivery" }),
  ).toBeNull();
  const collections = await within(landing).findByRole("link", {
    name: "Payment collections",
  });
  expect(
    within(landing).getByRole("link", { name: "Dealer orders" }),
  ).toBeVisible();
  await user.click(collections);
  expect(window.location.search).toBe("?view=workflow&workflow=collections");
  expect(
    screen.queryByRole("link", { name: "Back to morning brief" }),
  ).toBeNull();
  act(() => window.history.back());
  const reopened = await screen.findByRole("main", { name: "Workflows" });
  await user.click(
    within(reopened).getByRole("link", { name: "Conversations" }),
  );
  expect(
    await screen.findByRole("heading", { name: "Conversations" }),
  ).toBeVisible();
  expect(screen.queryByRole("button", { name: "New conversation" })).toBeNull();
  expect(
    fetch.mock.calls.some(
      ([url, init]) => String(url).endsWith("/ask") && init?.method === "POST",
    ),
  ).toBe(false);
});

it("shows a slow, failed and recovered authorized workflow read without hiding the inbox", async () => {
  let finishInitialRead!: (response: Response) => void;
  const initialRead = new Promise<Response>((resolve) => {
    finishInitialRead = resolve;
  });
  const fetchWorkflows = vi
    .fn()
    .mockReturnValueOnce(initialRead)
    .mockImplementationOnce(() =>
      Response.json({
        workflows: [
          {
            kind: "collections",
            label: "Collections",
            status: "available",
            setup_available: false,
          },
        ],
      }),
    );
  const { user } = openApp(true, true, true, fetchWorkflows);
  const landing = await screen.findByRole("main", { name: "Workflows" });
  expect(within(landing).getByText("Loading workflows…")).toHaveAttribute(
    "role",
    "status",
  );
  expect(
    within(landing).getByRole("button", { name: "Open inbox" }),
  ).toBeVisible();
  finishInitialRead(Response.json({ error: "unavailable" }, { status: 503 }));
  const error = await within(landing).findByRole("alert");
  await user.click(within(error).getByRole("button", { name: "Try again" }));
  await user.click(
    await within(landing).findByRole("link", { name: "Payment collections" }),
  );
  expect(window.location.search).toBe("?view=workflow&workflow=collections");
  expect(fetchWorkflows).toHaveBeenCalledTimes(2);
});

it("keeps the inbox available for an account with no indexed workflows", async () => {
  openApp(true, true, true, () => Response.json({ workflows: [] }));
  const landing = within(
    await screen.findByRole("main", { name: "Workflows" }),
  );
  expect(
    await landing.findByText("No workflows are available for this account."),
  ).toBeVisible();
  expect(landing.getByRole("button", { name: "Open inbox" })).toBeVisible();
});

it("opens a native Ask composer for the opted-in session without submitting a question", async () => {
  const { user, fetch } = openApp();
  expect(
    await screen.findByRole("heading", { name: "Ask Fyralis" }),
  ).toBeVisible();
  expect(
    await screen.findByRole("textbox", { name: "Ask Fyralis" }),
  ).toBeVisible();
  const directory = screen.getByRole("region", { name: "Workflows" });
  expect(
    await within(directory).findByRole("link", { name: "Payment collections" }),
  ).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Workspace menu" }));
  const navigation = within(
    screen.getByRole("navigation", { name: "Main views" }),
  );
  expect(navigation.getByRole("link", { name: "Ask" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  expect(screen.getByText("Shaurya Steel")).toBeVisible();
  expect(
    await navigation.findByRole("link", { name: "Site electricity" }),
  ).toBeVisible();
  expect(
    await navigation.findByRole("link", { name: "Payment collections" }),
  ).toBeVisible();
  expect(navigation.getByRole("link", { name: "Dealer orders" })).toBeVisible();
  expect(
    navigation.getByRole("link", { name: "Needs my attention" }),
  ).toHaveAccessibleDescription("1 unread");
  await user.type(
    navigation.getByRole("searchbox", { name: "Filter workflows" }),
    "order",
  );
  expect(
    navigation.queryByRole("link", { name: "Payment collections" }),
  ).toBeNull();
  expect(navigation.getByRole("link", { name: "Dealer orders" })).toBeVisible();
  expect(
    navigation.queryByRole("link", { name: "Dispatch & delivery" }),
  ).toBeNull();
  expect(
    fetch.mock.calls.some(
      ([url, init]) => String(url).endsWith("/ask") && init?.method === "POST",
    ),
  ).toBe(false);
});

it("keeps a signed session without the workspace option in the legacy shell", async () => {
  const { fetch } = openApp(false);
  expect(await screen.findByRole("button", { name: "Today" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  expect(
    screen.queryByRole("link", { name: "Payment collections" }),
  ).toBeNull();
  expect(
    fetch.mock.calls.some(([url]) =>
      /workspace(\/attention)?$/.test(String(url)),
    ),
  ).toBe(false);
});

it("returns from native Goals to the Ask landing with browser Back", async () => {
  const { user } = openApp();
  await user.click(
    await screen.findByRole("button", { name: "Workspace menu" }),
  );
  await user.click(await screen.findByText("Company workspace"));
  await user.click(screen.getByRole("link", { name: "Company goals" }));
  expect(window.location.search).toBe("?view=company");
  act(() => window.history.back());
  await waitFor(() => expect(window.location.search).toBe(""));
  expect(
    await screen.findByRole("textbox", { name: "Ask Fyralis" }),
  ).toBeVisible();
});

it("opens native history and a saved thread as separate browser entries", async () => {
  const { user, fetch } = openApp();
  const composer = await screen.findByRole("region", { name: "Ask Fyralis" });
  const input = await within(composer).findByRole("textbox", {
    name: "Ask Fyralis",
  });
  fireEvent.change(input, {
    target: { value: "What should I focus on first?" },
  });
  await user.click(
    within(composer).getByRole("button", { name: "Send to Fyralis" }),
  );
  const conversation = await screen.findByRole("main", {
    name: "Ask Fyralis conversation",
  });
  expect(
    within(conversation).getByRole("textbox", { name: "Ask Fyralis" }),
  ).toBe(input);
  await waitFor(() =>
    expect(new URLSearchParams(window.location.search).has("thread")).toBe(
      true,
    ),
  );
  await user.click(
    within(conversation).getByRole("button", { name: "Conversations" }),
  );
  expect(
    await screen.findByRole("heading", { name: "Conversations" }),
  ).toBeVisible();
  expect(window.location.search).toBe("?view=ask&mode=history");
  act(() => window.history.back());
  await waitFor(() =>
    expect(new URLSearchParams(window.location.search).has("thread")).toBe(
      true,
    ),
  );
  expect(
    await screen.findByText("What should I focus on first?", {
      selector: ".conversation-question",
    }),
  ).toBeVisible();
  expect(
    fetch.mock.calls.filter(
      ([url, init]) => String(url).endsWith("/ask") && init?.method === "POST",
    ),
  ).toHaveLength(1);
});

it("leaves the notification count absent when the authorized read fails", async () => {
  const { user } = openApp(true, false);
  expect(
    await screen.findByText("Your inbox could not be loaded."),
  ).toBeVisible();
  await user.click(
    await screen.findByRole("button", { name: "Workspace menu" }),
  );
  expect(
    screen.getByRole("link", { name: "Needs my attention" }),
  ).not.toHaveAttribute("aria-describedby");
});
