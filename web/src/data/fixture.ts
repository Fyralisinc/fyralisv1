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
  presentation_condition: GoalSummary["presentation_condition"] = "moving",
  grounded_object_ids: string[] = [],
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
  presentation_condition,
});
export const fixtureGoals = [
  goal("company", "$10M ARR by December 2027"),
  goal("growth", "Enterprise Growth is repeatable"),
  goal("retention", "Enterprise retention exceeds 95%"),
  goal(
    "atlas",
    "Atlas is live for enterprise customers",
    "declared",
    "blocked",
    ["rook"],
  ),
  goal("pipeline", "Enterprise pipeline reaches 3.1× coverage"),
  goal("soc2", "SOC2 readiness is established", "inferred", "inferred"),
  goal("acme", "Acme renews on expanded terms", "declared", "at_risk"),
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
        goal_version_id: `${id}-v1`,
        text:
          id === "atlas"
            ? "Legal approval and rollback verification remain."
            : "Current Gap needs review.",
        freshness: "current",
        refresh_state: "idle",
        assessed_at: "2026-09-18T08:00:00Z",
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
    { goal_id: "atlas", reason: "stale" },
    { goal_id: "soc2", reason: "unassessed" },
    { goal_id: "acme", reason: "stale" },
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
      description: "Ship under the approved exception.",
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
    goal_version_id: `${id}-v1`,
    text: "No current assessed Gap.",
    freshness: "unassessed",
    refresh_state: "idle",
    assessed_at: null,
    answer: null,
  },
  history: [],
  graph: fixtureGraph,
});
