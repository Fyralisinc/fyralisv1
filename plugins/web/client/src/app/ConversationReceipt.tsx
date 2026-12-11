import { ProductIcon } from "./ProductIcon";
import { useState } from "react";
import { WorkflowReview } from "./WorkflowReview";
import { WorkReceipt } from "./WorkReceipt";
import { GoalPursuitReceipt } from "./GoalPursuitReceipt";
import { api } from "../api/client";
import type { AskResponse, GapRead, GoalSummary } from "../model";
import { useUI } from "../state/ui";
import { useGoalDraft } from "./GoalDrafts";
import {
  useOperation,
  useSession,
  useResolveNext,
  useSetGoalPinned,
} from "./useProductData";
import type { WorkflowProjection } from "../api/workflows";

export function ConversationReceipt({
  answer,
  goal,
  gap,
  onOpenEvidence,
  onRefresh,
  onOpenWork,
  showNavigation = true,
  showActions = true,
  workflowResumeRequest,
  onWorkflowResumeHandled,
  onInvoiceWorkflowChange,
  showInvoiceWorkflow = true,
}: {
  answer: AskResponse;
  goal?: GoalSummary;
  gap?: GapRead;
  onOpenEvidence: (id: string) => void;
  onRefresh: () => void;
  onOpenWork?: (id: string) => void;
  showNavigation?: boolean;
  showActions?: boolean;
  workflowResumeRequest?: number;
  onWorkflowResumeHandled?: (request: number) => void;
  onInvoiceWorkflowChange?: (workflow: WorkflowProjection) => void;
  showInvoiceWorkflow?: boolean;
}) {
  const [recovered, setRecovered] = useGoalDraft<AskResponse | undefined>(
    `ask-receipt:${answer.conversation_id}`,
    undefined,
  );
  const [done, setDone] = useGoalDraft<string | undefined>(
    `ask-action:${answer.conversation_id}`,
    undefined,
  );
  const [saving, setSaving] = useState(false);
  const [failed, setFailed] = useState(false);
  const pin = useSetGoalPinned();
  const next = useResolveNext();
  const session = useSession();
  const canActivateStaffCases =
    session.isSuccess &&
    session.data.operations?.staff_case_subscriptions === true;
  const canPin = useOperation("company_write");
  const canNext = useOperation("next_resolve");
  const ui = useUI();
  const current = recovered ?? answer;
  const pursuit = current.goal_pursuit ?? current.message_receipt?.goal_pursuit;
  const workflow =
    !current.invoice_workflow_text || showInvoiceWorkflow
      ? current.message_receipt?.workflow
      : undefined;
  const report = current.message_receipt?.report;
  const workProposal = current.message_receipt?.work_proposal;
  const action = showActions ? current.proposed_action : undefined;
  const actionMessage = showActions
    ? current.message_receipt?.action_message
    : undefined;
  const navigation =
    current.visual_result?.type === "goal_focus"
      ? current.visual_result
      : undefined;
  const reviewNeeded = report?.status === "needs_review";
  const version =
    goal?.goal_id === report?.retry?.goal_id ? goal?.version_id : undefined;
  const retry = async () => {
    if (saving) return;
    setSaving(true);
    setFailed(false);
    try {
      setRecovered(await api.retryAskReport(answer.conversation_id, version));
      onRefresh();
    } catch {
      setFailed(true);
    } finally {
      setSaving(false);
    }
  };
  if (
    !pursuit &&
    !workflow &&
    !current.work &&
    !current.message_receipt?.work &&
    !workProposal &&
    !report &&
    !action &&
    !actionMessage &&
    !(showNavigation && navigation)
  )
    return null;
  return (
    <div className="conversation-receipt">
      {pursuit && (
        <GoalPursuitReceipt
          initial={pursuit}
          outcome={
            goal?.goal_id === pursuit.goal_id ? goal.desired_state : undefined
          }
          onRefresh={onRefresh}
          onOpenWork={onOpenWork}
        />
      )}
      {workflow && (
        <WorkflowReview
          initial={workflow}
          conversationId={answer.conversation_id}
          canActivateStaffCases={canActivateStaffCases}
          resumeRequest={workflowResumeRequest}
          onResumeHandled={onWorkflowResumeHandled}
          onOpenEvidence={onOpenEvidence}
          textFirst={current.invoice_workflow_text}
          onChange={onInvoiceWorkflowChange}
        />
      )}
      {(current.work ?? current.message_receipt?.work) && (
        <>
          {onOpenWork && (
            <button
              onClick={() =>
                onOpenWork(
                  (current.work ?? current.message_receipt?.work)!.request
                    .command_id,
                )
              }
            >
              View work
            </button>
          )}
          <WorkReceipt
            initial={(current.work ?? current.message_receipt?.work)!}
          />
        </>
      )}
      {workProposal && (
        <section aria-label="Work could not start">
          <p>
            <strong>Work could not start</strong>
          </p>
          <p role="status">{workProposal.message}</p>
        </section>
      )}
      {report && (
        <div aria-label="Your contribution">
          {report.status === "saved_for_processing" ? (
            <p role="status">
              Your {report.kind ?? "update"} is recorded.{" "}
              {report.evidence_id && (
                <button
                  className="source-open"
                  onClick={() => onOpenEvidence(report.evidence_id!)}
                >
                  Read your saved report{" "}
                  <ProductIcon name="external" size={16} />
                </button>
              )}
            </p>
          ) : (
            <>
              <p role="alert">{report.message}</p>
              {reviewNeeded && (
                <button onClick={onRefresh}>Review the latest goal</button>
              )}
              {report.retry && (
                <button
                  disabled={
                    saving ||
                    (reviewNeeded &&
                      (!version || version === report.retry.goal_version_id))
                  }
                  onClick={() => void retry()}
                >
                  {saving
                    ? "Saving…"
                    : reviewNeeded
                      ? "Save against the current goal"
                      : "Retry saving this update"}
                </button>
              )}
              {failed && (
                <p role="alert">
                  The update could not be saved. Your message is still here.
                </p>
              )}
            </>
          )}
        </div>
      )}
      {actionMessage && <p>{actionMessage}</p>}
      {showNavigation && navigation && (
        <button onClick={() => ui.selectGoal(navigation.goal_id)}>
          Open this goal <ProductIcon name="forward" size={16} />
        </button>
      )}
      {action && (
        <section className="proposed-action" aria-label="Proposed change">
          {done ? (
            <p role="status">{done}</p>
          ) : (
            <>
              <p>
                {action.type === "set_goal_pin"
                  ? action.pinned
                    ? "Pin this goal?"
                    : "Remove this goal’s pin?"
                  : "Refresh the next step for this goal?"}
              </p>
              <button
                disabled={
                  pin.isPending ||
                  next.isPending ||
                  (action.type === "set_goal_pin"
                    ? !canPin
                    : !canNext ||
                      (gap !== undefined && gap.freshness !== "current"))
                }
                onClick={() => {
                  if (action.type === "set_goal_pin")
                    pin.mutate(
                      { goalId: action.goal_id, pinned: action.pinned },
                      {
                        onSuccess: () =>
                          setDone(
                            action.pinned ? "Goal pinned." : "Goal unpinned.",
                          ),
                      },
                    );
                  else
                    next.mutate(
                      {
                        goalId: action.goal_id,
                        goalVersionId: action.goal_version_id,
                        gapAssessmentId: action.gap_assessment_id,
                      },
                      {
                        onSuccess: (result) =>
                          setDone(
                            result.status === "completed"
                              ? "Next step updated."
                              : "Next step refresh started.",
                          ),
                      },
                    );
                }}
              >
                {pin.isPending || next.isPending ? "Saving…" : "Confirm"}
              </button>
              {(pin.isError || next.isError) && (
                <p role="alert">
                  The change could not be applied. Review the current goal and
                  retry.
                </p>
              )}
            </>
          )}
        </section>
      )}
    </div>
  );
}
