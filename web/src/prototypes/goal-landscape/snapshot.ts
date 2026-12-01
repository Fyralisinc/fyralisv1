import { z } from "zod";

const id = z.string().min(1);
export const sourceSchema = z.object({
  evidence_id: id,
  content: z.string(),
  kind: id,
  source_locator: z.string(),
  source_item_key: z.string(),
  source_created_at: z.string().nullable(),
  source_updated_at: z.string().nullish(),
  recorded_at: id,
});
const citation = z.object({
  evidence_id: id,
  document_title: z.string().nullish(),
  source_locator: z.string().nullish(),
});
const intervention = z.object({
  person_id: id,
  kind: z.enum(["act", "confirm"]),
  action: id,
  reason: id,
  intended_effect: id,
  priority: z.enum(["now", "next", "uncertain"]),
  priority_reason: id,
  evidence_ids: z.array(id),
});
const condition = z.object({
  condition_id: id,
  label: id,
  summary: id,
  status: z.enum(["satisfied", "unsatisfied", "blocked", "unknown"]),
  evidence_ids: z.array(id),
  interventions: z.array(intervention).default([]),
});
const recommendation = z.discriminatedUnion("type", [
  z.object({
    type: z.literal("question"),
    question: id,
    rationale: id,
    purpose: z.string(),
    resolution_need: z.string().optional(),
  }),
  z.object({
    type: z.literal("action"),
    statement: id,
    rationale: id,
    intended_effect: id,
    constraints: z.string().optional(),
    target_condition_ids: z.array(id).optional(),
  }),
  z.object({
    type: z.literal("goal"),
    desired_state: id,
    rationale: id,
    target_condition_ids: z.array(id).optional(),
  }),
]);
export const focusSchema = z
  .object({
    goal: z.object({
      goal_id: id,
      version_id: id,
      desired_state: id,
      standing: id,
      status: z.enum(["active", "closed"]),
      close_reason: z.string().nullish(),
      updated_at: id,
    }),
    gap: z.object({
      goal_version_id: id,
      assessment_id: id.nullable(),
      freshness: z.enum(["current", "stale", "unavailable", "unassessed"]),
      assessed_at: z.string().nullable(),
      brief: z
        .object({ title: id, position: id, evidence_ids: z.array(id) })
        .nullish(),
      text: z.string(),
      conditions: z.array(condition),
      answer: z
        .object({
          segments: z.array(
            z.object({
              text: z.string(),
              factual: z.boolean(),
              citations: z.array(citation),
            }),
          ),
          coverage_statement: z.string().optional(),
        })
        .nullish(),
    }),
    latest_next: z
      .object({
        goal_id: id,
        goal_version_id: id,
        gap_assessment_id: id,
        run_id: id,
        status: id,
        freshness: id,
        answer: z
          .object({
            goal_next: z.object({
              status: id,
              recommendation: recommendation.nullish(),
            }),
            segments: z
              .array(
                z.object({
                  text: z.string(),
                  factual: z.boolean(),
                  citations: z.array(citation),
                }),
              )
              .default([]),
            coverage_statement: z.string().optional(),
            rendered_text: z.string().optional(),
          })
          .nullish(),
        acceptance: z.unknown().optional(),
      })
      .nullish(),
    workstreams: z.array(
      z.object({
        workstream_id: id,
        goal_id: id,
        title: id,
        summary: id,
        status: z.enum(["moving", "blocked", "waiting", "complete", "unknown"]),
        target_condition_ids: z.array(id),
      }),
    ),
    execution_coverage: z.array(
      z.object({
        gap_condition_id: id,
        label: id,
        coverage: id,
        workstream_ids: z.array(id),
        blocker_summary: z.string().nullish(),
      }),
    ),
    decision_updates: z
      .array(
        z.object({
          decision_id: id,
          question: id,
          choice: id,
          committed_at: id,
          evidence_id: z.string().optional(),
        }),
      )
      .optional(),
  })
  .superRefine((focus, ctx) => {
    if (focus.gap.goal_version_id !== focus.goal.version_id)
      ctx.addIssue({
        code: "custom",
        message: "Saved Goal and assessment versions differ",
      });
    const ids = focus.gap.conditions.map((item) => item.condition_id);
    if (new Set(ids).size !== ids.length)
      ctx.addIssue({
        code: "custom",
        message: "Duplicate native condition identity",
      });
  });
export const copySchema = z.object({
  key: id,
  source_file: id,
  source_sha256: z.string().regex(/^[a-f0-9]{64}$/),
  title: id,
  orientation_points: z.array(id).min(2).max(3),
  situation: id,
  context: id,
  coverage_notice: id,
  scope_notes: z.record(z.string(), z.string()).optional(),
});
export const waitingSchema = z.object({
  item_id: id,
  user_object_id: id,
  type: z.enum(["decision", "approval", "delegation"]),
  title: id,
  why: id,
  blocking_goal_ids: z.array(id),
  required_input: z.string(),
  authority_binding_id: id,
  created_at: id,
});
export const snapshotSchema = z
  .object({
    schema_version: z.literal("fyralis-goal-landscape-preview-v4"),
    captured_at: id,
    company_name: id,
    tenant_id: id,
    person_id: id,
    waiting: z.array(waitingSchema),
    goals: z.array(
      z.object({
        key: id,
        source_sha256: id,
        copy: copySchema,
        focus: focusSchema,
      }),
    ),
  })
  .superRefine((snapshot, ctx) => {
    if (!snapshot.goals.length)
      ctx.addIssue({ code: "custom", message: "No saved goals" });
    if (
      new Set(snapshot.goals.map((item) => item.key)).size !==
      snapshot.goals.length
    )
      ctx.addIssue({ code: "custom", message: "Duplicate prototype key" });
    for (const item of snapshot.goals)
      if (item.source_sha256 !== item.copy.source_sha256)
        ctx.addIssue({
          code: "custom",
          message: "Curated overview source has changed: " + item.key,
        });
  });
export type LandscapeSnapshot = z.infer<typeof snapshotSchema>;
export type SavedFocus = z.infer<typeof focusSchema>;
export type SavedCondition = SavedFocus["gap"]["conditions"][number];

export function sourceIds(snapshot: LandscapeSnapshot) {
  return [
    ...new Set(
      snapshot.goals.flatMap(({ focus }) => [
        ...(focus.gap.brief?.evidence_ids ?? []),
        ...focus.gap.conditions.flatMap((check) => [
          ...check.evidence_ids,
          ...check.interventions.flatMap((item) => item.evidence_ids),
        ]),
        ...(focus.gap.answer?.segments.flatMap((part) =>
          part.citations.map((item) => item.evidence_id),
        ) ?? []),
        ...(focus.decision_updates?.flatMap((item) =>
          item.evidence_id ? [item.evidence_id] : [],
        ) ?? []),
        ...(focus.latest_next?.answer?.segments.flatMap((part) =>
          part.citations.map((item) => item.evidence_id),
        ) ?? []),
      ]),
    ),
  ];
}
