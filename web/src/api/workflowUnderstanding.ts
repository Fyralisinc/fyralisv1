import { z } from "zod";
import { ApiError, request } from "./client";

const id = z.string().min(1);
const date = z.iso.datetime({ offset: true });

const entry = z.object({
  entry_version_id: id,
  statement: z.string().min(1),
  formation: z.enum(["observed", "synthesized"]),
  updated_at: date,
  effective_at: date.nullable(),
  evidence_ids: z.array(id).min(1),
});

export const caseInquiryReplySchema = z.object({
  investigation_id: id,
  evidence_id: id,
  question_id: id.optional(),
  author: z.string().nullable(),
  reported_at: date,
  text: z.string().min(1),
});

export const caseUnderstandingSchema = z.object({
  subject_object_id: id,
  subject_name: z.string().min(1),
  status: z.enum(["current", "awaiting_assimilation"]),
  entries: z.array(entry).max(5),
  history: z.array(entry).max(5),
  original_evidence_ids: z.array(id),
  report_owner_object_id: id.nullable(),
  latest_inquiry_reply: caseInquiryReplySchema.nullish(),
});

export type CaseUnderstanding = z.infer<typeof caseUnderstandingSchema>;

export interface ContributionUnderstandingSelection {
  kind: string;
  subscriptionId: string;
  metricId: string;
  snapshotId: string;
  recordId: string;
}

export async function readContributionUnderstanding(
  selection: ContributionUnderstandingSelection,
  signal?: AbortSignal,
): Promise<CaseUnderstanding | null> {
  const { kind, subscriptionId, metricId, snapshotId, recordId } = selection;
  const encoded = [kind, metricId, recordId].map(encodeURIComponent);
  const query = new URLSearchParams({
    subscription_id: subscriptionId,
    snapshot_id: snapshotId,
  });
  const payload = await request<unknown>(
    `/work/staff-cases/workspace/${encoded[0]}/metrics/${encoded[1]}/records/${encoded[2]}/understanding?${query}`,
    { cache: "no-store", signal },
  );
  const parsed = z
    .object({ understanding: caseUnderstandingSchema.nullable() })
    .safeParse(payload);
  if (!parsed.success)
    throw new ApiError(502, "invalid_workflow_understanding");
  return parsed.data.understanding;
}
