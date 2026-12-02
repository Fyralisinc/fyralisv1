import type { AnalyticsAskContext } from "../model";
import { request, requestBlob } from "./client";
import type { ArtifactRef } from "./work";

export const domains = ["procurement", "inventory", "receivables"] as const;
export type AnalyticsDomain = (typeof domains)[number];

export type AnalyticRow = Record<string, unknown> & { source_rows?: number[] };

export type AnalyticsFinding = {
  finding_id: string;
  category: string;
  severity?: string;
  amount?: string | null;
  description: string;
  source_rows?: number[];
  source?: ArtifactRef;
  status: "open" | "resolved" | "needs_review";
};

export type AnalyticsResult = {
  domain: AnalyticsDomain;
  snapshot: ArtifactRef;
  original: ArtifactRef;
  sheet: string | null;
  source_as_of: string;
  as_of: string;
  stale: boolean;
  data: {
    rows?: AnalyticRow[];
    summary?: string;
    coverage?: {
      status?: string;
      included_rows?: number;
      excluded_rows?: number;
      reason?: string;
      reasons?: string[];
      note?: string;
    };
  } & Record<string, unknown>;
  findings: AnalyticsFinding[];
};

export type AnalyticsImport = {
  command_id: string;
  content_base64: string;
  media_type: string;
  as_of: string;
  expected_rows: number;
  expected_total?: string | Record<string, string>;
  expected_revision?: number;
  sheet?: string;
};

export type AnalyticsPreferences = {
  domain: AnalyticsDomain;
  revision: number;
  presets: { preset: string; label: string; unit?: string; units?: string[] }[];
  watchlist: {
    preset: string;
    threshold: string | null;
    unit?: string | null;
    matching_findings: string[];
  }[];
  findings: {
    finding_id: string;
    note: string | null;
    snoozed_until: string | null;
    remind_at: string | null;
    due: boolean;
  }[];
};

export type PreferenceEdit =
  | {
      operation: "watch";
      preset: string;
      threshold: string | null;
      unit?: string;
    }
  | { operation: "unwatch"; preset: string }
  | { operation: "note"; finding_id: string; note: string | null }
  | { operation: "snooze"; finding_id: string; until: string | null }
  | { operation: "remind"; finding_id: string; at: string | null };

function body(value: unknown) {
  return {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(value),
  };
}

function domainPath(domain: AnalyticsDomain) {
  return `/analytics/${domain}`;
}

export const analyticsApi = {
  query: (
    { domain, revision, as_of, filters }: AnalyticsAskContext,
    signal?: AbortSignal,
  ) => {
    const params = new URLSearchParams(filters);
    if (revision !== undefined) params.set("revision", String(revision));
    if (as_of) params.set("as_of", as_of);
    const search = params.toString();
    return request<AnalyticsResult>(
      `${domainPath(domain)}${search ? `?${search}` : ""}`,
      {
        cache: "no-store",
        signal,
      },
    );
  },
  accept: (domain: AnalyticsDomain, input: AnalyticsImport) =>
    request<{ snapshot: ArtifactRef; original: ArtifactRef }>(
      `${domainPath(domain)}/import`,
      body(input),
    ),
  original: (
    domain: AnalyticsDomain,
    revision: number,
    signal?: AbortSignal,
    findingId?: string,
  ) => {
    const search = new URLSearchParams({ revision: String(revision) });
    if (findingId) search.set("finding_id", findingId);
    return requestBlob(`${domainPath(domain)}/original?${search}`, signal);
  },
  preferences: (domain: AnalyticsDomain, signal?: AbortSignal) =>
    request<AnalyticsPreferences>(`${domainPath(domain)}/preferences`, {
      cache: "no-store",
      signal,
    }),
  editPreference: (
    domain: AnalyticsDomain,
    revision: number,
    change: PreferenceEdit,
  ) =>
    request<AnalyticsPreferences>(
      `${domainPath(domain)}/preferences`,
      body({
        ...change,
        expected_revision: revision,
        command_id: `analytics-preference:${crypto.randomUUID()}`,
      }),
    ),
};
