import type {
  StaffWorkspace,
  WorkflowWorkspaceKind,
  WorkspaceDomain,
} from "../api/workflowWorkspace";
import { fixtureEvidence } from "../data/executiveFixture";
import type { createPreviewApi } from "./api";

// Fictional, browser-only contract fixtures. Never used by the production entry.
const cutoff = "2026-12-10T08:00:00+05:45";
const records: Partial<
  Record<WorkflowWorkspaceKind, WorkspaceDomain["records"]>
> = {
  collections: [
    record("reed-71", "Reed / F-71", "outstanding", [
      ["aged_amount", "Original aged amount", "275000", "NPR"],
      ["net_posted", "Finance posted (net)", "75000", "NPR"],
      ["overdue_balance", "Overdue balance", "200000", "NPR"],
    ]),
  ],
  orders: [
    record("sora-47", "Sora / N-47 / line 3", "partial", [
      ["requested", "Ordered", "88", "bags"],
      ["cleared", "Finance cleared", "61", "bags"],
      ["arrived", "Physically arrived", "58", "bags"],
      ["accepted", "Signed acceptance", "41", "bags"],
      ["remaining_demand", "Awaiting signed acceptance", "47", "bags"],
    ]),
  ],
  daily: [
    record("rewa-d8", "Rewa / Yard D-8", "unknown", [
      ["expected_ledger", "Expected ledger balance", "377", "tonnes"],
      ["reported_count", "Physical count", null, "tonnes"],
      ["ledger_less_count", "Variance", null, "tonnes"],
    ]),
  ],
};
const financeOriginal = {
  evidence_id: "reed-71-original",
  resource_id: "demo-register",
  artifact_id: "reed-71.csv",
  logical_revision: 2,
  row_numbers: [2],
  subscription_id: "demo-collections",
  snapshot_id: "demo-collections-r2",
  case_id: "reed-71",
};
const labels: Partial<Record<WorkflowWorkspaceKind, string>> = {
  collections: "Collections",
  orders: "Dealer orders",
  daily: "Daily checks",
};

function record(
  id: string,
  label: string,
  status: string,
  cells: [string, string, string | null, string][],
): WorkspaceDomain["records"][number] {
  return {
    id,
    native_case_id: id,
    source_record_id: id,
    in_current_cohort: true,
    record_coverage: "known",
    key: label.split(" / "),
    label,
    status,
    cells: cells.map(([id, label, value, unit]) => ({
      id,
      label,
      value,
      unit,
    })),
    source_refs: [
      {
        resource_id: "demo-register",
        artifact_id: `${id}.csv`,
        logical_revision: 2,
        evidence_id: `${id}-original`,
        row_numbers: [2],
      },
    ],
    work_ids: [],
    reports: [],
    reason: null,
  };
}

function projection(kind: WorkflowWorkspaceKind, url: URL): StaffWorkspace {
  const rows = records[kind] ?? [];
  const cases = rows.map((row) => ({
    case_id: row.id,
    key: row.key,
    status: "open" as const,
    due_at: null,
    work_ids: [],
    work_links: [],
    evidence: [
      {
        evidence_id: `${row.id}-original`,
        artifact_id: `${row.id}.csv`,
        revision: 2,
        rows: [2],
      },
    ],
    reports: [],
    measures: [],
    next_actor:
      kind === "collections" ? "Rita Shah · Sales" : "Operations desk",
    reply_review_available: false,
    reply_waiting_for_source_refresh: false,
    understanding: null,
  }));
  const selected = url.searchParams.get("case_id");
  return {
    kind,
    label: labels[kind] ?? kind,
    status: "available",
    scope_label: "Fictional operating workspace",
    setup_available: false,
    management_delegation_available: false,
    subscriptions: [{ subscription_id: `demo-${kind}`, status: "active" }],
    subscription_id: `demo-${kind}`,
    snapshot_id: `demo-${kind}-r2`,
    as_of: cutoff,
    source_revision: "2",
    stale: false,
    coverage: "current",
    sources: [],
    active_case_ids: cases.map(({ case_id }) => case_id),
    cases,
    selected_case: cases.find(({ case_id }) => case_id === selected) ?? null,
    selected_record: rows.find(({ id }) => id === selected) ?? null,
    selection_id: selected,
    offset: Number(url.searchParams.get("offset") ?? 0),
    next_offset: null,
    domain: {
      coverage_label:
        "Three fictional records for design review; not company-wide coverage",
      inspected_count: rows.length,
      eligible_count: rows.length,
      excluded_count: 0,
      metrics: [],
      views: [],
      records: rows,
    },
    reporting_timezone: "Asia/Kathmandu",
    local_date: "2026-12-10",
    monitor: null,
    analytics: null,
  };
}

export function operationsPreview(
  base: ReturnType<typeof createPreviewApi>,
): typeof window.fetch {
  return async (input, init) => {
    const url = new URL(String(input), window.location.origin);
    if (url.pathname === "/api/session") {
      const session = await (await base.fetch(input, init)).json();
      return Response.json({
        ...session,
        company_name: "Shaurya · fictional",
        reporting_timezone: "Asia/Kathmandu",
        operations: {
          ...session.operations,
          shaurya_workspace: true,
          shaurya_morning_brief: true,
          shaurya_workflow_home: false,
        },
      });
    }
    if (url.pathname === "/api/work/staff-cases/workspace")
      return Response.json({
        workflows: Object.entries(labels).map(([kind, label]) => ({
          kind,
          label,
          status: "available",
          setup_available: false,
          subscriptions: [
            { subscription_id: `demo-${kind}`, status: "active" },
          ],
        })),
      });
    if (url.pathname === "/api/workspace/attention")
      return Response.json({
        items: [
          {
            item_id: "demo-follow-up",
            target: {
              kind: "record_follow_up",
              workflow: "collections",
              direction: "sent",
              follow_up_id: "demo-request",
              due_date: "2026-12-11",
            },
            title: "Reed / F-71",
            detail: "Awaiting acceptance from Rita Shah (Sales)",
            due_at: null,
            state: "follow_up_requested",
            unread: false,
            follow_up: {
              owner_label: "Rita Shah (Sales)",
              local_date: "2026-12-10",
              days_overdue: 0,
              accepted_at: null,
              accepted_local_date: null,
              reporting_timezone: "Asia/Kathmandu",
              latest_update: null,
              finance: {
                currency: "NPR",
                overdue_balance: "200000",
                net_posted_since_request: "75000",
                bank_source: financeOriginal,
                balance_source: financeOriginal,
              },
            },
          },
        ],
      });
    if (url.pathname === "/api/workspace/follow-ups/shared")
      return Response.json({ items: [] });
    if (url.pathname === "/api/workspace/follow-ups/demo-request")
      return Response.json({
        id: "demo-request",
        workflow: "collections",
        subscription_id: "demo-collections",
        case_id: "reed-71",
        record_label: "Reed / F-71",
        requester_id: "alex",
        requester_label: "Alex Morgan",
        owner_id: "rita",
        owner_label: "Rita Shah (Sales)",
        due_date: "2026-12-11",
        local_date: "2026-12-10",
        requested_at: cutoff,
        accepted_at: null,
        accepted_local_date: null,
        status: "requested",
        instruction:
          "Confirm the next payment amount and date; check the matched Finance posting.",
        can_accept: false,
        can_update: false,
        updates: [],
        reviewer_choices: [],
        shared_with: null,
      });
    const match =
      /^\/api\/work\/staff-cases\/workspace\/(collections|orders|daily)$/.exec(
        url.pathname,
      );
    if (match)
      return Response.json(projection(match[1] as WorkflowWorkspaceKind, url));
    const original =
      /^\/api\/work\/staff-cases\/workspace\/(collections|orders|daily)\/cases\/([^/]+)\/evidence\/([^/]+)$/.exec(
        url.pathname,
      );
    if (original) {
      const row = records[original[1] as WorkflowWorkspaceKind]?.find(
        ({ id }) => id === original[2],
      );
      if (
        row &&
        original[3] === `${row.id}-original` &&
        url.searchParams.get("subscription_id") === `demo-${original[1]}` &&
        url.searchParams.get("snapshot_id") === `demo-${original[1]}-r2`
      )
        return Response.json({
          ...fixtureEvidence["atlas-legal-review"],
          evidence_id: original[3],
          kind: "document",
          source_item_key: original[3],
          source_locator: `workspace-artifact:demo-register:${row.id}.csv:2`,
          source_created_at: cutoff,
          recorded_at: cutoff,
          content: `${row.id}.csv\nAccepted revision 2\n\nRow 2 · ${row.label}\n${row.cells.map(({ label, value, unit }) => `${label}: ${value ?? "unknown"} ${unit ?? ""}`).join("\n")}`,
        });
      return Response.json(
        { error: "preview_source_unavailable" },
        { status: 404 },
      );
    }
    // The base itself is a closed synthetic router; it never calls native fetch.
    return base.fetch(input, init);
  };
}
