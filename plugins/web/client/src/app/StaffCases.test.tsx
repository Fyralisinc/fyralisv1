import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { StaffCases } from "./StaffCases";

afterEach(() => vi.unstubAllGlobals());
it("reviews the latest reply on the selected open case and keeps the reported promise separate from settlement", async () => {
  const path = "/api/work/staff-cases";
  const caseId = "case-032";
  const calls: unknown[] = [];
  const receipt = {
    question_id: "Q1",
    case_id: caseId,
    owner_id: "finance",
    recipient: "sales",
    question: "When is the balance due?",
    sent_at: "2026-12-02T00:00:00Z",
  };
  const replies = ["Tomorrow", "Correction, Friday"].map((text, i) => ({
    message_id: "m" + i,
    text,
    received_at: "2026-12-03T00:00:0" + i + "Z",
  }));
  let progress: Record<string, unknown> | null = null;
  const entry = {
    case_id: caseId,
    key: ["INV-032"],
    status: "open",
    due_at: null,
    value: "240",
    sources: [],
    opening: null,
    settlement: null,
    reports: [] as Record<string, unknown>[],
    work_ids: ["W1"],
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init: RequestInit) => {
      let value;
      if (url === path) value = { subscription_ids: ["S1"] };
      else if (url === path + "/S1")
        value = { cases: [{ ...entry, progress }] };
      else if (url === path + "/S1/" + caseId + "/questions")
        value = { questions: [{ ...receipt, replies }] };
      else if (
        url === path + "/S1/" + caseId + "/reply-review" &&
        init.method === "POST"
      ) {
        const command = JSON.parse(String(init.body));
        calls.push(command);
        entry.reports = [{ ...command, ...replies[1], recipient: "sales" }];
        progress = {
          ...command,
          promised: "100",
          baseline: "20",
          posted: "40",
          unit: "NPR",
          status: "partial",
          baseline_sources: [],
          sources: [],
        };
        value = { case: entry };
      } else throw Error("Unexpected route " + url);
      return new Response(JSON.stringify(value), {
        headers: { "content-type": "application/json" },
      });
    }),
  );
  render(
    <QueryClientProvider client={new QueryClient()}>
      <StaffCases identity="finance" />
    </QueryClientProvider>,
  );
  const user = userEvent.setup();
  await user.click(await screen.findByRole("button", { name: "S1" }));
  await user.click(await screen.findByRole("button", { name: "INV-032" }));
  expect(await screen.findByText("Correction, Friday")).toBeVisible();
  const date = screen.getByLabelText("Follow-up date and time");
  fireEvent.change(date, { target: { value: "2027-01-15T10:30" } });
  await user.type(screen.getByLabelText("Reported amount (optional)"), "100");
  await user.click(screen.getByRole("button", { name: "Record this reply" }));
  expect(await screen.findByText("Reviewed replies")).toBeVisible();
  expect(calls).toEqual([
    {
      question_id: "Q1",
      message_id: "m1",
      due_at: new Date("2027-01-15T10:30").toISOString(),
      amount: "100",
      reason: null,
    },
  ]);
  expect(await screen.findByText("40 of 100 NPR posted")).toBeVisible();
  expect(screen.getByText("open", { exact: true })).toBeVisible();
  progress = {
    ...(progress as Record<string, unknown> | null),
    posted: null,
    status: "unknown",
  };
  await user.click(
    screen.getByRole("button", { name: "Refresh case and replies" }),
  );
  expect(
    await screen.findByText(
      "Unknown. The source records do not confirm the amount posted.",
    ),
  ).toBeVisible();
  expect(screen.queryByText("40 of 100 NPR posted")).not.toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: "Record this reply" }),
  ).not.toBeInTheDocument();
});

it("submits only a corrected installment and displays each independently observed outcome", async () => {
  const path = "/api/work/staff-cases";
  const casePath = path + "/active/case";
  const changed = "2027-01-16T09:00";
  const dates = ["2027-01-15T09:00", "2027-01-22T09:00"];
  const reply = {
    message_id: "corrected",
    text: "Correction, the first installment is due a day later.",
    received_at: "2026-12-03T00:00:00Z",
  };
  const received: unknown[] = [];
  const commitments = dates.map((date, index) => ({
    question_id: "Q1",
    message_id: "original",
    commitment_id: index ? "second" : "first",
    due_at: new Date(date).toISOString(),
    promised: index ? "60" : "40",
    posted: index ? "0" : "20",
    unit: "NPR",
    baseline: "0",
    status: index ? "pending" : "missed",
    baseline_sources: [],
    sources: [],
  }));
  const entry = {
    case_id: "case",
    key: ["Invoice"],
    status: "open",
    due_at: null,
    value: "80",
    sources: [],
    opening: null,
    settlement: null,
    reports: [] as unknown[],
    work_ids: ["W1"],
    commitments,
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init: RequestInit) => {
      let value;
      if (url === path) value = { subscription_ids: ["active"] };
      else if (url === path + "/active") value = { cases: [entry] };
      else if (url === casePath + "/questions")
        value = {
          questions: [
            {
              question_id: "Q1",
              case_id: "case",
              owner_id: "finance",
              recipient: "sales",
              question: "Which dates did the customer promise?",
              sent_at: "2026-12-02T00:00:00Z",
              replies: [reply],
            },
          ],
        };
      else if (url === casePath + "/reply-review" && init.method === "POST") {
        const command = JSON.parse(String(init.body));
        received.push(command);
        entry.reports = [{ ...command, ...reply, recipient: "sales" }];
        value = { case: entry };
      } else throw Error("Unexpected route " + url);
      return new Response(JSON.stringify(value), {
        headers: { "content-type": "application/json" },
      });
    }),
  );
  render(
    <QueryClientProvider client={new QueryClient()}>
      <StaffCases identity="finance" />
    </QueryClientProvider>,
  );
  const user = userEvent.setup();
  await user.click(await screen.findByRole("button", { name: "active" }));
  await user.click(await screen.findByRole("button", { name: "Invoice" }));
  expect(await screen.findByText("20 of 40 NPR posted")).toBeVisible();
  expect(screen.getByText("Promise status · missed")).toBeVisible();
  expect(screen.getByText("0 of 60 NPR posted")).toBeVisible();
  const [first, second] = await screen.findAllByLabelText("Due date and time");
  expect(first).toHaveValue(dates[0]);
  expect(second).toHaveValue(dates[1]);
  const submit = screen.getByRole("button", { name: "Record this reply" });
  expect(submit).toBeDisabled();
  fireEvent.change(first, { target: { value: changed } });
  await user.click(submit);
  expect(await screen.findByText("Reviewed replies")).toBeVisible();
  expect(received).toEqual([
    {
      question_id: "Q1",
      message_id: "corrected",
      due_at: null,
      amount: null,
      reason: null,
      installments: [
        {
          commitment_id: "first",
          amount: "40",
          due_at: new Date(changed).toISOString(),
        },
      ],
    },
  ]);
});
