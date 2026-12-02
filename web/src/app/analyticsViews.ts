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
