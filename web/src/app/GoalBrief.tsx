import { GoalWorkLaunch } from "./GoalWorkLaunch";
import { GoalAssessmentHistory } from "./GoalAssessmentHistory";
import { useEffect, useRef, useState, type ReactNode } from "react";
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
  currentSupportingQuestions,
  nextDraft,
} from "./goalPresentation";
import { useGoalDraft, useGoalReplyReader } from "./GoalDrafts";
import { replyRequestKey } from "./goalReplies";
import { GoalFollowUp, type FollowUpRequest } from "./GoalFollowUp";
import { allGoalChecksMet, personalInterventions } from "./goalStructure";
import { GoalInterventionDetails } from "./GoalInterventionDetails";
import {
  decisionsAfterAssessment,
  type DecisionAcknowledgement,
} from "./decisionAcknowledgements";
import "../design/goal-brief.css";
import { selectedPassage } from "./readingContext";
import { GoalConversation } from "./GoalConversation";

interface Props {
  goal: GoalSummary;
  decisionAcknowledgements?: DecisionAcknowledgement[];
  personId?: string;
  focus?: GoalFocus;
  company?: CompanyProjection;
  savedOverview?: GapRead;
  loading: boolean;
  failed: boolean;
  waiting: WaitingItem[];
  onOpenEvidence: (id: string) => void;
  onOpenDecision: (id: string) => void;
  onOpenGoal?: (id: string) => void;
  onOpenWork?: (id: string) => void;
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
}

export function GoalBrief({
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
  onOpenGoal,
  onOpenWork,
  onRetry,
  refresh,
  findNext,
  acceptNext,
  feedback,
  canAsk = false,
}: Props) {
  const replies = useGoalReplyReader();
  const focus = failed ? undefined : loadedFocus;
  const [draftOpen, setDraftOpen] = useState(false);
  const [copyState, setCopyState] = useState<"idle" | "copied" | "failed">(
    "idle",
  );
  const [confirmNext, setConfirmNext] = useState(false);
  const [followUpRequest, setFollowUpRequest] = useState<
    FollowUpRequest & { assessmentId: string }
  >();
  const stepReceiptRef = useRef<HTMLParagraphElement>(null);
  const checksRef = useRef<HTMLElement>(null);
  const positionRef = useRef<HTMLElement>(null);
  const canAskAboutPassage = canAsk;
  const [readingSelection, setReadingSelection] = useState<{
    id: string;
    text: string;
    goalId: string;
    version: string;
  }>();
  const [selection, setSelection] = useState<{
    text: string;
    top: number;
    left: number;
  }>();
  useEffect(() => {
    setSelection(undefined);
    if (!canAskAboutPassage || failed) return;
    const update = () => {
      const selected =
        positionRef.current &&
        selectedPassage(positionRef.current, window.getSelection());
      setSelection(
        selected
          ? {
              text: selected.text,
              top: Math.max(
                8,
                Math.min(window.innerHeight - 48, selected.rect.bottom + 8),
              ),
              left: Math.max(
                8,
                Math.min(window.innerWidth - 210, selected.rect.left),
              ),
            }
          : undefined,
      );
    };
    document.addEventListener("selectionchange", update);
    window.addEventListener("resize", update);
    window.addEventListener("scroll", update, true);
    return () => {
      document.removeEventListener("selectionchange", update);
      window.removeEventListener("resize", update);
      window.removeEventListener("scroll", update, true);
    };
  }, [
    canAskAboutPassage,
    goal.goal_id,
    goal.version_id,
    loadedFocus?.gap.assessment_id,
    failed,
  ]);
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
  const date = gap?.assessed_at;
  const stale = hasAssessment && gap?.freshness !== "current";
  const closed = goal.status === "closed";
  const achieved = closed && goal.close_reason === "achieved";
  const assessmentUpdate = goalAssessmentUpdate(goal, gap);
  const conditions = hasAssessment ? (gap?.conditions ?? []) : [];
  const interventions = personalInterventions(goal, gap, personId);
  // Group wording only; each issued condition keeps its own reply/source controls.
  const interventionGroups = [
    ...interventions
      .reduce((groups, intervention) => {
        const key = JSON.stringify([
          intervention.person_id,
          intervention.action,
        ]);
        const group = groups.get(key) ?? [];
        group.push(intervention);
        groups.set(key, group);
        return groups;
      }, new Map<string, typeof interventions>())
      .values(),
  ];
  const inlineReply = Boolean(
    feedback &&
    !waiting.length &&
    interventions.length &&
    interventions.every((item) => item.kind === "confirm") &&
    currentSupportingQuestions(gap).length,
  );
  const checksMet = allGoalChecksMet(goal, gap) && !beforeDecision;
  const personalRequest = interventions.length > 0 || waiting.length > 0;
  const NextContainer = personalRequest ? "section" : "details";
  const remainingConditions = conditions
    .filter((item) => item.status !== "satisfied")
    .sort(
      (a, b) => Number(b.status === "blocked") - Number(a.status === "blocked"),
    );
  const satisfiedConditions = conditions.filter(
    (item) => item.status === "satisfied",
  );
  const openQuestions = hasAssessment
    ? conditions
        .filter((item) => item.status === "unknown")
        .map((item) => item.summary)
    : [];
  const blockers = hasAssessment
    ? conditions
        .filter((item) => item.status === "blocked")
        .map((item) => ({
          title: item.label,
          detail: item.summary,
          evidence_ids: item.evidence_ids,
        }))
    : [];
  const blockedWork =
    focus?.workstreams.filter((item) => item.status === "blocked") ?? [];
  const movement = company?.state_changes
    ?.filter((item) =>
      item.goal_impacts.some((impact) => impact.goal_id === goal.goal_id),
    )
    .sort((a, b) => b.occurred_at.localeCompare(a.occurred_at))[0];
  const status = achieved
    ? "Achieved"
    : closed
      ? goal.superseded_by_goal_id
        ? "Consolidated"
        : "Closed"
      : assessmentUpdate
        ? assessmentUpdate.label
        : stale
          ? "Earlier assessment"
          : blockers.length || blockedWork.length
            ? "Blocker recorded"
            : openQuestions.length
              ? "Needs verification"
              : conditions.some((item) => item.status === "unsatisfied")
                ? "Work remaining"
                : conditions.length &&
                    satisfiedConditions.length === conditions.length
                  ? "Conditions met"
                  : hasAssessment
                    ? "Assessment available"
                    : gap?.freshness === "unavailable"
                      ? "Assessment unavailable"
                      : "Not assessed yet";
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
          : "Progress, blockers and a next move haven’t been assessed yet. The original goal and its sources are available below.";
  const sourceIds = [
    ...new Set(
      hasAssessment
        ? (gap?.brief?.evidence_ids ??
            gap?.answer?.segments.flatMap((segment) =>
              segment.citations.map((item) => item.evidence_id),
            ) ??
            [])
        : (goal.source_evidence_ids ?? []),
    ),
  ];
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

  const sources = (ids: string[], label = "Source") =>
    ids.length ? (
      <button className="brief-source" onClick={() => onOpenEvidence(ids[0])}>
        {label} ↗
      </button>
    ) : null;

  const decisionItems = waiting.map((item) => (
    <article key={item.item_id}>
      <small className="brief-decision-scope">
        {item.blocking_goal_ids.includes(goal.goal_id)
          ? "Decision for this goal"
          : "Decision on supporting work"}
      </small>
      <strong>{item.title}</strong>
      <p>{item.why}</p>
      {item.required_input && item.required_input !== item.title && (
        <p>
          <strong>Your input:</strong> {item.required_input}
        </p>
      )}
      <button
        className="brief-primary"
        onClick={() => onOpenDecision(item.item_id)}
      >
        Review {item.type} →
      </button>
    </article>
  ));

  const header = (
    <header className="brief-header">
      <h2>{title}</h2>
      {title !== goal.desired_state && (
        <details className="brief-full-outcome">
          <summary>Read the full goal</summary>
          <p>{goal.desired_state}</p>
        </details>
      )}
    </header>
  );
  if ((loading && !focus && !hasAssessment) || failed)
    return (
      <div className="founder-brief">
        {header}
        <section
          className="brief-position brief-pending"
          aria-label="Where things stand"
          role={failed ? "alert" : "status"}
        >
          <h3>
            {failed
              ? "The saved assessment couldn’t be loaded"
              : "Opening the latest assessment…"}
          </h3>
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
        {!closed && waiting.length > 0 && (
          <section className="brief-next-move" aria-label="Your next move">
            <div>
              <h3>Your part</h3>
              {decisionItems}
            </div>
          </section>
        )}
      </div>
    );
  return (
    <div className="founder-brief">
      {header}
      {!beforeDecision && Boolean(focus?.decision_updates?.length) && (
        <section
          className="brief-recorded-decisions"
          aria-label="Recorded decisions"
        >
          <h3>Recorded decisions</h3>
          {focus!.decision_updates!.map((update) => (
            <article key={update.decision_id}>
              <strong>{update.question}</strong>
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
      )}
      <section
        className="brief-position"
        aria-label="Where things stand"
        ref={positionRef}
      >
        <div className="brief-section-top">
          <h3>
            {beforeDecision
              ? "Your decision is recorded"
              : "Where things stand"}
          </h3>
          <span
            className={`brief-status ${achieved ? "done" : "uncertain"}`}
            data-tone={
              stale || beforeDecision || !hasAssessment
                ? "muted"
                : achieved
                  ? "complete"
                  : blockers.length || blockedWork.length
                    ? "blocked"
                    : openQuestions.length
                      ? "verification"
                      : "neutral"
            }
          >
            {beforeDecision ? "Overview needs updating" : status}
          </span>
        </div>
        {beforeDecision ? (
          <>
            {recordedChoices.map((receipt) => (
              <div key={receipt.decisionId} className="brief-recorded-choice">
                <strong>{receipt.question}</strong>
                <p>{receipt.choice}</p>
              </div>
            ))}
            <p className="brief-scope-note">
              Progress has not yet been updated to reflect this choice.
            </p>
            <details className="brief-prior-position">
              <summary>Assessment before your decision</summary>
              <p className="brief-answer" data-ask-passage>
                {summary}
              </p>
            </details>
          </>
        ) : (
          <p className="brief-answer" data-ask-passage>
            {summary}
          </p>
        )}
        <GoalConversation
          key={`${goal.goal_id}:${goal.version_id}`}
          goal={goal}
          gap={gap}
          canAsk={canAsk}
          onOpenEvidence={onOpenEvidence}
          onRefresh={onRetry}
          selection={
            readingSelection?.goalId === goal.goal_id &&
            readingSelection.version === goal.version_id
              ? readingSelection
              : undefined
          }
        />
        {canAsk && selection && (
          <div
            className="ask-selection-action"
            style={{ top: selection.top, left: selection.left }}
          >
            <button
              onMouseDown={(event) => event.preventDefault()}
              onClick={() => {
                setReadingSelection({
                  id: crypto.randomUUID(),
                  text: selection.text,
                  goalId: goal.goal_id,
                  version: goal.version_id,
                });
                window.getSelection()?.removeAllRanges();
                setSelection(undefined);
              }}
            >
              ✦ Ask about selection
            </button>
          </div>
        )}
        {hasAssessment && conditions.length > 0 && (
          <p className="brief-progress-summary">
            {conditions.filter((item) => item.status === "satisfied").length} of{" "}
            {conditions.length} checks met
            {openQuestions.length > 0
              ? ` · ${openQuestions.length} unconfirmed`
              : ""}
          </p>
        )}
        {(remainingConditions.length > 0 || blockedWork.length > 0) && (
          <button
            className="brief-review-checks"
            onClick={() => {
              const status =
                stale || beforeDecision
                  ? undefined
                  : blockers.length
                    ? "blocked"
                    : openQuestions.length
                      ? "unknown"
                      : undefined;
              checksRef.current
                ?.querySelectorAll<HTMLDetailsElement>(
                  "li[data-status] details",
                )
                .forEach((detail) => {
                  if (
                    !status ||
                    detail.closest("li")?.dataset.status === status
                  )
                    detail.open = true;
                });
              checksRef.current?.focus({ preventScroll: true });
              checksRef.current?.scrollIntoView({ block: "start" });
            }}
          >
            {stale || beforeDecision
              ? "Review earlier checks"
              : blockers.length
                ? `Review ${blockers.length === 1 ? "blocker" : `${blockers.length} blockers`}`
                : blockedWork.length
                  ? "Review blocked work"
                  : openQuestions.length
                    ? `Review ${openQuestions.length} verification ${openQuestions.length === 1 ? "check" : "checks"}`
                    : "Review remaining work"}{" "}
            →
          </button>
        )}
        {!closed && (stale || !hasAssessment || beforeDecision) && (
          <p className="brief-freshness" role="status">
            {stale && !beforeDecision
              ? "This is the last known position. "
              : ""}
            {assessmentUpdate?.message ??
              (gap?.refresh_state === "idle"
                ? gap.clarification_replies?.length
                  ? "Your reply is saved. The assessment has not been updated yet."
                  : gap.freshness === "unavailable"
                    ? "Company records have changed or this saved assessment cannot be reauthorized as current. Assess this goal to check its position."
                    : "Assess this goal when you’re ready to check the latest evidence."
                : "Update activity is unavailable.")}
          </p>
        )}
        {refresh &&
          !closed &&
          !loading &&
          (stale || !hasAssessment || beforeDecision) && (
            <div className="brief-refresh brief-visible-refresh">
              <button
                className="brief-primary"
                disabled={refresh.pending}
                onClick={refresh.run}
              >
                {refresh.pending
                  ? "Assessing evidence…"
                  : hasAssessment
                    ? "Update assessment"
                    : "Assess this goal"}
              </button>
              {refresh.message &&
                !(
                  !hasAssessment &&
                  gap?.freshness === "unavailable" &&
                  !refresh.pending
                ) && <p role="status">{refresh.message}</p>}
              {refresh.error && <p role="alert">{refresh.error}</p>}
            </div>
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
        <details className="brief-evidence-details">
          <summary>
            Sources & update details{date ? ` · ${briefDate(date)}` : ""}
          </summary>
          <div className="brief-basis">
            {goal.last_supported_at && (
              <span>
                Latest goal source · {briefDate(goal.last_supported_at)}
              </span>
            )}
            {sourceIds.slice(0, 3).map((id, index) => (
              <button
                key={id}
                className="brief-source"
                onClick={() => onOpenEvidence(id)}
              >
                {hasAssessment ? "Source" : "Goal source"} {index + 1} ↗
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
          {!refresh &&
            !closed &&
            (stale || !hasAssessment || beforeDecision) &&
            !["pending", "running"].includes(gap?.refresh_state ?? "") && (
              <p>
                Assessment updates are not enabled in this workspace. An
                administrator can enable them.
              </p>
            )}
        </details>
      </section>

      {!closed &&
        !personalRequest &&
        hasAssessment &&
        !stale &&
        !beforeDecision && (
          <section className="brief-reassurance" aria-label="Your involvement">
            <strong>
              {checksMet
                ? "All saved checks are met"
                : "No request for you is recorded"}
            </strong>
          </section>
        )}
      {!closed &&
        (!checksMet || personalRequest || currentInquiry?.status === "open") &&
        (personalRequest ||
          ((!stale || currentInquiry?.status === "open") && !beforeDecision)) &&
        ((hasAssessment && (focus || interventions.length > 0)) ||
          waiting.length > 0) && (
          <NextContainer
            className={`brief-next-move${personalRequest ? "" : " brief-optional-next"}`}
            aria-label={
              personalRequest ? "Your next move" : "Optional next steps"
            }
          >
            {!personalRequest && (
              <summary>Explore next steps for this goal</summary>
            )}
            <span className="brief-next-icon" aria-hidden="true">
              ↗
            </span>
            <div>
              <h3>
                {personalRequest ? "Your part" : "Ways to move this forward"}
              </h3>
              {waiting.length > 0 && decisionItems}
              {interventions.length ? (
                inlineReply ? (
                  <>
                    {interventions.map((intervention) => (
                      <p
                        key={`${intervention.conditionId}:${intervention.interventionIndex}`}
                      >
                        {intervention.reason}
                      </p>
                    ))}
                    {feedback}
                  </>
                ) : (
                  interventionGroups.map((group) => {
                    const renderIntervention = (
                      intervention: (typeof interventions)[number],
                      grouped = false,
                    ) => (
                      <div
                        key={`${intervention.conditionId}:${intervention.interventionIndex}`}
                      >
                        {grouped && (
                          <h4 className="brief-group-condition">
                            {
                              conditions.find(
                                (item) =>
                                  item.condition_id ===
                                  intervention.conditionId,
                              )?.label
                            }
                          </h4>
                        )}
                        <GoalInterventionDetails
                          intervention={intervention}
                          showAction={!grouped}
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
                          updateMessage={
                            goalAssessmentUpdate(goal, gap)?.message
                          }
                          onOpenSource={onOpenEvidence}
                          onPrepare={() =>
                            setFollowUpRequest({
                              conditionId: intervention.conditionId,
                              assessmentId: gap!.assessment_id!,
                              interventionIndex: intervention.interventionIndex,
                            })
                          }
                        />
                      </div>
                    );
                    if (group.length === 1) return renderIntervention(group[0]);
                    return (
                      <div
                        className="brief-intervention-group"
                        key={JSON.stringify([
                          group[0].person_id,
                          group[0].action,
                        ])}
                      >
                        <strong>{group[0].action}</strong>
                        <details>
                          <summary>{group.length} checks and replies</summary>
                          {group.map((intervention) =>
                            renderIntervention(intervention, true),
                          )}
                        </details>
                      </div>
                    );
                  })
                )
              ) : waiting.length ? null : next ? (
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
                        : focus?.latest_next?.freshness === "historical" ||
                            stale
                          ? "Earlier proposal. Check the latest position before acting."
                          : "A saved suggestion, not an assignment to you. Review who should take it forward."}
                    </small>
                  )}
                </>
              ) : (
                <p className="brief-scope-note">
                  {currentInquiry && currentInquiry.status !== "open"
                    ? currentInquiry.status === "unavailable"
                      ? "The linked inquiry is unavailable."
                      : "The linked inquiry is no longer open."
                    : goal.standing !== "declared"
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
                                  nextRun?.answer?.goal_next?.status ===
                                    "no_next"
                                ? "The assessment does not warrant a useful next commitment right now."
                                : nextMatches &&
                                    nextRun?.answer?.goal_next?.status ===
                                      "insufficient_context"
                                  ? "More evidence is needed to recommend a useful next move."
                                  : "A next move has not been generated for this assessment yet."}
                </p>
              )}
              {!waiting.length &&
                !interventions.length &&
                findNext &&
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
              {!waiting.length &&
                !interventions.length &&
                draftOpen &&
                next && (
                  <div className="brief-draft">
                    <p>{nextWhy}</p>
                    {(nextCurrent || currentInquiry?.status === "open") && (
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
                      <>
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
                            event.currentTarget
                              .closest(".brief-track-step")
                              ?.querySelector<HTMLElement>(
                                "[data-track-trigger]",
                              )
                              ?.focus();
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
                          {acceptNext.pending ? "Saving…" : "Confirm step"}
                        </button>
                      </>
                    ) : null}
                    <button
                      className="brief-primary"
                      data-track-trigger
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
                    : ["goal", "reused_goal"].includes(
                          nextRun.acceptance.status,
                        )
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
                    ["goal", "reused_goal"].includes(
                      nextRun.acceptance.status,
                    ) &&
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
            </div>
          </NextContainer>
        )}

      <GoalWorkLaunch
        key={`${personId ?? "actor"}:${goal.goal_id}`}
        goalId={goal.goal_id}
        goalVersionId={goal.version_id}
        next={nextRun ?? undefined}
        onOpenWork={onOpenWork}
      />

      {!inlineReply && feedback}
      {(hasAssessment || blockedWork.length > 0) && (
        <section
          className="brief-checks brief-completion"
          aria-label="Path to completion"
          ref={checksRef}
          tabIndex={-1}
        >
          <div className="brief-section-top">
            <h3>
              {beforeDecision
                ? "Checks before your decision"
                : stale
                  ? "Earlier checks"
                  : remainingConditions.length
                    ? "What’s still needed"
                    : "Completion checks"}
            </h3>
            <span className="brief-scope-note">
              {satisfiedConditions.length} of {conditions.length} checks met
              {stale ? " · earlier assessment" : ""}
            </span>
          </div>
          {remainingConditions.length > 0 && (
            <ol>
              {remainingConditions.map((condition) => (
                <li key={condition.condition_id} data-status={condition.status}>
                  <span className="brief-step-mark" aria-hidden="true">
                    {condition.status === "blocked" ? "!" : "○"}
                  </span>
                  <div className="brief-condition-content">
                    <div className="brief-condition-heading">
                      <strong>{condition.label}</strong>
                      <small>
                        {condition.status === "blocked"
                          ? "Blocked"
                          : condition.status === "unsatisfied"
                            ? "Still needed"
                            : "Needs verification"}
                      </small>
                    </div>
                    <details>
                      <summary>Why this status</summary>
                      <p>{condition.summary}</p>
                      {sources(condition.evidence_ids)}
                    </details>
                  </div>
                  {!closed &&
                    gap &&
                    !beforeDecision &&
                    personalRequest &&
                    waiting.length === 0 &&
                    interventions.length === 0 && (
                      <button
                        className="brief-condition-follow-up"
                        aria-label={`Follow up on ${condition.label}`}
                        onClick={() =>
                          setFollowUpRequest({
                            conditionId: condition.condition_id,
                            assessmentId: gap.assessment_id!,
                          })
                        }
                      >
                        Follow up →
                      </button>
                    )}
                </li>
              ))}
            </ol>
          )}
          {satisfiedConditions.length > 0 && (
            <details className="brief-established">
              <summary>
                {satisfiedConditions.length}{" "}
                {satisfiedConditions.length === 1 ? "check" : "checks"} met
              </summary>
              <ol>
                {satisfiedConditions.map((condition) => (
                  <li key={condition.condition_id} data-status="satisfied">
                    <span className="brief-step-mark" aria-hidden="true">
                      ✓
                    </span>
                    <div>
                      <strong>{condition.label}</strong>
                      <small>Met</small>
                      <p>{condition.summary}</p>
                      {sources(condition.evidence_ids)}
                    </div>
                  </li>
                ))}
              </ol>
            </details>
          )}
          {!conditions.length && (
            <p className="brief-scope-note">
              {achieved
                ? "This goal was closed as achieved. See its record for the closure."
                : "This assessment has not established completion conditions."}
            </p>
          )}
          {blockedWork.length > 0 && (
            <div className="brief-blocked-work" aria-label="Blocked work">
              <h3>Blocked work</h3>
              {blockedWork.map((work) => (
                <article key={work.workstream_id}>
                  <strong>{work.title}</strong>
                  <p>{work.summary}</p>
                </article>
              ))}
            </div>
          )}
          {!closed &&
            gap &&
            !beforeDecision &&
            personalRequest &&
            waiting.length === 0 &&
            interventions.length === 0 &&
            remainingConditions.length > 0 && (
              <button
                className="brief-condition-follow-up"
                onClick={() =>
                  setFollowUpRequest({
                    conditionId: remainingConditions[0].condition_id,
                    assessmentId: gap.assessment_id!,
                  })
                }
              >
                Draft a follow-up
              </button>
            )}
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
                  item.interventionIndex === followUpRequest.interventionIndex,
              )) && (
              <GoalFollowUp
                key={`${goal.version_id}:${gap?.assessment_id}`}
                goal={goal}
                gap={gap}
                personId={personId}
                onOpenSource={onOpenEvidence}
                request={followUpRequest}
                onRefresh={onRetry}
                onClose={() => setFollowUpRequest(undefined)}
              />
            )}
        </section>
      )}

      {focus &&
        (focus.execution_coverage.length > 0 ||
          focus.workstreams.length > 0) && (
          <details className="brief-recorded-work">
            <summary>Work toward this goal</summary>
            {focus && focus.execution_coverage.length > 0 && (
              <section>
                <h4>Completion coverage</h4>
                {focus.execution_coverage.map((item) => (
                  <article key={item.gap_condition_id}>
                    <strong>{item.label}</strong>
                    <small>{item.coverage.replaceAll("_", " ")}</small>
                    {item.blocker_summary && <p>{item.blocker_summary}</p>}
                  </article>
                ))}
                <p className="brief-scope-note">
                  Coverage reflects explicitly connected work in the saved
                  records.
                </p>
              </section>
            )}
            {focus && focus.workstreams.length > 0 && (
              <section>
                <h4>Recorded work · {focus.workstreams.length}</h4>
                <p className="brief-scope-note">
                  Work recorded against this goal. Ownership and follow-up
                  commitments are not established by this view.
                </p>
                {focus.workstreams.map((work) => (
                  <article key={work.workstream_id}>
                    <strong>{work.title}</strong>
                    <small>
                      {work.status === "unknown"
                        ? "Status not assessed"
                        : work.status.replaceAll("_", " ")}
                    </small>
                    <p>{work.summary}</p>
                    {work.evolution_available && work.evolution.length > 0 && (
                      <details>
                        <summary>View evolution</summary>
                        {work.evolution.map((event) => (
                          <div key={event.event_id}>
                            <p>
                              {event.summary} · {briefDate(event.occurred_at)}
                            </p>
                            {sources(event.evidence_ids, "Work source")}
                          </div>
                        ))}
                      </details>
                    )}
                  </article>
                ))}
              </section>
            )}
          </details>
        )}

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
