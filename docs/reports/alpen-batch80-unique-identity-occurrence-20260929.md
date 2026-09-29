# Alpen batch 80: unique identity mention with a mistaken occurrence

2026-09-29. V15 completed batch 79 with one physical call and exact 14/14
route publication. Batch 80's first call took 405.734 seconds and then the
one-call guard stopped before a repair call. All 12 batch-80 routes remain
pending in V15. Feedback named one identity mention locator: occurrence 2 was
absent from its selected passage. The selected passage has one exact
whole-token match; the entire delivered source has the same sole match.

The shared identity locator now uses that match when a supplied occurrence is
out of range and the full delivered source has only one occurrence inside the
selected passage. Other locator failures keep their existing rejection. The
saved batch-80 locator returns the same raw source span. The atomic validator
and passage suites, scoped Ruff and diff checks pass. This is a mechanical
correction; no model answers were reviewed.

The full saved-proposal replay on an isolated V16 database remains the
publication gate. V15 and all earlier bundles, databases and receipts are
preserved. No schema, migration, configuration, public API, persistence
writer or temporary compatibility path changed. No cleanup was deferred.
