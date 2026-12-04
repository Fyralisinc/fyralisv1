import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { expect, it, vi } from "vitest";
import { ApiError, request } from "../api/client";
import { ShauryaInbox } from "./ShauryaInbox";

vi.mock("../api/client", async () => ({
  ...(await vi.importActual("../api/client")),
  request: vi.fn(),
}));

it("shares only live status with a named reviewer, corrects a rejected choice, and removes access on revoke", async () => {
  const id = "fu-shared";
  const detailPath = `/workspace/follow-ups/${id}`;
  const label = "Reed dealer / F-71";
  const privateInstruction =
    "Call the dealer about their private payment plan.";
  const privateUpdate =
    "Their accountant reported a private transfer reference.";
  const ceo = { id: "ceo", label: "Aarav Shah, CEO" };
  const absent = { id: "unavailable", label: "Former reviewer" };
  const requestedAt = "2026-12-04T04:15:00Z";
  const acceptedAt = "2026-12-04T07:27:00Z";
  const dueDate = "2026-12-05";
  const agedSource = {
    artifact_id: "aged-invoices.csv",
    logical_revision: 4,
    row_numbers: [8],
  };
  const bankSource = {
    artifact_id: "bank.csv",
    logical_revision: 5,
    row_numbers: [19],
  };
  const evidencePaths: string[] = [];
  let actor = "finance";
  let shared = false;
  let accepted = false;
  let originalsAvailable = true;
  let temporaryOriginalFailure = false;
  let choices = [absent, ceo];
  const view = () => ({
    id,
    workflow: "collections",
    subscription_id: "install-1",
    case_id: "case-1",
    record_label: label,
    owner_id: "sales",
    owner_label: "Priya, Sales manager",
    requester_id: "finance",
    requester_label: "Finance lead",
    due_date: dueDate,
    requested_at: requestedAt,
    accepted_at: accepted ? acceptedAt : null,
    status: accepted ? "accepted" : "requested",
    can_accept: false,
    instruction: privateInstruction,
    updates: accepted
      ? [
          {
            id: "note-1",
            author_id: "sales",
            author_label: "Priya, Sales manager",
            text: privateUpdate,
            posted_at: acceptedAt,
          },
        ]
      : [],
    reviewer_choices: choices,
    shared_with: shared ? ceo : null,
  });
  vi.mocked(request).mockImplementation(
    async <T,>(path: string, init?: RequestInit) => {
      if (path === "/workspace/attention") return { items: [] } as T;
      if (path === "/workspace/follow-ups/shared")
        return {
          items:
            actor === ceo.id && shared
              ? [{ ...view(), source: null, bank_source: null }]
              : [],
        } as T;
      const unlocked = `/workspace/follow-ups/shared/${id}`;
      if (actor === ceo.id && shared && path === unlocked)
        return {
          ...view(),
          source: originalsAvailable ? agedSource : null,
          bank_source: originalsAvailable && accepted ? bankSource : null,
          finance:
            originalsAvailable && accepted
              ? {
                  currency: "NPR",
                  overdue_balance: "200000",
                  net_posted: "75000",
                }
              : null,
        } as T;
      if (actor === ceo.id && shared && path === `${unlocked}/source`) {
        evidencePaths.push(path);
        return {
          source_locator: "workspace-artifact:receivables:aged-invoices.csv:4",
          content:
            "aged-invoices.csv\nAccepted revision 4\n\nRow 8\nInvoice: F-71\nOverdue: 275000",
        } as T;
      }
      if (
        actor === ceo.id &&
        shared &&
        accepted &&
        path === `${unlocked}/bank-source`
      ) {
        if (temporaryOriginalFailure)
          throw new ApiError(503, "follow_up_unavailable");
        if (!originalsAvailable)
          throw new ApiError(404, "follow_up_unavailable");
        evidencePaths.push(path);
        return {
          source_locator: "workspace-artifact:receivables:bank.csv:5",
          content:
            "bank.csv\nAccepted revision 5\n\nRow 19\nInvoice: F-71\nApplied: 75000",
        } as T;
      }
      if (actor === "finance" && path === detailPath) return view() as T;
      if (actor === "finance" && path === `${detailPath}/share`) {
        if (init?.method === "DELETE") {
          shared = false;
          return view() as T;
        }
        if (init?.method === "POST") {
          const { reviewer_id } = JSON.parse(String(init.body));
          if (reviewer_id === absent.id) {
            choices = [ceo];
            throw new ApiError(
              400,
              "follow_up_invalid",
              "Choose an enrolled reviewer.",
            );
          }
          expect(reviewer_id).toBe(ceo.id);
          shared = true;
          return view() as T;
        }
      }
      throw new Error(`Unexpected request ${init?.method ?? "GET"} ${path}`);
    },
  );
  const client = new QueryClient();
  const desk = (who: string, followUpId?: string) => (
    <QueryClientProvider client={client}>
      <ShauryaInbox
        key={who}
        identity={who}
        followUpId={followUpId}
        reportingTimezone="Asia/Kathmandu"
        onOpenCase={vi.fn()}
        onOpenInbox={vi.fn()}
        onOpenDecision={vi.fn()}
        onOpenWork={vi.fn()}
      />
    </QueryClientProvider>
  );
  const user = userEvent.setup();
  const app = render(desk("finance", id));
  const reviewer = await screen.findByRole("combobox", { name: "Reviewer" });
  const share = screen.getByRole("button", { name: "Share status" });
  expect(share).toBeDisabled();
  await user.selectOptions(reviewer, absent.id);
  await user.click(share);
  expect(await screen.findByRole("alert")).toHaveTextContent(/reviewer/i);
  await user.selectOptions(reviewer, ceo.id);
  await user.click(share);
  expect(await screen.findByText(`Shared with ${ceo.label}.`)).toBeVisible();

  actor = ceo.id;
  app.rerender(desk(ceo.id));
  const section = await screen.findByRole("region", {
    name: "Follow-ups shared with you",
  });
  expect(within(section).getByText(label)).toBeVisible();
  expect(within(section).getByText("Priya, Sales manager")).toBeVisible();
  expect(section.querySelector(`time[datetime="${dueDate}"]`)).toBeVisible();
  expect(within(section).getByText("Awaiting acceptance")).toBeVisible();
  expect(screen.queryByText(privateInstruction)).toBeNull();
  expect(
    screen.queryByRole("button", {
      name: /Accept follow-up|Post update|Revoke access/,
    }),
  ).toBeNull();
  expect(
    screen.queryByRole("button", { name: "Open source record" }),
  ).toBeNull();
  const sharedDetails = within(section).getByRole("button", {
    name: `View shared follow-up for ${label}`,
  });
  await user.click(sharedDetails);
  await user.click(
    await within(section).findByRole("button", { name: "Open original" }),
  );
  expect(
    await within(section).findByText("Row 8 Invoice: F-71 Overdue: 275000"),
  ).toBeVisible();
  expect(
    within(section).queryByRole("button", {
      name: "Open matched bank evidence",
    }),
  ).toBeNull();
  expect(within(section).queryByText("Verified Finance records")).toBeNull();
  await user.click(sharedDetails);
  accepted = true;
  await user.click(await screen.findByRole("button", { name: "Refresh" }));
  expect(await within(section).findByText("Accepted")).toBeVisible();
  expect(section.querySelector(`time[datetime="${acceptedAt}"]`)).toBeVisible();
  expect(screen.queryByText(privateUpdate)).toBeNull();
  await user.click(sharedDetails);
  const figures = await within(section).findByRole("region", {
    name: "Verified Finance records",
  });
  expect(within(figures).getByText("NPR 200,000 overdue")).toBeVisible();
  expect(
    within(figures).getByText("NPR 75,000 net matched bank postings"),
  ).toBeVisible();
  await user.click(
    await within(section).findByRole("button", {
      name: "Open matched bank evidence",
    }),
  );
  expect(
    await within(section).findByText("Row 19 Invoice: F-71 Applied: 75000"),
  ).toBeVisible();
  expect(evidencePaths).toEqual([
    `/workspace/follow-ups/shared/${id}/source`,
    `/workspace/follow-ups/shared/${id}/bank-source`,
  ]);
  const bankButton = within(section).getByRole("button", {
    name: "Open matched bank evidence",
  });
  await user.click(bankButton);
  temporaryOriginalFailure = true;
  await user.click(bankButton);
  await within(section).findByRole("alert");
  expect(within(section).queryByText("NPR 200,000 overdue")).toBeNull();
  temporaryOriginalFailure = false;
  const queryKey = ["shared-record-follow-up", ceo.id, id];
  const previousDetail = client.getQueryData(queryKey);
  await act(() => client.refetchQueries({ queryKey }));
  expect(client.getQueryData(queryKey)).toBe(previousDetail);
  expect(await within(section).findByText("NPR 200,000 overdue")).toBeVisible();

  await user.click(bankButton);
  originalsAvailable = false;
  await user.click(bankButton);
  expect(await within(section).findByRole("alert")).toHaveTextContent(
    "Ask Finance to re-share the current original.",
  );
  expect(within(section).queryByText("NPR 200,000 overdue")).toBeNull();
  expect(
    within(section).queryByText("NPR 75,000 net matched bank postings"),
  ).toBeNull();
  await user.click(screen.getByRole("button", { name: "Refresh" }));
  expect(
    await within(section).findByText(
      /originals require current access to the source/i,
    ),
  ).toHaveTextContent("ask Finance to re-share the current originals");
  expect(within(section).queryByText("Verified Finance records")).toBeNull();

  actor = "finance";
  app.rerender(desk("finance", id));
  await user.click(
    await screen.findByRole("button", { name: "Revoke access" }),
  );
  expect(
    await screen.findByRole("combobox", { name: "Reviewer" }),
  ).toBeVisible();
  actor = ceo.id;
  app.rerender(desk(ceo.id));
  await screen.findByText("Nothing needs your attention right now.");
  expect(screen.queryByText(label)).toBeNull();

  actor = "finance";
  app.rerender(desk("finance", id));
  await user.selectOptions(
    await screen.findByRole("combobox", { name: "Reviewer" }),
    ceo.id,
  );
  await user.click(screen.getByRole("button", { name: "Share status" }));
  expect(await screen.findByText(`Shared with ${ceo.label}.`)).toBeVisible();
  originalsAvailable = true;
  actor = ceo.id;
  app.rerender(desk(ceo.id));
  expect(await screen.findByText("Accepted")).toBeVisible();
  await user.click(
    screen.getByRole("button", { name: `View shared follow-up for ${label}` }),
  );
  await user.click(
    await screen.findByRole("button", { name: "Open matched bank evidence" }),
  );
  expect(
    await screen.findByText("Row 19 Invoice: F-71 Applied: 75000"),
  ).toBeVisible();
  expect(screen.getByText("NPR 200,000 overdue")).toBeVisible();
});

it("opens exact signed destinations and keeps an acknowledged staff reply visible while Work waits", async () => {
  const inboxPath = "/workspace/attention";
  const questionPath = "/work/web-staff-questions/q-exact";
  const question = {
    question_id: "q-exact",
    case_id: "case-exact",
    owner_id: "finance",
    recipient: "sales",
    question: "Can you confirm the revised payment date?",
    sent_at: "2026-12-01T08:00:00Z",
    channel: "web",
    replies: [] as { message_id: string; text: string; received_at: string }[],
  };
  const entries = [
    {
      item_id: "question-receipt",
      target: {
        kind: "staff_question",
        question_id: "q-exact",
        channel: "web",
      },
      title: question.question,
    },
    {
      item_id: "case-receipt",
      target: {
        kind: "case",
        workflow: "collections",
        case_id: "case-exact",
        subscription_id: "install-exact",
      },
      title: "Case for INV-001",
    },
    {
      item_id: "decision-receipt",
      target: { kind: "decision", decision_id: "decision-exact" },
      title: "Confirm approval",
    },
    {
      item_id: "work-receipt",
      target: { kind: "work", work_id: "work-exact" },
      title: "Work needs clarification",
    },
  ];
  const read = new Set<string>();
  vi.mocked(request).mockImplementation(
    async <T,>(path: string, init?: RequestInit) => {
      if (path === inboxPath) {
        return {
          items: entries.map((entry) => ({
            ...entry,
            unread: !read.has(entry.item_id),
            state:
              entry.item_id === "question-receipt" && question.replies.length
                ? "reply_received"
                : "unresolved",
            detail: null,
            due_at: null,
          })),
        } as T;
      }
      if (path === questionPath && init?.method === "POST") {
        const body = JSON.parse(String(init.body));
        const reply = { ...body, received_at: "2026-12-07T03:17:00Z" };
        question.replies.push(reply);
        return { reply } as T;
      }
      if (path === questionPath) return { question } as T;
      const receipt = path.match(/\/workspace\/attention\/([^/]+)\/read$/);
      if (receipt && init?.method === "POST") {
        read.add(receipt[1]);
        return { item_id: receipt[1], unread: false } as T;
      }
      throw new Error("Unexpected request: " + path);
    },
  );
  const onOpenCase = vi.fn();
  const onOpenDecision = vi.fn();
  const onOpenWork = vi.fn();
  function Workspace() {
    const [selected, select] = useState<string>();
    const [compact, preview] = useState(true);
    return (
      <ShauryaInbox
        identity="signed-sales"
        compact={compact}
        questionId={selected}
        reportingTimezone="Asia/Kathmandu"
        webStaffQuestions
        onOpenInbox={(id) => {
          select(id);
          preview(false);
        }}
        onOpenCase={onOpenCase}
        onOpenDecision={onOpenDecision}
        onOpenWork={onOpenWork}
      />
    );
  }

  const user = userEvent.setup();
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <Workspace />
    </QueryClientProvider>,
  );
  await screen.findByRole("button", {
    name: /Can you confirm the revised payment date/,
  });
  expect(
    screen.queryByRole("button", { name: /Work needs clarification/ }),
  ).toBeNull();
  await user.click(screen.getByRole("button", { name: "Open inbox" }));
  expect(
    screen.getByRole("heading", { name: "Needs my attention", level: 1 }),
  ).toBeVisible();
  await user.click(
    screen.getByRole("button", { name: /^Workflow follow-up ·.* INV-001/ }),
  );
  expect(onOpenCase).toHaveBeenCalledWith(
    "collections",
    "case-exact",
    "install-exact",
  );
  await user.click(
    screen.getByRole("button", { name: /^Decision ·.* Confirm approval/ }),
  );
  expect(onOpenDecision).toHaveBeenCalledWith("decision-exact");
  await user.click(
    screen.getByRole("button", { name: /^Work ·.* Work needs clarification/ }),
  );
  expect(onOpenWork).toHaveBeenCalledWith("work-exact");
  await user.click(
    screen.getByRole("button", { name: /Staff question.*Can you confirm/ }),
  );
  const response = await screen.findByRole("textbox", { name: "Your reply" });
  await user.type(response, "Monday");
  await user.click(screen.getByRole("button", { name: "Send reply" }));
  expect(await screen.findByText("Reply received.")).toBeVisible();
  const stamp = document.querySelector('time[datetime="2026-12-07T03:17:00Z"]');
  expect(stamp).toHaveTextContent(/Dec 7, 2026.*9:02/);
  await user.click(screen.getByRole("button", { name: "Back to inbox" }));
  const pending = await screen.findByRole("button", {
    name: /Reply received, Work pending/,
  });
  expect(within(pending).queryByText("Unread")).toBeNull();
  expect(read.has("question-receipt")).toBe(true);
});

it.each(["inbox", "direct link"])(
  "opens the owner's follow-up from %s without accepting it, and confirms the explicit retry",
  async (entry) => {
    const id = "fu-exact";
    const title = "Janaki Cement · INV-8 · 30 Nov cutoff";
    const whenAccepted = "2026-12-02T09:13:00Z";
    let acceptedAt: string | null = null;
    let attempts = 0;
    let receipt = false;
    let localDate = "2026-12-02";
    const detail = () => ({
      id,
      workflow: "collections",
      subscription_id: null,
      case_id: null,
      record_label: title,
      owner_id: "sales",
      owner_label: "Sales manager",
      requester_id: "ceo",
      requester_label: "Chief executive",
      due_date: "2026-12-02",
      ...(entry === "inbox" && {
        local_date: localDate,
        accepted_local_date: acceptedAt ? "2026-12-02" : null,
      }),
      requested_at: "2026-12-01T08:05:00Z",
      accepted_at: acceptedAt,
      status: acceptedAt ? "accepted" : "requested",
      instruction: "Confirm the dealer’s remittance date.",
      can_accept: !acceptedAt,
    });
    vi.mocked(request).mockImplementation(
      async <T,>(path: string, init?: RequestInit) => {
        if (path === "/workspace/attention")
          return {
            items: [
              {
                item_id: "inbound",
                target: {
                  kind: "record_follow_up",
                  workflow: "collections",
                  follow_up_id: id,
                  due_date: "2026-12-02",
                  direction: "received",
                },
                title,
                detail: "Requested by Chief executive",
                due_at: null,
                unread: !receipt,
                state: acceptedAt
                  ? "follow_up_accepted"
                  : "follow_up_requested",
              },
            ],
          } as T;
        if (
          path === "/workspace/attention/inbound/read" &&
          init?.method === "POST"
        ) {
          receipt = true;
          return { item_id: "inbound", unread: false } as T;
        }
        if (path === "/workspace/follow-ups/" + id) return detail() as T;
        if (
          path === "/workspace/follow-ups/" + id + "/accept" &&
          init?.method === "POST"
        ) {
          if (++attempts === 1) throw new Error("Temporary connection problem");
          acceptedAt = whenAccepted;
          return detail() as T;
        }
        throw new Error("Unexpected request: " + path);
      },
    );
    const onOpenCase = vi.fn();
    function Workspace() {
      const [followUpId, setFollowUp] = useState<string | undefined>(
        entry === "direct link" ? id : undefined,
      );
      return (
        <ShauryaInbox
          identity="signed-sales"
          followUpId={followUpId}
          onOpenFollowUp={setFollowUp}
          onOpenInbox={() => setFollowUp(undefined)}
          onOpenCase={onOpenCase}
          onOpenDecision={vi.fn()}
          onOpenWork={vi.fn()}
          reportingTimezone="Asia/Kathmandu"
        />
      );
    }
    const user = userEvent.setup();
    render(
      <QueryClientProvider client={new QueryClient()}>
        <Workspace />
      </QueryClientProvider>,
    );
    if (entry === "inbox")
      await user.click(
        await screen.findByRole("button", { name: /Follow-up.*Janaki/ }),
      );
    expect(await screen.findByRole("heading", { name: title })).toBeVisible();
    expect(screen.getByText(detail().instruction)).toBeVisible();
    expect(screen.getByText("Sales manager")).toBeVisible();
    expect(screen.getByText("Chief executive")).toBeVisible();
    expect(document.querySelector('time[datetime="2026-12-02"]')).toBeVisible();
    expect(
      entry === "inbox"
        ? screen.getByText(/Accept to confirm you’ll follow up by/)
        : screen.getByText(/Accept to confirm you’re taking ownership/),
    ).toBeVisible();
    expect(screen.queryByText(/The deadline has passed/)).toBeNull();
    expect(receipt).toBe(true);
    expect(attempts).toBe(0);
    expect(
      screen.queryByRole("button", { name: "Open source record" }),
    ).toBeNull();
    await user.click(screen.getByRole("button", { name: "Accept follow-up" }));
    expect(await screen.findByRole("alert")).toBeVisible();
    expect(
      document.querySelector('time[datetime="' + whenAccepted + '"]'),
    ).toBeNull();
    await user.click(
      await screen.findByRole("button", { name: "Accept follow-up" }),
    );
    await screen.findByText("Accepted by Sales manager");
    expect(
      document.querySelector('time[datetime="' + whenAccepted + '"]'),
    ).toBeVisible();
    expect(
      screen.queryByRole("button", { name: "Accept follow-up" }),
    ).toBeNull();
    localDate = "2026-12-03";
    await user.click(screen.getByRole("button", { name: "Back to inbox" }));
    await user.click(
      await screen.findByRole("button", { name: /Accepted.*Janaki/i }),
    );
    expect(await screen.findByText("Accepted by Sales manager")).toBeVisible();
    expect(attempts).toBe(2);
    expect(onOpenCase).not.toHaveBeenCalled();
  },
);

it("shows the CEO their sent requests, a fresh acceptance, and the authorized source record", async () => {
  const user = userEvent.setup();
  const onOpenCase = vi.fn();
  const id = "fu-founder";
  const title = "Inventory · Rewa D8 · 30 Nov cutoff";
  const instruction = "Check the 275 bags shown in yesterday’s ledger.";
  let accepted = false;
  let read = false;
  let resumeDetail!: () => void;
  const secondDetail = new Promise<void>((resolve) => {
    resumeDetail = resolve;
  });
  vi.mocked(request).mockImplementation(
    async <T,>(path: string, init?: RequestInit) => {
      if (path === "/workspace/attention")
        return {
          items: [
            {
              item_id: accepted ? "receipt" : "sent",
              target: {
                kind: "record_follow_up",
                workflow: "collections",
                follow_up_id: id,
                due_date: "2026-12-03",
                direction: "sent",
              },
              title,
              detail: accepted
                ? "Accepted by Dispatch lead"
                : "Waiting for Dispatch lead",
              due_at: null,
              unread: accepted && !read,
              state: accepted ? "follow_up_accepted" : "follow_up_requested",
            },
          ],
        } as T;
      if (path === "/workspace/follow-ups/" + id) {
        if (accepted) await secondDetail;
        return {
          id,
          workflow: "collections",
          subscription_id: "subscription",
          case_id: "case",
          record_label: title,
          owner_id: "dispatch",
          owner_label: "Dispatch lead",
          requester_id: "ceo",
          requester_label: "CEO",
          due_date: "2026-12-03",
          requested_at: "2026-12-01T06:00:00Z",
          accepted_at: accepted ? "2026-12-01T09:00:00Z" : null,
          status: accepted ? "accepted" : "requested",
          can_accept: false,
          instruction,
        } as T;
      }
      if (
        path === "/workspace/attention/receipt/read" &&
        init?.method === "POST"
      ) {
        read = true;
        return { item_id: "receipt", unread: false } as T;
      }
      throw Error("Unexpected request: " + path);
    },
  );
  function Workspace() {
    const [id, select] = useState<string>();
    return (
      <ShauryaInbox
        identity="signed-ceo"
        followUpId={id}
        onOpenFollowUp={select}
        onOpenCase={onOpenCase}
        onOpenInbox={() => select(undefined)}
        onOpenWork={vi.fn()}
        onOpenDecision={vi.fn()}
      />
    );
  }
  render(
    <QueryClientProvider
      client={
        new QueryClient({ defaultOptions: { queries: { staleTime: 15_000 } } })
      }
    >
      <Workspace />
    </QueryClientProvider>,
  );
  const pending = await screen.findByRole("button", {
    name: /Follow-up you sent.*Rewa/,
  });
  await user.click(pending);
  expect(
    await screen.findByText("Waiting for Dispatch lead to accept."),
  ).toBeVisible();
  expect(screen.queryByRole("button", { name: "Accept follow-up" })).toBeNull();
  await user.click(screen.getByRole("button", { name: "Back to inbox" }));
  accepted = true;
  await user.click(await screen.findByRole("button", { name: "Refresh" }));
  const notice = await screen.findByRole("button", {
    name: /Follow-up you sent.*Accepted.*Unread.*Rewa/i,
  });
  await user.click(notice);
  expect(screen.getByText("Loading follow-up…")).toBeVisible();
  expect(screen.queryByText("Waiting for Dispatch lead to accept.")).toBeNull();
  expect(read).toBe(false);
  resumeDetail();
  expect(await screen.findByText("Accepted by Dispatch lead")).toBeVisible();
  const original = screen.getByText("Original instruction").parentElement!;
  expect(within(original).getByText(instruction)).toBeVisible();
  expect(
    original.querySelector('time[datetime="2026-12-01T06:00:00Z"]'),
  ).toBeVisible();
  expect(
    document.querySelector('time[datetime="2026-12-01T09:00:00Z"]'),
  ).toBeVisible();
  expect(read).toBe(true);
  expect(screen.queryByRole("button", { name: "Accept follow-up" })).toBeNull();
  await user.click(screen.getByRole("button", { name: "Open source record" }));
  expect(onOpenCase).toHaveBeenCalledWith(
    "collections",
    "case",
    "subscription",
  );
});

it("accepts a missed deadline, then keeps the owner's next expected update through retry and CEO readback", async () => {
  const user = userEvent.setup();
  const recordId = "fu-progress";
  const message =
    "The dealer’s accountant is checking the transfer. I’ll confirm the reference by 11 am tomorrow.";
  const dueDate = "2026-12-07";
  const acceptedAt = "2026-12-07T18:25:00Z";
  const postedAt = "2026-12-07T18:30:00Z";
  let actor = "sales";
  let accepted = false;
  let read: string | null = null;
  const commands: Record<string, string>[] = [];
  const updates: {
    id: string;
    author_id: string;
    author_label: string;
    text: string;
    posted_at: string;
  }[] = [];
  const view = () => ({
    id: recordId,
    workflow: "collections",
    subscription_id: actor === "ceo" ? "sub" : null,
    case_id: actor === "ceo" ? "source" : null,
    record_label: "Janaki / F-01",
    owner_id: "sales",
    owner_label: "Sales manager",
    requester_id: "ceo",
    requester_label: "CEO",
    due_date: dueDate,
    local_date: "2026-12-08",
    requested_at: "2026-12-07T06:00:00Z",
    accepted_at: accepted ? acceptedAt : null,
    accepted_local_date: accepted ? "2026-12-08" : null,
    status: accepted ? "accepted" : "requested",
    can_accept: actor === "sales" && !accepted,
    can_update: actor === "sales" && accepted,
    instruction: "Check the dealer's payment.",
    updates: [...updates],
    latest_update_id: updates.at(-1)?.id ?? null,
    updated_at: updates.at(-1)?.posted_at ?? null,
  });
  vi.mocked(request).mockImplementation(
    async <T,>(path: string, init?: RequestInit) => {
      if (path === "/workspace/attention")
        return {
          items:
            actor === "ceo"
              ? [
                  {
                    item_id: "latest-note",
                    target: {
                      kind: "record_follow_up",
                      workflow: "collections",
                      follow_up_id: recordId,
                      direction: "sent",
                      due_date: dueDate,
                      latest_update_id: "note-1",
                    },
                    title: "Janaki / F-01",
                    detail: "Update from Sales manager",
                    due_at: null,
                    state: "follow_up_updated",
                    unread: !read,
                  },
                ]
              : [],
        } as T;
      if (path === "/workspace/attention/latest-note/read") {
        read = actor;
        return { item_id: "latest-note", unread: false } as T;
      }
      if (path === "/workspace/follow-ups/" + recordId) return view() as T;
      if (
        path === "/workspace/follow-ups/" + recordId + "/accept" &&
        init?.method === "POST"
      ) {
        accepted = true;
        return view() as T;
      }
      if (
        path === "/workspace/follow-ups/" + recordId + "/updates" &&
        init?.method === "POST"
      ) {
        const cmd = JSON.parse(String(init.body));
        commands.push(cmd);
        if (commands.length === 1) {
          updates.push({
            id: "note-1",
            author_id: "sales",
            author_label: "Sales manager",
            text: cmd.text,
            posted_at: postedAt,
          });
          throw new Error("Lost the response");
        }
        return view() as T;
      }
      throw new Error(path);
    },
  );
  function Desk({ who, selected }: { who: string; selected?: string }) {
    const [id, select] = useState<string | undefined>(selected);
    return (
      <ShauryaInbox
        identity={who}
        followUpId={id}
        reportingTimezone="Asia/Kathmandu"
        onOpenFollowUp={select}
        onOpenCase={vi.fn()}
        onOpenDecision={vi.fn()}
        onOpenWork={vi.fn()}
        onOpenInbox={() => select(undefined)}
      />
    );
  }
  const wrapper = (who: string, selected?: string) => (
    <QueryClientProvider client={client}>
      <Desk key={who} who={who} selected={selected} />
    </QueryClientProvider>
  );
  const client = new QueryClient();
  const app = render(wrapper("sales", recordId));
  const originalDueDate = () =>
    screen
      .getByText("Original due date")
      .nextElementSibling?.querySelector("time");
  const accept = await screen.findByRole("button", {
    name: "Accept follow-up",
  });
  expect(originalDueDate()).toHaveAttribute("datetime", dueDate);
  expect(screen.getByText(/The deadline has passed/)).toBeVisible();
  expect(screen.queryByText(/confirm you’ll follow up by/)).toBeNull();
  expect(accepted).toBe(false);
  await user.click(accept);
  expect(
    await screen.findByText("Accepted late by Sales manager"),
  ).toBeVisible();
  expect(
    document.querySelector(`time[datetime="${acceptedAt}"]`),
  ).toHaveTextContent(/Dec 8, 2026/);
  expect(originalDueDate()).toHaveAttribute("datetime", dueDate);
  const note = await screen.findByRole("textbox", { name: "Your update" });
  expect(note).toHaveAccessibleDescription(
    "Include when you expect to give your next update.",
  );
  await user.type(note, message);
  await user.click(screen.getByRole("button", { name: "Post update" }));
  expect(await screen.findByRole("alert")).toBeVisible();
  expect(note).toHaveValue(message);
  await user.click(screen.getByRole("button", { name: "Post update" }));
  const feed = await screen.findByRole("region", { name: "Staff updates" });
  expect(await within(feed).findByText(message)).toBeVisible();
  expect(note).toHaveValue("");
  expect(commands[0].command_id).toBeTruthy();
  expect(commands[1]).toEqual(commands[0]);
  actor = "ceo";
  app.rerender(wrapper("ceo"));
  await user.click(
    await screen.findByRole("button", { name: /Update from Sales manager/ }),
  );
  const received = await screen.findByRole("region", { name: "Staff updates" });
  expect(within(received).getByText("Sales manager")).toBeVisible();
  expect(within(received).getByText(message)).toBeVisible();
  expect(
    received.querySelector('time[datetime="' + postedAt + '"]'),
  ).toBeVisible();
  expect(screen.getByText("Accepted late by Sales manager")).toBeVisible();
  expect(originalDueDate()).toHaveAttribute("datetime", dueDate);
  expect(screen.queryByRole("textbox", { name: "Your update" })).toBeNull();
  expect(read).toBe("ceo");
});
