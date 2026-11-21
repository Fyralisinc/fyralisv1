# Scoped synthetic trial admission — 2026-11-16

Requirement: admit the one approved synthetic unsuccessful-attempt trial using current native
proof of its actual lifecycle, without requiring an unrelated full regression run. Missing/stale
evidence must still block before construction/contact. Proof supplies no spending authority.

Smallest change: add one scenario-specific proof consumer and wrapper around the unchanged
`scripts.goal_work_trial.run_trial`. Keep the full regression issuer/consumer and company-host
defaults unchanged. Wire only the new trial artifact entry, transport callbacks and finalizer to
the scoped consumer. No alternate business executor, schema, migration, frontend or runtime flag.

Acceptance gates:

1. Capture the existing paid-entry rejection of the focused receipt (already saved), then prove
   current native evidence can satisfy the explicit synthetic scenario while the full-regression
   consumer continues rejecting a scoped receipt.
2. Reuse the 58 native lifecycle and 21 source/context checks only if every original source hash
   still matches. The only allowed additions are the admission module/tests and the process-owned
   trial-host module/tests; each requires fresh controls covering its lifecycle.
   Verify the original JUnit hashes, complete successful cases and required scenario handoffs.
   No old code changes, missing case, source drift or failed/skipped evidence is waived.
3. Fresh small controls cover missing/failed/stale/foreign/tampered/wrong-scope proof, invalid
   lifecycle evidence, bounded native correction/completion evidence and authority rechecking
   before entry and each phase. Bind their receipts to the exact current source.
4. Execute the actual installed-CLI loopback preflight, verify exact entry/source/binary pins and
   unapproved dispatch denial, then execute only with the already approved 40/1,500s/32 budget.
   Check each native handoff immediately and stop at its first unresolved failure.

Lifecycle inventory: add two source/test files and a versioned scoped proof. Modify only current
trial artifact wiring; preserve its original prepared entry snapshots and receipts. Retire the
current trial's dependency on the full-regression profile, not the full regression suite itself.
Company-host consumers and older closed/held trials keep their existing checks. All authorizations,
budgets, usage holds, human pauses, fixture cleanup and source provenance remain in force.

Do not run the 422-case suite or repeat matching native lifecycle tests. Reused mechanics are not
new autonomous qualification. Update the current/journey and material decision/lesson records;
preserve any failed trial checkpoint and close unused capacity rather than refilling it.

## 2026-11-16 — Offline Search-continuation followup

The captured failure was the trial's short-lived awake helper, not an invalid Next Search. Own
the helper in the real long-lived paid process, verify its specific PID at startup/contact, and
persist typed host-denial diagnostics. The focused gate is captured native Search continuation,
valid Next/stored replay and identified stop on helper loss. No model spending or broader suite.
The original closed entry stays frozen; a versioned repaired entry uses the shared host scope.
[Exact exception, repair and cleanup](../reports/goal-next-search-replay-20261116.md).

## 2026-11-16 — Authorized same-Goal continuation complete

Use the remaining23-request capacity in a new native successor, capped at900s/24 tools, retaining
17 prior charges and the closed original pool. Current host/admission controls and zero-contact
restart/CLI/entry checks precede dispatch. Actual-model continuation passes in11 requests/5 tools,
with18→18→0, canonical closure and cold read. Unused capacity closed; completed DB retired.
[Executed acceptance and remaining limits](../reports/goal-work-fixed-host-continuation-20261116.md).
