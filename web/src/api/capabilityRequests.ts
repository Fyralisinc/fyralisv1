import { ApiError, request } from "./client";
import type { WorkFrame } from "../model";
import type { PreparationFeedback } from "../app/PreparationFields";
export type Ref = { capability_id: string; version: number };
export type Terms = {
  capability: Ref;
  provider_object_id: string;
  outcome: string;
  quantity: string;
  unit: string;
  destination: string;
  specification: string;
  deliver_by: string | null;
  acceptance_criteria: string[];
};
export type Review = {
  learning_run_id: string;
  assessment: {
    capability: Ref;
    status: string;
    summary: string;
    missing_conditions: string[];
  };
  human_question?: {
    question: string;
    recipient_object_id: string;
    routing_reason: string;
  } | null;
};
export type OperationRequest = {
  request_id: string;
  version: number;
  status: string;
  terms: Terms;
  requester_object_id: string;
  created_at: string;
  assessment?: Review | null;
  feedback?: Review | null;
  commitment?: {
    promised_by: string;
    actor_object_id: string;
    reservation_reference: string;
  } | null;
  report?: {
    quantity: string;
    unit: string;
    note: string;
    observed_at: string;
    completed: boolean;
    evidence_id: string;
    actor_object_id: string;
  } | null;
  acceptance?: { actor_object_id: string; note: string } | null;
  evidence_ids: string[];
  last_reason?: string | null;
};
export type OperatorContext = {
  roles: string[];
  actor_object_id: string;
  actor_name?: string;
  resources: { object_id: string; name: string }[];
};
export type OperationDetail = OperatorContext & {
  request: OperationRequest;
  names: Record<string, string>;
  sources: { evidence_id: string; label: string }[];
  work_available: boolean;
  work: (WorkFrame & { inputs: { kind: string; reference: string }[] })[];
};
export type CapabilityChoice = {
  record: {
    capability_id: string;
    version: number;
    status: string;
    definition: {
      name: string;
      outcome: string;
      conditions: string[];
      unknowns: string[];
    };
  };
  needs_review: boolean;
};
export type PendingOperation = { path: string; body: Record<string, unknown> };
const key = (actor: string) => `fyralis.operation.${actor}`;
export const pendingOperation = (actor: string): PendingOperation | null => {
  try {
    return JSON.parse(sessionStorage.getItem(key(actor)) ?? "null");
  } catch {
    return null;
  }
};
// Persist the exact command before contact. Retry uses its original ID, payload and version.
export async function sendOperation(
  actor: string,
  operation: PendingOperation,
  retry = false,
) {
  if (!retry && pendingOperation(actor))
    throw new Error(
      "Resolve the saved pending command before submitting another.",
    );
  sessionStorage.setItem(key(actor), JSON.stringify(operation));
  try {
    const result = await request<{
      request: OperationRequest;
      replayed: boolean;
      preparation?: PreparationFeedback;
      work?: WorkFrame;
    }>(operation.path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(operation.body),
    });
    sessionStorage.removeItem(key(actor));
    return result;
  } catch (error) {
    if (
      error instanceof ApiError &&
      [400, 401, 403, 404, 409, 422].includes(error.status)
    )
      sessionStorage.removeItem(key(actor));
    throw error;
  }
}
export const operationApi = {
  list: (provider: string) =>
    request<OperatorContext & { items: OperationRequest[] }>(
      `/capability-requests?provider_object_id=${encodeURIComponent(provider)}`,
    ),
  catalog: (provider: string) =>
    request<{ items: CapabilityChoice[] }>(
      `/capabilities?provider_object_id=${encodeURIComponent(provider)}`,
    ),
  detail: (id: string) =>
    request<OperationDetail>(`/capability-requests/${encodeURIComponent(id)}`),
  history: (id: string) =>
    request<{ items: OperationRequest[] }>(
      `/capability-requests/${encodeURIComponent(id)}/history`,
    ),
  source: (id: string, eid: string) =>
    request<{ content: string; source_locator: string; recorded_at: string }>(
      `/capability-requests/${encodeURIComponent(id)}/evidence?evidence_id=${encodeURIComponent(eid)}`,
    ),
  workSource: (id: string, work: string, eid: string) =>
    request<{ content: string; source_locator: string; recorded_at: string }>(
      `/capability-requests/${encodeURIComponent(id)}/work-evidence?work_id=${encodeURIComponent(work)}&evidence_id=${encodeURIComponent(eid)}`,
    ),
};
