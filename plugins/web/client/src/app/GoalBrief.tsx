import { ReviewDecisionButton } from "./RequestActions";
import { RequirementUpdate, RequirementRecovery } from "./RequirementUpdate";
import { decisionTitle } from "./ExactDecisionReview";
import { GoalCheckMap, CheckIcon, ForwardIcon } from "./GoalVisuals";
import { GoalWorkLaunch } from "./GoalWorkLaunch";
import { AchievedGoalResult, GoalAssignments } from "./WorkAssignment";
import { GoalRecordedWork } from "./GoalRecordedWork";
import { GoalReadingPoints } from "./GoalReadingPoints";
import { WorkspaceSetupHelp } from "./WorkspaceSetupHelp";
import { GoalAssessmentHistory } from "./GoalAssessmentHistory";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import type {
  CompanyProjection,
  GapRead,
  GoalFocus,
  GoalSummary,
  WaitingItem,
} from "../model";
import {
  briefDate,
  goalAssessmentUpdate,
  goalTitle,
  recordSentences,
} from "./goalPresentation";
import { useGoalDraft, useGoalReplyReader } from "./GoalDrafts";
import { replyRequestKey, type DraftRecovery } from "./goalReplies";
import { GoalFollowUp, type FollowUpRequest } from "./GoalFollowUp";
import { nextDraft } from "./goalPresentation";
import { allGoalChecksMet, personalInterventions } from "./goalStructure";
import { GoalInterventionDetails } from "./GoalInterventionDetails";
import {
  decisionsAfterAssessment,
  type DecisionAcknowledgement,
} from "./decisionAcknowledgements";
import type { GoalAttentionIntent, HomeGoal } from "./homeAttention";
import {
  GoalExplainButton,
  type GoalExplainRequest,
} from "./GoalExplainButton";
import "../design/goal-brief.css";
import "../design/goal-cohesion.css";
import {
  GoalConversation,
  type GoalConversationDock,
} from "./GoalConversation";
import "../design/goal-effortless.css";
import type { SourceContext } from "./SourceReading";
import { ReadingArrow } from "./ReadingArrow";

interface Props {
  reviewSuspended?: boolean;
  savedApproaches?: ReactNode;
  goal: GoalSummary;
  decisionAcknowledgements?: DecisionAcknowledgement[];
  personId?: string;
  focus?: GoalFocus;
  company?: CompanyProjection;
  savedOverview?: GapRead;
  loading: boolean;
  failed: boolean;
  waiting: WaitingItem[];
  onOpenEvidence: (id: string, context?: SourceContext) => void;
  onOpenDecision: (id: string) => void;
  canRecordDecision?: boolean;
  onOpenGoal?: (id: string) => void;
  onOpenWork?: (id: string) => void;
  canStartAssignment?: boolean;
  onRetry: () => void;
  refresh?: {
    pending: boolean;
    message?: string;
    error?: string;
    run: () => void;
  };
  findNext?: { pending: boolean; error?: string; run: () => void };
  acceptNext?: { pending: boolean; error?: string; run: () => void };
  feedback?: ReactNode;
  canAsk?: boolean;
  canUpdate?: boolean;
  goalRecord?: ReactNode;
  askDock?: GoalConversationDock;
  askSelection?: { id: string; text: string; goalId: string; version: string };
  onConversationChange?: (available: boolean) => void;
  attention?: GoalAttentionIntent;
  attentionReadPending?: boolean;
  personalNext?: HomeGoal["next"];
  onAttentionHandled?: () => void;
  onExplain?: (request: GoalExplainRequest) => void;
  explainUnavailable?: string;
  purpose?: ReactNode;
  onReturn?: () => void;
  readOnly?: boolean;
  onPrepareWork?: (request: { outcome: string; context: string }) => void;
  resumeDraft?: DraftRecovery & { request: number };
  onResumeDraftHandled?: () => void;
}

function AssessmentAction({
  label,
  guidance,
  pending,
  run,
}: {
  label: string;
  guidance: string;
  pending: boolean;
  run: () => void;
}) {
  const tooltipId = useId();
  const [visible, setVisible] = useState(false);

  return (
    <span
      className="brief-assessment-action"
      onMouseEnter={() => setVisible(true)}
      onMouseLeave={() => setVisible(false)}
    >
      <button
        type="button"
        className="brief-assessment-trigger"
        aria-label={pending ? "Assessing evidence…" : label}
        aria-describedby={tooltipId}
        disabled={pending}
        onFocus={() => setVisible(true)}
        onBlur={() => setVisible(false)}
        onKeyDown={(event) => {
          if (event.key === "Escape" && visible) {
            setVisible(false);
            event.stopPropagation();
          }
        }}
        onClick={() => {
          setVisible(false);
          run();
        }}
      >
        <svg
          aria-hidden="true"
          width="16"
          height="16"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.6"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <path d="M20 11a8 8 0 1 0-2 6.3M20 5v6h-6" />
        </svg>
      </button>
      <span
        id={tooltipId}
        role="tooltip"
        className="goal-explain-tooltip brief-assessment-tooltip"
        hidden={!visible || pending}
      >
        <strong aria-hidden="true">{label}</strong>
        {guidance}
      </span>
    </span>
  );
}

export function GoalBrief({
  reviewSuspended = false,
  savedApproaches,
  goal,
  decisionAcknowledgements = [],
  personId,
  focus: loadedFocus,
  company,
  savedOverview,
  loading,
  failed,
  waiting,
  onOpenEvidence,
  onOpenDecision,
  canRecordDecision,
  onOpenGoal,
  onOpenWork,
  canStartAssignment,
  onRetry,
  refresh,
  findNext,
  acceptNext,
  feedback,
  canAsk = false,
  canUpdate = false,
  goalRecord,
  askDock,
  askSelection,
  onConversationChange,
  attention,
  attentionReadPending = false,
  personalNext,
  onAttentionHandled,
  onExplain,
  explainUnavailable,
  purpose,
  onReturn,
  readOnly = false,
  onPrepareWork,
  resumeDraft,
  onResumeDraftHandled,
}: Props) {
  const replies = useGoalReplyReader();
  const focus = failed ? undefined : loadedFocus;
  const [draftOpen, setDraftOpen] = useState(false);
  const positionId = useId();
  const assessmentDateId = useId();
  const [assessmentDateVisible, setAssessmentDateVisible] = useState(false);
  const [mapExpanded, setMapExpanded] = useState(
    () => !window.matchMedia?.("(max-width: 700px)").matches,
  );
  useEffect(() => {
    const media = window.matchMedia?.("(max-width: 700px)");
    if (!media) return;
    const adapt = () => {
      setMapExpanded(!media.matches);
    };
    media.addEventListener("change", adapt);
    return () => media.removeEventListener("change", adapt);
  }, []);
  const [copyState, setCopyState] = useState<"idle" | "copied" | "failed">(
    "idle",
  );
  const [confirmNext, setConfirmNext] = useState(false);
  const [followUpRequest, setFollowUpRequest] = useState<
    FollowUpRequest & { assessmentId: string }
  >();
  const stepReceiptRef = useRef<HTMLParagraphElement>(null);
  const stepConfirmationRef = useRef<HTMLDivElement>(null);
  const briefRef = useRef<HTMLDivElement>(null);
  const handledAttention = useRef<number | undefined>(undefined);
  const [attentionHighlight, setAttentionHighlight] =
    useState<GoalAttentionIntent["target"]>();
  const [attentionChanged, setAttentionChanged] = useState(false);
  const [resumeNotice, setResumeNotice] = useState("");
  // Keep the overview the user just read while the richer detail is loading.
  // A failed detail read or a different Goal version must not release it.
  const cardGap = !failed && loading && !focus ? savedOverview : undefined;
  const gap =
    focus?.gap.goal_version_id === goal.version_id
      ? focus.gap
      : cardGap?.goal_version_id === goal.version_id
        ? cardGap
        : undefined;
  const hasAssessment = Boolean(gap?.assessment_id);
  const recordedChoices = decisionsAfterAssessment(
    decisionAcknowledgements,
    goal,
    gap,
  );
  const beforeDecision = recordedChoices.length > 0;
  const [editedDraft, setEditedDraft, markDraftSafe] = useGoalDraft<
    string | undefined
  >(
    `recommendation:${goal.goal_id}:${goal.version_id}:${gap?.assessment_id}:${focus?.latest_next?.run_id}`,
    undefined,
    (value) => Boolean(value?.trim()),
    (value) => ({
      title: `Follow-up · ${goalTitle(goal, gap)}`,
      goalId: goal.goal_id,
      content: value ?? "",
    }),
  );
  const title = goalTitle(
    goal,
    gap ??
      (failed
        ? undefined
        : company?.goal_gaps?.find(
            (item) =>
              item.goal_id === goal.goal_id &&
              item.gap.goal_version_id === goal.version_id,
          )?.gap),
  );
  const date = hasAssessment ? gap?.assessed_at : undefined;
  const stale = hasAssessment && gap?.freshness !== "current";
  const closed = goal.status === "closed";
  const achieved = closed && goal.close_reason === "achieved";
  const completion =
    focus?.goal.version_id === goal.version_id ? focus.completion : undefined;
  const assessmentUpdate = goalAssessmentUpdate(goal, gap);
  const conditions = hasAssessment ? (gap?.conditions ?? []) : [];
  const interventions = personalInterventions(goal, gap, personId);
  const [selectedCheckId, setSelectedCheckId] = useGoalDraft<
    string | undefined
  >(
    `goal-check:${goal.goal_id}:${goal.version_id}:${gap?.assessment_id}`,
    undefined,
  );
  const selectedCheck =
    conditions.find((item) => item.condition_id === selectedCheckId) ??
    conditions.find((item) =>
      interventions.some(
        (request) => request.conditionId === item.condition_id,
      ),
    ) ??
    conditions.find((item) => item.status === "blocked") ??
    conditions.find((item) => item.status !== "satisfied") ??
    conditions[0];
  const selectCheck = (condition: (typeof conditions)[number]) =>
    setSelectedCheckId(condition.condition_id);
  const checkPanelId = (id: string) =>
    `${positionId}-check-${conditions.findIndex((item) => item.condition_id === id)}`;
  // Group wording only; each issued condition keeps its own reply/source controls.
  const checksMet = allGoalChecksMet(goal, gap) && !beforeDecision;
  const personalRequest = interventions.length > 0 || waiting.length > 0;
  const remainingConditions = conditions
    .filter((item) => item.status !== "satisfied")
    .sort(
      (a, b) => Number(b.status === "blocked") - Number(a.status === "blocked"),
    );
  const completionHeading = "Path to completion";
  const checkGroups = [
    ...remainingConditions
      .reduce((groups, condition) => {
        const actions = interventions.filter(
          (item) => item.conditionId === condition.condition_id,
        );
        const key = actions.length
          ? JSON.stringify(
              actions.map((item) => [item.person_id, item.action]).sort(),
            )
          : condition.condition_id;
        const group = groups.get(key) ?? [];
        group.push(condition);
        groups.set(key, group);
        return groups;
      }, new Map<string, typeof remainingConditions>())
      .values(),
  ];
  const checkInput = (conditionId: string, grouped = false) =>
    interventions
      .filter((item) => item.conditionId === conditionId)
      .map((intervention, index) => {
        const condition = conditions.find(
          (item) => item.condition_id === conditionId,
        );
        const contextEvidenceIds =
          index === 0 ? [...new Set(condition?.evidence_ids ?? [])] : [];
        return (
          <GoalInterventionDetails
            key={`${intervention.conditionId}:${intervention.interventionIndex}`}
            requestKey={replyRequestKey(
              intervention.conditionId,
              intervention.interventionIndex,
            )}
            reviewLabel={
              !stale &&
              !beforeDecision &&
              !closed &&
              condition?.status === "blocked" &&
              intervention.kind !== "confirm"
                ? "Review blocker"
                : undefined
            }
            compact
            showAction={!grouped}
            secondary={waiting.length > 0}
            contextEvidenceIds={contextEvidenceIds}
            checkContext={
              index === 0 ? (
                <>
                  <span className="brief-source-links">
                    {contextEvidenceIds.map((id, sourceIndex) => (
                      <button
                        className="brief-source"
                        key={id}
                        onClick={() =>
                          onOpenEvidence(id, { claim: condition?.summary })
                        }
                      >
                        {contextEvidenceIds.length === 1
                          ? "Source"
                          : `Source ${sourceIndex + 1}`}{" "}
                        <ReadingArrow />
                      </button>
                    ))}
                  </span>
                </>
              ) : undefined
            }
            intervention={intervention}
            replySaved={
              replies(
                goal,
                gap,
                replyRequestKey(
                  intervention.conditionId,
                  intervention.interventionIndex,
                ),
              ).complete
            }
            updateMessage={goalAssessmentUpdate(goal, gap)?.message}
            onOpenSource={onOpenEvidence}
            onPrepare={() => {
              setSelectedCheckId(intervention.conditionId);
              setFollowUpRequest({
                conditionId: intervention.conditionId,
                assessmentId: gap!.assessment_id!,
                interventionIndex: intervention.interventionIndex,
              });
            }}
          />
        );
      });
  const satisfiedConditions = conditions.filter(
    (item) => item.status === "satisfied",
  );
  const workForCheck = (conditionId: string) => {
    const linkedIds = new Set(
      focus?.execution_coverage
        .filter((item) => item.gap_condition_id === conditionId)
        .flatMap((item) => item.workstream_ids),
    );
    return (focus?.workstreams ?? []).filter(
      (work) =>
        work.goal_id === goal.goal_id &&
        (work.target_condition_ids.includes(conditionId) ||
          linkedIds.has(work.workstream_id)),
    );
  };
  const conditionWorkIds = new Set(
    conditions.flatMap((condition) =>
      workForCheck(condition.condition_id).map((work) => work.workstream_id),
    ),
  );
  const otherWork = (focus?.workstreams ?? []).filter(
    (work) =>
      work.goal_id === goal.goal_id &&
      !conditionWorkIds.has(work.workstream_id),
  );
  const checkWork = (condition: (typeof conditions)[number]) => {
    const works = workForCheck(condition.condition_id);
    const coverage = focus?.execution_coverage.find(
      (item) => item.gap_condition_id === condition.condition_id,
    );
    const blocker = coverage?.blocker_summary;
    const distinctBlocker = blocker && blocker !== condition.summary;
    const coverageNote =
      coverage && coverage.coverage !== "unknown"
        ? coverage.coverage === "covered"
          ? "Work is linked to this check; completion is assessed separately."
          : coverage.coverage === "partially_covered"
            ? "Recorded work covers part of this check."
            : "No work is linked to this check in the saved assessment."
        : undefined;
    return works.length ||
      distinctBlocker ||
      (coverage && coverage.coverage !== "unknown") ? (
      <section
        className="goal-linked-work"
        aria-label={`Recorded work for ${condition.label}`}
      >
        {works.length > 0 && (
          <p className="goal-linked-work-label">Connected work</p>
        )}
        <GoalRecordedWork
          works={works}
          compact
          coverageNote={coverageNote}
          conditionLabel={condition.label}
          onOpenEvidence={onOpenEvidence}
        />
        {distinctBlocker && (
          <p className="goal-work-blocker" data-ask-passage>
            {blocker}
          </p>
        )}
        {!works.length && coverageNote && (
          <p className="goal-coverage-note">{coverageNote}</p>
        )}
      </section>
    ) : null;
  };
  const explain = (
    label: string,
    passage: string,
    question = `Explain “${label}” for this goal. What does it mean, why does it matter, and what would move the goal forward?`,
    evidenceId?: string,
  ) =>
    onExplain ? (
      <GoalExplainButton
        label={label}
        disabled={!canAsk || Boolean(explainUnavailable)}
        disabledReason={
          !canAsk ? "Ask is unavailable in this workspace." : explainUnavailable
        }
        onClick={() => onExplain({ label, passage, question, evidenceId })}
      />
    ) : null;
  const checkPassage = (condition: (typeof conditions)[number]) =>
    [
      `Check: ${condition.label}`,
      `Recorded state: ${condition.status}`,
      condition.summary,
      ...(condition.interventions ?? []).map(
        (item) =>
          `Recorded request: ${item.action}\nWhy: ${item.reason}\nIntended effect: ${item.intended_effect}`,
      ),
    ].join("\n");
  const blockedWork =
    focus?.workstreams.filter((item) => item.status === "blocked") ?? [];
  const movement = company?.state_changes
    ?.filter((item) =>
      item.goal_impacts.some((impact) => impact.goal_id === goal.goal_id),
    )
    .sort((a, b) => b.occurred_at.localeCompare(a.occurred_at))[0];
  const summary = achieved
    ? "This Goal was closed as achieved."
    : hasAssessment
      ? (gap?.brief?.position ??
        gap?.answer?.segments.find((segment) => segment.factual)?.text ??
        "A concise summary is not recorded for this assessment. Check its conditions or refresh it.")
      : assessmentUpdate
        ? "The recorded goal, decisions and original sources are available below."
        : gap?.freshness === "unavailable"
          ? "A current progress assessment isn’t available. The recorded goal, decisions and original sources are available below."
          : "Progress, blockers and a next move haven’t been assessed yet. The goal record is available below.";
  const sourceIds = [
    ...new Set(
      hasAssessment
        ? [
            ...(gap?.brief?.evidence_ids ?? []),
            ...(gap?.answer?.segments.flatMap((segment) =>
              segment.citations.map((item) => item.evidence_id),
            ) ?? []),
            ...conditions.flatMap((condition) => [
              ...condition.evidence_ids,
              ...(condition.interventions?.flatMap(
                (item) => item.evidence_ids,
              ) ?? []),
            ]),
          ]
        : (goal.source_evidence_ids ?? []),
    ),
  ];
  const citedSourceIds = new Set(
    hasAssessment && gap?.freshness !== "unavailable"
      ? (gap?.answer?.segments.flatMap((segment) =>
          segment.citations.map((citation) => citation.evidence_id),
        ) ?? [])
      : [],
  );
  const additionalSourceIds = sourceIds.filter((id) => !citedSourceIds.has(id));
  const nextRun = focus?.latest_next;
  const nextMatches =
    nextRun?.goal_version_id === goal.version_id &&
    nextRun.gap_assessment_id === gap?.assessment_id;
  const currentInquiry = nextMatches ? nextRun?.current_inquiry : undefined;
  const next =
    nextMatches && (!currentInquiry || currentInquiry.status === "open")
      ? nextRun?.answer?.goal_next?.recommendation
      : undefined;
  const nextCurrent =
    nextMatches &&
    gap?.freshness === "current" &&
    nextRun?.freshness === "current" &&
    nextRun.status === "completed";
  useEffect(() => {
    if (confirmNext)
      stepConfirmationRef.current?.focus({ preventScroll: true });
  }, [confirmNext]);
  useEffect(() => {
    if (confirmNext && nextMatches && nextRun?.acceptance) {
      stepReceiptRef.current?.focus();
      setConfirmNext(false);
    }
  }, [confirmNext, nextMatches, nextRun?.acceptance]);
  useEffect(() => {
    setDraftOpen(false);
    setCopyState("idle");
    setConfirmNext(false);
  }, [goal.version_id, gap?.assessment_id, nextRun?.run_id]);
  useEffect(() => {
    setFollowUpRequest(undefined);
  }, [goal.version_id, gap?.assessment_id, gap?.freshness, failed, personId]);
  useEffect(() => {
    if (
      !resumeDraft ||
      resumeDraft.goalId !== goal.goal_id ||
      loading ||
      attentionReadPending ||
      (!focus && !failed)
    )
      return;
    const valid =
      !failed &&
      !closed &&
      resumeDraft.versionId === goal.version_id &&
      resumeDraft.assessmentId === gap?.assessment_id &&
      gap?.freshness === "current" &&
      gap.conditions.some(
        (condition) => condition.condition_id === resumeDraft.conditionId,
      ) &&
      (resumeDraft.interventionIndex === undefined ||
        interventions.some(
          (item) =>
            item.conditionId === resumeDraft.conditionId &&
            item.interventionIndex === resumeDraft.interventionIndex,
        ));
    if (valid) {
      setResumeNotice("");
      const check = conditions.find(
        (item) => item.condition_id === resumeDraft.conditionId,
      );
      if (check) selectCheck(check);
      setFollowUpRequest({
        conditionId: resumeDraft.conditionId!,
        interventionIndex: resumeDraft.interventionIndex,
        assessmentId: gap!.assessment_id!,
        resume: true,
      });
    } else
      setResumeNotice(
        "This request has changed. Your original writing is still in Unsent writing; review the current goal before reusing it.",
      );
    onResumeDraftHandled?.();
  }, [
    resumeDraft?.request,
    loading,
    attentionReadPending,
    failed,
    focus,
    goal.version_id,
    gap?.assessment_id,
  ]);
  const nextTitle = next
    ? next.type === "question"
      ? (currentInquiry?.question ?? next.question)
      : next.type === "action"
        ? next.statement
        : next.desired_state
    : undefined;
  const nextWhy = next?.rationale;
  const defaultDraft = nextDraft(next, currentInquiry);
  const draft = editedDraft ?? defaultDraft;
  const decisionAction = (canRecordDecision ?? !readOnly) ? "Review" : "View";
  const showPersonalNext = personalNext && personalNext.text !== nextTitle;
  const assignment = onOpenWork && personId && !achieved && (
    <GoalAssignments
      goalId={goal.goal_id}
      onOpenWork={onOpenWork}
      startVersion={
        canStartAssignment &&
        !personalRequest &&
        !beforeDecision &&
        goal.status === "active" &&
        goal.standing === "declared" &&
        focus?.goal.version_id === goal.version_id
          ? goal.version_id
          : undefined
      }
    />
  );

  const sources = (ids: string[], label = "Source", claim?: string) => {
    const unique = [...new Set(ids)];
    return unique.length ? (
      <span className="brief-source-links">
        {unique.map((id, index) => (
          <button
            className="brief-source"
            key={id}
            onClick={() =>
              claim ? onOpenEvidence(id, { claim }) : onOpenEvidence(id)
            }
          >
            {label}
            {unique.length > 1 ? ` ${index + 1}` : ""} <ReadingArrow />
          </button>
        ))}
      </span>
    ) : null;
  };

  const decisionItems = waiting.map((item, index) => (
    <article
      className="brief-request-row"
      key={item.item_id}
      data-goal-decision={item.item_id}
      data-attention-target={
        attentionHighlight?.kind === "decision" &&
        attentionHighlight.id === item.item_id
      }
    >
      <p className="brief-request-title">
        {!item.blocking_goal_ids.includes(goal.goal_id) && (
          <small className="brief-decision-scope">
            Decision on supporting work
          </small>
        )}
        {decisionTitle(item.title)}
      </p>
      {explain(
        decisionTitle(item.title),
        [item.title, item.why, item.required_input].filter(Boolean).join("\n"),
      )}
      <ReviewDecisionButton
        className={`brief-request-action ${index === 0 ? "brief-primary" : "brief-secondary"}`}
        aria-label={`${decisionAction} ${item.type}: ${decisionTitle(item.title)}`}
        onClick={() => onOpenDecision(item.item_id)}
      >
        {`${decisionAction} ${item.type}`}
      </ReviewDecisionButton>
      <details className="brief-request-context">
        <summary>Why this needs you</summary>
        <p>{item.why}</p>
        {item.required_input && item.required_input !== item.title && (
          <p>{item.required_input}</p>
        )}
      </details>
    </article>
  ));

  // Establish the situation and checks before showing the founder contribution.
  const nextMove = !closed &&
    Boolean(
      next ||
      personalNext ||
      nextMatches ||
      (findNext && goal.standing === "declared"),
    ) &&
    !checksMet &&
    !beforeDecision &&
    hasAssessment &&
    focus && (
      <section
        className="brief-next-move brief-optional-next"
        data-goal-next
        data-attention-target={attentionHighlight?.kind === "next"}
        aria-label="Suggested next action for this goal"
      >
        <div>
          <h3>Suggested next action</h3>
          {showPersonalNext && (
            <div className="brief-personal-suggestion">
              <p>{personalNext.text}</p>
              <p className="brief-scope-note">{personalNext.reason}</p>
              {personalNext.sources.map((id, index) => (
                <button
                  className="brief-source"
                  key={id}
                  onClick={() => onOpenEvidence(id)}
                >
                  Suggestion source {index + 1} <ReadingArrow />
                </button>
              ))}
            </div>
          )}
          {showPersonalNext && !personalRequest && !stale && assignment}
          {next ? (
            <>
              <div className="brief-next-choice">
                <strong>
                  {nextTitle && nextTitle.length > 160
                    ? nextTitle.slice(0, 157) + "…"
                    : nextTitle}
                </strong>
                <button
                  className="brief-secondary"
                  aria-expanded={draftOpen}
                  onClick={() => {
                    setDraftOpen(!draftOpen);
                    setCopyState("idle");
                  }}
                >
                  {draftOpen ? "Close review" : "Review next step"}
                </button>
              </div>
              {next && (
                <small className="brief-scope-note">
                  {beforeDecision
                    ? "This suggestion was saved before your decision. Review it against the choice you just recorded."
                    : focus?.latest_next?.freshness === "historical" || stale
                      ? "Earlier proposal. Check the latest position before acting."
                      : "A saved suggestion, not an assignment to you. Review who should take it forward."}
                </small>
              )}
            </>
          ) : (
            !personalNext && (
              <p className="brief-scope-note">
                {goal.standing !== "declared"
                  ? "This is a proposed pursuit. Confirm that it is your Goal before asking for an action recommendation."
                  : !hasAssessment || stale
                    ? "A current assessment is needed before recommending a next move."
                    : nextMatches && nextRun?.status === "failed"
                      ? "The last attempt could not produce a next move. Your assessment is saved."
                      : nextMatches && nextRun?.status === "indeterminate"
                        ? "The last attempt needs review before continuing. Your assessment is saved."
                        : nextMatches &&
                            ["pending", "running"].includes(
                              nextRun?.status ?? "",
                            )
                          ? "A next move is being prepared. Your assessment is saved."
                          : nextMatches &&
                              nextRun?.answer?.goal_next?.status === "no_next"
                            ? "The assessment does not warrant a useful next commitment right now."
                            : nextMatches &&
                                nextRun?.answer?.goal_next?.status ===
                                  "insufficient_context"
                              ? "More evidence is needed to recommend a useful next move."
                              : "A next move has not been generated for this assessment yet."}
              </p>
            )
          )}
          {!showPersonalNext && !personalRequest && !stale && assignment}
          {findNext &&
            !beforeDecision &&
            (!next || draftOpen) &&
            hasAssessment &&
            gap?.freshness === "current" &&
            goal.standing === "declared" && (
              <div className="brief-refresh">
                <button
                  className="brief-secondary"
                  disabled={findNext.pending || refresh?.pending}
                  onClick={findNext.run}
                >
                  {findNext.pending
                    ? "Finding next move…"
                    : next
                      ? "Reconsider next move"
                      : "Find next move"}
                </button>
                {findNext.error && <p role="alert">{findNext.error}</p>}
              </div>
            )}
          {!waiting.length && !interventions.length && draftOpen && next && (
            <div className="brief-draft">
              <p>{nextWhy}</p>
              {(nextCurrent || currentInquiry) && (
                <details>
                  <summary>Prepare a message to share</summary>
                  <label htmlFor="goal-update-draft">
                    Proposed next move · edit before sharing
                  </label>
                  <textarea
                    id="goal-update-draft"
                    value={draft}
                    onChange={(event) => {
                      setEditedDraft(event.target.value);
                      setCopyState("idle");
                    }}
                    rows={8}
                  />
                  <div>
                    <button
                      className="brief-primary"
                      disabled={!draft.trim()}
                      onClick={async () => {
                        try {
                          await navigator.clipboard.writeText(draft);
                          setCopyState("copied");
                          markDraftSafe();
                        } catch {
                          setCopyState("failed");
                        }
                      }}
                    >
                      Copy draft
                    </button>
                    <span role="status">
                      {copyState === "copied"
                        ? "Copied. Ready for you to share."
                        : copyState === "failed"
                          ? "Select the draft and copy it manually."
                          : "This prepares a draft; nothing is sent."}
                    </span>
                  </div>
                </details>
              )}
            </div>
          )}
          {!waiting.length &&
            draftOpen &&
            next &&
            nextCurrent &&
            nextRun?.proposal_digest &&
            !nextRun.acceptance &&
            nextRun.owner_choice?.status !== "missing_requirements" &&
            acceptNext && (
              <div className="brief-track-step">
                {confirmNext ? (
                  <div
                    ref={stepConfirmationRef}
                    role="region"
                    aria-label="Confirm next step"
                    tabIndex={-1}
                  >
                    <p>
                      {next.type === "question"
                        ? next.purpose === "owner_choice"
                          ? "Open a request to review and record this choice?"
                          : "Open this question for investigation in Fyralis?"
                        : next.type === "goal"
                          ? "Create and track this supporting goal?"
                          : "Record this recommendation as adopted?"}{" "}
                      This does not send a message or carry out the work.
                    </p>
                    <button
                      onClick={(event) => {
                        setConfirmNext(false);
                        const trigger = event.currentTarget
                          .closest(".brief-track-step")
                          ?.querySelector<HTMLElement>("[data-track-trigger]");
                        requestAnimationFrame(() =>
                          trigger?.focus({ preventScroll: true }),
                        );
                      }}
                    >
                      Cancel
                    </button>
                    <button
                      className="brief-primary"
                      disabled={acceptNext.pending}
                      onClick={() => {
                        acceptNext.run();
                      }}
                    >
                      {acceptNext.pending
                        ? "Saving…"
                        : next.type === "question"
                          ? next.purpose === "owner_choice"
                            ? "Open decision request"
                            : "Open question"
                          : next.type === "goal"
                            ? "Create supporting goal"
                            : "Adopt recommendation"}
                    </button>
                  </div>
                ) : null}
                <button
                  className="brief-primary"
                  data-track-trigger
                  hidden={confirmNext}
                  disabled={acceptNext.pending}
                  onClick={() => setConfirmNext(true)}
                >
                  {next.type === "question"
                    ? next.purpose === "owner_choice"
                      ? "Review choice"
                      : "Open question"
                    : next.type === "goal"
                      ? "Track supporting goal"
                      : "Adopt recommendation"}
                </button>
                {acceptNext.error && <p role="alert">{acceptNext.error}</p>}
              </div>
            )}
          {nextCurrent &&
            next?.type === "question" &&
            next.purpose === "owner_choice" &&
            nextRun?.owner_choice?.status === "missing_requirements" && (
              <p className="brief-scope-note">
                This choice cannot be opened yet:{" "}
                {nextRun.owner_choice.missing_requirements
                  .map((item) => item.replaceAll("_", " "))
                  .join(", ")}
                . No choice has been recorded.
              </p>
            )}
          {nextMatches && nextRun?.acceptance && (
            <p
              className="brief-action-receipt"
              role="status"
              ref={stepReceiptRef}
              tabIndex={-1}
            >
              {nextRun.acceptance.status === "inquiry"
                ? "Question opened for investigation."
                : ["goal", "reused_goal"].includes(nextRun.acceptance.status)
                  ? "Supporting goal recorded."
                  : nextRun.acceptance.status === "rejected"
                    ? "This suggestion was not accepted."
                    : nextRun.acceptance.status === "owner_choice"
                      ? nextRun.owner_choice?.status === "recorded"
                        ? "Your choice is saved."
                        : "A decision request is open. Review its options to record your choice."
                      : "Recommendation saved."}{" "}
              {nextRun.acceptance.status === "recommendation_only"
                ? "Share the next step with the person taking it forward. Nothing has been sent."
                : "Nothing has been sent. The goal will reflect new evidence when reassessed."}
              {nextRun.acceptance.status === "owner_choice" &&
                nextRun.acceptance.destination_id && (
                  <button
                    onClick={() =>
                      onOpenDecision(nextRun.acceptance!.destination_id!)
                    }
                  >
                    Review decision request
                  </button>
                )}
              {nextRun.acceptance.destination_id &&
                ["goal", "reused_goal"].includes(nextRun.acceptance.status) &&
                onOpenGoal && (
                  <button
                    onClick={() =>
                      onOpenGoal(nextRun.acceptance!.destination_id!)
                    }
                  >
                    Open supporting goal
                  </button>
                )}
            </p>
          )}
          {!stale && savedApproaches}
        </div>
      </section>
    );

  const updateRequirement = (condition: (typeof conditions)[number]) => (
    <RequirementUpdate
      key={`${goal.goal_id}:${condition.condition_id}`}
      goal={goal}
      assessmentId={gap?.assessment_id}
      condition={condition}
      allowed={canUpdate}
      primary={!personalRequest && !closed && condition.status !== "satisfied"}
      onOpenEvidence={onOpenEvidence}
      onReview={onRetry}
    />
  );

  const renderCheckGroups = (groups: typeof checkGroups) => (
    <ol className="goal-thread-list">
      {groups.map((group) => {
        const shared = group.length > 1;
        const actions = interventions.filter(
          (item) => item.conditionId === group[0].condition_id,
        );
        return (
          <li
            key={group[0].condition_id}
            hidden={
              !group.some(
                (item) => item.condition_id === selectedCheck?.condition_id,
              )
            }
          >
            <article
              className="goal-progress-thread"
              data-personal={actions.length > 0}
              data-attention-target={
                attentionHighlight?.kind === "condition" &&
                group.some(
                  (condition) =>
                    condition.condition_id === attentionHighlight.id,
                )
              }
              data-blocked={group.some((item) => item.status === "blocked")}
              aria-label={
                shared
                  ? [...new Set(actions.map((item) => item.action))].join(" · ")
                  : group[0].label
              }
            >
              {shared && (
                <h3>
                  {[...new Set(actions.map((item) => item.action))].join(" · ")}
                </h3>
              )}
              {group.map((condition) => (
                <div
                  className="goal-thread-check"
                  id={checkPanelId(condition.condition_id)}
                  key={condition.condition_id}
                  data-status={condition.status}
                  data-goal-condition={condition.condition_id}
                  tabIndex={-1}
                >
                  {interventions.some(
                    (item) => item.conditionId === condition.condition_id,
                  ) ? (
                    <>
                      <div className="goal-check-heading">
                        {condition.status !== "unknown" ? (
                          <CheckIcon status={condition.status} />
                        ) : (
                          <span aria-hidden="true" />
                        )}
                        <strong>{condition.label}</strong>
                        <small>
                          {condition.status === "blocked"
                            ? "Blocked"
                            : condition.status === "unsatisfied"
                              ? "Still needed"
                              : ""}
                          {!beforeDecision && (
                            <span className="goal-input-label">
                              {interventions
                                .filter(
                                  (item) =>
                                    item.conditionId === condition.condition_id,
                                )
                                .every(
                                  (item) =>
                                    replies(
                                      goal,
                                      gap,
                                      replyRequestKey(
                                        item.conditionId,
                                        item.interventionIndex,
                                      ),
                                    ).complete,
                                )
                                ? "Reply saved"
                                : readOnly
                                  ? "Recorded request"
                                  : "Needs you"}
                            </span>
                          )}
                        </small>
                        {explain(
                          condition.label,
                          checkPassage(condition),
                          undefined,
                          condition.evidence_ids[0],
                        )}
                      </div>
                      <div className="goal-thread-input">
                        {checkInput(condition.condition_id, shared)}
                      </div>
                      <GoalReadingPoints
                        className="goal-check-situation"
                        text={condition.summary}
                      />
                      {checkWork(condition)}
                      {updateRequirement(condition)}
                    </>
                  ) : (
                    <div className="goal-check-disclosure">
                      <details
                        className="brief-check-row"
                        open={group.some(
                          (item) =>
                            item.condition_id === selectedCheck?.condition_id,
                        )}
                      >
                        <summary>
                          {condition.status !== "unknown" ? (
                            <CheckIcon status={condition.status} />
                          ) : (
                            <span aria-hidden="true" />
                          )}
                          <span className="goal-check-title">
                            <strong>{condition.label}</strong>
                            <small>
                              {condition.status === "blocked"
                                ? "Blocked"
                                : condition.status === "unsatisfied"
                                  ? "Still needed"
                                  : ""}
                            </small>
                          </span>
                          <ForwardIcon down />
                        </summary>
                        <div className="brief-condition-content">
                          <GoalReadingPoints text={condition.summary} />
                          {checkWork(condition)}
                          {sources(
                            condition.evidence_ids,
                            "Source",
                            condition.summary,
                          )}
                          {updateRequirement(condition)}
                          {!closed &&
                            gap &&
                            !beforeDecision &&
                            waiting.length === 0 &&
                            interventions.length === 0 && (
                              <div className="goal-check-action">
                                <button
                                  className={`brief-condition-follow-up ${canUpdate ? "brief-secondary" : "brief-primary"}`}
                                  aria-label={`Draft follow-up for ${condition.label}`}
                                  onClick={() => {
                                    selectCheck(condition);
                                    setFollowUpRequest({
                                      conditionId: condition.condition_id,
                                      assessmentId: gap.assessment_id!,
                                    });
                                  }}
                                >
                                  Draft follow-up
                                  <ForwardIcon />
                                </button>
                                <small>Optional · nothing is sent</small>
                              </div>
                            )}
                        </div>
                      </details>
                      {explain(
                        condition.label,
                        checkPassage(condition),
                        undefined,
                        condition.evidence_ids[0],
                      )}
                    </div>
                  )}
                </div>
              ))}
            </article>
          </li>
        );
      })}
    </ol>
  );
  const waitingIdentity = waiting.map((item) => item.item_id).join("|");
  const revealCheck = (condition: (typeof conditions)[number]) => {
    selectCheck(condition);
    if (window.matchMedia?.("(max-width: 700px)").matches)
      setMapExpanded(false);
    const root = briefRef.current;
    const item = [
      ...(root?.querySelectorAll<HTMLElement>("[data-goal-condition]") ?? []),
    ].find((el) => el.dataset.goalCondition === condition.condition_id);
    if (!item) return;
    const detail = item.querySelector<HTMLDetailsElement>(".brief-check-row");
    if (detail) detail.open = true;
    for (
      let parent = item.parentElement;
      parent && root?.contains(parent);
      parent = parent.parentElement
    )
      if (parent instanceof HTMLDetailsElement) parent.open = true;
    if (gap?.assessment_id)
      setAttentionHighlight({
        kind: "condition",
        id: condition.condition_id,
        assessmentId: gap.assessment_id,
        goalVersionId: goal.version_id,
      });
    const control =
      item.querySelector<HTMLElement>("[data-goal-request-key]") ??
      item.querySelector<HTMLElement>(
        "button:not(.goal-explain-button), summary",
      ) ??
      item;
    requestAnimationFrame(() => {
      control.focus({ preventScroll: true });
      item.scrollIntoView?.({ block: "center", behavior: "auto" });
    });
  };
  useEffect(() => {
    if (
      !attention ||
      reviewSuspended ||
      attention.goalId !== goal.goal_id ||
      handledAttention.current === attention.request ||
      !briefRef.current
    )
      return;
    const target = attention.target;
    if (
      target.kind !== "decision" &&
      (!focus || loading || failed || attentionReadPending)
    )
      return;
    const current =
      target.kind === "decision" ||
      (target.goalVersionId === goal.version_id &&
        target.assessmentId === gap?.assessment_id &&
        gap?.freshness === "current" &&
        !closed);
    const root = briefRef.current;
    let item: HTMLElement | undefined;
    if (current) {
      if (target.kind === "decision")
        item = [
          ...root.querySelectorAll<HTMLElement>("[data-goal-decision]"),
        ].find((el) => el.dataset.goalDecision === target.id);
      else if (target.kind === "condition")
        item = [
          ...root.querySelectorAll<HTMLElement>("[data-goal-condition]"),
        ].find((el) => el.dataset.goalCondition === target.id);
      else
        item = root.querySelector<HTMLElement>("[data-goal-next]") ?? undefined;
    }
    const control =
      target.kind === "condition" && target.requestKey && item
        ? [
            ...item.querySelectorAll<HTMLElement>("[data-goal-request-key]"),
          ].find((el) => el.dataset.goalRequestKey === target.requestKey)
        : undefined;
    if (target.kind === "condition" && target.requestKey && !control)
      item = undefined;
    // A native read may replace the Home snapshot. Never revive an obsolete request.
    if (!item) {
      if (loading) return;
      setAttentionChanged(true);
      handledAttention.current = attention.request;
      onAttentionHandled?.();
      requestAnimationFrame(() => {
        if (
          !root.isConnected ||
          root.closest(".workspace-hidden, [hidden]") ||
          document.activeElement?.closest(
            '#ask-entry, .ask-conversation, [role="dialog"]',
          )
        )
          return;
        const notice = root.querySelector<HTMLElement>(
          "[data-attention-changed]",
        );
        notice?.focus({ preventScroll: true });
        notice?.scrollIntoView?.({ block: "center", behavior: "auto" });
      });
      return;
    }
    const arrived = item;
    if (target.kind === "condition") {
      const check = conditions.find(
        (condition) => condition.condition_id === target.id,
      );
      if (check) selectCheck(check);
    }
    const checkDetail =
      arrived.querySelector<HTMLDetailsElement>(".brief-check-row");
    if (checkDetail) checkDetail.open = true;
    if (arrived instanceof HTMLDetailsElement) arrived.open = true;
    for (
      let parent = arrived.parentElement;
      parent && root.contains(parent);
      parent = parent.parentElement
    )
      if (parent instanceof HTMLDetailsElement) parent.open = true;
    setAttentionHighlight(target);
    setAttentionChanged(false);
    handledAttention.current = attention.request;
    requestAnimationFrame(() => {
      if (
        !arrived.isConnected ||
        arrived.closest(".workspace-hidden, [hidden]") ||
        document.activeElement?.closest(
          '#ask-entry, .ask-conversation, [role="dialog"]',
        )
      )
        return;
      const overview =
        target.kind === "next"
          ? root.querySelector<HTMLElement>(".brief-header")
          : undefined;
      const focusTarget =
        control ??
        overview?.querySelector<HTMLElement>("h1") ??
        arrived.querySelector<HTMLElement>("[data-goal-request-key]") ??
        arrived.querySelector<HTMLElement>(
          "button:not(.goal-explain-button), summary",
        ) ??
        arrived;
      focusTarget.focus({ preventScroll: true });
      (overview ?? arrived).scrollIntoView?.({
        block: overview ? "start" : "center",
        behavior: "auto",
      });
    });
    onAttentionHandled?.();
  }, [
    reviewSuspended,
    attention?.request,
    attentionReadPending,
    goal.goal_id,
    goal.version_id,
    gap?.assessment_id,
    gap?.freshness,
    loading,
    failed,
    waitingIdentity,
  ]);

  const historicalPosition = Boolean(
    closed || stale || beforeDecision || assessmentUpdate,
  );
  const assessmentAction =
    refresh &&
    !closed &&
    !loading &&
    (stale || !hasAssessment || beforeDecision)
      ? refresh
      : undefined;
  const assessmentGuidance = [
    stale && !beforeDecision ? "This is the last known position." : null,
    gap?.freshness === "unavailable"
      ? "Company records have changed or this saved assessment cannot be reauthorized as current."
      : null,
    "Check the latest evidence to see where this goal stands.",
  ]
    .filter(Boolean)
    .join(" ");
  const assessmentFeedback = assessmentAction?.pending
    ? (assessmentAction.message ??
      (assessmentUpdate ? undefined : "Assessing evidence…"))
    : hasAssessment || gap?.freshness !== "unavailable"
      ? assessmentAction?.message
      : undefined;
  const positionExplanation = explain(
    "Where things stand",
    beforeDecision
      ? [
          "Your decision is recorded. The assessment has not yet been updated.",
          ...recordedChoices.map(
            (receipt) =>
              `${receipt.question}\nRecorded choice: ${receipt.choice}`,
          ),
          `Assessment before the decision: ${summary}`,
        ].join("\n\n")
      : summary,
    "Explain where this goal stands. Distinguish what is established, what is blocked, and what remains uncertain.",
    sourceIds[0],
  );

  const positionTools = (
    <div className="brief-position-tools">
      <GoalConversation
        dock={askDock}
        onConversationChange={onConversationChange}
        key={`${goal.goal_id}:${goal.version_id}`}
        goal={goal}
        gap={gap}
        canAsk={canAsk}
        onOpenEvidence={onOpenEvidence}
        onRefresh={onRetry}
        onOpenWork={onOpenWork}
        selection={
          askSelection?.goalId === goal.goal_id &&
          askSelection.version === goal.version_id
            ? askSelection
            : undefined
        }
        goalRecord={goalRecord}
        assessmentTools={
          <>
            {stale && nextMove && (
              <details className="brief-historical-next">
                <summary>Earlier next step</summary>
                {nextMove}
              </details>
            )}
            {date && (
              <p className="brief-assessment-date">
                {stale || closed || beforeDecision
                  ? "Earlier assessment"
                  : "Assessed"}{" "}
                {briefDate(date)}
              </p>
            )}
            <div className="brief-basis">
              {goal.last_supported_at && (
                <span>
                  Latest goal source · {briefDate(goal.last_supported_at)}
                </span>
              )}
              {additionalSourceIds.map((id, index) => (
                <button
                  key={id}
                  className="brief-source"
                  onClick={() => onOpenEvidence(id)}
                >
                  {hasAssessment ? "Source" : "Goal source"} {index + 1}{" "}
                  <ReadingArrow />
                </button>
              ))}
            </div>
            {refresh &&
              !closed &&
              !loading &&
              hasAssessment &&
              !stale &&
              !beforeDecision && (
                <div className="brief-refresh">
                  <button
                    className="brief-primary"
                    disabled={refresh.pending}
                    onClick={refresh.run}
                  >
                    {refresh.pending
                      ? "Assessing evidence…"
                      : "Update assessment"}
                  </button>
                  {refresh.message && <p role="status">{refresh.message}</p>}
                  {refresh.error && <p role="alert">{refresh.error}</p>}
                </div>
              )}
          </>
        }
      />
    </div>
  );

  const outcomeSentences = recordSentences(goal.desired_state);
  const outcome = outcomeSentences[0] ?? goal.desired_state;
  const successDetails = outcomeSentences.slice(1).join(" ");
  const sameOutcome =
    title
      .trim()
      .replace(/[.!?]$/, "")
      .toLocaleLowerCase() ===
    outcome
      .trim()
      .replace(/[.!?]$/, "")
      .toLocaleLowerCase();
  const header = (
    <header className="brief-header">
      <div className="goal-title-line">
        <h1 tabIndex={-1}>{title}</h1>
        {explain(
          "This goal",
          goal.desired_state,
          "Explain this goal simply: the outcome, why it matters, and what success would look like. Separate recorded facts from uncertainty.",
        )}
      </div>
      {(!sameOutcome || outcomeSentences.length > 1) && (
        <section
          className="goal-description"
          aria-labelledby={`${positionId}-success`}
        >
          <h2 id={`${positionId}-success`}>What success looks like</h2>
          {!sameOutcome && <p data-ask-passage>{outcome}</p>}
          {successDetails.length > 180 ? (
            <details className="goal-description-details">
              <summary>Full success criteria</summary>
              <GoalReadingPoints text={successDetails} />
            </details>
          ) : (
            successDetails && <GoalReadingPoints text={successDetails} />
          )}
        </section>
      )}
      {focus && !loading && !failed && (
        <RequirementRecovery
          goal={goal}
          conditions={conditions}
          allowed={canUpdate}
          onOpenEvidence={onOpenEvidence}
          onReview={onRetry}
        />
      )}
    </header>
  );
  const recordedDecisions = !beforeDecision &&
    Boolean(focus?.decision_updates?.length) && (
      <section
        className="brief-recorded-decisions"
        aria-label="Recorded decisions"
      >
        {!achieved && <h2>Recorded decisions</h2>}
        {focus!.decision_updates!.map((update) => (
          <article key={update.decision_id}>
            <strong>{decisionTitle(update.question)}</strong>
            <p>{update.choice}</p>
            <small>{briefDate(update.committed_at)}</small>
            <button onClick={() => onOpenDecision(update.decision_id)}>
              View saved decision
            </button>
            {update.evidence_id && (
              <button onClick={() => onOpenEvidence(update.evidence_id)}>
                Read decision source
              </button>
            )}
          </article>
        ))}
      </section>
    );
  if ((loading && !focus && !hasAssessment) || failed)
    return (
      <div
        className="founder-brief goal-orientation goal-cohesion"
        data-goal-reading-id={goal.goal_id}
        ref={briefRef}
      >
        {header}
        {waiting.length > 0 && (
          <section className="brief-next-move" aria-label="Your next move">
            <div>
              <h2>Your part</h2>
              {decisionItems}
            </div>
          </section>
        )}
        <section
          className="brief-position brief-pending"
          aria-label="Where things stand"
          role={failed ? "alert" : "status"}
        >
          <h2>
            {failed
              ? "The saved assessment couldn’t be loaded"
              : "Opening the latest assessment…"}
          </h2>
          <p>
            {failed
              ? "Try again to see the saved progress and next move."
              : "Reading the saved progress, blockers and next move. You can keep browsing and return while this loads."}
          </p>
          {failed ? (
            <button className="brief-primary" onClick={onRetry}>
              Try again
            </button>
          ) : (
            <div className="brief-skeleton" aria-hidden="true">
              <span />
              <span />
              <span />
            </div>
          )}
        </section>
        {goalRecord && (
          <section
            className="brief-assessment-reading"
            aria-label="How we know"
          >
            {positionTools}
          </section>
        )}
      </div>
    );
  return (
    <div
      className="founder-brief goal-orientation goal-cohesion"
      data-goal-reading-id={goal.goal_id}
      ref={briefRef}
    >
      <div className="goal-overview">
        <div className="goal-overview-content">
          {header}
          {purpose}
        </div>
        {!personalRequest && (!nextMove || stale) && assignment && (
          <div className="goal-overview-work">{assignment}</div>
        )}
      </div>
      {resumeNotice && (
        <p role="status" className="goal-attention-changed">
          {resumeNotice}
        </p>
      )}
      {attentionChanged && (
        <p
          className="goal-attention-changed"
          data-attention-changed
          tabIndex={-1}
          role="status"
        >
          This goal has changed since Home was loaded. You’re seeing its latest
          state.
        </p>
      )}
      {achieved && (
        <section
          className="brief-position goal-achievement"
          aria-label="Goal completion"
        >
          <div className="brief-position-qualification">
            <span className="goal-position-icon">
              <CheckIcon status="satisfied" />
            </span>
            <span className="brief-status done" data-tone="complete">
              Achieved
            </span>
            {completion && (
              <time dateTime={completion.recorded_at}>
                {briefDate(completion.recorded_at)}
              </time>
            )}
          </div>
          <h2>What was achieved</h2>
          <AchievedGoalResult
            goalId={goal.goal_id}
            reason={completion?.reason}
            onOpenWork={personId ? onOpenWork : undefined}
          />
          {!!completion?.evidence_ids.length && (
            <div className="brief-basis">
              {completion.evidence_ids.map((id, index, ids) => (
                <button
                  key={id}
                  className="brief-source"
                  onClick={() => onOpenEvidence(id)}
                >
                  Read completion evidence
                  {ids.length > 1 ? ` ${index + 1}` : ""}
                </button>
              ))}
            </div>
          )}
        </section>
      )}
      {achieved && recordedDecisions ? (
        <details className="goal-supporting-details">
          <summary>Recorded decisions</summary>
          {recordedDecisions}
        </details>
      ) : (
        recordedDecisions
      )}
      <div
        className="goal-working-view"
        data-has-checks={
          hasAssessment ||
          blockedWork.length > 0 ||
          personalRequest ||
          otherWork.length > 0
        }
        data-all-unconfirmed={
          conditions.length > 0 &&
          conditions.every((item) => item.status === "unknown")
        }
      >
        {!achieved && (
          <section
            className="brief-position"
            aria-label="Where things stand"
            data-historical={historicalPosition}
          >
            {!closed &&
              !personalRequest &&
              checksMet &&
              hasAssessment &&
              !stale &&
              !beforeDecision && (
                <section
                  className="brief-reassurance"
                  data-complete={checksMet}
                  aria-label="Your involvement"
                >
                  <strong>
                    {checksMet
                      ? "All saved checks are met"
                      : "No request for you is recorded"}
                  </strong>
                  {checksMet && (
                    <>
                      <p>
                        No input is requested from you in this assessment. The
                        goal has not been marked achieved.
                      </p>
                      {onReturn && (
                        <button className="brief-primary" onClick={onReturn}>
                          Return to priorities
                        </button>
                      )}
                    </>
                  )}
                </section>
              )}
            <div className="brief-section-top">
              {assessmentAction && (
                <AssessmentAction
                  label={
                    hasAssessment ? "Update assessment" : "Assess this goal"
                  }
                  guidance={assessmentGuidance}
                  pending={assessmentAction.pending}
                  run={assessmentAction.run}
                />
              )}
              <span
                className="goal-assessed-context"
                onMouseEnter={() => setAssessmentDateVisible(true)}
                onMouseLeave={() => setAssessmentDateVisible(false)}
              >
                <h2
                  className={
                    beforeDecision ? undefined : "brief-position-label"
                  }
                >
                  {date ? (
                    <button
                      type="button"
                      className="goal-assessed-heading"
                      aria-describedby={assessmentDateId}
                      onFocus={() => setAssessmentDateVisible(true)}
                      onBlur={() => setAssessmentDateVisible(false)}
                      onClick={() => setAssessmentDateVisible(true)}
                      onKeyDown={(event) => {
                        if (event.key === "Escape") {
                          setAssessmentDateVisible(false);
                          event.stopPropagation();
                        }
                      }}
                    >
                      {beforeDecision
                        ? "Your decision is recorded"
                        : "Where things stand"}
                    </button>
                  ) : beforeDecision ? (
                    "Your decision is recorded"
                  ) : (
                    "Where things stand"
                  )}
                </h2>
                {date && (
                  <span
                    role="tooltip"
                    id={assessmentDateId}
                    className="goal-assessed-tooltip"
                    hidden={!assessmentDateVisible}
                  >
                    Last assessed {briefDate(date)}
                  </span>
                )}
              </span>
              {positionExplanation}
            </div>
            {(assessmentUpdate || !hasAssessment) && (
              <p className="goal-position-date">
                {assessmentUpdate?.label ??
                  (gap?.freshness === "unavailable"
                    ? "Assessment unavailable"
                    : "Not assessed yet")}
              </p>
            )}
            {beforeDecision ? (
              <>
                {recordedChoices.map((receipt) => (
                  <div
                    key={receipt.decisionId}
                    className="brief-recorded-choice"
                  >
                    <strong>{receipt.question}</strong>
                    <p>{receipt.choice}</p>
                  </div>
                ))}
                <p className="brief-scope-note">
                  Progress has not yet been updated to reflect this choice.
                </p>
                <details className="brief-prior-position">
                  <summary>Assessment before your decision</summary>
                  <GoalReadingPoints className="brief-answer" text={summary} />
                </details>
              </>
            ) : (
              <GoalReadingPoints
                className="brief-answer"
                id={positionId}
                text={summary}
              />
            )}

            {hasAssessment &&
              !conditions.length &&
              !beforeDecision &&
              gap?.freshness !== "unavailable" && (
                <p className="brief-check-coverage brief-scope-note">
                  Individual check results are missing from this assessment.
                </p>
              )}

            {!closed &&
              (stale || !hasAssessment || beforeDecision) &&
              Boolean(
                assessmentUpdate?.message ||
                (!assessmentAction && refresh) ||
                gap?.clarification_replies?.length ||
                (gap?.refresh_state && gap.refresh_state !== "idle"),
              ) && (
                <p className="brief-freshness" role="status">
                  {stale && !beforeDecision
                    ? "This is the last known position. "
                    : ""}
                  {assessmentUpdate?.message ??
                    (!refresh &&
                    !gap?.clarification_replies?.length &&
                    (!gap?.refresh_state || gap.refresh_state === "idle")
                      ? "Assessment updates aren’t available in this workspace."
                      : gap?.refresh_state === "idle"
                        ? gap.clarification_replies?.length
                          ? "Your reply is saved. The assessment has not been updated yet."
                          : gap.freshness === "unavailable"
                            ? "Company records have changed or this saved assessment cannot be reauthorized as current. Assess this goal to check its position."
                            : "Assess this goal when you’re ready to check the latest evidence."
                        : "Update activity is unavailable.")}
                </p>
              )}
            {!refresh &&
              !closed &&
              (stale || !hasAssessment || beforeDecision) &&
              !["pending", "running"].includes(gap?.refresh_state ?? "") && (
                <WorkspaceSetupHelp need="assessment" />
              )}
            {assessmentAction?.error && (
              <p className="brief-assessment-feedback" role="alert">
                {assessmentAction.error}
              </p>
            )}
            {assessmentFeedback && (
              <p className="brief-assessment-feedback" role="status">
                {assessmentFeedback}
              </p>
            )}
            {!loading && gap?.freshness === "unavailable" && (
              <GoalAssessmentHistory
                key={`${goal.goal_id}:${goal.version_id}:${gap.refresh_state}`}
                goalId={goal.goal_id}
                goalVersionId={goal.version_id}
                onOpenEvidence={onOpenEvidence}
              />
            )}
            {loading && !focus && (
              <p className="brief-loading" role="status">
                Loading related work…
              </p>
            )}
          </section>
        )}

        {personalRequest && assignment}

        <div className="brief-goal-map brief-cohesive-progress">
          {(hasAssessment ||
            blockedWork.length > 0 ||
            personalRequest ||
            otherWork.length > 0) && (
            <section
              className="brief-checks brief-completion"
              data-historical={
                closed || stale || beforeDecision || Boolean(assessmentUpdate)
              }
              aria-label="Path to completion"
              tabIndex={-1}
            >
              <div
                className="brief-check-list"
                hidden={!conditions.length && !waiting.length}
              >
                <div className="brief-section-top">
                  <h2>{completionHeading}</h2>
                  {explain(
                    completionHeading,
                    [
                      ...waiting.map(
                        (item) =>
                          `Recorded request: ${item.title}\nWhy: ${item.why}\nNeeded input: ${item.required_input ?? "Not specified"}`,
                      ),
                      ...remainingConditions.map(checkPassage),
                    ].join("\n\n"),
                    "Explain what still needs to happen for this goal to be complete. Show the blockers, dependencies, and recorded requests for my input without inventing assignments.",
                  )}
                </div>

                {!closed &&
                  !historicalPosition &&
                  (conditions.length > 0 || personalRequest) && (
                    <p
                      className="goal-completion-involvement"
                      data-personal={personalRequest && !beforeDecision}
                    >
                      {waiting.length
                        ? "Needs your decision"
                        : interventions.some(
                              (item) =>
                                !replies(
                                  goal,
                                  gap,
                                  replyRequestKey(
                                    item.conditionId,
                                    item.interventionIndex,
                                  ),
                                ).complete,
                            ) && !beforeDecision
                          ? "Needs your input"
                          : interventions.length && !beforeDecision
                            ? "Your input is saved"
                            : "No input requested from you in this assessment."}
                    </p>
                  )}
                <div className="brief-position-support">
                  {conditions.some(
                    (condition) => condition.status !== "unknown",
                  ) && (
                    <nav
                      className="goal-state-map"
                      data-historical={Boolean(
                        stale || closed || beforeDecision || assessmentUpdate,
                      )}
                      aria-label={
                        stale || closed || beforeDecision || assessmentUpdate
                          ? "Earlier completion checks"
                          : "Completion checks"
                      }
                    >
                      {(
                        [
                          ["blocked", "Blocked"],
                          ["unsatisfied", "Still needed"],
                          ["satisfied", "Met"],
                        ] as const
                      ).map(([state, label]) => {
                        const checks = conditions.filter(
                          (item) => item.status === state,
                        );
                        return checks.length ? (
                          <button
                            key={state}
                            type="button"
                            data-status={state}
                            aria-description={`Show ${state === "satisfied" ? "met" : state === "unsatisfied" ? "remaining" : "blocked"} checks`}
                            onClick={() => revealCheck(checks[0])}
                          >
                            <CheckIcon status={state} />
                            <span>
                              {checks.length} {label.toLowerCase()}
                            </span>
                            <ForwardIcon down />
                          </button>
                        ) : null;
                      })}
                    </nav>
                  )}
                </div>
                {closed && (
                  <p className="brief-scope-note">
                    These are the last recorded requirements for this closed
                    goal.
                  </p>
                )}
                {beforeDecision && (
                  <p className="brief-scope-note">
                    These requirements predate your recorded decision.
                  </p>
                )}
                {waiting.length > 0 && (
                  <section
                    className="goal-wide-requests"
                    aria-label="Your decisions for this goal"
                  >
                    {decisionItems}
                  </section>
                )}
                <div className="goal-check-workspace">
                  {conditions.length > 0 && (
                    <details
                      className="goal-map-disclosure"
                      open={mapExpanded}
                      onToggle={(event) =>
                        setMapExpanded(event.currentTarget.open)
                      }
                    >
                      <summary>
                        All completion checks <span>{conditions.length}</span>
                        <ForwardIcon down />
                      </summary>
                      <GoalCheckMap
                        conditions={conditions}
                        selectedId={selectedCheck?.condition_id}
                        requestedIds={
                          new Set(
                            historicalPosition
                              ? []
                              : interventions.map((item) => item.conditionId),
                          )
                        }
                        historical={historicalPosition}
                        repliedIds={
                          new Set(
                            historicalPosition
                              ? []
                              : conditions
                                  .filter((condition) => {
                                    const requests = interventions.filter(
                                      (item) =>
                                        item.conditionId ===
                                        condition.condition_id,
                                    );
                                    return (
                                      requests.length > 0 &&
                                      requests.every(
                                        (item) =>
                                          replies(
                                            goal,
                                            gap,
                                            replyRequestKey(
                                              item.conditionId,
                                              item.interventionIndex,
                                            ),
                                          ).complete,
                                      )
                                    );
                                  })
                                  .map((condition) => condition.condition_id),
                          )
                        }
                        panelId={checkPanelId}
                        onSelect={revealCheck}
                      />
                    </details>
                  )}
                  {renderCheckGroups(checkGroups)}
                  {satisfiedConditions.length > 0 && (
                    <div
                      className="goal-done-group"
                      hidden={selectedCheck?.status !== "satisfied"}
                    >
                      <details
                        className="brief-established"
                        open={selectedCheck?.status === "satisfied"}
                      >
                        <summary>
                          {satisfiedConditions.length}{" "}
                          {satisfiedConditions.length === 1
                            ? "check"
                            : "checks"}{" "}
                          met <ForwardIcon down />
                        </summary>
                        <ol>
                          {satisfiedConditions.map((condition) => (
                            <li
                              key={condition.condition_id}
                              id={checkPanelId(condition.condition_id)}
                              hidden={
                                condition.condition_id !==
                                selectedCheck?.condition_id
                              }
                              data-status="satisfied"
                              data-attention-target={
                                attentionHighlight?.kind === "condition" &&
                                attentionHighlight.id === condition.condition_id
                              }
                              data-goal-condition={condition.condition_id}
                              tabIndex={-1}
                            >
                              <CheckIcon status="satisfied" />
                              <div>
                                <strong>{condition.label}</strong>
                                {explain(
                                  condition.label,
                                  checkPassage(condition),
                                  undefined,
                                  condition.evidence_ids[0],
                                )}
                                <small>Met</small>
                                <GoalReadingPoints text={condition.summary} />
                                {checkWork(condition)}
                                {sources(
                                  condition.evidence_ids,
                                  "Source",
                                  condition.summary,
                                )}
                                {updateRequirement(condition)}
                              </div>
                            </li>
                          ))}
                        </ol>
                      </details>
                      {explain(
                        "What’s done",
                        satisfiedConditions.map(checkPassage).join("\n\n"),
                        "Explain what has been established for this goal, the supporting evidence, and any limits or later changes.",
                      )}
                    </div>
                  )}
                </div>
              </div>
              {!closed &&
                gap &&
                followUpRequest &&
                followUpRequest.assessmentId === gap.assessment_id &&
                remainingConditions.some(
                  (condition) =>
                    condition.condition_id === followUpRequest.conditionId,
                ) &&
                ((!beforeDecision &&
                  followUpRequest.interventionIndex === undefined) ||
                  interventions.some(
                    (item) =>
                      item.conditionId === followUpRequest.conditionId &&
                      item.interventionIndex ===
                        followUpRequest.interventionIndex,
                  )) && (
                  <GoalFollowUp
                    onPrepareWork={onPrepareWork}
                    key={`${goal.version_id}:${gap?.assessment_id}`}
                    goal={goal}
                    gap={gap}
                    personId={personId}
                    suspended={reviewSuspended}
                    onOpenSource={onOpenEvidence}
                    request={followUpRequest}
                    onRefresh={onRetry}
                    onClose={() => setFollowUpRequest(undefined)}
                  />
                )}
              {otherWork.length > 0 && (
                <details
                  className="goal-other-work"
                  open={otherWork.some((work) => work.status === "blocked")}
                >
                  <summary>
                    Other recorded work <span>{otherWork.length}</span>
                    <ForwardIcon down />
                  </summary>
                  <p className="brief-scope-note">
                    Recorded for this goal, without a link to one of these
                    completion checks. Ownership and follow-up commitments are
                    not established by this view.
                  </p>
                  <GoalRecordedWork
                    works={otherWork}
                    onOpenEvidence={onOpenEvidence}
                  />
                </details>
              )}
              {!stale && nextMove && (
                <div className="goal-next-group">
                  {nextMove}
                  {explain(
                    "Next steps",
                    [
                      nextTitle,
                      nextWhy,
                      personalNext?.text,
                      personalNext?.reason,
                    ]
                      .filter(Boolean)
                      .join("\n"),
                    "Explain the recorded next steps for this goal and how they could help. Distinguish suggestions from assigned work or approved actions.",
                  )}
                </div>
              )}
              <GoalWorkLaunch
                key={`${personId ?? "actor"}:${goal.goal_id}`}
                goalId={goal.goal_id}
                goalVersionId={goal.version_id}
                next={nextRun ?? undefined}
                onOpenWork={onOpenWork}
              />
            </section>
          )}

          {(!nextMove || stale) && savedApproaches}
          {onOpenWork && personId && achieved && (
            <GoalAssignments
              goalId={goal.goal_id}
              onOpenWork={onOpenWork}
              historical
            />
          )}
          <section
            className="brief-assessment-reading"
            aria-label="How we know"
          >
            {positionTools}
          </section>

          <div className="goal-supporting-actions">
            {!closed &&
              !hasAssessment &&
              !blockedWork.length &&
              !personalRequest &&
              !otherWork.length && (
                <GoalWorkLaunch
                  key={`${personId ?? "actor"}:${goal.goal_id}`}
                  goalId={goal.goal_id}
                  goalVersionId={goal.version_id}
                  next={nextRun ?? undefined}
                  onOpenWork={onOpenWork}
                />
              )}
            {!interventions.length && feedback}
          </div>
        </div>
      </div>

      {goal.superseded_by_goal_id && onOpenGoal && (
        <button
          type="button"
          onClick={() => onOpenGoal(goal.superseded_by_goal_id!)}
        >
          Open the consolidated Goal
        </button>
      )}

      {Boolean(focus?.connections?.length) && (
        <details className="brief-movement">
          <summary>Connected evidence and State</summary>
          <small>Recorded connections inform the assessment above.</small>
          {focus?.connections?.map((connection) => (
            <div key={connection.connection_id}>
              <p>{connection.reason}</p>
              <small>{briefDate(connection.recorded_at)}</small>
              {sources(connection.evidence_ids)}
            </div>
          ))}
        </details>
      )}

      {movement && (
        <details className="brief-movement">
          <summary>Latest related update</summary>
          <p>{movement.current_statement}</p>
          <small>
            {briefDate(movement.occurred_at)} · A related update does not by
            itself establish Goal progress.
          </small>
          {sources(movement.evidence_ids)}
        </details>
      )}
    </div>
  );
}
