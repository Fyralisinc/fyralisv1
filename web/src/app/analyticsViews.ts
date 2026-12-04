import type {
  AnalyticRow,
  AnalyticsDomain,
  AnalyticsResult,
} from "../api/analytics";

type Field = readonly [key: string, label: string];
type View = {
  label: string;
  collection: string;
  columns: readonly Field[];
};

const purchaseColumns = [
  ["plant_id", "Plant"],
  ["material_id", "Material"],
  ["grade", "Grade"],
  ["month", "Month"],
  ["supplier_id", "Supplier"],
  ["quantity_t", "Quantity (t)"],
  ["landed_cost_npr", "Landed cost (NPR)"],
  ["unit_cost_npr_per_t", "Unit cost (NPR/t)"],
] as const;

const trendColumns = [
  ["plant_id", "Plant"],
  ["material_id", "Material"],
  ["grade", "Grade"],
  ["supplier_id", "Supplier"],
  ["prior_month", "Prior month"],
  ["month", "Month"],
] as const;

const transferColumns = [
  ["transfer_id", "Transfer"],
  ["sku", "SKU"],
  ["from_warehouse", "From"],
  ["to_warehouse", "To"],
  ["status", "Status"],
  ["dispatched", "Dispatched"],
  ["net_received", "Net received"],
  ["gap", "Gap"],
  ["unit", "Unit"],
  ["expected_at", "Expected"],
] as const;

export const domainLabels: Record<AnalyticsDomain, string> = {
  procurement: "Procurement",
  inventory: "Inventory",
  receivables: "Receivables",
  sales: "Dealer sales",
  profitability: "Sales profitability",
  cash_forecast: "Cash forecast",
  expense_audit: "Expense audit",
  working_capital: "Working capital",
  freight_audit: "Freight audit",
};

export const analyticsViews: Record<AnalyticsDomain, Record<string, View>> = {
  procurement: {
    landed_cost: {
      label: "Landed cost",
      collection: "groups",
      columns: purchaseColumns,
    },
    supplier_comparison: {
      label: "Supplier comparison",
      collection: "comparisons",
      columns: purchaseColumns,
    },
    price_trend: {
      label: "Price trend",
      collection: "trends",
      columns: [...trendColumns, ["price_change_pct", "Price change (%)"]],
    },
    volume_trend: {
      label: "Volume trend",
      collection: "trends",
      columns: [...trendColumns, ["volume_change_pct", "Volume change (%)"]],
    },
  },
  inventory: {
    stock_balance: {
      label: "Stock balances",
      collection: "balances",
      columns: [
        ["warehouse_id", "Warehouse"],
        ["sku", "SKU"],
        ["quantity", "Quantity"],
        ["unit", "Unit"],
        ["posted_at", "Posted"],
      ],
    },
    transfer_reconciliation: {
      label: "Transfer reconciliation",
      collection: "transfers",
      columns: transferColumns,
    },
    unreconciled_movements: {
      label: "Overdue transfers",
      collection: "overdue_transfers",
      columns: transferColumns,
    },
    route_discrepancies: {
      label: "Route discrepancies",
      collection: "routes",
      columns: [
        ["from_warehouse", "From"],
        ["to_warehouse", "To"],
        ["transfer_count", "Transfers"],
        ["discrepant_count", "Discrepancies"],
        ["closed_shortage", "Shortage"],
        ["closed_overage", "Overage"],
        ["unmatched_quantity", "Unmatched"],
        ["unit", "Unit"],
      ],
    },
  },
  receivables: {
    aging: {
      label: "Aging",
      collection: "rows",
      columns: [
        ["dealer_id", "Dealer"],
        ["invoice_id", "Invoice"],
        ["due_date", "Due"],
        ["days_overdue", "Days overdue"],
        ["bucket", "Aging bucket"],
        ["outstanding", "Outstanding"],
        ["currency", "Currency"],
      ],
    },
    collections_queue: {
      label: "Collections queue",
      collection: "queue",
      columns: [
        ["dealer_id", "Dealer"],
        ["currency", "Currency"],
        ["overdue", "Overdue"],
        ["overdue_invoices", "Overdue invoices"],
        ["oldest_due", "Oldest due date"],
        ["balance_as_of", "Balance as of"],
        ["balance_status", "Coverage"],
      ],
    },
    exposure: {
      label: "Dealer exposure",
      collection: "accounts",
      columns: [
        ["dealer_id", "Dealer"],
        ["outstanding", "Outstanding"],
        ["overdue", "Overdue"],
        ["currency", "Currency"],
      ],
    },
    credit_limits: {
      label: "Credit limits",
      collection: "accounts",
      columns: [
        ["dealer_id", "Dealer"],
        ["credit_limit", "Credit limit"],
        ["outstanding", "Outstanding"],
        ["available_credit", "Available credit"],
        ["currency", "Currency"],
        ["over_limit", "Over limit"],
      ],
    },
    collections_trend: {
      label: "Collections trend",
      collection: "trends",
      columns: [
        ["dealer_id", "Dealer"],
        ["currency", "Currency"],
        ["month", "Month"],
        ["collections", "Collections"],
        ["period_change", "Period change"],
        ["status", "Coverage"],
      ],
    },
  },
  sales: {
    dealer_sales: {
      label: "Dealer sales",
      collection: "rows",
      columns: [
        ["dealer_id", "Dealer"],
        ["month", "Completed month"],
        ["net_t", "Net sales (t)"],
        ["prior_year_t", "Same month last year (t)"],
      ],
    },
  },
  profitability: {
    contribution_margin: {
      label: "Sales contribution",
      collection: "rows",
      columns: [
        ["dealer_id", "Dealer"],
        ["product_id", "Product"],
        ["region_id", "Region"],
        ["month", "Month"],
        ["net_tonnes", "Net tonnes"],
        ["contribution_npr", "Contribution (NPR)"],
        ["contribution_npr_per_tonne", "Contribution (NPR/t)"],
        ["target_npr_per_tonne", "Target (NPR/t)"],
      ],
    },
  },
  cash_forecast: {
    cash_forecast: {
      label: "30-day cash forecast",
      collection: "rows",
      columns: [
        ["account_id", "Account"],
        ["currency", "Currency"],
        ["opening_balance", "Opening cash"],
        ["minimum_balance", "Minimum projected cash"],
        ["reserve", "Approved reserve"],
        ["closing_balance", "Ending cash"],
        ["status", "Coverage"],
      ],
    },
  },
  expense_audit: {
    expense_exceptions: {
      label: "Expense and payment review",
      collection: "rows",
      columns: [
        ["supplier_id", "Supplier"],
        ["kind", "Document type"],
        ["document_id", "Document"],
        ["currency", "Currency"],
        ["amount", "Amount"],
        ["paid", "Paid"],
        ["credits_applied", "Credits applied"],
      ],
    },
  },
  working_capital: {
    inventory_capital: {
      label: "Inventory capital",
      collection: "rows",
      columns: [
        ["plant_id", "Plant"],
        ["sku", "SKU"],
        ["carrying_value_npr", "Carrying value (NPR)"],
        ["holding_limit_npr", "Approved ceiling (NPR)"],
        ["excess_at_approved_ceiling_npr", "Excess (NPR)"],
        ["days_since_outbound", "Days since outbound"],
        ["dormant_stock", "Dormant stock"],
        ["coverage", "Coverage"],
      ],
    },
  },
  freight_audit: {
    freight_audit: {
      label: "Freight bills and approved rates",
      collection: "rows",
      columns: [
        ["carrier_id", "Carrier"],
        ["route_id", "Route"],
        ["currency", "Currency"],
        ["month", "Month"],
        ["net_billed", "Net billed"],
        ["approved_cost", "Approved cost"],
        ["status", "Coverage"],
      ],
    },
  },
};

export const analyticsFilters: Record<AnalyticsDomain, readonly Field[]> = {
  procurement: [
    ["plant_id", "Plant ID"],
    ["material_id", "Material ID"],
    ["grade", "Grade"],
    ["supplier_id", "Supplier ID"],
    ["month", "Month"],
    ["price_threshold_pct", "Price change threshold (%)"],
    ["volume_threshold_pct", "Volume change threshold (%)"],
  ],
  inventory: [
    ["sku", "SKU"],
    ["warehouse_id", "Warehouse ID"],
    ["transfer_id", "Transfer ID"],
    ["from_warehouse", "From warehouse"],
    ["to_warehouse", "To warehouse"],
  ],
  receivables: [
    ["dealer_id", "Dealer ID"],
    ["currency", "Currency"],
    ["invoice_id", "Invoice ID"],
  ],
  sales: [["dealer_id", "Dealer ID"]],
  profitability: [
    ["dealer_id", "Dealer ID"],
    ["product_id", "Product ID"],
    ["region_id", "Region ID"],
  ],
  cash_forecast: [
    ["account_id", "Account ID"],
    ["currency", "Currency"],
  ],
  expense_audit: [
    ["supplier_id", "Supplier ID"],
    ["currency", "Currency"],
  ],
  working_capital: [
    ["plant_id", "Plant ID"],
    ["sku", "SKU"],
  ],
  freight_audit: [
    ["carrier_id", "Carrier ID"],
    ["route_id", "Route ID"],
    ["currency", "Currency"],
  ],
};

export function defaultAnalyticsView(domain: AnalyticsDomain) {
  return Object.keys(analyticsViews[domain])[0];
}

function collection(value: unknown): AnalyticRow[] | undefined {
  if (!Array.isArray(value)) return undefined;
  return value.filter(
    (item): item is AnalyticRow => typeof item === "object" && item !== null,
  );
}

export function tableRows(
  result: AnalyticsResult,
  view: string,
): AnalyticRow[] {
  const fields = analyticsViews[result.domain][view];
  const rows =
    collection(result.data[fields.collection]) ??
    collection(result.data.rows) ??
    [];
  if (result.domain === "procurement" && view === "supplier_comparison") {
    return rows.flatMap((row) => {
      const suppliers = collection(row.suppliers);
      return suppliers
        ? suppliers.map((supplier) => ({ ...row, ...supplier }))
        : [row];
    });
  }
  if (result.domain === "receivables" && view === "collections_trend") {
    return rows.flatMap((row) => {
      const periods = collection(row.periods);
      return periods?.length
        ? periods.map((period) => ({ ...row, ...period }))
        : [row];
    });
  }
  return rows;
}

export function analyticsRowReferences(
  data: Record<string, unknown>,
): number[] {
  const references = Array.isArray(data.source_rows) ? data.source_rows : [];
  const sources = Array.isArray(data.sources) ? data.sources : [];
  const rows = collection(data.rows) ?? [];
  const values = [
    ...references,
    ...sources,
    ...rows.flatMap((row) =>
      Array.isArray(row.source_rows) ? row.source_rows : [],
    ),
  ];
  return Array.from(
    new Set(
      values.filter((row): row is number => Number.isInteger(row) && row > 0),
    ),
  ).sort((left, right) => left - right);
}
