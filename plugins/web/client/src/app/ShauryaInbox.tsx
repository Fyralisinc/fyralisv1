import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { z } from "zod";
import { ApiError, request } from "../api/client";
import { dealerOrderJourneySchema } from "../api/dealerOrderJourneys";
import {
  workflowWorkspaceKind,
  type WorkflowWorkspaceKind,
} from "../api/workflowWorkspace";
import { FollowUpDate, RecordFollowUpDetail } from "./RecordFollowUpDetail";
import {
  SharedRecordFollowUps,
  sharedRecordFollowUpKey,
  useSharedRecordFollowUps,
} from "./SharedRecordFollowUps";
import { StaffQuestionThread } from "./StaffQuestions";
import "../design/shaurya-inbox.css";

const id = z.string().min(1);
const instant = z.iso.datetime({ offset: true });
const amount = z.string().regex(/^\d+(?:\.\d+)?$/);
const original = z.object({
  evidence_id: id,
  resource_id: id,
  artifact_id: id,
  logical_revision: z.int().positive(),
  row_numbers: z.array(z.int().positive()).min(1),
  subscription_id: id,
  snapshot_id: id,
  case_id: id,
});
const sentFollowUpSchema = z.object({
  owner_label: id,
  local_date: z.iso.date(),
  days_overdue: z.int().nonnegative(),
  accepted_at: instant.nullable(),
  accepted_local_date: z.iso.date().nullable(),
  dispatch_reconciled: z.boolean().optional(),
  reporting_timezone: id,
  latest_update: z
    .object({
      id,
      author_id: id,
      author_label: id,
      text: id,
      posted_at: instant,
    })
    .nullable(),
  finance: z
    .object({
      currency: z.literal("NPR"),
      overdue_balance: amount,
      net_posted_since_request: z
        .string()
        .regex(/^-?\d+(?:\.\d+)?$/)
        .nullable(),
      remaining_promise: amount.nullish(),
      bank_source: original,
      balance_source: original,
    })
    .nullable(),
});
const targetSchema = z.discriminatedUnion("kind", [
  z.object({ kind: z.literal("decision"), decision_id: id }),
  z.object({
    kind: z.literal("staff_question"),
    question_id: id,
    channel: z.enum(["simulated_whatsapp", "web"]),
  }),
  z.object({ kind: z.literal("work"), work_id: id }),
  z.object({
    kind: z.literal("record_follow_up"),
    workflow: workflowWorkspaceKind,
    follow_up_id: id,
    latest_update_id: id.nullish(),
    direction: z.enum(["received", "sent"]),
    due_date: z.iso.date(),
  }),
  z.object({
    kind: z.literal("case"),
    workflow: workflowWorkspaceKind,
    case_id: id,
    subscription_id: id,
  }),
]);
const attentionSchema = z.object({
  dealer_order_journeys: z.array(dealerOrderJourneySchema).optional(),
  items: z.array(
    z.object({
      item_id: id,
      target: targetSchema,
      title: z.string(),
      detail: z.string().nullable(),
      due_at: instant.nullable(),
      state: z.enum([
        "unresolved",
        "reply_received",
        "decision_recorded",
        "follow_up_requested",
        "follow_up_accepted",
        "follow_up_updated",
      ]),
      unread: z.boolean(),
      follow_up: sentFollowUpSchema.nullish(),
    }),
  ),
});

type Attention = z.infer<typeof attentionSchema>;
type Item = Attention["items"][number];
export type SentFollowUp = Omit<Item, "target"> & {
  target: Extract<Item["target"], { kind: "record_follow_up" }>;
};
type Props = {
  identity: string;
  compact?: boolean;
  questionId?: string;
  followUpId?: string;
  sharedFollowUpId?: string;
  onOpenFollowUp?: (id: string) => void;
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
    refetchOnMount: "always",
    refetchInterval: enabled ? 15_000 : false,
  });
}
const labels: Record<Item["target"]["kind"], string> = {
  decision: "Decision",
  staff_question: "Staff question",
  work: "Work",
  case: "Workflow follow-up",
  record_follow_up: "Follow-up",
};
const statuses: Record<Item["state"], string> = {
  follow_up_requested: "Awaiting acceptance",
  follow_up_accepted: "Accepted",
  follow_up_updated: "Staff update",
  unresolved: "Open",
  reply_received: "Reply received, Work pending",
  decision_recorded: "Decision recorded, Work pending",
};

export function ShauryaInbox({
  identity,
  compact = false,
  questionId,
  followUpId,
  sharedFollowUpId,
  onOpenFollowUp,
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
  const showShared = !compact && !questionId && !followUpId;
  const shared = useSharedRecordFollowUps(identity, showShared);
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
  const sharedItems =
    shared.isError || !shared.isFetchedAfterMount ? [] : (shared.data ?? []);
  const sharedLoadFailed =
    shared.isError &&
    !(
      shared.error instanceof ApiError &&
      [401, 403, 404].includes(shared.error.status)
    );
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
  const followUpNotice = items.find(
    (item) =>
      item.target.kind === "record_follow_up" &&
      item.target.follow_up_id === followUpId,
  );
  const open = (item: Item) => {
    if (item.target.kind !== "record_follow_up") markRead(item);
    const target = item.target;
    switch (target.kind) {
      case "record_follow_up":
        onOpenFollowUp?.(target.follow_up_id);
        break;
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
          !questionId &&
          !followUpId && (
            <button
              type="button"
              disabled={inbox.isFetching || shared.isFetching}
              onClick={() => {
                void inbox.refetch();
                void shared.refetch();
                void client.refetchQueries({
                  queryKey: sharedRecordFollowUpKey(identity),
                  type: "active",
                });
              }}
            >
              Refresh
            </button>
          )
        )}
      </header>
      {!compact && !questionId && !followUpId && (
        <p className="shaurya-inbox-scope">
          Requests for you, follow-ups you sent, and cases you monitor.
        </p>
      )}
      {!compact && followUpId ? (
        <div className="shaurya-question">
          <button type="button" onClick={() => onOpenInbox()}>
            Back to inbox
          </button>
          <RecordFollowUpDetail
            key={identity + followUpId}
            identity={identity}
            followUpId={followUpId}
            unreadNotice={
              followUpNotice?.unread ? followUpNotice.item_id : undefined
            }
            noticeUpdateId={
              followUpNotice?.target.kind === "record_follow_up"
                ? (followUpNotice.target.latest_update_id ?? undefined)
                : undefined
            }
            onRead={read.mutate}
            reportingTimezone={reportingTimezone}
            onOpenCase={onOpenCase}
          />
        </div>
      ) : !compact && questionId ? (
        <div className="shaurya-question">
          <button type="button" onClick={() => onOpenInbox()}>
            Back to inbox
          </button>
          {channel ? (
            <StaffQuestionThread
              key={channel + questionId}
              identity={identity}
              id={questionId}
              reportingTimezone={reportingTimezone}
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
          {showShared && sharedItems.length > 0 && (
            <SharedRecordFollowUps
              key={JSON.stringify([identity, sharedFollowUpId])}
              identity={identity}
              items={sharedItems}
              selectedId={sharedFollowUpId}
              reportingTimezone={reportingTimezone}
              onAccessLost={() => void shared.refetch()}
            />
          )}
          {showShared && sharedLoadFailed && (
            <p>Shared follow-ups could not be loaded. Refresh to try again.</p>
          )}
          {inbox.isSuccess &&
            !items.length &&
            !sharedItems.length &&
            !shared.isFetching &&
            !sharedLoadFailed && <p>Nothing needs your attention right now.</p>}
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
                      {item.target.kind === "record_follow_up"
                        ? item.target.direction === "sent"
                          ? "Follow-up you sent"
                          : "Follow-up for you"
                        : labels[item.target.kind]}{" "}
                      · {statuses[item.state]}
                      {item.unread && (
                        <span className="shaurya-inbox-unread">Unread</span>
                      )}
                    </span>
                    <strong>{item.title}</strong>
                    {item.detail && <span>{item.detail}</span>}
                    {item.target.kind === "record_follow_up" && (
                      <span>
                        Due <FollowUpDate value={item.target.due_date} />
                      </span>
                    )}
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
