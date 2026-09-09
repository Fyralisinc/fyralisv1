# Rook integration of the independent Learning worker

Authorized 2026-09-09: merge `codex/background-learning-five-batches` into the active Rook demo
branch, then run the 18-record pilot. The user explicitly set aside the legacy-entry preservation
issue; retain its failure receipts and do not use it to block this pilot.

Source branch: `1eaf0d1b075f488444b66f47bf69f6eb3f189747`. The demo's uncommitted source, fixtures,
tests and documentation were first preserved in commit `3193b2d9`, with an additional source archive
and patch in `artifacts/evaluation/rook-background-merge-v1/`. Historical artifacts stay in place.

## Lifecycle and merge resolution

- Add the branch's independent five-batch worker, composed application field, standalone CLI,
  scheduling migration and concurrency/restart tests.
- Merge observed-State cutoffs and stale-publication checks with the demo's existing author
  authority and Learning inquiry/quote repairs; do not replace one branch's semantics with the other.
- Remove the Rook driver's inline Learning preparation/drain and its ingestion-owned Learning cap.
  Remove the superseded `prepare_frontier` handoff helper and its now-obsolete test. Completed batch
  receipts are the durable scheduling obligation; no second obligation journal is maintained.
- Preserve the branch's explicitly named synchronous `run_learning_checkpoint` for historical
  qualification only. Neither production ingestion nor the Rook driver calls it.
- Preserve both historical migration 034 files unchanged. Migration identity is the full relative
  path, not the numerical prefix. Add 035 to persist the existing caller-supplied company fallback
  in the worker job; a restarted worker uses the frozen owner. The standalone CLI exposes that
  existing selection through `--fallback-owner-object-id`.
- Expose the existing scope/digest helpers through public packages for the worker consumer; no
  alternate hashing or access-scope algorithm is introduced.
- Configuration: keep the fixed five-batch cadence and no tail flush. Preserve source and semantic
  budgets. Learning provider execution belongs to a separate process. The 18-record pilot is one
  batch and must produce zero Learning model calls; this cannot qualify live Learning synthesis.
- Tests: run focused migration, worker cadence/concurrency/restart, company fallback, author,
  inquiry repair, and Rook runner checks. No broad historical regression sweep.
- Preserve all old receipts, databases, migrations, prompt experiments, fixtures and main. No
  automatic identity resolution, legacy-State repartitioning, temporary scheduling flag or dual
  automatic Learning path is introduced.

## Pilot

Use a fresh database and the first 18 supplied-identity records through July 3. Run Q001–Q003 through
ordinary answering with replay checks. Cap mandatory model calls at 20 and embedding requests at 32.
Inspect the worker independently afterward: one completed batch should return `not_due` without a
model call. Review staffing, deletion policy, Tidal, and quantitative qualifications separately from
runtime success. Noncritical wording findings do not stop ingestion. Record actual failures without
rewriting historical results.
