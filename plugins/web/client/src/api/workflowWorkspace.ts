import { z } from "zod";
import { ApiError, request } from "./client";
import { workflowMonitorSchema } from "./workflowMonitor";
import {
  caseInquiryReplySchema,
  caseUnderstandingSchema,
} from "./workflowUnderstanding";
import { workflowAnalyticsSummarySchema } from "./workflowWorkspaceAnalytics";

export const workflowWorkspaceKind = z.enum([
  "collections",
  "orders",
  "lost_sales",
  "dispatch",
  "management",
  "daily",
]);
export type WorkflowWorkspaceKind = z.infer<typeof workflowWorkspaceKind>;

const id = z.string().min(1);
const instant = z.iso.datetime({ offset: true });
const status = z.enum(["open", "verified", "unknown"]);
const label = z.string().min(1);
const refs = z.object({
  evidence_id: id,
  revision: z.number().int().positive(),
  artifact_id: id.nullish(),
});
const rows = z.array(z.number().int().positive());
const caseReports = z.array(
  z.object({
    recipient: label,
    text: z.string(),
    received_at: instant,
  }),
);
const caseSchema = z.object({
  case_id: id,
  key: z.array(label).min(1),
  status,
  due_at: instant.nullable(),
  work_ids: z.array(id),
  work_links: z.array(z.object({ work_id: id })),
  evidence: z.array(refs.extend({ rows })),
  reports: caseReports,
  measures: z.array(
    z.object({
      label,
      value: z.string().nullable(),
      unit: z.string().nullable(),
    }),
  ),
  next_actor: label.nullable(),
  reply_review_available: z.boolean(),
  reply_waiting_for_source_refresh: z.boolean(),
  understanding: caseUnderstandingSchema.nullable(),
});

const cell = z.object({
  id,
  label,
  value: z.string().nullable(),
  unit: z.string().nullish(),
});
const domainRecord = z.object({
  id,
  native_case_id: id.nullable(),
  source_record_id: id,
  in_current_cohort: z.boolean(),
  record_coverage: z.enum(["known", "unknown"]).optional(),
  finance_postings: z
    .array(
      z.object({
        posting: label,
        amount: z.string(),
        posted_at: instant.nullable(),
        source_row: z.number().int().positive(),
      }),
    )
    .optional(),
  key: z.array(label).min(1),
  label,
  status: z.string(),
  cells: z.array(cell),
  source_refs: z.array(
    z.object({
      resource_id: id,
      artifact_id: id,
      logical_revision: z.number().int().positive(),
      evidence_id: id.nullish(),
      row_numbers: rows,
    }),
  ),
  work_ids: z.array(id),
  reason: z.string().nullable(),
  reports: caseReports,
});
const domain = z.object({
  coverage_label: label,
  inspected_count: z.number().int().nonnegative(),
  eligible_count: z.number().int().nonnegative(),
  excluded_count: z.number().int().nonnegative(),
  metrics: z.array(
    z.object({
      id,
      label,
      value: z.string().nullable(),
      unit: z.string(),
      status: z.enum(["known", "partial", "unknown", "not_applicable"]),
      numerator: z.string().nullish(),
      denominator: z.string().nullish(),
      denominator_case_ids: z.array(id),
      case_ids: z.array(id),
      reason: z.string().nullish(),
      time_basis: z.enum(["snapshot", "forecast"]),
      as_of: instant,
      definition_version: z.literal("preset-v1"),
    }),
  ),
  views: z.array(
    z.object({
      kind: z.enum([
        "payment_calendar",
        "receivable_balances",
        "order_pipeline",
        "sales_comparison",
        "movement_table",
        "electricity_comparison",
        "reconciliation_matrix",
      ]),
      label,
      rows: z.array(
        z.object({
          id,
          label,
          status: z.string(),
          case_ids: z.array(id),
          cells: z.array(cell),
        }),
      ),
    }),
  ),
  records: z.array(domainRecord),
});
const offset = z.number().int().nonnegative();
const workspaceSchema = z.object({
  kind: workflowWorkspaceKind,
  label,
  status: z.enum(["available", "setup_required", "unavailable"]),
  scope_label: label,
  setup_available: z.boolean(),
  management_delegation_available: z.boolean(),
  subscriptions: z.array(
    z.object({
      subscription_id: id,
      status: z.enum(["active", "paused", "ended"]),
    }),
  ),
  subscription_id: id.nullable(),
  snapshot_id: id.nullable(),
  as_of: instant.nullable(),
  finance_reporting_cutoff: instant.optional(),
  read_only: z.boolean().optional(),
  source_revision: z.string().nullable(),
  stale: z.boolean(),
  coverage: z.enum(["current", "stale", "unknown"]),
  sources: z.array(refs),
  active_case_ids: z.array(id),
  cases: z.array(caseSchema),
  selected_case: caseSchema.nullable(),
  selected_record: domainRecord.nullable(),
  latest_inquiry_reply: caseInquiryReplySchema.nullish(),
  selection_id: id.nullable(),
  offset,
  next_offset: offset.nullable(),
  domain: domain.nullable(),
  reporting_timezone: z.string().refine((timezone) => {
    try {
      new Intl.DateTimeFormat("en", { timeZone: timezone });
      return true;
    } catch {
      return false;
    }
  }),
  local_date: z.iso.date().nullable(),
  monitor: workflowMonitorSchema.nullable(),
  analytics: workflowAnalyticsSummarySchema.nullable(),
});
export type StaffWorkspace = z.infer<typeof workspaceSchema>;
export type StaffWorkspaceCase = z.infer<typeof caseSchema>;
export type WorkspaceDomain = z.infer<typeof domain>;

export async function readWorkflowWorkspace(
  kind: WorkflowWorkspaceKind,
  options: {
    subscriptionId?: string | null;
    caseId?: string | null;
    offset?: number;
    signal?: AbortSignal;
  } = {},
): Promise<StaffWorkspace> {
  const query = new URLSearchParams();
  if (options.subscriptionId)
    query.set("subscription_id", options.subscriptionId);
  if (options.caseId) query.set("case_id", options.caseId);
  if (options.offset) query.set("offset", String(options.offset));
  const suffix = query.size ? `?${query}` : "";
  const payload = await request<unknown>(
    `/work/staff-cases/workspace/${kind}${suffix}`,
    {
      cache: "no-store",
      signal: options.signal,
    },
  );
  const parsed = workspaceSchema.safeParse(payload);
  if (!parsed.success) throw new ApiError(502, "invalid_workflow_workspace");
  const value = parsed.data;
  const selector = options.caseId ?? null;
  const record = value.selected_record;
  const selected = value.selected_case;
  if (
    value.kind !== kind ||
    value.offset !== (options.offset ?? 0) ||
    (value.next_offset !== null && value.next_offset <= value.offset) ||
    (value.subscription_id &&
      options.subscriptionId &&
      value.subscription_id !== options.subscriptionId) ||
    value.selection_id !== selector ||
    (record &&
      record.id !== selector &&
      record.source_record_id !== selector) ||
    (record && selected && record.native_case_id !== selected.case_id) ||
    (selected &&
      selected.case_id !== selector &&
      selected.case_id !== record?.native_case_id) ||
    (selector && (!value.subscription_id || (!selected && !record)))
  ) {
    throw new ApiError(502, "invalid_workflow_workspace");
  }
  return value;
}
