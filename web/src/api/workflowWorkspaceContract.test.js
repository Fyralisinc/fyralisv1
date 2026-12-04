import { readFileSync } from "node:fs";
import { afterEach, expect, it, vi } from "vitest";
import { readWorkflowWorkspace } from "./workflowWorkspace";

const wire = process.env.FYRALIS_WORKSPACE_CONTRACT_WIRE;
afterEach(() => vi.unstubAllGlobals());

it.skipIf(!wire)(
  "reads all six backend workflow envelopes and their exact selections",
  async () => {
    const entries = JSON.parse(readFileSync(wire, "utf8"));
    expect(new Set(entries.map(({ kind }) => kind))).toEqual(
      new Set([
        "collections",
        "orders",
        "lost_sales",
        "dispatch",
        "management",
        "daily",
      ]),
    );
    for (const {
      kind,
      subscriptionId,
      caseId,
      recordId,
      page,
      exact,
      source,
    } of entries) {
      vi.stubGlobal(
        "fetch",
        vi.fn(async (path) => {
          const url = new URL(path, "http://localhost");
          expect(url.pathname).toBe(`/api/work/staff-cases/workspace/${kind}`);
          expect(url.searchParams.get("subscription_id")).toBe(subscriptionId);
          const selected = url.searchParams.get("case_id");
          expect([null, caseId, recordId]).toContain(selected);
          return Response.json(
            selected === recordId ? source : selected === caseId ? exact : page,
          );
        }),
      );
      const overview = await readWorkflowWorkspace(kind, { subscriptionId });
      const inspector = await readWorkflowWorkspace(kind, {
        subscriptionId,
        caseId,
      });
      const reading = await readWorkflowWorkspace(kind, {
        subscriptionId,
        caseId: recordId,
      });
      expect(overview.cases.some((row) => row.case_id === caseId)).toBe(true);
      expect(overview.domain?.records.length).toBeGreaterThan(0);
      expect(overview.domain?.views.length).toBeGreaterThan(0);
      expect(inspector.selected_case?.case_id).toBe(caseId);
      expect(inspector.selected_case?.evidence.length).toBeGreaterThan(0);
      expect(reading.selection_id).toBe(recordId);
      expect(reading.selected_record?.source_record_id).toBe(recordId);
    }
  },
);
