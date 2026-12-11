import { z } from "zod";
import { ApiError, request } from "./client";
import {
  workflowWorkspaceKind,
  type WorkflowWorkspaceKind,
} from "./workflowWorkspace";

const text = z.string().min(1);
const timestamp = z.iso.datetime({ offset: true });
const person = z.object({ id: text, label: text });
const status = z.enum(["requested", "accepted"]);
const update = z.object({
  id: text,
  author_id: text,
  author_label: text,
  text: z.string().min(1).max(1000),
  posted_at: timestamp,
});
const receipt = z
  .object({
    id: text,
    workflow: workflowWorkspaceKind,
    subscription_id: text.nullable(),
    case_id: text.nullable(),
    record_label: text,
    requester_id: text,
    requester_label: text,
    owner_id: text,
    owner_label: text,
    due_date: z.iso.date(),
    local_date: z.iso.date().optional(),
    requested_at: timestamp,
    accepted_at: timestamp.nullable(),
    accepted_local_date: z.iso.date().nullable().optional(),
    status,
    dispatch_reconciled: z.boolean().optional(),
    instruction: z.string().max(500).nullable(),
    can_accept: z.boolean(),
    can_update: z.boolean().default(false),
    updates: z.array(update).max(50).default([]),
    latest_update_id: text.nullable().default(null),
    updated_at: timestamp.nullable().default(null),
    reviewer_choices: z.array(person).default([]),
    shared_with: person.nullable().default(null),
  })
  .refine(
    (value) => (value.status === "accepted") === (value.accepted_at !== null),
  );

const context = z.object({
  eligible: z.boolean(),
  owners: z.array(person),
  follow_up: receipt.nullable(),
  snapshot_id: text.nullable(),
});

const sharedSource = z.object({
  artifact_id: text,
  logical_revision: z.int().positive(),
  row_numbers: z.array(z.int().positive()).min(1),
});
const sharedFinance = z.object({
  currency: z.literal("NPR"),
  overdue_balance: z.string().regex(/^\d+(?:\.\d+)?$/),
  net_posted: z.string().regex(/^-?\d+(?:\.\d+)?$/),
});
const sharedStatus = z
  .object({
    id: text,
    record_label: text,
    owner_label: text,
    due_date: z.iso.date(),
    requested_at: timestamp,
    accepted_at: timestamp.nullable(),
    status,
    source: sharedSource.nullable(),
    bank_source: sharedSource.nullable(),
    finance: sharedFinance.nullable().default(null),
  })
  .refine(
    (value) => (value.status === "accepted") === (value.accepted_at !== null),
  );
const sharedList = z.object({ items: z.array(sharedStatus) });
const original = z.object({
  content: text,
  source_locator: z.string().startsWith("workspace-artifact:"),
});

export type RecordFollowUp = z.infer<typeof receipt>;
export type RecordFollowUpContext = z.infer<typeof context>;
export type SharedFollowUp = z.infer<typeof sharedStatus>;
export type SharedFollowUpSource = z.infer<typeof sharedSource>;
export interface FollowUpRecord {
  workflow: WorkflowWorkspaceKind;
  subscription_id: string;
  case_id: string;
}

interface RequestCommand extends FollowUpRecord {
  snapshot_id: string;
  owner_id: string;
  due_date: string;
  instruction: string | null;
  command_id: string;
}

const base = "/workspace/follow-ups";

function checked<T>(schema: z.ZodType<T>, value: unknown): T {
  const result = schema.safeParse(value);
  if (!result.success) throw new ApiError(502, "invalid_follow_up_response");
  return result.data;
}

function checkRecord(value: RecordFollowUp, record: FollowUpRecord) {
  if (
    value.workflow !== record.workflow ||
    value.subscription_id !== record.subscription_id ||
    value.case_id !== record.case_id
  ) {
    throw new ApiError(502, "invalid_follow_up_response");
  }
}

export async function readRecordFollowUpContext(
  record: FollowUpRecord,
  signal?: AbortSignal,
) {
  const query = new URLSearchParams({ ...record });
  const value = checked(
    context,
    await request<unknown>(`${base}/record?${query}`, {
      cache: "no-store",
      signal,
    }),
  );
  if (value.follow_up) checkRecord(value.follow_up, record);
  return value;
}

const jsonPost = (body: object): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export async function issueRecordFollowUp(command: RequestCommand) {
  const value = checked(
    receipt,
    await request<unknown>(`${base}/record`, jsonPost(command)),
  );
  checkRecord(value, command);
  if (
    value.owner_id !== command.owner_id ||
    value.due_date !== command.due_date ||
    (value.instruction ?? "") !== (command.instruction ?? "")
  ) {
    throw new ApiError(502, "invalid_follow_up_response");
  }
  return value;
}

export async function readRecordFollowUp(id: string, signal?: AbortSignal) {
  const value = checked(
    receipt,
    await request<unknown>(`${base}/${encodeURIComponent(id)}`, {
      cache: "no-store",
      signal,
    }),
  );
  if (value.id !== id) throw new ApiError(502, "invalid_follow_up_response");
  return value;
}

export async function acceptRecordFollowUp(id: string) {
  const value = checked(
    receipt,
    await request<unknown>(
      `${base}/${encodeURIComponent(id)}/accept`,
      jsonPost({}),
    ),
  );
  if (value.id !== id || value.status !== "accepted")
    throw new ApiError(502, "invalid_follow_up_response");
  return value;
}

export async function postRecordFollowUpUpdate(
  id: string,
  command: { command_id: string; text: string },
) {
  const value = checked(
    receipt,
    await request<unknown>(
      `${base}/${encodeURIComponent(id)}/updates`,
      jsonPost(command),
    ),
  );
  if (
    value.id !== id ||
    value.status !== "accepted" ||
    !value.updates.some(
      (note) => note.author_id === value.owner_id && note.text === command.text,
    )
  )
    throw new ApiError(502, "invalid_follow_up_response");
  return value;
}

export async function setRecordFollowUpReviewer(
  id: string,
  reviewer: string | null,
) {
  const value = checked(
    receipt,
    await request<unknown>(
      `${base}/${encodeURIComponent(id)}/share`,
      reviewer === null
        ? { method: "DELETE" }
        : jsonPost({ reviewer_id: reviewer }),
    ),
  );
  if (value.id !== id || (value.shared_with?.id ?? null) !== reviewer)
    throw new ApiError(502, "invalid_follow_up_response");
  return value;
}

export async function listSharedRecordFollowUps(signal?: AbortSignal) {
  return checked(
    sharedList,
    await request<unknown>(`${base}/shared`, { cache: "no-store", signal }),
  ).items;
}

export async function readSharedRecordFollowUp(
  id: string,
  signal?: AbortSignal,
) {
  const value = checked(
    sharedStatus,
    await request<unknown>(`${base}/shared/${encodeURIComponent(id)}`, {
      cache: "no-store",
      signal,
    }),
  );
  if (value.id !== id) throw new ApiError(502, "invalid_follow_up_response");
  return value;
}

export async function readSharedRecordFollowUpSource(
  id: string,
  kind: "source" | "bank-source",
  source: SharedFollowUpSource,
  signal?: AbortSignal,
) {
  const value = checked(
    original,
    await request<unknown>(`${base}/shared/${encodeURIComponent(id)}/${kind}`, {
      cache: "no-store",
      signal,
    }),
  );
  const heading = `${source.artifact_id}\nAccepted revision ${source.logical_revision}\n\n`;
  if (!value.content.startsWith(heading))
    throw new ApiError(502, "invalid_follow_up_source");
  return value.content.slice(heading.length);
}
