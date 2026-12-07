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
export const understanding = z.object({
  owner_object_id: z.string(),
  subject_object_id: z.string(),
  subject_name: z.string(),
  entries: z.array(
    z.object({
      entry_version_id: z.string(),
      statement: z.string(),
      formation: z.enum(["observed", "synthesized"]),
      updated_at: z.string(),
      effective_at: z.string().nullable(),
      evidence_ids: z.array(z.string()),
    }),
  ),
  practices: z.array(
    z.object({
      capability_id: z.string(),
      version: z.number(),
      name: z.string(),
      outcome: z.string(),
      conditions: z.array(z.string()),
      exclusions: z.array(z.string()),
      unknowns: z.array(z.string()),
      steps: z.array(
        z.object({ key: z.string(), action: z.string(), role: z.string() }),
      ),
      handoffs: z.array(
        z.object({
          source_step: z.string(),
          target_step: z.string(),
          condition: z.string(),
          transferred: z.string(),
        }),
      ),
      episodes: z.array(z.object({ key: z.string(), summary: z.string() })),
      needs_review: z.boolean(),
    }),
  ),
  inquiries: z.array(current),
  next_offset: z.number().nullable(),
  coverage: z.string(),
});
export type WorkUnderstanding = z.infer<typeof understanding>;
export async function loadContext(path: string, query = "", selected = "") {
  return contextOptions.parse(
    await request<unknown>(
      `${path}/context?${new URLSearchParams({ q: query, ...(selected ? { selected } : {}) })}`,
    ),
  );
}
