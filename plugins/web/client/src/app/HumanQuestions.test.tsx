import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi, it, expect } from "vitest";
import { HumanQuestions } from "./HumanQuestions";
import { request } from "../api/client";
vi.mock("../api/client", () => ({ request: vi.fn() }));
const card = {
  question_id: "release-question",
  question: "What remained before release?",
  revision: 1,
  resolution_need: "Release dependency",
  human_question: { routing_reason: "You implemented this release." },
};
it("preserves an unconfirmed answer and its retry identity, then reads its review", async () => {
  const submissions: string[] = [];
  vi.mocked(request).mockImplementation(async (path, init) => {
    if (path === "/human-questions") return { items: [card] };
    if (path.endsWith("/status"))
      return {
        status: "complete",
        current: [
          {
            investigation_id: "release",
            working_state: "Maya reports an undocumented compatibility gate.",
            next_needed: "Confirm who accepts the check.",
          },
        ],
      };
    submissions.push(String(init?.body));
    if (submissions.length === 1) throw new Error("connection lost after save");
    return { evidence_id: "report-1", status: "saved_for_processing" };
  });
  const user = userEvent.setup();
  render(<HumanQuestions />);
  await user.click(screen.getByText("Questions for you"));
  await user.type(
    await screen.findByRole("textbox", { name: "Your answer" }),
    "The compatibility gate was undocumented.",
  );
  await user.click(screen.getByRole("button", { name: "Save answer" }));
  expect(await screen.findByText(/could not be confirmed/)).toBeInTheDocument();
  expect(screen.getByRole("textbox")).toHaveValue(
    "The compatibility gate was undocumented.",
  );
  await user.click(screen.getByRole("button", { name: "Save answer" }));
  expect(await screen.findByText(/Your answer is saved/)).toBeInTheDocument();
  expect(submissions[0]).toEqual(submissions[1]);
  await user.click(screen.getByRole("button", { name: "Check review" }));
  await waitFor(() =>
    expect(screen.getByText(/has been reviewed/)).toBeInTheDocument(),
  );
  expect(screen.getByText(/Maya reports an undocumented/)).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Add a correction" }));
  await user.type(
    screen.getByRole("textbox", { name: "Your answer" }),
    "The gate had no explicit owner.",
  );
  await user.click(screen.getByRole("button", { name: "Save answer" }));
  expect(JSON.parse(submissions[2])).toMatchObject({
    corrects_evidence_id: "report-1",
    response_text: "The gate had no explicit owner.",
  });
});
it("recovers a failed inbox read into an honest empty state", async () => {
  vi.mocked(request)
    .mockRejectedValueOnce(new Error("offline"))
    .mockResolvedValue({ items: [] });
  const user = userEvent.setup();
  render(<HumanQuestions />);
  await user.click(screen.getByText("Questions for you"));
  await user.click(await screen.findByRole("button", { name: "Retry" }));
  expect(
    await screen.findByText(/No questions need your answer/),
  ).toBeInTheDocument();
});

it.each([
  ["Field assignment", undefined],
  ["Finance task", "finance_review"],
])(
  "shows %s and saves its result through the signed reply",
  async (label, workKind) => {
    vi.mocked(request).mockImplementation(async (path) => {
      if (path === "/human-questions")
        return {
          items: [
            {
              ...card,
              question: "Inspect the held bags for invoice HS-104.",
              human_question: {
                routing_reason: "You signed earlier inspection reports.",
                observation_to_record:
                  "Record the number of bags and their condition.",
                work_kind: workKind,
              },
            },
          ],
        };
      return { evidence_id: "inspection-104", status: "saved_for_processing" };
    });
    const user = userEvent.setup();
    render(<HumanQuestions />);
    await user.click(screen.getByText("Questions for you"));
    expect(await screen.findByText(label)).toBeVisible();
    expect(screen.getByText(/Record the number of bags/)).toBeVisible();
    await user.type(
      screen.getByRole("textbox", { name: "Your result" }),
      "100 bags had torn seams.",
    );
    await user.click(screen.getByRole("button", { name: "Save result" }));
    expect(await screen.findByText(/Your result is saved/)).toBeVisible();
    const init = vi.mocked(request).mock.calls.at(-1)?.[1];
    expect(JSON.parse(String(init?.body))).toMatchObject({
      response_text: "100 bags had torn seams.",
    });
  },
);
