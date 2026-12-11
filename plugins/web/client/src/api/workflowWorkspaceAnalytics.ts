import { z } from "zod";
import { ApiError, request } from "./client";

const id = z.string().min(1);
const revision = z.number().int().positive();
const digest = z.string().regex(/^[a-f0-9]{64}$/);
const number = z.string().regex(/^-?\d+(\.\d+)?$/);
const offset = z.number().int().nonnegative();
const sourceRow = z.number().int().min(2);
const metric = z.object({
  id,
  label: id,
  formula: id,
  unit: z.string(),
  value: number.nullable(),
  status: z.enum(["known", "partial", "unknown"]),
  time_basis: z.enum(["snapshot", "period_flow", "cohort"]),
  period: id,
  reason: z.string().nullable(),
  record_count: offset,
});

const domain = z.enum(["receivables", "sales", "inventory"]);
export const workflowAnalyticsSummarySchema = z.object({
  scope: z.object({
    domain,
    dealer_ids: z.array(id),
    routes: z.array(z.object({ from_warehouse: id, to_warehouse: id })),
  }),
  source_revision: revision.nullable(),
  as_of: z.iso.datetime({ offset: true }).nullable(),
  status: z.enum(["current", "stale", "missing"]),
  snapshot_id: digest.nullable(),
  timezone: z.literal("Asia/Kathmandu"),
  metrics: z.array(metric),
});
export type AnalyticsWorkflowSummary = z.infer<
  typeof workflowAnalyticsSummarySchema
>;

const recordSchema = z.object({
  id: digest,
  type: z.enum([
    "receivable",
    "allocation",
    "sales_comparison",
    "internal_transfer",
  ]),
  label: id,
  amount: number,
  values: z.record(z.string(), z.string()),
  source_rows: z.array(sourceRow).min(1),
});
export type WorkflowAnalyticsRecord = z.infer<typeof recordSchema>;

const pageSchema = z.object({
  snapshot_id: digest,
  source_revision: revision,
  metric,
  records: z.array(recordSchema),
  next_offset: offset.nullable(),
  previous_offset: offset.nullable(),
});
const originalSchema = z.object({
  snapshot_id: digest,
  source_revision: revision,
  sheet: z.string().nullable(),
  rows: z
    .array(
      z.object({
        number: sourceRow,
        cells: z.record(z.string(), z.string().nullable()),
      }),
    )
    .min(1),
});

interface Selection {
  kind: string;
  subscriptionId: string;
  metricId: string;
  snapshotId: string;
}

function recordPath({ kind, metricId }: Selection) {
  return `/work/staff-cases/workspace/${encodeURIComponent(kind)}/metrics/${encodeURIComponent(metricId)}/records`;
}

function sourceQuery({ subscriptionId, snapshotId }: Selection) {
  return new URLSearchParams({
    subscription_id: subscriptionId,
    snapshot_id: snapshotId,
  });
}

export async function readAnalyticsMetric(
  selection: Selection,
  from: number,
  signal: AbortSignal,
) {
  const query = sourceQuery(selection);
  query.set("offset", String(from));
  const body = await request<unknown>(`${recordPath(selection)}?${query}`, {
    cache: "no-store",
    signal,
  });
  const page = pageSchema.safeParse(body);
  if (
    !page.success ||
    page.data.snapshot_id !== selection.snapshotId ||
    page.data.metric.id !== selection.metricId
  ) {
    throw new ApiError(502, "invalid_workflow_metric");
  }
  return page.data;
}

export async function readAnalyticsOriginal(
  selection: Selection,
  recordId: string,
  signal: AbortSignal,
) {
  const body = await request<unknown>(
    `${recordPath(selection)}/${encodeURIComponent(recordId)}/original?${sourceQuery(selection)}`,
    { cache: "no-store", signal },
  );
  const original = originalSchema.safeParse(body);
  if (!original.success || original.data.snapshot_id !== selection.snapshotId) {
    throw new ApiError(502, "invalid_workflow_metric_original");
  }
  return original.data;
}
