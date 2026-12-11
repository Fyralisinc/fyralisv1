import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError, request } from "../api/client";
import type { ArtifactRef } from "../api/work";
import { ArtifactDownload } from "./ArtifactDownload";
import {
  postStaffCase,
  RuleValues,
  staffCasePath,
} from "./StaffCaseActivation";
import type { Question, Reply } from "./StaffQuestions";

type Installment = {
  commitment_id: string;
  amount: string;
  due_at: string;
};

type Report = Reply & {
  question_id: string;
  recipient: string;
  due_at: string | null;
  amount: string | null;
  reason: string | null;
  installments?: Installment[];
};
type Row = {
  key: string[];
  operands: (string | null)[];
  source_rows: number[][];
  value: string | null;
  status: "met" | "unmet" | "unknown";
  reason: string | null;
};
type CommitmentProgress = {
  question_id: string;
  message_id: string;
  promised: string;
  baseline: string;
  posted: string | null;
  unit: string | null;
  due_at: string;
  status: "pending" | "partial" | "kept" | "missed" | "unknown";
  baseline_sources: ArtifactRef[];
  sources: ArtifactRef[];
};

type Commitment = CommitmentProgress & { commitment_id: string };

type StaffCase = {
  case_id: string;
  key: string[];
  status: "open" | "verified" | "unknown";
  due_at: string | null;
  value: string | null;
  sources: ArtifactRef[];
  opening: Row | null;
  settlement: Row | null;
  work_ids: string[];
  reports: Report[];
  progress?: CommitmentProgress | null;
  commitments?: Commitment[];
  measurements?: { label: string; row: Row; sources: ArtifactRef[] }[];
};

function SourceDownloads({ sources }: { sources: ArtifactRef[] }) {
  return sources.map((file) => (
    <ArtifactDownload
      key={[file.resource_id, file.artifact_id, file.sha256].join(":")}
      file={file}
    >
      {file.artifact_id}, revision {file.logical_revision}
    </ArtifactDownload>
  ));
}

function localDateValue(value: string) {
  const date = new Date(value);
  const offset = date.getTimezoneOffset() * 60_000;
  return new Date(date.getTime() - offset).toISOString().slice(0, 16);
}

function ReviewReply({
  caseId,
  path,
  question,
  reply,
  commitments,
  refresh,
}: {
  caseId: string;
  path: string;
  question: Question;
  reply: Reply;
  commitments: Commitment[];
  refresh: () => void;
}) {
  const [date, setDate] = useState("");
  const [amount, setAmount] = useState("");
  const [reason, setReason] = useState("");
  const prior = commitments
    .filter((term) => term.question_id === question.question_id)
    .map((term) => ({
      commitment_id: term.commitment_id,
      amount: term.promised,
      due_at: localDateValue(term.due_at),
    }));
  const [installments, setInstallments] = useState<Installment[]>(prior);
  const edits = installments.filter(
    (term) =>
      !prior.some(
        (saved) =>
          term.commitment_id === saved.commitment_id &&
          term.amount.trim() === saved.amount &&
          term.due_at === saved.due_at,
      ),
  );
  const ready =
    (Boolean(date) || edits.length > 0) &&
    installments.every((term) => term.amount.trim() && term.due_at);
  const submit = useMutation({
    mutationFn: async () => {
      const result = await postStaffCase<{ case: StaffCase }>(
        path + "/reply-review",
        {
          question_id: question.question_id,
          message_id: reply.message_id,
          due_at: date ? new Date(date).toISOString() : null,
          amount: installments.length ? null : amount.trim() || null,
          reason: reason.trim() || null,
          ...(edits.length && {
            installments: edits.map((term) => ({
              ...term,
              amount: term.amount.trim(),
              due_at: new Date(term.due_at).toISOString(),
            })),
          }),
        },
      );
      if (result.case?.case_id !== caseId)
        throw new ApiError(502, "invalid_case_review");
      return result;
    },
    onSuccess: refresh,
    retry: false,
  });
  const edit = (id: string, field: "amount" | "due_at", value: string) =>
    setInstallments((terms) =>
      terms.map((term) =>
        term.commitment_id === id ? { ...term, [field]: value } : term,
      ),
    );
  const add = () =>
    setInstallments((terms) => {
      let position = terms.length + 1;
      while (
        terms.some((term) => term.commitment_id === "installment-" + position)
      ) {
        position += 1;
      }
      return [
        ...terms,
        {
          commitment_id: "installment-" + position,
          amount: terms.length ? "" : amount,
          due_at: "",
        },
      ];
    });

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (ready && !submit.isPending) submit.mutate();
      }}
    >
      <label>
        Follow-up date and time
        <input
          type="datetime-local"
          value={date}
          required={!installments.length}
          disabled={submit.isPending}
          onChange={(e) => setDate(e.target.value)}
        />
      </label>
      <small>{Intl.DateTimeFormat().resolvedOptions().timeZone}</small>
      {!installments.length && !commitments.length && (
        <label>
          Reported amount (optional)
          <input
            value={amount}
            maxLength={100}
            disabled={submit.isPending}
            onChange={(e) => setAmount(e.target.value)}
          />
        </label>
      )}
      {installments.map((term, position) => (
        <fieldset key={term.commitment_id} disabled={submit.isPending}>
          <legend>Installment {position + 1}</legend>
          <label>
            Amount
            <input
              value={term.amount}
              maxLength={100}
              required
              onChange={(e) =>
                edit(term.commitment_id, "amount", e.target.value)
              }
            />
          </label>
          <label>
            Due date and time
            <input
              type="datetime-local"
              value={term.due_at}
              required
              onChange={(e) =>
                edit(term.commitment_id, "due_at", e.target.value)
              }
            />
          </label>
          {!prior.some((item) => item.commitment_id === term.commitment_id) && (
            <button
              type="button"
              onClick={() =>
                setInstallments((items) =>
                  items.filter(
                    (item) => item.commitment_id !== term.commitment_id,
                  ),
                )
              }
            >
              Remove installment
            </button>
          )}
        </fieldset>
      ))}
      {installments.length < 20 && (
        <button type="button" disabled={submit.isPending} onClick={add}>
          Add installment
        </button>
      )}
      <label>
        Reason (optional)
        <textarea
          value={reason}
          maxLength={2000}
          disabled={submit.isPending}
          onChange={(e) => setReason(e.target.value)}
        />
      </label>
      <button type="submit" disabled={!ready || submit.isPending}>
        {submit.isPending ? "Recording…" : "Record this reply"}
      </button>
      {submit.isError && (
        <p role="alert">
          {submit.error instanceof ApiError && submit.error.status === 422
            ? submit.error.message
            : "The reply review could not be confirmed. Refresh this case and check the latest reply."}
        </p>
      )}
    </form>
  );
}

function Progress({ item }: { item: CommitmentProgress }) {
  return (
    <>
      {item.status === "unknown" || item.posted === null ? (
        <>
          <p>
            Promised {item.promised}
            {item.unit && " " + item.unit}
          </p>
          <p>Unknown. The source records do not confirm the amount posted.</p>
        </>
      ) : (
        <>
          <p>
            {item.posted} of {item.promised}
            {item.unit && " " + item.unit} posted
          </p>
          <p>Promise status · {item.status}</p>
        </>
      )}
      <details>
        <summary>Commitment sources</summary>
        <p>
          Starting amount {item.baseline} {item.unit}
        </p>
        <SourceDownloads sources={item.baseline_sources} />
        <p>Latest records</p>
        <SourceDownloads sources={item.sources} />
      </details>
    </>
  );
}

function CaseDetail({
  entry,
  path,
  identity,
  refresh,
  replyOnly = false,
}: {
  entry: StaffCase;
  path: string;
  identity: string;
  refresh: () => void;
  replyOnly?: boolean;
}) {
  const questions = useQuery({
    queryKey: ["staff-case-questions", identity, path],
    queryFn: async ({ signal }) => {
      const result = await request<{
        questions: (Question & { replies: Reply[] })[];
      }>(path + "/questions", { signal, cache: "no-store" });
      if (
        !Array.isArray(result.questions) ||
        result.questions.some((question) => question.case_id !== entry.case_id)
      ) {
        throw new ApiError(502, "invalid_case_questions");
      }
      return result;
    },
    retry: false,
    refetchInterval: 30_000,
  });
  return (
    <section aria-label="Case detail">
      {!replyOnly && entry.due_at && (
        <p>
          Next follow-up{" "}
          <time dateTime={entry.due_at}>
            {new Date(entry.due_at).toLocaleString()}
          </time>
        </p>
      )}
      {!replyOnly && entry.value !== null && <p>Source value {entry.value}</p>}
      {!replyOnly &&
        (entry.opening || entry.settlement || entry.sources.length > 0) && (
          <details>
            <summary>Source checks</summary>
            <h4>Opening</h4>
            <RuleValues value={entry.opening} />
            <h4>Settlement</h4>
            <RuleValues value={entry.settlement} />
            <SourceDownloads sources={entry.sources} />
          </details>
        )}
      {!replyOnly && Boolean(entry.measurements?.length) && (
        <section aria-label="Case measurements">
          <h4>Case measurements</h4>
          <dl>
            {entry.measurements?.map(({ label, row, sources }) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>
                  {row.value ?? "Unknown"}
                  <details>
                    <summary>Calculation and sources</summary>
                    <RuleValues value={row} />
                    <SourceDownloads sources={sources} />
                  </details>
                </dd>
              </div>
            ))}
          </dl>
        </section>
      )}
      {!replyOnly && (entry.progress || Boolean(entry.commitments?.length)) && (
        <section aria-label="Commitment progress">
          <h4>Commitment progress</h4>
          {entry.progress && <Progress item={entry.progress} />}
          {entry.commitments?.map((item, position) => (
            <article key={item.question_id + ":" + item.commitment_id}>
              <h5>Installment {position + 1}</h5>
              <p>
                Due{" "}
                <time dateTime={item.due_at}>
                  {new Date(item.due_at).toLocaleString()}
                </time>
              </p>
              <Progress item={item} />
            </article>
          ))}
        </section>
      )}
      {!replyOnly && entry.reports.length > 0 && (
        <>
          <h4>Reviewed replies</h4>
          <ul>
            {entry.reports.map((report) => (
              <li key={report.question_id + ":" + report.message_id}>
                {report.recipient} · {report.text}
                {report.amount && <> · Reported amount {report.amount}</>}
                {report.reason && <> · {report.reason}</>}
                {report.due_at && (
                  <> · Follow-up {new Date(report.due_at).toLocaleString()}</>
                )}
                {Boolean(report.installments?.length) && (
                  <ul>
                    {report.installments?.map((term) => (
                      <li key={term.commitment_id}>
                        Reported {term.amount} due{" "}
                        {new Date(term.due_at).toLocaleString()}
                      </li>
                    ))}
                  </ul>
                )}
              </li>
            ))}
          </ul>
        </>
      )}
      <button
        type="button"
        disabled={questions.isFetching}
        onClick={() => {
          refresh();
          void questions.refetch();
        }}
      >
        Refresh case and replies
      </button>
      {questions.isError && (
        <p role="alert">The questions for this case could not be loaded.</p>
      )}
      {questions.isPending && <p role="status">Loading case questions…</p>}
      {questions.isSuccess && !questions.data.questions.length && (
        <p>No questions have been sent for this case.</p>
      )}
      {questions.isSuccess &&
        questions.data.questions.map((question) => {
          const reply = question.replies.at(-1);
          const alreadyReviewed =
            reply &&
            entry.reports.some(
              (report) =>
                report.question_id === question.question_id &&
                report.message_id === reply.message_id,
            );
          return (
            <section key={question.question_id} aria-label={question.question}>
              <h4>{question.question}</h4>
              <p>Sent to {question.recipient}</p>
              {question.closed && <p>This assignment has ended.</p>}
              {question.replies.length > 0 && (
                <ol>
                  {question.replies.map((item) => (
                    <li key={item.message_id}>{item.text}</li>
                  ))}
                </ol>
              )}
              {!question.closed && question.replies.length === 0 && (
                <p>Waiting for a reply.</p>
              )}
              {reply && !alreadyReviewed && entry.status === "open" && (
                <ReviewReply
                  key={reply.message_id}
                  caseId={entry.case_id}
                  question={question}
                  reply={reply}
                  commitments={entry.commitments ?? []}
                  path={path}
                  refresh={refresh}
                />
              )}
            </section>
          );
        })}
    </section>
  );
}

export function StaffCaseReview({
  identity,
  subscriptionId,
  caseId,
  onReviewed,
}: {
  identity: string;
  subscriptionId: string;
  caseId: string;
  onReviewed: () => void;
}) {
  const client = useQueryClient();
  const path = staffCasePath + "/" + encodeURIComponent(subscriptionId);
  const key = ["staff-case-review", identity, subscriptionId, caseId];
  const exact = useQuery({
    queryKey: key,
    queryFn: async ({ signal }) => {
      const result = await request<{ cases: StaffCase[] }>(path, {
        signal,
        cache: "no-store",
      });
      const entry = result.cases?.find((item) => item.case_id === caseId);
      if (!entry) throw new ApiError(404, "case_subscription_unavailable");
      return entry;
    },
    retry: false,
  });
  if (exact.isPending) return <p role="status">Loading staff replies…</p>;
  if (exact.isError)
    return <p role="alert">This case review is unavailable.</p>;
  return (
    <CaseDetail
      entry={exact.data}
      path={path + "/" + encodeURIComponent(caseId)}
      identity={identity}
      replyOnly
      refresh={() => {
        void client.invalidateQueries({ queryKey: key });
        onReviewed();
      }}
    />
  );
}

function SubscriptionCases({ id, identity }: { id: string; identity: string }) {
  const path = staffCasePath + "/" + encodeURIComponent(id);
  const client = useQueryClient();
  const key = ["staff-cases", identity, id];
  const cases = useQuery({
    queryKey: key,
    queryFn: ({ signal }) => request<{ cases: StaffCase[] }>(path, { signal }),
    retry: false,
    refetchInterval: 30_000,
  });
  const [selected, select] = useState<string>();
  const refresh = () => void client.invalidateQueries({ queryKey: key });
  return (
    <section aria-label="Cases for these rules">
      <button type="button" disabled={cases.isFetching} onClick={refresh}>
        Refresh cases
      </button>
      {cases.isPending && <p role="status">Loading cases…</p>}
      {cases.isError && <p role="alert">These cases could not be loaded.</p>}
      {cases.isSuccess && !cases.data.cases.length && (
        <p>No matching cases yet.</p>
      )}
      {cases.isSuccess && (
        <ul>
          {cases.data.cases.map((entry) => (
            <li key={entry.case_id}>
              <button
                type="button"
                aria-expanded={selected === entry.case_id}
                onClick={() =>
                  select(selected === entry.case_id ? undefined : entry.case_id)
                }
              >
                {entry.key.join(" · ")}
              </button>{" "}
              <span>{entry.status}</span>
              {selected === entry.case_id && (
                <CaseDetail
                  key={entry.case_id}
                  entry={entry}
                  identity={identity}
                  path={path + "/" + encodeURIComponent(entry.case_id)}
                  refresh={refresh}
                />
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export function StaffCases({ identity }: { identity: string }) {
  const subs = useQuery({
    queryKey: ["staff-case-subscriptions", identity],
    queryFn: ({ signal }) =>
      request<{ subscription_ids: string[] }>(staffCasePath, { signal }),
    retry: false,
  });
  const [selected, select] = useState<string>();
  return (
    <section className="invoice-detail" aria-label="Case follow-ups">
      <header className="invoice-detail-heading">
        <h2>Case follow-ups</h2>
        <button
          type="button"
          disabled={subs.isFetching}
          onClick={() => void subs.refetch()}
        >
          Refresh follow-up rules
        </button>
      </header>
      {subs.isPending && <p role="status">Loading follow-up rules…</p>}
      {subs.isError && (
        <p role="alert">Your follow-up rules could not be loaded.</p>
      )}
      {subs.isSuccess && !subs.data.subscription_ids.length && (
        <p>No follow-up rules have been activated.</p>
      )}
      {subs.isSuccess && (
        <ul>
          {subs.data.subscription_ids.map((id) => (
            <li key={id}>
              <button
                type="button"
                aria-expanded={selected === id}
                onClick={() => select(selected === id ? undefined : id)}
              >
                {id}
              </button>
              {selected === id && (
                <SubscriptionCases id={id} identity={identity} />
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
