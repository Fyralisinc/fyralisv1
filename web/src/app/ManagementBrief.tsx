import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState, type FormEvent } from "react";
import { analyticsApi, type AnalyticsDomain } from "../api/analytics";
import { request } from "../api/client";
import type { ArtifactRef } from "../api/work";
import type { AnalyticsAskContext } from "../model";
import { domainLabels } from "./analyticsViews";
import { ArtifactDownload } from "./ArtifactDownload";

type BriefPolicy = {
  domains: AnalyticsDomain[];
  max_items: number;
  priority: "severity" | "recent" | "exposure";
};
type Finding = {
  domain: AnalyticsDomain;
  finding_id: string;
  description: string;
  state: "current" | "stale" | "checking";
  amount: string | null;
  unit: string | null;
  source: ArtifactRef;
  source_rows: number[];
  snapshot_revision: number;
  can_follow_up: boolean;
};
type Current = {
  revision: number;
  can_teach: boolean;
  brief: {
    policy: BriefPolicy;
    open_count: number;
    sources: {
      domain: AnalyticsDomain;
      status: "current" | "stale" | "missing";
      source_as_of: string | null;
      coverage?: string;
      original: ArtifactRef | null;
    }[];
    findings: Finding[];
  };
};
type Preview = { review_id: string; policy: BriefPolicy; published: boolean };
type Handoff = Pick<
  Finding,
  "domain" | "finding_id" | "snapshot_revision" | "description"
> & {
  action: "start_follow_up" | "log_follow_up";
};

function post<T>(payload: object) {
  return request<T>("/ask/management", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

const priorityLabels: Record<BriefPolicy["priority"], string> = {
  severity: "Highest severity first",
  recent: "Most recent first",
  exposure: "Largest exposure within each unit first",
};

export function ManagementBrief({
  identity,
  onAsk,
}: {
  identity: string;
  onAsk?: (context: AnalyticsAskContext, question: string) => void;
}) {
  const client = useQueryClient();
  const key = ["management-brief", identity];
  const [message, setMessage] = useState("");
  const reviewId = useRef<string | undefined>(undefined);
  const current = useQuery({
    queryKey: key,
    queryFn: ({ signal }) => request<Current>("/ask/management", { signal }),
    retry: false,
  });
  const draft = useMutation({
    mutationFn: (review: { review_id: string; message: string }) =>
      post<Preview>({ action: "draft", ...review }),
  });
  const publish = useMutation({
    mutationFn: (review_id: string) =>
      post<Current>({ action: "publish", review_id }),
    onSuccess: (result) => {
      client.setQueryData(key, result);
      draft.reset();
      setMessage("");
      reviewId.current = undefined;
    },
  });
  const investigate = useMutation({
    mutationFn: ({ domain, finding_id, snapshot_revision }: Finding) =>
      post<Handoff>({
        action: "investigate",
        domain,
        finding_id,
        snapshot_revision,
      }),
    onSuccess: (handoff) => {
      const prefix =
        handoff.action === "start_follow_up"
          ? "Record a follow-up update"
          : "Log a follow-up";
      onAsk?.(
        {
          domain: handoff.domain,
          revision: handoff.snapshot_revision,
          finding_id: handoff.finding_id,
        },
        `${prefix}. `,
      );
    },
  });
  function teach(event: FormEvent) {
    event.preventDefault();
    if (!message.trim() || draft.isPending || publish.isPending) return;
    reviewId.current ??= crypto.randomUUID().replaceAll("-", "");
    draft.mutate({ review_id: reviewId.current, message: message.trim() });
  }

  return (
    <section className="analytics-result" aria-labelledby="management-heading">
      <header className="invoice-detail-heading">
        <h2 id="management-heading">Management briefing</h2>
        <button
          type="button"
          className="analytics-secondary"
          onClick={() => void current.refetch()}
        >
          Refresh briefing
        </button>
      </header>
      {current.isPending && <p role="status">Loading briefing…</p>}
      {current.isError && (
        <p role="alert">
          The approved briefing could not be loaded. Check its workspace access.
        </p>
      )}
      {(current.data?.can_teach || (current.isError && onAsk)) && (
        <details open={draft.data !== undefined || undefined}>
          <summary>Teach the briefing in Ask</summary>
          <form onSubmit={teach}>
            <label>
              What should the briefing show?
              <textarea
                required
                value={message}
                maxLength={2000}
                onChange={(event) => {
                  setMessage(event.target.value);
                  draft.reset();
                  publish.reset();
                  reviewId.current = undefined;
                }}
              />
            </label>
            <button
              type="submit"
              className="analytics-secondary"
              disabled={draft.isPending || publish.isPending}
            >
              {draft.isPending ? "Drafting…" : "Draft in Ask"}
            </button>
          </form>
          {draft.isError && <p role="alert">{draft.error.message}</p>}
          {draft.data && !draft.data.published && (
            <div>
              <p>
                {draft.data.policy.domains
                  .map((domain) => domainLabels[domain])
                  .join(", ")}
              </p>
              <p>
                Up to {draft.data.policy.max_items} findings.{" "}
                {priorityLabels[draft.data.policy.priority]}.
              </p>
              <button
                type="button"
                className="home-primary"
                disabled={publish.isPending || draft.isPending}
                onClick={() => {
                  if (draft.data) publish.mutate(draft.data.review_id);
                }}
              >
                Publish briefing
              </button>
            </div>
          )}
          {publish.isError && <p role="alert">{publish.error.message}</p>}
        </details>
      )}
      {current.data && (
        <>
          <p>
            {current.data.brief.open_count} open findings in the selected
            workspaces.
          </p>
          <ul>
            {current.data.brief.sources.map((source) => (
              <li key={source.domain}>
                {domainLabels[source.domain]} · {source.status}
                {source.coverage &&
                  source.coverage !== source.status &&
                  ` · ${source.coverage} coverage`}
                {source.source_as_of &&
                  ` · ${new Date(source.source_as_of).toLocaleString()}`}
              </li>
            ))}
          </ul>
          <ul className="invoice-media-list">
            {current.data.brief.findings.map((finding) => {
              const source = current.data.brief.sources.find(
                (workspace) => workspace.domain === finding.domain,
              );
              const oldSource =
                source?.original?.sha256 !== finding.source.sha256;
              return (
                <li key={`${finding.domain}:${finding.finding_id}`}>
                  <strong>{domainLabels[finding.domain]}</strong>
                  <p>{finding.description}</p>
                  {finding.state !== "current" && (
                    <p>Evidence status: {finding.state}</p>
                  )}
                  {finding.source_rows.length > 0 && (
                    <ArtifactDownload
                      file={finding.source}
                      load={(signal) =>
                        analyticsApi.original(
                          finding.domain,
                          finding.snapshot_revision,
                          signal,
                          oldSource ? finding.finding_id : undefined,
                        )
                      }
                    >
                      ERP rows {finding.source_rows.join(", ")}
                    </ArtifactDownload>
                  )}
                  {finding.can_follow_up && onAsk && (
                    <button
                      type="button"
                      className="analytics-secondary"
                      disabled={investigate.isPending}
                      onClick={() => investigate.mutate(finding)}
                    >
                      Investigate in Ask
                    </button>
                  )}
                </li>
              );
            })}
          </ul>
          {investigate.isError && (
            <p role="alert">{investigate.error.message}</p>
          )}
        </>
      )}
    </section>
  );
}
