import type {
  CompanyProjection,
  DecisionVersion,
  EvidenceSource,
  GapRead,
  GoalFocus,
  GoalIntervention,
  GoalNextRun,
  GoalSummary,
  PersonalGoals,
  WaitingItem,
} from "../model";

export const scenarioDate = "2026-10-17T09:00:00Z";
export const founder = "synthetic-alex";
const evidence: Record<string, EvidenceSource> = {};
const goals: GoalSummary[] = [];
const focuses: Record<string, GoalFocus> = {};

type Check = [
  string,
  GapRead["conditions"][number]["status"],
  string,
  GoalIntervention?,
];
function intervention(
  kind: "act" | "confirm",
  reason: string,
  action: string,
  intended_effect: string,
  priority: "now" | "next" | "uncertain",
  priority_reason: string,
): GoalIntervention {
  return {
    person_id: founder,
    kind,
    reason,
    action,
    intended_effect,
    priority,
    priority_reason,
    evidence_ids: [],
  };
}
function add(
  id: string,
  title: string,
  position: string,
  source: string,
  checks: Check[],
  options: {
    freshness?: GapRead["freshness"];
    owner?: string;
    standing?: string;
    next?: string;
    date?: string;
  } = {},
) {
  const date = options.date ?? scenarioDate;
  const evidenceId = `synthetic-${id}-source`;
  evidence[evidenceId] = {
    evidence_id: evidenceId,
    content: `SYNTHETIC SCENARIO · Rook Systems\n\n${source}`,
    kind: "document",
    source_locator: `preview://rook/${id}`,
    source_item_key: evidenceId,
    source_created_at: date,
    recorded_at: date,
  };
  const goal: GoalSummary = {
    goal_id: id,
    version_id: `${id}-v1`,
    owner_object_id: options.owner ?? "rook",
    desired_state: title,
    standing: options.standing ?? "declared",
    status: "active",
    close_reason: null,
    grounded_object_ids: ["rook"],
    contextual_object_ids: [founder],
    updated_at: date,
    last_supported_at: date,
    source_evidence_ids: [evidenceId],
    creation_method: "externally_declared",
  };
  const freshness = options.freshness ?? "current";
  const gap: GapRead = {
    goal_version_id: goal.version_id,
    assessment_id: freshness === "unassessed" ? null : `${id}-assessment-1`,
    text: position,
    brief:
      freshness === "unassessed"
        ? null
        : { title, position, evidence_ids: [evidenceId] },
    freshness,
    refresh_state: "idle",
    assessed_at: freshness === "unassessed" ? null : date,
    conditions: checks.map(([label, status, summary, personal], i) => ({
      condition_id: `${id}-check-${i}`,
      label,
      status,
      summary,
      evidence_ids: [evidenceId],
      interventions: personal
        ? [{ ...personal, evidence_ids: [evidenceId] }]
        : [],
    })),
    answer: {
      segments: [
        {
          text: position,
          factual: true,
          citations: [
            {
              evidence_id: evidenceId,
              document_title: `${title} — team update`,
              source_locator: `preview://rook/${id}`,
            },
          ],
        },
      ],
    },
  };
  const next: GoalNextRun | null = options.next
    ? {
        goal_id: id,
        goal_version_id: goal.version_id,
        gap_assessment_id: gap.assessment_id!,
        run_id: `${id}-next-1`,
        status: "completed",
        freshness: freshness === "current" ? "current" : "historical",
        proposal_digest: `${id}-proposal-1`,
        replayed: false,
        answer: {
          goal_next: {
            status: "ready",
            recommendation: {
              type: "action",
              statement: options.next,
              rationale: position,
              intended_effect:
                "Move the remaining condition forward without treating the whole goal as complete.",
            },
          },
        },
      }
    : null;
  goals.push(goal);
  focuses[id] = {
    goal,
    gap,
    latest_next: next,
    history: [],
    graph: { relations: [], routes: [] },
    workstreams: [],
    execution_coverage: [],
    trajectory: null,
    related_goals: [],
  };
}

add(
  "acme",
  "Keep Acme’s renewal on track",
  "Acme’s renewal is paused until the onboarding recovery plan has executive backing. Maya has the plan ready; the customer call is October 20.",
  "Maya, customer success lead · October 17\nAcme has not agreed to renew yet. The onboarding recovery plan is ready, but their executive sponsor wants Alex on the October 20 call. Alex needs to review the commitments with me before we share them. I own delivery and the customer follow-up.",
  [
    [
      "Recovery plan ready",
      "satisfied",
      "Maya has prepared a recovery plan with owners.",
    ],
    [
      "Executive commitment",
      "blocked",
      "The customer is waiting for executive backing of the recovery commitments.",
      intervention(
        "act",
        "Acme asked for you as executive sponsor. Maya owns delivery and needs your commitment review.",
        "Review Maya’s recovery commitments before the October 20 renewal call.",
        "Let Maya take a credible recovery commitment back to Acme.",
        "now",
        "The customer call is October 20; Maya needs time to revise the plan beforehand.",
      ),
    ],
    [
      "Renewal signed",
      "unsatisfied",
      "The customer has not signed the renewal.",
    ],
  ],
  {
    next: "Review the recovery commitments with Maya, then let her run the customer follow-up.",
  },
);
add(
  "growth",
  "Turn enterprise trials into customers",
  "Two qualified buyers are waiting for validation. One solutions engineer can run only one proof this week; the team needs a priority choice.",
  "Priya, sales lead · October 17\nHelix and Northstar have both qualified and requested hands-on integration validation. We have one solutions slot. Alex, please choose which buyer goes first; I will communicate the schedule. Helix has an October 23 procurement meeting. Northstar has not given us a decision date.",
  [
    [
      "Buyers qualified",
      "satisfied",
      "Both buyers have qualified for technical validation.",
    ],
    [
      "Solutions slot allocated",
      "blocked",
      "Priya cannot schedule the two buyers until the shared capacity has a priority.",
      intervention(
        "act",
        "Priya asked you to settle the trade-off across the two buyers.",
        "Choose the first validation slot with Priya; confirm a date for the second buyer.",
        "Unblock both customer schedules with one priority decision.",
        "now",
        "Helix has an October 23 procurement meeting. Northstar’s decision timing is unknown.",
      ),
    ],
    [
      "Trials reach procurement",
      "unsatisfied",
      "Neither buyer has completed its integration proof.",
    ],
  ],
  {
    next: "Prioritize the first validation slot with Priya and agree when the second buyer can start.",
  },
);
add(
  "atlas",
  "Launch Atlas for enterprise customers",
  "Security is approved. You need to choose the certification route, while Noah is running rollback verification. A route choice does not itself approve launch.",
  "Noah, engineering lead · October 17\nSecurity review is complete. Legal can review a limited launch exception in two days, or we can wait for full certification in three weeks. Alex owns that route decision. I am running rollback tests. I also need Alex to confirm whether the release engineer can stay on Atlas through October 21 rather than move to growth validation. A route choice is not Legal approval.",
  [
    [
      "Security approved",
      "satisfied",
      "The security team has approved the release.",
    ],
    [
      "Certification route chosen",
      "blocked",
      "Alex must choose exception review or full certification.",
    ],
    [
      "Rollback verification",
      "unsatisfied",
      "Noah is testing rollback and needs the release engineer through October 21.",
      intervention(
        "act",
        "Noah needs you to resolve a staffing conflict across Atlas and growth validation.",
        "Confirm the release engineer’s allocation with Noah through October 21.",
        "Keep rollback verification moving without silently double-booking the engineer.",
        "next",
        "Noah has work in progress; the allocation becomes a constraint on October 21.",
      ),
    ],
    [
      "Legal launch approval",
      "unknown",
      "The record does not establish launch approval under either route.",
    ],
  ],
  {
    next: "Choose the certification route, then confirm the staffing plan with Noah.",
  },
);
add(
  "onboarding",
  "Get new customers to value in seven days",
  "The handoff checklist is ready. The latest customer timing is missing, so the team cannot yet verify whether onboarding is faster.",
  "Maya · October 16\nWe started using the new onboarding checklist. Alex, you said you had the sponsor’s feedback from Birch; can you confirm whether they reached first value and on what date? I own updating the metric. We have not established that the seven-day target is met.",
  [
    [
      "Checklist adopted",
      "satisfied",
      "The team is using the new handoff checklist.",
    ],
    [
      "Birch time to first value",
      "unknown",
      "Maya is waiting for the customer timing Alex offered to confirm.",
      intervention(
        "confirm",
        "You hold the sponsor feedback Maya needs to update the metric.",
        "Confirm Birch’s first-value date with Maya, or tell her it is still unknown.",
        "Let Maya assess the result without guessing or launching another unnecessary task.",
        "uncertain",
        "No deadline is recorded for this confirmation.",
      ),
    ],
  ],
);
add(
  "hiring",
  "Hire a customer solutions lead",
  "The candidate is ready for an offer conversation. Priya needs a compensation ceiling before she can proceed.",
  "Priya · October 17\nThe reference checks for the customer solutions lead are complete. Please choose a compensation ceiling: 180k base within the approved band, or a 195k exception with finance review. I own the offer conversation. We will not send an offer until its terms are approved.",
  [
    ["References completed", "satisfied", "The reference checks are complete."],
    ["Compensation ceiling", "blocked", "Priya needs Alex’s budget decision."],
    ["Offer accepted", "unsatisfied", "No offer has been sent or accepted."],
  ],
);
add(
  "retention",
  "Keep enterprise retention above 95%",
  "Maya is running the renewal reviews. The portfolio is at 96%; the next review is October 22. No request for your intervention is recorded here.",
  "Maya · October 17\nEnterprise retention is 96%. I own the weekly renewal review and the next checkpoint is October 22. Acme’s executive escalation is tracked separately. No additional decision is requested from Alex for the portfolio review.",
  [
    [
      "Retention above target",
      "satisfied",
      "The latest recorded portfolio retention is 96%.",
    ],
    [
      "Weekly renewal review",
      "unsatisfied",
      "Maya is running the next review on October 22.",
    ],
  ],
  {
    owner: "maya",
    next: "Review renewal risks at Maya’s October 22 checkpoint.",
  },
);
add(
  "pipeline",
  "Build 3× qualified pipeline coverage",
  "Qualified pipeline coverage is 3.1× and all three saved checks are met. No personal next move is recorded.",
  "Priya · October 17\nQualified pipeline coverage is 3.1×. The target is 3×. Finance verified the opportunity values and sales reviewed the qualification criteria. No action is requested from Alex on this goal.",
  [
    ["Coverage above 3×", "satisfied", "Coverage is 3.1×."],
    ["Values verified", "satisfied", "Finance checked the opportunity values."],
    [
      "Qualification reviewed",
      "satisfied",
      "Sales reviewed qualification against the agreed criteria.",
    ],
  ],
);
add(
  "soc2",
  "Be ready for the SOC 2 review",
  "The last assessment said the vendor review was incomplete. That assessment is older than the latest company updates; current readiness is not established.",
  "Security review · October 5\nVendor review is incomplete as of October 5. Jamie owns the review. This update establishes no later readiness or request for Alex.",
  [
    [
      "Vendor review",
      "unknown",
      "Current vendor-review completion is unconfirmed.",
    ],
  ],
  { freshness: "stale", date: "2026-10-05T09:00:00Z" },
);
add(
  "company",
  "Reach $10M annual recurring revenue",
  "A company goal is recorded, but its progress has not been assessed. No percentage or next move is available.",
  "Company planning · October 1\nThe company target is $10M annual recurring revenue by December 2027. This scenario contains no complete assessment of the target. Growth, retention and hiring support it.",
  [],
  { freshness: "unassessed", date: "2026-10-01T09:00:00Z" },
);

focuses.atlas.workstreams = [
  {
    workstream_id: "synthetic-rollback",
    goal_id: "atlas",
    title: "Rollback verification",
    actor_object_ids: ["synthetic-noah"],
    summary:
      "Noah is running rollback tests; the engineer allocation is needed through October 21.",
    status: "moving",
    target_condition_ids: ["atlas-check-2"],
    evolution_available: true,
    evolution: [
      {
        event_id: "rollback-started",
        kind: "observed_work",
        summary:
          "Noah reports testing is in progress and requests allocation confirmation.",
        occurred_at: scenarioDate,
        evidence_ids: ["synthetic-atlas-source"],
      },
    ],
  },
];
focuses.atlas.execution_coverage = [
  {
    gap_condition_id: "atlas-check-2",
    label: "Rollback verification",
    coverage: "partially_covered",
    workstream_ids: ["synthetic-rollback"],
  },
];
focuses.retention.workstreams = [
  {
    workstream_id: "synthetic-renewal-review",
    goal_id: "retention",
    title: "Maya’s weekly renewal review",
    actor_object_ids: ["maya"],
    summary:
      "Maya owns the October 22 checkpoint. No additional founder decision is requested for this review.",
    status: "moving",
    target_condition_ids: ["retention-check-1"],
    evolution_available: false,
    evolution: [],
  },
];

const graph = {
  relations: [
    ["company", "growth"],
    ["company", "retention"],
    ["company", "hiring"],
    ["growth", "atlas"],
    ["growth", "pipeline"],
    ["retention", "acme"],
    ["retention", "onboarding"],
  ].map(([parent, child]) => ({
    relation_id: `${parent}-${child}`,
    parent_goal_id: parent,
    child_goal_id: child,
    relation_type: "required_for",
    status: "active",
  })),
  routes: [],
};
for (const focus of Object.values(focuses)) {
  focus.graph = {
    relations: graph.relations.filter((r) =>
      [r.parent_goal_id, r.child_goal_id].includes(focus.goal.goal_id),
    ),
    routes: [],
  };
  focus.related_goals = goals.filter(
    (g) =>
      focus.graph.relations.some((r) =>
        [r.parent_goal_id, r.child_goal_id].includes(g.goal_id),
      ) && g.goal_id !== focus.goal.goal_id,
  );
}
const decisions: DecisionVersion[] = [
  {
    decision_id: "atlas-route",
    question: "Choose Atlas’s certification route",
    blocking_reason:
      "Noah and Legal need a route before they can schedule the final launch work.",
    authority_binding_id: "synthetic-atlas-decision",
    required_scope: "decision",
    related_goal_ids: ["atlas"],
    constraints: [
      "A route choice does not authorize launch.",
      "Legal review takes two days; full certification is estimated at three weeks.",
    ],
    options: [
      {
        option_id: "review",
        description: "Request a formal limited-launch exception review.",
      },
      {
        option_id: "certify",
        description:
          "Wait for full certification before setting the launch date.",
      },
    ],
    basis_evidence_ids: ["synthetic-atlas-source"],
    status: "open",
    chosen_option_id: null,
    version: 1,
    created_at: scenarioDate,
  },
  {
    decision_id: "hiring-ceiling",
    question: "Set the solutions lead’s offer ceiling",
    blocking_reason:
      "Priya cannot start the offer conversation until the compensation ceiling is approved.",
    authority_binding_id: "synthetic-hiring-decision",
    required_scope: "decision",
    related_goal_ids: ["hiring"],
    constraints: [
      "No offer is sent by recording this decision.",
      "The 195k exception requires a separate finance review.",
    ],
    options: [
      {
        option_id: "band",
        description: "Stay within the approved 180k base band.",
      },
      {
        option_id: "exception",
        description: "Request finance review of a 195k base exception.",
      },
    ],
    basis_evidence_ids: ["synthetic-hiring-source"],
    status: "open",
    chosen_option_id: null,
    version: 1,
    created_at: scenarioDate,
  },
];
export function createScenario() {
  return structuredClone({
    goals,
    focuses,
    evidence,
    graph,
    decisions,
    materialChanges: [
      {
        change_id: "acme-update",
        goal_id: "acme",
        summary:
          "Acme’s sponsor asked Alex to join the October 20 renewal call. Maya’s recovery plan is ready for commitment review.",
        occurred_at: scenarioDate,
        unread: true,
      },
      {
        change_id: "growth-update",
        goal_id: "growth",
        summary:
          "Northstar qualified for validation, joining Helix in the queue. One engineer is available; the second buyer now needs a scheduled slot.",
        occurred_at: scenarioDate,
        unread: true,
      },
      {
        change_id: "atlas-update",
        goal_id: "atlas",
        summary:
          "Security approved Atlas. Certification route and engineer allocation remain open; Noah has started rollback testing.",
        occurred_at: scenarioDate,
        unread: true,
      },
    ],
    pins: [] as string[],
    readUpdates: [] as string[],
  });
}
export type Scenario = ReturnType<typeof createScenario>;
export function company(s: Scenario): CompanyProjection {
  return {
    company_name: "Rook Systems",
    decision_updates: Object.values(s.focuses).flatMap(
      (focus) => focus.decision_updates ?? [],
    ),
    goal_index: { goals: s.goals, next_cursor: null },
    graph: s.graph,
    goal_gaps: s.goals.map((g) => ({
      goal_id: g.goal_id,
      gap: s.focuses[g.goal_id].gap,
    })),
    review_queue: {
      items: s.goals
        .filter((g) => s.focuses[g.goal_id].gap.freshness !== "current")
        .map((goal) => ({ goal, gap: s.focuses[goal.goal_id].gap })),
      next_cursor: null,
    },
    attention: s.pins.map((goal_id) => ({
      goal_id,
      source: "pinned",
      reason: "Pinned by you.",
    })),
    material_changes: s.materialChanges.map((change) => ({
      ...change,
      unread: !s.readUpdates.includes(change.change_id),
    })),
    capabilities: [],
    state_changes: [],
  };
}
export function personal(s: Scenario, incomplete = false): PersonalGoals {
  return {
    configured: true,
    company_name: "Rook Systems",
    person_id: founder,
    view: null,
    core: {
      person_name: "Alex Morgan",
      publication_sequence: 1,
      coverage:
        "Authored synthetic scenario starting October 17, 2026. Read each assessment’s date; audit controls can introduce later evidence. Nine goals include blocked, delegated, completed, stale and unassessed work; this is not company inference or a learned personal ranking.",
      graph: s.graph,
      assessment_coverage: {
        scope: "company",
        active_goals: s.goals.filter((g) => g.status === "active").length,
        assessed_goals: s.goals.filter(
          (g) => s.focuses[g.goal_id].gap.assessment_id,
        ).length,
        current_goal_version_assessments: s.goals.filter(
          (g) =>
            s.focuses[g.goal_id].gap.assessment_id &&
            s.focuses[g.goal_id].gap.goal_version_id === g.version_id,
        ).length,
        pending_refreshes: 0,
        failed_refreshes: 0,
        assessment_freshness_checked: false,
      },
      items: incomplete
        ? []
        : s.goals.map((goal) => ({
            goal,
            gap: s.focuses[goal.goal_id].gap,
            latest_next: s.focuses[goal.goal_id].latest_next ?? null,
            decision_updates: s.focuses[goal.goal_id].decision_updates ?? [],
            relevance: [
              {
                kind: "participant",
                related_goal_id: null,
                relation_type: null,
                rationale:
                  "Authored synthetic relationship for the founder journey.",
              },
            ],
          })),
    },
  };
}
export function waiting(s: Scenario): WaitingItem[] {
  return s.decisions
    .filter((d) => d.status === "open")
    .map((d) => ({
      item_id: d.decision_id,
      user_object_id: founder,
      type: "decision",
      title: d.question,
      why: d.blocking_reason,
      blocking_goal_ids: d.related_goal_ids,
      authority_binding_id: d.authority_binding_id,
      required_input: "Choose a path after reviewing the constraints.",
      created_at: d.created_at,
    }));
}
