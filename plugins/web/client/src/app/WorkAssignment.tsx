import { ArtifactDownload } from "./ArtifactDownload";
import { useCallback, useRef, useState, type ReactNode, type Ref } from "react";
import {
  useInfiniteQuery,
  useIsMutating,
  useMutation,
  useQuery,
  useQueries,
  useQueryClient,
} from "@tanstack/react-query";
import { api, ApiError, pendingAskRequest } from "../api/client";
import {
  workApi,
  type ArtifactRef,
  type Assignment,
  type AssignmentDetail,
  type AssignmentObservation,
} from "../api/work";
import type {
  DecisionVersion,
  GoalPursuitProjection,
  WorkFrame,
} from "../model";
import { WorkReceipt, WorkResult } from "./WorkReceipt";
import { useGoalDraft } from "./GoalDrafts";
import {
  useDecision,
  useOperation,
  useSession,
  useWaiting,
} from "./useProductData";
import { useUI } from "../state/ui";
import { GoalReadingPoints } from "./GoalReadingPoints";
import { ProductIcon } from "./ProductIcon";
import {
  cloudWatchReading,
  describeWorkStep,
  workToolTitle,
} from "./workStepReceipt";
import {
  planInputName,
  planInputValue,
  plannedToolName,
  readPlannedStep,
  type PlannedWorkStep,
} from "./workStepPlan";
import {
  artifactKey,
  resultData,
  shortWorkTitle,
  verificationResults,
  workArtifacts,
  workPlanProgress,
  workTitle,
  workValueAt,
} from "./workPresentation";
import {
  DecisionTextPreview,
  ExactDecisionReview,
  parseObject,
  decisionTitle,
  readExactDecision,
} from "./ExactDecisionReview";

export const isAssignment = (id?: string) =>
  Boolean(id?.startsWith("goal-pursuit:"));

const phases: Record<GoalPursuitProjection["phase"], string> = {
  assess: "Assessing the goal",
  select: "Choosing the next step",
  handoff: "Preparing the work",
  execute: "Doing the work",
  observe: "Checking the result",
  verify: "Verifying the saved result",
  reassess: "Reassessing the goal",
  close: "Recording goal completion",
};

export function assignmentStatus(assignment: Assignment) {
  switch (assignment.next_action) {
    case "external_reply":
      return "Waiting for a reply";
    case "approval":
      return "Waiting for approval";
    case "apply_approved_change":
      return "Approval recorded";
    case "resume_verification":
      return "Verification interrupted";
  }
  switch (assignment.status) {
    case "active":
      return phases[assignment.phase];
    case "achieved":
      return "Goal achieved";
    case "needs_attention":
      return "Needs attention";
    case "paused":
      return "Paused";
    case "cancelled":
      return "Stopped";
    case "waiting":
      switch (assignment.wait_reason) {
        case "owner_choice":
          return "Waiting for a decision";
        case "goal":
        case "reused_goal":
          return "Waiting on another goal";
        case "observation":
          return "Waiting for new evidence";
        case "no_supported_next":
          return "Waiting for new evidence or a supported next step";
        default:
          return "Waiting";
      }
  }
}

export function assessmentStopped(assignment: Assignment) {
  return (
    assignment.phase === "assess" &&
    assignment.status === "needs_attention" &&
    !assignment.next_action &&
    [
      "CodexCliProtocolError",
      "CodexCliTimeout",
      "provider_call_failed",
    ].includes(assignment.wait_reason ?? "")
  );
}

const assignmentBlockers: Record<string, string> = {
  no_supported_next:
    "Provide a current result for what remains, or connect a tool that can verify it.",
  goal_achievement_evidence_missing:
    "The work is recorded. Fyralis needs an independent result that shows whether it met the goal. When that result is available, reassess the goal here.",
  pursuit_deadline:
    "This run ran out of time for the next model request. A new authorized run can continue from the saved progress.",
  pursuit_model_limit:
    "This run used its model allowance. Continuing requires a new authorization.",
  pursuit_tool_limit:
    "This run used its tool allowance. Continuing with tools requires a new authorization.",
  pursuit_unsettled:
    "Usage for a previous model request is still unknown. The hold stays in place while usage is reconciled.",
  unknown_model_usage:
    "Usage for a previous model request is still unknown. The hold stays in place while usage is reconciled.",
  provider_call_failed:
    "The model request failed. Review the saved progress before continuing.",
  CodexCliProtocolError:
    "Fyralis couldn’t validate the model’s response for this step.",
  CodexCliTimeout:
    "The model took too long to respond. The assignment’s saved progress is still available.",
};

export function useAssignments(enabled: boolean, goal?: string) {
  const session = useSession();
  return useInfiniteQuery({
    queryKey: ["assignments", session.data?.actor_object_id, goal],
    enabled:
      enabled && !session.isError && Boolean(session.data?.operations?.work),
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) => workApi.assignments(goal, pageParam),
    getNextPageParam: (page) => page.next_cursor ?? undefined,
    refetchInterval: 5000,
    retry: false,
  });
}

export function useAssignment(
  id: string | undefined,
  trackProgress = false,
  enabled = true,
) {
  const session = useSession();
  const query = useQuery({
    queryKey: ["assignment", session.data?.actor_object_id, id],
    queryFn: () => workApi.assignment(id!),
    enabled: enabled && Boolean(id) && session.isSuccess,
    refetchInterval: enabled && trackProgress ? 3000 : false,
    retry: false,
  });
  return session.isError
    ? { ...query, data: undefined, isError: true, refetch: session.refetch }
    : query;
}

export function AchievedGoalResult({
  goalId,
  reason,
  onOpenWork,
}: {
  goalId: string;
  reason?: string;
  onOpenWork?: (id: string) => void;
}) {
  const assignments = useAssignments(Boolean(onOpenWork), goalId);
  const completed = assignments.isError
    ? undefined
    : assignments.data?.pages
        .flatMap((page) => page.items)
        .find((item) => item.current_goal && item.status === "achieved");
  const result = useAssignment(
    onOpenWork ? completed?.assignment_id : undefined,
  );
  const detail =
    !result.isError &&
    result.data?.assignment.goal_id === goalId &&
    result.data.assignment.current_goal &&
    result.data.assignment.status === "achieved"
      ? result.data
      : undefined;
  return (
    <>
      <GoalReadingPoints
        className="brief-answer"
        text={
          detail?.observation?.finding ??
          reason ??
          "This outcome is recorded as achieved."
        }
      />
      {detail?.baseline &&
        detail.observation &&
        detail.baseline.finding !== detail.observation.finding && (
          <details className="goal-completion-before">
            <summary>Where it started</summary>
            <GoalReadingPoints text={detail.baseline.finding} />
          </details>
        )}
      {completed?.instruction && (
        <details className="goal-completion-before">
          <summary>Original assignment</summary>
          <GoalReadingPoints text={completed.instruction} />
        </details>
      )}
      {completed && onOpenWork && (
        <button
          className="brief-primary"
          onClick={() => onOpenWork(completed.assignment_id)}
        >
          Open completed work
        </button>
      )}
    </>
  );
}

export function GoalAssignments({
  goalId,
  onOpenWork,
  historical = false,
  startVersion,
}: {
  goalId: string;
  onOpenWork: (id: string) => void;
  historical?: boolean;
  startVersion?: string;
}) {
  const canWork = useOperation("work");
  const assignments = useAssignments(canWork, goalId);
  const items = assignments.data?.pages.flatMap((page) => page.items) ?? [];
  const current = historical
    ? undefined
    : items.find((item) => item.current_goal);
  if (!canWork) return null;
  if (!historical && assignments.isPending)
    return (
      <p className="brief-scope-note" role="status">
        Checking work for this goal…
      </p>
    );
  if (assignments.isError)
    return (
      <p role="status">
        Assignments unavailable.{" "}
        <button onClick={() => void assignments.refetch()}>
          Retry assignments
        </button>
      </p>
    );
  const showHandoff = Boolean(
    startVersion && assignments.isSuccess && !assignments.hasNextPage,
  );
  if (!items.length && !assignments.hasNextPage && !showHandoff) return null;
  const history = items.filter((item) => item !== current);
  const work = (
    <>
      {history.length > 0 && (
        <ul className="assignment-links">
          {history.map((assignment) => (
            <li key={assignment.assignment_id}>
              <button onClick={() => onOpenWork(assignment.assignment_id)}>
                <strong>{assignment.title}</strong>
                <span>{assignmentStatus(assignment)}</span>
              </button>
              {!assignment.current_goal && <small>Earlier goal version</small>}
            </li>
          ))}
        </ul>
      )}
      {assignments.hasNextPage && (
        <button
          disabled={assignments.isFetching}
          onClick={() => void assignments.fetchNextPage()}
        >
          More assignments
        </button>
      )}
    </>
  );
  return historical ? (
    <details className="goal-supporting-details">
      <summary>Work history</summary>
      {work}
    </details>
  ) : (
    <section
      className="goal-work-overview"
      data-current={Boolean(current)}
      aria-label="Work toward this goal"
    >
      {current ? (
        <GoalAssignmentProgress summary={current} onOpenWork={onOpenWork} />
      ) : showHandoff && startVersion ? (
        <StartGoalAssignment
          goalId={goalId}
          versionId={startVersion}
          onOpenWork={onOpenWork}
        />
      ) : (
        <h3>Work toward this goal</h3>
      )}
      {work}
    </section>
  );
}

function GoalAssignmentProgress({
  summary,
  onOpenWork,
}: {
  summary: Assignment;
  onOpenWork: (id: string) => void;
}) {
  const query = useAssignment(
    summary.assignment_id,
    summary.status !== "achieved" && summary.status !== "cancelled",
  );
  const saved = query.isError ? undefined : query.data;
  const candidate = saved?.assignment;
  const detail =
    candidate?.current_goal &&
    candidate.assignment_id === summary.assignment_id &&
    candidate.pursuit_id === summary.pursuit_id &&
    candidate.goal_id === summary.goal_id &&
    candidate.goal_version === summary.goal_version &&
    candidate.version >= summary.version
      ? saved
      : undefined;
  const assignment = detail?.assignment ?? summary;
  const status = assignmentStatus(assignment);
  const { currentAction } = readAssignmentProgress(assignment, detail);
  const blocker = savedAssignmentBlocker(assignment, detail);
  const stopped = assessmentStopped(assignment);
  return (
    <div className="goal-assignment-overview">
      <header>
        <h3>Work on this goal</h3>
        {status !== currentAction && (
          <p
            className="goal-assignment-state"
            data-blocked={blocker.length > 0}
            role="status"
          >
            {stopped ? "Assessment stopped" : status}
          </p>
        )}
      </header>
      <div
        className="goal-assignment-progress"
        aria-label="Assignment progress"
      >
        <section aria-label="Current step">
          <h4>Current step</h4>
          <p>{currentAction}</p>
        </section>
        {blocker.length > 0 && (
          <section aria-label="Blocker">
            <h4>Blocker</h4>
            {blocker.map((line) => (
              <p key={line}>{line}</p>
            ))}
          </section>
        )}
      </div>
      <button
        className="brief-primary"
        onClick={() => onOpenWork(assignment.assignment_id)}
      >
        Open work <ProductIcon name="forward" size={16} />
      </button>
    </div>
  );
}

function StartGoalAssignment({
  goalId,
  versionId,
  onOpenWork,
}: {
  goalId: string;
  versionId: string;
  onOpenWork: (id: string) => void;
}) {
  const scope = `goal-start:${goalId}:${versionId}`;
  const mutationKey = ["goal-start", goalId, versionId];
  const client = useQueryClient();
  const inFlight = useRef(false);
  const submitting = useIsMutating({ mutationKey, exact: true }) > 0;
  const start = useMutation({
    mutationKey,
    mutationFn: () => {
      const saved = pendingAskRequest(scope);
      const instruction = "Complete this goal.";
      return saved
        ? api.resumeAsk(saved, scope, false)
        : api.ask(
            instruction,
            goalId,
            "auto",
            { message_text: instruction, goal_version_id: versionId },
            scope,
            undefined,
            false,
          );
    },
    onSettled: () => {
      inFlight.current = false;
      void client.invalidateQueries({ queryKey: ["assignments"] });
    },
  });
  const result = start.data;
  const receipt = result?.goal_pursuit ?? result?.message_receipt?.goal_pursuit;
  const workId =
    receipt?.goal_id === goalId && receipt.goal_version === versionId
      ? receipt.pursuit_id
      : undefined;
  const saved = pendingAskRequest(scope);
  const noAccess =
    start.error instanceof ApiError && [401, 403].includes(start.error.status);
  const issue = start.isError
    ? noAccess
      ? "Work couldn’t be opened under your current access."
      : saved
        ? "The reply was interrupted. Check the original request to see whether work started."
        : "Fyralis couldn’t start work. Try again to request work on this goal."
    : result && !workId
      ? (result.message_receipt?.work_proposal?.message ??
        result.message_receipt?.action_message ??
        "Fyralis didn’t create an assignment. You can give more direction in Ask.")
      : undefined;
  return (
    <div className="goal-delegate">
      <div>
        <h3>{workId ? "Work on this goal" : "Hand this goal to Fyralis"}</h3>
        <p role={workId ? "status" : undefined}>
          {workId
            ? "Assignment received."
            : "Fyralis will plan what’s needed to achieve this goal. Follow progress and review any approvals in Work."}
        </p>
      </div>
      <button
        className="brief-primary"
        disabled={!workId && (submitting || noAccess)}
        onClick={() => {
          if (workId) return onOpenWork(workId);
          if (inFlight.current) return;
          inFlight.current = true;
          start.mutate();
        }}
      >
        {workId
          ? "Open work"
          : submitting
            ? "Starting work…"
            : saved
              ? "Check original request"
              : "Start work on this goal"}
      </button>
      {!workId && issue && (
        <p className="goal-delegate-message" role="alert">
          {issue}
        </p>
      )}
    </div>
  );
}

function Finding({
  label,
  observation,
  onOpenEvidence,
  showFinding = true,
}: {
  label: string;
  observation: AssignmentObservation;
  onOpenEvidence: (id: string) => void;
  showFinding?: boolean;
}) {
  return (
    <div className="assignment-finding">
      <h2>{label}</h2>
      {showFinding && <p>{observation.finding}</p>}
      <FindingSources
        ids={observation.evidence_ids}
        verificationIds={observation.verification_evidence_ids}
        onOpenEvidence={onOpenEvidence}
      />
    </div>
  );
}

function FindingSources({
  ids,
  verificationIds = [],
  onOpenEvidence,
  label = "Open source",
}: {
  ids: string[];
  verificationIds?: string[];
  onOpenEvidence: (id: string) => void;
  label?: string;
}) {
  return ids.map((id, index) => (
    <button key={id} className="work-quiet" onClick={() => onOpenEvidence(id)}>
      {verificationIds.includes(id)
        ? `Open independent readback${verificationIds.length > 1 ? ` ${verificationIds.indexOf(id) + 1}` : ""}`
        : `${label}${ids.length > 1 ? ` ${index + 1}` : ""}`}
    </button>
  ));
}

export function AssignmentDecision({ id }: { id: string }) {
  const canCommit = useOperation("decision_commit");
  const openDecision = useUI((state) => state.openDecision);
  const waiting = useWaiting(3000);
  return canCommit && waiting.data?.some((item) => item.item_id === id) ? (
    <button className="work-primary" onClick={() => openDecision(id)}>
      Review required approval
    </button>
  ) : waiting.isError ? (
    <p role="status">
      Approval availability could not be checked.{" "}
      <button onClick={() => void waiting.refetch()}>Check approval</button>
    </p>
  ) : (
    <p>Waiting for the authorized approver.</p>
  );
}

function PlanSection({
  label,
  children,
}: {
  label: string;
  children: ReactNode;
}) {
  return (
    <section className="assignment-milestone" aria-label={label}>
      <h2>{label}</h2>
      {children}
    </section>
  );
}

function PlanItem({
  title,
  description,
  followThrough,
  dependsOn,
  doneWhen,
  children,
}: {
  title: string;
  description?: string;
  followThrough?: string;
  dependsOn?: string;
  doneWhen?: string;
  children: ReactNode;
}) {
  return (
    <li>
      <details className="assignment-plan-item">
        <summary>
          <span>{title}</span>
          {description && (
            <span className="assignment-plan-description">{description}</span>
          )}
          {followThrough && (
            <span className="assignment-operation-next">{followThrough}</span>
          )}
          {dependsOn && (
            <span className="assignment-plan-fact">
              <strong>Depends on</strong>
              <span>{dependsOn}</span>
            </span>
          )}
          {doneWhen && (
            <span className="assignment-plan-fact">
              <strong>Done when</strong>
              <span>{doneWhen}</span>
            </span>
          )}
        </summary>
        <div className="assignment-plan-item-detail">{children}</div>
      </details>
    </li>
  );
}

function RemainingStep({
  work,
  step,
  change,
  nameStep,
  direction,
  revisedPlan,
}: {
  work?: WorkFrame;
  step: PlannedWorkStep;
  change?: NonNullable<ReturnType<typeof readExactDecision>>;
  nameStep: (key: string) => string;
  direction?: string;
  revisedPlan?: string;
}) {
  const action = planAction(step.action, direction);
  const plan = readPlannedStep(work, step);
  const tools = [...new Set(plan.tools.map(plannedToolName))];
  const title = nameStep(step.key);
  const toolDescription = tools.join(" · ");
  const dependencies = plan.dependsOn.map(nameStep);
  if (change || plan.approvalRequired)
    dependencies.push(
      change ? "Exact approval in Current" : "Exact approval for the change",
    );
  const binding = change?.binding;
  const proposal =
    binding &&
    binding.workId === work?.request.command_id &&
    plan.tools.some(
      (tool) =>
        tool.tool_id === binding.toolId && tool.version === binding.toolVersion,
    )
      ? change
      : undefined;
  const proposalInputs = proposal
    ? [
        ...(proposal.onboarding
          ? [
              ["Enterprise queue", proposal.onboarding.queue],
              ["Handover ready", proposal.onboarding.ready ? "Yes" : "No"],
            ]
          : []),
        ...(proposal.file ? [["File", proposal.file]] : []),
        ...(proposal.destination
          ? [["Destination", proposal.destination]]
          : []),
        ...(proposal.revision ? [["Revision", proposal.revision]] : []),
      ]
    : [];
  const hasInputs =
    proposalInputs.length > 0 ||
    plan.handoffs.length > 0 ||
    plan.constraints.length > 0 ||
    proposal?.body;

  return (
    <PlanItem
      title={title}
      description={
        change?.onboarding
          ? `Set the enterprise queue to ${change.onboarding.queue} and mark the handover ${change.onboarding.ready ? "ready" : "pending"}.`
          : (change?.consequence ??
            action.detail ??
            (toolDescription === title ? undefined : toolDescription))
      }
      dependsOn={
        dependencies.length
          ? dependencies.join(" · ")
          : "Can run independently in this plan."
      }
      doneWhen={plan.doneWhen}
    >
      {tools.length > 0 && (
        <p>
          <strong>Tools planned</strong> {tools.join(" · ")}
        </p>
      )}
      <div>
        <h3>Planned inputs</h3>
        {hasInputs ? (
          <>
            {proposalInputs.length > 0 && (
              <dl className="assignment-receipt-fields">
                {proposalInputs.map(([label, value]) => (
                  <div key={label}>
                    <dt>{label}</dt>
                    <dd>{value}</dd>
                  </div>
                ))}
              </dl>
            )}
            {proposal?.body && <DecisionTextPreview text={proposal.body} />}
            {(plan.handoffs.length > 0 || plan.constraints.length > 0) && (
              <ul className="assignment-plan-list">
                {plan.handoffs.map((handoff, index) => (
                  <li key={`handoff-${index}`}>
                    <strong>{planInputName(handoff.argument_pointer)}</strong>{" "}
                    from {nameStep(handoff.source_step)} for{" "}
                    {plannedToolName(handoff.target_tool)}
                    <code className="assignment-plan-technical">
                      {handoff.output_pointer || "/"} →{" "}
                      {handoff.argument_pointer || "/"}
                    </code>
                  </li>
                ))}
                {plan.constraints.map((constraint, index) => (
                  <li key={`fixed-${index}`}>
                    <strong>{planInputName(constraint.pointer)}</strong> for{" "}
                    {plannedToolName(constraint.tool)}
                    <span className="assignment-plan-technical">
                      {planInputValue(
                        constraint.pointer,
                        constraint.equals_json,
                      ) ?? "Fixed in the saved plan."}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </>
        ) : (
          <p>Input values will be resolved when the step is prepared.</p>
        )}
      </div>
      <div>
        <h3>Checks</h3>
        {plan.checks.length ? (
          <ul className="assignment-plan-list">
            {plan.checks.map((check) => (
              <li key={check.key}>
                {check.description}
                <span className="assignment-plan-technical">
                  {plannedToolName(check.tool)} ·{" "}
                  <code>
                    {check.pointer || "/"} = {check.equals_json}
                  </code>
                </span>
                {Boolean(check.resource_ids?.length) && (
                  <span className="assignment-plan-technical">
                    Checks {check.resource_ids?.join(", ")}
                  </span>
                )}
                {Boolean(check.depends_on_resource_ids?.length) && (
                  <span className="assignment-plan-technical">
                    Requires evidence from{" "}
                    {check.depends_on_resource_ids?.join(", ")}
                  </span>
                )}
              </li>
            ))}
          </ul>
        ) : (
          <p>{plan.doneWhen}</p>
        )}
      </div>
      {action.detail && revisedPlan && <p>{revisedPlan}</p>}
    </PlanItem>
  );
}

function recordedResult(results: WorkFrame["results"]) {
  const artifacts = workArtifacts({ results });
  const file = artifacts.outputs[0];
  if (file)
    return `Saved ${file.artifact_id} · revision ${file.logical_revision}.`;

  for (const result of results) {
    const data = resultData(result);
    const findings = Array.isArray(data?.findings) ? data.findings : [];
    const brief = [...findings, data?.finding, data?.summary, data?.text].find(
      (value): value is string =>
        typeof value === "string" &&
        value.trim().length > 0 &&
        value.trim().length <= 200 &&
        !value.trim().includes("\n"),
    );
    if (brief) return brief.trim();
  }

  const source = artifacts.sources[0];
  if (source)
    return `Read ${source.artifact_id} · revision ${source.logical_revision}.`;
  return undefined;
}

type WorkInvocation = NonNullable<WorkFrame["invocations"]>[number];

function onboardingResult(
  result: WorkFrame["results"][number],
  invocation?: WorkInvocation,
) {
  if (result.tool.version !== 1) return undefined;
  const data = resultData(result);
  if (
    result.tool.tool_id === "synthetic.onboarding_configure" &&
    typeof data?.enterprise_queue === "string" &&
    typeof data.handover_ready === "boolean"
  ) {
    const queue = data.enterprise_queue;
    const policyText =
      typeof data.policy_text === "string" ? data.policy_text : "";
    const policyQueue =
      /^Approved onboarding instructions: enterprise requests use queue ([^;\r\n]+);/.exec(
        policyText,
      )?.[1];
    const matchesPolicy = policyQueue === queue;
    const handover = data.handover_ready
      ? "The handover is ready."
      : "The handover is pending.";
    const args =
      invocation?.tool.tool_id === result.tool.tool_id &&
      invocation.tool.version === result.tool.version
        ? parseObject(invocation.arguments_json)
        : undefined;
    const matchesWrite =
      args?.handover_ready === data.handover_ready &&
      (args.enterprise_queue === null || args.enterprise_queue === queue);
    const fields =
      args?.enterprise_queue === queue
        ? `enterprise_queue to ${queue} and handover_ready to ${data.handover_ready}`
        : `handover_ready to ${data.handover_ready}`;
    const policyId =
      typeof data.policy_evidence_id === "string"
        ? data.policy_evidence_id
        : undefined;
    return {
      title:
        args?.enterprise_queue === queue
          ? `Routed enterprise onboarding to ${queue}`
          : "Saved onboarding settings",
      method: matchesWrite
        ? `Set ${fields}, saved the configuration, and read it back.`
        : undefined,
      outcome: `Enterprise requests now use the ${matchesPolicy ? "policy’s " : ""}${queue} queue. ${handover}`,
      policyId,
      summary: undefined,
      routing:
        policyId &&
        policyQueue &&
        matchesWrite &&
        invocation &&
        args?.enterprise_queue === queue
          ? {
              policyId,
              policyQueue,
              proposedQueue: queue,
              handoverReady: data.handover_ready,
              invocation,
            }
          : undefined,
    };
  }
  if (
    result.tool.tool_id === "synthetic.onboarding_verify" &&
    typeof data?.failed === "number" &&
    typeof data.total === "number"
  ) {
    const measuredCohort =
      data.total === 100 && typeof data.cohort_measured_at === "string";
    return {
      title: `Reran the same ${data.total} onboarding cases`,
      method: measuredCohort
        ? "Read the saved configuration, ran cases O001–O100, and counted failures. The enterprise cases pass only on the blue queue."
        : undefined,
      outcome: `The independent retest found ${data.failed} ${data.failed === 1 ? "failure" : "failures"} against the saved route.`,
      summary: measuredCohort
        ? `Fyralis ran cases O001–O100 against the saved settings. ${data.failed === 0 ? "None failed." : `${data.failed} failed.`}`
        : undefined,
      policyId: undefined,
      routing: undefined,
    };
  }
  return undefined;
}

function planAction(action: string, direction?: string) {
  const note = ` Direction: ${direction}`;
  const hasNote = Boolean(direction && action.endsWith(note));
  const text = hasNote ? action.slice(0, -note.length) : action;
  const lineBreak = text.indexOf("\n");
  return lineBreak > 0
    ? {
        title: text.slice(0, lineBreak).trim(),
        detail: text.slice(lineBreak).trim(),
      }
    : { title: text, detail: hasNote ? direction : undefined };
}

function assignmentOperations(jobs: WorkFrame[]) {
  let number = 0;
  return jobs.flatMap((job) => {
    const plan = job.plan_history?.at(-1);
    const invocations = new Map(
      job.invocations?.map((invocation) => [invocation.command_id, invocation]),
    );
    const checks = new Map(
      verificationResults(job).map((check) => [check.key, check]),
    );
    const direction = job.messages
      .filter((message) => message.startsWith("Requester steer: "))
      .at(-1)
      ?.slice("Requester steer: ".length);
    return job.results.map((result) => {
      const savedInvocation = invocations.get(result.command_id);
      const invocation =
        savedInvocation?.tool.tool_id === result.tool.tool_id &&
        savedInvocation.tool.version === result.tool.version
          ? savedInvocation
          : undefined;
      const key = job.invocation_steps?.[result.command_id];
      const planned = plan?.steps.find((step) => step.key === key);
      const step =
        planned &&
        !job.plan_history?.some((version) =>
          version.steps.some(
            (earlier) =>
              earlier.key === key &&
              (earlier.action !== planned.action ||
                earlier.depends_on.join() !== planned.depends_on.join()),
          ),
        )
          ? planned
          : undefined;
      const superseded = job.invalidated_commands?.includes(result.command_id);
      const check = checks.get(result.command_id);
      const onboarding =
        result.status === "completed" && !superseded
          ? onboardingResult(result, invocation)
          : undefined;
      const receipt = describeWorkStep(result, invocation);
      const outcome =
        onboarding?.outcome ??
        result.feedback?.message ??
        (receipt?.summary || recordedResult([result]));
      return {
        number: ++number,
        job,
        result,
        step,
        superseded,
        check,
        title:
          onboarding?.title ??
          workToolTitle(result.tool) ??
          (step
            ? planAction(step.action, direction).title
            : result.tool.tool_id),
        method: onboarding?.method,
        summary: onboarding?.summary,
        outcome:
          outcome ??
          (result.data_json
            ? "Inspect the saved output."
            : "No output was recorded."),
        showReceiptOutput: !outcome && Boolean(result.data_json),
        receipt,
        invocation,
        policyId: onboarding?.policyId,
        routing: onboarding?.routing,
      };
    });
  });
}

type AssignmentOperation = ReturnType<typeof assignmentOperations>[number];

const approvedMessage =
  /^Native Decision (work-decision:[0-9a-f]{64}): approve$/;

function recordedApprovalIds(job: WorkFrame) {
  return job.messages.flatMap((message) => {
    const candidate = approvedMessage.exec(message)?.[1];
    return candidate ? [candidate] : [];
  });
}

function useRecordedApprovals(jobs: WorkFrame[]) {
  const session = useSession();
  const actor = session.data?.actor_object_id;
  const ids = [...new Set(jobs.flatMap(recordedApprovalIds))];
  const decisions = useQueries({
    queries: ids.map((id) => ({
      queryKey: ["recorded-work-approval", actor, id],
      queryFn: () => api.decision(id),
      enabled: Boolean(actor) && !session.isError,
      retry: false,
    })),
  });
  if (!actor || session.isError) return [];
  return decisions.flatMap((query, index) => {
    const decision = query.data;
    if (
      query.isError ||
      decision?.decision_id !== ids[index] ||
      decision.status !== "committed" ||
      decision.chosen_option_id !== "approve"
    )
      return [];
    const exact = readExactDecision(decision);
    return exact?.binding ? [{ decision, exact, binding: exact.binding }] : [];
  });
}

type RecordedApproval = ReturnType<typeof useRecordedApprovals>[number];

function approvalFor(
  operation: AssignmentOperation,
  approvals: RecordedApproval[],
) {
  const { invocation, result, job } = operation;
  if (!invocation) return undefined;
  return approvals.find(
    ({ binding, decision }) =>
      binding.workId === job.request.command_id &&
      binding.commandId === result.command_id &&
      binding.toolId === result.tool.tool_id &&
      binding.toolVersion === result.tool.version &&
      binding.argumentsJson === invocation.arguments_json &&
      recordedApprovalIds(job).includes(decision.decision_id),
  );
}

function wasReviewed(
  operation: AssignmentOperation,
  approval?: RecordedApproval,
) {
  const { job, result } = operation;
  return (
    approval?.binding.workId === job.request.command_id &&
    approval.exact.resultBasis.some(
      (basis) =>
        basis.commandId === result.command_id &&
        basis.toolId === result.tool.tool_id &&
        basis.toolVersion === result.tool.version &&
        basis.dataJson === result.data_json,
    )
  );
}

function recordedDecisionChange(
  operations: AssignmentOperation[],
  approvals: RecordedApproval[],
) {
  for (const blocked of operations
    .filter(
      ({ result }) =>
        result.status === "rejected" &&
        result.feedback?.code === "live_basis_changed",
    )
    .reverse()) {
    const older = approvalFor(blocked, approvals);
    const target = parseObject(blocked.invocation?.arguments_json)?.resource_id;
    if (!older?.exact.body || typeof target !== "string") continue;
    const applied = operations
      .filter(
        (operation) =>
          operation.job === blocked.job &&
          operation.number > blocked.number &&
          operation.result.status === "completed" &&
          !operation.superseded &&
          operation.result.tool.tool_id === blocked.result.tool.tool_id &&
          operation.result.tool.version === blocked.result.tool.version &&
          parseObject(operation.invocation?.arguments_json)?.resource_id ===
            target,
      )
      .at(-1);
    if (!applied) continue;
    const newer = approvalFor(applied, approvals);
    if (!newer?.exact.body || older.exact.body === newer.exact.body) continue;
    const alarms = operations.flatMap((operation) => {
      const reading =
        operation.job === blocked.job && cloudWatchReading(operation.result);
      return reading ? [{ operation, ...reading }] : [];
    });
    const before = alarms
      .filter(
        ({ operation }) =>
          operation.number < blocked.number &&
          operation.superseded &&
          wasReviewed(operation, older),
      )
      .at(-1);
    const after = alarms
      .filter(
        ({ operation, name, resource, state }) =>
          before &&
          operation.number > blocked.number &&
          operation.number < applied.number &&
          !operation.superseded &&
          name === before.name &&
          resource === before.resource &&
          state !== before.state &&
          wasReviewed(operation, newer),
      )
      .at(-1);
    if (before && after)
      return {
        before,
        after,
        blocked,
        applied,
        original: older.exact.body.split(/(?<=[.!?])\s/)[0],
        replacement: newer.exact.body.split(/(?<=[.!?])\s/)[0],
      };
  }
  return undefined;
}

type CurrentInputs = {
  job: WorkFrame;
  commands: string[];
  reviewCommands: string[];
  waitCommands: string[];
  action?: string;
};

type WorkStepTrail = {
  next: string;
  usedBy: AssignmentOperation[];
  reviewedFor: AssignmentOperation[];
  priorThrottle?: AssignmentOperation;
  followUp?: AssignmentOperation;
};

function stepTitleList(steps: AssignmentOperation[]) {
  const titles = [
    ...new Set(
      steps.map(({ title }) => shortWorkTitle(title).replace(/[.!?]$/, "")),
    ),
  ];
  if (titles.length > 2)
    return `${titles.slice(0, 2).join(", ")} and ${titles.length - 2} more`;
  return titles.join(" and ");
}

function sameInvocationTarget(
  first: AssignmentOperation,
  second: AssignmentOperation,
) {
  return (
    first.result.tool.tool_id === second.result.tool.tool_id &&
    first.result.tool.version === second.result.tool.version &&
    Boolean(
      first.invocation &&
      first.invocation.arguments_json === second.invocation?.arguments_json,
    )
  );
}

function workStepTrails(
  operations: AssignmentOperation[],
  approvals: RecordedApproval[],
  change: ReturnType<typeof recordedDecisionChange>,
  current?: CurrentInputs,
): Map<AssignmentOperation, WorkStepTrail> {
  const approvedWrites = new Map(
    operations.map((operation) => [
      operation,
      approvalFor(operation, approvals),
    ]),
  );
  return new Map(
    operations.map((operation) => {
      const { number, job, result, step, superseded, check, receipt } =
        operation;
      const local = operations.filter((candidate) => candidate.job === job);
      const later = local.filter((candidate) => candidate.number > number);
      const available = later.filter(
        (candidate) =>
          candidate.result.status === "completed" && !candidate.superseded,
      );
      const usedBy = later.filter((candidate) =>
        job.invocation_sources?.[candidate.result.command_id]?.some(
          (input) => input.source_command_id === result.command_id,
        ),
      );
      const reviewedFor = later.filter((candidate) =>
        wasReviewed(operation, approvedWrites.get(candidate)),
      );
      const priorThrottle =
        result.status === "completed"
          ? local
              .filter(
                (candidate) =>
                  candidate.number < number &&
                  candidate.result.feedback?.code === "rate_limited" &&
                  sameInvocationTarget(candidate, operation),
              )
              .at(-1)
          : undefined;
      const retry = available.find(
        (candidate) =>
          candidate.invocation?.corrects_command_id === result.command_id ||
          (result.feedback?.code === "rate_limited" &&
            sameInvocationTarget(operation, candidate)),
      );
      const observation = receipt?.observation;
      const observedLater = observation?.pending
        ? available.find(
            (candidate) =>
              candidate.receipt?.observation?.key === observation.key &&
              !candidate.receipt.observation.pending,
          )
        : undefined;
      const approvedActions = reviewedFor.filter(
        (candidate) =>
          candidate.result.status === "completed" && !candidate.superseded,
      );
      const planned =
        step && !superseded && result.status === "completed"
          ? available.filter((candidate) =>
              candidate.step?.depends_on.includes(step.key),
            )
          : [];
      const shortOutcome = (candidate: AssignmentOperation) =>
        shortWorkTitle(candidate.summary ?? candidate.outcome);
      const feedsCurrent =
        current?.job === job && result.status === "completed" && !superseded;
      let next: string;
      if (feedsCurrent && current.commands.includes(result.command_id)) {
        next = current.action
          ? `Feeds Current — ${current.action}`
          : "Feeds Current as a tool input.";
      } else if (
        feedsCurrent &&
        current.reviewCommands.includes(result.command_id)
      ) {
        next = "Included in the approval in Current.";
      } else if (
        feedsCurrent &&
        current.waitCommands.includes(result.command_id)
      ) {
        next = "Current is waiting for this operation's follow-up.";
      } else if (change?.before.operation === operation) {
        next = `A fresh reading replaced this one with ${change.after.state}.`;
      } else if (change?.blocked === operation) {
        next = `Fyralis refreshed the alarm and got a new approval. ${change.replacement}`;
      } else if (retry) {
        next = `Later attempt succeeded. ${shortOutcome(retry)}`;
      } else if (observedLater) {
        next = `Later check — ${shortOutcome(observedLater)}`;
      } else if (usedBy.length > 0) {
        next = `Passed its result to ${stepTitleList(usedBy)}.`;
      } else if (approvedActions.length > 0 || reviewedFor.length > 0) {
        next = `Included in approval for ${stepTitleList(approvedActions.length ? approvedActions : reviewedFor)}.`;
      } else if (
        job.status === "completed" &&
        check?.passed &&
        job.completion_commands?.includes(result.command_id)
      ) {
        next = "Counted toward verified Work completion.";
      } else if (planned.length > 0) {
        next = `The saved plan put this before ${stepTitleList(planned)}.`;
      } else if (result.feedback?.code === "live_basis_changed") {
        next = "Required a fresh reading and exact approval.";
      } else if (observation?.pending) {
        next = "The next check was still pending in the saved record.";
      } else {
        next = "Later use is unrecorded.";
      }
      return [
        operation,
        {
          next,
          usedBy,
          reviewedFor,
          priorThrottle,
          followUp: retry ?? observedLater,
        },
      ] as const;
    }),
  );
}

function RoutingDecisionTrail({
  routing,
  approved,
  onOpenEvidence,
}: {
  routing: NonNullable<AssignmentOperation["routing"]>;
  approved?: DecisionVersion;
  onOpenEvidence: (id: string) => void;
}) {
  const openDecision = useUI((state) => state.openDecision);
  const citedPolicy = approved?.basis_evidence_ids.includes(routing.policyId);
  return (
    <>
      <section className="assignment-evidence-group">
        <h3>What the onboarding rule says</h3>
        <p>Enterprise onboarding must use the {routing.policyQueue} queue.</p>
        <FindingSources
          ids={[routing.policyId]}
          onOpenEvidence={onOpenEvidence}
          label="Open onboarding rule"
        />
        <p className="assignment-routing-source-note">
          {citedPolicy
            ? "The approval cites this policy as evidence."
            : "Source linked in the saved settings receipt."}
        </p>
      </section>
      <section className="assignment-evidence-group">
        <h3>{approved ? "What the reviewer approved" : "Proposed settings"}</h3>
        <p>
          Send enterprise cases to the {routing.proposedQueue} queue and mark
          the handover {routing.handoverReady ? "ready" : "pending"}.
        </p>
        {approved && (
          <>
            <p>Approved before the settings changed.</p>
            <button
              className="work-quiet"
              onClick={() => openDecision(approved.decision_id)}
            >
              View exact approval
            </button>
          </>
        )}
      </section>
    </>
  );
}

function StepLink({
  operation,
  onInspect,
  children,
  numbered = false,
}: {
  operation: AssignmentOperation;
  onInspect: (operation: AssignmentOperation) => void;
  children?: ReactNode;
  numbered?: boolean;
}) {
  const { number, title } = operation;
  return (
    <a
      href={`#assignment-operation-${number}`}
      aria-label={
        children
          ? undefined
          : numbered
            ? `${number}. ${title}`
            : `Step ${number}. ${title}`
      }
      onClick={(event) => {
        if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey)
          return;
        event.preventDefault();
        onInspect(operation);
      }}
    >
      {children ?? (numbered ? `${number}. ${title}` : title)}
    </a>
  );
}

function OperationLinks({
  operations,
  job,
  onInspect,
  commands = [],
  reviewCommands = [],
  waitCommands = [],
  dependencies = [],
  before,
}: {
  operations: AssignmentOperation[];
  job: WorkFrame;
  onInspect: (operation: AssignmentOperation) => void;
  commands?: string[];
  reviewCommands?: string[];
  waitCommands?: string[];
  dependencies?: string[];
  before?: number;
}) {
  if (
    !commands.length &&
    !reviewCommands.length &&
    !waitCommands.length &&
    !dependencies.length
  )
    return null;
  const local = operations.filter(
    (operation) =>
      operation.job === job &&
      (before === undefined
        ? operation.result.status === "completed" && !operation.superseded
        : operation.number < before),
  );
  const inputs = local.filter((operation) =>
    commands.includes(operation.result.command_id),
  );
  const review = local.filter(
    (operation) =>
      !inputs.includes(operation) &&
      reviewCommands.includes(operation.result.command_id),
  );
  const waiting = local.filter((operation) =>
    waitCommands.includes(operation.result.command_id),
  );
  const predecessors = local.filter(
    (operation) =>
      operation.step &&
      dependencies.includes(operation.step.key) &&
      operation.result.status === "completed" &&
      !operation.superseded &&
      !inputs.includes(operation) &&
      !review.includes(operation) &&
      !waiting.includes(operation),
  );
  const links = [
    [before ? "Used" : "Uses the result of", inputs],
    ["Review includes", review],
    ["Waiting for a follow-up to", waiting],
    ["Planned after", predecessors],
  ] as const;
  return links
    .filter(([, items]) => items.length > 0)
    .map(([label, items]) => (
      <p className="assignment-operation-links" key={label}>
        <strong>{label}</strong>{" "}
        {items.map((item, index) => (
          <span key={item.number}>
            {index > 0 && " · "}
            <StepLink
              operation={item}
              onInspect={onInspect}
              numbered={before === undefined}
            />
            {before === undefined && items.length === 1 && (
              <>
                {" — "}
                <span className="assignment-handoff-finding">
                  {item.summary ?? item.outcome}
                </span>
              </>
            )}
          </span>
        ))}
      </p>
    ));
}

function operationKey({
  job,
  result,
}: Pick<AssignmentOperation, "job" | "result">) {
  return JSON.stringify([job.request.command_id, result.command_id]);
}

function OperationList({
  operations,
  trails,
  selected,
  selectedButton,
  onSelect,
}: {
  operations: AssignmentOperation[];
  trails: ReadonlyMap<AssignmentOperation, WorkStepTrail>;
  selected?: AssignmentOperation;
  selectedButton: Ref<HTMLButtonElement>;
  onSelect: (operation: AssignmentOperation) => void;
}) {
  return (
    <ol
      className="assignment-operations"
      aria-label="Work tool calls"
      role="list"
    >
      {operations.map((operation) => {
        const { number, result, superseded, check, title, summary, outcome } =
          operation;
        const status = superseded
          ? "Superseded"
          : result.status === "rejected"
            ? "Rejected"
            : result.status === "uncertain"
              ? "Result unconfirmed"
              : check && !check.passed
                ? "Check needs attention"
                : undefined;
        const open = selected === operation;
        return (
          <li
            key={operationKey(operation)}
            id={`assignment-operation-${number}`}
          >
            <button
              ref={open ? selectedButton : undefined}
              type="button"
              className="assignment-operation-row"
              aria-expanded={open}
              aria-controls={open ? "assignment-step-inspector" : undefined}
              onClick={() => onSelect(operation)}
            >
              <span className="assignment-operation-number" aria-hidden="true">
                {number}
              </span>
              <span className="assignment-operation-body">
                <strong>{title}</strong>
                <span className="assignment-operation-result">
                  {summary ?? outcome}
                </span>
                {status && (
                  <span className="assignment-operation-tool">{status}</span>
                )}
                <span className="assignment-operation-next">
                  {trails.get(operation)?.next}
                </span>
              </span>
              <span className="assignment-operation-arrow" aria-hidden="true" />
            </button>
          </li>
        );
      })}
    </ol>
  );
}

const inputLabels: Record<string, string> = {
  "/revision": "Revision",
  "/job_id": "Export job",
  "/comment_id": "Comment ID",
  "/thread_ts": "Slack message timestamp",
  "/conversation_id": "Slack conversation",
  "/expected_text": "Exact text to compare",
};

function OperationInspector({
  operation,
  operations,
  approvals,
  trail,
  onInspect,
  onOpenEvidence,
  onClose,
  heading,
}: {
  operation: AssignmentOperation;
  operations: AssignmentOperation[];
  approvals: RecordedApproval[];
  trail?: WorkStepTrail;
  onInspect: (operation: AssignmentOperation) => void;
  onOpenEvidence: (id: string) => void;
  onClose: () => void;
  heading: Ref<HTMLHeadingElement>;
}) {
  const {
    number,
    job,
    result,
    step,
    title,
    method,
    policyId,
    routing,
    receipt,
  } = operation;
  const inputs = job.invocation_sources?.[result.command_id] ?? [];
  const openDecision = useUI((state) => state.openDecision);
  const matched = approvalFor(operation, approvals);
  const approved = matched?.decision;
  const related = operations.filter((candidate) => candidate.job === job);
  const argumentsUsed = parseObject(operation.invocation?.arguments_json);
  const knownInputs = inputs.flatMap((input) => {
    const label = inputLabels[input.target_pointer];
    const source = related.find(
      (candidate) =>
        candidate.number < number &&
        candidate.result.command_id === input.source_command_id,
    );
    if (!source || !label) return [];
    const value = workValueAt(resultData(source.result), input.output_pointer);
    return typeof value === "string" &&
      value.trim() &&
      value === workValueAt(argumentsUsed, input.target_pointer)
      ? [{ label, value, source, pointer: input.target_pointer }]
      : [];
  });
  const {
    usedBy = [],
    reviewedFor = [],
    priorThrottle,
    followUp,
  } = trail ?? {};
  const approvalBasis = related.filter(
    (candidate) => candidate.number < number && wasReviewed(candidate, matched),
  );
  const blockedBeforeWrite =
    result.status === "rejected" &&
    result.feedback?.code === "live_basis_changed";
  const retryAt = result.feedback?.retry_not_before;
  return (
    <aside
      id="assignment-step-inspector"
      className="assignment-step-inspector"
      aria-labelledby="assignment-step-title"
    >
      <header>
        <h2 ref={heading} tabIndex={-1} id="assignment-step-title">
          {title}
        </h2>
        <button
          className="work-quiet"
          type="button"
          aria-label="Close step details"
          onClick={onClose}
        >
          <svg
            viewBox="0 0 20 20"
            width="18"
            height="18"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.5"
            aria-hidden="true"
          >
            <path d="m5 5 10 10M15 5 5 15" />
          </svg>
        </button>
        <p>{operation.summary ?? operation.outcome}</p>
      </header>
      {routing && (
        <RoutingDecisionTrail
          routing={routing}
          approved={approved}
          onOpenEvidence={onOpenEvidence}
        />
      )}
      {priorThrottle && (
        <p className="assignment-step-context">
          An earlier attempt was{" "}
          <StepLink operation={priorThrottle} onInspect={onInspect}>
            rate-limited
          </StepLink>
          . This read completed.
        </p>
      )}
      {followUp && (
        <p className="assignment-step-context">
          <StepLink operation={followUp} onInspect={onInspect}>
            Open the follow-up
          </StepLink>
        </p>
      )}
      {(usedBy.length > 0 || reviewedFor.length > 0) && (
        <section className="assignment-evidence-group assignment-step-links">
          <h3>What used this result</h3>
          <ul>
            {usedBy.map((candidate) => (
              <li key={candidate.number}>
                Passed to{" "}
                <StepLink operation={candidate} onInspect={onInspect} />
              </li>
            ))}
            {reviewedFor.map((candidate) => (
              <li key={candidate.number}>
                Included in approval for{" "}
                <StepLink operation={candidate} onInspect={onInspect} />
                {candidate.result.status === "rejected" && " (write blocked)"}
              </li>
            ))}
          </ul>
        </section>
      )}
      {!routing && matched && (
        <section className="assignment-evidence-group">
          <h3>
            {blockedBeforeWrite
              ? "The approved draft that was blocked"
              : "Approval for this exact action"}
          </h3>
          {blockedBeforeWrite && matched?.exact.body && (
            <blockquote className="assignment-receipt-text">
              {matched.exact.body}
            </blockquote>
          )}
          <button
            className="work-quiet"
            onClick={() => openDecision(matched.decision.decision_id)}
          >
            View exact approval
          </button>
          <FindingSources
            ids={matched.exact.originalSources}
            onOpenEvidence={onOpenEvidence}
            label="Open original instruction"
          />
          {approvalBasis.length > 0 && (
            <details className="assignment-step-links">
              <summary>Evidence the reviewer saw</summary>
              <ul>
                {approvalBasis.map((candidate) => (
                  <li key={candidate.number}>
                    <StepLink operation={candidate} onInspect={onInspect} />
                    <p>{candidate.summary ?? candidate.outcome}</p>
                  </li>
                ))}
              </ul>
            </details>
          )}
        </section>
      )}
      <section className="assignment-evidence-group">
        <h3>{routing ? "What Fyralis did" : "Inputs and result"}</h3>
        {knownInputs.length > 0 && (
          <dl className="assignment-receipt-fields">
            {knownInputs.map(({ label, value, source, pointer }) => (
              <div key={pointer}>
                <dt>{label}</dt>
                <dd>
                  {pointer !== "/expected_text" && value.length <= 96 && (
                    <>
                      {value}
                      {" · "}
                    </>
                  )}
                  <StepLink operation={source} onInspect={onInspect}>
                    From {source.title}
                  </StepLink>
                </dd>
              </div>
            ))}
          </dl>
        )}
        {routing ? (
          <>
            <p>
              Used the onboarding settings tool to save both values, then read
              them back.
            </p>
            <dl className="assignment-settings">
              <div>
                <dt>Enterprise queue</dt>
                <dd>{routing.proposedQueue}</dd>
              </div>
              <div>
                <dt>Handover ready</dt>
                <dd>{routing.handoverReady ? "Yes" : "No"}</dd>
              </div>
            </dl>
          </>
        ) : (
          method && <p>{method}</p>
        )}
        {!routing && receipt && (
          <>
            {receipt.fields.length > 0 && (
              <dl className="assignment-receipt-fields">
                {receipt.fields.map(([label, value]) => (
                  <div key={label}>
                    <dt>{label}</dt>
                    <dd>{value}</dd>
                  </div>
                ))}
              </dl>
            )}
            {receipt.text && (
              <>
                {receipt.textLabel && <p>{receipt.textLabel}</p>}
                <blockquote className="assignment-receipt-text">
                  {receipt.text}
                </blockquote>
              </>
            )}
          </>
        )}
        <p className="assignment-operation-tool">
          <code>
            {result.tool.tool_id} v{result.tool.version}
          </code>
        </p>
        {policyId && !routing && (
          <FindingSources
            ids={[policyId]}
            onOpenEvidence={onOpenEvidence}
            label="Open onboarding rule"
          />
        )}
        <OperationLinks
          operations={operations}
          job={job}
          onInspect={onInspect}
          before={number}
          commands={inputs.map((input) => input.source_command_id)}
          dependencies={approvalBasis.length ? [] : step?.depends_on}
        />
        {inputs.length > 0 && (
          <p className="assignment-operation-method">
            <strong>Inputs passed</strong>{" "}
            {inputs.map((input, index) => (
              <span key={index}>
                {index > 0 && " · "}
                <code>{input.output_pointer || "/"}</code> →{" "}
                <code>{input.target_pointer || "/"}</code>
              </span>
            ))}
          </p>
        )}
        {Boolean(result.resources?.length) && (
          <ul className="assignment-plan-list">
            {result.resources?.map((resource, index) => (
              <li key={index}>
                {resource.role === "input"
                  ? "Source"
                  : resource.role === "target"
                    ? "Target"
                    : "Destination"}{" "}
                {resource.resource_id}
                {resource.revision && ` · revision ${resource.revision}`}
              </li>
            ))}
          </ul>
        )}
        {retryAt && (
          <p>
            Recorded retry time <time dateTime={retryAt}>{retryAt}</time>
          </p>
        )}
        {result.feedback && (
          <p className="assignment-operation-tool">
            <code>{result.feedback.code}</code>
          </p>
        )}
        {result.data_json && (
          <WorkResult
            value={result.data_json}
            open={operation.showReceiptOutput}
            label="Open tool receipt"
          />
        )}
      </section>
    </aside>
  );
}

function AssignmentBlocker({ children }: { children: ReactNode }) {
  return (
    <section className="assignment-blocker" aria-label="Blocker">
      <h3>Blocker</h3>
      {children}
    </section>
  );
}

function savedAssignmentBlocker(
  assignment: Assignment,
  detail?: AssignmentDetail,
) {
  const awaiting =
    assignment.status === "waiting" &&
    assignment.next_action !== "apply_approved_change";
  if (
    assignment.status !== "needs_attention" &&
    !detail?.blocker &&
    !awaiting
  ) {
    return [];
  }

  const lines = detail?.can_resume_verification
    ? [
        "The approved change is saved. Fyralis paused before checking the result.",
      ]
    : [];
  if (detail?.blocker)
    return [...lines, detail.blocker.reason, detail.blocker.resolution];
  if (lines.length) return lines;
  return [
    detail?.correction_question
      ? "Fyralis needs your input before it can continue."
      : (assignmentBlockers[assignment.wait_reason ?? ""] ??
        (assignment.status === "waiting"
          ? assignmentStatus(assignment)
          : "Details about what stopped this step are unavailable.")),
  ];
}

function readAssignmentProgress(
  assignment?: Assignment,
  detail?: AssignmentDetail,
) {
  const savedWork = detail?.jobs.find(
    (job) => job.request.command_id === detail.active_work_id,
  );
  const isAdvancing =
    assignment?.status === "active" || assignment?.status === "waiting";
  const active = isAdvancing ? savedWork : undefined;
  const progress = workPlanProgress(savedWork);
  const steering = savedWork?.messages
    .filter((line) => line.startsWith("Requester steer: "))
    .at(-1)
    ?.slice("Requester steer: ".length);
  const executing = assignment?.status === "active" && progress.executing;
  const currentStep =
    progress.current && planAction(progress.current.action, steering);
  const needsAttention = assignment?.status === "needs_attention";
  let currentAction = detail?.handoff_step;
  if (assignment && !currentAction) {
    const status = assignmentStatus(assignment);
    if (needsAttention) {
      currentAction =
        detail?.can_resume_verification || detail?.saved_change_awaiting_check
          ? phases.verify
          : ((assignment.phase === "execute"
              ? currentStep?.title
              : undefined) ?? phases[assignment.phase]);
    } else if (
      assignment.next_action &&
      assignment.next_action !== "approval"
    ) {
      currentAction = status;
    } else if (executing) {
      currentAction =
        currentStep?.title ?? savedWork?.request.outcome ?? status;
    } else if (active?.plan_needs_revision) {
      currentAction = "Update the plan";
    } else if (
      active &&
      active.status !== "completed" &&
      assignment.phase === "execute"
    ) {
      currentAction = currentStep?.title ?? status;
    } else {
      currentAction = status;
    }
  }
  return {
    savedWork,
    active,
    progress,
    steering,
    executing,
    currentStep,
    needsAttention,
    currentAction,
  };
}

function AssignmentApproval({
  id,
  approval,
  decision,
  nextAction,
  handoff,
}: {
  id: string;
  approval: boolean;
  decision: ReturnType<typeof useDecision>;
  nextAction?: string;
  handoff: ReactNode;
}) {
  const waiting = useWaiting(3000);
  const session = useSession();
  const openDecision = useUI((state) => state.openDecision);
  const exact = readExactDecision(decision.isError ? undefined : decision.data);
  const canReview = Boolean(decision.data && !decision.isError);
  const canRespond = Boolean(
    canReview &&
    decision.data?.status === "open" &&
    session.data?.operations?.decision_commit &&
    waiting.data?.some((item) => item.item_id === id),
  );
  const isApproval = approval || decision.data?.required_scope === "approval";
  const recorded = decision.data?.status === "committed";
  const obsolete = decision.data?.status === "obsolete";
  const publication = exact?.publication;
  const lead = exact?.body?.split(/\r?\n[ \t]*\r?\n/, 1)[0];
  const pendingState = isApproval
    ? canRespond
      ? "Waiting for your approval"
      : "Waiting for approval"
    : canRespond
      ? "Your decision is needed"
      : "Decision needed";
  const state = recorded
    ? "Decision recorded"
    : obsolete
      ? "A new decision is needed"
      : pendingState;
  const title =
    canReview && decision.data
      ? (exact?.actionTitle ?? decisionTitle(decision.data.question))
      : "Review the proposed decision";
  return (
    <section className="assignment-next" aria-label="Current step">
      <div className="assignment-step-header">
        <p className="assignment-step-label">Current step</p>
        <p
          className="assignment-step-status"
          role="status"
          data-pending={!recorded}
        >
          {state}
        </p>
        <h2>{title}</h2>
      </div>
      {handoff}
      {recorded ? (
        <p>
          Fyralis has recorded the decision and will use it when work continues.
        </p>
      ) : (
        <AssignmentBlocker>
          <p>
            {obsolete
              ? "Fyralis needs a new decision on the current proposal."
              : isApproval
                ? "The approver needs to confirm the proposed change before Fyralis can apply it."
                : canRespond
                  ? "Fyralis needs your decision to continue."
                  : "Fyralis needs a decision from the goal owner to continue."}
          </p>
        </AssignmentBlocker>
      )}
      {exact && !obsolete && (
        <div className="assignment-proposal">
          {exact.actionTitle !== exact.title && <h3>{exact.title}</h3>}
          {lead && <DecisionTextPreview text={lead} />}
          {!recorded && <p>{exact.consequence}</p>}
        </div>
      )}
      {decision.isError && (
        <p role="status">
          The proposal could not be loaded.{" "}
          <button
            className="work-quiet"
            onClick={() => void decision.refetch()}
          >
            Retry proposal
          </button>
        </p>
      )}
      <div className="assignment-actions">
        {canReview && (
          <button
            className={canRespond ? "work-primary" : undefined}
            onClick={() => openDecision(id)}
          >
            {canRespond
              ? isApproval
                ? "Review proposed change"
                : "Review decision"
              : publication
                ? "Read the proposed brief"
                : "Read the decision"}
          </button>
        )}
      </div>
      {!recorded && !obsolete && nextAction && (
        <div className="assignment-current-context">
          <p>
            <strong>After the change</strong> <span>{nextAction}</span>
          </p>
        </div>
      )}
    </section>
  );
}

function PublishedFile({ file }: { file: ArtifactRef }) {
  const actor = useSession().data?.actor_object_id;
  const markdown =
    file.media_type === "text/markdown" ||
    (file.media_type === "text/plain" && file.artifact_id.endsWith(".md"));
  const result = useQuery({
    queryKey: ["assignment-file", actor, artifactKey(file), file.sha256],
    queryFn: () => workApi.preview(file),
    enabled: markdown && Boolean(actor),
    retry: false,
  });
  const preview = !result.isError ? result.data?.preview : undefined;
  const paragraphs = preview?.text.trim().split(/\r?\n[ \t]*\r?\n/) ?? [];
  const bodyIndex = paragraphs[0]?.startsWith("# ") ? 1 : 0;
  const first = paragraphs[bodyIndex];
  const takeaway =
    first &&
    first.length <= 480 &&
    !/^(?:[#*+-] |\x60{3})/.test(first) &&
    (preview?.preview_complete || paragraphs.length > bodyIndex + 1)
      ? first
      : undefined;
  return (
    <li className="assignment-published-file">
      {takeaway && <DecisionTextPreview text={takeaway} />}
      {preview && (
        <details>
          <summary>Read {file.artifact_id}</summary>
          <DecisionTextPreview text={preview.text} />
          {preview.next_offset !== null && (
            <p>
              This preview shows the start of the file. Download it to read the
              full result.
            </p>
          )}
        </details>
      )}
      {result.isError && (
        <p role="status">
          File preview unavailable.{" "}
          <button className="work-quiet" onClick={() => void result.refetch()}>
            Retry preview
          </button>
        </p>
      )}
      <ArtifactDownload file={file}>
        Download {file.artifact_id}
      </ArtifactDownload>
    </li>
  );
}

function HistoricalJobs({ jobs }: { jobs: WorkFrame[] }) {
  return jobs.map((job) => (
    <details key={job.request.command_id}>
      <summary>
        {workTitle(job)} · {job.status.replaceAll("_", " ")}
      </summary>
      <WorkReceipt initial={job} readOnly assignmentStep />
    </details>
  ));
}

function ApprovedBrief({
  brief,
}: {
  brief: NonNullable<ReturnType<typeof readExactDecision>>;
}) {
  const lead = brief.body!.split(/\r?\n[ \t]*\r?\n/, 1)[0];
  return (
    <>
      <section
        className="assignment-brief-takeaway"
        aria-label="Approved brief excerpt"
      >
        <h3>From the approved brief</h3>
        <DecisionTextPreview text={lead} />
      </section>
      <details className="assignment-brief-document">
        <summary>Read approved brief</summary>
        {brief.revision && (
          <p>
            Source revision <code>{brief.revision}</code>
          </p>
        )}
        <DecisionTextPreview text={brief.body!} />
      </details>
    </>
  );
}

export function WorkAssignment({
  id,
  onOpenGoal,
  onOpenEvidence,
  onAskAssignment,
  active: visible = true,
}: {
  id: string;
  active?: boolean;
  onOpenGoal: (id: string) => void;
  onOpenEvidence: (id: string) => void;
  onAskAssignment?: (id: string, title: string) => void;
}) {
  const heading = useCallback((element: HTMLHeadingElement | null) => {
    if (element && document.activeElement === document.body)
      element.focus({ preventScroll: true });
  }, []);
  const client = useQueryClient();
  const stepKey = `fyralis.work.step.${id}`;
  const [selectedStep, setSelectedStep] = useState(() =>
    sessionStorage.getItem(stepKey),
  );
  const stepButton = useRef<HTMLButtonElement>(null);
  const focusStep = useRef(false);
  const stepHeading = useCallback((element: HTMLHeadingElement | null) => {
    if (element && focusStep.current) {
      focusStep.current = false;
      element.focus();
    }
  }, []);
  const query = useAssignment(id, true, visible);
  const detail = query.data;
  const {
    savedWork,
    active,
    progress,
    steering,
    executing,
    currentStep,
    needsAttention,
    currentAction,
  } = readAssignmentProgress(detail?.assignment, detail);
  const approvalJobs =
    visible && !query.isError && detail
      ? detail.jobs.filter(
          (job) =>
            job.request.goal_step?.pursuit_id ===
              detail.assignment.pursuit_id || job === active,
        )
      : [];
  const approvals = useRecordedApprovals(approvalJobs);
  const approvalId = detail?.decision_id ?? undefined;
  const completionApproval =
    detail?.assignment.status === "achieved"
      ? detail.completion_approval
      : undefined;
  const decision = useDecision(
    visible ? (approvalId ?? completionApproval?.decision_id) : undefined,
  );
  const recordedApproval =
    completionApproval &&
    !decision.isError &&
    decision.data?.decision_id === completionApproval.decision_id &&
    decision.data.version === completionApproval.version &&
    decision.data.status === "committed" &&
    decision.data.chosen_option_id === "approve"
      ? readExactDecision(decision.data)
      : undefined;

  if (query.isError)
    return (
      <div role="alert">
        This assignment is unavailable.{" "}
        <button onClick={() => void query.refetch()}>Retry assignment</button>
      </div>
    );
  if (!detail) return <p role="status">Opening assignment…</p>;
  const {
    assignment,
    earlier_runs,
    jobs,
    baseline,
    observation,
    history_limited,
  } = detail;
  const previous = jobs.filter((job) => job !== active);
  const achieved = assignment.status === "achieved";
  const instruction = assignment.instruction.trim();
  const title =
    assignment.title.length > 160
      ? shortWorkTitle(assignment.title)
      : assignment.title;
  const exact = readExactDecision(
    approvalId && !decision.isError ? decision.data : undefined,
  );
  const approvalStepKey =
    approvalId && active?.wait?.native_decision_id === approvalId
      ? (active.wait.decision?.step_key ?? active.active_step_key)
      : undefined;
  const planUpdated = Boolean(
    progress.plan &&
    progress.plan.version > 1 &&
    !savedWork?.plan_needs_revision,
  );
  const prepared =
    exact && decision?.data?.status !== "obsolete"
      ? exact.onboarding
        ? "Prepared the retry-route proposal"
        : exact.publication
          ? "Brief prepared"
          : "Change prepared for review"
      : undefined;
  const approvalAction =
    approvalStepKey && decision.data?.status === "open" ? exact : undefined;
  const plannedSteps =
    progress.plan?.steps.filter(
      (step) =>
        progress.remaining.some((remaining) => remaining === step) ||
        (approvalAction &&
          step === progress.current &&
          step.key === approvalStepKey),
    ) ?? [];
  const namePlanStep = (key: string) => {
    if (key === approvalStepKey && approvalAction) {
      return approvalAction.onboarding
        ? "Apply the approved routing change"
        : approvalAction.actionTitle;
    }
    const step = progress.plan?.steps.find(
      (candidate) => candidate.key === key,
    );
    if (!step) return "Earlier admitted step";
    const action = planAction(step.action, steering).title;
    const tools =
      savedWork?.request.step_bindings?.find((binding) => binding.key === key)
        ?.tools ?? [];
    return /^[a-z-]+$/i.test(action) && tools.length === 1
      ? plannedToolName(tools[0])
      : action;
  };
  const nextAfterApproval =
    approvalAction && approvalStepKey
      ? plannedSteps.find((step) =>
          readPlannedStep(savedWork, step).dependsOn.includes(approvalStepKey),
        )
      : undefined;
  const operations = assignmentOperations(
    jobs.filter(
      (job) =>
        job.request.goal_step?.pursuit_id === assignment.pursuit_id ||
        job === active,
    ),
  );
  const decisionChange = recordedDecisionChange(operations, approvals);
  const inspected = operations.find(
    (operation) => operationKey(operation) === selectedStep,
  );
  const closeStep = () => {
    sessionStorage.removeItem(stepKey);
    setSelectedStep(null);
    stepButton.current?.focus({ preventScroll: true });
  };
  const inspectStep = (operation: AssignmentOperation) => {
    const key = operationKey(operation);
    if (key === selectedStep) {
      document.getElementById("assignment-step-title")?.focus();
      return;
    }
    sessionStorage.setItem(stepKey, key);
    focusStep.current = true;
    setSelectedStep(key);
  };
  const selectStep = (operation: AssignmentOperation) => {
    if (operation === inspected) closeStep();
    else inspectStep(operation);
  };
  const startingPoint = baseline ?? (!achieved ? observation : null);
  const pendingOperations = [active?.pending, ...(active?.pending_reads ?? [])];
  const waitCommand =
    active?.wait?.reason === "external_event"
      ? active.wait.originating_action_id
      : undefined;
  const currentInputs =
    active && (executing || approvalId || waitCommand)
      ? {
          job: active,
          commands: pendingOperations.flatMap((operation) =>
            operation?.command_id
              ? (active.invocation_sources?.[operation.command_id] ?? []).map(
                  (input) => input.source_command_id,
                )
              : [],
          ),
          reviewCommands: active.wait?.decision?.result_commands ?? [],
          waitCommands: waitCommand ? [waitCommand] : [],
          action:
            executing && progress.running.length <= 1
              ? currentStep?.title
              : undefined,
        }
      : undefined;
  const trails = workStepTrails(
    operations,
    approvals,
    decisionChange,
    currentInputs,
  );
  const currentTools = [
    ...new Set(
      pendingOperations.flatMap((operation) =>
        operation?.tool
          ? [
              workToolTitle(operation.tool) ??
                `${operation.tool.tool_id} v${operation.tool.version}`,
            ]
          : [],
      ),
    ),
  ];
  const currentHandoff = currentInputs && (
    <>
      {currentTools.length > 0 && (
        <p className="assignment-operation-tool">
          <code>{currentTools.join(" · ")}</code>
        </p>
      )}
      <OperationLinks
        operations={operations}
        {...currentInputs}
        onInspect={inspectStep}
      />
    </>
  );
  const blocker = savedAssignmentBlocker(assignment, detail);
  const files = achieved
    ? [
        ...new Map(
          jobs
            .filter(
              (job) =>
                job.status === "completed" &&
                job.request.goal_step?.pursuit_id === assignment.pursuit_id,
            )
            .flatMap((job) => workArtifacts(job).outputs)
            .map((file) => [artifactKey(file), file]),
        ).values(),
      ]
    : [];
  const refresh = () => {
    void query.refetch();
    void client.invalidateQueries({ queryKey: ["assignments"] });
  };
  const activeStep = active &&
    (!active.wait?.native_decision_id || approvalId) && (
      <WorkReceipt
        key={active.request.command_id}
        initial={active}
        onControl={refresh}
        assignmentStep
        showPlan={false}
        decisionAction={
          approvalId ? <p>The proposed change is shown above.</p> : undefined
        }
      />
    );
  const assignmentControls = (
    <AssignmentControls
      key={assignment.pursuit_id}
      assignment={assignment}
      canResume={detail.can_resume}
      canResumeVerification={detail.can_resume_verification}
      correctionQuestion={detail.correction_question}
      refresh={refresh}
    />
  );
  const hasCompletedDetails = Boolean(
    decisionChange ||
    detail.saved_change_awaiting_check ||
    startingPoint ||
    operations.length ||
    (prepared && exact) ||
    history_limited,
  );
  const stoppedDuringAssessment = assessmentStopped(assignment);
  const showOriginalRequest =
    !achieved &&
    instruction !== "Complete this goal." &&
    instruction !== assignment.title;
  const completedPlan = (
    <PlanSection label="Completed">
      {decisionChange && (
        <div className="assignment-decision-change">
          <h3>Why the decision changed</h3>
          <p>
            CloudWatch went from{" "}
            <StepLink
              operation={decisionChange.before.operation}
              onInspect={inspectStep}
            >
              {decisionChange.before.state}
            </StepLink>{" "}
            to{" "}
            <StepLink
              operation={decisionChange.after.operation}
              onInspect={inspectStep}
            >
              {decisionChange.after.state}
            </StepLink>
            . Fyralis blocked the first write before posting.
          </p>
          <dl>
            <div>
              <dt>Blocked draft</dt>
              <dd>
                <StepLink
                  operation={decisionChange.blocked}
                  onInspect={inspectStep}
                >
                  {decisionChange.original}
                </StepLink>
              </dd>
            </div>
            <div>
              <dt>Approved and saved</dt>
              <dd>
                <StepLink
                  operation={decisionChange.applied}
                  onInspect={inspectStep}
                >
                  {decisionChange.replacement}
                </StepLink>
              </dd>
            </div>
          </dl>
        </div>
      )}
      {detail.saved_change_awaiting_check && (
        <p>
          <strong>The approved change was saved.</strong>{" "}
          <span>Tool details require current access.</span>
        </p>
      )}
      {startingPoint && (
        <div className="assignment-starting-point">
          <p>
            <strong>{baseline ? "Starting point" : "Latest assessment"}</strong>{" "}
            <span>{startingPoint.finding}</span>
          </p>
          <FindingSources
            ids={startingPoint.evidence_ids}
            onOpenEvidence={onOpenEvidence}
            label={
              baseline ? "Open starting point source" : "Open assessment source"
            }
          />
        </div>
      )}
      {operations.length > 0 && (
        <OperationList
          operations={operations}
          trails={trails}
          selected={inspected}
          selectedButton={stepButton}
          onSelect={selectStep}
        />
      )}
      {prepared && exact && (
        <ul className="assignment-plan-items" role="list">
          <PlanItem
            title={prepared}
            followThrough={
              approvalAction
                ? "Ready for exact approval in Current."
                : undefined
            }
            description={
              exact.onboarding
                ? "Saved the exact queue and handover changes for review."
                : exact.publication
                  ? `${exact.title} is ready for review.`
                  : `${exact.actionTitle}.`
            }
          >
            <p>{exact.consequence}</p>
            <ExactDecisionReview approval={exact} />
          </PlanItem>
        </ul>
      )}
      {history_limited && (
        <p>Some earlier work is outside the available history.</p>
      )}
    </PlanSection>
  );
  const originalRequest =
    instruction.length > 160 ? (
      <details className="assignment-full-request">
        <summary>Original request</summary>
        <p className="assignment-request">{instruction}</p>
      </details>
    ) : (
      <p className="assignment-request">{instruction}</p>
    );
  return (
    <article
      className="assignment-detail"
      data-step-open={Boolean(inspected)}
      aria-label="Assignment"
    >
      <div className="assignment-overview">
        <header className="assignment-header">
          <div className="assignment-title-row">
            <h1 ref={heading} tabIndex={-1}>
              {title}
            </h1>
            <button
              className="work-quiet"
              onClick={() => onOpenGoal(assignment.goal_id)}
            >
              Open goal ↗
            </button>
          </div>
          {!stoppedDuringAssessment && title !== assignment.title && (
            <details className="assignment-full-request">
              <summary>Full assignment scope</summary>
              <p className="assignment-request">{assignment.title}</p>
            </details>
          )}
          {!stoppedDuringAssessment && showOriginalRequest && originalRequest}
          {!assignment.current_goal && (
            <p>This assignment was started for an earlier goal version.</p>
          )}
        </header>
        {approvalId ? (
          <AssignmentApproval
            id={approvalId}
            approval={Boolean(active?.wait?.native_decision_id)}
            decision={decision}
            nextAction={
              nextAfterApproval &&
              planAction(nextAfterApproval.action, steering).title
            }
            handoff={currentHandoff}
          />
        ) : achieved ? (
          <section
            className="assignment-next assignment-verified"
            aria-label={observation ? "Verified result" : "Assignment complete"}
          >
            <p
              className="assignment-status"
              role="status"
              data-status="achieved"
            >
              Goal achieved
            </p>
            <h2>{observation ? "Verified result" : "Assignment complete"}</h2>
            {observation && files.length === 0 && <p>{observation.finding}</p>}
            {observation &&
              !files.length &&
              recordedApproval?.publication &&
              recordedApproval.body && (
                <ApprovedBrief brief={recordedApproval} />
              )}
            {files.length > 0 && (
              <ul
                className="work-result-files"
                aria-label="Files created by this assignment"
              >
                {files.map((file) => (
                  <PublishedFile key={artifactKey(file)} file={file} />
                ))}
              </ul>
            )}
            {Boolean(detail.criteria?.length) && (
              <ul
                aria-label="Verified goal requirements"
                className="assignment-plan-list"
              >
                {detail.criteria
                  ?.filter((item) => item.assessment === "satisfied")
                  .map((item) => (
                    <li key={item.key}>{item.statement}</li>
                  ))}
              </ul>
            )}
            {observation ? (
              <details className="assignment-history">
                <summary>How this was verified</summary>
                <Finding
                  label="Independent check"
                  observation={observation}
                  onOpenEvidence={onOpenEvidence}
                  showFinding={files.length > 0}
                />
              </details>
            ) : (
              <p>
                Verification details are unavailable under your current access.
              </p>
            )}
          </section>
        ) : (
          <section
            className="assignment-next"
            data-running={executing}
            aria-label="Current step"
          >
            <div className="assignment-step-header">
              <p className="assignment-step-label">Current step</p>
              {(executing || needsAttention) && (
                <p
                  className="assignment-step-status"
                  data-pending={needsAttention}
                  role="status"
                >
                  {executing
                    ? "Running"
                    : detail.correction_question
                      ? "Your input needed"
                      : detail.can_resume_verification
                        ? "Interrupted"
                        : "Blocked"}
                </p>
              )}
              <h2 role={executing || needsAttention ? undefined : "status"}>
                {currentAction}
              </h2>
            </div>
            {blocker.length > 0 && (
              <AssignmentBlocker>
                {blocker.map((line) => (
                  <p key={line}>{line}</p>
                ))}
                {stoppedDuringAssessment && (
                  <p>
                    This run stopped before it could plan work or request
                    approval.
                  </p>
                )}
              </AssignmentBlocker>
            )}
            {executing && currentStep?.detail && <p>{currentStep.detail}</p>}
            {currentHandoff}
            {executing && progress.running.length > 1 && (
              <div className="assignment-current-context">
                <p>
                  <strong>Also running</strong>
                </p>
                <ul className="assignment-plan-list">
                  {progress.running.slice(1).map((step) => (
                    <li key={step.key}>
                      {planAction(step.action, steering).title}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {!executing && assignment.status === "active" && !active?.wait && (
              <p className="assignment-next-owner">
                Fyralis has the next move.
              </p>
            )}
            {active && !active.wait && active.status === "queued" && (
              <p>Queued to start.</p>
            )}
            {assignment.status === "paused" && (
              <p>Fyralis will continue when you resume this assignment.</p>
            )}
            {assignment.status === "active" &&
              !active &&
              !detail.handoff_step &&
              ["assess", "select", "handoff"].includes(assignment.phase) && (
                <p>
                  Fyralis will check what the goal still needs and save the next
                  step here. You can leave and return to this assignment when
                  you’re ready.
                </p>
              )}
            {assignment.phase === "observe" &&
              assignment.status === "active" && (
                <p>Fyralis is checking the result against the goal.</p>
              )}
            {steering && !executing && (
              <div className="assignment-direction">
                <strong>
                  {savedWork?.plan_needs_revision
                    ? "Direction saved"
                    : planUpdated
                      ? "Revised plan saved"
                      : "Latest direction"}
                </strong>
                <p>{steering}</p>
                {planUpdated && <p>{progress.plan?.reason}</p>}
              </div>
            )}
            {activeStep && (
              <div className="assignment-current">{activeStep}</div>
            )}
            {assignmentControls}
          </section>
        )}
        {onAskAssignment && (
          <button
            type="button"
            className="work-quiet assignment-ask"
            onClick={() => onAskAssignment(assignment.assignment_id, title)}
          >
            Ask Fyralis about this assignment
          </button>
        )}
      </div>
      {inspected && (
        <OperationInspector
          key={operationKey(inspected)}
          operation={inspected}
          operations={operations}
          approvals={approvals}
          trail={trails.get(inspected)}
          onInspect={inspectStep}
          onOpenEvidence={onOpenEvidence}
          onClose={closeStep}
          heading={stepHeading}
        />
      )}
      <div className="assignment-path">
        {hasCompletedDetails && completedPlan}
        {stoppedDuringAssessment &&
          (title !== assignment.title || showOriginalRequest) && (
            <details className="assignment-full-request">
              <summary>Original assignment</summary>
              {title !== assignment.title && (
                <p className="assignment-request">{assignment.title}</p>
              )}
              {showOriginalRequest && (
                <p className="assignment-request">{instruction}</p>
              )}
            </details>
          )}
        {achieved &&
          instruction &&
          instruction !== "Complete this goal." &&
          instruction !== assignment.title && (
            <section
              className="assignment-completion-request"
              aria-label="Original request"
            >
              <h2>What you asked for</h2>
              <GoalReadingPoints text={instruction} />
            </section>
          )}
        {!achieved && (
          <PlanSection label="Remaining">
            {Boolean(detail.criteria?.length) && (
              <ul
                aria-label="What the goal still requires"
                className="assignment-plan-list"
              >
                {detail.criteria
                  ?.filter((item) => item.assessment !== "satisfied")
                  .map((item) => (
                    <li key={item.key}>{item.statement}</li>
                  ))}
              </ul>
            )}
            {savedWork?.plan_needs_revision ? (
              <p>
                Fyralis is reviewing the latest direction before it saves the
                remaining steps.
              </p>
            ) : !progress.plan && detail.saved_change_awaiting_check ? (
              <p>
                Read the saved change independently and compare it with what was
                approved.
              </p>
            ) : !progress.plan && detail.handoff_step ? (
              <p>No further steps are saved.</p>
            ) : !progress.plan && detail.blocker ? (
              <p>{observation?.finding ?? detail.blocker.resolution}</p>
            ) : !progress.plan ? (
              !stoppedDuringAssessment && (
                <p>Fyralis will show the next steps when the plan is saved.</p>
              )
            ) : (
              <>
                {assignment.status === "cancelled" &&
                  plannedSteps.length > 0 && (
                    <p>Unfinished steps from the last saved plan.</p>
                  )}
                {plannedSteps.length > 0 ? (
                  <ul className="assignment-plan-items" role="list">
                    {plannedSteps.map((step) => (
                      <RemainingStep
                        key={`${savedWork?.request.command_id}:${step.key}`}
                        work={savedWork}
                        step={step}
                        change={
                          step.key === approvalStepKey
                            ? approvalAction
                            : undefined
                        }
                        nameStep={namePlanStep}
                        direction={steering}
                        revisedPlan={
                          planUpdated ? progress.plan?.reason : undefined
                        }
                      />
                    ))}
                  </ul>
                ) : executing ? (
                  <p>Fyralis will assess the result against the goal.</p>
                ) : (
                  <p>No later steps are saved yet.</p>
                )}
                {progress.plan.unknowns.length > 0 && (
                  <details className="assignment-history">
                    <summary>Original planning notes</summary>
                    <ul className="assignment-plan-list">
                      {progress.plan.unknowns.map((question, index) => (
                        <li key={index}>{question}</li>
                      ))}
                    </ul>
                  </details>
                )}
              </>
            )}
          </PlanSection>
        )}
        {approvalId && activeStep && (
          <details className="assignment-history">
            <summary>Step controls and activity</summary>
            {activeStep}
          </details>
        )}
        {!achieved && (baseline || observation) && (
          <details className="assignment-history">
            <summary>Earlier findings and sources</summary>
            {observation && !achieved && (
              <Finding
                label="Latest goal assessment"
                observation={observation}
                onOpenEvidence={onOpenEvidence}
              />
            )}
            {baseline && (
              <Finding
                label="Starting point"
                observation={baseline}
                onOpenEvidence={onOpenEvidence}
              />
            )}
          </details>
        )}
        {(previous.length > 0 || earlier_runs.length > 0) && (
          <details className="assignment-history">
            <summary>
              Work history · {previous.length}
              {history_limited ? "+" : ""}
            </summary>
            <HistoricalJobs
              jobs={previous.filter(
                (job) =>
                  job.request.goal_step?.pursuit_id === assignment.pursuit_id,
              )}
            />
            {earlier_runs.map((run) => (
              <details key={run.pursuit_id}>
                <summary>
                  Run {run.number} ·{" "}
                  {run.status === "cancelled"
                    ? "Stopped"
                    : run.status.replaceAll("_", " ")}
                </summary>
                <HistoricalJobs
                  jobs={previous.filter(
                    (job) =>
                      job.request.goal_step?.pursuit_id === run.pursuit_id,
                  )}
                />
              </details>
            ))}
          </details>
        )}
        {(approvalId || achieved) && assignmentControls}
      </div>
    </article>
  );
}

function AssignmentControls({
  assignment,
  canResume,
  canResumeVerification,
  correctionQuestion,
  refresh,
}: {
  assignment: Assignment;
  canResume?: boolean;
  canResumeVerification?: boolean;
  correctionQuestion?: string;
  refresh: () => void;
}) {
  const [pending, setPending] = useGoalDraft<
    Parameters<typeof workApi.controlAssignment>[1] | undefined
  >(`assignment-control:${assignment.pursuit_id}`, undefined);
  const [clarification, setClarification] = useGoalDraft(
    `assignment-clarification:${assignment.pursuit_id}:${assignment.version}`,
    "",
  );
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const control = async (
    kind: Parameters<typeof workApi.controlAssignment>[1]["kind"],
  ) => {
    if (busy) return;
    const command = pending ?? {
      command_id: crypto.randomUUID(),
      expected_version: assignment.version,
      kind,
      ...(kind === "correct" ? { clarification: clarification.trim() } : {}),
    };
    setPending(command);
    setBusy(true);
    setNotice("");
    try {
      await workApi.controlAssignment(assignment, command);
      setPending(undefined);
      if (command.kind === "correct") setClarification("");
    } catch (error) {
      if (
        error instanceof ApiError &&
        error.status >= 400 &&
        error.status < 500
      )
        setPending(undefined);
      setNotice(
        "Fyralis could not confirm that change. Review the current assignment before trying again.",
      );
    } finally {
      setBusy(false);
      refresh();
    }
  };
  return (
    <>
      {notice && <p role="alert">{notice}</p>}
      {pending ? (
        <button disabled={busy} onClick={() => void control(pending.kind)}>
          Check previous change
        </button>
      ) : correctionQuestion ? (
        <form
          onSubmit={(event) => {
            event.preventDefault();
            if (clarification.trim()) void control("correct");
          }}
        >
          <label>
            {correctionQuestion}
            <textarea
              value={clarification}
              onChange={(event) => setClarification(event.target.value)}
              maxLength={2000}
              required
              rows={3}
            />
          </label>
          <button disabled={busy || !clarification.trim()} type="submit">
            Send clarification
          </button>
        </form>
      ) : assignment.status === "active" ||
        assignment.status === "waiting" ||
        (assignment.status === "needs_attention" &&
          assignment.wait_reason === "no_supported_next") ? (
        <button
          className="work-quiet"
          disabled={busy}
          onClick={() => void control("pause")}
        >
          Pause assignment
        </button>
      ) : assignment.current_goal &&
        (assignment.status === "paused" || canResume) ? (
        <button disabled={busy} onClick={() => void control("resume")}>
          Resume assignment
        </button>
      ) : canResumeVerification ? (
        <button
          disabled={busy}
          onClick={() => void control("resume_verification")}
        >
          Resume verification
        </button>
      ) : assignment.status === "needs_attention" &&
        assignment.current_goal &&
        assignment.wait_reason === "goal_achievement_evidence_missing" ? (
        <button disabled={busy} onClick={() => void control("replan")}>
          Reassess goal
        </button>
      ) : null}
    </>
  );
}
