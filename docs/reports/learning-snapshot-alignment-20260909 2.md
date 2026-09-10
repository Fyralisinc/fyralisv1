# Learning snapshot alignment repair

The failed Rook job selected observed State through sequence91, but froze Retrieval time at
2026-07-24T23:59:59Z from the lagging worker checkpoint clock. Its three selected source versions
(learning sequences87,88,89) formed at2026-07-28T16:40:00Z. Their Object/Evidence/State sequence
bounds all passed; only the time predicate rejected them. The records were present, not deleted.

New job claims now capture the maximum formation time alongside the observed watermark under the
existing frontier lock. Their snapshot time is the later of that timestamp and the original
Retrieval snapshot time. All canonical cutoffs and the observed watermark remain fixed. The aligned
snapshot is stored once and reused on restart. The caller clock is not mutated. This fixes the
lagging-clock defect without removing historical visibility checks or changing scheduling.

Verification: eight PostgreSQL worker tests pass, including a new four-day-lag regression that
completes discovery, seed execution and history Search after restart. Existing cadence, fallback,
concurrent-worker exclusion, real ingestion and failure-durability tests pass. Ruff and focused
mypy pass. A read-only check against the actual failed Rook job reproduces its original rejection
and loads all three source versions with the aligned time, without provider calls or DB writes.
One initial suite attempt lacked an untracked corpus fixture in the isolated checkout; the retained
fixture was linked and the full eight-test suite rerun successfully.

Runtime code change: src/fyralis/app/learning_worker.py only. Test change:
tests/app/test_background_learning.py. No public API/contracts, schemas, migrations, provider
prompts, scope permissions, cadence or configuration defaults changed. Application composition and
worker consumers continue using the same API. No compatibility path or obsolete producer remains.
Historical failed jobs, seeds, snapshots and receipts are preserved. The previously failed job is
not rewritten, retried under its old identity, or reclassified as successful.

Activation: separate checkout/branch codex/learning-snapshot-alignment. The old independent Rook
worker was stopped only after acquiring its advisory lock, proving no pass was in flight. Worker-v3
in the demo artifacts imports the fixed checkout; mandatory ingestion retains its frozen original
code and continues uninterrupted. Existing provider-call counts are restored. The evaluation
transport retries only CodexCliTimeout, at most twice, within its existing call cap and with separate
attempt records. This is an evaluation adapter change, not a new production retry policy.

New-job live semantic completion is not yet established. Existing failed-job recovery and the full
company run's semantic quality must not be inferred from the provider-free/source-loading proofs.
