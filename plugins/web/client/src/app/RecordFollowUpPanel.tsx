import {
  useEffect,
  useId,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  FollowUpDate,
  OriginalFollowUpInstruction,
} from "./RecordFollowUpDetail";
import { useWorkspaceAttention } from "./ShauryaInbox";
import { workspaceHref } from "../state/ui";
import { ApiError } from "../api/client";
import {
  readRecordFollowUpContext,
  issueRecordFollowUp,
  type FollowUpRecord,
  type RecordFollowUpContext,
} from "../api/recordFollowUps";

const button = "workflow-workspace__button";
const primary = button + " workflow-workspace__button--primary";

function FollowUpLink({
  id,
  onOpen,
  className,
  children,
}: {
  id: string;
  onOpen?: (id: string) => void;
  className: string;
  children: ReactNode;
}) {
  return (
    <a
      className={className}
      href={workspaceHref({ section: "alerts", followUpId: id })}
      onClick={(event) => {
        if (
          !onOpen ||
          event.button !== 0 ||
          event.metaKey ||
          event.ctrlKey ||
          event.shiftKey ||
          event.altKey
        )
          return;
        event.preventDefault();
        onOpen(id);
      }}
    >
      {children}
    </a>
  );
}

export function RecordFollowUpPanel({
  identity,
  record,
  snapshotId,
  localDate,
  timezone,
  stale,
  showRequestWhileLoading,
  onRefresh,
  onOpenFollowUp,
}: {
  identity: string;
  record: FollowUpRecord;
  snapshotId: string;
  localDate: string | null;
  timezone: string;
  stale: boolean;
  showRequestWhileLoading: boolean;
  onRefresh: () => void;
  onOpenFollowUp?: (id: string) => void;
}) {
  const client = useQueryClient();
  const key = [
    "workflow-workspace",
    identity,
    record.workflow,
    "record-follow-up",
    record.subscription_id,
    record.case_id,
    snapshotId,
  ];
  const query = useQuery({
    queryKey: key,
    queryFn: ({ signal }) => readRecordFollowUpContext(record, signal),
    retry: false,
    refetchInterval: ({ state }) =>
      state.data?.follow_up?.status === "requested" ? 5000 : false,
  });
  const [open, setOpen] = useState(false);
  const [owner, setOwner] = useState("");
  const [due, setDue] = useState("");
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [sending, setSending] = useState(false);
  const inFlight = useRef(false);
  const command = useRef<{ content: string; id: string } | null>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const ownerInput = useRef<HTMLSelectElement>(null);
  const ownerId = useId();
  const state =
    query.isSuccess && (query.isFetchedAfterMount || !query.isFetching)
      ? query.data
      : null;
  const existing = state?.follow_up;
  const canIssue =
    state?.eligible && !existing && !stale && state.snapshot_id === snapshotId;

  useEffect(() => {
    if (open && canIssue) ownerInput.current?.focus();
  }, [open, canIssue]);

  const close = () => {
    if (inFlight.current) return;
    setOpen(false);
    setError("");
    requestAnimationFrame(() => trigger.current?.focus());
  };

  const send = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!canIssue || inFlight.current) return;
    if (!state.owners.some((person) => person.id === owner)) {
      setError("Choose an available owner.");
      ownerInput.current?.focus();
      return;
    }
    const fields = {
      ...record,
      snapshot_id: snapshotId,
      owner_id: owner,
      due_date: due,
      instruction: note.trim() || null,
    };
    const content = JSON.stringify(fields);
    if (command.current?.content !== content) {
      command.current = { content, id: crypto.randomUUID() };
    }
    inFlight.current = true;
    setSending(true);
    setError("");
    try {
      const followUp = await issueRecordFollowUp({
        ...fields,
        command_id: command.current.id,
      });
      await client.cancelQueries({ queryKey: key, exact: true });
      client.setQueryData<RecordFollowUpContext>(key, {
        ...state,
        follow_up: followUp,
      });
      void client.invalidateQueries({
        queryKey: ["workspace-attention", identity],
      });
      setOpen(false);
    } catch (reason) {
      if (
        reason instanceof ApiError &&
        [401, 403, 404].includes(reason.status)
      ) {
        setError("You no longer have access to request this follow-up.");
      } else if (
        reason instanceof ApiError &&
        [409, 422].includes(reason.status)
      ) {
        setError(
          reason.message === reason.code
            ? "Check the owner and due date, then try again."
            : reason.message,
        );
      } else {
        setError(
          "We couldn’t confirm delivery. Try sending the same request again.",
        );
      }
      await query.refetch();
    } finally {
      inFlight.current = false;
      setSending(false);
    }
  };

  const refreshRecord = (
    <div className="record-follow-up" role="status">
      <span>Refresh this record to request a follow-up.</span>{" "}
      <button className={button} onClick={onRefresh}>
        Refresh record
      </button>
    </div>
  );
  if (query.isError) {
    if (query.error instanceof ApiError && query.error.status === 409)
      return refreshRecord;
    const denied =
      query.error instanceof ApiError &&
      [401, 403, 404].includes(query.error.status);
    if (denied)
      return (
        <p role="status" className="record-follow-up__notice">
          Follow-up unavailable for this record.
        </p>
      );
    return (
      <div className="record-follow-up" role="status">
        <span>Couldn’t load the follow-up.</span>{" "}
        <button className={button} onClick={() => void query.refetch()}>
          Retry
        </button>
      </div>
    );
  }
  const requestEntry = (
    <div className="record-follow-up">
      <button
        ref={trigger}
        type="button"
        className={primary}
        onClick={() => setOpen(true)}
        disabled={open}
      >
        {state ? "Request follow-up" : "Check follow-up"}
      </button>
      {open && (
        <p className="record-follow-up__notice" role="status">
          Checking follow-up availability…
        </p>
      )}
    </div>
  );
  if (!state)
    return showRequestWhileLoading && !query.data?.follow_up
      ? requestEntry
      : null;
  if (existing) {
    return (
      <section
        className="record-follow-up record-follow-up--receipt"
        aria-label="Requested follow-up"
        aria-live="polite"
      >
        <h2>
          {existing.status === "accepted"
            ? `Accepted by ${existing.owner_label}`
            : "Awaiting acceptance"}
        </h2>
        <p>
          {existing.status === "requested" && <>{existing.owner_label} · </>}Due{" "}
          <FollowUpDate value={existing.due_date} />
        </p>
        {existing.accepted_at && (
          <p>
            Accepted{" "}
            <time dateTime={existing.accepted_at}>
              {new Intl.DateTimeFormat(undefined, {
                year: "numeric",
                month: "short",
                day: "numeric",
                hour: "numeric",
                minute: "2-digit",
                timeZone: timezone,
                timeZoneName: "short",
              }).format(new Date(existing.accepted_at))}
            </time>
          </p>
        )}
        {existing.dispatch_reconciled && <p>Reconciled from signed records</p>}
        <OriginalFollowUpInstruction
          record={existing}
          reportingTimezone={timezone}
          className="record-follow-up__instruction"
        />
        <FollowUpLink
          className="record-follow-up__link"
          id={existing.id}
          onOpen={onOpenFollowUp}
        >
          View follow-up
        </FollowUpLink>
      </section>
    );
  }
  if (!state.eligible)
    return open ? (
      <p role="status" className="record-follow-up__notice">
        Follow-up unavailable for this record.
      </p>
    ) : null;
  if (!canIssue) return refreshRecord;
  if (!state.owners.length)
    return (
      <p className="record-follow-up__notice" role="status">
        There are no available owners for this follow-up.
      </p>
    );
  if (!open) return requestEntry;
  return (
    <form
      className="record-follow-up record-follow-up--form"
      aria-label="Request follow-up"
      onSubmit={send}
      onKeyDown={(event) => {
        if (event.key === "Escape") {
          event.preventDefault();
          close();
        }
      }}
    >
      <h2>Request follow-up</h2>
      <div className="record-follow-up__fields">
        <div className="record-follow-up__field">
          <label htmlFor={ownerId}>Owner</label>
          <select
            id={ownerId}
            ref={ownerInput}
            required
            value={owner}
            onChange={(event) => {
              setOwner(event.target.value);
              setError("");
            }}
          >
            <option value="">Choose an owner</option>
            {state.owners.map((person) => (
              <option key={person.id} value={person.id}>
                {person.label}
              </option>
            ))}
          </select>
        </div>
        <label>
          Due date
          <input
            type="date"
            required
            min={localDate ?? undefined}
            value={due}
            onChange={(event) => {
              setDue(event.target.value);
              setError("");
            }}
          />
        </label>
      </div>
      <label>
        Instruction (optional)
        <textarea
          rows={2}
          value={note}
          maxLength={500}
          onChange={(event) => {
            setNote(event.target.value);
            setError("");
          }}
        />
      </label>
      <p className="record-follow-up__notice">
        The owner will receive this request in their Inbox.
      </p>
      {error && <p role="alert">{error}</p>}
      <div className="record-follow-up__actions">
        <button type="submit" className={primary} disabled={sending}>
          {sending ? "Sending…" : "Send request"}
        </button>
        <button
          type="button"
          className={button}
          onClick={close}
          disabled={sending}
        >
          Cancel
        </button>
      </div>
    </form>
  );
}

export function WorkflowFollowUpRequests({
  identity,
  workflow,
  onOpenFollowUp,
}: {
  identity: string;
  workflow: FollowUpRecord["workflow"];
  onOpenFollowUp: (id: string) => void;
}) {
  const attention = useWorkspaceAttention(identity);
  if (attention.isError)
    return (
      <p className="record-follow-up__notice">
        Couldn’t load your follow-up requests.{" "}
        <button
          className="workflow-case-reading__quiet"
          onClick={() => void attention.refetch()}
        >
          Retry
        </button>
      </p>
    );
  if (
    !attention.isSuccess ||
    (attention.isFetching && !attention.isFetchedAfterMount)
  )
    return null;
  const rows = attention.data.items.flatMap((item) => {
    const target = item.target;
    if (target.kind !== "record_follow_up" || target.workflow !== workflow)
      return [];
    return [
      <li key={target.follow_up_id}>
        <FollowUpLink
          className="workflow-request-list__row"
          id={target.follow_up_id}
          onOpen={onOpenFollowUp}
        >
          <span>
            <strong>{item.title}</strong>
            <small>{item.detail}</small>
          </span>
          <span>
            <span>
              {target.direction === "sent" ? "Sent" : "For you"} ·{" "}
              {item.state === "follow_up_accepted"
                ? "Accepted"
                : "Awaiting acceptance"}
            </span>
            <small>
              Due <FollowUpDate value={target.due_date} />
            </small>
          </span>
        </FollowUpLink>
      </li>,
    ];
  });
  if (!rows.length) return null;
  return (
    <section aria-label="Follow-up requests" className="workflow-request-list">
      <h2>Follow-up requests</h2>
      <ul>{rows.slice(0, 3)}</ul>
      {rows.length > 3 && (
        <details>
          <summary>
            {rows.length - 3} more {rows.length === 4 ? "request" : "requests"}
          </summary>
          <ul>{rows.slice(3)}</ul>
        </details>
      )}
    </section>
  );
}
