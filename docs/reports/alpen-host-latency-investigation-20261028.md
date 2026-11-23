# Why complete Alpen host work still takes 130.8 seconds

The writer rehearsals and lost compatible-reuse paths were real earlier defects. Those particular
repairs are present in the measured candidate. The remaining cost comes chiefly from dense State
discovery and repeatedly rebuilding derived read views around small additions. Current reuse saves
some database discovery, but still repeats substantial routing, history selection, identity reads
and whole-tenant freshness scans. This investigation does not implement a runtime change.

## The historical comparison

The original October1 V47 bundle was reread directly. It records **41.577 seconds of tools plus
35.944 seconds outside the provider: 77.521 seconds of observed host/tool work**, rather than a
complete sub-45-second host operation. Today's 130.823-second measurement includes both categories.
Earlier descriptions that treated the 41.6-second figure as the full non-model result were too broad.

| Comparable observation | Earlier V47, batch126 | Current batch1240 |
| --- | ---: | ---: |
| Sources | 17 | 30 |
| Native tool requests | 7 | 15 |
| Observed tool intervals | 41.577s | 77.964s |
| Host outside provider/model process | 35.944s | 52.728s |
| Additional observed host work inside model process | Not separately measured | 0.130s |
| Complete observed host/tool work | 77.521s | 130.823s |
| Core initial context preparation | 20.563s | 20.411s |
| Named publication phase | 3.999s | 17.741s |

These are different batches, data volumes and tool trajectories. The approximately53.3-second
observed difference is not a controlled code-regression estimate. Core initial preparation has
not materially slowed in this comparison. Old `resolve_and_read` performed7.841 seconds of context
preparation inside a tool, then retained its governed result for final adoption in0.009 seconds.
Current cheap staging defers identity writes and the resulting read preparation to publication.
Part of the larger publication number is therefore relocated work, not newly added latency.

Historical source: `incremental-context-live-qualification-20261001-47/timing-breakdown.json`
under `/Users/rachinkalakheti/fyralis-company-trial-alpen`. Current source:
[the completed real-model trial](alpen-single-admission-live-20261028.md).

## Executed investigation and boundaries

The [investigation plan](../plans/alpen-host-latency-investigation-20261028.md) uses the exact frozen
714-file candidate, saved source/model/tool/canonical receipts and stopped source OID590918131.
PostgreSQL enforces read-only transactions. Model transports are forbidden; recorded choices go
through the actual private MCP. Durable session receipt methods alone use a local sink. The
canonical publication entry is stopped before its real writer. No new database copy is created.

The successful reconstruction reproduces all14 recorded accepted read/staging calls, including
both settled drafts. The live15th call was the malformed staging request whose arguments were
not retained, so it is not invented. The reconstructed initial author prompt is byte-for-byte
identical to the saved live prompt. No author decision or evidence answer is generated.

This read/stage reconstruction takes107.799 seconds, makes6,512 SQL executions and613 connections,
and accepts all35 compatible context advances. Startup includes cProfile overhead. A read-only
memory experiment overlapped part of this reconstruction; its wall time is attribution evidence,
not an isolated before/after speed comparison or a full publication benchmark. SQL totals can
overlap across Search workers and must not be added to wall time.

Initial diagnostic attempts used CLI source order instead of the batch's frozen member order;
their S# selectors therefore addressed different sources. A second helper also initially failed
to flatten typed Object handles inside Goal-filter arrays. Those failed diagnostic receipts are
retained. The corrected reconstruction uses `batch.members` order and recursively maps canonical
filter handles. It passes both stages without relaxing runtime checks. These helper failures are
not new live-model or production defects. An import/column/optional-field failure in diagnostic
scripts is likewise preserved separately from runtime findings.

## 1. Startup: dense work before nine entries are shown

The live32.334-second startup includes25.516 seconds in `prepare_context`, of which20.411 seconds
is semantic context preparation and16.142 seconds is initial State reading/discovery. These spans
overlap. Current source contains3,421 identities,28,931 Evidence records with34.2M content characters,
1,537 current State owners and7,727 active entry memberships. It is a manageable corpus.

The State lexical plan prepares40 trigger/context queries, scans the7,727-entry candidate base per
query, and returns1,024 shortlisted rows per query:40,960 rows. The plan visits roughly309,080
entry/question pairs before subsequent packing. The initial reconstructed model turn displays
nine State entries. The physical work is governed by intermediate candidate width and fan-out,
not by the final prompt's entry limit.

The actual bounded `EXPLAIN ANALYZE` takes7.3–8.1 seconds for that one SQL statement. It scans a
materialized base40 times, filters/ranks thousands of entries each time and returns repeated owner
metadata with the candidate references. Its temporary-file reads total55,405 blocks. Raising
diagnostic `work_mem` from4MB to64MB eliminates spills and preserves all40,960 ordered rows exactly,
but execution remains about7.3 seconds. No JIT compilation occurred. Memory spilling and JIT do
not explain this cost; dense ranking/computation remains after removing them. No persistent setting
was changed. This is not evidence for raising production memory globally.

Startup cProfile records approximately20M Python calls. `_identity_turn` renders the context twice
to retain newly issued entries. Each rendering invokes baseline and retained-entry routing, so
startup routes the authorized candidate collection four times. Routing alone accounts for about
4 seconds in the instrumented startup. History selection adds about2.7 seconds. These are repeated
derived computations rather than additional company knowledge being learned.

Affected code: `semantic_loop/runtime.py::_read_initial_object_state`, `_identity_turn`,
`_object_local_state_contexts`; `semantic_loop/object_states.py::_lexical_candidate_rows`;
`semantic_loop/state_entry_routing.py::route_active_state_entries`.

## 2. Retrieval: finding records is only part of the tool's cost

The native read reconstruction separates these outer tools from their inner work:

| Recorded operation | Whole tool | Finding records/candidates | Subsequent context work |
| --- | ---: | ---: | ---: |
| First Search | 13.153s | Retrieval Search3.711s | `turn`8.706s |
| First Object lookup | 18.069s | Identity lookup about2s | `turn`16.098s |
| Second Search | 16.143s | Retrieval Search3.592s | `turn`11.567s |
| Last Object lookup | 5.715s | Small candidate lookup | Bootstrap2.172s and routing/projection2.370s inside the refresh |

These are nested measurements, not additive independent columns. For the first two Searches,
roughly22 of29.3 seconds lie outside the Search backend itself. Adding roots correctly extends
the prepared scope; it also repeats graph traversal, history selection and whole-view State
projection. An ordinary acquired-original read can spend about2 seconds rerouting already loaded
State even when no new State graph is required.

The backend also has an independently expensive path. A representative nonempty Evidence lexical
query matches10,124 records, parses their full text into vectors, ranks them and returns64 rows.
`EXPLAIN ANALYZE` takes2.416 seconds; parsing/ranking dominates. The existing expression GIN index
helps filtering, but does not supply the stored text vector for ranking, so matching text is parsed
again. Search already runs questions concurrently; adding more threads does not remove that work.

Two additional multipliers recur across the actual read/stage trajectory:

- 578 identity-family SQL executions total12.958 seconds of measured client SQL time. The helper
  can already accept a batch of IDs. Different readers repeatedly invoke it for overlapping
  owner, contextual, history and lineage sets in the same governed operation.
- 36 `canonical_read_stamp` statements total10.135 seconds. Each computes hashes over tuple
  identities across the tenant's canonical/history tables. A cheap cached turn is therefore
  preceded by a scan of stored history; nested callbacks can repeat it within one native tool.
- 613 physical connections cost only1.032 seconds to establish. Pooling alone cannot fix130 seconds.

These SQL sums are attribution counters across phases, not disjoint pieces of the130.8-second live
wall time. Fresh rights remain necessary. Repeated whole-view work is distinct from checking the
particular identities and originals that the operation actually uses.

Affected code: `_BatchSession.request/turn/lookup/search/read_evidence_contents`,
`RuntimeDatabaseScope.canonical_read_stamp`, `objects/identity_family.py`,
`retrieval/postgres.py` lexical Evidence ranking and semantic State projection/history.

## 3. Publication: most time precedes the final State/Goal writes

The live publication phase takes17.741 seconds. Its created-identity context preparation takes
9.458 seconds. It already reuses earlier nominations; it does not repeat the removed writer
rehearsal. Nevertheless `_prepare_created_identity_context` loads fresh source/Goal views and old
State targets, reruns history selection, restores Goal receipts and rebuilds the model turn.

A separate provider-forbidden, server-read-only component reconstruction restores71 targets with
3,286 raw entries and performs the same read components on existing identities:

| Component | Instrumented time |
| --- | ---: |
| Fresh request | 0.225s |
| Source/Goal/Search view | 1.808s |
| Fresh State target load | 1.622s |
| History selection | 3.464s, including3.102s thread CPU |
| Goal lookup restoration | 0.301s |
| State turn projection/routing | 2.814s, including2.808s thread CPU |

This is a read-component reconstruction, not exact post-creation publication parity: the three
new identities and all writers are omitted, and cProfile adds overhead. It establishes that much
of this refresh is CPU-heavy history/routing work. Some fresh reads are required to detect changed
State, rights or identity metadata; unchanged history/tokenization/scoring need not all repeat.

Saved live timestamps further bound the writer. All eight State effects share the timestamp
taken in `apply_effects` after its dependency locks and before its per-effect State writes. About
0.512 seconds remain from that timestamp to publication return, including State rows, Goal updates,
completion and commit. Wall/monotonic anchors differ by0.000737 seconds. This is a timing bound,
not a per-statement writer profile. It rules out final State persistence taking17 seconds.

Journal packing was also tested separately on the restored read view. The raw snapshot is8.75MB;
existing content-addressed storage reduces its top-level journal reference to4,576 bytes. Actual
read/check/hash/packing takes0.652 seconds with missing block insertion deliberately omitted;
the local unpack round trip is exact. It finds3,282 of3,286 entry blocks and628 of664 list blocks
already present. Missing payload totals about2.73MB. Raw JSON encoding takes0.023 seconds. This
does not establish INSERT time, but provides no justification for removing the existing storage
deduplication or blaming simple JSON serialization for the remaining multi-second interval.

The remaining pre-State-write interval includes identity work, canonical validation, journal
freezing and receipt verification. The existing admission plan is already retained and reused by
finalization; a second full planner should not be alleged without evidence. A precise attribution
of every validation/journal/lock statement requires an isolated writer trace and is not claimed
by this read-only investigation. No writer or paused run was executed to fill that gap.

## Why earlier audits missed the remaining cost

The latest full-flow test is meaningful: it covers real publication, correction, replay and30
sources, with3,121 synthetic State entries, a45-second ceiling and a5,500-SQL ceiling. It is not
the same shape as Alpen. Its entries are spread across32 regular owners with short repetitive
statements and simple source relationships. Alpen includes a1,417-entry company head,7,727 active
memberships, historical versions, many identity relations and40 distinct trigger/context queries.

The gate checks cold preparation count, compatible advancement, nomination count and SQL count.
It does not bound repeated entry/signal scoring, historical-summary tokenization, vector parses,
rows processed within one SQL statement or overlapping identity checks. One7-second statement
still counts as one SQL execution. All35 current read-context advances can reuse successfully
while still doing expensive work inside those advances. Prior repairs established important
computational guarantees, but not a bound on every downstream primitive.

The public45-second result was also a narrower tool measurement, which made later comparisons
misleading. Neither a newer prompt, test count nor restored method name proves complete latency.
The strongest follow-up gate must use the same saved operation sequence and actual data shape.

## Simplest optimization order

The common rule is **authorize the read view, derive each result once, and update only dependencies
changed by the next operation**. This is a repair to the existing pipeline, not a new memory,
planner, service or persistent caching subsystem.

The unit currently called a reused context is too coarse to enforce that rule. Its container is
reused while inner computations still scale with the whole candidate set and its history. The
output is bounded while intermediate work is not adequately bounded. The corrective contract
must specify those primitive operations, not merely that an advancement helper returned a value.

1. **Remove repeated pure routing first.** Separate existing entry/signal scoring from packing.
   Compute tokenization, name matching and pathway ranks once per unchanged input set; use those
   results for baseline packing, retained-entry packing and the retention fixed point. Preserve
   exact current output, hard requirements, order, fair owner reads and displaced-entry budgets.
2. **Make advancement genuinely incremental end to end.** Reuse unchanged history candidates,
   history tokenization and earlier graph exploration under the existing fresh governing checks.
   Extend new roots/questions, then recompute only affected ranking/packing. New names, aliases,
   owners, ACLs and historical heads must invalidate their actual dependencies. An empty new
   Object can still change name matching; do not retain a stale final turn blindly.
3. **Batch current identity/read checks within an operation.** Resolve the union of required IDs
   once under the same principal/snapshot; project the results into each caller's original scope.
   Coalesce nested turn/freshness checks within a verified database read view. Keep a fresh check
   across native calls, current-rights revocation behavior and rollback invalidation. Do not replace
   the conservative stamp with unsafe count/max or clock-only checks.
4. **Reduce dense database ranking work.** Share immutable lexical preparation, rank compact IDs,
   hydrate the selected union once and avoid repeating full text parsing across matching queries.
   Where parsing remains dominant, assess a deterministic indexed text-vector projection on the
   existing immutable records; prove exact rank/ACL/cutoff parity before changing storage. Raising
   memory or suppressing results is not an established solution.
5. **Finish publication from one prepared plan.** Keep one atomic writer, genuine source/State/Goal
   admission and durable outcome replay. Reuse the pure read derivatives above after fresh checks;
   instrument the remaining journal/validation interval before removing any required persistence.

For each step, the executable gate must compare complete old/new requests, turns, Search receipts,
source coverage, selected and omitted State, Goals and cold replay under identical saved choices.
Include negative controls for changed permissions, same-count mutation, new matching identities,
changed history, transaction failure and source withdrawal. Count primitive scoring/tokenization,
processed candidate rows and identity/freshness work, not only helper invocations.

Use45 seconds as the first complete-operation acceptance ceiling. These measurements do not
establish a physical lower bound or promise a speedup before implementation. The corpus size and
final writer timing give no evidence that130 seconds is a fundamental storage/device limit.

## Preservation, artifacts and remaining scope

All probes enforce read-only source connections and zero model/company transports. No worker,
scheduler, frozen runtime, existing allowance or data copy was created, resumed or modified.
Fresh comparison preserves25 stopped-source table scopes,3,370 existing qualification/frozen files,
the new714-file candidate and14 original accounting files. Alpen stays paused and company APIs
disabled. The investigated live copy remains retired; no new copy requires retirement.

Compact [closeout](../../artifacts/alpen-host-latency-investigation-20261028/closeout.json) and scripts
are in [the investigation directory](../../artifacts/alpen-host-latency-investigation-20261028/).
Private SQL parameters, plans, profiles and model/source-bound receipts remain under
`/Users/rachinkalakheti/.local/share/fyralis/investigations/alpen-host-latency-20261028`.

Only investigation artifacts, plan/report and meaningful Current/Journey/Learning records change.
No application, contract, schema, migration, frontend, dependency or runtime policy changes.
Decisions and TODO need no new entries: this is diagnosis and a proposed implementation order,
without an approved new behavior or agreed deferral. A real-model performance result and an exact
writer-statement attribution remain distinct from the executed read-only proofs.
