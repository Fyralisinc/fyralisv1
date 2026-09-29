# Keep the first-call Investigation catalog complete at the observed backlog

2026-09-29. V16 completed batch 86 with exact 12/12 route publication, then
stopped before a repair call at batch 87. The first-call global Investigation
catalog contained no items because the authorized open backlog had 21 entries,
one above its 20-entry limit. The model proposed a new Investigation without
calling the scoped lookup requested by the incomplete-catalog prompt.
Canonical admission found 18 matching candidates and rejected the missing
review coverage. All 16 batch-87 routes remain pending in V16.

## Executable correction

Use the existing 50-item Investigation lookup page size for the first-call
catalog. At the observed 21-item backlog this delivers a complete catalog,
allowing the host to attach the deterministic scoped review IDs already shown
to the model. The model's novelty explanation or reuse choice and canonical
review remain unchanged. Above 50, the catalog remains incomplete and the
model must use scoped lookup; no review coverage is inferred from hidden
candidates.

## Lifecycle and gate

- Modify: first-call Investigation catalog limit, focused regression,
  current-position and closeout records.
- Supersede: the 20-item cap that withheld the whole 21-item catalog.
- Preserve: novelty and reuse judgment, canonical admission, scoped lookup,
  frozen batch membership, one-call stop rule and all V04–V16 evidence.
- Add no schema, migration, public API, persistence writer, configuration,
  feature flag or compatibility path. No cleanup is deferred.

Gate: focused tests and lint, merge to local main, then revalidate V16's saved
batch-87 proposal on an isolated V17 clone with provider calls forbidden for
that batch. Future batches permit one physical model call and stop before
repair. Publication is mechanical proof only; do not review model answers.

## Gate result

The focused catalog, atomic validator, inquiry lookup and provider contract
suites, scoped Ruff and diff checks passed. Commit `0991076a` was merged to
local main and frozen into V17. Its isolated saved-proposal replay completed
batch 87 in 62.224 seconds with zero provider calls and exact 16/16 route
publication, then advanced to batch 88. V04–V16 evidence remains preserved.
No answer quality was reviewed.
