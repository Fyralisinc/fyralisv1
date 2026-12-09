import type { GapRead, GoalSummary } from "../model";
import type { WorkspaceAskScope } from "../api/client";

export type DraftRecovery = {
  threadId?: string;
  title: string;
  content: string;
  goalId?: string;
  workspace?: WorkspaceAskScope;
  workId?: string;
  conversationId?: string;
  workflowId?: string;
  resume?:
    | "goal-edit"
    | "goal-create"
    | "ask"
    | "assignment"
    | "goal-conversation"
    | "work"
    | "work-hub"
    | "request"
    | "workflow"
    | "follow-up";
  conditionId?: string;
  interventionIndex?: number;
  assessmentId?: string;
  versionId?: string;
};
export const assignmentDraftKey = "ask:assignment:draft";
export const assignmentDraftRecovery = (content: string): DraftRecovery => ({
  title: "Assignment draft",
  resume: "assignment",
  content,
});
export type PrivateDraftEntry = {
  revision?: number;
  value: unknown;
  unsaved: boolean;
  recovery?: DraftRecovery;
  copiedContent?: string;
  persisted?: boolean;
};
export type PrivateDrafts = Map<string, PrivateDraftEntry>;
export type ReplyReceipt = {
  text: string;
  evidenceId?: string;
  assessmentId: string;
  requestKeys?: string[];
};

export const replyRequestKey = (conditionId: string, index: number) =>
  `${conditionId}:${index}`;

export function savedGoalReply(
  gap: GapRead | undefined,
  questionId: string,
): ReplyReceipt | undefined {
  const report = gap?.clarification_replies?.find(
    (item) => item.question_id === questionId,
  );
  return report && gap?.assessment_id
    ? {
        text: report.text.trim(),
        evidenceId: report.evidence_id,
        assessmentId: gap.assessment_id,
        requestKeys: report.request_key ? [report.request_key] : [],
      }
    : undefined;
}

// This recognizes a contribution to the exact form opened from a request, not goal completion.
export function goalReplies(
  drafts: PrivateDrafts,
  goal: GoalSummary,
  gap?: GapRead,
  requestKey?: string,
) {
  const questions =
    goal.status === "active" &&
    gap?.goal_version_id === goal.version_id &&
    gap.freshness === "current" &&
    gap.inquiry_admission?.status === "admitted"
      ? gap.inquiry_admission.questions
      : [];
  const answered = questions.filter((q) => {
    const local = drafts.get(
      `clarification-receipt:${goal.goal_id}:${goal.version_id}:${q.investigation_id}`,
    )?.value as ReplyReceipt | undefined;
    const saved = local ?? savedGoalReply(gap, q.investigation_id);
    const text =
      drafts.get(`clarification:${goal.goal_id}:${q.investigation_id}`)
        ?.value ?? saved?.text;
    return (
      saved?.assessmentId === gap?.assessment_id &&
      typeof text === "string" &&
      saved?.text === text.trim() &&
      (!requestKey || saved.requestKeys?.includes(requestKey))
    );
  }).length;
  return {
    answered,
    total: questions.length,
    complete: questions.length > 0 && answered === questions.length,
  };
}
