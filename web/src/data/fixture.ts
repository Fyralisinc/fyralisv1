import type {
  CompanyProjection,
  DecisionVersion,
  DelegationVersion,
  GoalFocus,
  GoalSummary,
  ScenarioVersion,
  WaitingItem,
} from "../model";

const goal = (
  id: string,
  desired: string,
  standing = "declared",
  presentation_condition: GoalSummary["presentation_condition"] = "unknown",
  grounded_object_ids: string[] = [],
  creation_method: GoalSummary["creation_method"] = "externally_declared",
): GoalSummary => ({
  goal_id: id,
  version_id: `${id}-v1`,
  owner_object_id: "rook",
  desired_state: desired,
  standing,
  status: "active",
  close_reason: null,
  grounded_object_ids,
  updated_at: "2026-09-18T08:00:00Z",
  creation_method,
  presentation_condition,
});
export const fixtureGoals = [
  goal("company", "$10M ARR by December 2027"),
  goal("growth", "Enterprise Growth is repeatable", "declared", "moving"),
  goal("retention", "Enterprise retention exceeds 95%"),
  goal(
    "atlas",
    "Atlas is live for enterprise customers",
    "declared",
    "blocked",
    ["rook"],
  ),
  goal("pipeline", "Enterprise pipeline reaches 3.1× coverage"),
  goal(
    "soc2",
    "SOC2 readiness is established",
    "inferred",
    "unknown",
    [],
    "automatically_extracted",
  ),
  goal("acme", "Acme renews on expanded terms"),
];
const fixtureGraph = {
  relations: [
    {
      relation_id: "company-growth",
      parent_goal_id: "company",
      child_goal_id: "growth",
      relation_type: "required_for",
      status: "active",
    },
    {
      relation_id: "company-retention",
      parent_goal_id: "company",
      child_goal_id: "retention",
      relation_type: "required_for",
      status: "active",
    },
    {
      relation_id: "growth-atlas",
      parent_goal_id: "growth",
      child_goal_id: "atlas",
      relation_type: "required_for",
      status: "active",
    },
    {
      relation_id: "growth-pipeline",
      parent_goal_id: "growth",
      child_goal_id: "pipeline",
      relation_type: "required_for",
      status: "active",
    },
    {
      relation_id: "growth-soc2",
      parent_goal_id: "growth",
      child_goal_id: "soc2",
      relation_type: "required_for",
      status: "active",
    },
    {
      relation_id: "retention-acme",
      parent_goal_id: "retention",
      child_goal_id: "acme",
      relation_type: "required_for",
      status: "active",
    },
  ],
  routes: [],
};
export const fixtureCompany: CompanyProjection = {
  company_name: "Rook Systems",
  goal_index: { goals: fixtureGoals, next_cursor: null },
  review_queue: {
    items: ["atlas", "soc2", "acme"].map((id) => ({
      goal: fixtureGoals.find((item) => item.goal_id === id)!,
      gap: {
        goal_id: id,
        goal_version_id: `${id}-v1`,
        assessment_id: `${id}-gap-1`,
        text:
          id === "atlas"
            ? "Legal approval and rollback verification remain."
            : "Current Gap needs review.",
        freshness: id === "atlas" ? "stale" : "unassessed",
        refresh_state: "idle",
        assessed_at: "2026-09-18T08:00:00Z",
        conditions:
          id === "atlas"
            ? [
                {
                  condition_id: "atlas-gap-1:condition:1",
                  label: "Legal approval",
                  summary: "The launch exception still needs Legal approval.",
                  status: "blocked",
                  evidence_ids: ["atlas-legal-review"],
                },
                {
                  condition_id: "atlas-gap-1:condition:2",
                  label: "Rollback verification",
                  summary: "Final production rollback verification remains.",
                  status: "unsatisfied",
                  evidence_ids: ["atlas-legal-review"],
                },
              ]
            : [],
        answer:
          id === "atlas"
            ? {
                segments: [
                  {
                    text: "Legal approval and rollback verification remain.",
                    factual: true,
                    citations: [
                      {
                        evidence_id: "atlas-legal-review",
                        source_locator: "slack://rook/atlas-launch/42",
                        document_title: "Atlas launch review",
                      },
                    ],
                  },
                ],
              }
            : null,
      },
    })),
    next_cursor: null,
  },
  graph: fixtureGraph,
  attention: [
    {
      goal_id: "atlas",
      source: "fyralis",
      reason: "The current Gap needs reassessment.",
    },
    {
      goal_id: "soc2",
      source: "fyralis",
      reason: "Current Gap has not been assessed.",
    },
    {
      goal_id: "acme",
      source: "fyralis",
      reason: "The current Gap needs reassessment.",
    },
  ],
  material_changes: [
    {
      change_id: "goal:atlas-v1",
      goal_id: "atlas",
      summary: "Atlas launch Goal changed",
      occurred_at: "2026-09-18T08:00:00Z",
      unread: true,
    },
  ],
  goal_gaps: [
    {
      goal_id: "atlas",
      gap: {
        goal_id: "atlas",
        assessment_id: "atlas-gap-1",
        goal_version_id: "atlas-v1",
        text: "Legal approval and final rollback verification remain before launch authorization can be established.",
        freshness: "stale",
        refresh_state: "idle",
        assessed_at: "2026-09-18T08:00:00Z",
        conditions: [],
        answer: {
          segments: [
            {
              text: "Legal approval and final rollback verification remain.",
              factual: true,
              citations: [
                {
                  evidence_id: "atlas-legal-review",
                  document_title: "Atlas launch review",
                  source_locator: "slack://rook/atlas-launch/42",
                },
              ],
            },
          ],
        },
      },
    },
    {
      goal_id: "growth",
      gap: {
        goal_id: "growth",
        assessment_id: "growth-gap-1",
        goal_version_id: "growth-v1",
        text: "Two qualified opportunities are waiting for a credible early integration validation path.",
        freshness: "current",
        refresh_state: "idle",
        assessed_at: "2026-09-20T16:00:00Z",
        conditions: [],
        answer: {
          segments: [
            {
              text: "Two qualified opportunities are waiting for a credible early integration validation path.",
              factual: true,
              citations: [
                {
                  evidence_id: "growth-pipeline-review",
                  document_title: "Enterprise pipeline review",
                  source_locator: "notion://rook/growth/pipeline-review",
                },
              ],
            },
          ],
        },
      },
    },
    {
      goal_id: "pipeline",
      gap: {
        goal_id: "pipeline",
        assessment_id: "pipeline-gap-1",
        goal_version_id: "pipeline-v1",
        text: "Pipeline is near, but has not yet reached, planned 3.1x coverage.",
        freshness: "current",
        refresh_state: "idle",
        assessed_at: "2026-09-18T10:00:00Z",
        conditions: [],
      },
    },
    ...["company", "retention", "soc2", "acme"].map((goal_id) => ({
      goal_id,
      gap: {
        goal_id,
        goal_version_id: `${goal_id}-v1`,
        text: null,
        freshness: "unassessed" as const,
        refresh_state: "idle" as const,
        conditions: [],
      },
    })),
  ],
  state_changes: [
    {
      change_id: "state-entry:atlas-rollback-v2",
      object_id: "atlas-project",
      object_name: "Project Atlas",
      previous_statement: "Rollback verification work started.",
      current_statement: "Rollback verification reached production testing.",
      occurred_at: "2026-09-18T08:00:00Z",
      evidence_ids: ["atlas-rollback-start", "atlas-legal-review"],
      related_goal_ids: ["atlas"],
    },
    {
      change_id: "state-entry:growth-validation-v1",
      object_id: "enterprise-growth",
      object_name: "Enterprise growth",
      previous_statement: null,
      current_statement:
        "Two qualified opportunities are waiting for an early integration validation plan.",
      occurred_at: "2026-09-20T16:00:00Z",
      evidence_ids: ["growth-pipeline-review", "growth-deal-notes"],
      related_goal_ids: ["growth", "pipeline"],
    },
    {
      change_id: "state-entry:healthcare-inquiries-v1",
      object_id: "healthcare-market",
      object_name: "Healthcare customer inquiries",
      previous_statement: null,
      current_statement:
        "Two healthcare prospects independently asked about audit-ready workflow history.",
      occurred_at: "2026-09-21T11:00:00Z",
      evidence_ids: ["healthcare-inquiry-one", "healthcare-inquiry-two"],
      related_goal_ids: ["growth", "soc2"],
    },
  ],
  capabilities: [
    {
      object_id: "rook",
      statement: "The team can execute enterprise launches.",
      strength: "strong",
      confidence: "high",
      evidence_ids: ["atlas-legal-review"],
    },
  ],
};
export const fixtureWaiting: WaitingItem[] = [
  {
    item_id: "atlas-route",
    user_object_id: "founder",
    type: "decision",
    title: "Choose Atlas certification route",
    why: "The launch cannot move until this is resolved.",
    blocking_goal_ids: ["atlas"],
    authority_binding_id: "atlas-approval",
    required_input: "Choose a route",
    created_at: "2026-09-18T08:00:00Z",
  },
];
export const fixtureDecision: DecisionVersion = {
  decision_id: "atlas-route",
  question: "Choose Atlas certification route",
  blocking_reason: "The launch cannot move until this is resolved.",
  authority_binding_id: "atlas-approval",
  required_scope: "decision",
  related_goal_ids: ["atlas"],
  constraints: ["Protect the enterprise launch window"],
  options: [
    {
      option_id: "exception",
      description: "Request a formal launch exception review.",
    },
    { option_id: "certify", description: "Wait for full certification." },
  ],
  basis_evidence_ids: ["atlas-legal-review"],
  status: "open",
  chosen_option_id: null,
  version: 1,
  created_at: "2026-09-18T08:00:00Z",
};
export const fixtureScenarios: ScenarioVersion[] = [
  {
    scenario_id: "expedited-atlas",
    creator_object_id: "alex",
    allowed_actions: ["accept", "reject"],
    title: "Expedited Atlas certification",
    description:
      "Compare an exception-led route with the current certification route.",
    status: "draft",
    version: 1,
    created_at: "2026-09-18T08:00:00Z",
  },
];
export const fixtureDelegations: DelegationVersion[] = [
  {
    delegation_id: "atlas-priya-approval",
    delegator_object_id: "alex",
    allowed_actions: ["accept"],
    delegate_object_id: "priya",
    scope: "approval",
    target_goal_ids: ["atlas"],
    rationale: "Priya owns enterprise launch approval while Alex is away.",
    status: "proposed",
    version: 1,
    created_at: "2026-09-18T08:00:00Z",
  },
];
export const fixtureFocus = (id: string): GoalFocus => ({
  goal: fixtureGoals.find((item) => item.goal_id === id) ?? fixtureGoals[0],
  gap: fixtureCompany.review_queue.items.find(
    (item) => item.goal.goal_id === id,
  )?.gap ?? {
    goal_id: id,
    goal_version_id: `${id}-v1`,
    assessment_id: null,
    text: "No current assessed Gap.",
    freshness: "unassessed",
    refresh_state: "idle",
    assessed_at: null,
    conditions: [],
    answer: null,
  },
  history: [],
  graph: fixtureGraph,
  trajectory: {
    started_at: "2026-08-12T09:00:00Z",
    baseline_status: id === "atlas" ? "available" : "unavailable",
    start_states:
      id === "atlas"
        ? [
            {
              object_id: "atlas-project",
              object_name: "Project Atlas",
              state_version: 1,
              summary:
                "Enterprise build was not yet approved; security was pending and Legal had not started review.",
              recorded_at: "2026-08-12T09:00:00Z",
              evidence_ids: ["atlas-kickoff"],
            },
          ]
        : [],
    current_states:
      id === "atlas"
        ? [
            {
              object_id: "atlas-project",
              object_name: "Project Atlas",
              state_version: 4,
              summary:
                "Security is approved; rollback verification is active and Legal approval remains blocked.",
              recorded_at: "2026-09-18T08:00:00Z",
              evidence_ids: ["atlas-legal-review"],
            },
          ]
        : [],
  },
  workstreams:
    id === "atlas"
      ? [
          {
            workstream_id: "next:atlas-next-1",
            goal_id: "atlas",
            title: "Complete production rollback verification",
            actor_object_ids: ["maya"],
            summary: "Establish rollback readiness for enterprise launch.",
            status: "moving",
            target_condition_ids: ["atlas-gap-1:condition:2"],
            evolution_available: true,
            evolution: [
              {
                event_id: "state-entry:rollback-v1",
                kind: "observed_work",
                summary: "Rollback verification work started.",
                occurred_at: "2026-09-17T08:00:00Z",
                evidence_ids: ["atlas-rollback-start"],
              },
              {
                event_id: "state-entry:rollback-v2",
                kind: "work_state_changed",
                summary: "Rollback verification reached production testing.",
                occurred_at: "2026-09-18T08:00:00Z",
                evidence_ids: ["atlas-legal-review"],
              },
            ],
          },
        ]
      : [],
  execution_coverage:
    id === "atlas"
      ? [
          {
            gap_condition_id: "atlas-gap-1:condition:1",
            label: "Legal approval",
            coverage: "uncovered",
            workstream_ids: [],
            blocker_summary: "The launch exception still needs Legal approval.",
          },
          {
            gap_condition_id: "atlas-gap-1:condition:2",
            label: "Rollback verification",
            coverage: "covered",
            workstream_ids: ["next:atlas-next-1"],
          },
        ]
      : [],
  latest_next:
    id === "atlas"
      ? {
          goal_id: id,
          goal_version_id: `${id}-v1`,
          gap_assessment_id: `${id}-gap-1`,
          run_id: `${id}-next-1`,
          status: "completed",
          freshness: "current",
          proposal_digest: `${id}-next-digest-1`,
          answer: {
            goal_next: {
              status: "ready",
              recommendation: {
                type: "question",
                question: "Has legal approved the Atlas launch exception?",
                purpose: "factual",
                rationale: "The answer determines whether launch can proceed.",
              },
            },
          },
          replayed: false,
        }
      : null,
});
