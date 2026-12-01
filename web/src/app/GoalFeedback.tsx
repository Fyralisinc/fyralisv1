import { ProductIcon } from "./ProductIcon";
import { useEffect, useRef, useState } from "react";
import type {
  GapRead,
  GoalFocus,
  GoalSummary,
  OutcomeContract,
} from "../model";
import { ApiError } from "../api/client";
import {
  useGoalFeedback,
  useOperation,
  useOutcomes,
  useOutcomeObservations,
  useSaveGoal,
  useSession,
  useStateContext,
} from "./useProductData";
import {
  briefDate,
  recordExcerpt,
  goalTitle,
  currentSupportingQuestions,
} from "./goalPresentation";
import { useGoalDraft } from "./GoalDrafts";
import { savedGoalReply, type ReplyReceipt } from "./goalReplies";
import { useDialogFocus } from "./useDialogFocus";
import "../design/product-feedback.css";

export function FactualClarifications({
  goal,
  gap,
  onRefresh,
  onOpenEvidence,
  focused = false,
  requestKey,
}: {
  goal: GoalSummary;
  gap: GapRead;
  onRefresh: () => void;
  onOpenEvidence: (id: string) => void;
  focused?: boolean;
  requestKey?: string;
}) {
  const allowed = useOperation("clarification");
  const [saved, setSaved] = useGoalDraft<{
    evidenceId: string;
    assessmentId: string;
  } | null>(`saved-feedback:${goal.goal_id}:${goal.version_id}`, null);
  const latestReply = gap.clarification_replies
    ?.slice()
    .sort((a, b) => b.reported_at.localeCompare(a.reported_at))[0];
  const acknowledged =
    saved ??
    (latestReply && gap.assessment_id
      ? { evidenceId: latestReply.evidence_id, assessmentId: gap.assessment_id }
      : null);
  const acknowledgement = acknowledged && (
    <details className="goal-feedback saved-answer">
      <summary>Your report is saved</summary>
      <button
        type="button"
        onClick={() => onOpenEvidence(acknowledged.evidenceId)}
      >
        Read saved report
      </button>
    </details>
  );
  const onSaved = (evidenceId: string) =>
    setSaved({ evidenceId, assessmentId: gap.assessment_id! });
  const questions = currentSupportingQuestions(gap);
  if (!gap.assessment_id || goal.status !== "active") return acknowledgement;
  if (!questions.length) return acknowledgement;
  return (
    <section
      className={`goal-feedback${focused ? " goal-feedback-focused" : ""}`}
    >
      {acknowledged &&
        acknowledged.assessmentId !== gap.assessment_id &&
        acknowledgement}
      {questions.map((q) => (
        <Clarification
          key={`${goal.goal_id}:${q.investigation_id}`}
          goal={goal}
          gap={gap}
          question={q}
          focused={focused}
          requestKey={requestKey}
          allowed={allowed}
          onRefresh={onRefresh}
          onSaved={onSaved}
          onOpenEvidence={onOpenEvidence}
        />
      ))}
    </section>
  );
}
function Clarification({
  goal,
  gap,
  question,
  allowed,
  onRefresh,
  onSaved,
  onOpenEvidence,
  focused = false,
  requestKey,
}: {
  goal: GoalSummary;
  gap: GapRead;
  question: {
    investigation_id: string;
    question: string;
    resolution_need: string;
  };
  allowed: boolean;
  onRefresh: () => void;
  onSaved: (evidenceId: string) => void;
  onOpenEvidence: (evidenceId: string) => void;
  focused?: boolean;
  requestKey?: string;
}) {
  const mutation = useGoalFeedback();
  const [submission, setSubmission] = useGoalDraft<{
    pending: boolean;
    error: unknown;
  }>(`clarification-submission:${goal.goal_id}:${question.investigation_id}`, {
    pending: false,
    error: null,
  });
  const pending = submission.pending || mutation.isPending;
  const [savedAnswer, setSavedAnswer] = useGoalDraft<ReplyReceipt | null>(
    `clarification-receipt:${goal.goal_id}:${goal.version_id}:${question.investigation_id}`,
    savedGoalReply(gap, question.investigation_id) ?? null,
  );
  const canAnswer =
    gap.freshness === "current" ||
    savedAnswer?.assessmentId === gap.assessment_id;
  const matchesSavedAnswer = (value: string) =>
    savedAnswer !== null &&
    savedAnswer.assessmentId === gap.assessment_id &&
    savedAnswer.text === value.trim();
  const [text, setText, markTextSafe] = useGoalDraft(
    `clarification:${goal.goal_id}:${question.investigation_id}`,
    savedAnswer?.text ?? "",
    (value) => Boolean(value.trim()) && !matchesSavedAnswer(value),
    (value) => ({
      title: `Answer · ${goalTitle(goal, gap)}`,
      goalId: goal.goal_id,
      content: value,
    }),
  );
  const answerSaved = matchesSavedAnswer(text);
  const error = answerSaved ? null : (submission.error ?? mutation.error);
  const [command, setCommand] = useGoalDraft(
    `clarification-command:${goal.goal_id}:${question.investigation_id}:${gap.assessment_id}`,
    crypto.randomUUID(),
  );
  const [editing, setEditing] = useState(false);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const savedRef = useRef<HTMLElement>(null);
  const errorRef = useRef<HTMLParagraphElement>(null);
  const retryRef = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const alert = errorRef.current;
    if (
      !error ||
      pending ||
      !alert ||
      document.activeElement !== document.body ||
      alert.closest("[hidden], [inert], .workspace-hidden")
    )
      return;
    (
      alert.querySelector<HTMLButtonElement>("button") ??
      (retryRef.current?.disabled ? alert : retryRef.current) ??
      alert
    ).focus({ preventScroll: true });
  }, [error, pending]);
  const returnToSaved = useRef(false);
  useEffect(() => {
    if (answerSaved && !editing && returnToSaved.current) {
      savedRef.current?.focus();
      returnToSaved.current = false;
    }
  }, [answerSaved, editing]);
  useEffect(() => {
    if (editing) inputRef.current?.focus();
  }, [editing]);
  const [needsReview, setNeedsReview] = useState(false);
  const version = `${goal.version_id}:${gap.assessment_id}`;
  const submitted = useRef(version);
  useEffect(() => {
    if (submitted.current !== version && text) setNeedsReview(true);
  }, [version, text]);
  if (answerSaved && !editing)
    return (
      <details className="saved-answer" open={focused}>
        <summary ref={savedRef}>
          <span role="status">Your {"answer"} is saved</span>
        </summary>
        <strong>{question.question}</strong>
        <p className="saved-answer-text">{savedAnswer!.text}</p>
        <p className="brief-scope-note">
          {requestKey
            ? "This is your saved answer for this request."
            : "Your contribution is saved."}{" "}
          Progress is assessed separately.
        </p>
        {allowed && canAnswer && (
          <button type="button" onClick={() => setEditing(true)}>
            Edit {"answer"}
          </button>
        )}
        {savedAnswer?.evidenceId && (
          <button
            type="button"
            onClick={() => onOpenEvidence(savedAnswer.evidenceId!)}
          >
            Read saved report
          </button>
        )}
      </details>
    );
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        if (
          !allowed ||
          !canAnswer ||
          !text.trim() ||
          answerSaved ||
          pending ||
          needsReview
        )
          return;
        submitted.current = version;
        setSubmission({ pending: true, error: null });
        void mutation
          .mutateAsync({
            kind: "clarification",
            goal,
            gap,
            questionId: question.investigation_id,
            requestKey,
            text: text.trim(),
            commandId: command,
          })
          .then((receipt) => {
            if (
              typeof receipt === "object" &&
              receipt !== null &&
              "evidence_id" in receipt &&
              typeof receipt.evidence_id === "string"
            ) {
              setSavedAnswer({
                evidenceId: receipt.evidence_id,
                text: text.trim(),
                assessmentId: gap.assessment_id!,
                requestKeys: requestKey
                  ? [
                      ...new Set([
                        ...(savedAnswer &&
                        savedAnswer.assessmentId === gap.assessment_id &&
                        savedAnswer.text === text.trim()
                          ? (savedAnswer.requestKeys ?? [])
                          : []),
                        requestKey,
                      ]),
                    ]
                  : [],
              });
              markTextSafe();
              onSaved(receipt.evidence_id);
              returnToSaved.current = true;
              setEditing(false);
            }
          })
          .catch((error: unknown) => {
            setSubmission({ pending: false, error });
          })
          .finally(() =>
            setSubmission((current) => ({ ...current, pending: false })),
          );
      }}
    >
      {!requestKey && (
        <p className="brief-scope-note">
          Open question · contribute if you know
        </p>
      )}
      <strong>{question.question}</strong>
      {!focused && <p>{question.resolution_need}</p>}
      <label>
        {requestKey ? "Your answer" : "Your contribution (optional)"}
        <textarea
          ref={inputRef}
          value={text}
          placeholder={
            focused
              ? "Share what you know, or say what is still unknown."
              : undefined
          }
          maxLength={20000}
          onChange={(e) => {
            setText(e.target.value);
            mutation.reset();
            setSubmission({ pending: false, error: null });
            setCommand(crypto.randomUUID());
          }}
          disabled={!allowed || pending}
        />
      </label>
      {!allowed && (
        <p className="brief-scope-note">
          Reporting information is unavailable in this workspace.
        </p>
      )}
      {answerSaved ? (
        <button
          type="button"
          onClick={() => {
            returnToSaved.current = true;
            setEditing(false);
          }}
        >
          Done
        </button>
      ) : (
        <button
          ref={retryRef}
          disabled={
            !allowed || !canAnswer || !text.trim() || pending || needsReview
          }
        >
          {pending
            ? "Saving…"
            : error && !(error instanceof ApiError && error.status === 409)
              ? "Try saving again"
              : requestKey
                ? "Save answer"
                : "Save contribution"}
        </button>
      )}
      {Boolean(error) && (
        <p role="alert" ref={errorRef} tabIndex={-1}>
          {error instanceof ApiError && error.status === 409
            ? `This assessment changed. Review the latest ${"question"} before submitting again.`
            : "Your answer could not be saved. Your draft is still here."}
          {error instanceof ApiError && error.status === 409 && (
            <button
              type="button"
              onClick={() => {
                setNeedsReview(true);
                onRefresh();
              }}
            >
              Review latest assessment
            </button>
          )}
        </p>
      )}
      {needsReview && !answerSaved && (
        <p>
          Check the latest {"question above"}. Your draft has been kept.
          <button
            type="button"
            onClick={() => {
              submitted.current = version;
              setCommand(crypto.randomUUID());
              mutation.reset();
              setSubmission({ pending: false, error: null });
              setNeedsReview(false);
            }}
          >
            Use this assessment and keep my answer
          </button>
        </p>
      )}
      {focused && (
        <details className="clarification-context">
          <summary>About this question</summary>
          <p>{question.resolution_need}</p>
        </details>
      )}
    </form>
  );
}
const effectLabels = {
  supported: "Helped the goal",
  partially_supported: "Partly helped the goal",
  not_supported: "Benefit not established",
  inconclusive: "Impact remains unclear",
};
export function GoalOutcomes({
  goalId,
  onOpenEvidence,
  historical = false,
}: {
  goalId: string;
  onOpenEvidence: (id: string) => void;
  historical?: boolean;
}) {
  const outcomes = useOutcomes(goalId);
  if (!outcomes.isError && !outcomes.data?.length) return null;
  const section = (
    <section className="goal-feedback">
      {!historical && <h3>Did our actions help?</h3>}
      {outcomes.isLoading && <p>Reading action outcomes…</p>}
      {outcomes.isError && (
        <p role="alert">
          Action outcomes could not be read.
          <button onClick={() => void outcomes.refetch()}>Try again</button>
        </p>
      )}
      {outcomes.data?.map((item) => (
        <Outcome
          key={item.expectation.expectation_id}
          item={item}
          goalId={goalId}
          onOpenEvidence={onOpenEvidence}
        />
      ))}
      {outcomes.data?.length === 0 && (
        <p>
          No adopted actions with outcome tracking are recorded for this goal.
        </p>
      )}
      {outcomes.hasNextPage && (
        <button
          disabled={outcomes.isFetchingNextPage}
          onClick={() => void outcomes.fetchNextPage()}
        >
          {outcomes.isFetchingNextPage ? "Loading…" : "Load more actions"}
        </button>
      )}
      {outcomes.data && !outcomes.complete && (
        <p className="brief-scope-note">
          This read does not establish complete outcome coverage.
        </p>
      )}
    </section>
  );
  return historical ? (
    <details className="goal-supporting-details">
      <summary>Tracked action outcomes</summary>
      {section}
    </details>
  ) : (
    section
  );
}
function Outcome({
  item,
  goalId,
  onOpenEvidence,
}: {
  item: OutcomeContract;
  goalId: string;
  onOpenEvidence: (id: string) => void;
}) {
  const observationAllowed = useOperation("outcome_observation");
  const evaluateAllowed = useOperation("outcome_evaluate");
  const mutation = useGoalFeedback();
  const [submission, setSubmission] = useGoalDraft<{
    pending: boolean;
    error: unknown;
  }>(`observation-submission:${goalId}:${item.expectation.expectation_id}`, {
    pending: false,
    error: null,
  });
  const pending = submission.pending || mutation.isPending;
  const [open, setOpen] = useState(false);
  const assessmentKey =
    item.latest_assessment_id ?? item.latest_assessment?.assessment_id ?? null;
  const [savedReport, setSavedReport] = useGoalDraft<{
    text: string;
    corrects: string;
    assessmentId: string | null;
    evidenceId: string;
  } | null>(
    `observation-receipt:${goalId}:${item.expectation.expectation_id}`,
    null,
  );
  const [corrects, setCorrects, markCorrectionSafe] = useGoalDraft<string>(
    `observation-correction:${goalId}:${item.expectation.expectation_id}`,
    savedReport?.corrects ?? "",
    (value) => value !== (savedReport?.corrects ?? ""),
    (value) => ({
      title: `Correction selection · ${item.expectation.context.chosen_next}`,
      goalId,
      content: value
        ? `Report selected for correction:\n\n${observations.data?.find((report) => report.evidence_id === value)?.text ?? "Open the current goal to review the selected report."}`
        : "Selected a new observation instead of correcting an earlier report.",
    }),
  );
  const matchesSavedReport = (value: string) =>
    savedReport?.assessmentId === assessmentKey &&
    savedReport?.text === value.trim() &&
    savedReport.corrects === corrects;
  const [text, setText, markTextSafe] = useGoalDraft(
    `observation:${goalId}:${item.expectation.expectation_id}`,
    savedReport?.text ?? "",
    (value) => Boolean(value.trim()) && !matchesSavedReport(value),
    (value) => ({
      title: `Observation · ${item.expectation.context.chosen_next}`,
      goalId,
      content: value,
    }),
  );
  const reportSaved = matchesSavedReport(text);
  const error = reportSaved
    ? mutation.variables?.kind === "evaluate"
      ? mutation.error
      : null
    : (submission.error ?? mutation.error);
  const [review, setReview] = useState(false);
  const [command, setCommand] = useGoalDraft(
    `observation-command:${goalId}:${item.expectation.expectation_id}`,
    crypto.randomUUID(),
  );
  const observations = useOutcomeObservations(
    goalId,
    item.expectation.expectation_id,
    open,
  );
  const selectedCorrection = observations.data?.find(
    (report) => report.evidence_id === corrects,
  );
  const validCorrection = !corrects || Boolean(selectedCorrection?.can_correct);
  const reviewedAssessment = useRef(assessmentKey);
  useEffect(() => {
    if (reviewedAssessment.current !== assessmentKey && text) setReview(true);
  }, [assessmentKey, text]);
  const assessment = item.latest_assessment;
  const answer = assessment?.answer?.goal_outcome;
  const expectation = item.expectation.context.expectation;
  return (
    <article className="outcome-card">
      <strong>{item.expectation.context.chosen_next}</strong>
      <p>Expected: {expectation.parent_effect}</p>
      {answer ? (
        <>
          <h4>
            {answer.disposition === "continue_observing"
              ? "Still observing results"
              : effectLabels[answer.parent_effect.status]}
          </h4>
          <p>{answer.parent_effect.summary}</p>
          <details>
            <summary>Assessment and evidence</summary>
            <p>{answer.observation_sufficiency}</p>
            <p>{answer.disposition_reason}</p>
            <p>{answer.execution_summary}</p>
            <p>{answer.immediate_effect.summary}</p>
            <p>{answer.concurrent_changes}</p>
            {assessment?.answer?.segments
              ?.flatMap((s) => s.citations)
              .filter(
                (c, i, a) =>
                  a.findIndex((x) => x.evidence_id === c.evidence_id) === i,
              )
              .map((c, i) => (
                <button
                  key={c.evidence_id}
                  onClick={() => onOpenEvidence(c.evidence_id)}
                >
                  Read source {i + 1}
                </button>
              ))}
          </details>
        </>
      ) : (
        <p>
          {assessment?.status === "pending" || assessment?.status === "running"
            ? "The effect is being assessed."
            : assessment?.status === "failed" ||
                assessment?.status === "indeterminate"
              ? "The effect could not be assessed."
              : "The effect has not been assessed yet."}
        </p>
      )}
      {assessment?.freshness === "historical" && (
        <p className="brief-scope-note">
          Earlier assessment. Newer information may change this conclusion.
        </p>
      )}
      <small>
        Adopted {briefDate(item.expectation.accepted_at)} ·{" "}
        {item.status.replaceAll("_", " ")}
      </small>
      <div className="outcome-checkpoint">
        <strong>Next evidence to look for</strong>
        <p>{expectation.observation_basis}</p>
        {expectation.evaluation_horizon && (
          <p>{expectation.evaluation_horizon}</p>
        )}
      </div>
      {observationAllowed && (
        <button onClick={() => setOpen((v) => !v)}>Report what happened</button>
      )}
      {evaluateAllowed && (
        <button
          disabled={pending}
          onClick={() =>
            mutation.mutate({
              kind: "evaluate",
              goalId,
              expectationId: item.expectation.expectation_id,
              assessmentId:
                item.latest_assessment_id ?? assessment?.assessment_id ?? null,
              commandId: crypto.randomUUID(),
            })
          }
        >
          Assess latest observations
        </button>
      )}
      {open && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (
              !observationAllowed ||
              !text.trim() ||
              reportSaved ||
              pending ||
              review ||
              !validCorrection
            )
              return;
            setSubmission({ pending: true, error: null });
            void mutation
              .mutateAsync({
                kind: "observation",
                goalId,
                expectationId: item.expectation.expectation_id,
                assessmentId:
                  item.latest_assessment_id ??
                  assessment?.assessment_id ??
                  null,
                text: text.trim(),
                commandId: command,
                correctsEvidenceId: corrects || undefined,
              })
              .then((receipt) => {
                if (
                  typeof receipt === "object" &&
                  receipt !== null &&
                  "evidence_id" in receipt &&
                  typeof receipt.evidence_id === "string"
                ) {
                  setSavedReport({
                    text: text.trim(),
                    corrects,
                    assessmentId: assessmentKey,
                    evidenceId: receipt.evidence_id,
                  });
                  markTextSafe();
                  markCorrectionSafe();
                }
              })
              .catch((error: unknown) => {
                setSubmission({ pending: false, error });
              })
              .finally(() =>
                setSubmission((current) => ({ ...current, pending: false })),
              );
          }}
        >
          <label>
            What did you observe?
            <textarea
              maxLength={16000}
              value={text}
              disabled={pending}
              onChange={(e) => {
                setText(e.target.value);
                setCommand(crypto.randomUUID());
                mutation.reset();
                setSubmission({ pending: false, error: null });
              }}
            />
          </label>
          <details>
            <summary>Correct an earlier report</summary>
            {observations.isLoading && <p>Reading earlier reports…</p>}
            {observations.isError && (
              <p role="alert">
                Earlier reports could not be read.
                <button
                  type="button"
                  onClick={() => void observations.refetch()}
                >
                  Try again
                </button>
              </p>
            )}
            {observations.data && (
              <label>
                Report to correct
                <select
                  value={corrects}
                  disabled={pending}
                  onChange={(event) => {
                    setCorrects(event.target.value);
                    setCommand(crypto.randomUUID());
                    mutation.reset();
                    setSubmission({ pending: false, error: null });
                  }}
                >
                  <option value="">This is a new observation</option>
                  {observations.data
                    .filter((report) => report.can_correct)
                    .map((report) => (
                      <option
                        key={report.evidence_id}
                        value={report.evidence_id}
                      >
                        {report.author_name ?? "Recorded author"} ·{" "}
                        {briefDate(report.reported_at)} ·{" "}
                        {recordExcerpt(report.text, 100)}
                      </option>
                    ))}
                </select>
              </label>
            )}
            {selectedCorrection && (
              <blockquote>{selectedCorrection.text}</blockquote>
            )}
            {observations.data?.length === 0 && (
              <p>No earlier reports are available to correct.</p>
            )}
            {observations.hasNextPage && (
              <button
                type="button"
                disabled={observations.isFetchingNextPage}
                onClick={() => void observations.fetchNextPage()}
              >
                Load earlier reports
              </button>
            )}
            {corrects && !validCorrection && (
              <p role="alert">
                The selected report is no longer available for correction.
                Select an available report or save this as a new observation.
              </p>
            )}
          </details>
          {reportSaved ? (
            <p role="status">
              This observation is saved. Edit it to report something new.
            </p>
          ) : (
            <button
              type="submit"
              disabled={!text.trim() || pending || review || !validCorrection}
            >
              {pending ? "Saving…" : "Save observation"}
            </button>
          )}
        </form>
      )}
      {savedReport && (
        <p role="status">
          {savedReport.corrects
            ? "Your corrected report is saved; it replaces the selected earlier report as your observation. The earlier report remains in history."
            : "Your report is saved."}{" "}
          Its effect on the goal is assessed separately.
          {savedReport.corrects && (
            <button onClick={() => onOpenEvidence(savedReport.corrects)}>
              Read earlier report
            </button>
          )}
          <button onClick={() => onOpenEvidence(savedReport.evidenceId)}>
            Read saved report
          </button>
        </p>
      )}
      {mutation.isSuccess && mutation.variables?.kind === "evaluate" && (
        <p role="status">
          Saved. The effect on the goal will be assessed from the available
          evidence.
          {Boolean(mutation.data) &&
            typeof mutation.data === "object" &&
            mutation.data !== null &&
            "evidence_id" in mutation.data && (
              <button
                onClick={() =>
                  onOpenEvidence(
                    String(
                      (mutation.data as { evidence_id: unknown }).evidence_id,
                    ),
                  )
                }
              >
                Read saved report
              </button>
            )}
        </p>
      )}
      {review && !reportSaved && !error && (
        <p>
          Your draft is kept. Review the latest result above.
          <button
            onClick={() => {
              reviewedAssessment.current = assessmentKey;
              setCommand(crypto.randomUUID());
              setReview(false);
            }}
          >
            Use latest result and keep my report
          </button>
        </p>
      )}
      {Boolean(error) && (
        <p role="alert">
          {error instanceof ApiError && error.status === 409
            ? "The assessment changed. Your draft has been kept. Review the latest result and submit again."
            : "This could not be saved. Your draft has been kept."}
          <button
            onClick={() => {
              if (error instanceof ApiError && error.status === 409)
                setCommand(crypto.randomUUID());
              mutation.reset();
              setSubmission({ pending: false, error: null });
              reviewedAssessment.current = assessmentKey;
              setReview(false);
            }}
          >
            {error instanceof ApiError && error.status === 409
              ? "Use latest result and keep my report"
              : "Keep report and retry"}
          </button>
        </p>
      )}
    </article>
  );
}
export function GoalContext({
  goalId,
  onOpenEvidence,
}: {
  goalId: string;
  onOpenEvidence: (id: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const context = useStateContext(goalId, open);
  const [visible, setVisible] = useState(3);
  const loaded =
    (context.data?.state_changes.length ?? 0) +
    (context.data?.capabilities.length ?? 0);
  return (
    <details
      className="goal-feedback"
      onToggle={(event) => setOpen(event.currentTarget.open)}
    >
      <summary>Evidence connected to this goal</summary>
      {context.isLoading && <p>Reading connected evidence…</p>}
      {context.isError && (
        <p role="alert">
          Company context could not be read.
          <button onClick={() => void context.refetch()}>Try again</button>
        </p>
      )}
      {context.data?.state_changes.slice(0, visible).map((change) => (
        <article key={change.change_id}>
          <strong>{change.object_name}</strong>
          <p>{recordExcerpt(change.current_statement, 280)}</p>
          {change.current_statement.length > 280 && (
            <details>
              <summary>Read full entry</summary>
              <p>{change.current_statement}</p>
            </details>
          )}
          <small>
            Connected to:{" "}
            {change.goal_impacts
              .flatMap((impact) =>
                impact.conditions.map((condition) => condition.label),
              )
              .join(", ")}
          </small>
          <small>{briefDate(change.occurred_at)}</small>
          {change.evidence_ids.map((id, i) => (
            <button key={id} onClick={() => onOpenEvidence(id)}>
              Read source {i + 1}
            </button>
          ))}
        </article>
      ))}
      {context.data?.capabilities
        .slice(0, Math.max(0, visible - context.data.state_changes.length))
        .map((item) => (
          <article key={`${item.object_id}:${item.statement}`}>
            <strong>{item.statement}</strong>
            <p>
              {item.strength} · {item.confidence} confidence
            </p>
            {item.evidence_ids.map((id, i) => (
              <button key={id} onClick={() => onOpenEvidence(id)}>
                Read source {i + 1}
              </button>
            ))}
          </article>
        ))}
      {context.data &&
        context.data.state_changes.length + context.data.capabilities.length ===
          0 && (
          <p>
            No current assessment links company developments or capabilities to
            this goal. You can explore broader company updates separately.
          </p>
        )}
      {(loaded > visible || context.hasNextPage) && (
        <button
          disabled={context.isFetchingNextPage}
          onClick={() => {
            if (loaded > visible) setVisible((count) => count + 3);
            else
              void context
                .fetchNextPage()
                .then(() => setVisible((count) => count + 3));
          }}
        >
          Show more evidence
        </button>
      )}
      {context.data && !context.data.complete && (
        <p className="brief-scope-note">
          This context covers part of the relevant company records.
        </p>
      )}
    </details>
  );
}
export function GoalEditor({
  goal,
  onClose,
  onSaved,
}: {
  goal?: GoalSummary;
  onClose: () => void;
  onSaved: (id: string) => void;
}) {
  const session = useSession();
  const save = useSaveGoal();
  const allowed = useOperation(goal ? "goal_revise" : "goal_create");
  const [text, setText, markTextSafe] = useGoalDraft(
    `goal-editor:${goal?.goal_id ?? "new"}`,
    goal?.desired_state ?? "",
    (value) => Boolean(value.trim()) && value !== goal?.desired_state,
    (value) => ({
      title: goal ? `Goal edit · ${goalTitle(goal)}` : "New goal",
      resume: goal ? ("goal-edit" as const) : ("goal-create" as const),
      goalId: goal?.goal_id,
      content: value,
    }),
  );
  const [owner, setOwner] = useGoalDraft(
    `goal-editor-owner:${goal?.goal_id ?? "new"}`,
    session.data?.goal_owner_options?.[0]?.object_id ?? "",
  );
  const ownerAvailable = Boolean(
    session.data?.goal_owner_options?.some(
      (option) => option.object_id === owner,
    ),
  );
  const [reviewed, setReviewed] = useGoalDraft<string | undefined>(
    `goal-editor-base:${goal?.goal_id ?? "new"}`,
    undefined,
  );
  const revisionBase = reviewed ?? goal?.version_id;
  const [command, setCommand] = useGoalDraft(
    `goal-editor-command:${goal?.goal_id ?? "new"}`,
    crypto.randomUUID(),
  );
  const ref = useRef<HTMLDivElement>(null);
  useDialogFocus(ref, true, onClose);
  return (
    <div className="goal-editor-backdrop" role="presentation">
      <div
        className="work-panel goal-editor"
        role="dialog"
        aria-modal="true"
        aria-label={goal ? "Edit goal" : "Add goal"}
        ref={ref}
        tabIndex={-1}
      >
        <button
          onClick={onClose}
          className="close"
          aria-label="Close goal editor"
        >
          <ProductIcon name="close" size={18} />
        </button>
        <h2>{goal ? "Edit goal" : "Add a goal"}</h2>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (
              !allowed ||
              !text.trim() ||
              (!goal && !ownerAvailable) ||
              save.isPending ||
              (goal && revisionBase !== goal.version_id)
            )
              return;
            save.mutate(
              {
                goal,
                ownerId: goal?.owner_object_id ?? owner,
                text: text.trim(),
                commandId: command,
              },
              {
                onSuccess: (value) => {
                  if (!goal) {
                    setText("");
                    setReviewed(undefined);
                    setCommand(crypto.randomUUID());
                  } else {
                    setText(value.goal.desired_state);
                    setReviewed(value.goal.version_id);
                  }
                  markTextSafe();
                  onSaved(value.goal.goal_id);
                },
              },
            );
          }}
        >
          {!goal &&
            ((session.data?.goal_owner_options?.length ?? 0) > 1 ||
              !ownerAvailable) && (
              <label>
                Goal owner
                <select
                  value={ownerAvailable ? owner : ""}
                  disabled={save.isPending}
                  onChange={(e) => {
                    setOwner(e.target.value);
                    setCommand(crypto.randomUUID());
                    save.reset();
                  }}
                >
                  {!ownerAvailable && (
                    <option value="">Choose a current owner</option>
                  )}
                  {session.data?.goal_owner_options?.map((o) => (
                    <option value={o.object_id} key={o.object_id}>
                      {o.name}
                    </option>
                  ))}
                </select>
              </label>
            )}
          {!goal && !ownerAvailable && (
            <p role="status">
              The earlier owner is unavailable. Choose a current owner before
              saving this draft.
            </p>
          )}
          <label>
            What should be true when this goal is achieved?
            <textarea
              data-dialog-initial-focus
              disabled={save.isPending}
              value={text}
              maxLength={4000}
              rows={5}
              onChange={(e) => {
                if (goal && reviewed === undefined)
                  setReviewed(goal.version_id);
                setText(e.target.value);
                setCommand(crypto.randomUUID());
                save.reset();
              }}
            />
          </label>
          <p>
            Your goal statement will be saved with your attribution. Its
            progress will need assessment.
          </p>
          <button
            className="primary"
            disabled={
              !allowed ||
              !text.trim() ||
              (!goal && !ownerAvailable) ||
              save.isPending ||
              Boolean(goal && revisionBase !== goal.version_id)
            }
          >
            {save.isPending ? "Saving…" : "Save goal"}
          </button>
          {!allowed && <p>Editing goals is unavailable in this workspace.</p>}
          {save.isError && (
            <p role="alert">
              {save.error instanceof ApiError && save.error.status === 409
                ? "This goal changed while you were editing. Review its latest version before saving your draft."
                : "The goal could not be saved. Your draft is still here."}
            </p>
          )}
          {goal && revisionBase !== goal.version_id && (
            <>
              <p>Latest goal statement: {goal.desired_state}</p>
              <button
                type="button"
                onClick={() => {
                  setReviewed(goal.version_id);
                  setCommand(crypto.randomUUID());
                  save.reset();
                }}
              >
                Use latest version and keep my draft
              </button>
            </>
          )}
        </form>
      </div>
    </div>
  );
}
