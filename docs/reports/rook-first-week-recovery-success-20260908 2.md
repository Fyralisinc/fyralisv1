# Rook first-week recovery completed — 2026-09-08

The recovered v3 pilot completed all36 records throughJuly8 and all four checkpoint questions.
Both assimilation batches completed; the second batch passed the previously failing history-reader
boundary and committed its changes without repair. This is a supplied-identity first-week pilot,
not full two-month qualification or Search-dependent QA proof.

## Provenance and budget

Recovery artifacts: artifacts/evaluation/rook-learning-live-recovery-v1/live-1c05600f1d1e.
Database: fyralis_rook_recovery_9ea6af105e14, cloned from original151112a1038d, not scripted proof.
Preflightf1975b5e5dc8; recovery-provenance.json records old/new runtime metadata and original hashes.
Success receiptea7397b3c194, checkpoint53f2f1aac236 dump. Earlier failed receipt/dump carried forward.
Final usage21 physical model attempts and39 embedding attempts, including original7/7; therefore
14 new model and32 new embedding attempts. Below48/128 caps. Final runtime fingerprint matches
frozen recovery metadata. Original source-run files match every recorded SHA256; original17 State
version rows and failed timeout row are preserved unchanged. Original database was never resumed.

## Recovery and live repair proof

Completed assimilation and seed1 replayed. Seed2 recovered via one new physical attempt using its
frozen logical second-round input. The failed attempt remains in the ledger and is counted. Previously
queued seeds completed. Five Learning seeds across both checkpoints completed as investigations,
each with one State-history Search; no synthesized belief was promoted. Six total investigations
include the original assimilation inquiry. Earlier Learning discovery output is reused, not recreated.

First batch retained17 entries after mixed-error repair with two explicit unbound-company withdrawals.
Second batch committed three additions and three revisions, yielding20 active entries and23 preserved
entry versions. There were no closures or silent removal of other first-batch entries.

## Semantic review of the changes

- Loom: retained the original41% balanced-synthetic compute-stage report, excluded ingest/network,
  and recorded mismatched decode/warm-up timing. It is not treated as a valid comparison; rerun remains
  pending, cache effect only suspected, skewed Juniper/crash recovery unmeasured.
- Relay/Tidal: retained SDK defect and correctly revised customer testing to say the old0.8.2
  environment did not test the patch; pinned/version-printing example still needed.
- Anchor/Harbor: updated missing-input status after Priya supplied reset sequence and Hana accepted
  receiving theJuly9 rerun. Explicitly retained that Anchor recovery itself is not yet accepted.
- Lens: added collector gap14:02–14:07 as missing input rather than engine processing lag.
- Quarry: added incomplete measurement review with missing tier/command and reviewer not accepted.
- Harbor: preserved250ms/2sec/zero-duplicate gates and unresolved manifest/acceptance dependencies.
  Deletion ambiguity, qualified responsibilities and other unchanged first-batch facts remain.

Q001-Q004 pass manual review against required/forbidden meanings. All four replay call-free.
Q004 rejects validated speedup/Harbor suitability conclusions. Each answer cites released Evidence;
all used zero QA Evidence Search calls. This proves these bounded answers, not retrieval under scarce
initial context. Deterministic candidate truncation is disclosed in Q002/Q004 coverage statements.
No later ownership transition or postJuly8 result is claimed tested. Two18-member batches do not
prove the true20-member production batch gate. Automatic identity resolution remains disabled.

## Lifecycle and remaining limitations

Added only recovery clone, copied receipts with explicit provenance, final review/state snapshots
and outcome documentation. Runtime/schema/migration/source bytes unchanged during run; no cleanup.
Journey/TODO/plan updated. No new architecture decision or reusable lesson beyond the established
retry/version contracts. Company/other-author bindings, assimilation frozen-clock recovery,
Search-dependent QA and longer longitudinal coverage remain open. No scope expansion performed.
