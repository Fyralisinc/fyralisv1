import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { ApiError } from "../api/client";
import {
  listSharedRecordFollowUps,
  readSharedRecordFollowUp,
  readSharedRecordFollowUpSource,
  type SharedFollowUp,
  type SharedFollowUpSource,
} from "../api/recordFollowUps";
import { FollowUpDate } from "./RecordFollowUpDetail";
import { formatAmount } from "./morningBriefFacts";

type SourceKind = "source" | "bank-source";
export const sharedRecordFollowUpKey = (identity: string) =>
  ["shared-record-follow-up", identity] as const;

export function useSharedRecordFollowUps(identity: string, enabled = true) {
  return useQuery({
    queryKey: ["shared-record-follow-ups", identity],
    queryFn: ({ signal }) => listSharedRecordFollowUps(signal),
    enabled: enabled && Boolean(identity),
    refetchOnMount: "always",
    refetchInterval: enabled ? 15_000 : false,
    retry: false,
  });
}

function SharedOriginal({
  identity,
  id,
  kind,
  source,
  onUnavailable,
}: {
  identity: string;
  id: string;
  kind: SourceKind;
  source: SharedFollowUpSource;
  onUnavailable: () => void;
}) {
  const original = useQuery({
    queryKey: ["shared-record-follow-up-source", identity, id, kind, source],
    queryFn: async ({ signal }) => {
      try {
        return await readSharedRecordFollowUpSource(id, kind, source, signal);
      } catch (error) {
        if (!signal.aborted) onUnavailable();
        throw error;
      }
    },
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
  const [unavailableCheckAt, setUnavailableCheckAt] = useState<number>();
  const detail = useQuery({
    queryKey: [...sharedRecordFollowUpKey(identity), id],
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
  const confirmed = detail.data;
  const { source, bank_source: bankSource, finance } = confirmed;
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
  return (
    <>
      {source &&
        bankSource &&
        finance &&
        detail.dataUpdatedAt !== unavailableCheckAt && (
          <section
            className="shaurya-shared-finance"
            aria-label="Verified Finance records"
          >
            <h4>Verified Finance records</h4>
            <p>
              {formatAmount(finance.overdue_balance, finance.currency)} overdue
            </p>
            <p>
              {formatAmount(finance.net_posted, finance.currency)} net matched
              bank postings
            </p>
          </section>
        )}
      {sourceOptions.map(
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
                  onUnavailable={() =>
                    setUnavailableCheckAt(detail.dataUpdatedAt)
                  }
                />
              )}
            </div>
          ),
      )}
    </>
  );
}

export function SharedRecordFollowUps({
  identity,
  items,
  selectedId,
  reportingTimezone,
  onAccessLost,
}: {
  identity: string;
  items: SharedFollowUp[];
  selectedId?: string;
  reportingTimezone?: string;
  onAccessLost: () => void;
}) {
  const [opened, setOpened] = useState(selectedId);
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
