# Revert the Goal read-interface experiment — 2026-10-30

Later correction: the assistant misunderstood the request. The user wanted the next Learning cycle; the owned change has been reinstated without overwriting concurrent work. The rollback and tests below remain historical evidence.

At the user's request, undo only the owned Goal read-interface change. Ordinary reads retain the
previous existing deltas; full restore uses the prior `refresh=true` API. Remove the experimental
`view=changes|restore` argument/guidance and its matching test/manifest edits. No earlier
Assimilation/performance work, company data, old budget, pause or frozen runtime is rolled back.

Before undo, verify all eight affected code/test/consolidation files exactly match the saved
qualified04 snapshot and its known prior HEAD2a57424. Preserve the forward diff, then reverse only
those owned hunks. All eight files initially match their prior bytes. Concurrent work subsequently
adds a stage-preflight helper elsewhere in `codex_cli.py`; preserve it. Both actual Goal reader
function bodies still exactly match the prior implementation.

Executed proof: three existing native cases pass—SDK ordinary-delta/Search/full-restore behavior,
native citation correction and Gap/Next publication, fresh-process cold replay, and interrupted
Next delivery. No model/company provider is used. The current consolidation check is **not green**:
concurrent Goal-grounding changes modify unrelated functions, fixtures and assertions before their
manifest review. Record that failure without repairing or resetting another chat's work. It is
not a passing global gate, and these three cases are not a broad reliability claim.

Historical native/live reports, failure traces, closed charges and all frozen runtimes remain
evidence. A code rollback cannot undo a completed charge; do not reopen/refund/reset the ledgers.
Protected-file hashes and exact-OID test-database retirement are recorded in the proof bundle.
No paid calls, original company database connections, workers, APIs or paused-run resumption.

Update Current/Journey and append the decision superseding the earlier API choice. Mark the
implementation plan/report as historical and reverted; keep the larger conversation-split design
deferred. No migration/config/frontend/compatibility subsystem or outstanding owned-copy cleanup
is introduced. The existing lesson about native versus live cost proof already records the
experiment's result, so no additional Learnings edit is needed.

[Owned patch, exact-boundary and native proof](../../artifacts/goal-read-deltas-revert-20261030/).
