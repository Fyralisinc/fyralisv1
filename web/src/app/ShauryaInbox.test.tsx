import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { expect, it, vi } from "vitest";
import { request } from "../api/client";
import { ShauryaInbox } from "./ShauryaInbox";

vi.mock("../api/client", async () => ({
  ...(await vi.importActual("../api/client")),
  request: vi.fn(),
}));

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
