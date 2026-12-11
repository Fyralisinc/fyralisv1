import type { WorkspaceDomain } from "../api/workflowWorkspace";
import type { WorkspaceWorkflow } from "../state/ui";

interface WorkflowTask {
  purpose: string;
  ask: string;
  queue: string;
  records: string;
  subject: string;
  measure: string;
  cell: string;
  caseFigures?: string[];
}

export const workflowTasks: Record<WorkspaceWorkflow, WorkflowTask> = {
  collections: {
    ask: "Ask about payments",
    purpose:
      "Track overdue invoices and check whether promised payments arrive.",
    queue: "Invoices to follow up",
    records: "Invoices",
    subject: "Dealer and invoice",
    measure: "Overdue balance",
    cell: "overdue_balance",
  },
  orders: {
    ask: "Ask about orders",
    purpose: "Follow dealer orders from request to signed delivery.",
    queue: "Orders to follow up",
    records: "Order book",
    subject: "Dealer and order",
    measure: "Awaiting signed acceptance",
    cell: "remaining_demand",
    caseFigures: ["requested", "cleared", "arrived", "accepted"],
  },
  lost_sales: {
    ask: "Ask about sales",
    purpose: "Investigate drops in dealer sales and see whether sales recover.",
    queue: "Sales declines to investigate",
    records: "Sales records",
    subject: "Dealer and territory",
    measure: "Drop from baseline",
    cell: "volume_decline",
    caseFigures: ["baseline_volume", "review_volume", "later_posted"],
  },
  dispatch: {
    ask: "Ask about deliveries",
    purpose:
      "Check which dispatched loads still need a signed delivery receipt.",
    queue: "Deliveries to check",
    records: "Shipments",
    subject: "Shipment and line",
    measure: "Awaiting receipt",
    cell: "awaiting_acceptance",
    caseFigures: ["shipped", "unloaded", "accepted"],
  },
  management: {
    ask: "Ask about electricity",
    purpose: "Delegate work and follow the assignments you’re responsible for.",
    queue: "Electricity investigations",
    records: "Electricity",
    subject: "Site",
    measure: "Electricity per tonne",
    cell: "current_intensity",
    caseFigures: [
      "prior_intensity",
      "billed_change",
      "tariff_effect",
      "remaining_bill_change",
    ],
  },
  daily: {
    ask: "Ask about stock",
    purpose:
      "Compare yard counts with stock records and investigate differences.",
    queue: "Stock differences to check",
    records: "Stock counts",
    subject: "Yard and cutoff",
    measure: "Stock difference",
    cell: "ledger_less_count",
    caseFigures: ["expected_ledger", "net_recorded_movement", "reported_count"],
  },
};

export function recordReference(kind: WorkspaceWorkflow, parts: string[]) {
  const [, second, ...rest] = parts;
  if (!second) return "";
  if (kind === "collections") {
    const [invoice, ...extra] = rest;
    return invoice
      ? [`Invoice ${invoice}`, second, ...extra].join(" · ")
      : `Invoice ${second}`;
  }
  if (kind === "orders")
    return [`Order ${second}`, ...rest.map((part) => `Line ${part}`)].join(
      " · ",
    );
  if (kind === "dispatch") return [`Line ${second}`, ...rest].join(" · ");
  if (kind === "daily") return [`Cutoff ${second}`, ...rest].join(" · ");
  return [second, ...rest].join(" · ");
}

export const recordViewColumns: Record<
  WorkspaceDomain["views"][number]["kind"],
  string[]
> = {
  receivable_balances: ["overdue_balance", "remaining_promise"],
  payment_calendar: ["promised", "remaining"],
  order_pipeline: ["requested", "accepted"],
  sales_comparison: ["baseline_volume", "review_volume"],
  movement_table: ["shipped", "accepted"],
  electricity_comparison: [
    "prior_intensity",
    "current_intensity",
    "billed_change",
  ],
  reconciliation_matrix: ["expected_ledger", "reported_count"],
};
