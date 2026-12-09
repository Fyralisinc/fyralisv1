import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi, it, expect } from "vitest";
import { WorkUnderstanding } from "./WorkUnderstanding";
import { request, api } from "../api/client";
vi.mock("../api/client", () => ({
  request: vi.fn(),
  api: { ask: vi.fn(), resumeAsk: vi.fn() },
}));
it("reads without inference, opens its original, then recovers a saved cited answer", async () => {
  vi.mocked(request).mockImplementation(async (path) =>
    path.startsWith("/understanding/context")
      ? { owners: [{ object_id: "company", name: "Company" }], subjects: [] }
      : {
          owner_object_id: "company",
          subject_object_id: "company",
          subject_name: "Company",
          entries: [
            {
              entry_version_id: "state",
              statement: "Maya checks the grade-change label.",
              formation: "observed",
              updated_at: "2026-11-10T12:00:00Z",
              effective_at: null,
              evidence_ids: ["report"],
            },
          ],
          practices: [],
          inquiries: [
            {
              investigation_id: "q",
              working_state: "An acceptance step is reported.",
              next_needed: "Confirm current ownership.",
            },
          ],
          next_offset: null,
          coverage: "One report; incomplete coverage.",
        },
  );
  const answer = {
    conversation_id: "saved",
    answer: "Maya reports a label check.",
    segments: [
      {
        text: "Maya reports a label check.",
        factual: true,
        citations: [{ evidence_id: "report", quote: "label check" }],
      },
    ],
  } as any;
  vi.mocked(api.ask).mockResolvedValue(answer);
  vi.mocked(api.resumeAsk).mockResolvedValue(answer);
  const open = vi.fn(),
    user = userEvent.setup();
  render(<WorkUnderstanding onOpenEvidence={open} canAsk canReport />);
  await user.click(screen.getByText("Understand this work"));
  await user.click(
    await screen.findByRole("button", { name: "Read current understanding" }),
  );
  expect(
    await screen.findByText("Maya checks the grade-change label."),
  ).toBeInTheDocument();
  expect(api.ask).not.toHaveBeenCalled();
  await user.click(screen.getByRole("button", { name: "Open original 1" }));
  expect(open).toHaveBeenCalledWith("report");
  await user.type(
    screen.getByRole("textbox", { name: "Ask about this context" }),
    "What is checked?",
  );
  await user.click(screen.getByRole("button", { name: "Ask Fyralis" }));
  await screen.findByRole("button", { name: "Reopen saved answer" });
  await user.click(screen.getByRole("button", { name: "Reopen saved answer" }));
  expect(api.ask).toHaveBeenCalledTimes(1);
  expect(api.resumeAsk).toHaveBeenCalledWith("saved", "work-understanding");
});
