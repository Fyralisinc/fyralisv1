# Goal reconciliation implementation and proof — 2026-10-13

The user requested the complete Goal counterpart to Object maintenance: consolidate fragmented
pursuits, connect previously unrelated Objects/State/Evidence and keep Goal assessment current as
evidence changes. Implementation is local. No paid model calls, company migrations, paused-run
continuations, production activation or Object identity merge/cadence changes were performed.

## Requirement → runtime paths → proof

| Requirement | Implemented paths | Executed proof |
| --- | --- | --- |
| Discover duplicate pursuits without forcing uncertainty into a merge | `semantic_loop/goal_review.py`, native Codex search/read/submit tools, `app/goal_review_material.py` | Exact-quote rejection → original-source expansion → corrected acknowledgment through the actual MCP SDK; related/distinct/unresolved outputs, owner/standing guards, search budget and required uncertainty |
| Find missing connections and assess new reality | `app/goal_review.py` → existing Goal Gap watches/queue → `goal_gap_worker.py`, `goal_gaps.py`, Question answering | An initially unlinked Zircon Object/State enters the Atlas Goal context; assessment marks certificate satisfied; corrective original Evidence and revised State invalidate the old assessment and produce unsatisfied; Goal intent/version remain unchanged |
| Preserve complete authorization | Review material checks, connection reads and frozen Question context inputs | Uncited document input is revoked: cached connection and assessment are hidden and merge/replay denied; a clean new review publishes a readable replacement. A different Principal receives no other scope's connections |
| Govern consolidation and retain continuity | `app/goal_consolidation.py`, existing Goal writer/journal, current Goal graph projection | Separate grant required; canonical source closes as superseded, survivor retains outcome and unions support; graph cycle rejection followed by explicit graph correction completes; active dependencies survive; historical stored endpoints remain unchanged; explicit REOPEN restores the source pursuit |
| Recover without repeating inference | Durable submitted review, pending scope, deterministic canonical Goal command | Fault after acknowledgment → recovery without another model call; fault after review publication → consolidation recovery; exact replay; stale Goal rejection followed by a fresh review completes |
| Keep recurring work bounded and usable | Shared Goal review scope in Learning and Goal Gap worker; `run_current.py` watch loop | Eight-Goal cap, two rotating anchors, inaccessible 128-Goal prefix advances without inference, later authorized Goal is reviewed, idle polling makes no model call, zero refresh budget skips review; CLI preserves poll/usage receipts and stops on required attention |
| Expose connections and canonical continuation | Product Goal Focus, `GoalBrief`, Goal orientation `goal-v2` | Backend projections/contracts, TypeScript check, static bundle and actual browser source/survivor button interactions |

Goal conditions are assessed by the existing authorized QA/Search path. A connection is a dated
lead and does not itself establish progress, achievement, a blocker or intent. New processing
coverage can make the prior released assessment unavailable before reassessment; this is retained
and tested. Full input Evidence/Object watches survive assessment publication, so later changes
continue to invalidate the Goal view. Historical Next/Outcome/assessment version pins are retained.

## Lifecycle and changed surfaces

- Added one bounded review core, an authorized material reader, durable review/connection service
  and consolidation application operation. SQL `semantic_runs/089_goal_reconciliation.sql` adds
  only review scopes, receipts and connections; the migration manifest includes it.
- Modified composition, server-owned review/consolidation owner permissions, existing worker
  invocation, native tools, CLI, authorized Goal/graph reads, Question input authorization and the
  Goal brief. One shared cursor/lock governs review from either worker entry point.
- Superseded current Goal orientation `goal-v1` with `goal-v2`, including runtime, shared identity
  composition, CLI, current qualification metadata and tests. Gap capture becomes `goal-gap-v4`;
  the existing condition-answer contract is preserved. Public schemas were refreshed without
  removing any exported contract.
- Removed no historical SQL, Goal/State/Evidence rows, source artifact, failed receipt or accepted
  work pin. Removed stale current contract markers; no second writer, standalone scheduler,
  temporary feature flag, dual-write path or dependency package was introduced.
- Preserved Assimilation authority, original sources, explicit reopening, research admission,
  server-owned permissions, inference allowances and human pauses. Existing Object review is
  unchanged. Default permission is denied; deployment requires the normal migration and explicit
  owner grants. There is no postponed compatibility-removal task.
- Updated current/journey, the architectural decision, the derivation/recovery lesson and the
  resumed Goal work entry in TODO. The unrelated shared-checkout work is preserved.

## Operation

Use the existing budgeted `scripts/run_current.py` host against a deliberately selected target.
`refresh-gaps --watch` now runs the existing Goal worker repeatedly. With
`--review-goal-owner-object-id OWNER` and `--gap-owner-object-id OWNER`, it also runs bounded Goal
review and drains assessment work. The Learning polling command with the same grants also drains
the existing Goal worker. Both entry points share the review cursor and inference ledger.
`--consolidate-goal-owner-object-id OWNER` is an additional explicit authority grant for automatic
supported duplicate nominations; review authority alone does not permit merging.

`review-goals --review-command-id COMMAND` records/replays an explicit review.
`consolidate-goals --review-id REVIEW --goal-pair P1 --survivor-goal-id GOAL` applies one supported
nomination under that separate authority. Preserve the ordinary tenant/Principal/compartment,
receipt directory and explicit live-budget arguments. Running these commands on company data is
not part of this implementation proof. Unknown or failed review outcomes need attention and a
new explicit command within the existing allowance; acknowledged effects recover idempotently.

## Evidence and limits

Receipts are under `artifacts/goal-reconciliation-20261013/`. The final check results are recorded
in `proof.json`, `verified-tests.log` and `verified.xml`; typing, lint and browser receipts are
alongside them. The final combined run passes **314 checks**. All semantic responses in automated
tests are injected. Native SDK transport is
real, PostgreSQL publication is real and test databases are isolated; this is not live-model
semantic quality, company-wide duplicate recall, production latency or production operation.

Preserve failed checks: strict Python tuple validation was corrected to the native JSON boundary;
borrowed readers were corrected to respect the owning write transaction; content-only connection
deduplication failed clean recovery after revocation and now includes full derivation identity.
Existing regression assertions for the bootstrap plus explicit State Search and the shared
Learning retrieval instance were stale and now check actual active wiring. A collection-order
dependent Goal fixture now uses explicit import. The recurring CLI's action guard was updated and
the corrected watch path was executed.

The host intermittently stalled reading workspace files. Tests use an exact-byte local SQL copy,
verified against the original migration-set digest and per-file hashes. A combined run also
crashed while the CPython diagnostic thread was dumping a stack; its log and native sample are
preserved. The final run removes only the temporary diagnostic timer, retaining the same driver,
runtime code, migration bytes and assertions. That retry is not proof the host failure is fixed.
Vitest fork/thread workers timed out before running tests; browser interaction and bundling checks
are separate evidence, not a Vitest pass. TypeScript `tsc -b` completed with exit code zero.
The isolated browser check verifies dispatch of the expected source and surviving Goal IDs; it
does not exercise a deployed product server. Its temporary local HTTP server has been stopped.
At closeout, failed diagnostic process PID 29656 remains in macOS uninterruptible state despite
SIGKILL, with zero CPU and no network sockets. Its saved native sample is the cleanup handoff;
no other processes or system settings were changed to force recovery.

![Verified connection source and surviving Goal controls](../../artifacts/goal-reconciliation-20261013/ui-check.jpg)
