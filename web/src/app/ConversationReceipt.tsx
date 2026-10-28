import { useState } from "react";
import { WorkflowReview } from "./WorkflowReview";
import { WorkReceipt } from "./WorkReceipt";
import { api, currentSessionVersion } from "../api/client";
import { workApi, type ArtifactRef } from "../api/work";
import type { AskResponse, GapRead, GoalSummary } from "../model";
import { useUI } from "../state/ui";
import { useGoalDraft } from "./GoalDrafts";
import {
  useOperation,
  useResolveNext,
  useSetGoalPinned,
} from "./useProductData";

export function ConversationReceipt({
  answer,
  goal,
  gap,
  onOpenEvidence,
  onRefresh,
  showNavigation = true,
  showActions = true,
}: {
  answer: AskResponse;
  goal?: GoalSummary;
  gap?: GapRead;
  onOpenEvidence: (id: string) => void;
  onRefresh: () => void;
  showNavigation?: boolean;
  showActions?: boolean;
}) {
  const [recovered, setRecovered] = useGoalDraft<AskResponse | undefined>(
    `ask-receipt:${answer.conversation_id}`,
    undefined,
  );
  const [done, setDone] = useGoalDraft<string | undefined>(
    `ask-action:${answer.conversation_id}`,
    undefined,
  );
  const [workflowFiles, setWorkflowFiles] = useState<ArtifactRef[]>([]);
  const chooseWorkflowFiles = async () => {
    const version = currentSessionVersion();
    try {
      const context = await workApi.context();
      const pages = await Promise.all(context.workspace_ids.map((id) => workApi.index(id)));
      if (version === currentSessionVersion()) setWorkflowFiles(pages.flatMap((page) => page.index.artifacts));
    } catch {
      if (version === currentSessionVersion()) setWorkflowFiles([]);
    }
  };
  const [saving, setSaving] = useState(false);
  const [failed, setFailed] = useState(false);
  const pin = useSetGoalPinned();
  const next = useResolveNext();
  const canPin = useOperation("company_write");
  const canNext = useOperation("next_resolve");
  const ui = useUI();
  const current = recovered ?? answer;
  const report = current.message_receipt?.report;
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
    !current.message_receipt?.workflow &&
    !current.work &&
    !current.message_receipt?.work &&
    !current.message_receipt?.work_proposal &&
    !report &&
    !action &&
    !actionMessage &&
    !(showNavigation && navigation)
  )
    return null;
  return (
    <div className="conversation-receipt">
      {current.message_receipt?.workflow && <WorkflowReview initial={current.message_receipt.workflow} onOpenEvidence={onOpenEvidence} artifacts={workflowFiles} onChooseExample={() => void chooseWorkflowFiles()} />}
      {(current.work ?? current.message_receipt?.work) && (
        <WorkReceipt
          initial={(current.work ?? current.message_receipt?.work)!}
        />
      )}
      {current.message_receipt?.work_proposal && (
        <section aria-label="Prepared work">
          <p>{current.message_receipt.work_proposal.outcome}</p>
          <p>{current.message_receipt.work_proposal.message}</p>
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
                  Read your saved report ↗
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
          Open this goal →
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
