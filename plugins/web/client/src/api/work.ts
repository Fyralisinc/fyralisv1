import { request, requestFile } from "./client";
import type {
  GoalPursuitProjection,
  SavedWorkReply,
  WorkFrame,
} from "../model";

type WorkReplyHandoff = {
  work_id: string;
  pursuit_id: string | null;
  outcome: string;
  current_version: number;
  status: WorkFrame["status"];
  last_reply: SavedWorkReply;
};

export type Assignment = Pick<
  GoalPursuitProjection,
  | "pursuit_id"
  | "goal_id"
  | "goal_version"
  | "status"
  | "phase"
  | "version"
  | "wait_reason"
> & {
  assignment_id: string;
  title: string;
  instruction: string;
  current_goal: boolean;
  next_action?:
    | "external_reply"
    | "approval"
    | "apply_approved_change"
    | "resume_verification";
};

export type AssignmentObservation = {
  assessment_id: string;
  finding: string;
  evidence_ids: string[];
  verification_evidence_ids?: string[];
};

export type AssignmentDetail = {
  can_resume_verification?: boolean;
  can_resume?: boolean;
  correction_question?: string;
  saved_change_awaiting_check?: boolean;
  assignment: Assignment;
  earlier_runs: {
    pursuit_id: string;
    number: number;
    status: Assignment["status"];
  }[];
  jobs: WorkFrame[];
  active_work_id: string | null;
  handoff_step?: string;
  decision_id: string | null;
  baseline: AssignmentObservation | null;
  observation: AssignmentObservation | null;
  history_limited: boolean;
  completion_approval?: { decision_id: string; version: number } | null;
  blocker?: { reason: string; resolution: string };
  criteria?: {
    key: string;
    statement: string;
    assessment:
      "unreviewed" | "satisfied" | "unsatisfied" | "blocked" | "unknown";
  }[];
};

export type ArtifactRef = {
  resource_id: string;
  artifact_id: string;
  logical_revision: number;
  sha256: string;
  media_type: string;
  byte_count: number;
  evidence_id?: string | null;
  payload_digest?: string | null;
};
export type ArtifactIndex = {
  resource_id: string;
  artifacts: ArtifactRef[];
  next_offset: number | null;
  complete: boolean;
};
export type SavedWorkContext = {
  actor_object_id: string;
  provider_object_id: string | null;
  workspace_ids: string[];
  artifact_index_workspace_ids?: string[];
  workflow_authoring_available?: boolean;
  improvement_available?: boolean;
};
export type WorkContext = SavedWorkContext & { provider_object_id: string };

function isSavedWorkContext(value: unknown): value is SavedWorkContext {
  if (!value || typeof value !== "object") return false;
  const context = value as Record<string, unknown>;
  return (
    typeof context.actor_object_id === "string" &&
    context.actor_object_id.length > 0 &&
    (context.provider_object_id === null ||
      (typeof context.provider_object_id === "string" &&
        context.provider_object_id.length > 0)) &&
    Array.isArray(context.workspace_ids) &&
    context.workspace_ids.every(
      (id: unknown) => typeof id === "string" && id.length > 0,
    ) &&
    (context.artifact_index_workspace_ids === undefined ||
      (Array.isArray(context.artifact_index_workspace_ids) &&
        context.artifact_index_workspace_ids.every(
          (id: unknown) => typeof id === "string" && id.length > 0,
        ))) &&
    (context.workflow_authoring_available === undefined ||
      typeof context.workflow_authoring_available === "boolean") &&
    (context.improvement_available === undefined ||
      typeof context.improvement_available === "boolean")
  );
}
export type ToolChoice = {
  tool: { tool_id: string; version: number };
  description: string;
  effect: "read" | "write";
  input_schema_json: string;
  output_schema_json: string;
  resource_ids?: string[];
};
export type ToolInvocation = {
  command_id: string;
  tool: { tool_id: string; version: number };
  arguments_json: string;
};
export type NativeToolResult = WorkFrame["results"][number];
export type TeachingCapture = {
  command_id: string;
  provider_object_id: string;
  demonstrator_object_id: string;
  scope: string;
  narration: string;
  artifacts: ArtifactRef[];
  steps: {
    key: string;
    action: string;
    artifact_indexes: number[];
    rationale: string;
    meaning:
      | "observed_practice"
      | "preference"
      | "workaround"
      | "inference"
      | "reported_policy";
    omissions: string[];
  }[];
  action_command_ids: string[];
  corrects_evidence_id?: string | null;
  correction?: string | null;
};
export type Improvement = {
  evaluation_id: string;
  status:
    | "proposal"
    | "adopted_unmeasured"
    | "observed_on_cases"
    | "no_observed_improvement"
    | "unknown";
  reason: string;
  metrics_json: string;
  sources: {
    evidence_id: string;
    payload_digest: string;
    source_instance_id: string;
    source_item_key: string;
    revision_key: string;
    author_locator: string | null;
    recorded_at: string;
    access: { tenant_id: string; required_compartments: string[] };
  }[];
  limit: string;
};

const post = <T>(path: string, body: unknown) =>
  request<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

const workContextError =
  "Work context is incomplete. Check the host configuration, then retry.";

async function savedWorkContext(): Promise<SavedWorkContext> {
  const context = await request<unknown>("/work/context");
  if (!isSavedWorkContext(context)) throw new Error(workContextError);
  return context;
}

export const workApi = {
  latestReply: () =>
    request<{ handoff: WorkReplyHandoff | null }>("/work/replies/latest"),
  savedContext: savedWorkContext,
  context: async (): Promise<WorkContext> => {
    const context = await savedWorkContext();
    if (context.provider_object_id === null) throw new Error(workContextError);
    return { ...context, provider_object_id: context.provider_object_id };
  },
  assignments: (goalId?: string, cursor?: string) => {
    const query = new URLSearchParams();
    if (goalId) query.set("goal_id", goalId);
    if (cursor) query.set("cursor", cursor);
    return request<{ items: Assignment[]; next_cursor: string | null }>(
      `/work/assignments?${query}`,
    );
  },
  assignment: (id: string) =>
    request<AssignmentDetail>(`/work/assignments/${encodeURIComponent(id)}`),
  controlAssignment: (
    assignment: Assignment,
    command: {
      command_id: string;
      expected_version: number;
      kind: "pause" | "resume" | "resume_verification" | "correct" | "replan";
      clarification?: string;
    },
  ) =>
    post<{ goal_pursuit: GoalPursuitProjection }>(
      `/goals/${encodeURIComponent(assignment.goal_id)}/pursuits/${encodeURIComponent(assignment.pursuit_id)}/commands`,
      command,
    ),
  list: (status = "", cursor?: string, goalId?: string) => {
    const query = new URLSearchParams();
    if (status) query.set("status", status);
    if (cursor) query.set("cursor", cursor);
    if (goalId) query.set("goal_id", goalId);
    return request<{ items: WorkFrame[]; next_cursor: string | null }>(
      `/work?${query}`,
    );
  },
  tools: () => request<{ tools: ToolChoice[] }>("/work/tools"),
  invoke: (invocation: ToolInvocation, reconcile = false) =>
    post<{ result: NativeToolResult }>("/work/tools/invoke", {
      ...invocation,
      ...(reconcile ? { reconcile: true } : {}),
    }),
  upload: (body: {
    command_id: string;
    resource_id: string;
    artifact_id: string;
    media_type: string;
    data_base64: string;
    expected_revision?: number | null;
  }) => post<{ artifact: ArtifactRef }>("/artifacts", body),
  index: (resourceId: string, offset = 0) => {
    const query = new URLSearchParams({
      resource_id: resourceId,
      offset: String(offset),
      limit: "100",
    });
    return request<{ index: ArtifactIndex }>(`/artifacts?${query}`);
  },
  head: (resourceId: string, artifactId: string) =>
    request<{ preview: { ref: ArtifactRef } }>(
      `/artifacts/${encodeURIComponent(resourceId)}/${encodeURIComponent(artifactId)}`,
    ),
  preview: (ref: ArtifactRef, offset = 0) =>
    request<{
      preview: {
        text: string;
        offset: number;
        next_offset: number | null;
        preview_complete: boolean;
        processing_complete: boolean;
      };
    }>(`${artifactPath(ref)}&offset=${offset}`),
  download: (file: ArtifactRef, signal: AbortSignal) =>
    requestFile(`${artifactPath(file)}&download=1`, signal),
  capture: (body: TeachingCapture) =>
    post<{ evidence_id: string; status: string }>(
      "/demonstrations/capture",
      body,
    ),
  improvement: async (id: string) =>
    (
      await request<{ improvement: Improvement }>(
        `/work/improvements/${encodeURIComponent(id)}`,
      )
    ).improvement,
};

const artifactPath = (ref: ArtifactRef) =>
  `/artifacts/${encodeURIComponent(ref.resource_id)}/${encodeURIComponent(ref.artifact_id)}?revision=${ref.logical_revision}`;
export async function fileBase64(file: File): Promise<string> {
  if (file.size > 16 * 1024 * 1024)
    throw new Error("Choose a file of at most 16 MiB.");
  const bytes = new Uint8Array(await file.arrayBuffer());
  let text = "";
  for (let offset = 0; offset < bytes.length; offset += 32768)
    text += String.fromCharCode(...bytes.subarray(offset, offset + 32768));
  return btoa(text);
}
