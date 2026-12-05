import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { request } from "../api/client";
import { ManagementBrief } from "./ManagementBrief";

vi.mock("../api/client", async () => ({
  ...(await vi.importActual("../api/client")),
  request: vi.fn(),
}));

it("publishes an Ask draft and hands the exact verified finding to Ask", async () => {
  const policy = { domains: ["inventory"], max_items: 5, priority: "recent" };
  const source = {
    artifact_id: "erp-export",
    resource_id: "erp-inventory",
    sha256: "a".repeat(64),
  };
  const finding = {
    domain: "inventory",
    finding_id: `finding-${"b".repeat(64)}`,
    snapshot_revision: 7,
    state: "current",
    description: "Dispatch TR-17 is overdue.",
    source,
    source_rows: [12],
    can_follow_up: true,
  };
  const current = {
    revision: 0,
    can_teach: true,
    brief: { policy, sources: [], open_count: 0, findings: [] },
  };
  let review = "";
  vi.mocked(request).mockImplementation(
    async <T,>(path: string, init?: RequestInit) => {
      expect(path).toBe("/ask/management");
      const command = init?.body ? JSON.parse(String(init.body)) : null;
      if (!command) return current as T;
      if (command.action === "draft") {
        review = command.review_id;
        expect(command.message).toBe(
          "Show five inventory items, newest first.",
        );
        return { review_id: review, policy, published: false } as T;
      }
      if (command.action === "publish") {
        expect(command.review_id).toBe(review);
        return {
          ...current,
          revision: 1,
          brief: { ...current.brief, open_count: 1, findings: [finding] },
        } as T;
      }
      expect(command).toEqual({
        action: "investigate",
        domain: finding.domain,
        finding_id: finding.finding_id,
        snapshot_revision: 7,
      });
      return { ...finding, action: "start_follow_up" } as T;
    },
  );

  const onAsk = vi.fn();
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ManagementBrief identity="manager" onAsk={onAsk} />
    </QueryClientProvider>,
  );
  const user = userEvent.setup();
  await user.click(await screen.findByText("Teach the briefing in Ask"));
  await user.type(
    screen.getByRole("textbox"),
    "Show five inventory items, newest first.",
  );
  await user.click(screen.getByRole("button", { name: "Draft in Ask" }));
  await user.click(
    await screen.findByRole("button", { name: "Publish briefing" }),
  );
  await user.click(
    await screen.findByRole("button", { name: "Investigate in Ask" }),
  );
  expect(onAsk).toHaveBeenCalledWith(
    {
      domain: "inventory",
      finding_id: finding.finding_id,
      revision: 7,
    },
    "Record a follow-up update. ",
  );
});
