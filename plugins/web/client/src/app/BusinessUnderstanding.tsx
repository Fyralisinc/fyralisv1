import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { z } from "zod";
import { ApiError, request } from "../api/client";
import { contextOptions } from "../api/humanReports";

const understanding = z.object({
  subject_name: z.string(),
  inquiries: z.array(
    z.object({
      investigation_id: z.string(),
      status: z.enum(["open", "resolved", "rejected", "expired", "superseded"]),
      question: z.string().nullable(),
      working_state: z.string().nullable(),
      next_needed: z.string().nullable(),
    }),
  ),
  inquiry_sources: z
    .record(
      z.string(),
      z.array(
        z.object({
          evidence_id: z.string(),
          author: z.string().nullable(),
          reported_at: z.string(),
        }),
      ),
    )
    .default({}),
});

function denied(error: unknown) {
  return (
    error instanceof ApiError && (error.status === 403 || error.status === 404)
  );
}

function rememberSelection(owner: string, subject?: string) {
  const url = new URL(window.location.href);
  url.searchParams.set("understandingOwner", owner);
  if (subject) url.searchParams.set("understandingSubject", subject);
  else url.searchParams.delete("understandingSubject");
  window.history.replaceState(window.history.state, "", url);
}

export function BusinessUnderstanding({
  identity,
  onOpenEvidence,
}: {
  identity: string;
  onOpenEvidence: (id: string, author: string | null) => void;
}) {
  const params = new URLSearchParams(window.location.search);
  const [selectedOwner, setOwner] = useState(
    params.get("understandingOwner") ?? "",
  );
  const [subject, setSubject] = useState(
    params.get("understandingSubject") ?? "",
  );
  const [draft, setDraft] = useState("");
  const [search, setSearch] = useState("");
  const context = useQuery({
    queryKey: ["understanding-options", identity, search],
    queryFn: async ({ signal }) =>
      contextOptions.parse(
        await request(
          `/understanding/context?${new URLSearchParams({ q: search })}`,
          { signal, cache: "no-store" },
        ),
      ),
    retry: false,
    gcTime: 0,
  });
  const owners = context.data?.owners ?? [];
  const owner =
    selectedOwner || (owners.length === 1 ? owners[0].object_id : "");
  const ownerAvailable = owners.some((item) => item.object_id === owner);
  const reading = useQuery({
    queryKey: ["understanding", identity, owner, subject],
    queryFn: async ({ signal }) =>
      understanding.parse(
        await request(
          `/understanding?${new URLSearchParams({ owner_object_id: owner, subject_object_id: subject })}`,
          { signal, cache: "no-store" },
        ),
      ),
    enabled: Boolean(ownerAvailable && subject),
    retry: false,
    gcTime: 0,
  });
  const view = reading.isFetching || reading.isError ? undefined : reading.data;

  return (
    <main
      className="shaurya-page shaurya-route-page"
      aria-label="Business understanding"
      tabIndex={-1}
    >
      <section className="workflow-workspace__section">
        <h1>Business understanding</h1>
        <form
          role="search"
          onSubmit={(event) => {
            event.preventDefault();
            const next = draft.trim();
            if (next === search) void context.refetch();
            else setSearch(next);
          }}
        >
          {owners.length > 1 && (
            <label>
              Company
              <select
                value={owner}
                onChange={(event) => {
                  setOwner(event.currentTarget.value);
                  setSubject("");
                  rememberSelection(event.currentTarget.value);
                }}
              >
                <option value="">Choose a company</option>
                {owners.map((item) => (
                  <option key={item.object_id} value={item.object_id}>
                    {item.name}
                  </option>
                ))}
              </select>
            </label>
          )}
          <label>
            Find a subject
            <input
              type="search"
              value={draft}
              maxLength={200}
              onChange={(event) => setDraft(event.currentTarget.value)}
            />
          </label>
          <button
            type="submit"
            className="workflow-workspace__button"
            disabled={!draft.trim() || context.isFetching}
          >
            Search
          </button>
        </form>
        {context.isFetching && <p role="status">Searching subjects…</p>}
        {context.isError && (
          <p role="alert">
            Subjects could not be loaded. Search again to retry.
          </p>
        )}
        {context.isSuccess &&
          (!owners.length || (selectedOwner && !ownerAvailable)) && (
            <p>Business understanding is unavailable for this account.</p>
          )}
        {context.isSuccess && search && !context.data.subjects.length && (
          <p>No subjects match your search.</p>
        )}
        {context.isSuccess && context.data.subjects.length > 0 && (
          <ul className="workflow-workspace__list">
            {context.data.subjects.map((item) => (
              <li key={item.object_id}>
                <button
                  type="button"
                  className="workflow-workspace__button"
                  disabled={!ownerAvailable}
                  onClick={() => {
                    setSubject(item.object_id);
                    rememberSelection(owner, item.object_id);
                  }}
                >
                  {item.name}
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>
      {reading.isFetching && (
        <p role="status">Opening current understanding…</p>
      )}
      {reading.isError && (
        <p role="alert">
          {denied(reading.error)
            ? "This subject is unavailable under your current access."
            : "Understanding could not be loaded."}{" "}
          <button type="button" onClick={() => void reading.refetch()}>
            Refresh understanding
          </button>
        </p>
      )}
      {view && (
        <section
          className="workflow-workspace__section"
          aria-label="Current inquiries"
        >
          <h2>{view.subject_name}</h2>
          <button
            type="button"
            className="workflow-workspace__button"
            onClick={() => void reading.refetch()}
          >
            Refresh understanding
          </button>
          {!view.inquiries.length && (
            <p>No current inquiries are available for this subject.</p>
          )}
          {view.inquiries.map((inquiry) => (
            <article key={inquiry.investigation_id}>
              {inquiry.question && <h3>{inquiry.question}</h3>}
              <p>
                {inquiry.status.charAt(0).toUpperCase() +
                  inquiry.status.slice(1)}
              </p>
              {inquiry.working_state && <p>{inquiry.working_state}</p>}
              {inquiry.next_needed && (
                <p>
                  <strong>Still to verify</strong> {inquiry.next_needed}
                </p>
              )}
              {view.inquiry_sources[inquiry.investigation_id]?.map((source) => (
                <p key={source.evidence_id}>
                  <button
                    type="button"
                    className="workflow-workspace__button"
                    onClick={() =>
                      onOpenEvidence(source.evidence_id, source.author)
                    }
                  >
                    {source.author
                      ? `Open reply from ${source.author}`
                      : "Open employee reply"}
                  </button>{" "}
                  <time dateTime={source.reported_at}>
                    {new Date(source.reported_at).toLocaleString()}
                  </time>
                </p>
              ))}
            </article>
          ))}
        </section>
      )}
    </main>
  );
}
