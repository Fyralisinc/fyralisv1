import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { z } from "zod";
import { ApiError, request } from "../api/client";
import {
  workflowWorkspaceKind,
  type WorkflowWorkspaceKind,
} from "../api/workflowWorkspace";
import { StaffQuestionThread } from "./StaffQuestions";
import "../design/shaurya-inbox.css";

const id = z.string().min(1);
const targetSchema = z.discriminatedUnion("kind", [
  z.object({ kind: z.literal("decision"), decision_id: id }),
  z.object({
    kind: z.literal("staff_question"),
    question_id: id,
    channel: z.enum(["simulated_whatsapp", "web"]),
  }),
  z.object({ kind: z.literal("work"), work_id: id }),
  z.object({
    kind: z.literal("case"),
    workflow: workflowWorkspaceKind,
    case_id: id,
    subscription_id: id,
  }),
]);
const attentionSchema = z.object({
  items: z.array(
    z.object({
      item_id: id,
      target: targetSchema,
      title: z.string(),
      detail: z.string().nullable(),
      due_at: z.iso.datetime({ offset: true }).nullable(),
      state: z.enum(["unresolved", "reply_received", "decision_recorded"]),
      unread: z.boolean(),
    }),
  ),
});

type Attention = z.infer<typeof attentionSchema>;
type Item = Attention["items"][number];
type Props = {
  identity: string;
  compact?: boolean;
  questionId?: string;
  reportingTimezone?: string;
  webStaffQuestions?: boolean;
  simulatedStaffQuestions?: boolean;
  onOpenInbox: (questionId?: string) => void;
  onOpenDecision: (decisionId: string) => void;
  onOpenWork: (workId: string) => void;
  onOpenCase: (
    workflow: WorkflowWorkspaceKind,
    caseId: string,
    subscriptionId?: string,
  ) => void;
};

const path = "/workspace/attention";
const attentionKey = (identity: string) => ["workspace-attention", identity];

export function useWorkspaceAttention(identity: string, enabled = true) {
  return useQuery({
    queryKey: attentionKey(identity),
    queryFn: async ({ signal }) =>
      attentionSchema.parse(await request(path, { signal })),
    enabled,
    retry: false,
    refetchInterval: enabled ? 15_000 : false,
  });
}
const labels: Record<Item["target"]["kind"], string> = {
  decision: "Decision",
  staff_question: "Staff question",
  work: "Work",
  case: "Workflow follow-up",
};
const statuses: Record<Item["state"], string> = {
  unresolved: "Open",
  reply_received: "Reply received, Work pending",
  decision_recorded: "Decision recorded, Work pending",
};

export function ShauryaInbox({
  identity,
  compact = false,
  questionId,
  reportingTimezone,
  webStaffQuestions,
  simulatedStaffQuestions,
  onOpenInbox,
  onOpenDecision,
  onOpenWork,
  onOpenCase,
}: Props) {
  const queryKey = attentionKey(identity);
  const inbox = useWorkspaceAttention(identity);
  const client = useQueryClient();
  const read = useMutation({
    mutationFn: (itemId: string) =>
      request(path + "/" + encodeURIComponent(itemId) + "/read", {
        method: "POST",
      }),
    onSuccess: (_result, itemId) => {
      client.setQueryData<Attention>(
        queryKey,
        (previous) =>
          previous && {
            items: previous.items.map((item) =>
              item.item_id === itemId ? { ...item, unread: false } : item,
            ),
          },
      );
      void client.invalidateQueries({ queryKey });
    },
    onError: (error) => {
      if (error instanceof ApiError && error.status === 404)
        void client.invalidateQueries({ queryKey });
    },
    retry: false,
  });
  const items = inbox.isError ? [] : (inbox.data?.items ?? []);
  const selected = items.find(
    (item) =>
      item.target.kind === "staff_question" &&
      item.target.question_id === questionId,
  );
  const channel =
    selected?.target.kind === "staff_question"
      ? selected.target.channel
      : webStaffQuestions
        ? "web"
        : simulatedStaffQuestions
          ? "simulated_whatsapp"
          : undefined;
  const stamp =
    reportingTimezone &&
    new Intl.DateTimeFormat(undefined, {
      dateStyle: "medium",
      timeStyle: "short",
      timeZone: reportingTimezone,
    });
  const markRead = (item: Item) => {
    if (item.unread && !(read.isPending && read.variables === item.item_id))
      read.mutate(item.item_id);
  };
  const open = (item: Item) => {
    markRead(item);
    const target = item.target;
    switch (target.kind) {
      case "decision":
        onOpenDecision(target.decision_id);
        break;
      case "staff_question":
        onOpenInbox(target.question_id);
        break;
      case "work":
        onOpenWork(target.work_id);
        break;
      case "case":
        onOpenCase(target.workflow, target.case_id, target.subscription_id);
        break;
    }
  };
  const Title = compact ? "h2" : "h1";

  return (
    <section
      className={
        compact ? "shaurya-inbox shaurya-inbox-preview" : "shaurya-inbox"
      }
      aria-label="Needs my attention"
    >
      <header className="shaurya-inbox-heading">
        <Title>Needs my attention</Title>
        {compact ? (
          <button type="button" onClick={() => onOpenInbox()}>
            Open inbox
          </button>
        ) : (
          !questionId && (
            <button
              type="button"
              disabled={inbox.isFetching}
              onClick={() => void inbox.refetch()}
            >
              Refresh
            </button>
          )
        )}
      </header>
      {!compact && !questionId && (
        <p className="shaurya-inbox-scope">
          Requests for you and follow-ups from workflows you monitor.
        </p>
      )}
      {!compact && questionId ? (
        <div className="shaurya-question">
          <button type="button" onClick={() => onOpenInbox()}>
            Back to inbox
          </button>
          {channel ? (
            <StaffQuestionThread
              key={channel + questionId}
              identity={identity}
              id={questionId}
              channel={channel}
            />
          ) : inbox.isPending ? (
            <p role="status">Loading the staff question…</p>
          ) : (
            <p role="alert">This staff question is unavailable.</p>
          )}
        </div>
      ) : (
        <>
          {inbox.isPending && <p role="status">Loading your inbox…</p>}
          {inbox.isError && (
            <p role="alert">
              Your inbox could not be loaded.{" "}
              {compact && (
                <button type="button" onClick={() => void inbox.refetch()}>
                  Try again
                </button>
              )}
            </p>
          )}
          {inbox.isSuccess && !items.length && (
            <p>Nothing needs your attention right now.</p>
          )}
          {Boolean(items.length) && (
            <ul className="shaurya-inbox-items">
              {(compact ? items.slice(0, 3) : items).map((item) => (
                <li key={item.item_id}>
                  <button
                    type="button"
                    className="shaurya-inbox-item"
                    onClick={() => open(item)}
                  >
                    <span className="shaurya-inbox-item-status">
                      {labels[item.target.kind]} · {statuses[item.state]}
                      {item.unread && (
                        <span className="shaurya-inbox-unread">Unread</span>
                      )}
                    </span>
                    <strong>{item.title}</strong>
                    {item.detail && <span>{item.detail}</span>}
                    {item.due_at && (
                      <time dateTime={item.due_at}>
                        Due{" "}
                        {stamp
                          ? stamp.format(new Date(item.due_at))
                          : new Date(item.due_at).toLocaleString()}
                      </time>
                    )}
                  </button>
                  {!compact && item.unread && (
                    <button
                      type="button"
                      className="shaurya-inbox-mark"
                      aria-label={`Mark as read: ${item.title}`}
                      disabled={
                        read.isPending && read.variables === item.item_id
                      }
                      onClick={() => markRead(item)}
                    >
                      Mark as read
                    </button>
                  )}
                </li>
              ))}
            </ul>
          )}
          {read.isError &&
            !(read.error instanceof ApiError && read.error.status === 404) && (
              <p role="alert">The read receipt could not be saved.</p>
            )}
        </>
      )}
    </section>
  );
}
