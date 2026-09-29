# Resolve a mistaken occurrence when the delivered source has one exact mention

2026-09-29. V15 completed batch 79 in one physical call and exact 14/14 route
publication. Batch 80 stopped before a second call. Its single identity locator
rejection selected occurrence 2 in an issued passage. The selected passage and
the entire delivered source each contain exactly one whole-token match; the
model supplied a mistaken ordinal for an otherwise unique source location.

## Executable correction

When an occurrence exceeds the number of matches in its selected issued
passage, use the selected passage's exact match only if it is also the sole
whole-token match across the delivered source range. Preserve rejection for
absent, repeated, conflicting, unissued or changed source locations. Keep the
existing passage, support, identity and joint admission checks.

## Lifecycle and gate

- Modify: shared identity locator, focused tests, current-position and
  closeout records.
- Supersede: rejecting a wrong ordinal even when the issued source fixes one
  unambiguous occurrence.
- Preserve: the native prompt and schema, Evidence authority, all V04–V15
  bundles/databases/receipts, frozen membership and one-call stop rule.
- Add no configuration, schema, migration, public API, persistence writer,
  feature flag or temporary compatibility path. No cleanup is deferred.

Gate: focused tests and lint, merge to local main, then replay V15's saved
batch-80 proposal on an isolated V16 clone with provider calls forbidden for
that batch. Future batches permit one call and stop before repair. Route
publication is mechanical proof; model answers are not reviewed.

## Gate result

Focused atomic and passage suites, scoped Ruff, diff check and saved-locator
revalidation passed. Commit `45f9f75f` was merged to local main and frozen into
V16. The isolated V16 replay completed batch 80 in 53.220 seconds with zero
provider calls and exact 12/12 route publication, then advanced to batch 81.
V04–V15 evidence remains preserved. No answer quality was reviewed.
