# Background Learning after five completed Assimilation batches

Authorized 2026-09-09. Branch starts from main 4eded825, preserving the separate Rook checkout.

Core gate: five real completed batch receipts trigger one independent Learning worker pass;
Assimilation and QA perform no Learning model calls. A blocked/failed worker cannot block ingestion.
The worker consumes all accumulated batches when behind, keeps a durable receipt and frozen inputs,
and uses one PostgreSQL advisory lock per tenant/access scope to prevent duplicate workers.
Fewer than five trailing batches remain pending; no implicit tail flush or learning at every question.

Lifecycle inventory before implementation:
- Add one durable worker-job table/migration, application worker, CLI, and database-backed tests.
- Modify application composition and CompanyYear to remove inline automatic Learning calls.
- Modify Learning requests to carry an optional observed-State sequence cutoff; legacy explicit
  synchronous qualification remains supported as a named checkpoint method, not an automatic path.
- Add a publication freshness check under the same short Object locks used by State writers.
- Preserve hypothesis prompts, discovery bounds, admission rules, existing migrations, failed runs,
  receipts, source checkouts and supplied-identity/automatic-identity separation.
- Supersede automatic per-drain scheduling; remove its call sites and journal prerequisite.
- Configuration: fixed five-batch cadence, existing model/provider settings; no cadence flag,
  broker, daemon framework, second semantic architecture or automatic retry policy.
- Tests/proof: provider-free PostgreSQL cadence, isolation, restart, concurrent worker exclusion,
  frozen history, stale publication and ingestion overlap. No live semantic-quality claim.
- Docs: update journey, decisions and reusable concurrency lessons. Historical plans and proof
  artifacts remain historical; revise active evaluator assumptions where affected.

A separate process calls the composed worker. Ingestion completion is independent of Learning
completion. Explicit test checkpoints can inspect worker receipts and wait when learned results
are part of the test. Worker failures are durable failures, never silently reported as success.


## Closeout

Implemented and verified provider-free. The consumer inventory includes CompanyYear's three former
inline calls; application composition; the existing single-record job and batched receipt paths;
Learning discovery/history/Search/write/replay; scenario runners and their digest/proof consumers;
public request snapshots; migration count/replay tests; and documentation. Current E100 fingerprints
include the worker, migration and evaluation adapter. Hypothesis completion proof now counts actual
seed outcomes rather than claiming that independent calls were sent in one model batch.

Removed now: implicit per-drain Learning invocation and Learning-only ingestion-journal requirement.
Preserved deliberately: historical synchronous lifecycle qualification as a named explicit method,
existing journals/migrations/failed receipts, semantic bounds and separate Rook/main worktrees.
No temporary scheduling flag or automatic compatibility path remains. No new explicit deferral was
made, so the TODO ledger did not require a change. See the dated report for exact proof limits.
