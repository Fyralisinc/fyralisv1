import type {
  AskResponse,
  EvidenceSource,
  OutcomeContract,
  OutcomeObservation,
  ScenarioVersion,
  DelegationVersion,
  StateContext,
} from "../model";
import type { AssignmentDetail } from "../api/work";
import {
  company,
  createScenario,
  personal,
  scenarioDate,
  waiting,
  founder,
} from "./scenario";

import { personalInterventions } from "../app/goalStructure";
import { goalReplies, replyRequestKey } from "../app/goalReplies";

const json = (status: number, value: unknown) =>
  new Response(JSON.stringify(value), {
    status,
    headers: { "Content-Type": "application/json" },
  });
export function createPreviewApi(founderHandoff = false) {
  const data = createScenario();
  const privateWriting = new Map<
    string,
    import("../api/client").PrivateGoalWriting
  >();
  let revision = 1;
  const listeners = new Set<(sequence: string) => void>();
  const changed = () => {
    revision++;
    for (const listener of listeners) listener(`synthetic-${revision}`);
  };
  const operations = {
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
    work: founderHandoff,
  };
  let retentionWork: AssignmentDetail | undefined;
  const startReplies = new Map<string, AskResponse>();
  const personalRead = (incomplete: boolean) => {
    const read = personal(data, incomplete);
    const { goal } = data.focuses.retention;
    if (!founderHandoff || incomplete || goal.status !== "active") return read;
    const proof = [
      {
        evidence_id: "synthetic-retention-source",
        quote: "Enterprise retention is 96%.",
        source_locator: "preview://rook/retention",
        source_created_at: scenarioDate,
        source_updated_at: scenarioDate,
      },
    ];
    read.view = {
      person_id: founder,
      person_name: "Alex Morgan",
      view_id: "synthetic-founder-handoff",
      prepared_at: scenarioDate,
      freshness: "current",
      coverage: "Synthetic founder handoff example",
      unresolved_goal_count: 1,
      reviewed_goal_count: 1,
      cards: [
        {
          goal_id: goal.goal_id,
          goal_version_id: goal.version_id,
          person_id: founder,
          rank: 1,
          title: goal.desired_state,
          standing: "declared",
          relationship: "You’re following the portfolio’s retention target.",
          relationship_support: proof,
          priority: "next",
          priority_reason: "The October 22 checkpoint is next.",
          priority_support: proof,
          status: "moving",
          position: "Retention is at 96% against a 95% target.",
          status_support: proof,
          next_move: "Prepare a short brief for the October 22 renewal review.",
          next_reason:
            "Maya can compare the latest 96% result with the 95% target and flag accounts that could bring it below target.",
          next_support: proof,
        },
      ],
    };
    return read;
  };
  const question = {
    investigation_id: "synthetic-onboarding-question",
    question: "When did Birch first reach value?",
    resolution_need:
      "Confirm Birch’s first-value date from the sponsor feedback, or report that it is still unknown.",
    materiality:
      "A confirmed session would resolve the scheduling uncertainty.",
  };
  data.focuses.onboarding.gap.supporting_questions = [question];
  data.focuses.onboarding.gap.inquiry_admission = {
    status: "admitted",
    questions: [question],
  };
  const reports: Record<string, OutcomeObservation[]> = {};
  const outcomes: Record<string, OutcomeContract[]> = {
    retention: [
      {
        expectation: {
          expectation_id: "synthetic-retention-action",
          goal_id: "retention",
          accepted_at: scenarioDate,
          context: {
            chosen_next: "Run the weekly renewal review",
            immediate_effect: "Identify renewal risks",
            expectation: {
              parent_effect: "Reduce unexpected renewal losses",
              observation_basis: "Compare renewal results after the review",
              evaluation_horizon: "At the next renewal checkpoint",
            },
          },
        },
        status: "open",
        latest_assessment_id: "synthetic-retention-outcome",
        latest_assessment: {
          assessment_id: "synthetic-retention-outcome",
          status: "completed",
          freshness: "current",
          answer: {
            goal_outcome: {
              execution_outcome: "still_active",
              execution_summary: "Maya's weekly review is underway.",
              immediate_effect: {
                status: "inconclusive",
                summary: "The next checkpoint has not occurred.",
              },
              parent_effect: {
                status: "not_supported",
                summary:
                  "The available records do not yet support a reduction in renewal losses.",
              },
              observation_sufficiency:
                "This synthetic example has no later renewal results. Lack of support does not establish that the review failed.",
              concurrent_changes:
                "No concurrent changes are authored for this example.",
              disposition: "continue_observing",
              disposition_reason: "Wait for the renewal checkpoint.",
            },
            segments: [],
          },
        },
      },
    ],
  };
  const scenarios: ScenarioVersion[] = [
    {
      scenario_id: "synthetic-atlas-scenario",
      target_goals: [
        { goal_id: "atlas", title: data.focuses.atlas.goal.desired_state },
      ],
      creator_object_id: founder,
      title: "Compare Atlas launch routes",
      description:
        "Review a limited launch exception before committing to the certification route.",
      status: "draft",
      version: 1,
      created_at: scenarioDate,
      allowed_actions: ["accept", "reject"],
    },
  ];
  const delegations: DelegationVersion[] = [
    {
      delegation_id: "synthetic-atlas-delegation",
      delegator_object_id: "synthetic-operations",
      parent_binding_id: "synthetic-operations-binding",
      delegator_name: "Operations lead",
      delegate_name: "Alex Morgan",
      target_goals: [
        { goal_id: "atlas", title: data.focuses.atlas.goal.desired_state },
      ],
      delegate_object_id: founder,
      scope: "decision",
      target_goal_ids: ["atlas"],
      rationale:
        "Allow Alex to decide between the recorded launch review routes.",
      status: "proposed",
      version: 1,
      created_at: scenarioDate,
      valid_from: scenarioDate,
      valid_to: "2026-10-24T09:00:00Z",
      allowed_actions: ["accept"],
    },
  ];
  const stateContext = (goalId?: string): StateContext => ({
    goal_id: goalId,
    goal_version_id: goalId ? data.focuses[goalId].goal.version_id : undefined,
    state_changes:
      !goalId || goalId === "atlas"
        ? [
            {
              change_id: "synthetic-security-approved",
              object_id: "rook",
              object_name: "Atlas launch",
              previous_statement: "Security review pending",
              current_statement:
                "Security approved Atlas; certification and engineer allocation remain open.",
              occurred_at: scenarioDate,
              evidence_ids: ["synthetic-atlas-source"],
              goal_impacts: [
                {
                  goal_id: "atlas",
                  goal_version_id: data.focuses.atlas.goal.version_id,
                  goal_title:
                    data.focuses.atlas.gap.brief?.title ?? "Launch Atlas",
                  assessment_id: data.focuses.atlas.gap.assessment_id!,
                  conditions: data.focuses.atlas.gap.conditions.filter(
                    (check) => check.label === "Security approved",
                  ),
                },
              ],
            },
          ]
        : [],
    capabilities: [],
    trajectory: null,
    next_cursor: null,
    complete: true,
  });
  const askThreads = new Map<string, import("../api/client").AskThreadView>();
  let authenticated = true;
  let personalFailure = false;
  let incomplete = false;
  let latency = 250;
  let failNextReport = false;
  const feedbackCommands = new Map<
    string,
    { body: string; evidenceId: string }
  >();
  const requests: { method: string; path: string }[] = [];
  async function fetchPreview(
    input: RequestInfo | URL,
    init?: RequestInit,
  ): Promise<Response> {
    const url = new URL(
      input instanceof Request ? input.url : String(input),
      "http://synthetic.invalid",
    );
    const path = decodeURIComponent(url.pathname);
    const method = (init?.method ?? "GET").toUpperCase();
    requests.push({ method, path });
    if (!path.startsWith("/api/"))
      return json(403, { error: "synthetic_preview_network_disabled" });
    if (init?.signal?.aborted) throw new DOMException("Aborted", "AbortError");
    if (latency)
      await new Promise<void>((resolve, reject) => {
        const signal = init?.signal;
        const aborted = () => {
          clearTimeout(timer);
          signal?.removeEventListener("abort", aborted);
          reject(new DOMException("Aborted", "AbortError"));
        };
        const timer = setTimeout(() => {
          signal?.removeEventListener("abort", aborted);
          resolve();
        }, latency);
        signal?.addEventListener("abort", aborted, { once: true });
      });
    const body = typeof init?.body === "string" ? JSON.parse(init.body) : {};
    if (
      failNextReport &&
      method === "POST" &&
      (path === "/api/ask/feedback" ||
        /\/goals\/[^/]+\/(gap\/clarifications|expectations\/[^/]+\/observations)$/.test(
          path,
        ))
    ) {
      failNextReport = false;
      return json(503, { error: "synthetic_report_save_failure" });
    }
    if (path === "/api/session") {
      if (method === "DELETE") authenticated = false;
      if (method === "POST") authenticated = true;
      return authenticated
        ? json(method === "POST" ? 201 : 200, {
            authenticated: true,
            schema_version: "product-browser-session-v1",
            session_context: "synthetic-context",
            context_required: false,
            release_id: null,
            identity: {
              tenant_id: "synthetic",
              principal_id: founder,
              actor_object_id: founder,
              policy_revision: "1",
            },
            capability_provider_options: [],
            csrf_token: "synthetic-session",
            actor_object_id: founder,
            operations,
            goal_owner_options: [{ object_id: "rook", name: "Rook Systems" }],
          })
        : method === "DELETE"
          ? json(200, { authenticated: false })
          : json(401, { error: "authentication_required" });
    }
    if (!authenticated) return json(401, { error: "authentication_required" });
    if (path === "/api/events")
      return new Response(
        `retry: 15000\nevent: invalidate\ndata: ${JSON.stringify({ publication_sequence: `synthetic-${revision}` })}\n\n`,
        { headers: { "Content-Type": "text/event-stream" } },
      );
    if (path === "/api/company/personal-goals")
      return personalFailure
        ? json(503, { error: "synthetic_personal_read_failure" })
        : json(200, personalRead(incomplete));
    if (founderHandoff && path === "/api/work/context")
      return json(200, {
        actor_object_id: founder,
        provider_object_id: "rook",
        workspace_ids: [],
      });
    if (founderHandoff && path === "/api/work")
      return json(200, { items: [], next_cursor: null });
    if (path === "/api/work/replies/latest" && method === "GET")
      return json(200, { handoff: null });
    if (founderHandoff && path === "/api/work/assignments") {
      const goal = url.searchParams.get("goal_id");
      const item = retentionWork?.assignment;
      return json(200, {
        items: item && (!goal || goal === item.goal_id) ? [item] : [],
        next_cursor: null,
      });
    }
    if (
      founderHandoff &&
      retentionWork &&
      path === `/api/work/assignments/${retentionWork.assignment.assignment_id}`
    )
      return json(200, retentionWork);
    if (founderHandoff && path.startsWith("/api/ask/") && method === "GET") {
      const reply = startReplies.get(path.slice("/api/ask/".length));
      if (reply) return json(200, reply);
    }
    if (path === "/api/company/assessment-coverage")
      return json(200, personal(data, incomplete).core?.assessment_coverage);
    if (
      path === "/api/company/cards" ||
      (path === "/api/goals" && method === "GET")
    ) {
      const projection = company(data);
      const q = (url.searchParams.get("q") ?? "").toLowerCase();
      const found = projection.goal_index.goals.filter(
        (g) =>
          g.desired_state.toLowerCase().includes(q) &&
          (!url.searchParams.get("pinned") || data.pins.includes(g.goal_id)),
      );
      const offset = Number(url.searchParams.get("cursor") ?? "0");
      const limit = Number(url.searchParams.get("limit") ?? "20");
      const page = found.slice(offset, offset + limit);
      const cursor =
        offset + limit < found.length ? String(offset + limit) : null;
      if (path === "/api/goals")
        return json(200, { goals: page, next_cursor: cursor });
      return json(200, {
        ...projection,
        goal_index: { goals: page, next_cursor: cursor },
        goal_gaps: projection.goal_gaps?.filter((g) =>
          page.some((p) => p.goal_id === g.goal_id),
        ),
        review_queue: {
          items: projection.review_queue.items.filter((i) =>
            page.some((p) => p.goal_id === i.goal.goal_id),
          ),
          next_cursor: cursor,
        },
      });
    }
    if (path === "/api/company/context") return json(200, stateContext());
    if (path === "/api/goals" && method === "POST") {
      if (!body.desired_state?.trim() || body.owner_object_id !== "rook")
        return json(400, { error: "invalid_goal_request" });
      const id = `synthetic-added-${data.goals.length}`;
      const goal = {
        ...data.goals[0],
        goal_id: id,
        version_id: `${id}-v1`,
        desired_state: body.desired_state,
        owner_object_id: body.owner_object_id,
        source_evidence_ids: [],
        grounded_object_ids: [],
        contextual_object_ids: [],
        updated_at: scenarioDate,
      };
      data.goals.push(goal);
      data.focuses[id] = {
        ...data.focuses.company,
        goal,
        gap: {
          ...data.focuses.company.gap,
          goal_version_id: goal.version_id,
          conditions: [],
        },
        history: [],
        graph: { relations: [], routes: [] },
        latest_next: null,
      };
      changed();
      return json(201, { goal, evidence_id: `${id}-declaration` });
    }
    if (path === "/api/waiting-on-you")
      return json(200, { items: waiting(data) });
    if (path.startsWith("/api/evidence/")) {
      const source = data.evidence[path.slice("/api/evidence/".length)];
      return source
        ? json(200, source)
        : json(404, { error: "source_not_found" });
    }
    if (path === "/api/ask/feedback" && method === "POST") {
      if (!operations.feedback) return json(403, { error: "feedback_denied" });
      const prior = feedbackCommands.get(body.command_id);
      if (prior && prior.body !== JSON.stringify(body))
        return json(409, { error: "feedback_conflict" });
      const goal = body.goal_id && data.focuses[body.goal_id]?.goal;
      if (
        !prior &&
        body.goal_id &&
        (!goal || goal.version_id !== body.goal_version_id)
      )
        return json(409, { error: "feedback_conflict" });
      if (!body.text?.trim())
        return json(400, { error: "invalid_feedback_request" });
      const evidenceId =
        prior?.evidenceId ?? `synthetic-feedback-${body.command_id}`;
      if (!prior) {
        data.evidence[evidenceId] = {
          evidence_id: evidenceId,
          kind: "event",
          content: `SYNTHETIC HUMAN REPORT · Alex Morgan\n${body.text}${body.context ? `\n\nQuoted reading context (not independently verified):\n${body.context}` : ""}`,
          source_locator: `preview://feedback/${evidenceId}`,
          source_item_key: evidenceId,
          source_created_at: scenarioDate,
          recorded_at: scenarioDate,
        };
        feedbackCommands.set(body.command_id, {
          body: JSON.stringify(body),
          evidenceId,
        });
        changed();
      }
      return json(prior ? 200 : 201, {
        evidence_id: evidenceId,
        replayed: Boolean(prior),
        status: "saved_for_processing",
      });
    }
    if (path === "/api/ask/follow-up-drafts") {
      if (method === "GET")
        return json(200, { drafts: [...privateWriting.values()] });
      const existing = privateWriting.get(body.key);
      if ((existing?.revision ?? 0) !== body.revision)
        return json(409, { error: "draft_changed" });
      const revision = body.revision + 1;
      privateWriting.set(body.key, { ...body, revision });
      return json(200, { revision });
    }
    if (path === "/api/ask/threads/draft" && method === "POST") {
      const existing = askThreads.get(body.thread_id);
      if (existing && existing.draft_revision !== body.revision)
        return json(409, { error: "draft_changed" });
      const view: import("../api/client").AskThreadView = existing ?? {
        thread_id: body.thread_id,
        goal_id: body.goal_id ?? null,
        title: "",
        updated_at: new Date().toISOString(),
        draft: "",
        draft_revision: 0,
        messages: [],
      };
      view.draft = body.draft;
      view.draft_context = body.context ?? null;
      view.draft_revision++;
      view.updated_at = new Date().toISOString();
      askThreads.set(view.thread_id, view);
      return json(200, { draft_revision: view.draft_revision });
    }
    if (path === "/api/ask/threads" && method === "GET")
      return json(200, {
        threads: [...askThreads.values()]
          .filter(
            (t) => t.goal_id === (url.searchParams.get("goal_id") ?? null),
          )
          .reverse()
          .map((t) => ({ ...t, has_draft: Boolean(t.draft) })),
        next_cursor: null,
      });
    if (path.startsWith("/api/ask/threads/") && method === "GET") {
      const view = askThreads.get(decodeURIComponent(path.split("/").at(-1)!));
      return view
        ? json(
            200,
            url.searchParams.get("draft") === "1"
              ? {
                  ...view,
                  messages: [],
                  latest_request_id: view.messages.at(-1)?.conversation_id,
                  latest_request_status: view.messages.at(-1)?.status,
                }
              : view,
          )
        : json(403, { error: "navigation_denied" });
    }
    if (path === "/api/ask" && method === "POST") {
      const query = String(body.question ?? "");
      const text = String(body.message_text ?? query).toLowerCase();
      const goalId =
        body.goal_id ??
        data.goals.find((g) => text.includes(g.goal_id))?.goal_id;
      if (
        founderHandoff &&
        goalId === "retention" &&
        body.message_text === "Complete this goal."
      ) {
        if (body.goal_version_id !== data.focuses.retention.goal.version_id)
          return json(409, { error: "goal_changed" });
        const pursuit: NonNullable<AskResponse["goal_pursuit"]> = {
          pursuit_id: "goal-pursuit:synthetic-retention",
          goal_id: goalId,
          goal_version: body.goal_version_id,
          version: 1,
          status: "active",
          phase: "assess",
          work_id: null,
          wait_reason: null,
          message: null,
        };
        retentionWork ??= {
          assignment: {
            ...pursuit,
            assignment_id: pursuit.pursuit_id,
            title: data.focuses.retention.goal.desired_state,
            instruction: body.message_text,
            current_goal: true,
          },
          earlier_runs: [],
          jobs: [],
          active_work_id: null,
          decision_id: null,
          baseline: null,
          observation: null,
          history_limited: false,
        };
        const answer: AskResponse = {
          conversation_id: `product-ask:${body.request_id}`,
          mode: "work",
          query,
          goal_id: goalId,
          message_receipt: { goal_pursuit: pursuit },
        };
        startReplies.set(answer.conversation_id, answer);
        return json(200, answer);
      }
      const result = {
        conversation_id:
          body.thread_id && body.request_id
            ? `product-ask:${body.request_id}`
            : `synthetic-${requests.length}`,
        query: String(body.message_text ?? query),
        goal_id: goalId ?? null,
      };
      const respond = (answer: AskResponse) => {
        answer.status ??= "completed";
        answer.requested_at ??= new Date().toISOString();
        if (body.thread_id) {
          const view: import("../api/client").AskThreadView = askThreads.get(
            body.thread_id,
          ) ?? {
            thread_id: body.thread_id,
            goal_id: body.goal_id ?? null,
            title: answer.query.slice(0, 140),
            updated_at: new Date().toISOString(),
            draft: "",
            draft_revision: 0,
            messages: [],
          };
          answer.thread_id = body.thread_id;
          if (
            !view.messages.some(
              (m) => m.conversation_id === answer.conversation_id,
            )
          )
            view.messages.push(answer);
          view.title ||= answer.query.slice(0, 140);
          view.updated_at = new Date().toISOString();
          askThreads.set(view.thread_id, view);
        }
        return json(200, answer);
      };
      const requestsFor = (id: string) => {
        const { goal, gap } = data.focuses[id];
        return personalInterventions(goal, gap, founder).filter(
          (item) =>
            item.kind !== "confirm" ||
            !goalReplies(
              new Map(),
              goal,
              gap,
              replyRequestKey(item.conditionId, item.interventionIndex),
            ).complete,
        );
      };
      const decisionsFor = (id: string) =>
        waiting(data).filter((item) => item.blocking_goal_ids.includes(id));
      // Mirror the existing typed modes so the real navigation/confirmation UI
      // is exercised. Free-text answers below remain explicitly authored.
      if (body.mode === "navigate") {
        if (!goalId || !data.focuses[goalId])
          return json(422, { error: "navigation_unavailable" });
        return respond({
          ...result,
          mode: "navigate",
          visual_result: { type: "goal_focus", goal_id: goalId },
        });
      }
      const normalized = text.replace(/[^a-z0-9]+/g, " ").trim();
      const attentionIntent = [
        "what needs attention",
        "what needs my attention",
        "show what needs attention",
        "show me what needs attention",
        "which goals need attention",
      ].includes(normalized);
      const changeIntent = [
        "what changed",
        "what has changed",
        "show changes",
        "show me changes",
        "show recent changes",
      ].includes(normalized);
      if (
        body.mode === "visual_query" ||
        ((body.mode === "auto" || !body.mode) &&
          (attentionIntent || changeIntent))
      ) {
        const projection = company(data);
        return respond({
          ...result,
          mode: "visual_query",
          visual_result:
            body.visual_type === "goal_attention" || attentionIntent
              ? {
                  type: "goal_attention",
                  goal_ids: [
                    ...new Set([
                      ...(personal(data, incomplete)
                        .core?.items.filter(
                          (item) => requestsFor(item.goal.goal_id).length > 0,
                        )
                        .map((item) => item.goal.goal_id) ?? []),
                      ...waiting(data).flatMap(
                        (item) => item.blocking_goal_ids,
                      ),
                    ]),
                  ],
                  emphasis_goal_ids: [],
                  goals: data.goals.map((goal) => ({
                    goal_id: goal.goal_id,
                    title: goal.desired_state,
                  })),
                  coverage:
                    "Saved personal interventions in the authored synthetic scenario.",
                  complete: !incomplete,
                  next_cursor: null,
                }
              : {
                  type: "model_diff",
                  coverage:
                    "Saved goal record changes in the authored synthetic scenario.",
                  complete: true,
                  next_cursor: null,
                  changes: projection.material_changes.filter(
                    (change) => !goalId || change.goal_id === goalId,
                  ),
                },
        });
      }
      if (body.mode === "action") {
        const focus = goalId ? data.focuses[goalId] : undefined;
        if (!focus || !body.action)
          return json(422, { error: "action_unavailable" });
        const action =
          body.action.type === "set_goal_pin"
            ? {
                type: "set_goal_pin" as const,
                pinned: Boolean(body.action.pinned),
              }
            : body.action.type === "refresh_goal_next" &&
                focus.gap.assessment_id
              ? {
                  type: "refresh_goal_next" as const,
                  gap_assessment_id: focus.gap.assessment_id,
                }
              : null;
        if (!action) return json(422, { error: "action_unavailable" });
        return respond({
          ...result,
          mode: "action",
          proposed_action: {
            ...action,
            goal_id: goalId,
            goal_version_id: focus.goal.version_id,
            confirmation_required: true,
          },
        });
      }
      const ids =
        goalId && data.focuses[goalId]
          ? [goalId]
          : /attention|need|unblock|first|blocked|priority/.test(text)
            ? data.goals
                .filter(
                  (goal) =>
                    requestsFor(goal.goal_id).length ||
                    decisionsFor(goal.goal_id).length,
                )
                .map((goal) => goal.goal_id)
            : [];
      const segments = ids.map((id) => {
        const focus = data.focuses[id];
        const parts = [
          ...decisionsFor(id).map((item) => item.title),
          ...requestsFor(id).map((item) => item.action),
        ];
        const recorded = focus.decision_updates?.filter(
          (update) =>
            focus.gap.assessed_at &&
            update.committed_at > focus.gap.assessed_at,
        );
        return {
          text: `${focus.goal.desired_state.replace(/[.!?]+$/, "")}. ${parts.length ? parts.map((part) => (/[.!?]$/.test(part) ? part : `${part}.`)).join(" ") : "No open request for you is recorded in this synthetic view."}${recorded?.length ? " Your choice is recorded; the assessment predates that choice and needs updating." : ""}`,
          factual: true,
          citations: focus.gap.answer?.segments[0].citations ?? [],
        };
      });
      const answer: AskResponse = {
        ...result,
        mode: "quick_answer",
        answer: segments.length
          ? segments.map((s) => s.text).join("\n\n")
          : "This synthetic preview has no authored answer for that question. Try “What needs my attention first?” or ask from a goal. No model call was made.",
        segments,
        replayed: false,
      };
      return respond(answer);
    }
    const decisionMatch = path.match(/^\/api\/decisions\/([^/]+)(\/commit)?$/);
    if (decisionMatch) {
      const decision = data.decisions.find(
        (d) => d.decision_id === decisionMatch[1],
      );
      if (!decision) return json(404, { error: "decision_not_found" });
      if (decisionMatch[2] && method === "POST") {
        if (
          body.expected_version !== decision.version ||
          decision.status !== "open"
        )
          return json(409, { error: "decision_conflict" });
        if (
          !decision.options.some((o) => o.option_id === body.chosen_option_id)
        )
          return json(400, { error: "invalid_option" });
        decision.status = "committed";
        decision.chosen_option_id = body.chosen_option_id;
        decision.version++;
        for (const id of decision.related_goal_ids) {
          const focus = data.focuses[id];
          if (focus)
            focus.decision_updates = [
              ...(focus.decision_updates ?? []).filter(
                (u) => u.decision_id !== decision.decision_id,
              ),
              {
                goal_id: id,
                decision_id: decision.decision_id,
                question: decision.question,
                chosen_option_id: decision.chosen_option_id!,
                choice: decision.options.find(
                  (o) => o.option_id === decision.chosen_option_id,
                )!.description,
                committed_at: "2026-10-17T10:00:00Z",
                evidence_id: `synthetic-choice-${decision.decision_id}`,
              },
            ];
        }
        changed();
        // Recording a choice does not manufacture a new assessment or completed goal.
      }
      return json(200, decision);
    }
    const goalMatch = path.match(/^\/api\/goals\/([^/]+)\/(.+)$/);
    if (goalMatch) {
      const [, id, action] = goalMatch;
      const focus = data.focuses[id];
      if (!focus) return json(404, { error: "goal_not_found" });
      if (action === "focus") return json(200, focus);
      if (action === "context") return json(200, stateContext(id));
      if (action === "expectations")
        return json(200, {
          items: outcomes[id] ?? [],
          next_cursor: null,
          complete: true,
        });
      if (action === "revise" && method === "POST") {
        if (body.expected_version_id !== focus.goal.version_id)
          return json(409, { error: "goal_gap_conflict" });
        focus.history.unshift(structuredClone(focus.goal));
        focus.goal.desired_state = body.desired_state;
        focus.goal.version_id = `${id}-v${focus.history.length + 1}`;
        focus.gap.freshness = "stale";
        changed();
        return json(201, { goal: focus.goal, evidence_id: `${id}-revision` });
      }
      if (action === "gap/clarifications" && method === "POST") {
        if (
          body.assessment_id !== focus.gap.assessment_id ||
          body.goal_version_id !== focus.goal.version_id
        )
          return json(409, { error: "goal_gap_conflict" });
        const questions = focus.gap.inquiry_admission?.questions ?? [];
        if (
          !questions.some((q) => q.investigation_id === body.question_id) ||
          !body.response_text?.trim()
        )
          return json(400, { error: "invalid_gap_request" });
        const eid = `synthetic-report-${body.command_id}`;
        data.evidence[eid] = {
          evidence_id: eid,
          kind: "document",
          content: `SYNTHETIC HUMAN REPORT · Alex Morgan\n${body.response_text}`,
          source_locator: `preview://reports/${eid}`,
          source_item_key: eid,
          source_created_at: scenarioDate,
          recorded_at: scenarioDate,
        };
        focus.gap.clarification_replies = [
          ...(focus.gap.clarification_replies ?? []).filter(
            (reply) => reply.question_id !== body.question_id,
          ),
          {
            evidence_id: eid,
            actor_object_id: founder,
            question_id: body.question_id,
            text: body.response_text,
            reported_at: scenarioDate,
            request_key: body.request_key ?? null,
          },
        ];
        // Native feedback changes coverage; the saved assessment is now historical.
        focus.gap.freshness = "stale";
        changed();
        return json(201, { evidence_id: eid });
      }
      const observation = action.match(/^expectations\/([^/]+)\/observations$/);
      if (observation && method === "GET") {
        const items = reports[observation[1]] ?? [];
        const offset = Number(url.searchParams.get("cursor") ?? 0);
        const limit = Number(url.searchParams.get("limit") ?? 20);
        return json(200, {
          items: items.slice(offset, offset + limit),
          next_cursor:
            offset + limit < items.length ? String(offset + limit) : null,
          complete: offset + limit >= items.length,
        });
      }
      if (observation && method === "POST") {
        const item = outcomes[id]?.find(
          (x) => x.expectation.expectation_id === observation[1],
        );
        if (!item) return json(404, { error: "not_found" });
        if (body.expected_assessment_id !== item.latest_assessment_id)
          return json(409, { error: "goal_gap_conflict" });
        const eid = `synthetic-observation-${body.command_id}`;
        data.evidence[eid] = {
          evidence_id: eid,
          kind: "document",
          content: `SYNTHETIC HUMAN OBSERVATION\n${body.text}`,
          source_locator: `preview://reports/${eid}`,
          source_item_key: eid,
          source_created_at: scenarioDate,
          recorded_at: scenarioDate,
        };
        reports[observation[1]] = [
          {
            evidence_id: eid,
            text: body.text,
            reported_at: scenarioDate,
            author_name: "Alex Morgan",
            corrects_evidence_id: body.corrects_evidence_id ?? null,
            can_correct: true,
          },
          ...(reports[observation[1]] ?? []).filter(
            (report) => report.evidence_id !== eid,
          ),
        ];
        changed();
        return json(201, { evidence_id: eid });
      }
      if (action === "home-preference" && method === "PUT") {
        data.pins = data.pins.filter((g) => g !== id);
        if (body.pinned) data.pins.push(id);
        changed();
        return json(200, { goal_id: id, pinned: Boolean(body.pinned) });
      }
      if (action === "next/resolve" && method === "POST")
        return focus.latest_next
          ? json(200, focus.latest_next)
          : json(409, { error: "synthetic_next_not_authored" });
      if (
        action.endsWith("/accept") &&
        method === "POST" &&
        focus.latest_next
      ) {
        if (body.proposal_digest !== focus.latest_next.proposal_digest)
          return json(409, { error: "next_conflict" });
        focus.latest_next.acceptance = {
          command_id: body.command_id,
          status:
            focus.latest_next.answer?.goal_next?.recommendation?.type ===
            "question"
              ? focus.latest_next.answer.goal_next.recommendation.purpose ===
                "owner_choice"
                ? "owner_choice"
                : "inquiry"
              : "recommendation_only",
        };
        changed();
        return json(200, focus.latest_next);
      }
      if (action === "brief/refresh")
        return json(403, {
          error: "synthetic_preview_has_no_assessment_worker",
        });
    }
    if (path.startsWith("/api/notifications/") && path.endsWith("/read")) {
      const id = path.slice("/api/notifications/".length, -"/read".length);
      data.readUpdates.push(id);
      return json(200, { notification_id: id, unread: false });
    }
    if (path === "/api/scenarios") return json(200, scenarios);
    const scenarioMatch = path.match(
      /^\/api\/scenarios\/([^/]+)\/(comparison|accept|reject)$/,
    );
    if (scenarioMatch) {
      const scenario = scenarios.find(
        (s) => s.scenario_id === scenarioMatch[1],
      );
      if (!scenario) return json(404, { error: "not_found" });
      if (scenarioMatch[2] === "comparison")
        return json(200, {
          comparison: {
            scenario,
            routes: [
              {
                expected_version: 0,
                current: null,
                proposed: {
                  route_id: "synthetic-atlas-route",
                  parent_goal_id: "growth",
                  description: "Limited-launch exception review",
                  rationale:
                    "Review the available route before setting a launch date.",
                  status: "active",
                  requirement_goal_ids: ["atlas"],
                  version: 0,
                },
              },
            ],
            affected_goal_ids: ["atlas"],
          },
          impacts: [{ goal_id: "atlas", gap: data.focuses.atlas.gap }],
        });
      if (body.expected_version !== scenario.version)
        return json(409, { error: "scenario_conflict" });
      scenario.status = scenarioMatch[2] === "accept" ? "accepted" : "rejected";
      scenario.version++;
      scenario.allowed_actions = [];
      changed();
      return json(200, scenario);
    }
    if (path === "/api/delegations") return json(200, { items: delegations });
    const delegationMatch = path.match(
      /^\/api\/delegations\/([^/]+)\/(accept|revoke)$/,
    );
    if (delegationMatch) {
      const d = delegations.find((d) => d.delegation_id === delegationMatch[1]);
      if (!d) return json(404, { error: "not_found" });
      if (body.expected_version !== d.version)
        return json(409, { error: "delegation_conflict" });
      d.status = delegationMatch[2] === "accept" ? "accepted" : "revoked";
      d.version++;
      d.allowed_actions = [];
      changed();
      return json(200, d);
    }
    return json(501, { error: "not_implemented_in_synthetic_preview" });
  }
  return {
    fetch: fetchPreview,
    data,
    requests,
    changed,
    sequence: () => `synthetic-${revision}`,
    subscribe: (listener: (sequence: string) => void) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    failPersonal: (value: boolean) => {
      personalFailure = value;
    },
    incomplete: (value: boolean) => {
      incomplete = value;
    },
    delay: (value: number) => {
      latency = value;
    },
    failNextReport: () => {
      failNextReport = true;
    },
    changeDecision: () => {
      data.decisions[0].version++;
    },
    resolveAcme: () => {
      const focus = data.focuses.acme;
      const id = "synthetic-acme-resolved";
      const source: EvidenceSource = {
        evidence_id: id,
        content:
          "SYNTHETIC LATER EVIDENCE · October 20\nMaya: Alex reviewed the commitments with me. The sponsor accepted the recovery plan and Acme signed the renewal. I own ongoing delivery. No further action is requested from Alex.",
        kind: "document",
        source_locator: "preview://rook/acme-renewed",
        source_item_key: id,
        source_created_at: "2026-10-20T16:00:00Z",
        recorded_at: "2026-10-20T16:00:00Z",
      };
      data.evidence[id] = source;
      focus.gap = {
        ...focus.gap,
        assessment_id: "acme-assessment-2",
        assessed_at: source.recorded_at,
        text: "Acme signed the renewal after Alex’s commitment review. Maya owns delivery; no further founder intervention is recorded.",
        brief: {
          title: focus.goal.desired_state,
          position:
            "Acme has renewed. Maya owns delivery; your requested intervention is complete.",
          evidence_ids: [id],
        },
        conditions: focus.gap.conditions.map((c) => ({
          ...c,
          status: "satisfied",
          interventions: [],
          evidence_ids: [id],
        })),
        answer: {
          segments: [
            {
              text: "Acme has signed the renewal.",
              factual: true,
              citations: [
                {
                  evidence_id: id,
                  source_locator: source.source_locator,
                  document_title: "Acme renewal confirmation",
                },
              ],
            },
          ],
        },
      };
      focus.goal.last_supported_at = source.source_created_at;
      focus.latest_next = null;
      data.materialChanges = data.materialChanges.filter(
        (change) => change.change_id !== "acme-renewed",
      );
      data.materialChanges.unshift({
        change_id: "acme-renewed",
        goal_id: "acme",
        summary:
          "Acme signed its renewal after Alex’s commitment review. Maya owns ongoing delivery; the founder intervention is complete.",
        occurred_at: source.recorded_at!,
        unread: true,
      });
    },
    scenarioDate,
  };
}
