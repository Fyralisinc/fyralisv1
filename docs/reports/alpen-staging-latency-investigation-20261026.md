# Why Alpen staging became slow — 2026-10-26

The strongest explanation is an **integration regression amplified by the newer staging design**.
The October 23 merge retained an older computational path and omitted already implemented context
reuse and discovery-before-hydration optimizations. Recent native staging then placed repeated
context preparation and transactional writer rehearsal inside the author's tool deadline. These
costs grow with accumulated company knowledge, although the proposed update itself is small.

This is a read-only investigation, not an implementation or successful live qualification. One
matched old/new context reconstruction has been measured; the whole timed-out stage has not been
replayed. Its exact remaining writer/restoration/lock/scheduling shares remain unmeasured.

## 1. The concrete regression and when it entered

Commit `a452a2f11f86d7e5dfadb9df09d60e85330c7be1` implemented guarded, transient prepared-context
reuse. The September 30 work also replaced `load_referenced_active` with owner discovery followed
by loading each owner's complete State once. These were real implementations with positive saved
context/turn parity measurements, not only plans. See the preserved
[four-step report](alpen-latency-four-steps-20260930.md) and
[historical measurements](../../artifacts/alpen-staging-latency-investigation-20261026/history.md).

The exact merge boundary is **`82b139f69dc5b6d281e2433537f5d8574b3c6188`, October 23,
01:35:45 PDT**, titled “Integrate main history with newer consolidated runtime taking precedence.”
Its second parent `18f3b0ec5fd8f91df29c671db9a2d0b0f60bb16c` contains the optimized paths; its first
parent `9a4a2a04596575e498c46ca939de313d6ee09bd5` does not. The merge tree retains the first
parent's older computational paths. Current HEAD descends from the optimization and the merge,
but has no `PreparedIdentityContext`, `_prepared_context`, `validate_prepared_identity_proposal`
or `discover_referenced_active` in these runtime paths. It again uses `load_referenced_active`.
This is a loss during consolidation, rather than merely a feature left on an unrelated branch.

The exact three-file/three-tree comparison is preserved in
[optimization-merge-boundary.json](../../artifacts/alpen-staging-latency-investigation-20261026/optimization-merge-boundary.json).
The same merge also omits eight targeted checks for one prepared admission, fresh/reused turn
equivalence, Goal/Search/document interleavings, transaction-failure cache safety and bounded
graph hydration. Their exact old spans/current absence are in
[optimization-proof-preservation.json](../../artifacts/alpen-staging-latency-investigation-20261026/optimization-proof-preservation.json).
Some broader related tests survive; not all coverage was removed. The old report still describes
the optimizations as active. Repository ancestry and retained documentation therefore did not
establish that the integrated runtime preserved their behavior.
This investigation does not assert that the old implementation can be transplanted unchanged
through the current identity, source-authority and recovery contracts.

## 2. What a current stage actually does

A stable, successful atomic stage unconditionally builds **four fresh complete session turns**:

1. The outer State-review stage obtains its current request.
2. Native preview obtains the before-identity context.
3. Native admission obtains the after-identity context.
4. The outer State-review stage obtains its post-validation request.

Canonical proposal preflight separately hydrates a **fifth execution state**. The canonical
conversation also re-exposes inputs and rehydrates saved Searches; its State/Goal construction
can use journal contexts, so it must not be counted as an unconditional sixth identical rebuild.
The stage additionally applies identity, exercises the actual writers under repeatable-read
publication, rolls them back, reconstructs the Python session, restores its prefix and saves
recovery. A rejection or changed context can add further refresh/revalidation work. Final
publication later repeats canonical admission.

The retain-issued-entry fixed point already reuses its state within one preview; it is not
rehydrating recursively for every retention iteration. The costly repetition is between the
outer independently composed owners. Bootstrap membership caching likewise does not cache an
authorized full State/Goal context. Exact anchors and distinctions are in the
[call graph](../../artifacts/alpen-staging-latency-investigation-20261026/staging-callgraph.md).

Each fresh State preparation loads direct owners, traverses references with partial-State reads,
loads related owners fully, prepares history, applies current authorization and reranks the model
projection. That means a small delta can cause substantial reconstruction repeatedly.

## 3. Matched current-data measurement

Both probes use the same latest saved intake request/configuration, original OID `564737031`,
58 direct roots and two saved Searches. Connections enforce read-only mode and a five-second
per-statement timeout. Providers are replaced with a rejecting stub. These probes execute only
native context reads and projection, not stage writers, recovery or run continuation. They are
sequential and have no cProfile instrumentation; lightweight timers/cursor accounting remain.

| Same saved context | Older frozen 702 runtime | Latest frozen 703 runtime |
| --- | ---: | ---: |
| Full preview | 30.859 s | 30.997 s |
| Total including initial bootstrap | 31.739 s | 31.999 s |
| SQL executions, including bootstrap/guards | 3,032 | 3,039 |
| Connections | 93 | 93 |
| Aggregate SQL execute time | 19.626 s | 19.175 s |
| Largest individual SQL execute | 0.612 s | 0.598 s |
| Returned owners / State entries / Goals | 14 / 243 / 30 | 14 / 243 / 30 |
| Complete turn SHA | `29a05186…6244a` | Identical |

This single pair **does not support blaming the latest identity-reader hardening for a major
slowdown on this context**. It also does not establish a latency distribution. Both runtimes
already have the older computational path and repeated stage architecture. Aggregate query
timings and nested method timings must not be summed as disjoint wall time.

Latest current subphases: initial State preparation 20.879 s, including five referenced-State
loads totaling 8.971 s, two full-State loads totaling 6.946 s and history selection 4.906 s.
History reads reconstruct 627 prior snapshots with **69,097 overlapping entry memberships**;
these are repeated memberships, not 69,097 raw documents or independent facts. Bounded displayed
history does not bound all work preparing candidate history.

There are 1,060 repeated executions of identical SQL plus exact parameters within this one
reconstruction. Identity-family SQL runs 192 times with 81 distinct parameter sets, taking
7.366 s; projected-name SQL runs 19 times, taking 3.317 s. Repeated parameter equality identifies
work to examine; it does not itself authorize caching access across independent reads.

A separate cProfile-enabled reconstruction takes 34.527 s, with 20.8 million Python calls.
It confirms additional routing/tokenization/model construction work beyond SQL. Its history
selection takes 6.383 s; history alone is therefore not the dominant explanation for the entire
current stage. This profile includes instrumentation overhead and is not a live-stage duration.
See [paired receipts](../../artifacts/alpen-staging-latency-investigation-20261026/comparison.json),
[profile](../../artifacts/alpen-staging-latency-investigation-20261026/preview-profile.txt) and
[reproduction script](../../artifacts/alpen-staging-latency-investigation-20261026/compare_saved_preview.py).

Four previews of this kind plus separate preflight explain why context work can consume minutes
before writers/restoration. Multiplying this one sample is a cost illustration, **not a measured
decomposition of the original 300-second timeout**: identity, cutoffs, retained roots and context
can change within an actual stage.

## 4. Why this appears recent

There are three interacting historical facts:

- **Lost optimizations:** the October 23 integration selects the older preparation paths.
- **New placement and repetition:** the original 701-file v8 author emits one terminal atomic
  proposal, with canonical admission after model exit. Recent 702/703 native staging adds full
  canonical preview inside the paid author tool wait, followed by final admission. A formerly
  post-model cost now consumes the author's deadline and is rehearsed before publication.
- **Larger learned history:** September's 5–7-second stages used only 566 State-entry versions
  and no Goal versions. Current data has 10,275 State-entry versions and 3,688 Goal versions.
  Selected roots/history matter more than raw document count. These different operators/data
  are not a controlled September-to-October benchmark.

Slow context preparation was already recorded by October 14: an instrumented preview took
210.210 s. Earlier September optimizations also demonstrably helped their scoped workloads.
Thus “this never happened before” is not supported literally; the **recent named staging timeout**
is a new combination of older cost, omitted optimizations and deadline placement.

The last two qualifications start with the **same 163,614 preserved immutable rows and identical
30 source IDs**. Added baseline data cannot explain their 249-second settled stage versus the
latest 300-second client timeout. Their actual searches, context, proposals and environment differ;
the paired measurement above controls those variables for one context and finds no material
old/new preview difference. There is no exact historical full-stage A/B result.

## 5. How slowness becomes failure

The latest stage begins at contact elapsed 291.639 s. The tool client stops waiting 299.815 s
later, at 591.454 s; the contact itself expires at 600.016 s. Recovery therefore has almost no
remaining time. The synchronous host callback is not cancelled with the tool wait and eventually
records a settled draft while shutdown drains for another 66.951 s. The saved knowledge survives,
but the model cannot receive settlement and complete its terminal acknowledgment. Independent
review/publication are never reached.

The stage result lacks its own completion timestamp. Server-stop time is not its exact completion
time. The existing diagnostic event is emitted after the locked callback, so it cannot separate
lock waiting from callback subphases. See the original
[deadline audit](../../artifacts/core-repair-alpen-live-20261026/intake-deadline-timing.md).

## 6. Causes that the evidence does not support

Original data has zero merges and zero native identity-support rows: deep merge chains and native
proof fanout are not this workload's cause. Installed display-name SQL matches the materialized
grouping fix. Sampled family reads with JIT on/off have identical results and no material JIT
effect. Current matched previews contain no single multi-second query. No paused background
consumer appears in the final original-database client check. These observations do not prove
the old timed-out callback never waited on a lock or disk; that old telemetry is missing.

No measured cause points to company APIs, malformed output or model thinking as the explanation
for the staging interval. No speculative index, vacuum, timeout increase or knowledge deletion is
justified by this investigation. See the narrower
[identity/SQL audit](../../artifacts/alpen-staging-latency-investigation-20261026/identity-sql-history.md).

## 7. The underlying engineering failure and smallest remedy

Individually correct safeguards do not compose into an efficient operation. Several layers own
their own “current context,” rebuild it and validate again; no single owner preserves prepared
work through a native stage. Consolidation preserved Git history and documentation without
preserving established computational invariants. Small-data correctness tests did not enforce
actual integrated preparation count, candidate work or deadline-safe successful completion.

The corresponding implementation should first recover the proven discovery-before-hydration
and operation-local prepared-context behavior through current contracts. One stage should have
one explicit preparation owner and reuse unchanged authorized material through its internal
checks. Identity/root/snapshot/access changes still require lawful invalidation, renewed current
authorization and delivery of newly revealed context. Canonical admission, rollback, independent
review, durable recovery and final publication must retain their existing authority.

Before changing runtime policy or buying another model attempt, measure a provider-forbidden
exact-candidate whole-stage replay on an owned isolated copy: disjoint preparation/identity/
preflight/writer/rollback/restore spans, call and query counts, exact retained knowledge and
publication/replay parity. Exercise stage, amendment, rejection feedback and cold restoration,
then prove successful completion with terminal-acknowledgment headroom on accumulated Alpen data.
Only a subsequent authorized live gate can qualify model behavior. A longer timeout alone would
leave the regression and multiplication intact.

## Custody, lifecycle and proof limits

Added: this report/plan, versioned read-only scripts, profiles and source/history comparisons.
Modified: current/journey/learning documentation. Decisions and TODO records need no change:
this diagnosis makes no runtime design adoption or new postponement agreement. No product code, public contract, schema,
migration, configuration, runtime, frontend, provider policy or application test changes.
No compatibility mechanism is added or retired. No implementation is superseded, removed or
silently promoted. Historical failed runs, receipts and migrations remain intact. No new database
copy is created; no database retirement is needed for this investigation.

The final original read-only check matches all 22 audited row sets, 10,071 run files and 14
pause/accounting files, including the failed-review hold; zero other original clients remain.
Frozen source manifests and closed controls are checked separately. No model/company call,
data write, budget change, pause change or run resumption occurs. Source-level and read-only
component evidence here is not a repaired full stage, live-model or production-readiness claim.

Requirement → affected paths → executed proof → remaining gaps: preserve knowledge/authority while
explaining and bounding native completion cost → integrated context issuance/projection, State
graph/history, identity/Evidence authorization, stage/amend/preflight/writers/rollback/recovery and
tool/contact shutdown → exact merge/parent blobs, historical receipts, matched frozen 702/703
read-only native previews, profile/SQL census and final custody checks → whole-stage disjoint
attribution, current-contract implementation and complete corrected/publication/replay/live
latency qualification remain unexecuted. No repair is claimed.
