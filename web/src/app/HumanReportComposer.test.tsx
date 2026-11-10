import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi, it, expect, beforeEach } from "vitest";
import { HumanReportComposer } from "./HumanReportComposer";
import { request } from "../api/client";
vi.mock("../api/client", () => ({ request: vi.fn() }));
beforeEach(() => vi.clearAllMocks());
it("requires a chosen scope and preserves an uncertain save for exact retry", async () => {
  const bodies: string[] = [];
  vi.mocked(request).mockImplementation(async (path, init) => {
    if (path.startsWith("/human-reports/context"))
      return {
        owners: [
          { object_id: "a", name: "Plant A" },
          { object_id: "b", name: "Plant B" },
        ],
        subjects: [],
      };
    bodies.push(String(init?.body));
    if (bodies.length === 1) throw new Error("lost acknowledgement");
    return { evidence_id: "saved", status: "saved_for_processing" };
  });
  const user = userEvent.setup();
  render(<HumanReportComposer />);
  await user.type(
    await screen.findByRole("textbox", { name: "Your explanation" }),
    "On the last changeover we checked the label against the order.",
  );
  expect(
    screen.getByRole("button", { name: "Save explanation" }),
  ).toBeDisabled();
  await user.selectOptions(
    screen.getByRole("combobox", { name: "Reporting scope" }),
    "b",
  );
  await user.click(screen.getByRole("button", { name: "Save explanation" }));
  expect(await screen.findByText(/could not be confirmed/)).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Save explanation" }));
  expect(await screen.findByText(/saved for review/)).toBeInTheDocument();
  expect(bodies[0]).toBe(bodies[1]);
  expect(JSON.parse(bodies[1]).owner_object_id).toBe("b");
});
it("links a correction to the original and keeps its event time", async () => {
  vi.mocked(request).mockResolvedValue({
    owners: [{ object_id: "a", name: "Plant A" }],
    subjects: [],
  });
  const user = userEvent.setup();
  render(
    <HumanReportComposer
      correction={{
        evidence_id: "original",
        owner_object_id: "a",
        subject_object_ids: [],
        occurred_at: "2026-11-01T12:34:56Z",
      }}
    />,
  );
  await user.type(
    await screen.findByRole("textbox", { name: "Your explanation" }),
    "That applies only after a grade change.",
  );
  await user.click(screen.getByRole("button", { name: "Save correction" }));
  const call = vi
    .mocked(request)
    .mock.calls.find(([path]) => path === "/ask/feedback");
  expect(JSON.parse(String(call?.[1]?.body))).toMatchObject({
    corrects_evidence_id: "original",
    kind: "correction",
    occurred_at: "2026-11-01T12:34:56Z",
  });
});
