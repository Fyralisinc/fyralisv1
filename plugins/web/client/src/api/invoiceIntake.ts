import { request } from "./client";
import type { ArtifactRef } from "./work";
import type { WorkFrame } from "../model";
import type { InvoiceChoice } from "./invoices";

export type DailyReceiving = {
  status: "ready" | "awaiting_batch";
  revision: ArtifactRef | null;
  report: {
    as_of: string;
    invoices: ArtifactRef;
    movements: ArtifactRef;
    findings: {
      finding_id: string;
      invoice_id: string;
      supplier_id: string;
      line_id: string;
      status: "open" | "changed" | "cleared" | "needs_review";
      billed: string;
      net_received: string;
      gap: string;
      invoice_row: number | null;
    }[];
  } | null;
};

export type InvoiceLine = {
  line_id: string;
  po_line_id: string;
  billed: string;
  net_received: string;
  gap: string;
  unit: "t";
  grace_deadline: string;
  invoice_row: number;
  receipt_rows: Record<string, number>;
};

export type InvoiceFacts = {
  invoice_key: string;
  invoice_id: string;
  supplier_id: string;
  plant_id: string;
  revision: ArtifactRef;
  source: { original: ArtifactRef; sheet: string | null };
  as_of: string;
  receipt_covered_through?: string;
  lines: InvoiceLine[];
  findings?: {
    finding_id: string;
    line_id: string;
    status: "open" | "resolved" | "needs_review";
    gap: string | null;
  }[];
};

type ImportPayload = {
  command_id: string;
  content_base64: string;
  expected_total: string;
  media_type: string;
  sheet?: string;
  expected_invoice?: string;
  expected_revision?: number;
};

export type InvoiceMediaReading = {
  evidence_id: string;
  source_locator: string;
  text: string;
};

type InvoiceMediaReview = {
  event_id: string;
  revision: number;
  invoice_key: string;
  evidence_id: string;
  observed_value: string;
  value: string;
  reviewer_id: string;
  reviewed_at: string;
  source_locator: string;
  object_digest: string;
};

export type InvoiceMedia = {
  event_id: string;
  sender_jid: string;
  received_at: string;
  media_kind: string;
  state: string;
  failure_category: string | null;
  current_review: InvoiceMediaReview | null;
  readings: InvoiceMediaReading[];
};

const mediaPath = "/jagadamba/whatsapp/intake";

export const invoiceMedia = {
  list: (signal: AbortSignal) =>
    request<{ items: InvoiceMedia[] }>(mediaPath, { signal }),
  original: (eventId: string) =>
    `${mediaPath}/${encodeURIComponent(eventId)}/original`,
  review: (
    eventId: string,
    body: {
      expected_revision: number;
      invoice_key: string;
      evidence_id: string;
      value: string;
    },
  ) =>
    request<InvoiceMediaReview>(
      `${mediaPath}/${encodeURIComponent(eventId)}/review`,
      {
        method: "POST",
        body: JSON.stringify(body),
        headers: { "Content-Type": "application/json" },
      },
    ),
};

export const invoiceIntake = {
  daily: (plant: string, asOf: string, signal: AbortSignal) =>
    request<DailyReceiving>(
      `/invoices/daily?${new URLSearchParams({ plant, as_of: asOf })}`,
      { signal },
    ),
  openException: (plant: string, revision: number, findingId: string) =>
    request<{ invoice: InvoiceChoice; as_of: string }>(
      "/invoices/daily/exception",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ plant, revision, finding_id: findingId }),
      },
    ),
  importExport: (payload: ImportPayload) =>
    request<ArtifactRef>("/invoices/import", {
      method: "POST",
      body: JSON.stringify(payload),
      headers: { "Content-Type": "application/json" },
    }),
  read: (
    artifactId: string,
    revision: number,
    asOf: string,
    signal: AbortSignal,
  ) =>
    request<InvoiceFacts>(
      `/invoices/${encodeURIComponent(artifactId)}?${new URLSearchParams({
        as_of: asOf,
        revision: String(revision),
      })}`,
      { signal },
    ),
  reconcile: (reference: ArtifactRef, asOf: string) =>
    request<{ work: WorkFrame }>(
      `/invoices/${encodeURIComponent(reference.artifact_id)}/reconcile`,
      {
        method: "POST",
        body: JSON.stringify({
          invoice: reference.artifact_id,
          invoice_revision: reference.logical_revision,
          as_of: asOf,
        }),
        headers: { "Content-Type": "application/json" },
      },
    ),
};
