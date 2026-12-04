import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { ApiError } from "../api/client";
import {
  acceptRecordFollowUp,
  readRecordFollowUp,
  postRecordFollowUpUpdate,
  setRecordFollowUpReviewer,
  type RecordFollowUp,
} from "../api/recordFollowUps";
import type { WorkflowWorkspaceKind } from "../api/workflowWorkspace";

const calendarDay = new Intl.DateTimeFormat(undefined, {
  dateStyle: "medium",
  timeZone: "UTC",
});

export function FollowUpDate({ value }: { value: string }) {
  return (
    <time dateTime={value}>
      {calendarDay.format(new Date(value + "T00:00:00Z"))}
    </time>
  );
}

export function OriginalFollowUpInstruction({
  record,
  reportingTimezone,
  className,
}: {
  record: Pick<RecordFollowUp, "instruction" | "requested_at">;
  reportingTimezone?: string;
  className: string;
}) {
  if (!record.instruction) return null;
  const date = new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeZone: reportingTimezone,
  });
  return (
    <p className={className}>
      <strong>Original instruction</strong>
      {" · "}
      <time dateTime={record.requested_at}>
        {date.format(new Date(record.requested_at))}
      </time>
      <br />
      <span>{record.instruction}</span>
    </p>
  );
}

type Props = {
  identity: string;
  followUpId: string;
  unreadNotice?: string;
  noticeUpdateId?: string;
  onRead: (noticeId: string) => void;
  reportingTimezone?: string;
  onOpenCase: (
    workflow: WorkflowWorkspaceKind,
    caseId: string,
    subscriptionId: string,
  ) => void;
};

const accessLost = (error: unknown) =>
  error instanceof ApiError && [401, 403, 404].includes(error.status);

function FollowUpSharing({
  record,
  refresh,
  reload,
}: {
  record: RecordFollowUp;
  refresh: (confirmed: RecordFollowUp) => Promise<void>;
  reload: () => void;
}) {
  const [selection, setSelection] = useState("");
  const reviewer = record.reviewer_choices.find(({ id }) => id === selection);
  const sharing = useMutation({
    mutationFn: (reviewerId: string | null) =>
      setRecordFollowUpReviewer(record.id, reviewerId),
    retry: false,
    onSuccess: async (confirmed) => {
      await refresh(confirmed);
      setSelection("");
    },
    onError: reload,
  });
  const revoked = sharing.isSuccess && sharing.variables === null;
  if (
    !record.shared_with &&
    !record.reviewer_choices.length &&
    !sharing.isError &&
    !revoked
  )
    return null;
  return (
    <section className="shaurya-follow-up-updates" aria-label="Share status">
      <h3>Share status</h3>
      <p>
        Share the record, owner, due date and acceptance status with one
        reviewer.
      </p>
      {record.shared_with ? (
        <>
          <p role="status">Shared with {record.shared_with.label}.</p>
          <button
            type="button"
            disabled={sharing.isPending}
            onClick={() => sharing.mutate(null)}
          >
            {sharing.isPending ? "Revoking…" : "Revoke access"}
          </button>
        </>
      ) : record.reviewer_choices.length > 0 ? (
        <form
          onSubmit={(event) => {
            event.preventDefault();
            if (reviewer && !sharing.isPending) sharing.mutate(reviewer.id);
          }}
        >
          <label>
            Reviewer
            <select
              required
              value={reviewer?.id ?? ""}
              disabled={sharing.isPending}
              onChange={(event) => {
                setSelection(event.target.value);
                sharing.reset();
              }}
            >
              <option value="">Choose a reviewer</option>
              {record.reviewer_choices.map(({ id, label }) => (
                <option key={id} value={id}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <button type="submit" disabled={!reviewer || sharing.isPending}>
            {sharing.isPending ? "Sharing…" : "Share status"}
          </button>
        </form>
      ) : null}
      {sharing.isError && (
        <p role="alert">
          {sharing.variables === null
            ? "Access couldn’t be revoked. Try again."
            : "Status couldn’t be shared. Check the reviewer and try again."}
        </p>
      )}
      {revoked && !record.shared_with && <p role="status">Access revoked.</p>}
    </section>
  );
}

export function RecordFollowUpDetail({
  identity,
  followUpId,
  unreadNotice,
  noticeUpdateId,
  onRead,
  reportingTimezone,
  onOpenCase,
}: Props) {
  const client = useQueryClient();
  const key = [
    "record-follow-up",
    identity,
    followUpId,
    noticeUpdateId ?? null,
  ];
  const item = useQuery({
    queryKey: key,
    queryFn: ({ signal }) => readRecordFollowUp(followUpId, signal),
    refetchOnMount: "always",
    retry: false,
    refetchInterval: 15_000,
  });
  const matchedUpdate =
    !noticeUpdateId ||
    item.data?.updates.some((note) => note.id === noticeUpdateId);
  const lastRead = useRef<string | undefined>(undefined);
  useEffect(() => {
    if (
      item.isSuccess &&
      item.isFetchedAfterMount &&
      matchedUpdate &&
      unreadNotice &&
      lastRead.current !== unreadNotice
    ) {
      lastRead.current = unreadNotice;
      onRead(unreadNotice);
    }
  }, [
    item.isSuccess,
    item.isFetchedAfterMount,
    matchedUpdate,
    unreadNotice,
    onRead,
  ]);
  const refresh = async (confirmed: RecordFollowUp) => {
    await client.cancelQueries({ queryKey: key, exact: true });
    client.setQueryData(key, confirmed);
    void client.invalidateQueries({
      queryKey: ["workspace-attention", identity],
    });
  };
  const checkAccess = (error: unknown) => {
    if (accessLost(error)) {
      void item.refetch();
      void client.invalidateQueries({
        queryKey: ["workspace-attention", identity],
      });
    }
  };
  const accept = useMutation({
    mutationFn: () => acceptRecordFollowUp(followUpId),
    retry: false,
    onSuccess: refresh,
    onError: checkAccess,
  });
  const [draft, setDraft] = useState("");
  const timingHintId = useId();
  const pendingCommand = useRef<{ command_id: string; text: string } | null>(
    null,
  );
  const post = useMutation({
    mutationFn: (command: { command_id: string; text: string }) =>
      postRecordFollowUpUpdate(followUpId, command),
    retry: false,
    onSuccess: async (confirmed) => {
      await refresh(confirmed);
      pendingCommand.current = null;
      setDraft("");
    },
    onError: checkAccess,
  });
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const text = draft.trim();
    if (!text || post.isPending || !item.data?.can_update) return;
    if (pendingCommand.current?.text !== text) {
      pendingCommand.current = { command_id: crypto.randomUUID(), text };
    }
    post.mutate(pendingCommand.current);
  };
  if (item.isPending || (item.isFetching && !item.isFetchedAfterMount)) {
    return <p role="status">Loading follow-up…</p>;
  }
  if (
    accessLost(item.error) ||
    accessLost(accept.error) ||
    accessLost(post.error)
  ) {
    return <p role="alert">This follow-up is unavailable to you.</p>;
  }
  if (item.isError || !item.data) {
    return (
      <p role="alert">
        Your follow-up could not be loaded.{" "}
        <button type="button" onClick={() => void item.refetch()}>
          Try again
        </button>
      </p>
    );
  }
  const record = item.data;
  const localDate = record.accepted_at
    ? record.accepted_local_date
    : record.local_date;
  const missedDeadline = localDate != null && record.due_date < localDate;
  const stamp = new Intl.DateTimeFormat(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
    timeZone: reportingTimezone,
    timeZoneName: "short",
  });
  const source =
    record.subscription_id && record.case_id
      ? { subscriptionId: record.subscription_id, caseId: record.case_id }
      : null;
  return (
    <article className="shaurya-follow-up-detail">
      <p className="shaurya-follow-up-kind">Follow-up request</p>
      <h2>{record.record_label}</h2>
      <dl>
        <div>
          <dt>Requested by</dt>
          <dd>{record.requester_label}</dd>
        </div>
        <div>
          <dt>Owner</dt>
          <dd>{record.owner_label}</dd>
        </div>
        <div>
          <dt>{missedDeadline ? "Original due date" : "Due date"}</dt>
          <dd>
            <FollowUpDate value={record.due_date} />
          </dd>
        </div>
        <div>
          <dt>Requested</dt>
          <dd>
            <time dateTime={record.requested_at}>
              {stamp.format(new Date(record.requested_at))}
            </time>
          </dd>
        </div>
      </dl>
      <OriginalFollowUpInstruction
        record={record}
        reportingTimezone={reportingTimezone}
        className="shaurya-follow-up-instruction"
      />
      <div className="shaurya-follow-up-response" aria-live="polite">
        {record.accepted_at ? (
          <>
            <strong>
              {missedDeadline ? "Accepted late by" : "Accepted by"}{" "}
              {record.owner_label}
            </strong>
            <time dateTime={record.accepted_at}>
              {stamp.format(new Date(record.accepted_at))}
            </time>
          </>
        ) : record.can_accept ? (
          <>
            {missedDeadline ? (
              <span>
                The deadline has passed. Accept the follow-up, then share when
                to expect your next update.
              </span>
            ) : record.local_date ? (
              <span>
                Accept to confirm you’ll follow up by{" "}
                <FollowUpDate value={record.due_date} />.
              </span>
            ) : (
              <span>
                Accept to confirm you’re taking ownership of this follow-up.
              </span>
            )}
            <button
              type="button"
              className="workflow-workspace__button workflow-workspace__button--primary"
              disabled={accept.isPending}
              onClick={() => accept.mutate()}
            >
              {accept.isPending ? "Accepting…" : "Accept follow-up"}
            </button>
          </>
        ) : (
          <span>
            {missedDeadline && "The deadline has passed. "}
            Waiting for {record.owner_label} to accept.
          </span>
        )}
        {accept.isError && !record.accepted_at && (
          <p role="alert">Acceptance couldn’t be confirmed. Try again.</p>
        )}
      </div>
      {(record.can_update || record.updates.length > 0) && (
        <section
          className="shaurya-follow-up-updates"
          aria-label="Staff updates"
        >
          <h3>Staff updates</h3>
          {record.updates.length > 0 && (
            <ol>
              {record.updates.map((note) => (
                <li key={note.id}>
                  <div>
                    <strong>{note.author_label}</strong>{" "}
                    <time dateTime={note.posted_at}>
                      {stamp.format(new Date(note.posted_at))}
                    </time>
                  </div>
                  <p>{note.text}</p>
                </li>
              ))}
            </ol>
          )}
          {record.can_update && (
            <form onSubmit={submit}>
              {missedDeadline && (
                <span id={timingHintId}>
                  Include when you expect to give your next update.
                </span>
              )}
              <label>
                Your update
                <textarea
                  aria-describedby={missedDeadline ? timingHintId : undefined}
                  value={draft}
                  required
                  maxLength={1000}
                  rows={3}
                  disabled={post.isPending}
                  placeholder="Report progress or ask for information."
                  onChange={(e) => {
                    setDraft(e.target.value);
                    if (post.isError) post.reset();
                  }}
                />
              </label>
              <span className="shaurya-follow-up-audience">
                Visible to {record.requester_label} on this request.
              </span>
              <button
                type="submit"
                className="workflow-workspace__button workflow-workspace__button--primary"
                disabled={!draft.trim() || post.isPending}
              >
                {post.isPending ? "Posting…" : "Post update"}
              </button>
              {post.isError && (
                <p role="alert">
                  Your update couldn’t be confirmed. Try again.
                </p>
              )}
              {post.isSuccess && !draft && <p role="status">Update posted.</p>}
            </form>
          )}
        </section>
      )}
      <FollowUpSharing
        record={record}
        refresh={refresh}
        reload={() => void item.refetch()}
      />
      {source && (
        <button
          type="button"
          onClick={() =>
            onOpenCase(record.workflow, source.caseId, source.subscriptionId)
          }
        >
          Open source record
        </button>
      )}
    </article>
  );
}
