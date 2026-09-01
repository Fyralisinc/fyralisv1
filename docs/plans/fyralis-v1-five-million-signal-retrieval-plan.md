# Fyralis v1 five-million-signal bounded Retrieval implementation plan

- Status: implemented through 500,000 Evidence; five-million closeout waived by user; FMR8 deferred
- Requested: 2026-08-21
- Extends: `docs/plans/fyralis-v1-bounded-bootstrap-retrieval-plan.md`
- Responds to: `DEC-20260821-126`, `LRN-20260821-158` and `TODO-20260820-040`
- Target: keep Retrieval work bounded as a tenant grows from thousands to five million Evidence
  records, without creating another truth store or weakening snapshot/access semantics
- Proof boundary: provider-free database correctness, recovery and physical scale first; semantic
  quality, live-model qualification, full-corpus completion, deployment and production operation
  remain separate gates

## 1. Executive decision

Closeout update (2026-08-21): the selected temporal-posting implementation passed the frozen
provider-free assay at 50,000 and 500,000 Evidence on clean committed executable bytes. The 500,000
fixture contained 2,025,000 binding decisions, 2,000,000 current binding heads and 2,015,000
postings; every invariant and replay check passed with zero provider calls. The five-million attempt
was interrupted during fixture construction and is preserved as a failed receipt with its database,
not represented as a pass. The user explicitly accepted the 500,000 boundary and waived further
five-million work. FMR8 is deliberately deferred: the current full semantic bootstrap remains in
place until a separate measured semantic requirement justifies changing it.

The immediate missing index is not the complete repair.

The failed scale-v2 query returned at most 100 candidates, but PostgreSQL still examined all 2,237
Evidence rows. For each Evidence row it revisited 8,898 binding decisions, removing approximately
8,894 irrelevant bindings. One representative Object-filter query took 2,059 ms and produced
812,251 shared-buffer hits. Its work grew with:

```text
tenant Evidence count x tenant binding-decision count
```

Adding only `(tenant_id, evidence_id, binding_sequence)` would make each binding lookup cheaper, but
the outer query could still examine five million Evidence rows. That is a useful safety index, not
the five-million-signal architecture.

The target invariant is:

> Candidate discovery must begin from an indexed selective constraint and stop after a declared
> amount of candidate work. It must never prove that an Evidence row matches an Object by scanning
> tenant-wide Evidence and binding history.

The intended normal flow is:

```text
new canonical Evidence
  -> frozen, trusted Object/source/time anchors
  -> index-first bounded candidate IDs
  -> access and snapshot filtering during candidate selection
  -> deterministic fusion
  -> canonical hydration of selected IDs and mandatory closure only
  -> bounded Object State/current Proposition orientation
  -> optional precise historical Search when the Semantic Loop asks for it
```

The simplest physical implementation must be chosen by evidence:

1. First test whether the existing immutable binding ledger can support a genuinely bounded
   Object-first query with two narrowly justified indexes and a query rewrite.
2. If any common, rare, multi-Object or no-match case still scans work proportional to tenant
   history, add one rebuildable temporal Object-to-Evidence posting projection.
3. Do not keep both candidate paths in production composition. The selected path replaces the
   correlated Evidence-first filter before closeout.

The temporal posting projection is the expected five-million-signal implementation, but it is not
authorized merely because it sounds scalable. The smaller ledger-only path gets one physical gate
first. If that gate passes every frozen shape, stop there and do not add the projection.

## 2. Why the previous scale proof missed this defect

`scripts/run_retrieval_scale.py` populated 100,000 Evidence rows and 100,000 Propositions and proved
the lexical GIN indexes. Its frozen snapshot had:

```text
object_cutoff_version = 0
binding_cutoff_sequence = 0
```

The fixture created no Objects, binding decisions, binding objects, current bindings, binding
corrections or multi-Object intersections. It therefore could not exercise the Object-filter SQL
that failed after only 2,237 real CompanyYear Evidence rows.

The original bounded-bootstrap requirement was correct: Object lookup must not scan tenant binding
history. Its scale fixture did not prove that requirement. This plan repairs the proof before
changing the architecture.

## 3. Objective and cost law

Implement and prove a Retrieval candidate path whose database work is a function of the request,
candidate budget and required closure—not the tenant's total Evidence or binding population.

For a request with `G` trusted Object groups and candidate budget `K`, target:

```text
candidate work ~= indexed seeks for G + bounded posting/candidate inspection + O(K) hydration
```

Total tenant rows may increase from 50,000 to 5,000,000 without changing:

- the declared candidate limit;
- the maximum raw postings/candidates examined per program;
- the number of canonically hydrated primary candidates;
- mandatory closure rules;
- prompt/context budgets; or
- replay output bytes.

Index depth and cache behavior may add logarithmic cost. A 100x larger tenant must not add a 100x
scan, a per-Evidence binding subplan or tenant-wide materialization.

## 4. Completion criteria

This work is complete only when all of the following are true.

1. No normal Evidence candidate query contains the current correlated pattern that scans
   `evidence.items` and reconstructs bindings once per Evidence row.
2. Candidate selection starts from exact IDs or an indexed Object, source, actor, time, revision or
   lexical constraint.
3. A returned-result `LIMIT` is accompanied by a bound on rows/postings inspected; bounded output
   alone is not accepted as bounded work.
4. Object candidate lookup is correct for one Object, several Objects requiring intersection,
   pre/post binding correction, ambiguous/unresolved correction and Object merge lineage.
5. Tenant, Principal, compartments, document visibility and every frozen cutoff affect candidate
   selection before ranking and release.
6. Canonical Evidence, binding decisions and admitted Propositions remain the only factual
   authority. Any posting structure is derived, rebuildable and canonically revalidated.
7. Hidden or out-of-snapshot candidates cannot affect returned IDs, ordering, budgets, coverage or
   model-visible omission counts.
8. The same request, snapshot and canonical database state produce byte-identical candidate and
   context receipts.
9. The accepted 500k assay contains 500,000 Evidence rows and approximately four resolved bindings
   per Evidence row, not a binding-free lexical substitute. The original 5M requirement was waived
   explicitly and is not claimed as passed.
10. Common-Object, rare-Object, four-Object intersection, no-match and correction-heavy physical
    plans contain no tenant-wide nested scan.
11. The 500,000-row candidate suite preserves the bounded plan shape established at 50k. No claim
    is made about a five-million-row slope.
12. Assimilation, reconciliation, Search, answer bootstrap and optional candidate acceleration use
    the same selected Object-candidate implementation or a shared physical helper.
13. The obsolete correlated candidate code is removed before closeout; no permanent feature flag
    or dual read remains.
14. The separate outer CompanyYear signal/cursor replay defect is fixed and proved before any fresh
    full-corpus scale v3. This plan does not claim to fix that defect.

## 5. Non-goals

Do not add the following as part of this work:

- Elasticsearch, OpenSearch or a graph database;
- a vector database or default vector activation;
- another model, learned reranker or model-authored SQL;
- a cache that can release facts without canonical rehydration;
- a second Object, Evidence, Proposition or State authority;
- destructive rewriting of Evidence, binding decisions or historical Object IDs;
- eager summaries promoted to Evidence or Proposition basis;
- tenant partitioning or sharding before the 5M PostgreSQL assay demonstrates need;
- a generic query-planner framework;
- a public configuration surface for internal scan caps;
- a broad Semantic prompt revision in the physical Retrieval repair;
- a full five-million-signal live-model run;
- production SLOs inferred from one local workstation; or
- resumption of the preserved scale-v1 or scale-v2 databases.

## 6. Required authority and replay invariants

### 6.1 Canonical authority

Preserve these roles:

- `evidence.items` is immutable source authority.
- `objects.evidence_binding_decisions` is the append-only identity/binding decision ledger.
- `objects.evidence_binding_objects` records the Objects selected by each decision.
- `objects.current_evidence_bindings` remains the current registry head per Evidence mention.
- `memory.propositions` and their admitted lineage remain canonical semantic memory.
- Object-local State remains noncanonical orientation and cannot become citation or Proposition
  authority.

A new posting table, if required, is an index. Its IDs are never returned without reading the
canonical records under the same snapshot and access scope.

### 6.2 Frozen snapshots

Every Object-to-Evidence match must respect:

- `evidence_cutoff_sequence`;
- `binding_cutoff_sequence`;
- `object_cutoff_version` and merge lineage at that version;
- document catalog and entitlement versions;
- access policy version and access-scope digest; and
- the request's immutable `RetrievalSnapshot`.

Current-head tables alone are insufficient for historical/pinned reads: a correction committed
after the pinned binding cutoff must not erase the binding visible at that cutoff.

### 6.3 Access-first selection

Candidate SQL must apply tenant, Evidence compartments and document visibility before rank and
`LIMIT`. It may overfetch only inside a fixed internal bound so inaccessible candidates cannot
starve accessible ones or reveal their population.

Do not copy access compartments or document ACL truth into a posting projection. Join the indexed
candidate IDs to canonical Evidence and use the existing visibility predicate.

### 6.4 Deterministic replay

Physical plan choice may vary across PostgreSQL statistics, but output ordering may not. Stable
ordering remains:

```text
pathway score / pathway-local rank
canonical sequence or semantic version as declared by that pathway
canonical ID
```

Candidate IDs, receipts and hydrated bytes must replay exactly. Timing, buffers and PostgreSQL plan
text are diagnostic and are not included in semantic request digests.

## 7. Normal hot path and conditional deep Search

The physical repair and the semantic-context simplification are separate cutovers.

### 7.1 Physical cutover first

Initially preserve the current logical bootstrap portfolio:

- mandatory trigger/previous Evidence;
- directly affected Propositions;
- Object pathways;
- source, actor and time pathways;
- lexical and revision pathways;
- provenance/lifecycle pathways; and
- optional vector candidates only when already pinned.

Change how Object-constrained candidates are found, not what they mean or how they rank. This
isolates scale correctness from semantic-quality changes.

### 7.2 Bounded semantic neighborhood second

After physical parity and 5M proof, evaluate the smaller normal-assimilation neighborhood:

```text
mandatory new Evidence
+ trusted Objects bound to it
+ bounded current Object State orientation
+ bounded relevant current Propositions and basis closure
+ bounded Object-to-Evidence candidates
```

Broad historical retrieval remains available through explicit Semantic `search`. Do not remove
source/time/lexical bootstrap programs merely because the database repair passes. Freeze paired
fixtures and prove that the smaller neighborhood preserves correction, conflict, delayed
corroboration and historical-reactivation behavior first.

If that semantic gate fails, keep the physical index-first repair and retain the existing program
portfolio. A failed context-simplification hypothesis must not roll back a correct scale repair.

## 8. Physical representation decision gate

### 8.1 Candidate A: indexed existing ledger

Prototype, in a disposable database only, the smallest solution using existing canonical tables.

Expected supporting indexes:

```sql
objects.evidence_binding_decisions
    (tenant_id, evidence_id, mention_start, mention_end,
     binding_sequence DESC, binding_id)

objects.evidence_binding_objects
    (tenant_id, object_id, binding_id)
```

The query must begin from required Object IDs, join their binding decisions, enforce “latest
decision for this mention at the frozen cutoff,” intersect required representative groups, join
canonical Evidence, apply access/snapshot predicates and return a deterministic top-K.

Do not accept this candidate merely because it removes the exact nested subplan. It must pass:

- one common Object;
- one rare Object;
- four Objects with many individual matches but few intersections;
- no matching intersection;
- 5% corrected mentions;
- a post-snapshot correction;
- inaccessible newest matches; and
- pre/post Object merge snapshots.

The no-match and rare-intersection cases are decisive. A query that exhausts millions of postings
to discover that fewer than K matches exist is not bounded.

### 8.2 Candidate B: temporal Object-to-Evidence postings

If Candidate A fails any frozen physical gate, add one derived relation conceptually shaped as:

```text
objects.evidence_object_postings

tenant_id
object_id
evidence_id
evidence_sequence
mention_start
mention_end
binding_id
valid_from_binding_sequence
valid_until_binding_sequence nullable
```

Recommended integrity:

- primary key `(tenant_id, binding_id, object_id)`;
- foreign keys to canonical binding decision, Evidence and Object rows;
- `valid_until_binding_sequence > valid_from_binding_sequence` when present;
- the posting's Evidence/mention must equal the binding decision it names; and
- no overlapping current intervals for the same tenant/Evidence mention/Object.

Recommended access patterns:

```text
(tenant_id, object_id, evidence_sequence DESC, evidence_id,
 valid_from_binding_sequence, valid_until_binding_sequence)

(tenant_id, evidence_id, valid_from_binding_sequence,
 valid_until_binding_sequence, object_id)
```

Freeze exact columns and INCLUDE lists only after `EXPLAIN (ANALYZE, BUFFERS)` on the 500k fixture.
Do not add speculative indexes.

### 8.3 Why the posting projection is not another truth store

It contains only canonical IDs, immutable Evidence sequence and binding-validity intervals. It does
not contain Evidence content, access decisions, semantic summaries or ranking scores. It can be
deleted and rebuilt from:

- `evidence.items`;
- `objects.evidence_binding_decisions`; and
- `objects.evidence_binding_objects`.

Every retrieved ID is rehydrated from canonical tables. Projection disagreement is a typed
integrity failure, never permission to release the projected value.

### 8.4 Decision rule

Use Candidate A only if all physical shapes at 5M have bounded rows/buffers and exact snapshot
parity. Otherwise choose Candidate B.

Do not implement Candidate B “for later” if Candidate A passes. Do not keep Candidate A as a hidden
fallback if Candidate B is selected. The full-state/original query may remain only in small explicit
oracle tests until parity is closed.

## 9. Temporal posting lifecycle, if Candidate B is required

### 9.1 Forward migration and backfill

Add one new `objects` migration after `005_historical_cutoff_integrity.sql` and register it in
`migrations/manifest.json`.

The migration must:

1. Create the posting table and only the indexes selected by the physical gate.
2. Derive `evidence_sequence` from canonical Evidence.
3. For each binding decision, derive the next binding decision for the same
   `(tenant_id, evidence_id, mention_start, mention_end)`.
4. Set `valid_from` to the decision's binding sequence.
5. Set `valid_until` to the next decision's sequence, or null when none exists.
6. Insert postings only for resolved decision/Object pairs.
7. Fail if the ledger contains an impossible interval, missing canonical reference or overlapping
   validity.
8. Validate row counts and a deterministic aggregate digest before completing.

Historical migrations and failed-run databases remain untouched. Do not edit
`objects/002_identity.sql`.

### 9.2 New binding decision

In the same transaction that inserts a binding decision:

1. Allocate the new canonical binding sequence.
2. Close postings belonging to the superseded binding at that sequence.
3. Insert one posting per resolved Object for the new binding.
4. Update `current_evidence_bindings` as it does today.
5. Insert the existing command receipt and outbox records.
6. Commit once.

Ambiguous or unresolved corrections close the prior resolved postings and insert no Object posting.
An unchanged bind request adds no posting.

### 9.3 Correction and replay

Replay of the same deterministic bind command must return the original receipt without updating
validity twice or inserting duplicate postings. A changed request under the same command ID must
continue to fail with `ObjectCommandConflict`.

The separate CompanyYear cursor bug must not be “fixed” by weakening command digest checks. Repair
outer signal atomicity/idempotence separately.

### 9.4 Object merges

Do not rewrite historical postings after an Object merge. Continue to resolve/expand the requested
representative group at `object_cutoff_version`, query postings under the raw historical member IDs
valid at that snapshot and canonicalize hydrated Objects back to the snapshot representative.

### 9.5 Rebuild and integrity check

Provide one provider-free maintenance command that:

- rebuilds the projection into a fresh temporary/replacement relation or validates it in place;
- computes deterministic counts/digests by tenant and binding sequence range;
- compares every active/historical interval to the canonical decision ledger;
- performs no semantic/provider work; and
- fails closed before swapping a rebuilt relation into use.

Do not add an always-running background worker. The projection is updated synchronously with binding
writes; rebuild is an operator/testing tool.

## 10. Index-first Object candidate algorithm

### 10.1 Trusted groups

Reuse `resolve_object_scope(...)`. Convert every requested representative into the member Object IDs
visible at the pinned registry cutoff. Each representative is one required group; any visible member
may satisfy that group.

An empty resolved group short-circuits to no candidates. It must never broaden to the tenant.

### 10.2 Candidate selection

For each Object program:

1. Start from the most selective indexed group or let a frozen set-based SQL shape use indexed
   bitmap/intersection execution proved by the assay.
2. Apply binding validity at `binding_cutoff_sequence`.
3. Intersect the remaining required groups by `evidence_id`.
4. Join `evidence.items` and apply Evidence cutoff, compartments and document visibility.
5. Order by the pathway's deterministic rule.
6. Stop at the pathway candidate limit and a separate raw-inspection limit.
7. Return canonical IDs plus program/pathway receipts only.

If fewer than K matches exist, the raw-inspection limit still applies. Record a typed coverage
omission when that safety limit is reached. Never silently fall back to a tenant scan.

### 10.3 Candidate-work limit

Add one internal constant/versioned algorithm parameter derived from the existing candidate budget,
not a public configuration flag. Freeze its formula before implementation from the 50k/500k
assays. It must cap actual posting/candidate rows inspected, not just Python objects or result rows.

The receipt must distinguish:

- result limit reached;
- candidate-work limit reached;
- no more indexed postings;
- access filtering;
- snapshot filtering; and
- closure/budget omission after selection.

### 10.4 Popular and rare Objects

The assay must prevent two opposite pathologies:

- a popular Object cannot force a scan of all of its postings before returning the newest K; and
- a rare multi-Object intersection cannot scan every posting of several popular companions to prove
  no more results.

Do not add a persistent Object-frequency table until the physical alternatives show that PostgreSQL
statistics and the chosen index order cannot select a bounded anchor. If a count projection becomes
necessary, it requires a separate lifecycle/contended-write review.

### 10.5 Set-based execution

The current bootstrap can emit several Object programs for trigger Object groups. After the first
correct query passes, measure whether executing them individually causes material connection/query
overhead.

Only if measured, add one set-based executor that accepts bounded `(program_id, group_id,
member_id)` rows and returns top-K candidates per program. It must preserve the existing per-program
receipts and deterministic fusion bytes. Do not add batching abstraction before measurement.

## 11. Other Retrieval consumers

Search every producer and consumer before cutover.

### 11.1 Required modifications

- `src/fyralis/retrieval/execution.py`: replace the correlated Object Evidence filter.
- `src/fyralis/retrieval/postgres.py`: use the selected bounded helper during bootstrap/Search
  candidate execution and selected-ID hydration.
- `src/fyralis/retrieval/optional_vectors.py`: apply the same bounded Object/access/currentness
  filter to optional Evidence candidate rehydration; do not leave the old correlated path active.
- `src/fyralis/objects/postgres.py`: maintain posting validity atomically if Candidate B is selected.
- `migrations/manifest.json` and a new objects migration: only for Candidate B, or the narrowly
  selected supporting indexes for Candidate A.
- `src/fyralis/app/companyyear_bundle.py`: include the projection only if portable diagnostic
  exports need derived-index verification. Canonical tenant exports must not depend on it for truth.

### 11.2 Required inspection, modification only if proven affected

- `src/fyralis/memory/postgres.py`;
- `src/fyralis/semantic_loop/investigations.py`;
- `src/fyralis/semantic_loop/object_states.py`;
- `src/fyralis/workflows/reconcile.py`;
- Object registry fault/replay tests;
- Retrieval pathway and exposure tests;
- migration replay tests; and
- evaluation bundle count/digest consumers.

These current/head or targeted-ID consumers must not be rewritten merely because they mention the
same tables. Change only paths that exhibit the unbounded candidate pattern or need projection
integrity accounting.

### 11.3 Explicitly preserved

Preserve without semantic change:

- public Retrieval request/response contracts;
- `RetrievalBudget` result/character semantics;
- deterministic Query Compiler and fusion law;
- provider prompt/protocol schemas;
- Object-local State contracts and persistence;
- Evidence, Memory and answer authority;
- optional vector generation/activation policy;
- all immutable receipts and failed-run bundles; and
- the test-only full-state oracle until the parity cleanup gate.

## 12. Sequential work packages

### FMR0 — Freeze the observed failure

Add one focused PostgreSQL regression using a small but adversarial shape:

- many Evidence rows;
- approximately four bindings per Evidence;
- one four-Object trigger group;
- only one matching Evidence row; and
- a frozen binding cutoff.

Capture the current `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)` and assert the diagnostic reproduces a
per-Evidence binding subplan. Preserve the retained scale-v2 bundle unchanged; do not make the test
depend on that retained database.

Gate FMR0:

- current bytes fail the new bounded-work assertion for the expected reason;
- logical candidate output is frozen as the oracle;
- no provider calls; and
- no production byte changes yet.

### FMR1 — Build the realistic scale fixture

Add a provider-free physical assay separate from the existing lexical `run_retrieval_scale.py`.

Suggested path:

`scripts/run_object_evidence_retrieval_scale.py`

It must support deterministic sizes:

- 50,000 Evidence / approximately 200,000 binding-object rows;
- 500,000 Evidence / approximately 2,000,000 binding-object rows; and
- 5,000,000 Evidence / approximately 20,000,000 binding-object rows.

Distributions:

- one Object bound to a large fraction of Evidence;
- medium-frequency and rare Objects;
- routine four-Object Evidence;
- multi-Object intersections with many, one and zero matches;
- at least 5% binding corrections in the correction slice;
- ambiguous/unresolved current heads;
- pre/post cutoff binding decisions;
- multi-hop Object merge members;
- public and restricted Evidence, including restricted newer distractors;
- several source/time/lexical candidates; and
- no Propositions required for the isolated Object-path physical gate.

Bulk seed exact schema-valid canonical rows for the largest fixture. Prove real writer behavior in
focused tests rather than routing five million records through Python APIs.

Gate FMR1:

- fixture counts and deterministic digest match declared values;
- `ANALYZE` runs before plan capture;
- query cases and oracle IDs are frozen before implementation comparison; and
- the assay records rows, loops, buffers, temporary I/O, elapsed diagnostics and plan-node types.

Do not run the 5M case during each edit. Use 50k while developing, 500k for the physical decision,
and exactly one 5M provider-free closeout execution.

### FMR2 — Test the smallest ledger-only path

In a disposable database:

1. Add only the two candidate indexes justified in Section 8.1.
2. Prototype Object-first latest-at-cutoff SQL.
3. Compare every result to the frozen logical oracle.
4. Run 50k and 500k physical plans.
5. Run the decisive 5M case only if 500k shows bounded shape.

Gate FMR2:

- exact candidate parity across current/historical/corrected/merged/access cases;
- no scan or nested loop proportional to tenant Evidence/binding count;
- bounded no-match and rare-intersection work;
- selected-ID hydration remains bounded; and
- 5M plan slope satisfies Section 15.

If all pass, choose Candidate A and skip FMR3/FMR4 projection work. If any fail, preserve the
diagnostic and proceed to Candidate B.

### FMR3 — Add and backfill temporal postings

Only after Candidate A fails:

- add the forward migration;
- implement deterministic backfill and integrity validation;
- add the selected indexes;
- apply migrations from an empty database and from a populated pre-migration database; and
- compare the projection to canonical ledger snapshots at several cutoffs.

Gate FMR3:

- fresh and upgraded databases produce identical projection digests;
- no invalid/overlapping interval survives;
- pre/post correction snapshots match the canonical oracle;
- restricted data is not copied beyond canonical IDs; and
- migration time, rows and index sizes are recorded at 50k/500k.

### FMR4 — Maintain postings atomically

Only for Candidate B:

- extend binding mutation transaction;
- close/insert projection rows for created, corrected, ambiguous and unresolved decisions;
- preserve unchanged replay;
- add fault injection after old-posting close and after new-posting insert; and
- verify rollback leaves canonical and derived rows aligned.

Gate FMR4:

- one committed binding decision has exactly the expected posting interval(s);
- correction closes the prior interval at the new sequence;
- retry returns the original receipt with no additional projection mutation;
- every injected failure rolls back the entire binding/projection/receipt transaction; and
- rebuild produces the same digest as synchronous maintenance.

### FMR5 — Replace Object candidate execution

Implement the selected Object-to-Evidence query behind the existing typed
`RetrievalPathway.OBJECT` handler.

Requirements:

- no public contract change;
- preserve program IDs, candidate receipts and fusion inputs;
- access/snapshot filters precede ranking and limit;
- current and historical Object merge groups work;
- candidate-work exhaustion is typed and receipt-visible;
- selected candidates hydrate through `_load_candidate_state(...)`; and
- logical output matches the small full-state oracle.

Gate FMR5:

- pathway conformance, exposure, temporal and merge tests pass;
- adversarial FMR0 plan now passes bounded work;
- no hidden candidate changes accessible rank or omission shape;
- output is byte-identical across replay and worker completion order; and
- source tests contain no remaining normal-call reference to the obsolete correlated filter.

### FMR6 — Cut over every active candidate consumer

Update bootstrap, iterative Search and optional acceleration to the selected helper. Run targeted
consumer tracing again after edits.

Gate FMR6:

- assimilation, source-revision reconciliation, identity reconciliation and answer bootstrap pass
  focused PostgreSQL integration tests;
- optional vector candidates cannot bypass Object/access/snapshot filtering;
- normal composition has exactly one Object Evidence candidate path;
- no feature flag or compatibility dual read remains; and
- the old correlated query is deleted, not left dormant.

### FMR7 — Close physical scale at the accepted 500,000-Evidence boundary

The frozen FMR1 assay passed at 50k and 500k on clean committed executable bytes. A 5M attempt was
interrupted during fixture construction. Its failed receipt and retained database are preserved.
Per explicit user direction, do not rerun it and do not describe it as passed.

The receipt must contain:

- commit and dirty status;
- migration and runtime digests;
- PostgreSQL version and relevant settings;
- fixture seed/version/digest;
- exact row/index counts and on-disk sizes;
- query cases and expected IDs;
- `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)` digests;
- rows, loops, buffers, temporary I/O and elapsed diagnostics;
- candidate-work/result limits and exhaustion reasons;
- access/snapshot/merge/correction invariant results;
- replay digests;
- failed invariant names; and
- zero provider calls.

Closeout artifact:

`artifacts/retrieval/object-evidence-five-million-v1/provider-free-receipt.json`

The closeout artifact links the immutable 50k and 500k passes and the interrupted 5M receipt by
SHA-256. The accepted boundary is 500k; the retained 5M database remains diagnostic evidence and is
not automatically deleted or committed as a dump.

### FMR8 — Evaluate the smaller semantic hot path (deferred)

Do not implement this package now. Retain the current full semantic bootstrap portfolio. Resume only
when a separate measured semantic or context-cost failure justifies a paired comparison. If resumed,
create a provider-free comparison of:

- current full bootstrap portfolio;
- bounded trigger Evidence + Object State + current Proposition/Object Evidence neighborhood; and
- identical corpus, snapshot, budgets and deterministic model responses.

Required cases:

- routine no-change;
- correction;
- conflicting reports;
- delayed corroboration;
- source revision;
- old fact reactivation requiring explicit Search;
- restricted relevant history; and
- long-document trigger.

Gate FMR8:

- no loss of mandatory trigger/correction context;
- explicit Search recovers historical Evidence when current neighborhood is insufficient;
- State remains orientation only;
- deterministic semantic effects and receipts match frozen expectations;
- prompt/context size decreases or remains bounded; and
- no live-model or production-quality claim is made.

If a later live comparison is useful, obtain fresh explicit authorization, freeze a call cap and
version the candidate. FMR8 provider-free success never authorizes provider calls.

### FMR9 — Closeout and full-corpus prerequisite

Before a new CompanyYear scale v3:

- complete the separate outer signal/cursor atomic replay repair;
- run its focused crash/replay proof;
- confirm the accepted 500k FMR7 boundary remains valid on the combined clean commit;
- create a new execution/configuration digest;
- never resume scale v1 or v2; and
- retain the existing evidence-only provider-free scale control without claiming semantic
  assimilation quality.

Only then may the runbook unblock a fresh 52,047-signal provider-free scale execution.

## 13. Test matrix

### 13.1 Logical Object matching

- one Evidence / one Object;
- one Evidence / four Objects;
- required one-of-many merge-member group;
- required intersection across four representative groups;
- duplicate Object requirement;
- empty group short-circuit;
- no candidate;
- fewer candidates than K;
- more candidates than K with stable top-K; and
- identical insertion-order permutations.

### 13.2 Binding time

- initial resolved bind;
- resolved-to-resolved correction;
- resolved-to-ambiguous correction;
- resolved-to-unresolved correction;
- ambiguous-to-resolved correction;
- unchanged replay;
- snapshot immediately before correction;
- snapshot at correction sequence;
- snapshot after correction; and
- several corrections to one mention.

### 13.3 Object lineage

- no merge;
- pre-merge snapshot;
- post-merge snapshot;
- two-hop merge;
- Evidence bound under old member ID found through new representative;
- unrelated merged member absent before its cutoff; and
- no destructive posting rewrite on merge.

### 13.4 Authority and visibility

- compartment-visible Evidence;
- compartment-hidden Evidence that would otherwise rank first;
- document visible at catalog/entitlement cutoff;
- document hidden after entitlement change;
- hidden candidate does not consume accessible K;
- hidden population does not change omission counts; and
- principal/access digest mismatch fails closed.

### 13.5 Candidate bounds

- popular Object with many matches;
- rare Object;
- popular + rare intersection;
- four individually popular Objects with one common Evidence;
- four individually popular Objects with no common Evidence;
- result limit reached before work limit;
- work limit reached before result limit with typed omission; and
- candidate count, hydrated count and prompt bytes remain bounded as unrelated data grows.

### 13.6 Persistence and recovery

- migration on empty database;
- migration/backfill on populated database;
- migration replay manifest verification;
- failure after projection close;
- failure after projection insert;
- failure before command receipt;
- duplicate command replay;
- changed-payload command conflict;
- rebuild matches synchronous projection; and
- portable export either verifies or deliberately excludes the rebuildable projection.

### 13.7 Retrieval integration

- bootstrap assimilation Object program;
- bootstrap reconciliation Object program;
- answer bootstrap with explicit Object;
- iterative Search with hard Object constraints;
- lexical program with hard Object constraint;
- source/time program with hard Object constraint;
- optional vector candidate with hard Object constraint;
- selected Evidence binding hydration; and
- deterministic fusion across completion-order permutations.

## 14. Lifecycle accounting

### Added

Depending on FMR2:

- narrowly selected structural indexes; or
- one temporal Object-to-Evidence posting migration/table and selected indexes;
- one physical scale assay script;
- focused logical, migration, fault and physical-plan tests;
- one versioned provider-free 5M receipt; and
- one rebuild/integrity command only if the projection exists.

### Modified

- Object Evidence candidate SQL;
- selected-ID binding hydration indexes if required by physical plans;
- optional candidate Object filtering;
- Object binding write transaction only if projection maintenance is selected;
- migration manifest;
- evaluation/export accounting only when derived-index verification requires it; and
- journey/decision/TODO/learning records when implementation produces material outcomes.

### Superseded

- the normal correlated Evidence-first Object filter;
- the binding-free 100k assay as evidence for Object-path scale; it remains valid lexical scale
  evidence; and
- any claim that result `LIMIT` alone proves bounded Retrieval work.

### Retired/deleted before closeout

- obsolete correlated candidate SQL and helpers;
- temporary prototype queries;
- any implementation-only dual-read selector; and
- test databases from passing small/medium assays unless a retained diagnostic is explicitly useful.

### Deliberately preserved

- all historical migrations;
- canonical Evidence/Object/binding/Memory tables;
- `current_evidence_bindings` current-head role;
- failed scale-v1 and scale-v2 bundles, dumps and databases;
- the original lexical 100k receipt/script and its narrower claim;
- public contracts, prompt versions, configuration defaults and provider controls;
- full-state oracle fixtures until parity cleanup; and
- outer cursor replay failure evidence.

### No change in this work

- provider/model selection;
- live-call authority;
- Evidence, Proposition or State schema semantics;
- semantic mutation/admission authority;
- source connectors and corpus generator;
- global Search budgets;
- deployment configuration; and
- production activation.

### Temporary compatibility

No production compatibility path is permitted. During development, direct test construction may
exercise old and new query functions for oracle comparison. The owner is this work package; the
cleanup gate is FMR6, where normal composition must have exactly one path and the old function is
deleted or isolated as test-only oracle code.

## 15. Physical scale gates

Freeze thresholds in the FMR1 receipt before evaluating candidate implementations.

### 15.1 Plan-shape requirements

Every 5M Object candidate case must show:

- no sequential scan over all tenant Evidence for Object membership;
- no subplan executed once per tenant Evidence row;
- no scan of all tenant binding decisions inside a candidate loop;
- indexed Object/posting access;
- indexed canonical Evidence join;
- access and cutoff predicates before final ranking/limit;
- no unbounded sort or hash spill; and
- selected-ID-only hydration.

### 15.2 Work-slope requirements

The decisive metric is work, not one machine's latency.

- The raw candidate inspection count must never exceed the frozen algorithmic work cap.
- Hydrated primary IDs must not exceed the pathway candidate limit.
- Mandatory closure may exceed primary K only according to existing closure contracts.
- Increasing 50k to 5M rows must not increase inspected candidate rows beyond the same fixed cap.
- Warm-buffer 5M shared-buffer work must remain within a frozen small multiple of the 50k case for
  the same query shape; freeze the exact multiplier before implementation comparison.
- Temporary I/O must remain zero for the normal candidate cases.
- A no-match query must terminate at the same work cap as a successful query.

Wall-clock medians and p95 are recorded across repeated probes but remain diagnostic until a
production-like environment defines an SLO.

### 15.3 Correctness requirements

- exact top-K IDs match the oracle when the work cap is not exhausted;
- work-cap exhaustion is explicit and replay-stable;
- hidden/out-of-snapshot candidates are absent;
- pre/post correction and merge snapshots are exact;
- output bytes and receipt digests replay identically; and
- adding unrelated Evidence cannot change the selected prefix.

## 16. Validation ladder

Follow proportional validation.

During FMR0-FMR5:

- directly affected Retrieval/Object tests;
- migration tests when schema changes;
- scoped Ruff and strict mypy;
- physical 50k assay; and
- `git diff --check`.

During FMR6:

- focused bootstrap/Search/answer/reconciliation integrations;
- optional-vector filtering tests without activating a provider;
- migration replay if applicable; and
- 500k physical assay.

During the accepted FMR7 closeout:

- one clean 500k physical assay; preserve the interrupted 5M attempt without rerun;
- the relevant provider-free integration gate;
- architecture/contract checks;
- the complete repository suite once because a shared Retrieval/persistence boundary changed; and
- no rerun of the 5M assay after documentation-only edits when source/migration bytes and artifact
  digests are unchanged.

FMR8 semantic-neighborhood work begins only after FMR7 and has its own focused proof. It does not
force a second 5M database run unless its executable Retrieval bytes change.

## 17. Observability and immutable evidence

Add per-program diagnostic accounting outside semantic output digests:

- candidate pathway/program ID;
- required Object group count;
- result and candidate-work limits;
- postings/candidates examined;
- candidates rejected by snapshot/access;
- returned candidate count;
- hydrated Evidence/Proposition/closure counts;
- query duration;
- work-limit exhaustion; and
- plan digest in physical assays only.

Avoid logging hidden canonical IDs or content into public receipts. Restricted-case receipts may
record pass/fail and aggregate authorized-safe counts only.

Any failed implementation or scale attempt writes a versioned failed receipt before cleanup. Do not
rewrite a failed receipt after changing schema, query bytes, thresholds or fixture distribution.

## 18. Risks and mitigations

### Risk: a projection becomes silent authority

Mitigation: store IDs/intervals only, canonically rehydrate every result, add rebuild parity and fail
closed on mismatch.

### Risk: candidate cap hides relevant old Evidence

Mitigation: record exhaustion explicitly, preserve iterative precise Search, evaluate correction and
history cases, and do not present bounded candidate retrieval as complete exhaustive truth.

### Risk: popular Objects still cause unbounded work

Mitigation: separate raw work cap from result limit, test popular/no-match cases and reject any plan
whose scans grow with postings population.

### Risk: snapshot correctness is traded for current-head speed

Mitigation: validity intervals or exact latest-at-cutoff ledger logic, pre/post correction tests and
no current-table-only historical reads.

### Risk: access filtering after K starves visible results

Mitigation: apply canonical authorization inside candidate SQL before rank/limit and test hidden
higher-ranked distractors.

### Risk: synchronous projection maintenance slows ingestion

Mitigation: measure the binding write delta at 50k/500k, keep one compact posting row per resolved
binding/Object decision, add only proven indexes and avoid background dual-write machinery.

### Risk: a query rewrite and projection both survive

Mitigation: FMR2 is a decision gate, FMR6 requires one active path, and closeout searches every
producer/consumer before deleting obsolete code.

### Risk: the physical repair is mistaken for semantic assimilation proof

Mitigation: FMR7 is provider-free storage/Retrieval scale only. FMR8 and any bounded live canary are
separate quality gates. A 5M index receipt proves neither five million semantic writes nor company
understanding.

## 19. Rollout, rollback and cleanup

This repository is pre-production. Do not add a permanent rollout flag.

1. Freeze FMR0/FMR1 diagnostics.
2. Select Candidate A or B through FMR2.
3. Implement the selected path and pass small parity.
4. Cut over all active consumers on the branch.
5. Remove the obsolete correlated path.
6. Apply migrations to fresh and upgraded disposable databases.
7. Pass 500k, then the one 5M closeout assay.
8. Run the shared-boundary integration/full gate once.
9. Update records and commit the immutable receipt.

Before any external deployment, rollback is a code revert plus a forward migration if a deployed
projection must be retired. Never edit or delete the historical migration. Because the projection
is derived, canonical data requires no rollback.

If Candidate B is selected and later retired, its exact cleanup gate is:

- all candidate consumers moved to a replacement proven on the same logical/physical matrix;
- projection reads and synchronous writes removed;
- a new forward migration drops the derived table/indexes;
- canonical binding tables and historical migrations preserved; and
- TODO/decision records updated with replacement evidence.

## 20. Stop conditions

Stop and preserve evidence when any of these occurs:

- logical parity requires weakening snapshot or access predicates;
- the ledger-only path remains history-proportional;
- the posting path remains history-proportional in common/no-match cases;
- projection maintenance cannot be atomic with binding decisions;
- migration backfill cannot reconstruct exact validity intervals;
- hidden rows affect visible rank, limits or receipt shape;
- the 5M work cap is exceeded;
- selected-ID hydration regresses to tenant-wide loading;
- semantic-neighborhood simplification loses a frozen correction/history case; or
- a fresh full-corpus run is proposed before outer cursor replay is proved.

Do not “solve” a stop by raising result/work limits, adding a retry loop, advancing the corpus cursor
by hand, weakening command digests or hiding the failed query plan.

## 21. Expected outcome

At completion, a normal signal about four Objects should cause:

```text
four trusted Object groups
  -> a bounded number of indexed posting/candidate reads
  -> at most the declared candidate portfolio
  -> canonical access/snapshot validation
  -> bounded closure and context
```

The same operation should perform essentially the same amount of logical database work with 50,000
or 5,000,000 tenant Evidence rows. PostgreSQL remains the correctness and candidate baseline.
External search infrastructure, partitioning and vectors remain unnecessary until a later measured
gate demonstrates a concrete deficit.
