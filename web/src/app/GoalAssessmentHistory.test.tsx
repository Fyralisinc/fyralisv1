import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderProduct as render } from "../test/render";
import { fixtureFocus } from "../data/fixture";
import { request } from "../api/client";
import { GoalAssessmentHistory } from "./GoalAssessmentHistory";

vi.mock("../api/client", async (original) => ({
  ...(await original<typeof import("../api/client")>()),
  request: vi.fn(),
}));
const read = vi.mocked(request);
const data = fixtureFocus("atlas");
data.gap.brief = {
  title: "Earlier Atlas view",
  position: "The earlier certificate position.",
  evidence_ids: ["history-source"],
};
const props = {
  goalId: data.goal.goal_id,
  goalVersionId: data.goal.version_id,
  onOpenEvidence: vi.fn(),
};

describe("explicit historical assessment reading", () => {
  beforeEach(() => {
    read.mockReset();
    props.onOpenEvidence.mockClear();
  });
  it("reads only on request and presents the record as history without current actions", async () => {
    read.mockResolvedValue({
      assessments: [{ ...data.gap, freshness: "stale" }],
      next_cursor: null,
    });
    render(<GoalAssessmentHistory {...props} />);
    expect(read).not.toHaveBeenCalled();
    const user = userEvent.setup();
    await user.click(screen.getByText("Read an earlier assessment"));
    const result = await screen.findByRole("article", {
      name: "Earlier assessment",
    });
    expect(read).toHaveBeenCalledWith("/goals/atlas/gap/history?limit=1");
    expect(within(result).getByText(data.gap.brief!.position)).toBeVisible();
    expect(
      screen.getByText(/does not establish current progress or authorize work/),
    ).toBeVisible();
    expect(
      screen.queryByRole("button", { name: /Start|Run|Adopt/ }),
    ).not.toBeInTheDocument();
    await user.click(
      screen.getByRole("button", { name: "Earlier source 1 ↗" }),
    );
    expect(props.onOpenEvidence).toHaveBeenCalledWith(
      data.gap.brief!.evidence_ids[0],
    );
  });
  it("withdraws inaccessible history and completes an explicit corrected retry", async () => {
    read.mockRejectedValueOnce(new Error("denied"));
    render(<GoalAssessmentHistory {...props} />);
    const user = userEvent.setup();
    await user.click(screen.getByText("Read an earlier assessment"));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "current access",
    );
    expect(screen.queryByRole("article")).not.toBeInTheDocument();
    read.mockResolvedValueOnce({
      assessments: [{ ...data.gap, freshness: "stale" }],
      next_cursor: null,
    });
    await user.click(screen.getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(screen.getByRole("article")).toBeVisible());
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(read).toHaveBeenCalledTimes(2);
  });
});
