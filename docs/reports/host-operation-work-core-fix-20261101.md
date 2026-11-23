# Host operation work repair — 2026-11-01

The four measured host-work defects are repaired on `codex/fyralis-consolidated-20261030`.
Independent lanes shared this checkout; no new branch, company copy, model call or active app
upgrade was made. This report separates exact work/output checks from observed timings and live
qualification. The old public app PID 22631 remains running on its frozen release.

## Requirement and affected paths

Delivery progress must retain unchanged preparation; independent questions must share common
reads; fresh inquiry authorization and watch registration must operate on sets. Each row/query
retains its own result, budgets and authority. Model waits, governing selections, canonical changes,
publication and recovery still cross their existing freshness boundaries.

| Measured failure | Changed owner and consumers | Retained boundary |
| --- | --- | --- |
| Delivered inquiry IDs forced full State/history preparation again on every Source page | `_BatchSession.lookup_investigations` request/recovery → `SemanticLoop.advance_identity_context` → State/history preparation → admission/publication/replay | Only monotone delivered-ID additions are compatible. Inquiry selections and other governing fields remain exact; canonical revision/failure invalidation and fresh source rights remain. |
| Native Search called scalar State discovery for each question | `SemanticLoop._search` → `ObjectLocalStateStore.search_many` / PostgreSQL reader → ordered merge/hydration → full Question receipt, Answer and Goal release/replay | Per-question order, limits and results remain. Product passes its existing embedding-disabled policy to the batch reader; original-only Product still excludes State discovery. Other callers retain default embedding behavior. |
| Inquiry lookup reauthorized each candidate separately; opening validation repeated every page | `PostgresInvestigationStore.activate`, `read_for_question`, `search_open`, `read_current`, `validate_opening` → fresh union Evidence/Object checks → per-row filtering/ranking | Every row still requires its complete support and input Objects. Current additionally checks focus; frozen reads require current and cutoff visibility. Mutation-side predicates and Learning's direct readers remain. |
| Gap publication attempted one INSERT for every explicit watch in both phases | Gap pre-registration → `_add_watches` → source augmentation → catch-up → publication replacement → supporting-inquiry registration → Next/saved reads | Both phases, source-derived keys, newly inserted RETURNING keys, lock order/isolation, snapshots, late/lower commits, catch-up limits, CAS and atomic rollback remain. |

The fix uses existing operation ownership and existing set readers. There is no persistent cache,
new schema/migration, configuration, UI, worker, provider, reviewer or automatic recovery policy.
The internal batch reader gains the scalar reader's existing optional embedding policy argument.

## Executed proof

Receipts are in
`~/.local/share/fyralis/qualifications/pilot-host-work-core-fix-20261101-01/`.
Original investigation and failed attempts remain in their versioned directories.

- Source's actual MCP pagination retains one cold preparation and history load across three pages;
  explicit inquiry reuse publishes State/Goal/inquiry changes. Both ordinary publication and
  transaction rollback/recovery pass, with fresh withdrawal/restoration and provider-free replay.
  Restoring the old delivery equality guard fails the new work bound.
- Fresh inquiry tests compare exact old predicate rankings/pages and check current/frozen document
  grants, private/missing support, focus distinctions, merged identity cutoffs, explicit reuse,
  publication and replay. Across 104 authorized plus 1 private candidate, lookup/validation/question
  each execute 6 SQL statements, current 3 and activation 11. Mutation-side checks remain separate.
- Native Goal's four-question Search checks actual shared SQL, exact scalar/batch results, ordered
  hydration and complete uncited support through Gap→Next publication. Saved replay forbids
  rediscovery; descriptor change, source withdrawal and restoration exercise fresh authority.
- Product's native multi-query proof retains embedding policy and original-only exclusion through
  Answer publication and replay. Directly affected existing Goal/comparison/native-original spies
  are updated deliberately; scalar orientation budgets and all pinned assertions remain.
- Watch publication tests cover replacement, current/saved replay, explicit snapshot correction,
  conflicts, late/out-of-order commits, isolation, catch-up budgets, rollback and document privacy.
  Captured-old/new writer comparison uses exactly 2,134 synthetic explicit keys: cursor executions
  **2,142→9**, watch INSERTs **2,135→2**, explicit INSERTs **2,134→1**. All 2,140 committed keys and
  catch-up deliveries match. Synthetic writer observation is 0.1741s → 0.0988s; it does not explain
  the entire historical 39.402s company callback.
- Existing native HTTP Ask→source→attributed report→Source processing→Goal reassessment succeeds
  with unknown→satisfied→unknown, lost acknowledgment recovery, source withdrawal/restoration,
  access/CSRF checks and actual fresh-process provider-free replay.

The named fail-fast gate is `make test-host-operation-work`. Current `test-current` already selects
these files. Consolidation preservation retains all 71 old guarantees and every pinned assertion;
199 reviewed whole-file witnesses and one changed observation body have explicit before/after
mappings. Existing Makefile gates are exact; the checker only gains the required new guarantee ID.
New work, authority and successful publication assertions are bound to a nonremovable guarantee.

## Same-data comparison

Read-only probes use the same pilot OID608569204, recorded Source lookup query and saved Goal
questions/snapshots. Mutation SQL and model/subprocess execution are forbidden. Source starts from
the saved post-commit session with empty delivered-ID bookkeeping and now 36 candidates; this is
an exact before/after comparison of the retained data, not an exact historical 33-candidate live run.
Profiles include instrumentation overhead and are individual observations, not latency percentiles.

Source wrapper pages improve **58.851→3.459s**, with exact initial-turn, all page and explicit
selection output digests. Delivery pages add **3 → 0 cold preparations**; the initial preparation and
governing selection still prepare independently. Direct fresh authorized pages improve
**5.462→1.552s** in total. Initial preparation 20.043 → 16.552s and explicit selection 21.550 → 17.483s
are observations, not claimed elimination of necessary preparation.

The two native saved Goal Searches improve **21.450→12.524s** (493 → 408 SQL), while their
unchanged backend remains **6.404→6.572s** (318 SQL both). Three inquiry-opening validations
improve **4.884→0.827s**, **860 → 18 SQL**. Both saved Search results and complete
**1,637 Evidence / 231 Object** input closures match. The company watch recorder emits
**4,271 single-row → 3 bulk explicit INSERTs**, with exact phase cardinalities and source augmentation
retained.

Final custody is recorded in the companion qualification receipts. No company publication was timed: synthetic writers prove actual transaction behavior; the recorded company
watch footprint proves emitted unconditional insertion counts only.

## Lifecycle, preservation and remaining gaps

Removed now: delivery-only cold rebuilds, repeated scalar common discovery in native/ordinary
Product Search, per-row read authorization scans/repeated admission paging, and single-watch INSERTs.
No dual path, temporary flag, compatibility adapter or new long-lived state is introduced. Scalar
Search remains for its independent callers; writer predicates and complete provenance are preserved.
Historical migrations, frozen runs, failed fixture/diagnostic receipts and all preexisting dirty
work remain. Plan, Current, Journey, Decisions and reusable Learnings record the actual change;
TODO needs no new deferral because no additional scope was agreed.

All owned empty native fixture databases are retired after exact-OID/idle checks; compact receipts
remain. Final verification finds all **81** owned empty fixtures absent and 45,555,511,296 bytes
free at that observation; the retained pilot has its active app consumer. The original Alpen database/pause, pilot's prior rows and post-trial counts, spent 4/8/6 call
allowances, branch and public process are rechecked at closeout. The active pilot copy remains for
its running app consumer. No new Alpen batch, automatic Learning/Work, browser or LLM reviewer runs.

Native scripted success is not new model behavior. The previous 80.007s Source / 88.504s Goal full-host
results remain historical observations; a complete repaired live operation has not been remeasured.
All call grants are exhausted. Company write latency under contention, live semantic reliability
and production operation remain unqualified. The earlier Goal artifact-relationship/source-review
finding is outside this host-work repair; no claim of fully ready pilot or eradication of all
possible latency defects is made.
