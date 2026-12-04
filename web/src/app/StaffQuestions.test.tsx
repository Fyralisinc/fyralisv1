import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { request } from "../api/client";
import { StaffQuestions } from "./StaffQuestions";

vi.mock("../api/client", async () => ({
  ...(await vi.importActual("../api/client")),
  request: vi.fn(),
}));

it("keeps an uncertain reply on its selected question, reuses its message ID, and accepts a correction", async () => {
  const base = "/work/staff-questions";
  const receivedAt = "2026-12-07T03:17:00Z";
  const questions = ["I1", "I2"].map((invoice) => ({
    question_id: invoice,
    case_id: "collection-" + invoice,
    question: "When will " + invoice + " be paid?",
    owner_id: "finance",
    recipient: "sales",
    sent_at: "2026-12-01T08:00:00Z",
  }));
  const replies: { message_id: string; text: string; received_at: string }[] =
    [];
  const posted: string[] = [];
  vi.mocked(request).mockImplementation(
    async <T,>(path: string, init?: RequestInit) => {
      if (path === base) return { questions } as T;
      if (path !== base + "/I2") throw new Error("Wrong question");
      if (init?.method !== "POST")
        return { question: { ...questions[1], replies } } as T;
      const body = JSON.parse(String(init.body));
      posted.push(body.message_id);
      if (!replies.some((reply) => reply.message_id === body.message_id))
        replies.push({ ...body, received_at: receivedAt });
      if (posted.length === 1)
        throw new Error("Connection interrupted after receipt");
      return { reply: replies.at(-1) } as T;
    },
  );
  const user = userEvent.setup();
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <StaffQuestions identity="sales" reportingTimezone="Asia/Kathmandu" />
    </QueryClientProvider>,
  );
  await user.click(
    await screen.findByRole("button", { name: "When will I2 be paid?" }),
  );
  const field = await screen.findByRole("textbox", { name: "Your reply" });
  await user.type(field, "Friday");
  await user.click(screen.getByRole("button", { name: "Send reply" }));
  await screen.findByRole("alert");
  expect(field).toHaveValue("Friday");
  await user.click(screen.getByRole("button", { name: "Send reply" }));
  expect(await screen.findByText("Friday", { selector: "li p" })).toBeVisible();
  const stamp = document.querySelector(`time[datetime="${receivedAt}"]`);
  expect(stamp).toHaveTextContent(/Dec 7, 2026.*9:02/);
  await user.type(field, "Correction, Monday");
  await user.click(screen.getByRole("button", { name: "Send reply" }));
  expect(
    await screen.findByText("Correction, Monday", { selector: "li p" }),
  ).toBeVisible();
  expect(posted[0]).toBeTruthy();
  expect(posted[1]).toBe(posted[0]);
  expect(posted[2]).not.toBe(posted[1]);
  expect(replies.map((reply) => reply.text)).toEqual([
    "Friday",
    "Correction, Monday",
  ]);
});
