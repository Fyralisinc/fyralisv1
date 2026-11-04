# Fyralis v1 deterministic Retrieval algebra implementation plan

- Status: initial provider-free implementation complete on 2026-08-10; RA8 remains conditional and
  application activation remains separately authorized
- Requested: 2026-08-10
- Parent authority: `fyralis-v1-reviewer-implementation-plan.md`, accepted revision 3
- Target: the reviewer-specified natural-language information-needs interface, deterministic Query
  Compiler, compositional Retrieval programs, orthogonal PostgreSQL indexes, rank fusion, canonical
  hydration and iterative Search
- Proof boundary: provider-free contracts, deterministic execution, PostgreSQL integration,
  recovery and scale qualification first; embedding-provider selection, live-model qualification,
  deployment and production activation remain separate gates

## 1. Objective

Implement this end-to-end boundary:

```text
Semantic LLM
  -> search([natural-language information needs])
  -> trusted run context is attached by the runtime
  -> deterministic Query Compiler preserves each full question and extracts reliable structure
  -> deterministic program generator creates several bounded Retrieval programs
  -> programs execute over canonical PostgreSQL and optional pinned derived indexes
  -> candidate ranks and pathway receipts are fused and deduplicated
  -> top candidates are canonically hydrated with Evidence, Objects, Sources and lifecycle closure
  -> results are grouped by information need and returned to the same Semantic LLM
  -> the LLM either searches again or finalizes
```

The LLM owns the semantic question and the final judgment. Retrieval owns candidate discovery,
structural composition, authorization, deterministic execution, coverage and exact record delivery.

There is no Retrieval-planner LLM. The compiler may recognize exact references, canonical names,
source identifiers, actors, explicit time expressions and a small lifecycle/relation vocabulary. It
must not pretend to completely translate arbitrary English into a formal semantic query.

## 2. Required invariants

The implementation is unacceptable unless all of these remain true:

1. Every information need retains its original full text.
2. Every need has a lexical baseline; every need has a vector baseline when its pinned vector
   generation is available.
3. Failed optional extraction can reduce precision, never eliminate the full-text baseline.
4. Tenant, Principal access, explicit issued handles, successfully resolved explicit source scope
   and successfully parsed explicit time scope are never relaxed.
5. Run-context anchors are soft and may be relaxed in a stable order.
6. An empty intermediate ID set short-circuits that program; it never broadens the query.
7. Candidate indexes return canonical IDs and receipts only. They never become company truth.
8. Authorization and snapshot filters execute before ranking and `LIMIT`.
9. Every returned record is reloaded from canonical PostgreSQL at the frozen snapshot.
10. Proposition hydration preserves complete visible basis closure and selected lifecycle closure.
11. Retrieval completion order cannot affect fused rank, tie-breaking, hydration or output bytes.
12. Derived-index lag, unavailable programs, compiler ambiguity and budget truncation are explicit
    coverage facts and cannot be silently hidden.
13. Records found by several paths are one record, not several independent confirmations.
14. Independent sources, perspectives and historical states are not collapsed merely because their
    text is similar.
15. Search replay under the same request, snapshot and Retrieval configuration is byte-identical.

## 3. Explicit non-goals

Do not add these while implementing the initial algebra:

- a second LLM for query planning, semantic parsing, reranking or summarization;
- model-authored indexes, filters, canonical IDs, SQL, operators or ranking weights;
- a graph database;
- a learned global reranker;
- canonical Proposition facets, ontology fields or temporal columns;
- connector-specific query branches in the generic compiler;
- a large plugin framework for hypothetical future indexes;
- automatic Object creation from query text;
- unbounded powerset generation of query constraints;
- abstractive Search-result summaries; or
- production activation merely because provider-free tests pass.

## 4. Existing components to reuse

| Existing component | Reuse | Required change |
|---|---|---|
| `SearchCall` and Semantic Loop investigation turns | Keep the immediate, iterative Search boundary and existing round/finalization separation | Replace one `question` with a bounded tuple of questions and attach trusted anchors automatically |
| `SemanticExecutionConfig.retrieval_version` | Keep as the run-level Retrieval behavior pin | Bump for the algebra implementation and require exact replay under the pinned value |
| `semantic_runs.searches` journal | Keep request JSON, request/result digests, ordinal replay and redacted result summaries | Persist the new batch request and include compiler/program/result digests in the redacted summary; no new journal table is initially needed |
| `RetrievalSnapshot` | Keep canonical Evidence, semantic, Object, binding and access cutoffs | Add compiler, algebra, ranking and optional Evidence-vector watermarks/configuration pins |
| `PostgresRetrieval` | Keep as the public Bootstrapper/Retriever/ExposureResolver and canonical transaction boundary | Turn `search()` into compile -> generate -> execute -> fuse -> hydrate orchestration; retain bootstrap behavior until Search equivalence is proven |
| `_load_state` and current canonical SQL | Reuse as the correctness oracle and initial hydration implementation | Stop using whole-state Python scans as the production candidate engine after indexed operators pass conformance |
| `_tokens` and current lexical scoring | Reuse in pure/reference tests | Replace the production scan with PostgreSQL full-text candidate queries |
| `_history_closure`, currentness and revision SQL | Reuse for lifecycle and provenance traversals | Expose them through typed program handlers and make traversal receipts explicit |
| `_context_cost`, budget packing and mandatory closure | Keep the proven character/result budgets and fail-closed mandatory behavior | Pack a merged multi-question portfolio and retain per-question omission accounting |
| `ContextBundle` | Keep as the single hydrated, access-closed context supplied to the LLM | Add per-information-need mappings rather than duplicating complete records for every question |
| `WhyRetrieved` and `RetrievalReason` | Keep model-visible explanation receipts | Add question ordinals, program/pathway identifiers and stable fusion contributions |
| `Object` names, aliases, merges and Evidence bindings | Reuse for snapshot-visible exact Object extraction and Object candidate paths | Compile exact spans against the frozen Object view; do not create a competing Object resolver |
| Evidence source, author, timestamps, item/revision and attributes | Reuse as source, actor, time, topology, revision and metadata dimensions | Add only the indexes required by proven query operators |
| Memory Proposition/Object/Evidence/lifecycle tables | Reuse for Proposition text, Object, provenance and lifecycle programs | Add an ordinary full-text index; do not duplicate canonical rows into a semantic store |
| `CandidateSearchBackend` | Keep the optional candidate-only boundary | Narrow it into vector action execution with ranked Evidence and Proposition hits plus pinned watermarks |
| `PostgresEmbeddingIndex` | Keep generation management, one-time embedding, access-before-ANN and immutable HNSW replay | Add Evidence vectors and both canonical watermarks; use it as the vector operator, not the whole Retriever |
| Existing public contract snapshot and I0-I8 gates | Keep as change detectors | Migrate them intentionally at each public-contract work package |

The reviewer proposal's large directory tree is not required initially. Add only four focused
modules:

```text
retrieval/query.py       deterministic frames and structure extraction
retrieval/algebra.py     typed programs and bounded program generation
retrieval/execution.py   PostgreSQL program handlers and candidate receipts
retrieval/fusion.py      deterministic RRF, deduplication and lineage selection
```

Keep hydration and ContextBundle construction in `retrieval/postgres.py` during the first slice.
Extract a fifth module only if the resulting implementation cannot remain reviewable.

## 5. Public and internal contract changes

### 5.1 Model-facing Search call

Evolve the existing contract rather than adding another tool:

```python
class SearchCall(Contract):
    questions: Annotated[tuple[NonEmpty, ...], Field(min_length=1, max_length=4)]
```

Additional invariants:

- each normalized question is unique within the call;
- each question has a bounded character count;
- the complete call has a bounded total character count; and
- the provider supplies no filters, index names, IDs, weights, operators or budgets.

Do not retain both `question` and `questions` beyond the contract-migration work package. This is a
pre-production system; one clean public shape is simpler than permanent compatibility code.

### 5.2 Trusted Search anchors

The Semantic Loop derives a compact `SearchAnchorSet` from the initial ContextBundle and prior
Search results:

```text
mode
trigger Evidence handles
resolved Object handles
source handles
current and historical Proposition handles
Evidence handles already shown
all record handles already shown
```

The model cannot edit this structure. It contains handles and modes, not copied record bodies.
Explicit handles appearing in a question are bound only if they are in this issued set.

### 5.3 Search request

Replace `SearchRequest.query` with:

```text
questions
snapshot
anchors
budget
```

Remove model-supplied `object_handles`. Explicit Object wording is compiled from the question;
context Objects enter as soft anchors. Existing trusted callers that need strict Object scope use a
separate internal hard-constraint field that is not part of `SearchCall`.

### 5.4 Compiled query frame

`CompiledQueryFrame` is an internal, serializable deterministic contract:

```text
need_id and ordinal
full_text
explicit issued Evidence/Proposition handles
hard Object/source/actor/time constraints
soft Object/source/actor/time anchors
lifecycle and provenance hints
unresolved or ambiguous structure receipts
compiler_version
frame_digest
```

Canonical IDs may exist inside this trusted internal frame but never in the model-facing request or
result. The frame digest, not the full internal frame, enters the run's redacted receipt.

### 5.5 Retrieval programs

Use a compact program contract instead of a general-purpose query language:

```text
program_id
need_id
candidate_domain = Evidence | Proposition
text_path = none | lexical | vector
exact references
hard filters
soft filters retained at this relaxation level
traversals = provenance | lifecycle | revision | source_item
relation = optional typed temporal JOIN
program_version
```

This representation maps to the accepted algebra while preventing arbitrary nested programs and
dynamic SQL. `INTERSECT` is represented by the filters on one program; `UNION` is represented by
the program set; traversals and the later typed JOIN are explicit.

### 5.6 Candidate receipts

Every program returns bounded internal candidates:

```text
record kind and canonical ID
need ID
program ID
rank within program
matching feature codes
index/canonical watermark used
```

Raw backend similarity and full-text scores may be recorded for diagnostics, but fusion consumes
stable within-path rank, not backend-specific floating-point scale.

### 5.7 Search results

Retain one merged `ContextBundle`. Add:

```text
InformationNeedResult
  need_id
  original question
  relevant hydrated handles
  coverage
  program receipt summaries

SearchResultBundle
  request
  results                  # existing merged ContextBundle
  information_needs
  plan_digest
  existing cutoff/coverage/why/budget fields
```

One record relevant to three questions is hydrated once and referenced by all three
`InformationNeedResult` records.

## 6. Deterministic Query Compiler

### 6.1 Compilation order

For each information need:

1. normalize whitespace only for digests and duplicate detection;
2. preserve the original question byte-for-byte in the frame;
3. resolve explicit issued handle tokens against `SearchAnchorSet`;
4. match exact snapshot-visible Object canonical names and aliases using the existing normalization
   and representative-merge behavior;
5. match exact source instance IDs and already-issued source handles;
6. match exact author locators only when already visible or syntactically explicit;
7. parse a deliberately small unambiguous date/range grammar;
8. detect a versioned lexicon of lifecycle, provenance, authority and revision hints;
9. add trusted run-context Objects, Sources and trigger time as soft anchors; and
10. emit ambiguity and failed-extraction receipts without changing the full-text baseline.

### 6.2 Object extraction

Reuse the snapshot-visible Object records already loaded by Retrieval. Run longest,
non-overlapping exact canonical-name/alias matching and representative merge resolution. Do not
call current-time Object resolution after the Retrieval snapshot has been frozen.

Rules:

- original rule: one exact representative -> hard constraint when explicitly named;
  superseded by DEC-20260907-290: natural-language names are soft; only explicit issued Object
  handles and caller-provided Object filters are hard;
- several representatives -> branch across the ambiguity without choosing one and report it;
- no exact match -> no Object constraint; full-text paths still receive the original words;
- context-only Objects -> soft anchors; and
- a hard Object set that produces no rows short-circuits its program.

### 6.3 Source and actor extraction

Use existing canonical fields first:

- `source_instance_id` and issued source handles for Sources;
- `source_type`, `semantic_role` and authority/freshness descriptions as searchable descriptor text;
- `author_locator` for exact actor constraints; and
- Object bindings for people/organizations mentioned in Evidence content.

Do not invent a new actor ontology. Add richer actor mapping only when a connector supplies a stable
source reference that the existing Object Registry can resolve.

### 6.4 Time extraction

Initial hard parsing supports:

- ISO dates and timestamps;
- unambiguous named month/day/year forms;
- `before`, `after`, `between X and Y` and `from X to Y`; and
- relative expressions with one explicit anchor, such as `in the last 7 days`, resolved against the
  frozen snapshot time.

The compiler distinguishes `recorded_at`, `source_created_at` and `source_updated_at` when the
language explicitly names the role. A generic explicit range generates stable branches over
available Evidence timestamp roles rather than pretending those roles are identical. Proposition
semantic/event time remains outside this plan until TODO-20260810-017 is separately resumed.

An ambiguous or unparseable time phrase remains in full text and creates a limitation receipt. It
must not silently become a hard timestamp filter.

### 6.5 Hint extraction

Use a small versioned lexicon:

```text
current/latest/now           lifecycle current
previous/former/changed      history + revision paths
supports/evidence/basis      provenance paths
who said/according to        source + actor paths
official/authoritative       source-descriptor paths
why/because                  provenance plus semantic full text
before/after/within          temporal paths and eligible typed JOIN
```

Hints add programs; they never replace lexical/vector baselines.

### 6.6 Compiler proof

Use table and property tests to prove:

- full-text preservation;
- byte-stable frames and digests;
- exact handle authorization;
- unique/ambiguous/unresolved Object behavior;
- hard versus soft classification;
- time parsing boundaries and timezone anchoring;
- hint versioning;
- extraction monotonicity; and
- hostile Evidence text cannot influence compilation because the compiler sees the trusted
  question and anchor metadata, not untrusted Evidence instructions.

## 7. Retrieval program generation

### 7.1 Baseline programs

Generate these for every need, subject only to tenant/access/snapshot and recognized hard
constraints:

```text
Evidence lexical(full text)
Proposition lexical(full text)
Evidence vector(full text)       when pinned/available
Proposition vector(full text)    when pinned/available
```

### 7.2 Exact and structural programs

Generate additional programs when their inputs exist:

```text
exact issued Evidence/Proposition
Object -> Evidence
Object -> Proposition
Source -> Evidence
Source -> Proposition through provenance
Actor -> Evidence
Time -> Evidence
source item/revision -> Evidence
Proposition -> basis/corroborating Evidence
Evidence -> linked Proposition
current/historical/predecessor/successor
source descriptor -> source-constrained Evidence
```

### 7.3 Search lattice

Generate a stable precision-to-recall sequence, not every subset of constraints:

1. all hard constraints + all soft anchors + lexical/vector;
2. all hard constraints + explicit soft anchors + lexical/vector;
3. all hard constraints + primary Object anchor + lexical/vector;
4. all hard constraints + lexical/vector; and
5. exact/traversal programs independently justified by the frame.

Hard constraints appear at every relaxation level. Dominated duplicate programs are removed by
canonical digest. Set an initial cap of 24 unique programs per information need and four needs per
Search call. Hitting the cap is a coverage limitation, not silent pruning.

### 7.4 Empty-set safety

Each program carries whether an input is `absent`, `resolved_nonempty`, `resolved_empty` or
`ambiguous`. `resolved_empty` returns zero candidates immediately. It can never be encoded as an
empty SQL filter that broadens the query.

### 7.5 Typed JOIN

Do not implement general JOIN in the first composed slice. Add it only after the ordinary algebra
passes. The first typed form supports:

```text
left and right candidate programs
one shared Object kind or exact Object
before/after direction
maximum duration
```

It returns candidate record pairs/episodes, not a new canonical fact. Generate it only from a
high-confidence explicit grammar such as `within 30 days after`; otherwise rely on full-text paths
and iterative LLM decomposition.

## 8. PostgreSQL execution and physical indexes

### 8.1 Canonical operator handlers

Implement fixed parameterized SQL handlers for each typed program. Never generate SQL from model
text or operator names. Every handler receives tenant, Principal compartments, frozen cutoffs and a
candidate limit.

Initial handlers reuse existing canonical tables:

- exact Evidence and Proposition IDs;
- Proposition/Object and Evidence/Object joins;
- source instance, author and timestamps on `evidence.items`;
- source item and revision lineage;
- Proposition basis/corroboration joins;
- successor and retirement tables; and
- source descriptors.

### 8.2 Owning-component indexes

Add forward-only migrations in the owning component rather than copying canonical text:

```text
evidence/003_search_indexes.sql
  GIN to_tsvector('simple', content)
  tenant/source/evidence-sequence
  tenant/author/evidence-sequence partial index
  tenant/source-created/source-updated/recorded time indexes
  tenant/source-item/revision-order index
  GIN source descriptor text for role/authority/freshness lookup

memory/004_search_indexes.sql
  GIN to_tsvector('simple', meaning)
  confirm/extend existing Object, Evidence and lifecycle traversal indexes only as EXPLAIN proves

retrieval/002_evidence_embeddings.sql
  Evidence embeddings under the existing immutable generation model
  indexed Evidence and semantic watermarks on each generation
```

The existing Object name, alias, source-reference, binding and merge indexes are sufficient for the
first compiler. Do not add an Object search table.

Use `plainto_tsquery('simple', full_text)` initially. Backend text rank determines only pathway rank.
Under `integer-rrf-v4`, equal ranks use stable domain semantics: Evidence sequence plus source
identity for Evidence, and latest basis-Evidence sequence plus normalized meaning for Propositions.
Opaque canonical ID is only the final fallback. Keep the current `_tokens` scorer as a
provider-free reference oracle until full-text conformance is accepted.

### 8.3 Vector execution

Extend `PostgresEmbeddingIndex` rather than creating another vector service:

- embed each immutable Evidence content and Proposition meaning once per model;
- copy unchanged vectors when advancing immutable generations;
- pin Evidence and semantic watermarks;
- filter tenant/access/Object/currentness/time before ANN `LIMIT` where applicable;
- return ranked Evidence and Proposition candidates; and
- canonically rehydrate every hit.

No live provider is needed for this work package. Use a contract-perfect deterministic transport.
Runtime provider activation remains governed by TODO-20260810-019.

### 8.4 Parallel execution

First prove program equivalence sequentially. Then execute unique program digests through a bounded
worker pool using separate read-only transactions. Logical cutoffs, immutable rows and access pins
provide the shared snapshot; do not share one psycopg connection concurrently.

Memoize identical programs across questions within one Search call. Sort all completed results by
program ID before fusion so scheduling cannot affect output.

## 9. Fusion and deduplication

### 9.1 Stable reciprocal-rank fusion

Use rank rather than backend score. Implement RRF with a fixed integer lookup:

```text
contribution(rank) = floor(1_000_000 / (60 + rank))
```

Sum contributions per `(need_id, record_kind, canonical_id)`. Add only two explicit tiers:

1. an exact issued E/P reference is mandatory and ranks before non-exact candidates; and
2. all other candidates use fused score, number of independent pathways, currentness preference
   when requested, a stable domain-specific tie key and only then canonical ID.

Do not tune pathway weights until an ablation shows a concrete deficit.

### 9.2 Deduplication rules

- collapse repeated hits for the same canonical record;
- preserve all program receipts that found it;
- merge cross-question references without duplicating hydration;
- collapse source revisions to the relevant head unless history, change or explicit time requires
  earlier revisions;
- preserve independently relevant revisions when the question asks what changed;
- preserve independent sources and differently attributed Propositions; and
- do not use embedding similarity to collapse canonical records.

### 9.3 Candidate budgets

Use three separate budgets:

```text
per-program candidate cap
per-question fused candidate cap
merged hydration result/character budget
```

Candidate truncation and hydration truncation receive separate coverage receipts. Mandatory exact
references and reconciliation targets retain the current fail-closed closure behavior.

## 10. Canonical hydration and semantic neighborhoods

Refactor the current `_assemble_context` rather than replacing it.

### Proposition hit

Hydrate:

- complete meaning and current/historical status;
- Objects;
- all visible basis Evidence;
- useful visible corroborating Evidence under budget;
- successor/predecessor when lifecycle/history caused the hit; and
- source descriptors for included Evidence.

### Evidence hit

Hydrate:

- exact content, source locator, author and timestamps;
- SourceDescriptor;
- current source-item revision and relevant neighbor revisions when requested;
- linked Propositions and their current successor when useful; and
- bounded Evidence from the same source item/topology when that pathway caused the hit.

Do not label direct Evidence hits as counterevidence merely because they are unlinked. Preserve the
existing counterevidence lane as a distinct candidate classification used by bootstrap workflows.

### Source-local topology

Initial topology is limited to existing source instance, source item and revision lineage. Slack
threads, email threads, document sections and pull-request neighborhoods require stable connector
metadata and are added only with the relevant connector. Do not create generic topology rows before
that evidence exists.

## 11. Coverage and canonical tail

### 11.1 Per-information-need coverage

Report only access-safe facts:

```text
compiler version and plan digest
recognized hard constraints
ambiguous/unresolved structure
programs attempted, unavailable and capped
canonical and derived-index watermarks
accessible source instances/types actually searched
candidate and hydration truncation
snapshot cutoffs
```

Absence language must remain scoped to this coverage.

### 11.2 Derived-index lag

Extend the existing generation pin with Evidence and semantic watermarks. For a lagging but usable
generation:

1. execute vector programs through the generation watermark;
2. read every authorized canonical Evidence/Proposition row in the watermark-to-snapshot tail into
   the bounded candidate stage;
3. apply exact, structural and lexical matching to the tail;
4. annotate tail candidates distinctly; and
5. fuse indexed and tail candidates before hydration.

If the authorized tail exceeds the declared tail cap, do not silently sample it. Disable that
derived route for the fresh snapshot, run the canonical programs and report vector coverage as
unavailable. An already-pinned generation that disappears still fails closed, preserving the
existing replay invariant.

## 12. Semantic Loop and journal integration

Update the current runtime rather than adding another orchestration component:

1. provider returns `SearchCall(questions=...)`;
2. `_search` validates round and batch limits;
3. runtime derives `SearchAnchorSet` from initial and prior visible context;
4. runtime constructs one batch `SearchRequest` pinned to the initial snapshot;
5. Retriever compiles and executes all needs;
6. journal stores request/result digests and a content-redacted plan/result summary;
7. next provider turn receives the merged ContextBundle and per-need mapping;
8. duplicate questions across rounds are rejected by normalized digest; and
9. no-progress compares each need's portfolio plus the merged portfolio, not only one flat set.

Update trusted instructions to tell the semantic model:

- ask up to four distinct information needs in one Search call;
- state what it needs, not how to retrieve it;
- decompose niche questions when useful;
- inspect grouped results and coverage;
- search again only for genuinely new needs; and
- never treat no match as global nonexistence.

The strict provider schema, scripted provider fixtures and public API snapshot must change in the
same contract work package.

## 13. Work packages and proof gates

### RA0 — Freeze examples and acceptance matrix

Owned files:

- this plan;
- a new open Retrieval fixture file under `tests/retrieval/fixtures/`; and
- evaluation cases only where required.

Build:

- 20-30 frozen information needs covering exact, Object, lexical, semantic, source, actor, time,
  provenance, lifecycle, revisions, multi-question overlap and niche recovery;
- gold visible candidate sets and explicit acceptable extras;
- hidden distractors and coverage expectations; and
- current-v1 baseline receipts.

Gate RA0: fixtures are reviewable, provider-free and distinguish candidate recall from final LLM
judgment. No implementation begins without accepted hard/soft and absence semantics.

### RA1 — Batch Search and result contracts

Owned files:

- `src/fyralis/semantic_loop/tools.py`;
- `src/fyralis/retrieval/types.py`;
- public exports;
- `scripts/check_contract_snapshot.py`; and
- contract/tool tests.

Gate RA1: one-to-four questions validate, duplicate/oversized calls fail, one merged context maps
records to multiple needs, schemas snapshot cleanly and no provider can supply operators or IDs.

### RA2 — Deterministic Query Compiler

Owned files:

- new `src/fyralis/retrieval/query.py`;
- focused compiler tests; and
- no database migration.

Gate RA2: all compiler invariants and property tests pass; exact same input produces exact same
frame/digest; parsing failure preserves baseline text; ambiguity never guesses.

### RA3 — Retrieval algebra and bounded program generation

Owned files:

- new `src/fyralis/retrieval/algebra.py`;
- algebra tests; and
- no runtime wiring.

Gate RA3: golden programs, hard-constraint retention, stable relaxation, program caps, dominance
dedupe and empty-set short-circuit pass. Every program has one stable digest and an executable
operator set.

### RA4 — Canonical PostgreSQL program executor

Owned files:

- new `src/fyralis/retrieval/execution.py`;
- owning-component search-index migrations;
- migration manifest/tests; and
- executor conformance tests.

Build exact, Object, PostgreSQL lexical, source, actor, Evidence-time, revision, provenance and
lifecycle handlers. Keep vector disabled in this gate.

Gate RA4: SQL results match the current reference scanner on frozen cases; tenant/access and cutoff
filters precede rank/limit; hidden records cannot affect rank, budget, timing class or coverage;
empty inputs never broaden; migration replay passes.

### RA5 — Vector Evidence/Proposition actions and canonical tail

Owned files:

- `src/fyralis/retrieval/optional_vectors.py`;
- `src/fyralis/retrieval/api.py`;
- `migrations/retrieval/002_evidence_embeddings.sql`;
- vector and tail tests.

Gate RA5: deterministic embeddings retrieve paraphrases in both domains; access and hard filters
precede ANN top-K; immutable generation replay remains exact; lagging generations union the full
authorized tail or explicitly disable the route; deleting the optional index cannot delete or
corrupt canonical records.

### RA6 — Fusion, dedupe and merged hydration

Owned files:

- new `src/fyralis/retrieval/fusion.py`;
- `src/fyralis/retrieval/postgres.py`;
- `src/fyralis/retrieval/types.py` integration additions; and
- fusion/hydration tests.

Gate RA6: RRF is order-independent; exact references are mandatory; multi-path duplicates collapse;
independent sources remain; lifecycle/revision rules are correct; one record can serve several
needs; complete canonical closure and budgets remain valid.

### RA7 — Semantic Loop, journal and recovery composition

Owned files:

- `src/fyralis/semantic_loop/runtime.py`;
- `types.py`, `prompts.py`, `payload.py`, `postgres.py` only as required;
- provider schema adapter/tests; and
- I6 recovery tests.

Gate RA7: one multi-question call executes once, parallel program order cannot change bytes,
redacted receipts contain no source bodies/private reasoning, crash/replay is exact, duplicate/no-
progress behavior is per need, and finalization remains read-only or atomically mutating by mode.

### RA8 — Typed temporal JOIN and richer topology

Dependencies: RA0-RA7 accepted plus concrete fixtures that require JOIN/topology.

Build only:

- same-Object before/after/within-duration candidate episodes;
- source-item/revision topology already supported by canonical fields; and
- connector-specific topology only alongside a real connector contract.

Gate RA8: joined episodes are candidates rather than facts; every pair is access-closed; root-to-
row correlation is preserved; no empty intermediate broadening; full-text recovery still works when
JOIN parsing fails.

### RA9 — Scale, ablation and runtime activation decision

Build:

- bounded parallel execution and per-call memoization;
- `EXPLAIN` assertions for indexed paths;
- 100k-Evidence/100k-Proposition functional scale fixture;
- pathway ablations for exact/Object/lexical/vector/source/time/provenance/lifecycle;
- recall@K, MRR, context bytes, program count, tail size and latency receipts; and
- application composition only after explicit provider/data-egress approval.

Gate RA9: no candidate path requires an unbounded canonical state load; memory and program counts
remain bounded; hidden-distractor noninterference passes at scale; each retained pathway shows
incremental value or is removed; the user separately approves provider/model and activation.

## 14. Test matrix

At minimum, implement these cases:

| Family | Required cases |
|---|---|
| Full-text fallback | no recognized structure; failed Object/time/source parsing; paraphrase found only by vector; lexical-only hit |
| Exact references | issued Evidence; issued Proposition; invented handle; handle from another run; hidden canonical ID text |
| Object | unique canonical name; alias; merged Object; same-name ambiguity; context-only soft Object; empty Object set |
| Source/authority | explicit source instance hard constraint; soft context source relaxation; authority descriptor additive path; unknown explicit source |
| Actor | exact visible author locator; actor Object in content; ambiguous person name; absent actor mapping |
| Time | before/after/between; timezone boundary; snapshot-relative range; source versus recorded time; unparseable relative phrase |
| Lifecycle/revision | current; historical; predecessor/successor; retired; previous source revision; current source head as of cutoff |
| Provenance | Proposition to basis; optional corroboration; Evidence to linked current Proposition; hidden basis closure |
| Fusion | same hit from lexical/vector/Object; exact-reference priority; deterministic ties; independent confirmations retained |
| Multiple needs | disjoint results; one record answers two needs; overlapping programs memoized; per-need and merged truncation |
| Hydration | linked Evidence direct hit; Proposition semantic neighborhood; bounded revision context; no generated summary |
| Access | hidden higher-scoring hit; hidden ambiguity candidate; hidden source descriptor; hidden tail row; changed Principal/policy |
| Staleness | caught-up generation; small canonical tail; oversized tail route disabled; pinned generation loss; canonical fallback |
| Recovery | crash after provider Search response; crash after Retrieval before journal receipt; replay after canonical progress; parallel completion shuffle |
| JOIN | same Object within duration; wrong Object; reversed time; missing timestamp; empty side; hidden paired record |

Every behavioral case asserts:

- returned handles and exact hydrated bytes;
- per-need mapping;
- pathway receipts and stable rank;
- coverage and omissions;
- budget consumption;
- exposure resolution; and
- replay equality.

## 15. Integration and proof ladder

Run the cheapest relevant gate first:

```text
pure contract/compiler/algebra tests
  -> focused PostgreSQL operator tests
  -> fusion/hydration conformance
  -> Semantic Loop Search/recovery tests
  -> I5 and I6
  -> I7 and I8 regression
  -> full make check
  -> deterministic retrieval corpus
  -> scale/EXPLAIN/ablation
  -> separately authorized live-model QA canary
  -> separately authorized application activation
```

Provider-free Search quality uses scripted questions and deterministic embeddings. Do not spend a
live model call to diagnose a compiler, SQL, access, fusion, hydration or replay failure.

## 16. Rollout and replacement strategy

1. Pin the new behavior as `retrieval_version="deterministic-algebra-v1"`.
2. Keep the current scorer as a test/reference implementation during RA1-RA6.
3. In evaluation only, execute current and algebra engines on the same frozen snapshot and compare
   access-safe portfolios, coverage and cost.
4. Make the algebra engine the default only after RA7 and the full existing gates pass.
5. Delete the old production scoring branch after equivalence/debug receipts no longer require it;
   do not maintain two permanent Retrievers.
6. Activate embeddings only after RA5 plus TODO-20260810-019's provider/data-egress/operations gate.
7. Preserve canonical-only operation as the removable-index failure mode.

## 17. Stop rules

Stop the next work package and return to the first failing owner when:

- query compilation drops or rewrites full semantic text;
- an explicit hard constraint is relaxed;
- ambiguous identity is guessed;
- an empty input broadens scope;
- hidden records change visible ranks, budgets, timing class or coverage;
- candidate completion order changes output;
- hydration loses Proposition basis or selected lifecycle closure;
- an index watermark gap is unreported;
- a pinned replay changes after canonical or index progress;
- a program requires an unbounded state load;
- a new abstraction has no current executable program or fixture; or
- an optional pathway cannot demonstrate incremental value in ablation.

## 18. Definition of done

The reviewer Retrieval system is implemented in this checkout only when:

1. the model can request one-to-four natural-language needs with no retrieval mechanics;
2. trusted context is attached automatically;
3. compiler frames and program sets are deterministic and receipt-backed;
4. exact, Object, lexical, vector, Evidence-time, source, actor, revision, provenance and lifecycle
   programs execute under frozen authorization;
5. hard/soft lattice behavior and baseline monotonicity are proven;
6. candidates carry per-path rank and features and fuse deterministically;
7. multi-question dedupe and grouping work without duplicate hydration;
8. Evidence and Proposition hits hydrate exact bounded semantic neighborhoods;
9. coverage truthfully describes extraction, paths, watermarks, sources and truncation;
10. canonical-tail and pinned-generation replay behavior pass fault tests;
11. the Semantic Loop can iteratively search and recover from crashes without replay drift;
12. existing I0-I8 and full repository checks remain green;
13. the deterministic retrieval corpus and scale/ablation gate pass; and
14. application/runtime activation remains separately authorized and evidenced.

Until those gates pass, report the work as partial. The closeout below records the passed initial
gates and the one explicitly conditional operator; it still makes no production claim.

## 19. Implementation closeout — 2026-08-10

Implemented RA0-RA7 and the evidenced RA9 scale/parallel slice:

- 24 open provider-free information-need fixtures;
- one-to-four-question Search, trusted context anchors and per-need results;
- deterministic compiler, bounded non-dominated program lattice and plan/frame digests;
- fixed access-first PostgreSQL exact/Object/lexical/source/authority/actor/Evidence-time/
  provenance/revision/lifecycle handlers and owning-component GIN/cutoff indexes;
- immutable dual-domain Evidence/Proposition HNSW generations with both canonical watermarks;
- four-worker canonical execution, stable integer RRF, canonical dedupe, merged budget packing and
  bounded canonical closure hydration;
- Semantic Loop batch Search, redacted journal receipts, duplicate/replay/no-progress preservation;
  and
- a passing 100k-Evidence/100k-Proposition indexed functional proof with a hidden exact distractor.

The stale-vector policy selects the plan's explicit-disable option rather than an unindexed
canonical vector tail: lexical and structural canonical paths continue and coverage names the
omitted vector route. No embedding transport/provider or application runtime activation is selected.

RA8 is intentionally not implemented. Its own dependency requires a concrete accepted fixture that
cannot be served by the ordinary algebra; the current 24-case corpus has none. This is preserved as
TODO-20260810-020 rather than introducing an unused pair-result contract. Proposition semantic/event
time remains TODO-20260810-017, and live embedding composition remains TODO-20260810-019.

Proof boundary: 253 provider-free tests, strict mypy, architecture, public contract snapshot, I0-I8
and the disposable scale proof pass. This completes the initial deterministic Retriever, not I9
grounded QA, live-model/embedding quality, deployment or production operation.

### Integration addendum — 2026-08-10

Two missing end-to-end Semantic Loop cases now pass: a two-need batched Search reaches the next turn
with per-need receipts before finalization, and question mode can Search for Evidence absent from
initial context and cite the newly issued handle in its answer without mutating Memory. The latter
first exposed conjunctive lexical false negatives; DEC-20260810-036 records the corrected bounded
disjunctive candidate behavior.

One separately authorized open-synthetic live canary then passed with exactly two `gpt-5.6-sol`
calls: one model-requested Search and one target-cited Answer, with no repair or write. The immutable
receipt is `artifacts/providers/retrieval-semantic-loop-live-canary-20260810.json`. This narrows the
integration uncertainty but remains one canary, not I9 grounded-QA qualification or runtime provider
selection.
