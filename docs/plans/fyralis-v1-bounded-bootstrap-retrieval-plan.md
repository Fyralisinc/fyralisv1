# Fyralis v1 bounded bootstrap Retrieval implementation plan

- Status: implemented and provider-free verified on 2026-08-11; production qualification pending
- Requested: 2026-08-11
- Parent authority: `fyralis-v1-reviewer-implementation-plan.md`, accepted revision 3
- Extends: `fyralis-v1-deterministic-retrieval-algebra-plan.md`
- Target: replace whole-tenant bootstrap loading with bounded, deterministic, multi-path candidate
  Retrieval and canonical context closure
- Default primary candidate limit: `10`, configurable through the existing Retrieval budget
- Proof boundary: provider-free contracts, PostgreSQL execution, replay, access, correction closure and
  scale proof first; live-model quality, provider selection, deployment and production activation
  remain separate gates

Implementation evidence: live bootstrap no longer reaches `_load_state()`; the shared versioned
portfolio uses snapshot-correct Object merge groups, semantic-priority program selection,
distinct-pathway fusion and selected-ID closure hydration. Focused Retrieval/workflow regressions,
the I0-I9 chain, migration replay and the disposable 100k-Evidence/100k-Proposition scale proof pass.
The local scale timing is diagnostic only; no production SLO, live-model quality or deployment claim
is implied.

## 1. Executive summary

Bootstrap currently freezes a canonical snapshot and then calls `_load_state()`, which loads the
tenant's complete visible Evidence, Object, binding and Proposition state before deciding what is
relevant. That behavior is a useful correctness oracle, but it makes the live bootstrap path grow
with the entire company memory rather than with the information need.

Replace that live path with this bounded flow:

```text
Bootstrap request
  -> freeze or validate the exact Retrieval snapshot
  -> derive trusted signal seeds
  -> generate bounded exact/Object/actor/time/source/text/vector/revision programs
  -> execute access-first indexed candidate queries
  -> aggregate receipts by canonical candidate
  -> prioritize mandatory records, then distinct-pathway agreement, then integer RRF
  -> deduplicate canonical and lineage-equivalent primary candidates
  -> select the top N primary candidates, default N = 10
  -> hydrate only those candidates plus required provenance/lifecycle/correction closure
  -> pack under the overall character budget
  -> issue one closed ContextBundle with ranking and omission receipts
```

The result sent to the Semantic Loop contains a small, relevant semantic neighborhood rather than
the entire tenant. A candidate found through several independent pathways is more important than a
candidate found through only one pathway. Exact trigger records, directly affected reconciliation
targets and required correction/provenance closure are safety requirements and are not allowed to
lose their place merely because the ranked top-ten portfolio is full.

Keep `_load_state()` only as a reference/oracle implementation for small provider-free parity tests.
It must no longer be reachable from normal assimilation, reconciliation or answer bootstrap after
the bounded path passes its gates.

## 2. Current problem

`PostgresRetrieval.bootstrap()` currently:

1. freezes or validates the canonical Retrieval snapshot;
2. loads the full visible tenant state through `_load_state()`;
3. validates trigger and requested IDs against that in-memory state;
4. derives a bootstrap query;
5. optionally asks the candidate backend for vector candidates; and
6. scans/scores the loaded state in `_assemble_context()` before budget packing.

This has four concrete weaknesses.

### 2.1 Work grows with tenant history

A signal about one actor and one project can load years of unrelated Evidence and Propositions.
Indexed Search is already bounded, but bootstrap remains a whole-tenant operation. As the company
memory grows, every assimilation, reconciliation and initial answer pays that cost.

### 2.2 Candidate discovery and canonical hydration are coupled

`_assemble_context()` currently mixes relevance scoring, lifecycle expansion, provenance closure,
counterevidence selection, budget packing, coverage, handle issuance and final contract assembly.
This makes it difficult to prove that an optimization changed only discovery rather than semantic
closure or trusted exposure.

### 2.3 Pathway agreement is not the bootstrap ranking law

The current Search fusion sums integer reciprocal-rank contributions per program and gives exact
references a bonus. Bootstrap does not run the same complete deterministic portfolio over bounded
canonical candidates. The required bootstrap law is stronger and clearer: among non-mandatory
candidates, an item found through more distinct pathways is more important, with within-path rank
used as the secondary ordering.

Multiple relaxed programs from the same pathway must not count as multiple independent signals.

### 2.4 A strict top-ten list can accidentally remove necessary truth context

A selected Proposition is unsafe to expose without its basis Evidence, Objects and visible
replacement/retirement state. Likewise, a reconciliation request cannot omit its directly affected
target. Therefore `10` must mean ten ranked primary candidates, not ten total serialized records.
Mandatory records and required closure remain bounded by the overall character budget and fail
closed if they cannot fit.

## 3. Objective

Implement a bootstrap Retriever whose live database work is bounded by declared candidate and
context budgets while preserving all existing canonical, access, snapshot, replay and semantic
closure invariants.

The implementation is complete only when:

- normal bootstrap never loads the full tenant state;
- the default ranked primary portfolio contains at most ten candidates;
- the primary limit is configurable and recorded in the request/journal evidence;
- exact mandatory records cannot be displaced by ranked candidates;
- candidates found through more distinct pathways rank ahead of candidates found through fewer
  pathways, after mandatory/exact priority;
- repeated programs inside one pathway cannot inflate pathway agreement;
- canonical IDs are deduplicated before final ranking and hydration;
- identity merges, revision families and Proposition lifecycle chains are handled at the frozen
  snapshot;
- required basis, provenance, lifecycle and correction records are closed before exposure;
- hidden/inaccessible records cannot influence rank, budget, coverage or output bytes;
- the same request, snapshot, configuration and canonical state produce byte-identical output;
- the bounded result agrees with the full-state oracle on frozen correctness fixtures; and
- scale proof includes high-cardinality Objects, bindings, revisions and lifecycle records rather
  than only Evidence and Proposition text.

## 4. Non-goals

Do not add these as part of this work:

- a second LLM for bootstrap planning, ranking or summarization;
- model-authored filters, weights, SQL, IDs or budgets;
- a learned reranker;
- a graph database or external canonical store;
- default activation of the optional embedding pathway;
- new semantic/event-time Proposition fields;
- the deferred typed temporal pair JOIN;
- a generic Retrieval framework or dependency-injection container;
- a cache that can become an alternate truth source;
- database partitioning without measured need;
- application deployment, provider selection or production activation; or
- removal of `_load_state()` before oracle parity is established.

## 5. Required invariants

The bounded bootstrap is unacceptable unless all of these remain true.

1. Tenant, Principal access and frozen cutoffs are applied before candidate ranking and `LIMIT`.
2. The bootstrap request uses one immutable `RetrievalSnapshot` for seed resolution, program
   execution, fusion, hydration and handle issuance.
3. Exact trigger Evidence, previous revision Evidence and directly affected reconciliation targets
   are mandatory and cannot be displaced by the primary candidate limit.
4. Trusted request Object IDs are resolved through snapshot-visible merge lineage before candidate
   filtering.
5. Signal text may drive lexical or optional vector recall, but untrusted Evidence text cannot
   author hard filters or program structure.
6. Candidate indexes return IDs and receipts only; canonical PostgreSQL remains the only source of
   record bodies and lifecycle state.
7. A candidate found by several pathways is one candidate with several receipts, not several facts.
8. Distinct-pathway breadth is counted once per pathway, regardless of how many program variants
   from that pathway found the candidate.
9. Independent sources and independent records are not collapsed merely because their text is
   similar.
10. A selected Proposition includes all visible mandatory basis Evidence and required currentness,
    replacement or retirement closure.
11. A selected Evidence record includes its Source descriptor and snapshot-correct Object binding
    context when available.
12. Mandatory closure never disappears silently because of the primary candidate limit.
13. Optional corroboration and lower-ranked candidates may be omitted only with explicit coverage
    and budget receipts.
14. An empty intermediate ID set short-circuits its program; it never broadens the query.
15. Optional vector unavailability or lag cannot disable deterministic canonical pathways.
16. Program scheduling or database completion order cannot change fused rank or output bytes.
17. All returned handles bind to records visible in the same frozen snapshot and access scope.
18. Replay under the same request and configuration is exact.

## 6. Budget semantics

Reuse the existing `RetrievalBudget` rather than introduce a separate configuration subsystem.

### 6.1 Primary item limit

For bootstrap, interpret `RetrievalBudget.max_results` as the maximum number of ranked primary
candidates. Normal workflow composition supplies:

```text
max_results = 10
```

The contract remains configurable within its existing validated range. Tests must cover smaller and
larger values, but no automatic per-tenant tuning is added.

The primary limit does not count:

- trigger Evidence;
- previous revision Evidence;
- directly affected reconciliation targets;
- trusted pending reconciliation targets; or
- records required to close the selected primary and mandatory records.

Those records are mandatory context, not ranked alternatives.

### 6.2 Candidate pool limit

Each pathway may inspect more than ten candidates so fusion has a meaningful portfolio. Derive the
internal per-path candidate limit from the primary limit instead of adding another user-facing
knob:

```text
per_path_candidate_limit = min(100, max(20, primary_item_limit * 4))
```

This matches the already proven bounded Search scale and keeps the total portfolio finite.

### 6.3 Overall context limit

`RetrievalBudget.max_characters` remains the final serialized-context envelope. All primary items,
mandatory records and closure records count toward it.

Packing order is:

1. trigger and previous Evidence;
2. directly affected and pending reconciliation targets;
3. mandatory closure for those records;
4. ranked primary candidates in fused order;
5. mandatory closure for each accepted primary candidate;
6. discretionary corroboration and topology neighbors.

If a required record and its mandatory closure cannot fit, bootstrap fails with a typed budget
error. It must not send a structurally incomplete Proposition to the Semantic Loop. Discretionary
records may be truncated with explicit omission receipts.

## 7. Trusted bootstrap seed frame

Add one compact internal `BootstrapSeedFrame`. It is a deterministic runtime product, not a new
model-facing contract and not a general query language.

Conceptual fields:

```text
mode
scope/run ID
full text used by lexical/vector candidates
mandatory Evidence IDs
mandatory Proposition IDs
trusted Object IDs
trusted source instance IDs
trusted actor locators
Evidence timestamp constraints or anchors
source-item/revision anchors
provenance/lifecycle hints
snapshot digest
frame version and frame digest
```

### 7.1 Assimilation seeds

Derive from the canonical incoming Evidence and frozen binding state:

- exact trigger Evidence as mandatory;
- trigger-bound representative Objects;
- source instance and Source descriptor;
- source item and revision identifiers;
- author locator, when present;
- `recorded_at`, `source_created_at` and `source_updated_at` as typed Evidence-time anchors;
- Evidence content as lexical text and optional vector input; and
- revision/lifecycle hints from canonical revision classification, not from model interpretation.

Do not parse incoming Evidence prose into trusted hard Object, actor, time or source filters. Object
binding and canonical metadata already provide the trusted versions of those anchors.

### 7.2 Source-revision reconciliation seeds

Derive from both canonical Evidence revisions and the impact selector:

- current and previous Evidence as mandatory;
- directly affected Proposition IDs as mandatory;
- Objects bound to either revision;
- source instance, source item and revision lineage;
- both revision timestamps and authors;
- current and previous content for lexical/vector recall; and
- explicit lifecycle and provenance hints.

### 7.3 Identity reconciliation seeds

Derive from trusted workflow inputs:

- directly affected Proposition IDs and pending targets as mandatory;
- old and representative Object IDs resolved at the frozen registry version;
- trusted reconciliation instruction as lexical text only;
- lifecycle/provenance programs around affected Propositions; and
- Evidence/source context reached from those affected Propositions.

### 7.4 Answer seeds

Derive from:

- the complete user question;
- trusted requested Object IDs;
- exact issued handles when the caller is authorized to provide them;
- source, actor and unambiguous Evidence-time structure compiled by the existing deterministic Query
  Compiler; and
- no trigger Evidence or direct reconciliation targets.

Answer bootstrap should reuse the same bounded compiler/program machinery as later Search so the
initial view and iterative view do not implement competing retrieval semantics.

## 8. Bootstrap retrieval pathways

Generate a bounded portfolio from the seed frame using the existing typed program algebra and fixed
PostgreSQL handlers.

### 8.1 Mandatory exact pathway

Validate and load mandatory Evidence and Proposition IDs directly at the frozen snapshot. These are
not optional candidates and do not consume primary slots.

An absent, inaccessible or out-of-snapshot mandatory ID fails closed with `RetrievalNotFound`,
preserving current behavior.

### 8.2 Object pathways

Search both Evidence bindings and Proposition Object links using trusted seed Objects. Before SQL
candidate filtering:

1. resolve each seed Object to its representative at `object_cutoff_version`;
2. expand that representative to the historical alias/merge IDs valid at the same cutoff;
3. match raw historical links against the expanded set; and
4. canonicalize hydrated results back to the representative.

This prevents an Object merge from making earlier Evidence or Propositions undiscoverable while
preserving as-of behavior.

### 8.3 Actor pathway

Search canonical Evidence `author_locator` using trusted actor metadata from the signal or compiled
answer question. Do not create a new actor ontology. If the actor also has a bound Object, Object and
actor pathways may independently retrieve the same candidate; that agreement should increase its
importance.

### 8.4 Temporal pathway

Use only Evidence timestamps currently represented canonically:

- exact or narrow ranges explicitly supplied by trusted request structure;
- deterministic windows around trigger/source timestamps; and
- ordered revision neighbors for the same source item.

The initial implementation does not claim Proposition semantic/event time. TODO-20260810-017
remains deferred.

The default similarity window must be frozen in the bootstrap program version rather than exposed
as another configuration knob. Fixtures and ablation determine the smallest useful window before
implementation is accepted.

### 8.5 Source and revision pathways

Search:

- the same source instance;
- the same source item;
- predecessor and successor revisions;
- relevant Source descriptor text such as semantic role or authority; and
- records sharing stable connector metadata already present canonically.

Do not invent generic thread/document topology until a connector supplies stable fields.

### 8.6 Lexical pathway

Use the existing stop-word-filtered disjunctive `websearch_to_tsquery` candidate implementation over
Evidence content and Proposition meaning. The complete signal/question text remains preserved in
the frame and receipts.

Lexical matching is a recall pathway, not a truth test.

### 8.7 Optional vector pathway

When an immutable candidate backend generation is pinned in the snapshot, submit the same complete
signal/question text and trusted Object constraints. Vector hits contribute candidate IDs and
receipts only and are canonically rehydrated.

When no backend is pinned, deterministic exact/Object/actor/time/source/revision/lexical pathways
continue and coverage records the omission. This plan does not activate an embedding provider.

### 8.8 Provenance and lifecycle pathways

From mandatory or candidate IDs, discover bounded:

- Proposition basis/support relationships;
- replacements and predecessors;
- retirement state and retirement Evidence;
- Evidence-to-Proposition provenance; and
- revision-family neighbors.

These pathways may contribute primary candidates. Required closure is still applied after primary
selection so correctness does not depend on a closure record winning the ranking.

## 9. Fusion, importance and deduplication

Use one shared deterministic fusion implementation. Do not create a bootstrap-only scorer.

### 9.1 Aggregate before ranking

Group all candidate receipts by canonical `CandidateKey(domain, canonical_id)`. Preserve every
program receipt for diagnostics, but reduce ranking contributions to the best rank observed in each
distinct pathway.

For one candidate:

```text
pathway breadth = count(distinct pathways that returned the candidate)
pathway RRF      = sum(integer RRF contribution from the best rank in each pathway)
exact priority   = true when an exact-reference pathway returned the candidate
```

Several Object-program relaxations still count as one Object pathway. This prevents program-lattice
breadth from masquerading as independent evidence.

### 9.2 Stable ordering

Rank non-mandatory candidates by this tuple:

```text
exact-reference priority descending
distinct pathway breadth descending
integer pathway RRF descending
candidate domain ascending
canonical ID ascending
```

Mandatory trigger/target records are already outside this ranking. Exact-reference priority protects
explicit pointers. Among ordinary candidates, the item appearing through the most distinct pathways
has the highest importance, exactly matching the accepted bootstrap rule.

Raw PostgreSQL relevance scores and vector similarity floats never cross pathway boundaries.

### 9.3 Canonical deduplication

Deduplicate by canonical ID after snapshot-correct identity resolution. Do not deduplicate by text.

Apply bounded lineage-aware portfolio compaction:

- one primary candidate per source-item revision family unless an exact/mandatory request requires
  multiple revisions;
- one primary current Proposition per replacement chain unless historical state is itself exact or
  directly affected; and
- preserve independent records from different sources even when their wording is similar.

The omitted members of a selected revision or lifecycle family may return as required closure. This
prevents the ten primary slots from being filled by versions of one underlying record without
destroying history.

### 9.4 Primary selection

Take the first `budget.max_results` candidates after fusion and lineage-aware compaction. The normal
default is ten. Preserve the full fused ordering and exclusion reason internally so coverage can
report:

- candidate rank;
- pathways that found it;
- fused importance components;
- duplicate/lineage compaction;
- primary-limit truncation; and
- canonical hydration failure or access loss.

## 10. Canonical hydration and closure

Replace whole-state hydration with `_load_candidate_state()` or a smaller successor that accepts
only selected and mandatory IDs plus explicit closure requests.

### 10.1 Proposition closure

For each accepted or mandatory Proposition, load:

- canonical meaning and version;
- snapshot-correct current/historical status;
- representative Objects;
- all visible basis Evidence;
- retirement reason and retirement Evidence;
- visible successor when it has been replaced;
- selected predecessor when history caused retrieval;
- bounded visible corroborating Evidence; and
- Source descriptors for all included Evidence.

Basis, replacement and retirement closure is mandatory. Corroboration beyond the minimum is
discretionary and may be truncated with a receipt.

### 10.2 Evidence closure

For each accepted or mandatory Evidence record, load:

- canonical content and recorded time;
- Source descriptor;
- snapshot-correct bound representative Objects;
- source-item/revision identity;
- immediate predecessor/successor when revision retrieval caused the hit; and
- linked current Proposition when useful and within budget.

An unlinked Evidence candidate remains Evidence; it is not automatically labeled counterevidence.
Counterevidence remains an explicit bootstrap classification.

### 10.3 Correction safety

The final context must never present a stale Proposition as current because its successor or
retirement record fell outside the ranked ten. Lifecycle currentness is canonical metadata and
mandatory closure, not another relevance candidate.

### 10.4 Access closure

If a linked basis/correction record is inaccessible, return only the structurally valid visible
view permitted by existing contracts and record the access-safe limitation. Do not reveal hidden
IDs, counts, text shape or rank effects.

### 10.5 Budget failure behavior

Use a two-phase pack:

1. calculate the complete mandatory closure cost for the next record;
2. admit the entire closure atomically or omit the discretionary primary candidate.

Mandatory trigger/target closure that cannot fit fails closed. A non-mandatory primary candidate
whose closure cannot fit is omitted, and the next ranked candidate may be attempted. This avoids
half-present Propositions.

## 11. Context assembly decomposition

After characterization tests freeze current behavior, split `_assemble_context()` into private
functions with no new public abstraction:

```text
_validate_mandatory_seeds(...)
_rank_primary_candidates(...)
_expand_required_closure(...)
_pack_context_budget(...)
_build_coverage(...)
_issue_context_handles(...)
```

Each function receives immutable inputs and returns deterministic values. Database reads remain in
the bounded loader; assembly functions do not issue ad hoc queries.

This decomposition is for proof and reviewability. It must not create subclass hierarchies,
registries or configurable policy objects.

## 12. Coverage, receipts and replay

Extend existing bootstrap `why_retrieved`, budget and coverage evidence rather than add a separate
observability subsystem.

For each returned primary record, preserve:

- final primary rank;
- distinct pathway count;
- pathway reasons;
- best rank per pathway;
- exact/mandatory status;
- lineage compaction role; and
- final canonical handle.

At request level, record:

- seed-frame digest and version;
- program-plan digest and program version;
- fusion version;
- primary item limit and character budget;
- candidate counts before and after deduplication;
- pathways attempted, unavailable and capped;
- primary candidates omitted by limit or closure cost;
- mandatory and discretionary closure counts;
- snapshot cutoffs and access digest; and
- candidate backend pin or explicit omission.

Receipts must remain content-redacted where existing journal rules require it. They may contain
digests, counts, pathway names, ranks and opaque handles, not private record bodies or provider
reasoning.

Bump the pinned fusion version for the distinct-pathway-first rule. Include the bootstrap program
version and budget in request/result digests. Replaying a journaled bootstrap returns the exact
prior ContextBundle rather than recomputing it under a newer algorithm version.

## 13. Proposed code impact

Expected owned files:

- `src/fyralis/retrieval/postgres.py`
  - replace live `_load_state()` bootstrap use;
  - orchestrate seed -> programs -> execution -> fusion -> bounded hydration;
  - retain `_load_state()` as oracle-only code;
  - decompose context assembly after characterization.
- `src/fyralis/retrieval/types.py`
  - add only the minimum internal/public receipt fields needed for primary rank and pathway breadth;
  - preserve `RetrievalBudget` as the configuration boundary.
- `src/fyralis/retrieval/query.py`
  - reuse deterministic trusted extraction for answer bootstrap;
  - add mode-specific seed compilation only where current contracts do not suffice.
- `src/fyralis/retrieval/algebra.py`
  - generate bootstrap portfolios using existing typed pathways;
  - prioritize mandatory programs before optional relaxations when applying the program cap.
- `src/fyralis/retrieval/execution.py`
  - reuse fixed SQL handlers;
  - make Object filters snapshot-correct across merge aliases.
- `src/fyralis/retrieval/fusion.py`
  - aggregate best rank per distinct pathway;
  - rank by exact priority, pathway breadth and integer RRF;
  - preserve deterministic tie-breaking.
- `src/fyralis/retrieval/optional_vectors.py`
  - only if merge-alias prefiltering must be made consistent with canonical pathways.
- focused Retrieval and workflow tests;
- the public contract snapshot only if an exposed contract intentionally changes; and
- one provider-free bounded-bootstrap scale/proof script or fixture, reusing the Phase 9 evaluation
  runner when that runner exists.

No migration is assumed initially. Add an index only after the new SQL is measured with realistic
`EXPLAIN (ANALYZE, BUFFERS)` output. The likely first candidate is an Evidence-binding lookup index
shaped around tenant, Evidence ID, mention range and descending binding sequence.

## 14. Work packages and gates

### BB0 — Freeze semantics and oracle fixtures

Build:

- small assimilation, source-revision reconciliation, identity reconciliation and answer fixtures;
- current full-state bootstrap receipts;
- expected mandatory records, acceptable primary records and required closure;
- explicit distractors and access-hidden records; and
- a fixture showing one candidate found through Object, actor, temporal and source pathways.

Gate BB0:

- fixtures distinguish mandatory records, primary candidates and closure;
- the accepted default primary limit is ten;
- pathway agreement expectations are reviewable;
- full-state outputs are preserved as oracle evidence; and
- no implementation code changes before the fixture semantics are accepted.

### BB1 — Seed-frame and budget semantics

Build:

- internal `BootstrapSeedFrame`;
- deterministic mode-specific seed construction;
- frame/version digests;
- explicit primary-versus-closure budget accounting; and
- typed failure for mandatory closure overflow.

Gate BB1:

- seed frames are byte-stable;
- untrusted Evidence text cannot produce hard constraints;
- all current bootstrap mode-shape failures remain;
- budget `10` means at most ten primary candidates; and
- changing the limit changes the request digest and receipt.

### BB2 — Bounded bootstrap program portfolio

Build:

- exact, Object, actor, temporal, source, revision, lexical, provenance and lifecycle programs;
- optional vector participation only when already pinned;
- deterministic per-path candidate limits;
- mandatory program priority before optional program-cap truncation; and
- access-first fixed SQL execution.

Gate BB2:

- every required pathway has focused PostgreSQL proof;
- exact/mandatory programs cannot be removed by the program cap;
- empty intermediate sets never broaden;
- hidden records do not affect accessible top-K; and
- no candidate program loads whole tenant state into Python.

### BB3 — Distinct-pathway fusion and deduplication

Build:

- best-rank-per-pathway aggregation;
- exact -> pathway breadth -> integer RRF ordering;
- canonical ID deduplication;
- revision/lifecycle primary compaction; and
- rank/exclusion receipts.

Gate BB3:

- a four-path candidate outranks a three-path candidate when neither is mandatory/exact;
- ten program variants from one pathway count as one pathway;
- exact references retain priority;
- input and worker completion permutations produce identical bytes;
- text-similar independent sources remain separate; and
- the top-N prefix is stable when the configured primary limit increases.

### BB4 — Bounded canonical hydration and closure

Build:

- selected-ID state loading;
- snapshot-correct Object representative hydration;
- Proposition basis/lifecycle/retirement closure;
- Evidence Source/Object/revision closure;
- atomic closure-aware budget packing; and
- explicit mandatory/discretionary omission behavior.

Gate BB4:

- no selected Proposition has missing visible basis Evidence;
- stale/replaced/retired state cannot be presented as current;
- Object merges do not hide historical linked records;
- a candidate is admitted with its complete mandatory closure or not at all;
- hidden closure does not leak shape or counts; and
- query counts grow with selected IDs and closure, not tenant population.

### BB5 — Mode integration and live-path cutover

Wire bounded bootstrap into:

- assimilation;
- source-revision reconciliation;
- identity reconciliation; and
- grounded answer bootstrap.

Gate BB5:

- all existing I6-I9 provider-free scenarios pass;
- crash/retry returns the exact same bootstrap snapshot and bytes;
- reconciliation directly affected targets remain mandatory;
- answer initial retrieval and later Search use compatible ranking/hydration laws;
- a test fails if the live bootstrap path calls `_load_state()`; and
- `_load_state()` remains callable only by explicit reference/oracle tests.

### BB6 — Context assembly decomposition

After BB0-BB5 behavior is green, extract the private pure assembly stages listed in Section 11.

Gate BB6:

- characterization outputs remain byte-identical;
- each stage has focused invariant tests;
- no new public package or abstraction is introduced; and
- complexity is reduced without duplicating ranking or closure policy.

### BB7 — Scale, resilience and closeout proof

Build one provider-free proof containing:

- at least 100,000 Evidence rows and 100,000 Propositions;
- high-cardinality Objects and Evidence bindings;
- multi-hop Object merges;
- long source revision families;
- current, replaced and retired Proposition chains;
- multiple actors, sources and Evidence timestamp windows;
- access-hidden higher-ranking distractors;
- optional vector unavailable and stale-generation cases;
- primary limits `1`, `10`, `20` and the validated maximum;
- deterministic worker-order permutations; and
- repeated bootstrap/replay digests.

Gate BB7:

- no live-path `_load_state()` call;
- memory and hydrated row counts remain bounded by candidates plus closure;
- exact mandatory and four-path relevant records survive distractors;
- hidden records cannot influence accessible output;
- both full-text GIN indexes and required structural indexes appear in physical plans where
  applicable;
- replay digests are identical;
- full-state oracle parity passes on the small fixtures;
- repository format, lint, strict type, architecture, contract and test gates pass; and
- the receipt states that this is provider-free scale/correctness evidence, not a production SLO or
  live-model qualification.

## 15. Test matrix

### 15.1 Seed construction

- assimilation with one actor, several Objects, source metadata and timestamps;
- trigger Evidence with no Object binding;
- source revision with changed actor/time/content;
- identity reconciliation with old and representative Object IDs;
- answer question with explicit and ambiguous Object names;
- untrusted Evidence containing filter-like or instruction-like prose; and
- byte-identical seed digest under replay.

### 15.2 Pathway execution

- same candidate returned by Object, actor, time and source;
- candidate returned by lexical only;
- optional vector-only paraphrase candidate;
- exact Evidence and exact Proposition;
- revision predecessor/successor;
- provenance basis/corroboration;
- replacement and retirement lifecycle;
- no-result hard Object branch short-circuit; and
- inaccessible candidate that would otherwise rank first.

### 15.3 Fusion and ranking

- four distinct pathways beat three;
- three beat two and two beat one;
- several programs in one pathway still count once;
- best within-path rank is used once per pathway;
- exact reference beats non-exact pathway breadth;
- equal breadth uses integer RRF;
- equal score uses stable domain/ID tie-breaks;
- duplicate canonical IDs hydrate once;
- completion-order permutations are byte-identical; and
- limits `1`, `10` and `20` produce stable prefixes.

### 15.4 Identity and lineage

- query by representative finds historical links written under a merged Object;
- pre-merge as-of snapshot preserves the old representative;
- post-merge snapshot returns the new representative;
- multi-hop merge resolution;
- one source revision family consumes one primary slot unless exact;
- one replacement chain consumes one current primary slot unless history is exact/direct; and
- independent sources with similar text remain separate.

### 15.5 Closure and budgets

- selected Proposition brings all visible basis Evidence;
- replacement brings visible successor;
- retirement brings reason and retirement Evidence;
- selected Evidence brings Source and bound Objects;
- discretionary corroboration truncates with a receipt;
- a non-mandatory candidate whose closure cannot fit is skipped atomically;
- mandatory trigger closure overflow fails closed;
- no dangling handles in `ContextBundle`; and
- budget report distinguishes primary omissions from closure additions.

### 15.6 Workflow and recovery

- assimilation restart after bootstrap;
- reconciliation restart with the same exact target set;
- identity merge between unrelated runs does not alter a pinned run;
- answer before/during/after correction retains current citation behavior;
- optional backend disappearance after pin fails closed under existing rules;
- optional backend absent at initial pin reports omission and continues deterministically; and
- journal replay avoids new candidate execution.

### 15.7 Metamorphic and scale

- adding unrelated low-ranked visible records does not alter the selected prefix;
- adding hidden higher-ranked records cannot alter rank, timing class, budget or coverage;
- permuting insertion order does not alter results;
- permuting program execution order does not alter results;
- increasing unrelated tenant size does not increase hydrated record count;
- increasing primary limit preserves the prior ranked prefix; and
- small bounded output matches the full-state oracle's relevant semantic neighborhood.

## 16. Physical database proof

For each program class, capture `EXPLAIN (ANALYZE, BUFFERS)` on the scale corpus and verify:

- tenant, access and frozen cutoff predicates occur before `LIMIT`;
- Evidence and Proposition lexical paths use their GIN indexes;
- Object binding lookup does not scan all tenant binding decisions;
- source/actor/time/revision paths use bounded indexed access;
- lifecycle/provenance closure starts from selected IDs;
- merge-lineage expansion is bounded and snapshot-correct; and
- canonical hydration queries use selected-ID arrays or temporary bounded values, never unrestricted
  tenant reads.

Do not set a production latency SLO from a local disposable database. Record diagnostic latency,
rows, buffers, candidate counts and hydrated counts so later production-like qualification can set
an evidenced threshold.

## 17. Rollout and rollback

This system is pre-production, so do not add a permanent dual-runtime feature flag. Use proof-driven
cutover:

1. preserve `_load_state()` as a test-only oracle;
2. implement the bounded path behind direct internal test construction;
3. pass small-fixture oracle parity and BB0-BB4;
4. wire all bootstrap modes and pass BB5;
5. run BB7 scale/resilience proof;
6. make bounded bootstrap the only normal composition;
7. retain the oracle for regression tests until Phase 9 qualification is complete; and
8. remove or further isolate the oracle only through a separately reviewed cleanup.

Rollback before release is a code revert to the prior current-byte bootstrap implementation. Do not
write new canonical data formats as part of this plan, so no data rollback or down migration should
be required.

## 18. Risks and mitigations

### Risk: bounded retrieval misses useful context

Mitigation: run several independent pathways, oversample within each, prioritize pathway agreement,
retain iterative Search, compare small fixtures against the whole-state oracle and measure recall
before removing the reference path.

### Risk: popular but generic records win several weak pathways

Mitigation: mandatory/exact priority remains first; trusted hard filters apply inside programs;
within-path rank remains secondary; ablation fixtures include high-frequency distractors; and the
Semantic Loop can issue a narrower Search when initial context is insufficient.

### Risk: ten primary items are too few for a complex signal

Mitigation: the limit is configurable, mandatory records and closure do not consume primary slots,
the overall character budget remains independent, coverage reports truncation, and Phase 9
evaluation measures whether `10` is the best default rather than assuming it is universally optimal.

### Risk: closure defeats boundedness

Mitigation: closure starts only from mandatory and selected IDs, discretionary corroboration is
bounded, revision/lifecycle families are compacted, overall characters are capped and mandatory
overflow fails closed.

### Risk: pathway count is inflated by program generation

Mitigation: count distinct `RetrievalPathway` values and use only the best rank within each pathway
for fusion; retain program receipts for debugging without giving each one an independent vote.

### Risk: identity correction breaks candidate discovery

Mitigation: resolve and expand Object lineage before candidate filtering at the same frozen registry
cutoff, then canonicalize during hydration; prove pre/post/multi-hop merge cases.

### Risk: changing fusion silently changes Search behavior

Mitigation: use one versioned fusion implementation, freeze current Search fixtures, run pathway
ablations and bump the fusion version. Do not introduce bootstrap-only ranking semantics that drift
from iterative Search.

## 19. Completion criteria

This plan is complete only when all of the following are true:

- default bootstrap selects no more than ten ranked primary candidates;
- the limit is explicitly configurable and receipt-bound;
- candidates found through more distinct pathways rank higher after mandatory/exact priority;
- canonical and lineage-aware deduplication prevents duplicate slot consumption;
- mandatory correction/provenance closure is complete;
- all three bootstrap modes and grounded answer bootstrap use the bounded path;
- live bootstrap cannot call `_load_state()`;
- `_load_state()` remains an explicit small-test oracle;
- provider-free parity, access, replay, crash and scale gates pass;
- physical query plans establish bounded indexed execution;
- existing I0-I9 gates and the full repository suite pass;
- journey/decision/learning/TODO records are updated only with material implementation outcomes;
  and
- the closeout clearly separates component proof, provider-free integration, live-model quality,
  production composition and deployment.

## 20. Deferred decisions preserved

This plan does not resume:

- TODO-20260810-017 Proposition semantic/event-time scopes;
- TODO-20260810-018 model-proposed semantic keywords;
- TODO-20260810-019 live embedding-provider/application activation;
- TODO-20260810-020 typed same-Object temporal JOIN; or
- TODO-20260810-021 live first-party connector qualification.

If bounded bootstrap evaluation later supplies concrete evidence for one of those capabilities, it
must be resumed through its existing evidence gate rather than folded silently into this work.
