# Inquiry access repair and saved-prefix continuation

User authorization: repair the failed inquiry access boundary and resume live at the failure,
avoiding repeated live work. Preserve the original failed run/database and every prior receipt.

Add one derived state_access_compartments column via additive migration029, backfilled from
existing working-state Evidence. Keep immutable opening access/identity and creation replay
unchanged. Continuations and settlements monotonically accumulate basis restrictions atomically
with notes and closure reasons. All principal-facing inquiry readers (activation, Question,
Learning discovery/resumption) require both opening and accumulated State access. Full inquiry
visibility becomes conservatively restricted; no public/private note projections are introduced.
No model schema, prompt, registry, Evidence, State or Question contract change. Existing journal
snapshots remain immutable; new runs must not reuse a prior public snapshot containing the leak.
No compatibility flag or parallel runtime. Historical migrations and failed artifacts preserved.

Add focused private-continuation/closure/replay/read regressions and migration backfill proof.
Update the operational tenant export to retain the derived restriction where its column exists;
older immutable databases remain readable with their original export shape.
Add an evaluation-only saved-prefix replay path that verifies recorded requests before admitting
saved outputs. Reconstruct the prefix in a fresh disposable database without live calls, preserve
its provenance, then perform fresh live calls from Q5 onward. Any request mismatch stops before
live. Record reconstruction separately from new live qualification; do not count replay as fresh
model proof. Keep sol medium,180-second timeout,zero retries and128 total-call ceiling including
inherited physical calls. Persist actual restorable dumps at subsequent reviewed checkpoints.

Test core and reconstruction before committing and live dispatch. Stop on first decisive new
failure; check evidence before writing continue in a separate tool step. Finalize versioned
receipts, dump/hash manifests, report, journey, decision and TODO. No automatic second attempt.

Core and replay gate: 53 focused inquiry/Learning/workflow/evaluator tests pass, strict mypy for
both runtime modules passes. Exact saved25-call reconstruction through B5 writes succeeds with
zero live calls and unchanged State/batch identities; provider-free fresh Q5 context excludes
private date and marker. The old v1 corpus rebuild test fails on unchanged builder/fixture bytes;
it is unrelated to this repair and its frozen historical artifact is not rewritten.

## Closeout

Exact2c11158b preflight and fresh live Q5 passed;63 focused checks and strict typing for all three
runtime modules passed. Verified25-call prefix saved repeat live work. Five new calls ran: four
complete, one180-second Learning timeout. B6 retained a superseded active Project dependency after
Orbit rescheduling, so semantic stop was already set; timeout ended execution before review.
No retry or B7. Passed B5 and failure dump/cursor hashes verified, original artifacts unchanged,
three preparation DBs cleaned and live DB retained. See inquiry-access-resume report for exact
proof, lifecycle and follow-up boundary. This attempt is closed; full-story gate remains failed.
