# Alpen recovery cycle improvements

The run and monitor remain paused at V61 batch 153. This work improves diagnosis
and provider-free qualification; it does not authorize another live batch.

## Executable core and lifecycle

- Add a redacted provider error in foundation, shared by adapters and State.
  Preserve the OpenAI error's public name. Carry safe provider status through State
  preparation instead of replacing it with an unqualified availability error.
- Replace the unfinished unconditional embedding retry with explicit bounded
  attempts and per-attempt diagnostics. Default to one attempt for existing
  experiments with physical call budgets; an authorized continuation may select
  three. Retry only HTTP 408/409/429/5xx or network failures. Keep permanent and
  malformed-response failures immediate, and log every physical attempt.
- Modify State routing so every direct root, including the configured company
  fallback, can supply its existing State without an exact name in the signal.
  Preserve all write-scope and access checks. Correct the stale test that treats
  Search discovery as write permission.
- Add a small read-only recovery timeline command over metadata receipts, and
  order focused provider-free boundary tests before the existing required gate.
  Keep saved proposal/review replay and full admission checks. Do not copy or
  inspect semantic answers for this timing report.
- No schema, migration, cache model identity, prompt, model, database, frozen
  membership, or automation schedule changes. No new worker or clone. Preserve
  all failed bundles, databases, receipts and historical plans. No temporary
  compatibility path or deferred cleanup is introduced.

## Proof

First reproduce the direct-root omission and test failure classification/retries
with mocked HTTP. Then test real State embedding cache/error propagation and
existing cross-tool lookup/repair transitions. Run the required assimilation
integration/static gate only after focused checks pass, stopping on the first
failure. Replay a saved local repair through the existing patch boundary without
inference. Report test and analysis timing independently from live batch speed;
no live recovery speedup can be claimed while the run is paused.

## Authorized follow-through: detection and recovery tooling

Add a repository-owned Alpen worker and recovery CLI, exact-worker tests, and a
manifest-driven saved-repair replay suite. The worker replaces hand-edited copies
for future continuations only; all frozen workers and receipts remain evidence.
The CLI prepares an isolated unchanged-data clone only on an explicit command;
this implementation session keeps V61 and its monitor paused and does not invoke
preparation or launch against Alpen. Preparation checks active processes, disk,
complete/pending route sets, frozen membership, committed code and proof hashes.
Saved responses require explicit replay selection and validation, never automatic
semantic acceptance. Notifications use a local desktop exit notification and a
durable event; no external messaging integration or new scheduler is introduced.
Tests substitute HTTP/CLI boundaries and use disposable PostgreSQL databases.
No product schemas, migrations, permissions, prompts, model or runtime recovery
semantics change. Retire manual per-run worker editing for future runs; retain
existing product admission, localized patching and transactional replay paths.

## V62 frozen-resource regression: lifecycle before implementation

The authorized batch-153 canary stopped in preparation with zero semantic calls:
the freezer copied Python/SQL but omitted the signal catalog Markdown. It also
omitted the migration JSON manifest. Change the inventory to include package and
migration data, retire the Python/SQL-only filter, and add a subprocess resource
smoke check against the copied runtime before any database clone or live spend.
Change recovery tests to exercise the actual copied package in a fresh process,
rather than relying on imports from the developer checkout. Preserve V62 and all
earlier databases, frozen files, proof and receipts. No product contracts, schemas,
migrations, model settings, prompts or canonical data change. No compatibility
path or delayed cleanup is needed. Keep the run and monitor stopped after this
qualification failure; the conditional five-batch run has not been reached.
