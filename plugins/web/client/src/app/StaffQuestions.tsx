import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError, request } from "../api/client";

export type Question = {
  question_id: string;
  case_id: string;
  owner_id: string;
  recipient: string;
  question: string;
  sent_at: string;
  closed?: boolean;
};
export type Reply = { message_id: string; text: string; received_at: string };
export type StaffQuestionChannel = "simulated_whatsapp" | "web";

function inboxPath(channel: StaffQuestionChannel) {
  return channel === "web"
    ? "/work/web-staff-questions"
    : "/work/staff-questions";
}

export function StaffQuestionThread({
  identity,
  id,
  channel = "simulated_whatsapp",
  reportingTimezone,
}: {
  identity: string;
  id: string;
  channel?: StaffQuestionChannel;
  reportingTimezone?: string;
}) {
  const path = inboxPath(channel) + "/" + encodeURIComponent(id);
  const client = useQueryClient();
  const thread = useQuery({
    queryKey: ["staff-question-thread", identity, channel, id],
    queryFn: ({ signal }) =>
      request<{ question: Question & { replies: Reply[] } }>(path, { signal }),
    retry: false,
  });
  const [text, setText] = useState("");
  const pending = useRef<{ message_id: string; text: string } | null>(null);
  const send = useMutation({
    mutationFn: (body: { message_id: string; text: string }) =>
      request<{ reply: Reply }>(path, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      }),
    onSuccess: () => {
      pending.current = null;
      setText("");
      void thread.refetch();
      void client.invalidateQueries({ queryKey: ["workspace-attention"] });
    },
    onError: (error) => {
      if (error instanceof ApiError && error.code === "staff_question_closed") {
        void thread.refetch();
        void client.invalidateQueries({ queryKey: ["workspace-attention"] });
        void client.invalidateQueries({
          queryKey: ["staff-question-inbox", identity, channel],
        });
      }
    },
    retry: false,
  });
  if (thread.isError) {
    return (
      <p role="alert">
        This question could not be loaded.{" "}
        <button type="button" onClick={() => void thread.refetch()}>
          Retry
        </button>
      </p>
    );
  }
  if (!thread.data) return <p role="status">Loading question…</p>;
  const question = thread.data.question;
  const closed =
    question.closed ||
    (send.error instanceof ApiError &&
      send.error.code === "staff_question_closed");
  const replyTime =
    reportingTimezone &&
    new Intl.DateTimeFormat(undefined, {
      year: "numeric",
      month: "short",
      day: "numeric",
      hour: "numeric",
      minute: "2-digit",
      timeZone: reportingTimezone,
      timeZoneName: "short",
    });
  return (
    <section aria-label="Question and replies">
      <h3>{question.question}</h3>
      <p>
        Case {question.case_id} · From {question.owner_id}
      </p>
      {question.replies.length > 0 && (
        <ol aria-label="Your replies">
          {question.replies.map((reply) => (
            <li key={reply.message_id}>
              <time dateTime={reply.received_at}>
                {replyTime
                  ? replyTime.format(new Date(reply.received_at))
                  : new Date(reply.received_at).toLocaleString()}
              </time>
              <p>{reply.text}</p>
            </li>
          ))}
        </ol>
      )}
      {closed ? (
        <p>This assignment has ended.</p>
      ) : (
        <form
          onSubmit={(event) => {
            event.preventDefault();
            const message = text.trim();
            if (!message || send.isPending) return;
            if (pending.current?.text !== message)
              pending.current = {
                message_id: crypto.randomUUID(),
                text: message,
              };
            send.mutate(pending.current);
          }}
        >
          <label>
            Your reply
            <textarea
              value={text}
              required
              maxLength={2000}
              disabled={send.isPending}
              onChange={(event) => {
                setText(event.target.value);
                send.reset();
              }}
            />
          </label>
          <button type="submit" disabled={!text.trim() || send.isPending}>
            {send.isPending ? "Sending…" : "Send reply"}
          </button>
        </form>
      )}
      {send.isError && !closed && (
        <p role="alert">
          Your reply could not be confirmed. Retry to check the same message.
        </p>
      )}
      {send.isSuccess && <p role="status">Reply received.</p>}
    </section>
  );
}

export function StaffQuestions({
  identity,
  channel = "simulated_whatsapp",
  reportingTimezone,
}: {
  identity: string;
  channel?: StaffQuestionChannel;
  reportingTimezone?: string;
}) {
  const [selected, select] = useState<string>();
  const inbox = useQuery({
    queryKey: ["staff-question-inbox", identity, channel],
    queryFn: ({ signal }) =>
      request<{ questions: Question[] }>(inboxPath(channel), { signal }),
    retry: false,
    refetchInterval: 30_000,
  });
  const questions = inbox.isError ? [] : (inbox.data?.questions ?? []);
  return (
    <section className="invoice-detail" aria-labelledby="staff-inbox-title">
      <header className="invoice-detail-heading">
        <h2 id="staff-inbox-title">
          {channel === "web" ? "Staff questions" : "Simulated WhatsApp inbox"}
        </h2>
        <button
          type="button"
          onClick={() => void inbox.refetch()}
          disabled={inbox.isFetching}
        >
          Refresh questions
        </button>
      </header>
      {inbox.isPending && <p role="status">Loading staff questions…</p>}
      {inbox.isError && <p role="alert">Your questions could not be loaded.</p>}
      {inbox.isSuccess && !questions.length && (
        <p>No questions have arrived.</p>
      )}
      {questions.length > 0 && (
        <ul aria-label="Questions sent to you">
          {questions.map((item) => (
            <li key={item.question_id}>
              <button
                type="button"
                aria-pressed={selected === item.question_id}
                onClick={() => select(item.question_id)}
              >
                {item.question}
              </button>
              <small>Case {item.case_id}</small>
            </li>
          ))}
        </ul>
      )}
      {selected && questions.some((item) => item.question_id === selected) && (
        <StaffQuestionThread
          key={selected}
          identity={identity}
          id={selected}
          channel={channel}
          reportingTimezone={reportingTimezone}
        />
      )}
    </section>
  );
}
