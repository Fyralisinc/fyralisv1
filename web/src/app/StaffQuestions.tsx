import { useRef, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { request } from "../api/client";

export type Question = {
  question_id: string;
  case_id: string;
  owner_id: string;
  recipient: string;
  question: string;
  sent_at: string;
};
export type Reply = { message_id: string; text: string; received_at: string };
const inboxPath = "/work/staff-questions";

function QuestionThread({ identity, id }: { identity: string; id: string }) {
  const path = inboxPath + "/" + encodeURIComponent(id);
  const thread = useQuery({
    queryKey: ["simulated-staff-thread", identity, id],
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
                {new Date(reply.received_at).toLocaleString()}
              </time>
              <p>{reply.text}</p>
            </li>
          ))}
        </ol>
      )}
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
      {send.isError && (
        <p role="alert">
          Your reply could not be confirmed. Retry to check the same message.
        </p>
      )}
      {send.isSuccess && <p role="status">Reply received.</p>}
    </section>
  );
}

export function StaffQuestions({ identity }: { identity: string }) {
  const [selected, select] = useState<string>();
  const inbox = useQuery({
    queryKey: ["simulated-staff-inbox", identity],
    queryFn: ({ signal }) =>
      request<{ questions: Question[] }>(inboxPath, { signal }),
    retry: false,
    refetchInterval: 30_000,
  });
  const questions = inbox.isError ? [] : (inbox.data?.questions ?? []);
  return (
    <section className="invoice-detail" aria-labelledby="staff-inbox-title">
      <header className="invoice-detail-heading">
        <h2 id="staff-inbox-title">Simulated WhatsApp inbox</h2>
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
        <QuestionThread key={selected} identity={identity} id={selected} />
      )}
    </section>
  );
}
