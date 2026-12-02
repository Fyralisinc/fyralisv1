import { request } from "./client";
import type { ArtifactRef } from "./work";
import type { WorkFrame } from "../model";
import type { PreparationFeedback } from "../app/PreparationFields";

type ToolRef = { tool_id: string; version: number };
export type CapabilityBindingRef = {
  capability_id: string;
  capability_version: number;
  binding_version: number;
};
export type WorkflowSource = {
  reference: string;
  kind:
    "instruction" | "reported_practice" | "example" | "hypothesis" | "unknown";
  revision?: string | null;
  passage?: string | null;
};
export type WorkflowDraft = {
  format_version: 1;
  draft_id: string;
  digest: string;
  name: string;
  provider_object_id: string;
  base_method?: CapabilityBindingRef | null;
  outcome: { description: string; outputs: string[] };
  context: {
    applicability: string[];
    exclusions: string[];
    required_roles: string[];
    unknowns: string[];
    sources: WorkflowSource[];
  };
  method: {
    steps: {
      key: string;
      action: string;
      role: string;
      inputs: string[];
      outputs: string[];
      tools: ToolRef[];
      depends_on: string[];
    }[];
    rules: {
      key: string;
      description: string;
      enforcement:
        "argument" | "handoff" | "check" | "human_decision" | "unsupported";
      target: string;
      explanation: string;
    }[];
  };
  checks: {
    coverage: { rule_key: string; check_key: string; profile_id: string }[];
  };
  limits: {
    scope: string;
    effects: ("read" | "write")[];
    stop_conditions: string[];
    escalations: string[];
  };
  preparation: {
    slots: { key: string; type: string; required: boolean; many?: boolean }[];
    checks: { key: string; description: string }[];
  };
  question?: string | null;
};
export type WorkflowReviewProjection = {
  draft_id: string;
  draft_digest: string;
  name: string;
  outcome: string;
  actions: string[];
  boundary: string;
  question?: string | null;
  sources: WorkflowSource[];
};
export type WorkflowPhase =
  | "drafting"
  | "needs_input"
  | "review"
  | "trial"
  | "verification"
  | "save_review"
  | "promotion"
  | "reusable"
  | "blocked"
  | "cancelled";
export type InvoiceQualificationRow = {
  line_id: string;
  gap: string;
  unit: string;
  receipt_ids: string[];
};
export type InvoiceQualificationDifference = {
  line_id: string;
  expected: InvoiceQualificationRow | null;
  actual: InvoiceQualificationRow | null;
};
type InvoiceWorkflowReport = {
  invoice_id: string;
  rows: InvoiceQualificationRow[];
  source: ArtifactRef;
  report: ArtifactRef;
};
export type WorkflowProjection = {
  format_version: 1;
  authoring_id: string;
  revision: number;
  phase: WorkflowPhase;
  instruction: string;
  draft?: WorkflowDraft | null;
  review?: WorkflowReviewProjection | null;
  review_digest?: string | null;
  question?: string | null;
  message?: string | null;
  feedback: {
    path: string;
    code: string;
    message: string;
    correction: string;
  }[];
  values: Record<string, unknown>;
  trial_work_id?: string | null;
  trial_work?: WorkFrame | null;
  method?: CapabilityBindingRef | null;
  can_author: boolean;
  can_continue?: boolean;
  selection_only?: boolean;
  can_promote: boolean;
  qualification_status?: WorkFrame["status"] | "starting" | null;
  qualification_issue_error?: string | null;
  qualification_work?: WorkFrame | null;
  invoice_qualification?: {
    invoice_slot?: string;
    output_slot?: string;
    resource_id: string;
  } | null;
  qualification_expectation?: {
    evidence_id: string;
    digest: string;
    rows: InvoiceQualificationRow[];
    invoice_key: string;
  } | null;
  qualification_differences?: InvoiceQualificationDifference[] | null;
  invoice_report?: InvoiceWorkflowReport;
  invoice_comparison?: {
    invoice_id: string;
    report: InvoiceWorkflowReport;
    differences: InvoiceQualificationDifference[];
  };
  requires_qualification_case?: boolean;
  policy?: { scope: string[]; expires_at: string };
  pending_control?: boolean;
  preparation_feedback?: PreparationFeedback | null;
  sources: WorkflowSource[];
};
export type WorkflowOperation =
  | "advance"
  | "answer"
  | "revise_case"
  | "revise_method"
  | "approve_trial"
  | "qualify_case"
  | "save_method"
  | "cancel";
export type WorkflowCommand = {
  command_id: string;
  expected_revision: number;
  operation: WorkflowOperation;
  target_digest?: string;
  payload: {
    message?: string;
    artifacts?: ArtifactRef[];
    values?: Record<string, unknown>;
    scope?: string;
    trial_work_id?: string;
    invoice_revision?: number;
    expected_artifacts?: {
      resource_id: string;
      artifact_id: string;
      format: "csv" | "json" | "text" | "document";
      expected_json: string;
    }[];
  };
};

const path = (id: string) => `/workflows/authoring/${encodeURIComponent(id)}`;
export const workflowsApi = {
  read: (id: string) => request<{ workflow: WorkflowProjection }>(path(id)),
  command: (id: string, command: WorkflowCommand) =>
    request<{ workflow: WorkflowProjection }>(`${path(id)}/commands`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(command),
    }),
};
