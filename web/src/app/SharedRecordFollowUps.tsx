import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { ApiError } from "../api/client";
import {
  readSharedRecordFollowUp,
  readSharedRecordFollowUpSource,
  type SharedFollowUp,
  type SharedFollowUpSource,
} from "../api/recordFollowUps";
import { FollowUpDate } from "./RecordFollowUpDetail";

type SourceKind = "source" | "bank-source";

function SharedOriginal({
  identity,
  id,
  kind,
  source,
}: {
  identity: string;
  id: string;
  kind: SourceKind;
  source: SharedFollowUpSource;
}) {
  const original = useQuery({
    queryKey: ["shared-record-follow-up-source", identity, id, kind, source],
    queryFn: ({ signal }) =>
      readSharedRecordFollowUpSource(id, kind, source, signal),
    refetchOnMount: "always",
    refetchInterval: 15_000,
    retry: false,
  });
  if (original.isError)
    return (
      <p role="alert">
        The original is unavailable. Ask Finance to re-share the current
        original. You’ll need access to its source.
      </p>
    );
  if (!original.isFetchedAfterMount || !original.data)
    return <p role="status">Loading the original…</p>;
  return (
    <div className="shaurya-shared-original">
      <p>
        {source.artifact_id} · Accepted revision {source.logical_revision}
      </p>
      <p>{original.data}</p>
    </div>
  );
}

function SharedFollowUpSources({
  identity,
  id,
  onAccessLost,
}: {
  identity: string;
  id: string;
  onAccessLost: () => void;
}) {
  const [openSource, setOpenSource] = useState<SourceKind>();
  const detail = useQuery({
    queryKey: ["shared-record-follow-up", identity, id],
    queryFn: async ({ signal }) => {
      try {
        return await readSharedRecordFollowUp(id, signal);
      } catch (error) {
        if (error instanceof ApiError && [401, 403, 404].includes(error.status))
          onAccessLost();
        throw error;
      }
    },
    refetchOnMount: "always",
    refetchInterval: 15_000,
    retry: false,
  });
  if (detail.isError)
    return <p role="alert">This shared follow-up is unavailable.</p>;
  if (!detail.isFetchedAfterMount || !detail.data)
    return <p role="status">Checking original records…</p>;
  const { source, bank_source: bankSource } = detail.data;
  if (!source && !bankSource)
    return (
      <p>
        Originals require current access to the source. If the records changed,
        ask Finance to re-share the current originals.
      </p>
    );
  const sourceOptions = [
    { kind: "source" as const, data: source, label: "Open original" },
    {
      kind: "bank-source" as const,
      data: bankSource,
      label: "Open matched bank evidence",
    },
  ];
  return sourceOptions.map(
    ({ kind, data, label }) =>
      data && (
        <div key={kind}>
          <button
            type="button"
            aria-expanded={openSource === kind}
            onClick={() =>
              setOpenSource(openSource === kind ? undefined : kind)
            }
          >
            {label}
          </button>
          {openSource === kind && (
            <SharedOriginal
              identity={identity}
              id={id}
              kind={kind}
              source={data}
            />
          )}
        </div>
      ),
  );
}

export function SharedRecordFollowUps({
  identity,
  items,
  reportingTimezone,
  onAccessLost,
}: {
  identity: string;
  items: SharedFollowUp[];
  reportingTimezone?: string;
  onAccessLost: () => void;
}) {
  const [opened, setOpened] = useState<string>();
  const stamp = new Intl.DateTimeFormat(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
    timeZone: reportingTimezone,
    timeZoneName: "short",
  });
  return (
    <section
      className="shaurya-shared-follow-ups"
      aria-label="Follow-ups shared with you"
    >
      <h2>Follow-ups shared with you</h2>
      {items.map((record) => {
        const active = opened === record.id;
        const time = record.accepted_at ?? record.requested_at;
        return (
          <article key={record.id} className="shaurya-follow-up-detail">
            <h3>{record.record_label}</h3>
            <dl>
              <div>
                <dt>Owner</dt>
                <dd>{record.owner_label}</dd>
              </div>
              <div>
                <dt>Due date</dt>
                <dd>
                  <FollowUpDate value={record.due_date} />
                </dd>
              </div>
              <div>
                <dt>Status</dt>
                <dd>
                  <strong>
                    {record.status === "accepted"
                      ? "Accepted"
                      : "Awaiting acceptance"}
                  </strong>
                </dd>
                <dd>
                  {!record.accepted_at && "Requested "}
                  <time dateTime={time}>{stamp.format(new Date(time))}</time>
                </dd>
              </div>
            </dl>
            <button
              type="button"
              aria-expanded={active}
              aria-label={`View shared follow-up for ${record.record_label}`}
              onClick={() => setOpened(active ? undefined : record.id)}
            >
              View shared follow-up
            </button>
            {active && (
              <SharedFollowUpSources
                identity={identity}
                id={record.id}
                onAccessLost={onAccessLost}
              />
            )}
          </article>
        );
      })}
    </section>
  );
}
