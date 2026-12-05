import { z } from "zod";

export const monitorActionSchema = z.enum(["pause", "resume"]);
const monitorEventSchema = z.strictObject({
  revision: z.number().int().positive(),
  action: monitorActionSchema,
  actor_id: z.string(),
  occurred_at: z.iso.datetime({ offset: true }),
});
export const monitorRuleSchema = z.strictObject({
  operation: z.string(),
  comparison: z.string(),
  threshold: z.string(),
});
const settingsSchema = z.strictObject({
  authoring_id: z.string(),
  method: z.strictObject({
    capability_id: z.string(),
    capability_version: z.number().int().positive(),
    binding_version: z.number().int().positive(),
  }),
  ends_at: z.iso.datetime({ offset: true }),
  follow_up_seconds: z.number().int().positive().nullable(),
  max_cases: z.number().int().positive(),
  max_runs: z.number().int().positive(),
  source_resource_ids: z.array(z.string()),
  opening: monitorRuleSchema,
  settlement: monitorRuleSchema,
  run_now_available: z.literal(false),
  next_check_at: z.null(),
});
export const workflowMonitorSchema = z.strictObject({
  state: z.enum(["active", "paused", "disabled", "degraded", "unknown"]),
  revision: z.number().int().nonnegative(),
  available_actions: z.array(monitorActionSchema),
  last_checked_at: z.iso.datetime({ offset: true }).nullable(),
  last_successful_input_at: z.iso.datetime({ offset: true }).nullable(),
  settings: settingsSchema,
  activity: z.array(monitorEventSchema).max(20),
});
export const monitorCommandResultSchema = workflowMonitorSchema.extend({
  receipt: monitorEventSchema,
});
