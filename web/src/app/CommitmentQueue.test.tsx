import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { request } from "../api/client";
import { CommitmentQueue } from "./CommitmentQueue";

vi.mock("../api/client", async () => ({
  ...(await vi.importActual("../api/client")),
  request: vi.fn(),
}));

const draftId = "d".repeat(64);
const meetingId = "a".repeat(64);
const taskId = "b".repeat(64);
const openTask = {
  task_id: taskId,
  action: "Upload signed register",
  assignee_id: "maya",
  assignee: "Maya",
  due_date: "2026-12-04",
  proof: "Dated upload receipt",
  status: "open",
  reminder: "due",
  evidence: null,
};

function show(lead: boolean) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <CommitmentQueue identity={lead ? "lead" : "maya"} lead={lead} />
    </QueryClientProvider>,
  );
  return userEvent.setup();
}

it("opens a voice draft, lets the lead resolve ambiguity, and confirms the batch", async () => {
  let posted: unknown;
  vi.mocked(request).mockImplementation(
    async <T,>(path: string, init?: RequestInit) => {
      if (path === "/ask/commitments" && init?.method !== "POST")
        return {
          sources: [
            {
              event_id: meetingId,
              kind: "audio",
              received_at: "2026-12-02T10:00:00Z",
              excerpt: "Supplier review",
            },
          ],
          people: [{ principal_id: "maya", name: "Maya" }],
        } as T;
      if (path === `/ask/commitments/${meetingId}`)
        return { text: "Upload by Friday" } as T;
      if (path === "/ask/commitments")
        return {
          draft_id: draftId,
          event_id: meetingId,
          confirmed: false,
          items: [
            {
              owner: null,
              action: "Upload signed register",
              due_date: "2026-12-04",
              proof: null,
            },
          ],
        } as T;
      if (path === `/work/commitments/${draftId}/confirm`) {
        posted = JSON.parse(String(init?.body));
        return { tasks: [openTask] } as T;
      }
      if (path === "/work/commitments")
        return {
          tasks: posted ? [openTask] : [],
          principal_id: "lead",
          can_review: true,
        } as T;
      throw new Error(`Unexpected request ${path}`);
    },
  );
  const user = show(true);
  await screen.findByRole("option", { name: /Voice.*Supplier review/ });
  await user.selectOptions(
    screen.getByRole("combobox", { name: "Meeting note" }),
    meetingId,
  );
  await user.click(screen.getByRole("button", { name: "Draft in Ask" }));
  const owner = await screen.findByRole("combobox", { name: "Who promised?" });
  expect(owner).toHaveValue("");
  await user.selectOptions(owner, "maya");
  await user.type(
    screen.getByRole("textbox", { name: "What proves it’s done?" }),
    "Dated upload receipt",
  );
  await user.click(screen.getByRole("button", { name: "Confirm commitments" }));
  expect(await screen.findByText("Commitments are in Work.")).toBeVisible();
  expect(await screen.findByText(/Maya.*Due today/)).toBeVisible();
  expect(posted).toEqual({
    items: [
      {
        principal_id: "maya",
        action: "Upload signed register",
        due_date: "2026-12-04",
        proof: "Dated upload receipt",
      },
    ],
  });
});

it("shows proof pending after an assignee reports done", async () => {
  let reported = false;
  vi.mocked(request).mockImplementation(async <T,>(path: string) => {
    if (path === `/work/commitments/${taskId}/report`) {
      reported = true;
      return { ...openTask, status: "reported" } as T;
    }
    if (path === "/work/commitments")
      return {
        tasks: [{ ...openTask, status: reported ? "reported" : "open" }],
        principal_id: "maya",
        can_review: false,
      } as T;
    throw new Error(`Unexpected request ${path}`);
  });
  const user = show(false);
  await user.click(await screen.findByRole("button", { name: "Report done" }));
  expect(
    await screen.findByText(/Reported done · proof pending/),
  ).toBeVisible();
  await waitFor(() =>
    expect(screen.queryByRole("button", { name: "Report done" })).toBeNull(),
  );
  expect(screen.queryByText("Verify completion")).toBeNull();
});
