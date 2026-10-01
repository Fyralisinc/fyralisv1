# Batched provisional resolve and read

## Executable core and lifecycle

Add a native batched resolve-and-read tool using the existing source-scoped identity
wire schema. Validate/apply a complete tentative identity plan in a short rollback-only
transaction, prepare context once, return only the provider's existing context delta,
and retain the plan/preparation in memory. No canonical identity/State/Goal/route writes
survive the tool. Final publication reapplies the exact plan and may reuse preparation
only when its input signature, canonical read stamp, resulting snapshot and identity
result match. Canonical access/version/write checks still run. Recovery keeps the
identity intent and delivered review handles, not an authorization cache.

Modify native provider/MCP wiring, prompt, batch session, and database read helpers.
Use independent candidate reads concurrently under one exported read snapshot; keep
reads depending on uncommitted identity together in their transaction. Batch context
preparation remains one operation across all proposed Objects. No background workers,
model change, schema migration, feature flag or second canonical write architecture.
Existing lookup remains for finding candidates; resolve-and-read supplies the selected
identity context. The ordinary/staged provider and saved-proposal recovery paths stay.

The read stamp conservatively covers tenant canonical rows in Evidence, Objects,
Memory and semantic_runs; derived retrieval caches and workflow bookkeeping do not
supply authority. It fingerprints row versions rather than trusting only max counters
(which can miss an update or late commit). Cache misses reconstruct through the existing
path; they never authorize stale prepared data. No on-disk authorization cache.

## Gates

Unit tests: tool schema, deltas, batched selection, unchanged intent and input invalidation.
Integration: no durable effects from preview, multiple Objects, new/existing identity,
changed intent, changed State/access, rollback and replay, snapshot-consistent concurrent
candidate reads, and exact publication parity. Focused gates then composed tests and
static checks must pass before one isolated live Alpen batch 126 with gpt-6-sol/high,
one physical call, stop on rejection/repair, no broad continuation. Preserve every
prior database, receipt and failed experiment. Measure complete latency including the
earlier tool work; moving work is not a demonstrated whole-batch speedup.

## Gate outcome

535 distinct tests and configured static checks passed. The one live batch 126 stopped
on an Evidence-read range rejection before exercising provisional resolve-and-read;
no repair ran, 17/17 routes remain pending, and the worker exited. Preserve the failed
V36 bundle. Live reuse and total latency improvement are not established; see report.
