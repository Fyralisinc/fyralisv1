import { z } from "zod";
import { request } from "./client";
const option = z
  .object({ object_id: z.string().min(1), name: z.string() })
  .strict();
export const contextOptions = z
  .object({ owners: z.array(option), subjects: z.array(option) })
  .strict();
const current = z.object({
  investigation_id: z.string(),
  working_state: z.string().nullable(),
  next_needed: z.string().nullable(),
});
export const contribution = z.object({
  evidence_id: z.string(),
  text: z.string(),
  question_id: z.string().nullable(),
  status: z.enum(["none", "pending", "blocked", "complete"]),
  current: z.array(current),
  issue: z
    .object({ kind: z.literal("needs_context"), message: z.string() })
    .nullable(),
  owner_object_id: z.string().nullable(),
  subject_object_ids: z.array(z.string()),
  occurred_at: z.string().nullable(),
});
export type Contribution = z.infer<typeof contribution>;
export async function loadContext(path: string, query = "", selected = "") {
  return contextOptions.parse(
    await request<unknown>(
      `${path}/context?${new URLSearchParams({ q: query, ...(selected ? { selected } : {}) })}`,
    ),
  );
}
