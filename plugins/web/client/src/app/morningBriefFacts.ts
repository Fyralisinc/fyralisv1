import type {
  StaffWorkspace,
  StaffWorkspaceCase,
  WorkspaceDomain,
} from "../api/workflowWorkspace";
import { workspaceWorkflowTitle } from "../state/ui";

export interface MorningBriefSignal {
  key: string;
  title: string;
  headline: string;
  importance: string;
  comparison: string | null;
  nextStep: string | null;
  owner: string | null;
  asOf: string | null;
  cutoff: string | null;
  dueAt: string | null;
  evidenceGap: boolean;
  subscriptionId: string;
  caseId: string;
  workflowTitle: string;
}

export interface MorningBriefCoverage {
  subscriptionId: string;
  workflowTitle: string;
  asOf: string | null;
  notes: string[];
  snapshot: {
    key: string;
    label: string;
    value: string;
    asOf: string;
    partial: boolean;
  }[];
}

export interface MorningBriefFacts {
  agenda: MorningBriefSignal[];
  followUps: MorningBriefSignal[];
  outcomes: MorningBriefSignal[];
  coverage: MorningBriefCoverage[];
  visibilityGap: MorningBriefSignal | null;
  cashHighlights: {
    subscriptionId: string;
    reviewedOverdue: string | null;
    partial: boolean;
    largestOutsideAgenda: MorningBriefSignal | null;
  }[];
}

type RecordRow = WorkspaceDomain["records"][number];
type Cell = RecordRow["cells"][number];
type Reading = Pick<
  MorningBriefSignal,
  "headline" | "importance" | "comparison" | "nextStep"
> & {
  priority: number;
  magnitude?: number;
  sourceOnlyDispatchOutcome?: boolean;
};

const decimal = /^(-?)(\d+)(\.\d+)?$/;
const countUnits = new Set([
  "requests",
  "outlets",
  "shipments",
  "sites",
  "checks",
  "bags",
  "tonnes",
]);

export function formatAmount(value: string, unit: string) {
  const match = decimal.exec(value);
  const digits = match
    ? `${match[1]}${BigInt(match[2]).toLocaleString("en-US")}${match[3] ?? ""}`
    : value;
  if (unit === "NPR") return `NPR ${digits}`;
  if (!unit) return digits;
  const displayUnit =
    /^-?1(\.0+)?$/.test(value) && countUnits.has(unit)
      ? unit.slice(0, -1)
      : unit;
  return `${digits} ${displayUnit}`;
}

function numberCell(cell: Cell | undefined, unit = cell?.unit) {
  if (!unit || cell?.unit !== unit || !cell.value || !decimal.test(cell.value))
    return null;
  const number = Number(cell.value);
  return Number.isFinite(number)
    ? { value: cell.value, unit, number, text: formatAmount(cell.value, unit) }
    : null;
}

function comparison(...parts: (string | null)[]) {
  return parts.filter(Boolean).join(" · ") || null;
}

function pastDue(dueAt: string | null, asOf: string | null) {
  return Boolean(dueAt && asOf && Date.parse(dueAt) <= Date.parse(asOf));
}

function share(gap: number, base: number) {
  return base > 0 ? Math.abs(gap) / base : 0;
}

function aboveRoutineQuantity(unit: string, quantity: number) {
  if (unit === "bags") return quantity >= 10;
  if (unit === "tonnes") return quantity >= 1;
  return false;
}

function missingRecord(
  kind: StaffWorkspace["kind"],
  reason?: string | null,
): Reading {
  const details = {
    collections: [
      "Overdue balance is unknown",
      "Confirm the invoice balance and look for a matching Finance allocation.",
    ],
    orders: [
      "Outstanding signed acceptance is unknown",
      "Reconcile the original request, Finance clearance and signed acceptance in the same unit.",
    ],
    lost_sales: [
      "Sales decline or recovery is unknown",
      "Check the reviewed volume against the six-period mean and later postings.",
    ],
    dispatch: [
      "Signed delivery position is unknown",
      "Check the gate load and signed receiving note for the same line.",
    ],
    management: [
      "Electricity comparison is incomplete",
      "Match the bill and posted output for both periods.",
    ],
    daily: [
      "Stock difference is unknown",
      "Check for a physical count at this yard and cutoff before signing off.",
    ],
  }[kind];
  return {
    priority: 1,
    headline: details[0],
    importance: "The available records leave an evidence gap for this item.",
    comparison: reason ?? null,
    nextStep: details[1],
  };
}

function reviewedPayment(workspace: StaffWorkspace, recordId: string) {
  const terms =
    workspace.domain?.views
      .find((view) => view.kind === "payment_calendar")
      ?.rows.filter((row) => row.case_ids.includes(recordId)) ?? [];
  if (!terms.length) return "No reviewed payment promise";
  const first =
    terms.find((row) => row.status === "missed") ??
    terms.find((row) => row.status !== "kept") ??
    terms[0];
  const promised = numberCell(
    first.cells.find((cell) => cell.id === "promised"),
    "NPR",
  );
  const due = first.cells.find((cell) => cell.id === "due")?.value;
  if (!promised || !due || !Number.isFinite(Date.parse(due)))
    return "A reviewed promise is on file. Its amount or date is unknown";
  const date = new Intl.DateTimeFormat("en", {
    dateStyle: "medium",
    timeZone: workspace.reporting_timezone,
  }).format(new Date(due));
  const status =
    first.status === "missed"
      ? " (missed)"
      : first.status === "kept"
        ? " (kept)"
        : "";
  return `Reviewed promise of ${promised.text} due ${date}${status}`;
}

function readRecord(
  workspace: StaffWorkspace,
  record: RecordRow,
  tracked: boolean,
): Reading | null {
  const cells = Object.fromEntries(record.cells.map((cell) => [cell.id, cell]));
  const cell = (id: string, unit?: string) => numberCell(cells[id], unit);
  const missing = () => missingRecord(workspace.kind, record.reason);
  const status = record.status;

  switch (workspace.kind) {
    case "collections": {
      const balance = cell("overdue_balance", "NPR");
      if (!balance) return missing();
      const posted = cell("net_posted", "NPR");
      const aged = cell("aged_amount", "NPR");
      const postings = record.finance_postings ?? [];
      const latest =
        postings.length === 1
          ? postings[0]
          : postings.reduce<(typeof postings)[number] | undefined>(
              (current, entry) =>
                entry.posted_at &&
                (!current?.posted_at ||
                  Date.parse(entry.posted_at) > Date.parse(current.posted_at))
                  ? entry
                  : current,
              undefined,
            );
      const bank = latest ? `Bank posting ${latest.posting}` : null;
      const posting =
        posted &&
        `${posted.text} posted by Finance (net)${aged && aged.value !== balance.value ? ` against ${aged.text} aged` : ""}`;
      if (status === "settled")
        return tracked && posted
          ? {
              priority: 0,
              headline: "The overdue invoice balance is cleared",
              comparison: comparison(posting, bank),
              importance:
                "The latest matched Finance postings leave no overdue balance on this invoice.",
              nextStep: null,
            }
          : null;
      if (status !== "outstanding") return missing();
      // Native case membership preserves the preset's joint age and balance opening rule.
      const payment = reviewedPayment(workspace, record.id);
      return {
        priority: tracked && balance.number > 100000 ? 5 : 2,
        magnitude: balance.number,
        headline: `${balance.text} is still overdue`,
        comparison: comparison(
          posting ?? "Matched Finance postings are unknown",
          bank,
          payment,
        ),
        importance:
          "The invoice still ties up cash until Finance posts a matching payment.",
        nextStep:
          "Confirm the next payment amount and date, then check for the matched Finance posting.",
      };
    }
    case "orders": {
      const requested = cell("requested");
      if (!requested) return missing();
      const cleared = cell("cleared", requested.unit);
      const accepted = cell("accepted", requested.unit);
      const arrived = cell("arrived", requested.unit);
      const remaining = cell("remaining_demand", requested.unit);
      const arrivalConflicts =
        arrived &&
        (arrived.number > requested.number ||
          (accepted && arrived.number < accepted.number));
      const stages = comparison(
        `${requested.text} ordered`,
        cleared && `${cleared.text} cleared by Finance`,
        arrived &&
          `${arrived.text} ${arrivalConflicts ? "recorded as arrived" : "arrived"}`,
        accepted && `${accepted.text} signed for`,
      );
      if (status === "fulfilled")
        return tracked && accepted
          ? {
              priority: 0,
              headline: "Signed acceptances cover the original order line",
              comparison: stages,
              importance:
                "The latest signed receipts account for the original customer demand on this line.",
              nextStep: null,
            }
          : null;
      if (!remaining)
        return {
          ...missing(),
          headline:
            status === "awaiting_clearance"
              ? "Finance clearance is pending"
              : "Outstanding signed acceptance is unknown",
          comparison: stages,
        };
      if (status === "unknown") return missing();
      const remainingShare = share(remaining.number, requested.number);
      const checkStatus =
        !cleared || cleared.number < requested.number
          ? "Check Finance clearance and delivery status"
          : "Check delivery status";
      let nextStep = `Reconcile arrival and signature records. ${checkStatus}.`;
      if (
        arrived &&
        accepted &&
        !arrivalConflicts &&
        [requested, arrived, accepted, remaining].every(
          ({ value, number }) =>
            /^\d+$/.test(value) && Number.isSafeInteger(number),
        ) &&
        remaining.number === requested.number - accepted.number
      ) {
        const unsignedArrivals = arrived.number - accepted.number;
        const remainingWithoutArrival = remaining.number - unsignedArrivals;
        const asks = [];
        if (unsignedArrivals > 0)
          asks.push(
            `Get signatures for the ${formatAmount(String(unsignedArrivals), requested.unit)} that already arrived.`,
          );
        if (remainingWithoutArrival > 0)
          asks.push(
            `${checkStatus} for the ${unsignedArrivals > 0 ? "other " : ""}${formatAmount(String(remainingWithoutArrival), requested.unit)}.`,
          );
        if (asks.length) nextStep = asks.join(" ");
      }
      return {
        priority: aboveRoutineQuantity(remaining.unit, remaining.number)
          ? remainingShare >= 0.4
            ? 4
            : remainingShare >= 0.2
              ? 3
              : 2
          : 2,
        magnitude: remainingShare,
        headline: `${remaining.text} still ${remaining.number === 1 ? "lacks" : "lack"} signed acceptance`,
        comparison: stages,
        importance:
          cleared && cleared.number < requested.number
            ? "The original request exceeds recorded Finance clearance. Signed receipts show what the customer has actually accepted."
            : "The outstanding quantity still needs signed customer acceptance.",
        nextStep,
      };
    }
    case "lost_sales": {
      if (status === "within_threshold") return null;
      const baseline = cell("baseline_volume", "tonnes");
      const review = cell("review_volume", "tonnes");
      const decline = cell("volume_decline", "tonnes");
      const later = cell("later_posted", "tonnes");
      const floor = cell("recovery_threshold", "tonnes");
      if (!baseline || !review || !decline) return missing();
      const change = share(decline.number, baseline.number);
      const laterComparison =
        later && floor
          ? `${later.text} posted later, against a recovery floor of ${floor.text}`
          : "Later recovery is unconfirmed";
      const periods = comparison(
        `${review.text} in the review period vs. a six-period average of ${baseline.text}`,
        laterComparison,
      );
      if (status === "recovered")
        return later && floor
          ? {
              priority: 0,
              headline: `Sales recovered to ${later.text} in later postings`,
              comparison: periods,
              importance:
                "Later posted volume reached the workflow’s recovery floor.",
              nextStep: null,
            }
          : missing();
      if (status !== "decline") return missing();
      return {
        priority:
          decline.number >= 20 && change >= 0.35
            ? 4
            : decline.number >= 5
              ? 3
              : 2,
        magnitude: change,
        headline: `Sales fell ${decline.text} below the six-period average (${(change * 100).toFixed(1)}%)`,
        comparison: periods,
        importance:
          later && floor
            ? "Later posted sales are still below the recovery floor."
            : "The decline met the review threshold. Later postings are needed to judge recovery.",
        nextStep:
          "Ask the outlet owner what changed and confirm what later trading supports.",
      };
    }
    case "dispatch": {
      const shipped = cell("shipped");
      if (!shipped) return missing();
      const unloaded = cell("unloaded", shipped.unit);
      const accepted = cell("accepted", shipped.unit);
      const gap = cell("awaiting_acceptance", shipped.unit);
      const overage =
        cell("unloaded_overage", shipped.unit) ??
        cell("signed_variance", shipped.unit);
      const movement = comparison(
        `${shipped.text} dispatched`,
        unloaded && `${unloaded.text} unloaded`,
        accepted && `${accepted.text} signed for`,
      );
      if (status === "mismatch" && overage && overage.number > 0) {
        return {
          priority: 3,
          magnitude: share(overage.number, shipped.number),
          headline: `${overage.text} over dispatch`,
          comparison: movement,
          importance:
            "Receiving recorded a higher quantity than the gate load.",
          nextStep:
            "Have Receiving compare the gate load and signed note before closing this line.",
        };
      }
      if (status === "reconciled") {
        const originals = record.source_refs.filter(
          (source) => source.evidence_id && source.row_numbers.length,
        );
        const updatedDispatch =
          !tracked &&
          aboveRoutineQuantity(shipped.unit, shipped.number) &&
          new Set(originals.map((source) => source.evidence_id)).size >= 2 &&
          originals.some((source) => source.logical_revision > 1);
        return accepted && (tracked || updatedDispatch)
          ? {
              priority: 0,
              sourceOnlyDispatchOutcome: updatedDispatch,
              headline: "Signed acceptance matches dispatch",
              comparison: movement,
              importance:
                "The accepted receiving record accounts for the dispatched quantity on this line.",
              nextStep: null,
            }
          : null;
      }
      if (status === "missing_receipt")
        return {
          priority: aboveRoutineQuantity(shipped.unit, shipped.number) ? 3 : 2,
          headline: "Signed receiving note is missing",
          importance:
            "The gate load records a dispatch. Acceptance is still unverified.",
          comparison: movement,
          nextStep:
            "Obtain the signed receiving note before closing the shipment line.",
        };
      if (status !== "mismatch" || !gap || gap.number <= 0) return missing();
      const unsignedShare = share(gap.number, shipped.number);
      const materialQuantity = aboveRoutineQuantity(gap.unit, gap.number);
      return {
        // Pilot agenda rule. Put material quantities with a majority still unsigned
        // in the same urgency band as tracked, material overdue invoices.
        priority:
          materialQuantity && unsignedShare > 0.5
            ? 5
            : materialQuantity && unsignedShare >= 0.05
              ? 3
              : 2,
        magnitude: unsignedShare,
        headline: `${gap.text} still ${gap.number === 1 ? "needs" : "need"} signed acceptance`,
        comparison: movement,
        importance:
          "Unloading records physical arrival. The signed count determines whether the receipt can close.",
        nextStep:
          "Ask Receiving for the signed quantity still outstanding before closing the line.",
      };
    }
    case "management": {
      const current = cell("current_intensity", "kWh/t");
      const prior = cell("prior_intensity", "kWh/t");
      const change = cell("billed_change", "NPR");
      const tariff = cell("tariff_effect", "NPR");
      const remainder = cell("remaining_bill_change", "NPR");
      if (
        !current ||
        !prior ||
        !change ||
        !tariff ||
        !remainder ||
        status !== "measured"
      )
        return missing();
      const growing = current.number > prior.number;
      const intensity = share(current.number - prior.number, prior.number);
      const breakdown = comparison(
        `${prior.text} previously, ${current.text} now`,
        `${tariff.text} tariff effect at current use`,
        `${remainder.text} remaining bill change`,
      );
      if (change.number <= 0 && !growing && !tracked) return null;
      return {
        priority:
          growing &&
          intensity >= 0.05 &&
          change.number > 0 &&
          remainder.number >= 5000
            ? 3
            : 2,
        magnitude: intensity,
        headline:
          change.number > 0
            ? `Electricity bill rose ${change.text}`
            : growing
              ? "Electricity use per tonne rose"
              : "Electricity comparison available",
        comparison: breakdown,
        importance:
          growing && remainder.number > 0
            ? "Electricity use per tonne rose. The tariff accounts for part of the change, and output and usage still need to be explained."
            : "The comparison separates the tariff effect from the remaining bill change at this site.",
        nextStep:
          "Ask site operations to reconcile output and electricity use across the two periods.",
      };
    }
    case "daily": {
      const ledger = cell("expected_ledger", "tonnes");
      const counted = cell("reported_count", "tonnes");
      const gap = cell("ledger_less_count", "tonnes");
      const movement = cell("net_recorded_movement", "tonnes");
      if (!ledger && movement)
        return {
          ...missing(),
          comparison: `Net recorded movement: ${movement.text}`,
          importance:
            "The opening balance is missing, so the closing balance and variance are unknown.",
          nextStep: counted
            ? "Find the signed opening balance for this yard and cutoff."
            : "Find the signed opening balance and physical count for this yard and cutoff.",
        };
      if (ledger && !counted)
        return {
          ...missing(),
          importance:
            "The ledger has a row for this cutoff. A matching physical count is missing, so the position cannot be signed off.",
          comparison: null,
        };
      if (!ledger || !counted || !gap) return missing();
      const counts = comparison(
        `${ledger.text} expected in the ledger`,
        `${counted.text} counted`,
      );
      if (status === "matched")
        return tracked
          ? {
              priority: 0,
              headline: "Physical count matches the posted ledger",
              comparison: counts,
              importance:
                "The count and ledger reconcile at this yard and cutoff.",
              nextStep: null,
            }
          : null;
      if (status !== "shortage" && status !== "surplus") return missing();
      const variance = formatAmount(gap.value.replace(/^-/u, ""), gap.unit);
      const varianceShare = share(gap.number, ledger.number);
      return {
        priority:
          Math.abs(gap.number) >= 10 &&
          (varianceShare >= 0.03 || ledger.number === 0)
            ? 3
            : 2,
        magnitude: varianceShare,
        headline: `${variance} ${status === "shortage" ? "short of" : "above"} the ledger`,
        comparison: counts,
        importance:
          "The posted ledger and physical survey differ at the same yard and cutoff. The discrepancy is a stock exposure.",
        nextStep:
          "Recount at the cutoff and reconcile any signed transfers or adjustments.",
      };
    }
  }
}

const snapshotMetricIds = new Set([
  "tracked-overdue-balance",
  "tracked-orders",
  "tracked-fulfilled-orders",
  "tracked-blocked-orders",
  "tracked-declining-dealers",
  "tracked-sales-recovered",
  "tracked-reconciled-movements",
  "tracked-missing-receipts",
  "tracked-dispatch-mismatches",
  "electricity-investigations",
  "yard-variance-checks",
  "yard-missing-checks",
]);

function describeCoverage(
  workspace: StaffWorkspace,
  subscriptionId: string,
  workflowTitle: string,
  stale: boolean,
): MorningBriefCoverage {
  const domain = workspace.domain;
  const notes = [];
  if (stale)
    notes.push("Input is stale. Refresh the workflow for current figures.");
  else if (workspace.coverage === "unknown")
    notes.push(
      "Source coverage is incomplete. The figures shown cover the reviewed inputs only.",
    );
  if (!domain && !stale)
    notes.push("The signed read did not provide a reviewed source projection.");
  if (domain && !stale) notes.push(domain.coverage_label);
  if (workspace.offset > 0 || workspace.next_offset !== null)
    notes.push(
      "Additional staff cases may be available in the workflow. Owners and due dates cover the case page read here.",
    );
  const subscription = workspace.subscriptions.find(
    (entry) => entry.subscription_id === subscriptionId,
  );
  if (subscription && subscription.status !== "active")
    notes.push(`This workflow is ${subscription.status}.`);

  const snapshot = stale
    ? []
    : (domain?.metrics ?? []).flatMap((metric) => {
        if (
          metric.time_basis !== "snapshot" ||
          !snapshotMetricIds.has(metric.id) ||
          metric.value === null ||
          !decimal.test(metric.value) ||
          (metric.status !== "known" && metric.status !== "partial")
        )
          return [];
        const value =
          metric.denominator && decimal.test(metric.denominator)
            ? `${formatAmount(metric.value, "").trim()} of ${formatAmount(metric.denominator, metric.unit)}`
            : formatAmount(metric.value, metric.unit);
        return [
          {
            key: metric.id,
            label:
              metric.id === "tracked-declining-dealers"
                ? "Outlets below threshold in the review period"
                : metric.label,
            value,
            asOf: metric.as_of,
            partial: metric.status === "partial" || domain!.excluded_count > 0,
          },
        ];
      });
  return {
    subscriptionId,
    workflowTitle,
    notes,
    snapshot,
    asOf: workspace.as_of,
  };
}

type Candidate = {
  signal: MorningBriefSignal;
  kind: StaffWorkspace["kind"];
  priority: number;
  magnitude: number;
  late: boolean;
  provenance: string;
  sourceOnlyDispatchOutcome?: boolean;
};

const workflowOrder: StaffWorkspace["kind"][] = [
  "collections",
  "orders",
  "lost_sales",
  "management",
  "daily",
  "dispatch",
];

function ranking(a: Candidate, b: Candidate) {
  // Strength of the exception comes first. Compare like magnitudes within a workflow
  // only. Among different workflows at the same level, overdue staff follow-up and
  // the agenda's commercial-to-operational reading order break ties.
  return (
    b.priority - a.priority ||
    Number(b.late) - Number(a.late) ||
    workflowOrder.indexOf(a.kind) - workflowOrder.indexOf(b.kind) ||
    b.magnitude - a.magnitude ||
    Number(Boolean(b.signal.owner)) - Number(Boolean(a.signal.owner)) ||
    a.signal.key.localeCompare(b.signal.key)
  );
}

function candidatesFor(
  workspace: StaffWorkspace,
  subscriptionId: string,
  workflowTitle: string,
  stale: boolean,
) {
  const candidates: Candidate[] = [];
  const cases = new Map(workspace.cases.map((entry) => [entry.case_id, entry]));
  const metricDate = workspace.domain?.metrics[0]?.as_of ?? null;
  const asOf = workspace.as_of ?? (stale ? null : metricDate);

  function include(
    reading: Reading,
    caseId: string,
    key: string[],
    entry?: StaffWorkspaceCase,
    evidenceKey?: string,
  ) {
    const owner = stale || reading.priority === 0 ? null : entry?.next_actor;
    const signal: MorningBriefSignal = {
      key: `${subscriptionId}/${caseId}`,
      title: key.join(" · "),
      headline: reading.headline,
      importance: reading.importance,
      comparison: reading.comparison,
      nextStep: reading.nextStep,
      owner: owner ? owner[0].toUpperCase() + owner.slice(1) : null,
      asOf,
      cutoff:
        workspace.kind === "daily"
          ? (key[1] ?? null)
          : workspace.kind === "collections"
            ? (workspace.finance_reporting_cutoff ?? null)
            : null,
      dueAt:
        stale || reading.priority === 0 || entry?.status !== "open"
          ? null
          : entry.due_at,
      evidenceGap: reading.priority === 1 && Boolean(evidenceKey),
      subscriptionId,
      caseId,
      workflowTitle,
    };
    candidates.push({
      signal,
      kind: workspace.kind,
      priority: reading.priority,
      magnitude: reading.magnitude ?? 0,
      late: pastDue(signal.dueAt, asOf),
      provenance: evidenceKey ?? signal.key,
      sourceOnlyDispatchOutcome: reading.sourceOnlyDispatchOutcome,
    });
  }

  if (!stale) {
    for (const record of workspace.domain?.records ?? []) {
      const entry = record.native_case_id
        ? cases.get(record.native_case_id)
        : undefined;
      if (record.native_case_id) cases.delete(record.native_case_id);
      const support = record.source_refs.filter(
        (item) => item.evidence_id && item.row_numbers.length,
      );
      if (!record.in_current_cohort || !support.length) {
        if (record.native_case_id || record.in_current_cohort) {
          include(
            missingRecord(workspace.kind, record.reason),
            record.id,
            record.key,
            entry,
          );
        }
        continue;
      }
      const facts = readRecord(
        workspace,
        record,
        Boolean(record.native_case_id),
      );
      if (!facts) continue;
      // Identical original rows at the same revision can appear in overlapping
      // subscriptions. Keep one exact route on the agenda without combining totals.
      const refs = support
        .map((item) =>
          JSON.stringify([
            item.evidence_id,
            item.logical_revision,
            item.row_numbers,
          ]),
        )
        .sort();
      include(
        facts,
        record.id,
        record.key,
        entry,
        JSON.stringify([workspace.kind, record.key, refs]),
      );
    }
  }
  for (const entry of cases.values()) {
    if (entry.status === "verified") continue;
    const reading = missingRecord(workspace.kind);
    if (stale) {
      reading.headline = "Current position is unknown";
      reading.importance =
        "The saved case needs a fresh source check before its position can be confirmed.";
      reading.nextStep =
        "Open the workflow and check for refreshed source records.";
    }
    include(reading, entry.case_id, entry.key, entry);
  }
  return candidates;
}

export function buildMorningBrief(
  workspaces: StaffWorkspace[],
): MorningBriefFacts {
  const coverage: MorningBriefCoverage[] = [];
  const candidates: Candidate[] = [];
  const collections: {
    subscriptionId: string;
    reviewedOverdue: string | null;
    partial: boolean;
    largest: Candidate | null;
  }[] = [];
  for (const workspace of workspaces) {
    const subscriptionId = workspace.subscription_id;
    if (!subscriptionId || workspace.status !== "available") continue;
    const workflowTitle = workspaceWorkflowTitle(
      workspace.kind,
      workspace.management_delegation_available,
    );
    const stale = workspace.stale || workspace.coverage === "stale";
    const scope = describeCoverage(
      workspace,
      subscriptionId,
      workflowTitle,
      stale,
    );
    const issues = candidatesFor(
      workspace,
      subscriptionId,
      workflowTitle,
      stale,
    );
    coverage.push(scope);
    candidates.push(...issues);
    if (workspace.kind === "collections" && !stale) {
      const overdue = scope.snapshot.find(
        ({ key }) => key === "tracked-overdue-balance",
      );
      const largest = issues.reduce<Candidate | null>(
        (largest, item) =>
          item.priority >= 2 && item.magnitude > (largest?.magnitude ?? 0)
            ? item
            : largest,
        null,
      );
      collections.push({
        subscriptionId,
        reviewedOverdue: overdue?.value ?? null,
        partial:
          workspace.coverage !== "current" || !overdue || overdue.partial,
        largest,
      });
    }
  }

  const distinct = new Set<string>();
  const material: Candidate[] = [];
  const result: MorningBriefFacts = {
    agenda: [],
    followUps: [],
    outcomes: [],
    coverage,
    visibilityGap: null,
    cashHighlights: [],
  };
  let verifiedDispatch: MorningBriefSignal | undefined;
  for (const candidate of candidates.sort(ranking)) {
    if (distinct.has(candidate.provenance)) continue;
    distinct.add(candidate.provenance);
    if (candidate.sourceOnlyDispatchOutcome)
      verifiedDispatch ??= candidate.signal;
    else if (candidate.priority === 0) result.outcomes.push(candidate.signal);
    else if (candidate.priority >= 3) material.push(candidate);
    else result.followUps.push(candidate.signal);
  }
  if (verifiedDispatch) result.outcomes.push(verifiedDispatch);
  // Lead with the highest-ranked issue in each workflow before adding repeats.
  const represented = new Set<StaffWorkspace["kind"]>();
  const primary = material.filter(({ kind }) => {
    if (represented.has(kind)) return false;
    represented.add(kind);
    return true;
  });
  const agenda = new Set(
    [...primary, ...material.filter((item) => !primary.includes(item))].slice(
      0,
      5,
    ),
  );
  result.agenda = [...agenda].map(({ signal }) => signal);
  result.followUps.unshift(
    ...material.filter((item) => !agenda.has(item)).map(({ signal }) => signal),
  );
  result.visibilityGap =
    result.followUps.find(({ evidenceGap }) => evidenceGap) ?? null;
  const agendaSources = new Set(
    [...agenda].map(({ provenance }) => provenance),
  );
  result.cashHighlights = collections.flatMap(({ largest, ...scope }) => {
    const largestOutsideAgenda =
      largest && !agendaSources.has(largest.provenance) ? largest.signal : null;
    return scope.reviewedOverdue || largestOutsideAgenda
      ? [{ ...scope, largestOutsideAgenda }]
      : [];
  });
  return result;
}
