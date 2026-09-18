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
  grounded_object_ids: string[];
  updated_at: string;
  presentation_condition?: GoalCondition;
}

export interface GapRead {
  goal_version_id: string;
  text: string | null;
  freshness: "unassessed" | "current" | "stale" | "unavailable";
  refresh_state: "idle" | "pending" | "running" | "failed";
  assessed_at?: string | null;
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

export interface GraphRelation {
  relation_id: string;
  parent_goal_id: string;
  child_goal_id: string;
  relation_type: string;
  status: string;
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
export interface GoalFocus {
  goal: GoalSummary;
  gap: GapRead;
  history: GoalSummary[];
  graph: GraphSnapshot;
}
export interface ReviewItem {
  goal: GoalSummary;
  gap: GapRead;
}
export interface CompanyProjection {
  company_name: string;
  goal_index: GoalIndex;
  review_queue: { items: ReviewItem[]; next_cursor: string | null };
  graph: GraphSnapshot;
  attention: {
    goal_id: string;
    reason: "unassessed" | "stale" | "unavailable";
  }[];
  material_changes: {
    change_id: string;
    goal_id: string;
    summary: string;
    occurred_at: string;
    unread: boolean;
  }[];
  capabilities: {
    object_id: string;
    statement: string;
    strength: string;
    confidence: string;
    evidence_ids: string[];
  }[];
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
}

export interface DelegationVersion {
  delegation_id: string;
  delegate_object_id: string;
  scope: string;
  target_goal_ids: string[];
  rationale: string;
  status: "proposed" | "accepted" | "revoked";
  version: number;
  created_at: string;
}
export interface OutcomeContract {
  expectation: {
    expectation_id: string;
    accepted_at: string;
    context: {
      chosen_next: string;
      immediate_effect: string;
      expectation: { observation: string; expected_by: string };
    };
  };
  status: "open" | "settled" | "cancelled";
  latest_assessment?: { status: string; freshness: string } | null;
}

export interface GoalNodeModel {
  goal: GoalSummary;
  condition: GoalCondition;
  level: "company" | "strategic" | "frontier";
  summary: string;
  x: number;
  y: number;
}
