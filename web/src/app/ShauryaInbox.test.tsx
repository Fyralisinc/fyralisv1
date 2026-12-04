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
        const reply = { ...body, received_at: "2026-12-01T09:00:00Z" };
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
  await user.click(screen.getByRole("button", { name: /^Workflow follow-up ·.* INV-001/ }));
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
  await user.click(screen.getByRole("button", { name: "Back to inbox" }));
  const pending = await screen.findByRole("button", {
    name: /Reply received, Work pending/,
  });
  expect(within(pending).queryByText("Unread")).toBeNull();
  expect(read.has("question-receipt")).toBe(true);
});
