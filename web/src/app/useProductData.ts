import { useEffect, useRef } from "react";
import {
  useMutation,
  useIsMutating,
  useInfiniteQuery,
  keepPreviousData,
  useQuery,
  useQueryClient,
  type UseQueryResult,
  type InfiniteData,
} from "@tanstack/react-query";
import {
  ApiError,
  api,
  request,
  mergeCompanyPages,
  currentSessionVersion,
  subscribeProductEvents,
  watchSessionChanges,
  activateBrowserSession,
} from "../api/client";
import {
  fixtureCompany,
  fixtureDecision,
  fixtureDelegations,
  fixtureFocus,
  fixtureScenarios,
  fixtureWaiting,
} from "../data/fixture";
import { fixtureEvidence, fixtureInsights } from "../data/executiveFixture";
import { workflowsApi } from "../api/workflows";
import {
  workflowEvidencePath,
  type WorkflowEvidenceScope,
} from "../api/workflowEvidence";
import { resetIdentityNavigation } from "../state/ui";
import { questionWithContext, type ReadingContext } from "./readingContext";
import type {
  AskResponse,
  CompanyProjection,
  DecisionVersion,
  DelegationVersion,
  EvidenceSource,
  GoalFocus,
  GoalBriefRefreshResult,
  GoalNextRun,
  PersonalGoals,
  ScenarioVersion,
  ProductSession,
} from "../model";

export const fixture = () =>
  import.meta.env.DEV &&
  new URLSearchParams(window.location.search).has("fixture");
const resolved = <T>(value: T) => Promise.resolve(value);

// A failed read cannot keep releasing cached detail or actionable options.
function readResult<T, E>(read: UseQueryResult<T, E>) {
  return { ...read, data: read.isError ? undefined : read.data };
}

export function useSession() {
  return useQuery({
    queryKey: ["session"],
    queryFn: () =>
      fixture()
        ? resolved<ProductSession>({
            authenticated: true,
            csrf_token: "fixture",
            actor_object_id: "person-founder",
            operations: {
              company_write: true,
              ask: true,
              assessment_refresh: false,
              next_resolve: true,
              next_accept: true,
              inquiry: true,
              goal_create: true,
              goal_revise: true,
              feedback: true,
              clarification: true,
              outcome_observation: true,
              outcome_evaluate: false,
              decision_commit: true,
              route_transition: true,
              delegation_transition: true,
            },
            goal_owner_options: [{ object_id: "person-founder", name: "You" }],
          })
        : api.session(),
    retry: false,
  });
}
export const productReadKeys = [
  "company",
  "company-directory",
  "waiting",
  "work-attention",
  "shaurya-workspace-index",
  "workflow-workspace",
  "workspace-attention",
  "operations",
  "personal-goals",
  "assessment-coverage",
  "focus",
  "outcomes",
  "observations",
  "decision",
  "scenarios",
  "scenario-comparison",
  "delegations",
  "state-context",
  "evidence",
] as const;
function invalidateProduct(
  client: ReturnType<typeof useQueryClient>,
  keys: readonly string[] = productReadKeys,
) {
  for (const key of keys)
    void client.invalidateQueries(
      { queryKey: [key] },
      { cancelRefetch: false },
    );
}
export function useProductEvents() {
  const client = useQueryClient();
  useEffect(() => {
    if (fixture()) return;
    let lastSequence: string | undefined;
    return subscribeProductEvents((sequence) => {
      if (sequence === lastSequence) return;
      lastSequence = sequence;
      // Reconcile on the first connection too: cached reads may predate reconnect.
      invalidateProduct(client);
    });
  }, [client]);
}
export function useOperation(operation: import("../model").ProductOperation) {
  const session = useSession();
  return fixture() || session.data?.operations?.[operation] === true;
}

export function useMarkNotificationRead() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (notificationId: string) =>
      fixture()
        ? resolved({ notification_id: notificationId, unread: false })
        : api.markNotificationRead(notificationId),
    onSuccess: (_result, notificationId) => {
      if (fixture())
        client.setQueriesData<InfiniteData<CompanyProjection>>(
          { queryKey: ["company"] },
          (current) =>
            current
              ? {
                  ...current,
                  pages: current.pages.map((page) => ({
                    ...page,
                    material_changes: page.material_changes.map((item) =>
                      item.change_id === notificationId
                        ? { ...item, unread: false }
                        : item,
                    ),
                  })),
                }
              : current,
        );
      else void client.invalidateQueries({ queryKey: ["company"] });
    },
  });
}

function updatePin(
  current: CompanyProjection,
  goalId: string,
  pinned: boolean,
): CompanyProjection {
  const rest = current.attention.filter(
    (item) => item.goal_id !== goalId || item.source !== "pinned",
  );
  return {
    ...current,
    attention: pinned
      ? [
          ...rest,
          { goal_id: goalId, source: "pinned", reason: "Pinned by you." },
        ]
      : rest,
  };
}
export function useSetGoalPinned() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ goalId, pinned }: { goalId: string; pinned: boolean }) =>
      fixture()
        ? resolved({ goal_id: goalId, pinned })
        : api.setGoalPinned(goalId, pinned),
    onSuccess: async ({ goal_id: goalId, pinned }) => {
      // A frozen read started before this write must not restore the old pin.
      await client.cancelQueries({ queryKey: ["company"] });
      client.setQueriesData<InfiniteData<CompanyProjection>>(
        { queryKey: ["company"] },
        (current) =>
          current
            ? {
                ...current,
                pages: current.pages.map((page) =>
                  updatePin(page, goalId, pinned),
                ),
              }
            : current,
      );
      if (!fixture()) void client.invalidateQueries({ queryKey: ["company"] });
    },
  });
}

function clearIdentityReads(client: ReturnType<typeof useQueryClient>) {
  const owned = {
    predicate: (query: { queryKey: readonly unknown[] }) =>
      query.queryKey[0] !== "session",
  };
  void client.cancelQueries(owned);
  client.removeQueries(owned);
  client.getMutationCache().clear();
}

export function useSessionGuard() {
  const client = useQueryClient();
  useEffect(
    () =>
      watchSessionChanges(() => {
        clearIdentityReads(client);
        void client.resetQueries({ queryKey: ["session"], exact: true });
      }),
    [client],
  );
}

export function useLogin(accept?: (session: ProductSession) => void) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (secret: string) => api.login(secret, true),
    onSuccess: (session) => {
      clearIdentityReads(client);
      if (accept) accept(session);
      else {
        activateBrowserSession(session);
        client.setQueryData(["session"], session);
      }
    },
  });
}

export function useLogout() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.logout,
    onSuccess: () => {
      clearIdentityReads(client);
      resetIdentityNavigation();
      window.dispatchEvent(new Event("fyralis:signed-out"));
      void client.resetQueries({ queryKey: ["session"], exact: true });
    },
  });
}

// A fresh Ask submission can start the first proposal. Reading or resuming a saved answer cannot.
export async function advanceSubmittedWorkflow(
  answer: AskResponse,
  submittedSession: number,
): Promise<AskResponse> {
  const workflow = answer.message_receipt?.workflow;
  if (
    !answer.invoice_workflow_text &&
    workflow?.phase === "drafting" &&
    workflow.revision === 1 &&
    currentSessionVersion() === submittedSession
  ) {
    try {
      const result = await workflowsApi.command(workflow.authoring_id, {
        command_id: `${workflow.authoring_id}:first-plan`,
        expected_revision: workflow.revision,
        operation: "advance",
        payload: {},
      });
      answer = {
        ...answer,
        message_receipt: {
          ...answer.message_receipt,
          workflow: result.workflow,
        },
      };
    } catch {
      // Retain the receipt for explicit recovery under the same session and allowance.
    }
  }
  if (currentSessionVersion() !== submittedSession)
    throw new ApiError(401, "session_changed");
  return answer;
}

export function useAsk(pendingScope?: string) {
  const client = useQueryClient();
  const mutationKey = ["ask", pendingScope ?? "global"];
  const active = useIsMutating({ mutationKey, exact: true });
  const mutation = useMutation({
    mutationKey,
    onSuccess: (answer) => {
      if (answer.message_receipt?.report?.status === "saved_for_processing")
        invalidateProduct(client, ["focus", "state-context", "evidence"]);
    },
    mutationFn: ({
      question,
      goalId,
      goalVersionId,
      mode = "auto",
      options,
      resumeId,
      context,
    }: {
      resumeId?: string;
      context?: ReadingContext;
      question: string;
      goalId?: string;
      goalVersionId?: string;
      mode?: "auto" | "quick_answer" | "visual_query" | "navigate" | "action";
      options?: {
        message_intent?: "start_work" | "add_workflow";
        visual_type?: "model_diff" | "goal_attention";
        action?:
          | { type: "set_goal_pin"; pinned: boolean }
          | { type: "refresh_goal_next" };
      };
    }) => {
      const submittedSession = currentSessionVersion();
      if (!fixture())
        return resumeId
          ? api.resumeAsk(resumeId, pendingScope)
          : api
              .ask(
                questionWithContext(question, context),
                goalId,
                mode,
                {
                  ...options,
                  ...(mode === "auto"
                    ? {
                        message_text: question,
                        message_context: context?.text.slice(0, 2200),
                        work_id: context?.workId,
                        goal_version_id:
                          goalVersionId ?? context?.goalVersionId,
                      }
                    : {}),
                },
                pendingScope,
              )
              .then((answer) =>
                advanceSubmittedWorkflow(answer, submittedSession),
              )
              .then((answer) => ({ ...answer, query: question }));
      let resolvedMode = mode;
      let resolvedOptions = options;
      if (mode === "auto") {
        const normalized = question
          .toLowerCase()
          .replace(/[^a-z0-9]+/g, " ")
          .trim();
        if (
          [
            "what needs attention",
            "show what needs attention",
            "show me what needs attention",
            "which goals need attention",
          ].includes(normalized)
        ) {
          resolvedMode = "visual_query";
          resolvedOptions = { visual_type: "goal_attention" };
        } else if (
          [
            "what changed",
            "what has changed",
            "show changes",
            "show me changes",
            "show recent changes",
          ].includes(normalized)
        ) {
          resolvedMode = "visual_query";
          resolvedOptions = { visual_type: "model_diff" };
        } else if (
          goalId &&
          ["pin", "pin goal", "pin this goal", "pin it"].includes(normalized)
        ) {
          resolvedMode = "action";
          resolvedOptions = { action: { type: "set_goal_pin", pinned: true } };
        } else if (
          goalId &&
          ["unpin", "unpin goal", "unpin this goal", "unpin it"].includes(
            normalized,
          )
        ) {
          resolvedMode = "action";
          resolvedOptions = { action: { type: "set_goal_pin", pinned: false } };
        } else if (
          goalId &&
          ["find next", "refresh next", "refresh the next"].includes(normalized)
        ) {
          resolvedMode = "action";
          resolvedOptions = { action: { type: "refresh_goal_next" } };
        } else if (
          goalId &&
          [
            "open goal",
            "open this goal",
            "focus goal",
            "focus this goal",
            "show goal",
            "show this goal",
          ].includes(normalized)
        ) {
          resolvedMode = "navigate";
        } else {
          resolvedMode = "quick_answer";
        }
      }
      if (resolvedMode === "visual_query") {
        if (resolvedOptions?.visual_type === "model_diff") {
          return resolved({
            conversation_id: "fixture-ask-visual-diff-1",
            mode: "visual_query" as const,
            query: question,
            goal_id: goalId ?? null,
            visual_result: {
              type: "model_diff" as const,
              changes: fixtureCompany.material_changes.filter(
                (item) => !goalId || item.goal_id === goalId,
              ),
            },
          });
        }
        return resolved({
          conversation_id: "fixture-ask-visual-1",
          mode: "visual_query" as const,
          query: question,
          goal_id: goalId ?? null,
          visual_result: {
            type: "goal_attention" as const,
            goal_ids: fixtureCompany.attention.map((item) => item.goal_id),
            emphasis_goal_ids: fixtureCompany.attention
              .filter((item) => item.source === "pinned")
              .map((item) => item.goal_id),
          },
        });
      }
      if (resolvedMode === "navigate") {
        return resolved({
          conversation_id: "fixture-ask-navigate-1",
          mode: "navigate" as const,
          query: question,
          goal_id: goalId ?? null,
          visual_result: {
            type: "goal_focus" as const,
            goal_id: goalId ?? "atlas",
          },
        });
      }
      if (resolvedMode === "action") {
        const target = fixtureFocus(goalId ?? "atlas");
        const action = resolvedOptions?.action;
        return action?.type === "refresh_goal_next"
          ? resolved({
              conversation_id: "fixture-ask-action-next-1",
              mode: "action" as const,
              query: question,
              goal_id: goalId ?? null,
              proposed_action: {
                type: "refresh_goal_next" as const,
                goal_id: goalId ?? "atlas",
                goal_version_id: target.goal.version_id,
                gap_assessment_id: target.gap.assessment_id!,
                confirmation_required: true as const,
              },
            })
          : resolved({
              conversation_id: "fixture-ask-action-1",
              mode: "action" as const,
              query: question,
              goal_id: goalId ?? null,
              proposed_action: {
                type: "set_goal_pin" as const,
                goal_id: goalId ?? "atlas",
                goal_version_id: target.goal.version_id,
                pinned: action?.type === "set_goal_pin" ? action.pinned : true,
                confirmation_required: true as const,
              },
            });
      }
      const normalizedQuestion = question.toLowerCase();
      const insight = normalizedQuestion.includes("technical validation")
        ? fixtureInsights.find(
            (item) => item.insight_id === "growth-validation",
          )
        : normalizedQuestion.includes("healthcare") &&
            normalizedQuestion.includes("audit")
          ? fixtureInsights.find(
              (item) => item.insight_id === "healthcare-pull",
            )
          : normalizedQuestion.includes("atlas") &&
              (normalizedQuestion.includes("blocked") ||
                normalizedQuestion.includes("launch approval"))
            ? fixtureInsights.find(
                (item) => item.insight_id === "atlas-authorization",
              )
            : undefined;
      const answer = insight
        ? `${insight.finding} ${insight.counterpoint} This is an illustrative preview based on the records below.`
        : "This preview has no authored answer for that question. In a connected company, Fyralis would search your authorized evidence before answering.";
      return resolved({
        conversation_id: "fixture-ask-1",
        mode: "quick_answer" as const,
        query: question,
        answer,
        goal_id: goalId ?? null,
        replayed: false,
        segments: insight
          ? [
              {
                text: answer,
                factual: true,
                citations: insight.evidence_ids.map((id) => ({
                  evidence_id: id,
                  source_locator: fixtureEvidence[id].source_locator,
                  document_title:
                    id === "atlas-legal-review"
                      ? "Atlas launch review"
                      : id.replaceAll("-", " "),
                })),
              },
            ]
          : [],
      });
    },
  });
  return { ...mutation, isPending: mutation.isPending || active > 0 };
}

export function usePersonalGoals(enabled = true) {
  const client = useQueryClient();
  useEffect(() => {
    if (!enabled)
      void client.cancelQueries({ queryKey: ["personal-goals"], exact: true });
  }, [client, enabled]);
  return readResult(
    useQuery({
      queryKey: ["personal-goals"],
      enabled,
      queryFn: ({ signal }) =>
        fixture()
          ? resolved<PersonalGoals>({ configured: false, view: null })
          : api.personalGoals(signal),
      retry: false,
    }),
  );
}
export function useAssessmentCoverage(enabled: boolean) {
  return readResult(
    useQuery({
      queryKey: ["assessment-coverage"],
      enabled,
      queryFn: api.assessmentCoverage,
      retry: false,
    }),
  );
}
export function useCompany(
  enabled = true,
  q = "",
  pinned = false,
  directoryFirst = false,
) {
  // The native index is independently authorized. It makes goals reachable while
  // saved assessments are reauthorized; it never stands in for a progress read.
  const directory = useQuery({
    queryKey: ["company-directory", q, pinned],
    enabled: enabled && directoryFirst,
    retry: false,
    queryFn: ({ signal }) =>
      fixture()
        ? resolved(fixtureCompany.goal_index)
        : api.companyDirectory(q, pinned, signal),
  });
  const emptySearch =
    directoryFirst &&
    !!q.trim() &&
    directory.isSuccess &&
    directory.data.goals.length === 0 &&
    directory.data.next_cursor === null;
  const query = useInfiniteQuery({
    queryKey: ["company", q, pinned],
    retry: false,
    // Keep the authorized directory in place while the next query is pending.
    // Placeholder data is withdrawn on error; denied reads never release it.
    placeholderData: keepPreviousData,
    enabled:
      enabled && (!directoryFirst || (directory.isFetched && !emptySearch)),
    initialPageParam: null as string | null,
    queryFn: ({ signal, pageParam }) =>
      fixture()
        ? resolved(fixtureCompany)
        : api.company({ signal, cursor: pageParam, q, pinned }),
    getNextPageParam: (page) => page.goal_index.next_cursor ?? undefined,
  });
  const denied = [query.error, directoryFirst ? directory.error : null].some(
    (error) => error instanceof ApiError && [401, 403].includes(error.status),
  );
  const pages = query.data?.pages;
  const readingAssessments =
    directoryFirst &&
    !emptySearch &&
    (!pages?.length || query.isPlaceholderData) &&
    !query.isError &&
    !!directory.data;
  const directoryProjection: CompanyProjection | undefined = directory.data && {
    company_name: "Company",
    goal_index: directory.data,
    graph: { relations: [], routes: [] },
    review_queue: { items: [], next_cursor: null },
    attention: [],
    material_changes: [],
    capabilities: [],
    goal_gaps: [],
  };
  const hydrated = pages?.length
    ? mergeCompanyPages(pages, pages.at(-1)!.goal_index.next_cursor)
    : undefined;
  const hydratedIds = new Set(
    hydrated?.goal_index.goals.map((goal) => goal.goal_id),
  );
  const directoryOnly =
    directoryFirst &&
    hydrated?.goal_index.next_cursor &&
    !query.isPlaceholderData &&
    !query.isError
      ? (directory.data?.goals ?? []).filter(
          (goal) => !hydratedIds.has(goal.goal_id),
        )
      : [];
  return {
    ...query,
    refetch: async () => {
      if (directoryFirst) await directory.refetch();
      return query.refetch();
    },
    assessmentsLoading: readingAssessments,
    unloadedAssessmentGoalIds: new Set(
      directoryOnly.map((goal) => goal.goal_id),
    ),
    isFetching: query.isFetching || (directoryFirst && directory.isFetching),
    data: denied
      ? undefined
      : emptySearch || readingAssessments
        ? directoryProjection
        : hydrated && {
            ...hydrated,
            goal_index: {
              ...hydrated.goal_index,
              goals: [...hydrated.goal_index.goals, ...directoryOnly],
            },
          },
  };
}
export function useSavedCompanyAdvice(enabled: boolean) {
  return useQuery({
    queryKey: ["saved-company-advice"],
    enabled: enabled && !fixture(),
    retry: false,
    queryFn: async () => {
      const listing = await api.askThreads();
      const relevant = (title: string) =>
        /\b(priorit(?:y|ies|ize)|focus|most important|needs? my attention)\b/i.test(
          title,
        );
      return (
        [
          ...listing.threads
            .filter((t) => !t.goal_id && relevant(t.title))
            .map((t) => ({
              threadId: t.thread_id,
              requestId: undefined as string | undefined,
              title: t.title,
              date: t.updated_at,
            })),
          ...(listing.older_answers ?? [])
            .filter((a) => relevant(a.title))
            .map((a) => ({
              threadId: undefined as string | undefined,
              requestId: a.request_id,
              title: a.title,
              date: a.updated_at,
            })),
        ].sort((a, b) => b.date.localeCompare(a.date))[0] ?? null
      );
    },
  });
}
export function useStateContext(goalId?: string, enabled = true) {
  const client = useQueryClient();
  useEffect(() => {
    if (!enabled)
      void client.cancelQueries({
        queryKey: ["state-context", goalId ?? "company"],
        exact: true,
      });
  }, [client, goalId, enabled]);
  const query = useInfiniteQuery({
    queryKey: ["state-context", goalId ?? "company"],
    enabled,
    initialPageParam: null as string | null,
    queryFn: ({ pageParam, signal }) =>
      fixture()
        ? resolved({
            goal_id: goalId,
            state_changes:
              fixtureCompany.state_changes?.filter(
                (c) =>
                  !goalId ||
                  c.goal_impacts.some((impact) => impact.goal_id === goalId),
              ) ?? [],
            capabilities: fixtureCompany.capabilities.filter(
              (c) =>
                !goalId ||
                fixtureFocus(goalId).goal.grounded_object_ids.includes(
                  c.object_id,
                ),
            ),
            trajectory: goalId ? fixtureFocus(goalId).trajectory : null,
            next_cursor: null,
            complete: true,
          })
        : api.context(goalId, pageParam, signal),
    getNextPageParam: (page) => page.next_cursor ?? undefined,
    retry: false,
  });
  const pages = query.data?.pages;
  const trajectories =
    pages?.flatMap((page) => (page.trajectory ? [page.trajectory] : [])) ?? [];
  const trajectory = trajectories.length
    ? {
        ...trajectories[0],
        baseline_status: trajectories.every(
          (value) => value.baseline_status === "available",
        )
          ? ("available" as const)
          : trajectories.every(
                (value) => value.baseline_status === "unavailable",
              )
            ? ("unavailable" as const)
            : ("partial" as const),
        start_states: trajectories.flatMap((value) => value.start_states),
        current_states: trajectories.flatMap((value) => value.current_states),
      }
    : null;
  return {
    ...query,
    data:
      query.isError || !pages?.length
        ? undefined
        : {
            ...pages[0],
            state_changes: pages
              .flatMap((p) => p.state_changes)
              .sort((a, b) => b.occurred_at.localeCompare(a.occurred_at)),
            trajectory,
            capabilities: pages.flatMap((p) => p.capabilities),
            next_cursor: pages.at(-1)!.next_cursor,
            complete: pages.at(-1)!.complete,
          },
  };
}

export function useEvidence(
  evidenceId?: string,
  scope?: WorkflowEvidenceScope,
  askRequestId?: string,
  freshIdentity?: string,
) {
  const scoped = Boolean(scope || askRequestId || freshIdentity);
  const read = readResult(
    useQuery({
      queryKey: scoped
        ? ["evidence", evidenceId, scope, askRequestId, freshIdentity]
        : ["evidence", evidenceId],
      queryFn: async ({ signal }) => {
        if (scope && evidenceId) {
          const source = await request<EvidenceSource>(
            workflowEvidencePath(scope, evidenceId),
            {
              cache: "no-store",
              signal,
            },
          );
          if (source.evidence_id !== evidenceId)
            throw new ApiError(502, "invalid_workflow_evidence");
          return source;
        }
        if (askRequestId && evidenceId && !fixture()) {
          const requestId = encodeURIComponent(askRequestId);
          const sourceId = encodeURIComponent(evidenceId);
          const source = await request<EvidenceSource>(
            `/ask/${requestId}/evidence/${sourceId}`,
            {
              cache: "no-store",
              signal,
            },
          );
          if (source.evidence_id !== evidenceId || !source.artifact) {
            throw new ApiError(502, "invalid_ask_evidence");
          }
          return source;
        }
        if (freshIdentity && evidenceId && !fixture()) {
          const source = await request<EvidenceSource>(
            `/evidence/${encodeURIComponent(evidenceId)}`,
            {
              cache: "no-store",
              signal,
            },
          );
          if (source.evidence_id !== evidenceId)
            throw new ApiError(502, "invalid_evidence");
          return source;
        }
        if (!fixture()) return api.evidence(evidenceId!);
        const source = fixtureEvidence[evidenceId!];
        return source
          ? resolved(source)
          : Promise.reject(new Error("source_not_found"));
      },
      enabled: Boolean(evidenceId),
      retry: false,
      ...(scoped ? { staleTime: 0, gcTime: 0 } : {}),
    }),
  );
  return scoped && read.isFetching ? { ...read, data: undefined } : read;
}
export function useWaiting(refetchInterval?: number) {
  return readResult(
    useQuery({
      queryKey: ["waiting"],
      retry: false,
      refetchInterval,
      queryFn: () => (fixture() ? resolved(fixtureWaiting) : api.waiting()),
    }),
  );
}
export function useFocus(goalId?: string) {
  return readResult(
    useQuery({
      queryKey: ["focus", goalId],
      queryFn: () =>
        fixture() ? resolved(fixtureFocus(goalId!)) : api.focus(goalId!),
      enabled: Boolean(goalId),
      retry: false,
      refetchInterval: (query) =>
        fixture()
          ? false
          : ["pending", "running"].includes(
                query.state.data?.gap.refresh_state ?? "",
              ) ||
              ["pending", "running"].includes(
                query.state.data?.latest_next?.status ?? "",
              )
            ? 2500
            : query.state.data?.goal.status === "active"
              ? 30000
              : false,
    }),
  );
}
export function useRefreshBrief() {
  const client = useQueryClient();
  const commands = useRef(new Map<string, string>());
  return useMutation({
    retry: false,
    mutationFn: ({
      goalId,
      goalVersionId,
    }: {
      goalId: string;
      goalVersionId: string;
    }) => {
      const key = `${goalId}:${goalVersionId}`;
      const commandId = commands.current.get(key) ?? crypto.randomUUID();
      commands.current.set(key, commandId);
      // Fixture behavior stays illustrative and never calls the company API.
      if (fixture())
        return resolved<GoalBriefRefreshResult>({
          refresh: {
            goal_id: goalId,
            goal_version_id: goalVersionId,
            refresh_id: "fixture",
            status: "completed",
            assessment_id: fixtureFocus(goalId).gap.assessment_id ?? null,
            failure_code: null,
          },
          next_status: "completed",
          next_run_id: "fixture",
        });
      return api.refreshBrief(goalId, goalVersionId, commandId);
    },
    onSuccess: (value, variables) => {
      if (
        ["completed", "obsolete"].includes(value.refresh.status) &&
        ![
          "pending",
          "running",
          "failed",
          "indeterminate",
          "not_authorized",
        ].includes(value.next_status)
      )
        commands.current.delete(
          `${variables.goalId}:${variables.goalVersionId}`,
        );
      void client.invalidateQueries({ queryKey: ["focus", variables.goalId] });
      invalidateProduct(client, [
        "personal-goals",
        "assessment-coverage",
        "state-context",
      ]);
      void client.invalidateQueries({ queryKey: ["company"] });
    },
    onError: (_error, variables) => {
      invalidateProduct(client, ["personal-goals", "assessment-coverage"]);
      void client.invalidateQueries({ queryKey: ["focus", variables.goalId] });
      void client.invalidateQueries({ queryKey: ["company"] });
    },
  });
}
export function useResolveNext() {
  const client = useQueryClient();
  const commands = useRef(new Map<string, string>());
  return useMutation({
    mutationFn: ({
      goalId,
      goalVersionId,
      gapAssessmentId,
    }: {
      goalId: string;
      goalVersionId: string;
      gapAssessmentId: string;
    }) => {
      if (fixture()) return resolved(fixtureFocus(goalId).latest_next!);
      const key = `${goalId}:${goalVersionId}:${gapAssessmentId}`;
      const commandId = commands.current.get(key) ?? crypto.randomUUID();
      commands.current.set(key, commandId);
      return api.resolveNext(goalId, goalVersionId, gapAssessmentId, commandId);
    },
    onSuccess: (latestNext, variables) => {
      invalidateProduct(client, ["personal-goals"]);
      if (latestNext.status === "completed")
        commands.current.delete(
          `${variables.goalId}:${variables.goalVersionId}:${variables.gapAssessmentId}`,
        );
      client.setQueryData(
        ["focus", variables.goalId],
        (current: ReturnType<typeof fixtureFocus> | undefined) =>
          current ? { ...current, latest_next: latestNext } : current,
      );
    },
  });
}
export function useAcceptNext() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (next: GoalNextRun) =>
      fixture()
        ? resolved({
            ...next,
            acceptance: {
              command_id: "fixture-next-acceptance",
              status:
                next.answer?.goal_next?.recommendation?.type === "goal"
                  ? ("goal" as const)
                  : next.answer?.goal_next?.recommendation?.type === "question"
                    ? ("inquiry" as const)
                    : ("recommendation_only" as const),
            },
          })
        : api.acceptNext(next),
    onError: (error) => {
      if (error instanceof ApiError && error.status === 409)
        invalidateProduct(client, ["focus", "personal-goals"]);
    },
    onSuccess: (latestNext) => {
      if (latestNext.acceptance?.status === "owner_choice")
        invalidateProduct(client, ["waiting", "decision"]);
      client.setQueryData<GoalFocus>(
        ["focus", latestNext.goal_id],
        (current) =>
          current ? { ...current, latest_next: latestNext } : current,
      );
      invalidateProduct(client, [
        "personal-goals",
        "outcomes",
        "assessment-coverage",
        "company",
        "state-context",
      ]);
      if (!fixture())
        void client.invalidateQueries({
          queryKey: ["focus", latestNext.goal_id],
        });
    },
  });
}
export function useOutcomes(goalId?: string) {
  const query = useInfiniteQuery({
    queryKey: ["outcomes", goalId],
    retry: false,
    enabled: Boolean(goalId),
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) =>
      fixture()
        ? resolved({ items: [], next_cursor: null, complete: true })
        : api.outcomes(goalId!, pageParam),
    getNextPageParam: (page) => page.next_cursor ?? undefined,
  });
  return {
    ...query,
    data: query.isError
      ? undefined
      : query.data?.pages.flatMap((page) => page.items),
    complete: query.data?.pages.at(-1)?.complete ?? false,
  };
}
export function useOutcomeObservations(
  goalId: string,
  expectationId: string,
  enabled: boolean,
) {
  const query = useInfiniteQuery({
    queryKey: ["observations", goalId, expectationId],
    enabled,
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) =>
      api.observations(goalId, expectationId, pageParam),
    getNextPageParam: (page) => page.next_cursor ?? undefined,
    retry: false,
  });
  return {
    ...query,
    data: query.isError
      ? undefined
      : query.data?.pages.flatMap((page) => page.items),
    complete: query.data?.pages.at(-1)?.complete ?? false,
  };
}
export function useScenarioComparison(id?: string) {
  return readResult(
    useQuery({
      queryKey: ["scenario-comparison", id],
      queryFn: () => api.scenarioComparison(id!),
      enabled: Boolean(id),
      retry: false,
    }),
  );
}
export function useGoalFeedback() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (
      action:
        | {
            kind: "feedback";
            text: string;
            feedbackKind: "update" | "correction" | "suggestion";
            commandId: string;
            goalId?: string;
            goalVersionId?: string;
            context?: string;
          }
        | {
            kind: "clarification";
            goal: GoalFocus["goal"];
            gap: GoalFocus["gap"];
            questionId: string;
            requestKey?: string;
            text: string;
            commandId: string;
          }
        | {
            kind: "observation";
            goalId: string;
            expectationId: string;
            assessmentId: string | null;
            text: string;
            commandId: string;
            correctsEvidenceId?: string;
          }
        | {
            kind: "evaluate";
            goalId: string;
            expectationId: string;
            assessmentId: string | null;
            commandId: string;
          },
    ) => {
      if (action.kind === "feedback")
        return api.feedback({
          command_id: action.commandId,
          text: action.text,
          kind: action.feedbackKind,
          goal_id: action.goalId,
          goal_version_id: action.goalVersionId,
          context: action.context,
        });
      if (action.kind === "clarification")
        return api.clarify(action.goal.goal_id, {
          command_id: action.commandId,
          assessment_id: action.gap.assessment_id!,
          goal_version_id: action.goal.version_id,
          question_id: action.questionId,
          response_text: action.text,
          request_key: action.requestKey,
        });
      if (action.kind === "observation")
        return api.observe(action.goalId, action.expectationId, {
          command_id: action.commandId,
          expected_assessment_id: action.assessmentId,
          text: action.text,
          corrects_evidence_id: action.correctsEvidenceId,
        });
      return api.evaluate(
        action.goalId,
        action.expectationId,
        action.assessmentId,
        action.commandId,
      );
    },
    onSuccess: () =>
      invalidateProduct(client, [
        "company",
        "personal-goals",
        "focus",
        "outcomes",
        "observations",
        "state-context",
      ]),
    onError: (error) => {
      if (error instanceof ApiError && error.status === 409)
        invalidateProduct(client, ["focus", "outcomes", "observations"]);
    },
  });
}
export function useSaveGoal() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (value: {
      goal?: GoalFocus["goal"];
      ownerId: string;
      text: string;
      commandId: string;
    }) =>
      value.goal
        ? api.reviseGoal(value.goal, value.text, value.commandId)
        : api.createGoal({
            command_id: value.commandId,
            owner_object_id: value.ownerId,
            desired_state: value.text,
          }),
    onSuccess: () =>
      invalidateProduct(client, [
        "company",
        "personal-goals",
        "assessment-coverage",
        "focus",
      ]),
    onError: (error) => {
      if (error instanceof ApiError && error.status === 409)
        invalidateProduct(client, ["focus", "company"]);
    },
  });
}

export function useDecision(decisionId?: string) {
  return readResult(
    useQuery({
      queryKey: ["decision", decisionId],
      retry: false,
      queryFn: () =>
        fixture() ? resolved(fixtureDecision) : api.decision(decisionId!),
      enabled: Boolean(decisionId),
    }),
  );
}
export function useCommitDecision() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({
      decision,
      optionId,
    }: {
      decision: DecisionVersion;
      optionId: string;
    }) =>
      fixture()
        ? resolved({
            ...decision,
            status: "committed" as const,
            chosen_option_id: optionId,
            version: decision.version + 1,
          })
        : api.commitDecision(decision, optionId),
    onSuccess: (committed) => {
      client.setQueryData(["decision", committed.decision_id], committed);
      if (fixture())
        client.setQueryData(
          ["waiting"],
          fixtureWaiting.filter(
            (item) => item.item_id !== committed.decision_id,
          ),
        );
      else
        invalidateProduct(client, [
          "waiting",
          "work-attention",
          "operations",
          "company",
          "personal-goals",
          "focus",
          "outcomes",
          "state-context",
        ]);
    },
  });
}
export function useScenarios(enabled = true) {
  return readResult(
    useQuery({
      queryKey: ["scenarios"],
      enabled,
      retry: false,
      queryFn: () => (fixture() ? resolved(fixtureScenarios) : api.scenarios()),
    }),
  );
}
export function useTransitionScenario() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({
      scenario,
      action,
    }: {
      scenario: ScenarioVersion;
      action: "accept" | "reject";
    }) =>
      fixture()
        ? resolved({
            ...scenario,
            status:
              action === "accept"
                ? ("accepted" as const)
                : ("rejected" as const),
            version: scenario.version + 1,
          })
        : api.transitionScenario(scenario, action),
    onError: (error) => {
      if (error instanceof ApiError && error.status === 409)
        invalidateProduct(client, [
          "scenarios",
          "scenario-comparison",
          "company",
          "focus",
        ]);
    },
    onSuccess: (updated) => {
      if (fixture())
        client.setQueryData<ScenarioVersion[]>(["scenarios"], (items = []) =>
          items.map((item) =>
            item.scenario_id === updated.scenario_id ? updated : item,
          ),
        );
      else
        invalidateProduct(client, [
          "scenarios",
          "scenario-comparison",
          "company",
          "focus",
          "personal-goals",
          "waiting",
          "work-attention",
          "operations",
        ]);
    },
  });
}
export function useDelegations(enabled = true) {
  return readResult(
    useQuery({
      queryKey: ["delegations"],
      enabled,
      retry: false,
      queryFn: () =>
        fixture() ? resolved(fixtureDelegations) : api.delegations(),
    }),
  );
}
export function useTransitionDelegation() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({
      delegation,
      action,
    }: {
      delegation: DelegationVersion;
      action: "accept" | "revoke";
    }) =>
      fixture()
        ? resolved({
            ...delegation,
            status:
              action === "accept"
                ? ("accepted" as const)
                : ("revoked" as const),
            version: delegation.version + 1,
          })
        : api.transitionDelegation(delegation, action),
    onError: (error) => {
      if (error instanceof ApiError && error.status === 409)
        invalidateProduct(client, ["delegations", "waiting", "decision"]);
    },
    onSuccess: (updated) => {
      if (fixture())
        client.setQueryData<DelegationVersion[]>(
          ["delegations"],
          (items = []) =>
            items.map((item) =>
              item.delegation_id === updated.delegation_id ? updated : item,
            ),
        );
      else
        invalidateProduct(client, [
          "delegations",
          "waiting",
          "work-attention",
          "operations",
          "decision",
          "company",
          "focus",
          "personal-goals",
        ]);
    },
  });
}
