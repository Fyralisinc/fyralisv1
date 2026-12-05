import type {
  AskResponse,
  GoalPursuitProjection,
  WorkFrame,
  SavedWorkReply,
  AssessmentCoverage,
  CompanyProjection,
  DecisionVersion,
  DelegationVersion,
  EvidenceSource,
  GoalFocus,
  GoalIndex,
  GoalBriefRefreshResult,
  GoalNextRun,
  OutcomePage,
  ObservationPage,
  ProductSession,
  ScenarioComparison,
  StateContext,
  PersonalGoals,
  ScenarioVersion,
  WaitingItem,
} from "../model";
import { decodeSession, sessionIdentity } from "./session";
import type { DraftRecovery } from "../app/goalReplies";

export const assignmentDraftThreadPrefix = "assignment-draft:";

export interface PrivateGoalWriting {
  key: string;
  goal_id: string;
  revision: number;
  value: unknown;
  recovery: DraftRecovery | null;
}
import type { ReadingContext } from "../app/readingContext";
export interface WorkspaceAskScope {
  subscription_id: string;
  snapshot_id: string;
  case_id?: string;
}
export interface AskThreadSummary {
  thread_id: string;
  goal_id: string | null;
  title: string;
  updated_at: string;
  has_draft?: boolean;
  workspace_scope?: WorkspaceAskScope;
}
export interface AskThreadView extends AskThreadSummary {
  origin_request_id?: string | null;
  latest_request_id?: string;
  latest_request_status?: AskResponse["status"];
  draft_context?: ReadingContext | null;
  workspace_scope_expired?: boolean;
  workspace_label?: string;
  earlier_cursor?: string | null;
  draft: string;
  draft_revision: number;
  messages: AskResponse[];
}
export { sessionIdentity } from "./session";

let csrfToken: string | undefined;
let sessionActor: string | null = null;
let sessionKnown = false;
let sessionEpoch = 0;
let sessionContext: string | undefined;
let sessionOwner: string | undefined;
let contextRequired = false;
let sessionSuspended = false;
const streams = new Set<AbortController>();
export const currentSessionVersion = () => sessionEpoch;

function suspendSession() {
  if (sessionSuspended) return;
  sessionSuspended = true;
  sessionEpoch += 1;
  for (const stream of streams) stream.abort();
  window.dispatchEvent(new Event("fyralis:session-expired"));
}

function notifyOtherTabs() {
  if (typeof BroadcastChannel === "undefined") return;
  const channel = new BroadcastChannel("fyralis-session");
  channel.postMessage("changed");
  channel.close();
}

export function watchSessionChanges(listener: () => void) {
  window.addEventListener("fyralis:session-expired", listener);
  const channel =
    typeof BroadcastChannel === "undefined"
      ? null
      : new BroadcastChannel("fyralis-session");
  if (channel) channel.onmessage = () => suspendSession();
  return () => {
    window.removeEventListener("fyralis:session-expired", listener);
    channel?.close();
  };
}

function bindSession(session: ProductSession, newLogin = false) {
  const actor = session.actor_object_id ?? null;
  const owner = sessionIdentity(session);
  const changedOwner = sessionKnown && owner !== sessionOwner;
  if (
    newLogin ||
    (sessionKnown &&
      (owner !== sessionOwner || session.session_context !== sessionContext))
  ) {
    sessionEpoch += 1;
    if (changedOwner) clearAskRecovery();
    for (const stream of streams) stream.abort();
  }
  sessionKnown = true;
  sessionActor = actor;
  sessionOwner = owner;
  sessionContext = session.session_context;
  contextRequired = session.context_required === true;
  sessionSuspended = false;
  csrfToken = session.csrf_token;
}

function checkedSession(value: unknown) {
  const view = decodeSession(value);
  if (!view) throw new ApiError(502, "invalid_session");
  const build = import.meta.env.VITE_FYRALIS_RELEASE_ID;
  if (build && view.release_id !== build)
    throw new ApiError(503, "release_mismatch");
  return view;
}

export function activateBrowserSession(session: ProductSession) {
  bindSession(session, true);
}

export async function cancelBrowserLogin(session: ProductSession) {
  const response = await fetch("/api/session", {
    method: "DELETE",
    credentials: "same-origin",
    headers: {
      "X-Fyralis-CSRF": session.csrf_token,
      "X-Fyralis-Session-Context": session.session_context ?? "",
    },
  });
  if (!response.ok) throw new ApiError(response.status, "logout_failed");
  notifyOtherTabs();
}

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    detail?: string,
  ) {
    super(detail ?? code);
  }
}

export async function requestBlob(
  path: string,
  signal?: AbortSignal,
): Promise<Blob> {
  const epoch = sessionEpoch;
  if (sessionSuspended) throw new ApiError(401, "session_changed");
  const headers = new Headers();
  if (sessionContext) headers.set("X-Fyralis-Session-Context", sessionContext);
  const response = await fetch(`/api${path}`, {
    credentials: "same-origin",
    cache: "no-store",
    headers,
    signal,
  });
  if (epoch !== sessionEpoch || sessionSuspended)
    throw new ApiError(401, "session_changed");
  if (!response.ok) throw new ApiError(response.status, "original_unavailable");
  if (
    contextRequired &&
    response.headers.get("X-Fyralis-Session-Context") !== sessionContext
  )
    throw new ApiError(401, "session_changed");
  const blob = await response.blob();
  if (epoch !== sessionEpoch || sessionSuspended)
    throw new ApiError(401, "session_changed");
  return blob;
}

export async function request<T>(
  path: string,
  init?: RequestInit,
  retryCsrf = true,
): Promise<T> {
  const method = (init?.method ?? "GET").toUpperCase();
  const requestEpoch = sessionEpoch;
  const requestActor = sessionActor;
  const headers = new Headers(init?.headers);
  if (path !== "/session" && sessionSuspended)
    throw new ApiError(401, "session_changed");
  if ((path !== "/session" || method === "DELETE") && sessionContext)
    headers.set("X-Fyralis-Session-Context", sessionContext);
  headers.set("Accept", "application/json");
  if (method !== "GET" && method !== "HEAD" && csrfToken)
    headers.set("X-Fyralis-CSRF", csrfToken);
  const response = await fetch(`/api${path}`, {
    ...init,
    credentials: "same-origin",
    headers,
  });
  const body = await response
    .json()
    .catch(() => ({ error: "invalid_response" }));
  if (path !== "/session") {
    if (requestEpoch !== sessionEpoch)
      throw new ApiError(401, "session_changed");
    const bound = response.headers.get("X-Fyralis-Session-Context");
    if (
      (response.ok && contextRequired && bound !== sessionContext) ||
      (response.status === 401 && sessionKnown)
    ) {
      suspendSession();
      throw new ApiError(
        401,
        body.error === "authentication_required"
          ? body.error
          : "session_changed",
      );
    }
  }
  if (
    !response.ok &&
    response.status === 403 &&
    body.error === "csrf_required" &&
    retryCsrf &&
    method !== "GET" &&
    method !== "HEAD" &&
    path !== "/session"
  ) {
    if (requestEpoch !== sessionEpoch || requestActor !== sessionActor)
      throw new ApiError(401, "session_changed");
    // Another tab can refresh the shared cookie before this tab's CSRF value.
    // The session boundary rejected this request before executing its command.
    const current = checkedSession(
      await request<unknown>("/session", undefined, false),
    );
    const changed =
      sessionKnown &&
      (sessionIdentity(current) !== sessionOwner ||
        current.session_context !== sessionContext);
    if (changed) {
      suspendSession();
      throw new ApiError(401, "session_changed");
    }
    bindSession(current);
    if (
      changed ||
      requestEpoch !== sessionEpoch ||
      requestActor !== sessionActor
    )
      throw new ApiError(401, "session_changed");
    return request<T>(path, init, false);
  }
  // Native correction contracts allow public guidance in `detail`.
  const workflowCorrection =
    response.status === 422 &&
    /^\/workflows\/authoring\/[^/]+\/commands$/.test(path) &&
    body.error === "workflow_needs_correction";
  const invoiceCorrection =
    response.status === 422 &&
    path === "/invoices/import" &&
    body.error === "invoice_needs_correction";
  const analyticsCorrection =
    response.status === 422 &&
    /^\/analytics\/(procurement|inventory|receivables|sales)(\/import)?(?:\?|$)/.test(
      path,
    ) &&
    body.error === "analytics_needs_correction";
  const caseCorrection =
    response.status === 422 &&
    path.startsWith("/work/staff-cases/") &&
    body.error === "case_subscription_needs_correction";
  const followUpCorrection =
    path === "/workspace/follow-ups/record" &&
    ((response.status === 422 && body.error === "invalid_follow_up") ||
      (response.status === 409 && body.error === "follow_up_conflict"));
  const correctionMessage =
    workflowCorrection ||
    invoiceCorrection ||
    analyticsCorrection ||
    caseCorrection ||
    followUpCorrection
      ? typeof body.detail === "string" &&
        body.detail.trim().length > 0 &&
        body.detail.length <= 2000 &&
        !/[\r\n]|input_value=|input_type=|validation error for|traceback/i.test(
          body.detail,
        )
        ? body.detail.trim()
        : followUpCorrection
          ? "Check the owner and due date, then try again."
          : caseCorrection
            ? "Check the selected source, matching fields and follow-up time, then try again."
            : invoiceCorrection
              ? "Review the ERP export and its Finance control total."
              : "Review the named inputs and current example revisions before trying again."
      : undefined;
  if (!response.ok)
    throw new ApiError(
      response.status,
      body.error ?? "request_failed",
      body.message ??
        correctionMessage ??
        body.issues
          ?.map(
            (issue: { path: string[]; message: string }) =>
              `${issue.path.join(".")}: ${issue.message}`,
          )
          .join("; "),
    );
  return body as T;
}

const pendingAskKey = "fyralis.pendingAskRequest";
const pendingKey = (scope?: string) =>
  scope ? `${pendingAskKey}:${scope}` : pendingAskKey;
export const pendingAskRequest = (scope?: string) =>
  sessionStorage.getItem(pendingKey(scope));

// This bookmark contains only a native receipt ID. The server reauthorizes the
// saved answer and its current work on every read; no company text is persisted.
export const savedAskRequest = () =>
  new URLSearchParams(window.location.search).get("ask");

export function clearSavedAskRequest(id?: string) {
  if (id && savedAskRequest() !== id) return;
  const url = new URL(window.location.href);
  url.searchParams.delete("ask");
  window.history.replaceState(window.history.state, "", url);
}

function saveAskRequest(id: string) {
  const url = new URL(window.location.href);
  url.searchParams.set("ask", id);
  window.history.replaceState(window.history.state, "", url);
}

function clearAskRecovery() {
  clearSavedAskRequest();
  Object.keys(sessionStorage)
    .filter(
      (key) => key === pendingAskKey || key.startsWith(`${pendingAskKey}:`),
    )
    .forEach((key) => sessionStorage.removeItem(key));
}

async function finishAsk(
  initial: Promise<AskResponse>,
  requestId: string,
  scope?: string,
  bookmarkReply = true,
): Promise<AskResponse> {
  const key = pendingKey(scope);
  const epoch = sessionEpoch;
  const actor = sessionActor;
  const currentSession = () => epoch === sessionEpoch && actor === sessionActor;
  const checkSession = () => {
    if (!currentSession()) throw new ApiError(401, "session_changed");
  };
  let pendingId = requestId;
  const ownsPending = () => sessionStorage.getItem(key) === pendingId;
  const rememberReply = ownsPending();
  try {
    let answer = await initial;
    checkSession();
    if (answer.status === "pending" || answer.status === "running") {
      if (ownsPending()) {
        pendingId = answer.conversation_id;
        sessionStorage.setItem(key, pendingId);
      }
      answer = await waitForAsk(answer.conversation_id);
      checkSession();
    }
    const saveReply = rememberReply && ownsPending();
    if (ownsPending()) sessionStorage.removeItem(key);
    if (answer.status === "failed")
      throw answer.error === "workspace_scope_expired"
        ? new ApiError(409, answer.error)
        : new ApiError(422, "answer_unavailable");
    if (answer.status === "cancelled") throw new ApiError(409, "ask_cancelled");
    if (saveReply && bookmarkReply) saveAskRequest(answer.conversation_id);
    return answer;
  } catch (error) {
    if (currentSession() && error instanceof ApiError) {
      if (
        [400, 401, 403, 404, 409, 422].includes(error.status) &&
        ownsPending()
      )
        sessionStorage.removeItem(key);
      if (error.status === 401) clearSavedAskRequest(requestId);
    }
    throw error;
  }
}

async function waitForAsk(id: string): Promise<AskResponse> {
  const controller = new AbortController();
  streams.add(controller);
  const epoch = sessionEpoch;
  try {
    const response = await boundStream(
      `/ask/${encodeURIComponent(id)}/events`,
      AbortSignal.any([controller.signal, AbortSignal.timeout(1_200_000)]),
    );
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw new ApiError(response.status, body.error ?? "request_failed");
    }
    if (!response.body) throw new ApiError(502, "answer_stream_unavailable");
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    try {
      while (true) {
        const { value, done } = await reader.read();
        if (epoch !== sessionEpoch) throw new ApiError(401, "session_changed");
        if (done) throw new ApiError(502, "answer_stream_interrupted");
        buffer += decoder.decode(value, { stream: true });
        let end: number;
        while ((end = buffer.indexOf("\n\n")) !== -1) {
          const event = buffer.slice(0, end);
          buffer = buffer.slice(end + 2);
          const data = event
            .split("\n")
            .filter((line) => line.startsWith("data: "))
            .map((line) => line.slice(6))
            .join("\n");
          if (data) return JSON.parse(data) as AskResponse;
        }
      }
    } finally {
      await reader.cancel();
    }
  } finally {
    streams.delete(controller);
  }
}

async function boundResponse(
  path: string,
  accept: string,
  signal?: AbortSignal,
) {
  if (sessionSuspended) throw new ApiError(401, "session_changed");
  const epoch = sessionEpoch;
  const headers = new Headers({ Accept: accept });
  if (sessionContext) headers.set("X-Fyralis-Session-Context", sessionContext);
  const response = await fetch(`/api${path}`, {
    credentials: "same-origin",
    headers,
    signal,
  });
  if (epoch !== sessionEpoch) throw new ApiError(401, "session_changed");
  if (
    response.status === 401 ||
    (response.ok &&
      contextRequired &&
      response.headers.get("X-Fyralis-Session-Context") !== sessionContext)
  ) {
    suspendSession();
    throw new ApiError(401, "session_changed");
  }
  return response;
}

const boundStream = (path: string, signal: AbortSignal) =>
  boundResponse(path, "text/event-stream", signal);

export async function requestFile(path: string, signal: AbortSignal) {
  const epoch = sessionEpoch;
  const response = await boundResponse(
    path,
    "application/octet-stream",
    signal,
  );
  if (!response.ok) throw new ApiError(response.status, "file_unavailable");
  const file = await response.blob();
  if (sessionEpoch !== epoch) throw new ApiError(401, "session_changed");
  return file;
}

export function subscribeProductEvents(onSequence: (sequence: string) => void) {
  let stop = () => {};
  const connect = () => {
    stop();
    stop = subscribeCurrentProductEvents(onSequence);
  };
  connect();
  window.addEventListener("fyralis:session-restored", connect);
  return () => {
    window.removeEventListener("fyralis:session-restored", connect);
    stop();
  };
}

function subscribeCurrentProductEvents(onSequence: (sequence: string) => void) {
  const controller = new AbortController();
  streams.add(controller);
  const epoch = sessionEpoch;
  let timer: ReturnType<typeof setTimeout> | undefined;
  async function poll() {
    if (controller.signal.aborted || epoch !== sessionEpoch) return;
    try {
      const response = await boundStream("/events", controller.signal);
      if (!response.ok)
        throw new ApiError(response.status, "events_unavailable");
      const content = await response.text();
      if (!controller.signal.aborted && epoch === sessionEpoch) {
        for (const frame of content.split("\n\n")) {
          if (!frame.includes("event: invalidate")) continue;
          const data = frame
            .split("\n")
            .filter((line) => line.startsWith("data: "))
            .map((line) => line.slice(6))
            .join("\n");
          const value = JSON.parse(data);
          if (value.publication_sequence !== undefined)
            onSequence(String(value.publication_sequence));
        }
      }
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) return;
    }
    if (!controller.signal.aborted && epoch === sessionEpoch)
      timer = setTimeout(() => void poll(), 15_000);
  }
  void poll();
  return () => {
    controller.abort();
    streams.delete(controller);
    clearTimeout(timer);
  };
}

async function company(
  options: {
    cursor?: string | null;
    q?: string;
    pinned?: boolean;
    signal?: AbortSignal;
  } = {},
): Promise<CompanyProjection> {
  const params = new URLSearchParams({ limit: "20" });
  if (options.cursor) params.set("cursor", options.cursor);
  if (options.q?.trim()) params.set("q", options.q.trim());
  if (options.pinned) params.set("pinned", "true");
  const page = await request<CompanyProjection>(`/company/cards?${params}`, {
    signal: options.signal,
  });
  if (options.cursor && page.goal_index.next_cursor === options.cursor)
    throw new ApiError(502, "invalid_pagination");
  return page;
}

export function mergeCompanyPages(
  pages: CompanyProjection[],
  cursor: string | null,
): CompanyProjection {
  const first = pages[0];
  const unique = <T>(items: T[], key: (item: T) => string) => [
    ...new Map(items.map((item) => [key(item), item])).values(),
  ];
  return {
    ...first,
    decision_updates: unique(
      pages.flatMap((page) => page.decision_updates ?? []),
      (item) => `${item.goal_id}:${item.decision_id}`,
    ),
    goal_index: {
      ...first.goal_index,
      goals: pages.flatMap((page) => page.goal_index.goals),
      next_cursor: cursor,
    },
    review_queue: {
      ...first.review_queue,
      items: pages.flatMap((page) => page.review_queue.items),
      next_cursor: cursor,
    },
    graph: {
      relations: unique(
        pages.flatMap((page) => page.graph.relations),
        (item) => item.relation_id,
      ),
      routes: unique(
        pages.flatMap((page) => page.graph.routes),
        (item) => item.route_id,
      ),
    },
    attention: unique(
      pages.flatMap((page) => page.attention),
      (item) => `${item.goal_id}:${item.reason}`,
    ),
    material_changes: unique(
      pages.flatMap((page) => page.material_changes),
      (item) => item.change_id,
    ),
    state_changes: unique(
      pages.flatMap((page) => page.state_changes ?? []),
      (item) => item.change_id,
    ).sort((a, b) => b.occurred_at.localeCompare(a.occurred_at)),
    goal_gaps: unique(
      pages.flatMap((page) => page.goal_gaps ?? []),
      (item) => item.goal_id,
    ),
    capabilities: unique(
      pages.flatMap((page) => page.capabilities),
      (item) => `${item.object_id}:${item.statement}`,
    ),
  };
}

export const api = {
  companyDirectory: async (q = "", pinned = false, signal?: AbortSignal) => {
    const params = new URLSearchParams({ limit: "20" });
    if (q.trim()) params.set("q", q.trim());
    if (pinned) params.set("pinned", "true");
    return request<GoalIndex>(`/goals?${params}`, { signal });
  },
  readWork: (id: string) =>
    request<{ work: WorkFrame; last_reply?: SavedWorkReply | null }>(
      `/work/${encodeURIComponent(id)}`,
    ),
  readGoalPursuit: (goalId: string, pursuitId: string) =>
    request<{ goal_pursuit: GoalPursuitProjection }>(
      `/goals/${encodeURIComponent(goalId)}/pursuits/${encodeURIComponent(pursuitId)}`,
    ),
  controlWork: (
    id: string,
    command: {
      command_id: string;
      expected_version: number;
      kind: "cancel" | "resume" | "reply" | "steer" | "reconcile";
      message: string;
      wait_key: string | null;
      decision?: { basis_digest: string; choice: "approve" | "revise" };
    },
  ) =>
    request<
      | {
          kind: "work";
          work: WorkFrame;
          acknowledgement?: {
            work_id: string;
            command_id: string;
            operation: string;
            committed_version: number;
            status: "committed";
          };
        }
      | {
          kind: "acknowledgement";
          work_id: string;
          command_id: string;
          operation: string;
          committed_version: number;
          status: "committed";
          details_available: false;
        }
    >(`/work/${encodeURIComponent(id)}/control`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(command),
    }),

  personalGoals: (signal?: AbortSignal) =>
    request<PersonalGoals>("/company/personal-goals", { signal }),
  assessmentCoverage: () =>
    request<AssessmentCoverage>("/company/assessment-coverage"),
  session: async () => {
    const session = checkedSession(await request<unknown>("/session"));
    if (
      sessionKnown &&
      contextRequired &&
      (sessionIdentity(session) !== sessionOwner ||
        session.session_context !== sessionContext)
    ) {
      suspendSession();
      throw new ApiError(401, "session_changed");
    }
    bindSession(session);
    return session;
  },
  login: async (operatorSecret: string, deferAcceptance = false) => {
    const session = checkedSession(
      await request<unknown>("/session", {
        method: "POST",
        headers: { Authorization: `Bearer ${operatorSecret}` },
      }),
    );
    if (!deferAcceptance) bindSession(session, true);
    notifyOtherTabs();
    return session;
  },
  logout: async () => {
    const owner = sessionOwner;
    const context = sessionContext;
    const known = sessionKnown;
    const logoutEpoch = ++sessionEpoch;
    for (const stream of streams) stream.abort();
    try {
      await request<{ authenticated: false }>("/session", { method: "DELETE" });
    } catch (error) {
      if (known && logoutEpoch === sessionEpoch) {
        try {
          const current = checkedSession(
            await request<unknown>("/session", undefined, false),
          );
          if (
            logoutEpoch !== sessionEpoch ||
            sessionIdentity(current) !== owner ||
            current.session_context !== context
          )
            throw new ApiError(401, "session_changed");
          bindSession(current);
          window.dispatchEvent(new Event("fyralis:session-restored"));
        } catch {
          if (logoutEpoch === sessionEpoch) suspendSession();
        }
      }
      throw error;
    }
    if (logoutEpoch !== sessionEpoch)
      throw new ApiError(401, "session_changed");
    // Fence reads begun during sign-out as well as those preceding it.
    sessionEpoch += 1;
    clearAskRecovery();
    csrfToken = undefined;
    sessionActor = null;
    sessionContext = undefined;
    sessionOwner = undefined;
    sessionKnown = false;
    sessionSuspended = false;
    contextRequired = false;
    notifyOtherTabs();
    Object.keys(sessionStorage)
      .filter((key) => key.startsWith("fyralis.operation."))
      .forEach((key) => sessionStorage.removeItem(key));
  },
  ask: async (
    question: string,
    goalId?: string,
    mode:
      "auto" | "quick_answer" | "visual_query" | "navigate" | "action" = "auto",
    options?: {
      thread_id?: string;
      parent_request_id?: string;
      message_text?: string;
      message_intent?: "start_work" | "add_workflow";
      invoice_context?: import("../model").InvoiceAskContext;
      invoice_workflow_basis?: {
        authoring_id: string;
        revision: number;
        review_digest: string | null;
      };
      analytics_context?: import("../model").AnalyticsAskContext;
      workspace_scope?: WorkspaceAskScope;
      message_context?: string;
      goal_version_id?: string;
      state_entry_version_id?: string;
      work_id?: string;
      understanding_context?: {
        owner_object_id: string;
        subject_object_id?: string;
        since?: string;
      };
      visual_type?: "model_diff" | "goal_attention";
      action?:
        | { type: "set_goal_pin"; pinned: boolean }
        | { type: "refresh_goal_next" };
    },
    pendingScope?: string,
    onAccepted?: () => void,
    bookmarkReply = true,
  ) => {
    const requestId = crypto.randomUUID();
    sessionStorage.setItem(
      pendingKey(pendingScope),
      "product-ask:" + requestId,
    );
    return finishAsk(
      request<AskResponse>("/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question,
          goal_id: goalId,
          mode,
          request_id: requestId,
          ...options,
        }),
      }).then((answer) => {
        if (
          answer.status === "pending" ||
          answer.status === "running" ||
          answer.status === "completed"
        )
          onAccepted?.();
        return answer;
      }),
      "product-ask:" + requestId,
      pendingScope,
      bookmarkReply && !options?.thread_id,
    );
  },
  retryAskReport: (id: string, goalVersionId?: string) =>
    request<AskResponse>(`/ask/${encodeURIComponent(id)}/report`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ goal_version_id: goalVersionId }),
    }),
  resumeAsk: async (id: string, pendingScope?: string, bookmarkReply = true) =>
    finishAsk(
      request<AskResponse>(`/ask/${encodeURIComponent(id)}`),
      id,
      pendingScope,
      bookmarkReply && !pendingScope?.startsWith("thread:"),
    ),
  goalConversationHistory: (
    goalId: string,
    goalVersionId: string,
    cursor?: string | null,
  ) => {
    const query = new URLSearchParams({
      goal_id: goalId,
      goal_version_id: goalVersionId,
    });
    if (cursor) query.set("cursor", cursor);
    return request<{ request_ids: string[]; next_cursor: string | null }>(
      `/ask/history?${query}`,
    );
  },
  askThreads: (goalId?: string, cursor?: string, olderCursor?: string) => {
    const query = new URLSearchParams();
    if (goalId) query.set("goal_id", goalId);
    if (cursor) query.set("cursor", cursor);
    if (olderCursor) query.set("older_cursor", olderCursor);
    return request<{
      threads: AskThreadSummary[];
      next_cursor: string | null;
      older_next_cursor?: string | null;
      older_answers?: {
        request_id: string;
        title: string;
        updated_at: string;
      }[];
    }>(`/ask/threads?${query}`).then((listing) => ({
      ...listing,
      threads: listing.threads.filter(
        ({ thread_id }) => !thread_id.startsWith(assignmentDraftThreadPrefix),
      ),
    }));
  },
  readAskReply: (id: string) =>
    request<AskResponse>(`/ask/${encodeURIComponent(id)}`),
  askThread: (id: string, before?: string) =>
    request<AskThreadView>(
      `/ask/threads/${encodeURIComponent(id)}${before ? "?before=" + encodeURIComponent(before) : ""}`,
    ),
  askDraft: (id: string) =>
    request<AskThreadView>(`/ask/threads/${encodeURIComponent(id)}?draft=1`),
  refreshAskWorkspace: (id: string) =>
    request<WorkspaceAskScope>(`/ask/threads/${encodeURIComponent(id)}/scope`),
  saveAskDraft: (
    threadId: string,
    goalId: string | undefined,
    draft: string,
    revision: number,
    context?: ReadingContext,
    originRequestId?: string,
    workspaceScope?: WorkspaceAskScope,
  ) =>
    request<{ draft_revision: number }>("/ask/threads/draft", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        thread_id: threadId,
        goal_id: goalId,
        draft,
        revision,
        context: context ?? null,
        origin_request_id: originRequestId,
        workspace_scope: workspaceScope,
      }),
    }),
  privateGoalWriting: () =>
    request<{ drafts: PrivateGoalWriting[] }>("/ask/follow-up-drafts"),
  savePrivateGoalWriting: (writing: PrivateGoalWriting) =>
    request<{ revision: number }>("/ask/follow-up-drafts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(writing),
    }),
  cancelAsk: async (pendingScope?: string, requestId?: string) => {
    const id = requestId ?? pendingAskRequest(pendingScope);
    if (id)
      return request<AskResponse>(`/ask/${encodeURIComponent(id)}/cancel`, {
        method: "POST",
      });
  },
  company,
  feedback: (body: {
    command_id: string;
    text: string;
    kind: "update" | "correction" | "suggestion";
    goal_id?: string;
    goal_version_id?: string;
    context?: string;
  }) =>
    request<{
      evidence_id: string;
      replayed: boolean;
      status: "saved_for_processing";
    }>("/ask/feedback", jsonCommand(body)),
  evidence: (id: string) =>
    request<EvidenceSource>(`/evidence/${encodeURIComponent(id)}`),
  markNotificationRead: (id: string) =>
    request(`/notifications/${encodeURIComponent(id)}/read`, {
      method: "POST",
    }),
  setGoalPinned: (goalId: string, pinned: boolean) =>
    request<{ goal_id: string; pinned: boolean }>(
      `/goals/${encodeURIComponent(goalId)}/home-preference`,
      {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ goal_id: goalId, pinned }),
      },
    ),
  focus: (goalId: string) =>
    request<GoalFocus>(
      `/goals/${encodeURIComponent(goalId)}/focus?context=brief`,
      { signal: AbortSignal.timeout(45_000) },
    ),
  refreshBrief: (goalId: string, goalVersionId: string, commandId: string) =>
    request<GoalBriefRefreshResult>(
      `/goals/${encodeURIComponent(goalId)}/brief/refresh`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          command_id: commandId,
          expected_goal_version_id: goalVersionId,
        }),
      },
    ),
  resolveNext: (
    goalId: string,
    goalVersionId: string,
    gapAssessmentId: string,
    commandId: string = crypto.randomUUID(),
  ) =>
    request<GoalNextRun>(`/goals/${encodeURIComponent(goalId)}/next/resolve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        command_id: commandId,
        expected_goal_version_id: goalVersionId,
        expected_gap_assessment_id: gapAssessmentId,
      }),
    }),
  acceptNext: (next: GoalNextRun) => {
    if (!next.proposal_digest) throw new ApiError(409, "next_not_acceptable");
    return request<GoalNextRun>(
      `/goals/${encodeURIComponent(next.goal_id)}/next/runs/${encodeURIComponent(next.run_id)}/accept`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          command_id: crypto.randomUUID(),
          expected_goal_version_id: next.goal_version_id,
          expected_gap_assessment_id: next.gap_assessment_id,
          proposal_digest: next.proposal_digest,
        }),
      },
    );
  },
  waiting: async () =>
    (await request<{ items: WaitingItem[] }>("/waiting-on-you")).items,
  decision: (decisionId: string) =>
    request<DecisionVersion>(`/decisions/${encodeURIComponent(decisionId)}`),
  commitDecision: (decision: DecisionVersion, optionId: string) =>
    request<DecisionVersion>(
      `/decisions/${encodeURIComponent(decision.decision_id)}/commit`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          command_id: crypto.randomUUID(),
          expected_version: decision.version,
          chosen_option_id: optionId,
        }),
      },
    ),
  scenarios: () => request<ScenarioVersion[]>("/scenarios"),
  transitionScenario: (
    scenario: ScenarioVersion,
    action: "accept" | "reject",
  ) =>
    request<ScenarioVersion>(
      `/scenarios/${encodeURIComponent(scenario.scenario_id)}/${action}`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          command_id: crypto.randomUUID(),
          expected_version: scenario.version,
        }),
      },
    ),
  delegations: async () =>
    (await request<{ items: DelegationVersion[] }>("/delegations")).items,
  transitionDelegation: (
    delegation: DelegationVersion,
    action: "accept" | "revoke",
  ) =>
    request<DelegationVersion>(
      `/delegations/${encodeURIComponent(delegation.delegation_id)}/${action}`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          command_id: crypto.randomUUID(),
          expected_version: delegation.version,
        }),
      },
    ),
  outcomes: (goalId: string, cursor?: string | null) =>
    request<OutcomePage>(
      `/goals/${encodeURIComponent(goalId)}/expectations?limit=20${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ""}`,
    ),
  observations: (
    goalId: string,
    expectationId: string,
    cursor?: string | null,
  ) =>
    request<ObservationPage>(
      `/goals/${encodeURIComponent(goalId)}/expectations/${encodeURIComponent(expectationId)}/observations?limit=20${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ""}`,
    ),
  context: (goalId?: string, cursor?: string | null, signal?: AbortSignal) =>
    request<StateContext>(
      `${goalId ? `/goals/${encodeURIComponent(goalId)}` : "/company"}/context?limit=20${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ""}`,
      {
        signal: signal
          ? AbortSignal.any([signal, AbortSignal.timeout(45_000)])
          : AbortSignal.timeout(45_000),
      },
    ),
  scenarioComparison: (id: string) =>
    request<ScenarioComparison>(
      `/scenarios/${encodeURIComponent(id)}/comparison`,
    ),
  clarify: (
    goalId: string,
    body: {
      command_id: string;
      assessment_id: string;
      goal_version_id: string;
      question_id: string;
      response_text: string;
      request_key?: string;
    },
  ) =>
    request<{ evidence_id: string }>(
      `/goals/${encodeURIComponent(goalId)}/gap/clarifications`,
      jsonCommand(body),
    ),
  observe: (
    goalId: string,
    expectationId: string,
    body: {
      command_id: string;
      expected_assessment_id: string | null;
      text: string;
      corrects_evidence_id?: string | null;
    },
  ) =>
    request<{ evidence_id: string }>(
      `/goals/${encodeURIComponent(goalId)}/expectations/${encodeURIComponent(expectationId)}/observations`,
      jsonCommand(body),
    ),
  evaluate: (
    goalId: string,
    expectationId: string,
    expectedAssessmentId: string | null,
    commandId: string,
  ) =>
    request(
      `/goals/${encodeURIComponent(goalId)}/expectations/${encodeURIComponent(expectationId)}/evaluate`,
      jsonCommand({
        command_id: commandId,
        expected_assessment_id: expectedAssessmentId,
      }),
    ),
  createGoal: (body: {
    command_id: string;
    owner_object_id: string;
    desired_state: string;
  }) => request<{ goal: GoalFocus["goal"] }>("/goals", jsonCommand(body)),
  reviseGoal: (
    goal: GoalFocus["goal"],
    desiredState: string,
    commandId: string,
  ) =>
    request<{ goal: GoalFocus["goal"] }>(
      `/goals/${encodeURIComponent(goal.goal_id)}/revise`,
      jsonCommand({
        command_id: commandId,
        goal_id: goal.goal_id,
        expected_version_id: goal.version_id,
        desired_state: desiredState,
      }),
    ),
};
function jsonCommand(body: unknown): RequestInit {
  return {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
}
