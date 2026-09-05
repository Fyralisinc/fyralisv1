# Claim-fidelity v49: authorized 500-signal run

The user requested 500 signals directly after the scoped claim-fidelity repair. This authorizes
one new-version run instead of the proposed small cold/warm live assay. It does not authorize a
second attempt, fixture/prompt tuning, Learning, demo activation or a larger corpus.

Checkpoint the already-tested changes on `codex/recorded-run-demo` and reuse the unchanged
`scripts/run_assimilation_only_pilot_200.py --signals 500`. No preliminary live calls or heavy tests.
Use the same retained input as the previous run:
`fyralis-state42-scale-1000-artifacts/727efaf9/runs/live-20260901T232310Z/input`.
Its signal-file hash remains
`91bdabb8ca1651e115bc216e3b1b20008b930746caa66f4aaf7d0eec6db37477`.

Fresh database; 25 true width-20 batches; gpt-5.6-sol/medium; existing 480-second per-call timeout,
100,000-character prompt guard and 50-physical-call ceiling including repair/Search. Learning
disabled. Recompose through the existing persisted cursor every 100 records. Stop on failure or
cap; preserve failed artifacts. Keep input copies, model requests/responses, events, receipt,
export and database dump. Do not process the retained input tail beyond ordinal 500.

Semantic review must examine omitted relationships, source-specific certainty (especially the
feature-flag description), historical versus current ownership, materiality and noise. Compare
saved old/new outcomes read-only; this is not a new baseline run or statistically established
improvement. The repetitive known input cannot qualify the separately frozen v2 contrast set,
independent generalization, actual Search-dependent answers or production operation.

Lifecycle: add this scope note, one immutable run bundle and a separate review; update meaningful
learning records at closeout. No runtime, schema, prompt, fixture, provider default or UI changes
for this run. Preserve previous databases/receipts and original worktrees. Nothing retired or
deleted; no new compatibility or cleanup mechanism. Source tests from the implementation stand;
only diff/digest checks are needed before starting this unchanged runner.

## Closeout: stopped, not qualified

At `3bab7f9f`, `live-20260903T011959Z` ingested 300 signals, completing 1–260 and 281–300.
The 261–280 batch failed twice before any provider call: read-only reconstruction shows 25 related
State entries exceeding the loader's aggregate cap of 16, translated to object_state_context_changed.
All fourteen physical calls succeeded; no Learning/Search/model repairs. Wall time 704.876 seconds.
Failed receipt, export, dump and independent review are preserved; source/copy hashes match.
No rerun, limit change, prompt tuning or activation. Report: `docs/reports/claim-fidelity-500-20260903.md`.

## Subsequent authorization: runner-local 200,000-character budget

The user subsequently requested a 200,000-character cap. Change only the assimilation-only
200/500 runner's rendered-prompt budget and record its value in future receipts. Its inherited
100,000-character budget is superseded locally; the shared full-system runner and other consumers
remain unchanged. Add focused provider-free boundary checks and update the journey; no new
abstraction, configuration flag, schema, migration, prompt or UI change. Preserve historical
receipts and the settings above, which describe the failed run. Nothing is deleted and there is
no compatibility path to retire. The separate related-State 16-entry cap and its error handling
remain unchanged; this budget change does not resolve that failure or authorize another live run.

## Subsequent authorization: remove the aggregate related-State read cap

The user now also authorizes removing the sixteen-entry read cap. Delete only the aggregate
counter and its capacity exception in `PostgresObjectLocalStateStore.load_referenced_active`.
Return every matching visible active entry; do not truncate, partition, paginate or add a new
count setting. Keep exact-reference matching, direct-owner exclusion, tenant/access checks,
frozen snapshot filtering and affected-existing write scope. The separate per-Object sixteen-
mutation limit, Evidence bounds, batch write limits and existing rendered-prompt guards remain.

Lifecycle: modify the shared loader used by SemanticLoop and its regression tests; supersede
the obsolete reader-bound expectation, including the relevant historical plan/decision by an
explicit dated amendment. No response contract/schema, migration, prompt, provider default,
composition root, workflow classifier, UI or additional configuration change is needed. The
removed capacity exception can no longer be misclassified as a retryable snapshot conflict;
genuine ObjectLocalStateConflict handling remains. No compatibility path or deferred code cleanup.
Preserve all earlier run bundles, failed receipts, frozen assays and the original worktrees.

Validation: prove the old cap fails the new provider-free PostgreSQL regression, then verify
complete reads above sixteen (single owner and aggregate owners), exclusions, and the existing
runtime cross-owner mutation path without weakening its write limits. Run only focused tests,
targeted lint/type checks and diff checks; no heavy suite, live calls, run restart or demo activation.
Record the implementation and remaining live-qualification boundary in the learning records.
