import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError, request } from "../api/client";

type Person = { principal_id: string; name: string };
type Meeting = {
  event_id: string;
  kind: "text" | "audio";
  received_at: string;
  excerpt: string;
};
type Suggestion = {
  owner: string | null;
  action: string;
  due_date: string | null;
  proof: string | null;
};
type Draft = {
  draft_id: string;
  event_id: string;
  items: Suggestion[];
  confirmed: boolean;
};
type Edited = {
  principal_id: string;
  action: string;
  due_date: string;
  proof: string;
};
type Commitment = {
  task_id: string;
  assignee_id: string;
  assignee: string;
  action: string;
  due_date: string;
  proof: string;
  status: "open" | "reported" | "verified";
  reminder: "upcoming" | "due" | "overdue" | null;
  evidence: string | null;
};

const askPath = "/ask/commitments";
const workPath = "/work/commitments";

function post<T>(path: string, body: unknown) {
  return request<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

function operationError(error: unknown, fallback: string) {
  return error instanceof ApiError && error.status === 409
    ? "This item changed. Open it again to see the latest version."
    : fallback;
}

function TrackedCommitment({
  task,
  canReview,
  me,
  reload,
}: {
  task: Commitment;
  canReview: boolean;
  me: string;
  reload: () => void;
}) {
  const [evidence, setEvidence] = useState("");
  const change = useMutation({
    mutationFn: (operation: "report" | "verify") =>
      post<Commitment>(
        `${workPath}/${task.task_id}/${operation}`,
        operation === "verify" ? { evidence } : {},
      ),
    onSuccess: reload,
  });
  const own = task.assignee_id === me;
  const status =
    task.status === "verified"
      ? "Verified"
      : task.status === "reported"
        ? "Reported done · proof pending"
        : task.reminder === "due"
          ? "Due today"
          : task.reminder === "overdue"
            ? "Overdue"
            : "Open";
  return (
    <li>
      <strong>{task.action}</strong>
      <p>
        {task.assignee} · Due{" "}
        <time dateTime={task.due_date}>{task.due_date}</time> · {status}
      </p>
      {task.status === "reported" && task.reminder === "overdue" && (
        <p>Overdue for verification</p>
      )}
      <p>Proof needed: {task.proof}</p>
      {task.evidence && <p>Evidence reviewed: {task.evidence}</p>}
      {own && task.status === "open" && (
        <button
          type="button"
          onClick={() => change.mutate("report")}
          disabled={change.isPending}
        >
          Report done
        </button>
      )}
      {canReview && !own && task.status !== "verified" && (
        <details>
          <summary>Verify completion</summary>
          <form
            onSubmit={(event) => {
              event.preventDefault();
              change.mutate("verify");
            }}
          >
            <label>
              Evidence you checked
              <input
                required
                minLength={12}
                maxLength={1000}
                value={evidence}
                onChange={(event) => setEvidence(event.target.value)}
              />
            </label>
            <button type="submit" disabled={change.isPending}>
              Confirm proof
            </button>
          </form>
        </details>
      )}
      {change.isError && (
        <p role="alert">
          {operationError(change.error, "The update could not be saved.")}
        </p>
      )}
    </li>
  );
}

export function CommitmentQueue({
  identity,
  lead,
}: {
  identity: string;
  lead: boolean;
}) {
  const client = useQueryClient();
  const tasksKey = ["meeting-commitments", identity];
  const meetingsKey = ["commitment-meetings", identity];
  const tasks = useQuery({
    queryKey: tasksKey,
    queryFn: ({ signal }) =>
      request<{
        tasks: Commitment[];
        principal_id: string;
        can_review: boolean;
      }>(workPath, { signal }),
    retry: false,
    refetchInterval: 60_000,
  });
  const meetings = useQuery({
    queryKey: meetingsKey,
    queryFn: ({ signal }) =>
      request<{ sources: Meeting[]; people: Person[] }>(askPath, { signal }),
    enabled: lead,
    retry: false,
  });
  const [selected, setSelected] = useState("");
  const [draft, setDraft] = useState<Draft>();
  const [items, setItems] = useState<Edited[]>([]);
  const activeSource = useQuery({
    queryKey: [...meetingsKey, selected],
    queryFn: ({ signal }) =>
      request<{ text: string }>(`${askPath}/${selected}`, { signal }),
    enabled: lead && selected !== "",
    retry: false,
  });
  const people = meetings.data?.people ?? [];
  const read = useMutation({
    mutationFn: (eventId: string) =>
      post<Draft>(askPath, { event_id: eventId }),
    onSuccess: (answer) => {
      setDraft(answer);
      setItems(
        answer.items.map((item) => {
          const matches = people.filter(
            (person) => person.name.toLowerCase() === item.owner?.toLowerCase(),
          );
          return {
            principal_id: matches.length === 1 ? matches[0].principal_id : "",
            action: item.action,
            due_date: item.due_date ?? "",
            proof: item.proof ?? "",
          };
        }),
      );
    },
  });
  const reload = () => {
    void client.invalidateQueries({ queryKey: tasksKey });
  };
  const confirm = useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: Edited[] }) =>
      post(`${workPath}/${id}/confirm`, { items: payload }),
    onSuccess: () => {
      setDraft((current) => current && { ...current, confirmed: true });
      reload();
    },
  });
  const update = (index: number, change: Partial<Edited>) => {
    setItems((current) =>
      current.map((item, position) =>
        position === index ? { ...item, ...change } : item,
      ),
    );
  };
  const confirmDraft = (event: FormEvent) => {
    event.preventDefault();
    if (draft && items.length > 0)
      confirm.mutate({ id: draft.draft_id, payload: items });
  };
  const busy = read.isPending || confirm.isPending;
  return (
    <section className="invoice-detail" aria-labelledby="commitments-heading">
      <header className="invoice-detail-heading">
        <h2 id="commitments-heading">Meeting commitments</h2>
      </header>
      {lead && (
        <section aria-labelledby="commitment-draft-heading">
          <h3 id="commitment-draft-heading">Draft from a forwarded note</h3>
          {meetings.isPending && <p role="status">Loading meeting notes…</p>}
          {meetings.isError && (
            <p role="alert">Meeting notes could not be loaded.</p>
          )}
          {meetings.data?.sources.length === 0 && (
            <p>
              Forward a meeting note or voice message to the company intake
              number.
            </p>
          )}
          {Boolean(meetings.data?.sources.length) && (
            <>
              <label>
                Meeting note
                <select
                  value={selected}
                  disabled={busy}
                  onChange={(event) => {
                    setSelected(event.target.value);
                    setDraft(undefined);
                    setItems([]);
                    read.reset();
                    confirm.reset();
                  }}
                >
                  <option value="">Choose a note</option>
                  {meetings.data?.sources.map((source) => (
                    <option value={source.event_id} key={source.event_id}>
                      {source.kind === "audio" ? "Voice" : "Text"} ·{" "}
                      {new Date(source.received_at).toLocaleDateString()}
                      {" · "}
                      {source.excerpt.slice(0, 100)}
                    </option>
                  ))}
                </select>
              </label>
              <button
                type="button"
                disabled={!selected || busy}
                onClick={() => read.mutate(selected)}
              >
                {read.isPending ? "Drafting…" : "Draft in Ask"}
              </button>
            </>
          )}
          {activeSource.data && (
            <details>
              <summary>Read meeting source</summary>
              <p>{activeSource.data.text}</p>
            </details>
          )}
          {read.isError && (
            <p role="alert">
              {operationError(
                read.error,
                "Ask could not draft this note. Open it again to retry.",
              )}
            </p>
          )}
          {draft?.confirmed && <p role="status">Commitments are in Work.</p>}
          {draft && !draft.confirmed && items.length === 0 && (
            <p>No commitments selected.</p>
          )}
          {draft && !draft.confirmed && (
            <form onSubmit={confirmDraft}>
              {items.map((item, index) => (
                <fieldset key={index} disabled={busy}>
                  <legend>Commitment {index + 1}</legend>
                  <label>
                    Who promised?
                    <select
                      required
                      value={item.principal_id}
                      onChange={(event) =>
                        update(index, { principal_id: event.target.value })
                      }
                    >
                      <option value="">Choose an owner</option>
                      {people.map((person) => (
                        <option
                          key={person.principal_id}
                          value={person.principal_id}
                        >
                          {person.name}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    What will they do?
                    <input
                      required
                      maxLength={500}
                      value={item.action}
                      onChange={(event) =>
                        update(index, { action: event.target.value })
                      }
                    />
                  </label>
                  <label>
                    Due date
                    <input
                      type="date"
                      required
                      value={item.due_date}
                      onChange={(event) =>
                        update(index, { due_date: event.target.value })
                      }
                    />
                  </label>
                  <label>
                    What proves it’s done?
                    <input
                      required
                      maxLength={500}
                      value={item.proof}
                      onChange={(event) =>
                        update(index, { proof: event.target.value })
                      }
                    />
                  </label>
                  <button
                    type="button"
                    onClick={() =>
                      setItems((current) =>
                        current.filter((_, position) => position !== index),
                      )
                    }
                  >
                    Remove
                  </button>
                </fieldset>
              ))}
              <button
                type="button"
                disabled={busy || items.length >= 20}
                onClick={() =>
                  setItems((current) => [
                    ...current,
                    { principal_id: "", action: "", due_date: "", proof: "" },
                  ])
                }
              >
                Add commitment
              </button>
              <button type="submit" disabled={busy || items.length === 0}>
                Confirm commitments
              </button>
              {confirm.isError && (
                <p role="alert">
                  {operationError(
                    confirm.error,
                    "Check each owner, date and proof before confirming.",
                  )}
                </p>
              )}
            </form>
          )}
        </section>
      )}
      {tasks.isPending && <p role="status">Loading commitments…</p>}
      {tasks.isError && <p role="alert">Commitments could not be loaded.</p>}
      {tasks.data?.tasks.length === 0 && <p>No tracked commitments.</p>}
      {tasks.data && tasks.data.tasks.length > 0 && (
        <ul className="invoice-media-list">
          {tasks.data.tasks.map((task) => (
            <TrackedCommitment
              key={task.task_id}
              task={task}
              me={tasks.data.principal_id}
              canReview={tasks.data.can_review}
              reload={reload}
            />
          ))}
        </ul>
      )}
    </section>
  );
}
