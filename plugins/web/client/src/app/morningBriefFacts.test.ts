import { describe, expect, it } from "vitest";
import type {
  StaffWorkspace,
  StaffWorkspaceCase,
  WorkspaceDomain,
} from "../api/workflowWorkspace";
import { buildMorningBrief } from "./morningBriefFacts";

const asOf = "2026-12-04T11:00:00+05:45";
const original = {
  resource_id: "company-records",
  artifact_id: "accepted.csv",
  logical_revision: 1,
  evidence_id: "evidence-1",
  row_numbers: [2],
};

function record(
  key: string[],
  status: string,
  values: Record<string, [string | null, string]>,
  native = true,
): WorkspaceDomain["records"][number] {
  const id = `${native ? "case" : "source-row"}:${key.join("-")}`;
  return {
    id,
    source_record_id: `source-row:${key.join("-")}`,
    native_case_id: native ? id : null,
    key,
    label: key.join(" / "),
    status,
    in_current_cohort: true,
    cells: Object.entries(values).map(([id, [value, unit]]) => ({
      id,
      label: id,
      value,
      unit,
    })),
    source_refs: [original],
    work_ids: [],
    reason: null,
    reports: [],
  };
}

function staffCase(
  row: WorkspaceDomain["records"][number],
  override: Partial<StaffWorkspaceCase> = {},
): StaffWorkspaceCase {
  return {
    case_id: row.id,
    key: row.key,
    status: "open",
    due_at: null,
    work_ids: [],
    work_links: [],
    evidence: [],
    reports: [],
    measures: [],
    next_actor: null,
    reply_review_available: false,
    reply_waiting_for_source_refresh: false,
    understanding: null,
    ...override,
  };
}

function workspace(
  kind: StaffWorkspace["kind"],
  records: WorkspaceDomain["records"],
  override: Partial<StaffWorkspace> = {},
): StaffWorkspace {
  return {
    kind,
    label: kind,
    status: "available",
    scope_label: "My workflow subscriptions",
    setup_available: false,
    management_delegation_available: false,
    subscriptions: [{ subscription_id: `${kind}-flow`, status: "active" }],
    subscription_id: `${kind}-flow`,
    snapshot_id: `${kind}-scope`,
    as_of: asOf,
    source_revision: "current",
    stale: false,
    coverage: "current",
    sources: [],
    active_case_ids: records.flatMap((row) =>
      row.native_case_id ? [row.native_case_id] : [],
    ),
    cases: records
      .filter((row) => row.native_case_id)
      .map((row) => staffCase(row)),
    selected_case: null,
    selected_record: null,
    selection_id: null,
    offset: 0,
    next_offset: null,
    reporting_timezone: "Asia/Kathmandu",
    local_date: "2026-12-04",
    monitor: null,
    analytics: null,
    domain: {
      coverage_label: "Reviewed source scope.",
      inspected_count: records.length,
      eligible_count: records.length,
      excluded_count: 0,
      metrics: [],
      views: [],
      records,
    },
    ...override,
  };
}

describe("the signed morning brief facts", () => {
  it("flags a signed Dispatch overage with the dispatched and received quantities", () => {
    const overage = record(
      ["WT-1207", "3"],
      "mismatch",
      {
        shipped: ["480", "bags"],
        unloaded: ["484", "bags"],
        accepted: ["484", "bags"],
        signed_variance: ["4", "bags"],
      },
      false,
    );
    const brief = buildMorningBrief([workspace("dispatch", [overage])]);
    expect(brief.agenda[0]).toMatchObject({
      headline: "4 bags over dispatch",
      comparison:
        "480 bags dispatched · 484 bags unloaded · 484 bags signed for",
    });
    expect(brief.outcomes).toEqual([]);
  });

  it("keeps a verified signed Dispatch result visible without a scheduled Work case", () => {
    const dispatch = record(
      ["W90", "2"],
      "reconciled",
      {
        shipped: ["800", "bags"],
        unloaded: ["800", "bags"],
        accepted: ["800", "bags"],
        awaiting_acceptance: ["0", "bags"],
      },
      false,
    );
    const receipt = {
      ...original,
      artifact_id: "receiver-notes.csv",
      evidence_id: "signed-wh-1",
      logical_revision: 2,
      row_numbers: [5],
    };
    const checked = { ...dispatch, source_refs: [original, receipt] };
    const historical = {
      ...checked,
      id: "source-row:history",
      key: ["W92", "2"],
      source_refs: [original, { ...receipt, logical_revision: 1 }],
    };
    const other = { ...checked, id: "source-row:z", key: ["Z97", "2"] };
    const incomplete = record(
      ["W90", "2"],
      "missing_receipt",
      {
        shipped: ["800", "bags"],
        unloaded: [null, "bags"],
        accepted: [null, "bags"],
      },
      false,
    );

    const opening = buildMorningBrief([workspace("dispatch", [incomplete])]);
    expect(opening.agenda[0]).toMatchObject({
      title: "W90 · 2",
      headline: "Signed receiving note is missing",
    });
    expect(opening.outcomes).toEqual([]);
    const latest = buildMorningBrief([
      workspace("dispatch", [historical, checked, other]),
    ]);
    expect(latest.agenda).toEqual([]);
    expect(latest.outcomes).toHaveLength(1);
    expect(latest.outcomes[0]).toMatchObject({
      caseId: checked.id,
      headline: "Signed acceptance matches dispatch",
      comparison:
        "800 bags dispatched · 800 bags unloaded · 800 bags signed for",
    });
  });
  it("puts material commercial and operating exceptions ahead of routine records, with each native unit and comparison", () => {
    const invoice = record(["Cobalt", "F-73"], "outstanding", {
      aged_amount: ["235000", "NPR"],
      overdue_balance: ["235000", "NPR"],
      net_posted: ["0", "NPR"],
    });
    const smallerInvoice = record(
      ["Fir", "F-72"],
      "outstanding",
      { overdue_balance: ["86000", "NPR"] },
      false,
    );
    const youngInvoice = record(
      ["Reed", "F-71"],
      "outstanding",
      { overdue_balance: ["275000", "NPR"] },
      false,
    );
    const minorOrders = Array.from({ length: 12 }, (_, index) =>
      record(["Small", `${index}`, "1"], "partial", {
        requested: ["10", "bags"],
        cleared: ["10", "bags"],
        accepted: ["9", "bags"],
        remaining_demand: ["1", "bags"],
      }),
    );
    const brief = buildMorningBrief([
      workspace("orders", [
        ...minorOrders,
        record(["Sora", "N-47", "3"], "partial", {
          requested: ["88", "bags"],
          cleared: ["61", "bags"],
          accepted: ["41", "bags"],
          arrived: ["58", "bags"],
          remaining_demand: ["47", "bags"],
        }),
      ]),
      workspace("lost_sales", [
        record(["Oriel", "North"], "decline", {
          baseline_volume: ["84", "tonnes"],
          review_volume: ["51", "tonnes"],
          volume_decline: ["33", "tonnes"],
          later_posted: ["0", "tonnes"],
          recovery_threshold: ["63", "tonnes"],
        }),
      ]),
      workspace("dispatch", [
        record(["W52", "4"], "mismatch", {
          shipped: ["173", "bags"],
          unloaded: ["173", "bags"],
          accepted: ["165", "bags"],
          awaiting_acceptance: ["8", "bags"],
        }),
      ]),
      workspace("management", [
        record(["Larch"], "measured", {
          current_intensity: ["22", "kWh/t"],
          prior_intensity: ["20", "kWh/t"],
          billed_change: ["17040", "NPR"],
          tariff_effect: ["6160", "NPR"],
          remaining_bill_change: ["10880", "NPR"],
        }),
      ]),
      workspace(
        "daily",
        [
          record(["Rewa", "D9"], "shortage", {
            expected_ledger: ["377", "tonnes"],
            reported_count: ["363", "tonnes"],
            ledger_less_count: ["14", "tonnes"],
          }),
        ],
        { coverage: "unknown", as_of: null },
      ),
      workspace("collections", [smallerInvoice, youngInvoice, invoice], {
        cases: [staffCase(invoice, { next_actor: "Sales", due_at: asOf })],
      }),
    ]);

    expect(brief.agenda.map((row) => row.title)).toEqual([
      "Cobalt · F-73",
      "Sora · N-47 · 3",
      "Oriel · North",
      "Larch",
      "Rewa · D9",
    ]);
    expect(brief.agenda[0]).toMatchObject({
      subscriptionId: "collections-flow",
      caseId: invoice.id,
      owner: "Sales",
      dueAt: asOf,
      headline: "NPR 235,000 is still overdue",
    });
    expect(brief.agenda[0].comparison).toMatch(
      /NPR 0.*posted.*No reviewed payment promise/,
    );
    expect(brief.agenda[1]).toMatchObject({
      headline: "47 bags still lack signed acceptance",
      comparison:
        "88 bags ordered · 61 bags cleared by Finance · 58 bags arrived · 41 bags signed for",
      nextStep:
        "Get signatures for the 17 bags that already arrived. Check Finance clearance and delivery status for the other 30 bags.",
    });
    expect(brief.agenda[2].comparison).toMatch(
      /51 tonnes.*84 tonnes.*0 tonnes.*63 tonnes/,
    );
    expect(brief.agenda[3].comparison).toMatch(
      /20 kWh\/t.*22 kWh\/t.*NPR 6,160.*NPR 10,880/,
    );
    expect(brief.agenda[4]).toMatchObject({
      headline: "14 tonnes short of the ledger",
      cutoff: "D9",
      comparison: "377 tonnes expected in the ledger · 363 tonnes counted",
    });
    expect(
      brief.followUps.find((row) => row.title === "W52 · 4")?.comparison,
    ).toBe("173 bags dispatched · 173 bags unloaded · 165 bags signed for");
    expect(brief.followUps.some((row) => row.title === "Reed · F-71")).toBe(
      true,
    );
    expect(brief.cashHighlights).toEqual([
      expect.objectContaining({
        subscriptionId: "collections-flow",
        largestOutsideAgenda: expect.objectContaining({
          caseId: youngInvoice.id,
          title: "Reed · F-71",
          headline: "NPR 275,000 is still overdue",
        }),
      }),
    ]);
    const newer = record(["Tamarind", "T-940"], "outstanding", {
      overdue_balance: ["1550000", "NPR"],
    });
    expect(
      buildMorningBrief([
        workspace("collections", [invoice, youngInvoice, newer]),
      ]).cashHighlights,
    ).toEqual([]);
  });

  it("leads the changed agenda with the biggest overdue invoice and the mostly unsigned dispatch", () => {
    const cash = workspace("collections", [
      record(["Cobalt", "F-73"], "outstanding", {
        overdue_balance: ["235000", "NPR"],
      }),
      record(["Tamarind", "T-940"], "outstanding", {
        overdue_balance: ["1550000", "NPR"],
      }),
    ]);
    const delivery = workspace("dispatch", [
      record(["W52", "4"], "mismatch", {
        shipped: ["173", "bags"],
        accepted: ["165", "bags"],
        awaiting_acceptance: ["8", "bags"],
      }),
      record(["W90", "2"], "mismatch", {
        shipped: ["800", "bags"],
        accepted: ["300", "bags"],
        awaiting_acceptance: ["500", "bags"],
      }),
    ]);
    const orders = workspace("orders", [
      record(["Sora", "N-47", "3"], "partial", {
        requested: ["88", "bags"],
        cleared: ["61", "bags"],
        accepted: ["41", "bags"],
        arrived: ["58", "bags"],
        remaining_demand: ["47", "bags"],
      }),
    ]);
    const facts = buildMorningBrief([orders, delivery, cash]);

    expect(facts.agenda.map(({ title }) => title)).toEqual([
      "Tamarind · T-940",
      "W90 · 2",
      "Sora · N-47 · 3",
      "Cobalt · F-73",
    ]);
    expect(facts.agenda[1]).toMatchObject({
      headline: "500 bags still need signed acceptance",
      comparison: "800 bags dispatched · 300 bags signed for",
    });
    expect(facts.followUps.map(({ title }) => title)).toContain("W52 · 4");

    const order = orders.domain!.records[0];
    for (const arrived of [
      { value: null },
      { value: "58", unit: "tonnes" },
      { value: "35" },
    ]) {
      const unreadableArrival = {
        ...order,
        cells: order.cells.map((cell) =>
          cell.id === "arrived" ? { ...cell, ...arrived } : cell,
        ),
      };
      const [unconfirmed] = buildMorningBrief([
        workspace("orders", [unreadableArrival]),
      ]).agenda;
      expect(unconfirmed.nextStep).toMatch(/arrival and signature records/);
      expect(unconfirmed.nextStep).not.toMatch(/17 bags|30 bags/);
    }
  });

  it("keeps signed metrics local to each installation and exposes incomplete/unknown coverage", () => {
    const current = workspace("collections", [
      record(["Other", "I-1"], "outstanding", {
        overdue_balance: ["95000.007", "NPR"],
      }),
    ]);
    const metric: WorkspaceDomain["metrics"][number] = {
      id: "tracked-overdue-balance",
      label: "Remaining overdue in reviewed invoices",
      value: "95000.007",
      unit: "NPR",
      status: "partial",
      definition_version: "preset-v1",
      as_of: asOf,
      time_basis: "snapshot",
      case_ids: [],
      denominator_case_ids: [],
    };
    current.domain = {
      ...current.domain!,
      metrics: [
        metric,
        {
          ...metric,
          id: "tracked-promises-next-seven-days",
          value: "200",
          time_basis: "forecast",
        },
      ],
      excluded_count: 1,
    };
    current.next_offset = 30;
    const stale = {
      ...current,
      subscription_id: "old-collections",
      stale: true,
      as_of: asOf,
      coverage: "stale",
    } as const;
    const unknown = workspace(
      "daily",
      [
        record(
          ["Unseen", "D1"],
          "unknown",
          {
            expected_ledger: ["-10", "tonnes"],
            reported_count: [null, "tonnes"],
          },
          false,
        ),
      ],
      { coverage: "unknown", as_of: null },
    );
    const separate = {
      ...current,
      subscription_id: "other-collections",
      domain: { ...current.domain, metrics: [{ ...metric, value: "50" }] },
    };
    const dispatch = workspace("dispatch", []);
    dispatch.domain!.metrics = [
      {
        ...metric,
        id: "tracked-reconciled-movements",
        value: "0",
        denominator: "1",
        unit: "shipments",
        status: "known",
      },
      {
        ...metric,
        id: "tracked-dispatch-mismatches",
        value: "1",
        unit: "shipments",
        status: "known",
      },
    ];
    const next = buildMorningBrief([
      current,
      stale,
      unknown,
      separate,
      dispatch,
    ]);

    expect(next.agenda).toEqual([]);
    expect(next.coverage[0].snapshot).toEqual([
      expect.objectContaining({ value: "NPR 95,000.007", partial: true, asOf }),
    ]);
    expect(next.coverage[0].notes.join(" ")).toMatch(/additional.*case/i);
    expect(next.coverage[1]).toMatchObject({
      subscriptionId: "old-collections",
      snapshot: [],
    });
    expect(next.coverage[1].notes.join(" ")).toMatch(/stale/i);
    expect(
      next.cashHighlights.map(
        ({ subscriptionId, reviewedOverdue, partial }) => ({
          subscriptionId,
          reviewedOverdue,
          partial,
        }),
      ),
    ).toEqual([
      {
        subscriptionId: "collections-flow",
        reviewedOverdue: "NPR 95,000.007",
        partial: true,
      },
      {
        subscriptionId: "other-collections",
        reviewedOverdue: "NPR 50",
        partial: true,
      },
    ]);
    expect(next.coverage[2].notes.join(" ")).toMatch(/incomplete/i);
    expect(next.coverage[3].snapshot).toEqual([
      expect.objectContaining({ value: "NPR 50" }),
    ]);
    expect(next.coverage[4].snapshot.map(({ value }) => value)).toEqual([
      "0 of 1 shipment",
      "1 shipment",
    ]);
    expect(
      next.followUps.filter(({ title }) => title === "Other · I-1"),
    ).toHaveLength(2); // One current exact record and one stale case.
    expect(
      next.followUps.find((item) => item.subscriptionId === "old-collections")
        ?.headline,
    ).not.toMatch(/95,000/);
    expect(
      next.followUps.find((item) => item.caseId === "source-row:Unseen-D1")
        ?.headline,
    ).toMatch(/unknown/i);
    expect(next.visibilityGap).toMatchObject({
      caseId: "source-row:Unseen-D1",
      evidenceGap: true,
      importance: expect.stringMatching(/matching physical count is missing/),
    });
  });

  it("reports source-proven corrections and later outcomes without treating mixed units or routine rows as closure", () => {
    const invoice = record(["New", "I-2"], "settled", {
      aged_amount: ["123000", "NPR"],
      overdue_balance: ["0", "NPR"],
      net_posted: ["123000", "NPR"],
    });
    const sales = record(["Trading", "East"], "recovered", {
      baseline_volume: ["100", "tonnes"],
      review_volume: ["50", "tonnes"],
      volume_decline: ["50", "tonnes"],
      later_posted: ["77", "tonnes"],
      recovery_threshold: ["75", "tonnes"],
    });
    const mixed = record(
      ["Mixed", "A-2", "1"],
      "unknown",
      {
        requested: ["20", "tonnes"],
        cleared: ["30", "bags"],
        accepted: ["20", "bags"],
        remaining_demand: [null, "tonnes"],
      },
      false,
    );
    const ordinary = record(
      ["Ordinary", "I-3"],
      "settled",
      { overdue_balance: ["0", "NPR"] },
      false,
    );
    const stock = record(["Yard", "D1"], "matched", {
      expected_ledger: ["30", "tonnes"],
      reported_count: ["30", "tonnes"],
      ledger_less_count: ["0", "tonnes"],
    });
    const stockWorkspace = workspace("daily", [stock]);
    const salesWorkspace = workspace("lost_sales", [sales]);
    salesWorkspace.domain!.metrics = [
      {
        id: "tracked-declining-dealers",
        label: "Outlets below the review threshold",
        value: "1",
        unit: "outlets",
        status: "known",
        as_of: asOf,
        time_basis: "snapshot",
        definition_version: "preset-v1",
        case_ids: [sales.id],
        denominator_case_ids: [],
      },
    ];
    const partial = buildMorningBrief([
      workspace("collections", [invoice, ordinary]),
      salesWorkspace,
      workspace("orders", [mixed]),
      stockWorkspace,
    ]);

    expect(partial.outcomes.map((row) => row.title)).toEqual(
      expect.arrayContaining(["New · I-2", "Trading · East", "Yard · D1"]),
    );
    expect(
      partial.outcomes.find((row) => row.title === "Trading · East")?.headline,
    ).toContain("77 tonnes");
    expect(partial.coverage[1].snapshot).toEqual([
      expect.objectContaining({
        label: "Outlets below threshold in the review period",
        value: "1 outlet",
      }),
    ]);
    expect(
      partial.outcomes.find((row) => row.title === "New · I-2")?.comparison,
    ).toContain("NPR 123,000 posted");
    expect(partial.outcomes.map((row) => row.title)).not.toContain(
      "Ordinary · I-3",
    );
    expect(partial.agenda).toEqual([]);
    expect(
      partial.followUps.find((row) => row.title.startsWith("Mixed"))
        ?.comparison,
    ).not.toMatch(/30 bags.*20 tonnes|20 tonnes.*30 bags/);

    const corrected = {
      ...stock,
      status: "shortage",
      cells: stock.cells.map((cell) => ({
        ...cell,
        value:
          cell.id === "ledger_less_count"
            ? "15"
            : cell.id === "reported_count"
              ? "15"
              : cell.value,
      })),
    };
    expect(
      buildMorningBrief([workspace("daily", [corrected])]).agenda[0].headline,
    ).toBe("15 tonnes short of the ledger");
  });
});
