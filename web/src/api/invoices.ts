import { request } from "./client";
import type { ArtifactRef } from "./work";

export type InvoiceChoice = {
  key: string;
  invoice_id: string;
  supplier_id: string;
  plant_id: string;
  revision: ArtifactRef;
};

export type InvoicePage = {
  invoices: InvoiceChoice[];
  next_offset: number | null;
};

export const invoicesApi = {
  list: (offset = 0, signal?: AbortSignal) =>
    request<InvoicePage>(`/invoices?offset=${offset}`, { signal }),
};
