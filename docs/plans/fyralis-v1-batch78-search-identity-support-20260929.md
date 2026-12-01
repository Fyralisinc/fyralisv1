# Resolve issued Search Evidence handles in identity support

2026-09-29. V14 completed batch 77 in one call and exact 19/19 route
publication. Batch 78 stopped before a second call with 20 routes pending.
The first response used a Search-issued Evidence handle as an identity support
`evidence_id`. The Search result supplied the mapping from that handle to its
canonical Evidence ID, but shared identity admission checked the raw handle
against canonical IDs and rejected the proposal. The repair feedback had no
row target, so the runner selected a full proposal call.

## Executable correction

At the shared identity application boundary, convert an Evidence handle to
its canonical ID only when that exact handle was issued by the current frozen
batch, initial source context or recorded Search replay. Keep unknown handles
and unknown IDs subject to the existing rejection. This lets the saved first
proposal validate without another model call and covers later batches using
the same issued-handle form.

## Lifecycle and gate

- Modify: shared identity support binding, focused tests, current-position and
  closeout records.
- Supersede: the implicit requirement that model-facing Search support always
  be copied as a canonical ID despite its visible Evidence handle.
- Preserve: source authorization, quote and support validation, the one-call
  stop rule, frozen source membership, all V04-V14 databases and receipts,
  schemas, migrations and public contracts.
- No new configuration, persistence writer, schema, migration, public API,
  feature flag or compatibility path. The old raw-handle rejection is retired
  only for exactly issued handles; unissued references remain rejected.

Gate: focused tests and lint, merge to local main, then revalidate V14's saved
first proposal on an isolated V15 clone with zero model calls for batch 78.
Future batches keep a one-call stop rule. Exact route publication is mechanical
proof only; model answers remain unreviewed.

## Gate result

The focused support regression and current atomic validator suite, scoped
Ruff and diff checks passed. Ten unrelated legacy identity tests still fail
because that file uses the old runner constructor. Local main commit
`f9aa547d` supplied V15's frozen runtime. V15 revalidated the saved batch-78
proposal with zero provider calls, completed in 54.808 seconds and published
exactly 20/20 routes, then advanced to batch 79. V14 and earlier failed
artifacts remain preserved. See the
[report](../reports/alpen-batch78-search-identity-support-20260929.md).
