import type { AnalyticsDomain } from "./api/analytics";
export type GoalCondition =
  | "healthy"
  | "moving"
  | "at_risk"
  | "blocked"
  | "inferred"
  | "achieved"
  | "unknown";

export interface GoalSummary {
  goal_id: string;
  version_id: string;
  owner_object_id: string;
  desired_state: string;
  standing: string;
  status: string;
  close_reason: string | null;
  superseded_by_goal_id?: string | null;
  grounded_object_ids: string[];
  contextual_object_ids?: string[];
  source_evidence_ids?: string[];
  updated_at: string;
  last_supported_at?: string | null;
  creation_method: "automatically_extracted" | "externally_declared";
  presentation_condition?: GoalCondition;
}

export interface GoalIntervention {
  person_id: string;
  kind: "act" | "confirm";
  reason: string;
  action: string;
  intended_effect: string;
  priority: "now" | "next" | "uncertain";
  priority_reason: string;
  evidence_ids: string[];
}

export type ProductOperation =
  | "human_reports"
  | "understanding"
  | "human_attention"
  | "runtime_settings"
  | "work"
  | "work_navigation"
  | "simulated_staff_questions"
  | "web_staff_questions"
  | "staff_case_subscriptions"
  | "shaurya_workspace"
  | "shaurya_workflow_home"
  | "shaurya_morning_brief"
  | "shaurya_follow_up_issuer"
  | "commitment_tracking"
  | "commitment_review"
  | "work_read"
  | "invoices"
  | "invoice_import"
  | "invoice_review"
  | "invoice_reconcile"
  | "analytics"
  | `analytics_${AnalyticsDomain}`
  | `analytics_import_${AnalyticsDomain}`
  | `analytics_preferences_${AnalyticsDomain}`
  | "management_brief"
  | "decisions_navigation"
  | "capability_requests"
  | "company_write"
  | "ask"
  | "assessment_refresh"
  | "next_resolve"
  | "next_accept"
  | "inquiry"
  | "goal_create"
  | "goal_revise"
  | "feedback"
  | "clarification"
  | "outcome_observation"
  | "outcome_evaluate"
  | "decision_commit"
  | "route_transition"
  | "delegation_transition";
export interface ProductSession {
  company_name?: string;
  reporting_timezone?: string;
  schema_version?: "product-browser-session-v1";
  identity?: {
    tenant_id: string;
    principal_id: string;
    actor_object_id: string | null;
    policy_revision: string;
  } | null;
  session_context?: string;
  context_required?: boolean;
  release_id?: string | null;
  authenticated: true;
  csrf_token: string;
  actor_object_id?: string | null;
  operations?: Partial<Record<ProductOperation, boolean>>;
  capability_provider_options?: { object_id: string; name: string }[];
  goal_owner_options?: { object_id: string; name: string }[];
}
export interface GapRead {
  clarification_replies?: {
    actor_object_id?: string;
    evidence_id: string;
    question_id: string;
    text: string;
    reported_at: string;
    request_key?: string | null;
  }[];
  brief?: { title: string; position: string; evidence_ids: string[] } | null;
  goal_version_id: string;
  goal_id?: string;
  assessment_id?: string | null;
  root_question_id?: string | null;
  text: string | null;
  freshness: "unassessed" | "current" | "stale" | "unavailable";
  refresh_state: "idle" | "pending" | "running" | "failed";
  assessed_at?: string | null;
  supporting_questions?: {
    investigation_id: string;
    question: string;
    resolution_need: string;
    materiality: string;
    current?: CurrentInquiry;
  }[];
  inquiry_admission?: {
    status: "none" | "admitted" | "rejected";
    questions: {
      investigation_id: string;
      question: string;
      resolution_need: string;
      materiality: string;
      current?: CurrentInquiry;
    }[];
    rejection_code?: string | null;
  } | null;
  conditions: {
    condition_id: string;
    label: string;
    summary: string;
    status: "satisfied" | "unsatisfied" | "blocked" | "unknown";
    evidence_ids: string[];
    interventions?: GoalIntervention[];
  }[];
  answer?: {
    segments: {
      text: string;
      factual: boolean;
      citations: {
        evidence_id: string;
        source_locator?: string | null;
        document_title?: string | null;
      }[];
    }[];
  } | null;
}

export interface CurrentInquiry {
  investigation_id: string;
  status:
    "open" | "resolved" | "rejected" | "expired" | "superseded" | "unavailable";
  question: string | null;
  working_state: string | null;
  next_needed: string | null;
}

export type GoalNextRecommendation =
  | {
      type: "question";
      question: string;
      rationale: string;
      purpose: "factual" | "owner_choice";
      resolution_need?: string;
      decision_request?: {
        authority_binding_id: string;
        required_scope: "decision" | "approval" | "delegation";
        options: DecisionOption[];
        constraints: string[];
      } | null;
    }
  | {
      type: "action";
      statement: string;
      intended_effect: string;
      rationale: string;
      constraints?: string;
    }
  | {
      type: "goal";
      desired_state: string;
      rationale: string;
    };

export interface GoalNextRun {
  current_inquiry?: CurrentInquiry | null;
  goal_id: string;
  goal_version_id: string;
  gap_assessment_id: string;
  run_id: string;
  status: "pending" | "running" | "completed" | "failed" | "indeterminate";
  freshness: "current" | "historical" | "unavailable";
  answer?: {
    goal_next?: {
      status: "ready" | "no_next" | "insufficient_context";
      recommendation: GoalNextRecommendation | null;
    } | null;
  } | null;
  failure_code?: string | null;
  proposal_digest?: string | null;
  acceptance?: {
    expectation_id?: string | null;
    command_id: string;
    status:
      | "inquiry"
      | "goal"
      | "reused_goal"
      | "owner_choice"
      | "recommendation_only"
      | "rejected";
    destination_id?: string | null;
    destination_version_id?: string | null;
    rejection_code?: string | null;
  } | null;
  owner_choice?: {
    status: "ready" | "missing_requirements" | "recorded";
    missing_requirements: string[];
    decision_id: string | null;
  } | null;
  followup_pending?: boolean;
  replayed: boolean;
}

export interface GraphRelation {
  relation_id: string;
  parent_goal_id: string;
  child_goal_id: string;
  relation_type: string;
  status: string;
  rationale?: string;
}
export interface GraphRoute {
  route_id: string;
  parent_goal_id: string;
  description: string;
  rationale: string;
  status: string;
  requirement_goal_ids: string[];
  version: number;
}
export interface GraphSnapshot {
  relations: GraphRelation[];
  routes: GraphRoute[];
}

export interface GoalIndex {
  goals: GoalSummary[];
  next_cursor: string | null;
}
export interface DecisionUpdate {
  goal_id: string;
  decision_id: string;
  question: string;
  chosen_option_id: string;
  choice: string;
  committed_at: string;
  evidence_id: string;
}
export interface GoalFocus {
  completion?: {
    reason: string;
    recorded_at: string;
    evidence_ids: string[];
  } | null;
  decision_updates?: DecisionUpdate[];
  related_goals?: GoalSummary[];
  connections?: {
    connection_id: string;
    goal_version_id: string;
    relation: "supports" | "blocks" | "contradicts" | "context";
    reason: string;
    evidence_ids: string[];
    object_ids: string[];
    state_entry_version_ids: string[];
    recorded_at: string;
  }[];
  goal: GoalSummary;
  gap: GapRead;
  history: GoalSummary[];
  graph: GraphSnapshot;
  latest_next?: GoalNextRun | null;
  workstreams: {
    workstream_id: string;
    goal_id: string;
    title: string;
    actor_object_ids: string[];
    summary: string;
    status: "moving" | "blocked" | "waiting" | "complete" | "unknown";
    target_condition_ids: string[];
    evolution_available: boolean;
    evolution: {
      event_id: string;
      kind:
        | "observed_work"
        | "work_state_changed"
        | "goal_adopted"
        | "goal_revised";
      summary: string;
      occurred_at: string;
      evidence_ids: string[];
    }[];
  }[];
  execution_coverage: {
    gap_condition_id: string;
    label: string;
    coverage: "covered" | "partially_covered" | "uncovered" | "unknown";
    workstream_ids: string[];
    blocker_summary?: string | null;
  }[];
  trajectory: {
    started_at: string;
    baseline_status: "available" | "partial" | "unavailable";
    start_states: {
      object_id: string;
      object_name: string;
      state_version: number;
      summary: string;
      recorded_at: string;
      evidence_ids: string[];
    }[];
    current_states: {
      object_id: string;
      object_name: string;
      state_version: number;
      summary: string;
      recorded_at: string;
      evidence_ids: string[];
    }[];
  } | null;
}

export interface GoalBriefRefreshResult {
  refresh: {
    goal_id: string;
    goal_version_id: string;
    refresh_id: string;
    assessment_id: string | null;
    status:
      | "pending"
      | "running"
      | "completed"
      | "obsolete"
      | "failed"
      | "indeterminate";
    failure_code: string | null;
  };
  next_status:
    | "not_ready"
    | "needs_adoption"
    | "not_authorized"
    | "unavailable"
    | "pending"
    | "running"
    | "completed"
    | "failed"
    | "indeterminate"
    | "historical";
  next_run_id: string | null;
}
export interface ReviewItem {
  goal: GoalSummary;
  gap: GapRead;
}
export interface PersonalGoalCitation {
  evidence_id: string;
  quote: string;
  source_locator: string;
  source_created_at: string | null;
  source_updated_at: string | null;
}
export interface PersonalGoalCard {
  goal_id: string;
  goal_version_id: string;
  person_id: string;
  rank: number;
  title: string;
  standing: "declared" | "inferred";
  relationship: string;
  relationship_support: PersonalGoalCitation[];
  priority: "now" | "next" | "later" | "uncertain";
  priority_reason: string;
  priority_support: PersonalGoalCitation[];
  status: "blocked" | "at_risk" | "moving" | "achieved" | "unknown";
  position: string;
  status_support: PersonalGoalCitation[];
  next_move: string;
  next_reason: string;
  next_support: PersonalGoalCitation[];
}
export interface AssessmentCoverage {
  scope: "company";
  active_goals: number;
  assessed_goals: number;
  current_goal_version_assessments: number;
  pending_refreshes: number;
  failed_refreshes: number;
  assessment_freshness_checked: boolean;
}
export interface PersonalGoals {
  configured: boolean;
  company_name?: string;
  person_id?: string;
  core?: {
    person_name: string;
    publication_sequence: number;
    items: {
      goal: GoalSummary;
      recorded_reason?: string;
      decision_updates?: DecisionUpdate[];
      gap: GapRead;
      latest_next: GoalNextRun | null;
      relevance: {
        kind:
          | "owner"
          | "participant"
          | "dependency"
          | "outcome"
          | "intervention"
          | "contribution";
        related_goal_id: string | null;
        relation_type: string | null;
        rationale: string | null;
      }[];
    }[];
    graph: GraphSnapshot;
    coverage: string;
    assessment_coverage_available?: boolean;
    assessment_coverage?: AssessmentCoverage;
  } | null;
  view: null | {
    person_id: string;
    person_name: string;
    view_id: string;
    prepared_at: string;
    freshness: "current" | "stale";
    coverage: string;
    unresolved_goal_count: number;
    reviewed_goal_count: number;
    cards: PersonalGoalCard[];
  };
}
export interface CompanyProjection {
  decision_updates?: DecisionUpdate[];
  company_name: string;
  goal_index: GoalIndex;
  review_queue: { items: ReviewItem[]; next_cursor: string | null };
  graph: GraphSnapshot;
  attention: {
    goal_id: string;
    source: "pinned" | "fyralis";
    reason: string;
  }[];
  material_changes: {
    change_id: string;
    goal_id: string;
    summary: string;
    occurred_at: string;
    unread: boolean;
  }[];
  state_changes?: StateChange[];
  goal_gaps?: { goal_id: string; gap: GapRead }[];
  capabilities: {
    object_id: string;
    statement: string;
    strength: string;
    confidence: string;
    evidence_ids: string[];
  }[];
}

export interface GoalImpact {
  goal_id: string;
  goal_version_id: string;
  goal_title: string;
  assessment_id: string;
  conditions: GapRead["conditions"];
}

export interface StateChange {
  change_id: string;
  object_id: string;
  object_name: string;
  previous_statement: string | null;
  current_statement: string;
  occurred_at: string;
  evidence_ids: string[];
  goal_impacts: GoalImpact[];
}

export interface EvidenceSource {
  evidence_id: string;
  artifact?: import("./api/work").ArtifactRef;
  content: string;
  kind: string;
  source_locator: string;
  source_item_key: string;
  source_created_at: string | null;
  source_updated_at?: string | null;
  recorded_at: string;
}

export interface ExecutiveInsight {
  insight_id: string;
  kind: "constraint" | "assumption" | "opportunity";
  headline: string;
  finding: string;
  why_it_matters: string;
  related_goal_ids: string[];
  evidence_ids: string[];
  counterpoint: string;
  open_question: string;
  test_to_run: string;
  what_would_change_view: string;
  timeline: { at: string; event: string; evidence_ids: string[] }[];
  suggested_question: string;
  observed_at: string;
}

export interface WaitingItem {
  item_id: string;
  user_object_id: string;
  type: "decision" | "approval" | "delegation";
  title: string;
  why: string;
  blocking_goal_ids: string[];
  authority_binding_id: string;
  required_input: string;
  created_at: string;
}

export interface DecisionOption {
  option_id: string;
  description: string;
}
export interface DecisionVersion {
  decision_id: string;
  question: string;
  blocking_reason: string;
  authority_binding_id: string;
  required_scope: "decision" | "approval" | "delegation";
  related_goal_ids: string[];
  constraints: string[];
  options: DecisionOption[];
  basis_evidence_ids: string[];
  status: "open" | "committed" | "obsolete";
  chosen_option_id: string | null;
  version: number;
  created_at: string;
}

export interface ScenarioVersion {
  scenario_id: string;
  title: string;
  description: string;
  status: "draft" | "accepted" | "rejected";
  version: number;
  created_at: string;
  creator_object_id?: string;
  target_goals?: { goal_id: string; title: string }[];
  allowed_actions?: ("accept" | "reject")[];
}

export interface DelegationVersion {
  delegation_id: string;
  delegate_object_id: string;
  delegator_name?: string | null;
  delegate_name?: string | null;
  target_goals?: { goal_id: string; title: string }[];
  delegator_object_id?: string;
  parent_binding_id?: string;
  valid_from?: string | null;
  valid_to?: string | null;
  allowed_actions?: ("accept" | "revoke")[];
  scope: string;
  target_goal_ids: string[];
  rationale: string;
  status: "proposed" | "accepted" | "revoked";
  version: number;
  created_at: string;
}
export interface OutcomeLayer {
  status:
    "supported" | "partially_supported" | "not_supported" | "inconclusive";
  summary: string;
}
export interface OutcomeContract {
  expectation: {
    expectation_id: string;
    goal_id: string;
    accepted_at: string;
    context: {
      chosen_next: string;
      immediate_effect: string;
      expectation: {
        parent_effect: string;
        observation_basis: string;
        evaluation_horizon: string | null;
      };
    };
  };
  status: "open" | "settled" | "cancelled";
  latest_assessment_id?: string | null;
  latest_assessment?: {
    assessment_id: string;
    status: "pending" | "running" | "completed" | "failed" | "indeterminate";
    freshness: "current" | "historical" | "unavailable";
    answer?: {
      goal_outcome?: {
        execution_outcome: string;
        execution_summary: string;
        immediate_effect: OutcomeLayer;
        parent_effect: OutcomeLayer;
        observation_sufficiency: string;
        concurrent_changes: string;
        disposition: string;
        disposition_reason: string;
      } | null;
      segments?: {
        text: string;
        factual: boolean;
        citations: { evidence_id: string }[];
      }[];
    } | null;
  } | null;
}
export interface OutcomeObservation {
  evidence_id: string;
  text: string;
  reported_at: string;
  author_name: string | null;
  corrects_evidence_id: string | null;
  can_correct?: boolean;
}
export interface ObservationPage {
  items: OutcomeObservation[];
  next_cursor: string | null;
  complete: boolean;
}
export interface OutcomePage {
  items: OutcomeContract[];
  next_cursor: string | null;
  complete: boolean;
}
export interface StateContext {
  snapshot?: Record<string, unknown>;
  goal_id?: string;
  goal_version_id?: string;
  state_changes: StateChange[];
  capabilities: CompanyProjection["capabilities"];
  trajectory?: GoalFocus["trajectory"];
  next_cursor: string | null;
  complete: boolean;
}
export interface ScenarioComparison {
  comparison: {
    scenario: ScenarioVersion;
    routes: {
      expected_version: number;
      current: GraphRoute | null;
      proposed: Omit<GraphRoute, "version">;
    }[];
    affected_goal_ids: string[];
  };
  target_goals?: { goal_id: string; title: string }[];
  impacts: { goal_id: string; goal_title?: string; gap: GapRead }[];
}

export interface GoalPursuitProjection {
  pursuit_id: string;
  goal_id: string;
  goal_version: string;
  version: number;
  phase:
    | "assess"
    | "select"
    | "handoff"
    | "execute"
    | "observe"
    | "verify"
    | "reassess"
    | "close";
  status:
    | "active"
    | "waiting"
    | "paused"
    | "needs_attention"
    | "achieved"
    | "cancelled";
  /** Reserved during handoff; readable after the native transition to execute. */
  work_id: string | null;
  wait_reason: string | null;
  message: string | null;
}

export interface InvoiceAskContext {
  invoice: string;
  as_of: string;
  revision?: number | null;
  line_id?: string | null;
  calculation_version?: 1;
}

export interface AnalyticsAskContext {
  domain: AnalyticsDomain;
  finding_id?: string;
  revision?: number;
  as_of?: string;
  filters?: Record<string, string>;
}

export type RuleValue =
  string | number | boolean | null | RuleValue[] | { [key: string]: RuleValue };

export interface StaffCasePreview {
  plan: { [key: string]: RuleValue };
  method: import("./api/workflows").CapabilityBindingRef;
  token: string;
  expires_at: string;
  title?: string;
}

export interface AskResponse {
  error?: string;
  workspace_scope?: import("./api/client").WorkspaceAskScope;
  workspace_sources?: {
    evidence_id: string;
    revision: number;
    rows?: number[];
    artifact_id?: string;
    kind?: import("./api/workflowWorkspace").WorkflowWorkspaceKind;
    scope?: import("./api/client").WorkspaceAskScope;
  }[];
  workspace_work_ids?: string[];
  invoice_workflow_text?: boolean;
  follow_up?: { domain: AnalyticsAskContext["domain"] };
  staff_case_preview?: StaffCasePreview;
  analytics_answer?: {
    context: AnalyticsAskContext;
    original: import("./api/work").ArtifactRef;
    sheet: string | null;
    data: Record<string, unknown>;
    referenced_rows?: number[];
    disposition: string;
  };
  invoice_answer?: {
    context: InvoiceAskContext;
    source: import("./api/work").ArtifactRef;
    sheet: string | null;
    rows: { line_id: string; row: number; receipt_id: string | null }[];
  };
  requested_at?: string;
  current_view?: boolean;
  thread_id?: string;
  goal_pursuit?: GoalPursuitProjection;
  summary_segment?: {
    text: string;
    factual: boolean;
    citations: NonNullable<AskResponse["segments"]>[number]["citations"];
  };
  work?: WorkFrame;
  answer_as_of?: string;
  saved_reply_unavailable?: boolean;
  /** Server-issued selected Work context; attached created work alone does not establish it. */
  message_work_id?: string;
  message_receipt?: {
    goal_pursuit?: GoalPursuitProjection;
    workflow?: import("./api/workflows").WorkflowProjection;
    work?: WorkFrame;
    work_proposal?: {
      outcome: string;
      kind: string;
      status: string;
      message: string;
    };
    report?: {
      status:
        | "saved_for_processing"
        | "not_saved"
        | "unconfirmed"
        | "needs_review"
        | "unavailable";
      kind?: "update" | "correction" | "suggestion";
      evidence_id?: string;
      message?: string;
      retry?: { goal_id?: string; goal_version_id?: string };
    };
    action_message?: string;
  };
  status?: "pending" | "running" | "completed" | "failed" | "cancelled";
  answer_origin?:
    | "clarification"
    | "stored_state"
    | "matched_state"
    | "synthesis"
    | "saved_goal"
    | "saved_gap"
    | "saved_next"
    | "saved_inquiries";
  matched_question?: string | null;
  state_entry_version_id?: string | null;
  coverage_statement?: string;
  semantic_calls?: number;
  searches?: number;
  elapsed_ms?: number;
  conversation_id: string;
  mode: "quick_answer" | "visual_query" | "navigate" | "action" | "work";
  query: string;
  answer?: string;
  goal_id: string | null;
  replayed?: boolean;
  visual_result?:
    | { type: "goal_focus"; goal_id: string }
    | {
        type: "goal_attention";
        goal_ids: string[];
        emphasis_goal_ids: string[];
        goals?: { goal_id: string; title: string }[];
        reasons?: { goal_id: string; reasons: string[] }[];
        coverage?: string;
        complete?: boolean;
        next_cursor?: string | null;
      }
    | {
        type: "model_diff";
        coverage?: string;
        complete?: boolean;
        next_cursor?: string | null;
        changes: {
          change_id: string;
          goal_id: string;
          summary: string;
          occurred_at: string;
          unread: boolean;
        }[];
      };
  proposed_action?:
    | {
        type: "set_goal_pin";
        goal_id: string;
        goal_version_id: string;
        pinned: boolean;
        confirmation_required: true;
      }
    | {
        type: "refresh_goal_next";
        goal_id: string;
        goal_version_id: string;
        gap_assessment_id: string;
        confirmation_required: true;
      };
  segments?: {
    text: string;
    factual: boolean;
    citations: {
      evidence_id: string;
      source_locator?: string | null;
      document_title?: string | null;
    }[];
  }[];
}

type WorkToolReference = { tool_id: string; version: number };

export type SavedWorkReply = { message: string; committed_version: number };

export interface WorkFrame {
  request: {
    command_id: string;
    outcome: string;
    resource_ids?: string[];
    planning_required?: boolean;
    goal_id?: string | null;
    goal_version?: string | null;
    goal_next_run_id?: string | null;
    goal_step?: {
      pursuit_id: string;
      assessment_id: string;
      approval_bindings?: Record<string, string>;
    };
    step_bindings?: {
      key: string;
      tools: WorkToolReference[];
    }[];
    step_requirements?: {
      step_key: string;
      depends_on: string[];
      readiness_checks: string[];
    }[];
    decision_requirements?: { guarded_steps: string[] }[];
    handoffs?: {
      source_step: string;
      target_step: string;
      source_tool: WorkToolReference;
      target_tool: WorkToolReference;
      output_pointer: string;
      argument_pointer: string;
    }[];
    argument_constraints?: {
      step_key: string;
      tool: WorkToolReference;
      pointer: string;
      equals_json: string;
    }[];
    checks?: {
      key: string;
      description: string;
      tool: WorkToolReference;
      pointer: string;
      equals_json: string | null;
      resource_ids?: string[];
      depends_on_resource_ids?: string[];
      exact_write?: { write_tool: WorkToolReference } | null;
    }[];
  };
  status:
    | "queued"
    | "running"
    | "waiting"
    | "needs_attention"
    | "completed"
    | "failed"
    | "cancelled";
  version: number;
  wait: {
    key: string;
    question: string;
    reason: "human_decision" | "external_event";
    native_decision_id?: string;
    originating_action_id?: string;
    decision?: {
      requirement_id: string;
      basis_digest: string;
      result_commands: string[];
      step_key: string;
      action: {
        command_id: string;
        tool: { tool_id: string; version: number };
        arguments_json: string;
      };
      expires_at: string;
    } | null;
  } | null;
  phase?: "idle" | "model_reserved" | "tool_reserved";
  pending: {
    command_id?: string;
    tool?: { tool_id: string; version: number };
  } | null;
  pending_reads?: {
    command_id: string;
    tool?: { tool_id: string; version: number };
  }[];
  messages: string[];
  plan_history?: {
    version: number;
    reason: string;
    steps: { key: string; action: string; depends_on: string[] }[];
    completion_keys: string[];
    unknowns: string[];
  }[];
  plan_needs_revision?: boolean;
  active_step_key?: string | null;
  invocations?: {
    command_id: string;
    corrects_command_id?: string | null;
    tool: { tool_id: string; version: number };
    arguments_json: string;
  }[];
  invocation_steps?: Record<string, string>;
  invocation_sources?: Record<
    string,
    {
      source_command_id: string;
      output_pointer: string;
      target_pointer: string;
    }[]
  >;
  invalidated_commands?: string[];
  completion_commands?: string[];
  verified_checks?: Record<string, string>;
  outcome?: {
    condition: "ready" | "needs_work" | "unknown" | "ended";
    reasons: string[];
    format_version?: 2;
    repair_findings?: string[];
    repair_subjects?: string[];
    observations: {
      finding_id?: string;
      subject_id?: string;
      check_key?: string;
      status?: "satisfied" | "unsatisfied" | "unknown";
      reason_code?: string;
      sources?: { evidence_id: string; revision_key: string }[];
      observed_at: string;
      complete: boolean;
      repository?: string | null;
      fix_revision?: string | null;
      executed_revision?: string | null;
      accepted_revision?: string | null;
      readiness_status?: "satisfied" | "unsatisfied" | "unknown" | null;
      acceptance_status?: "satisfied" | "unsatisfied" | "unknown" | null;
    }[];
  } | null;
  results: {
    command_id: string;
    tool: { tool_id: string; version: number };
    status: string;
    feedback: {
      code: string;
      message: string;
      retry_not_before?: string | null;
    } | null;
    data_json?: string | null;
    resources?: {
      resource_id: string;
      role: "input" | "target" | "destination";
      revision?: string | null;
    }[];
  }[];
}
