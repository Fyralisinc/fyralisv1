import { z } from "zod";
import { ApiError, request } from "./client";
import {
  workflowWorkspaceKind,
  type WorkflowWorkspaceKind,
} from "./workflowWorkspace";

const text = z.string().min(1);
const timestamp = z.iso.datetime({ offset: true });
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
    status: z.enum(["requested", "accepted"]),
    instruction: z.string().max(500).nullable(),
    can_accept: z.boolean(),
    can_update: z.boolean().default(false),
    updates: z.array(update).max(50).default([]),
    latest_update_id: text.nullable().default(null),
    updated_at: timestamp.nullable().default(null),
  })
  .refine(
    (value) => (value.status === "accepted") === (value.accepted_at !== null),
  );

const context = z.object({
  eligible: z.boolean(),
  owners: z.array(z.object({ id: text, label: text })),
  follow_up: receipt.nullable(),
  snapshot_id: text.nullable(),
});

export type RecordFollowUp = z.infer<typeof receipt>;
export type RecordFollowUpContext = z.infer<typeof context>;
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
