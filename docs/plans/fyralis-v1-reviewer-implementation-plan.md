# Fyralis v1 — reviewer implementation plan

**Status:** accepted authoritative plan, revision 3

**Implementation position (2026-08-12):** Phases 0–8 and I0–I9 are complete provider-free. Phase 9
provider-free infrastructure and the current I10 gate pass: a fast deterministic open/sealed smoke
corpus, a materialized two-company/four-year CompanyYear corpus with 104,094 provider-shaped raw
records normalized one-for-one into 104,094 signals across 48 versioned source profiles and separate
runtime/oracle namespaces, set-aware calibrated evaluation with blinded
fallback, ablation/baseline/robustness matrices, hard-capped accounting and one authoritative
PostgreSQL runtime composition root.
The CompanyYear execution adapter is also implemented provider-free: it streams native records
through that composition, resumes from digest-bound state, runs checkpoint questions and opens the
hidden oracle only for post-runtime scoring. Focused end-to-end proof passes; neither full
52,047-record partition has been executed.
The I10 vertical slice forces Search, correction and cited answering, and proves crash/journal
replay without duplicate Memory effects. Its exact-oracle matrix is an evaluator control, not a
system-quality score. No live provider was selected or called for I10; I11 remains explicitly
deferred pending separate authorization and therefore no formal live-model, provider-selection,
deployment or production claim exists.

The CompanyYear-enhanced full I0-I10 chain also passes and has an immutable current-byte receipt.
This validates provider-free corpus integrity and composition; it does not authorize live testing.

Initial assimilation also supports provider-free fixed-count batching under the separate accepted
`fyralis-v1-fixed-count-assimilation-batching-plan.md`: ordered membership is durable before one
plural-trigger semantic transaction, size one remains the default, and no live-quality or
production-throughput claim follows from that implementation proof.

**Post-v4 reviewer repair position (2026-08-12):** the first 3,263 records of the open live lane
were deliberately paused and independently reviewed. That slice is development evidence, not I11.
Current provider-free bytes now implement the bounded repairs justified by it: a digest-separated
corpus v3 whose generator fixes revision metadata and staged source-item identity; existing
source-reference-based native author identity; action-local cited-Evidence
Person authorization; separate corroboration and direct-impact lifecycle handles; sparse/value-based
Memory prompt policy; exact duplicate challenge; Proposition-first optional Retrieval with complete
basis closure; temporal diagnostics; selected-section previous/next expansion; prompt-component and
run-topology telemetry; read-only synthesis pressure; and a deterministic four-policy Retrieval
ablation receipt. Parent-section expansion, typed connector state slots and automatic canonical
synthesis remain evidence-gated TODOs because current contracts cannot implement them safely without
inventing structure or lifecycle meaning. I0-I10 and all 465 tests pass provider-free. No changed
runtime bytes may resume v4. The separately authorized post-repair open canary stopped normally at
exactly 1,000 processed signals and preserved complete queryable state and receipts. It passed
canonical identity/access/lifecycle safety but failed stable valuable compression and full rendered
prompt efficiency after a deterministic `unknown_object[it/its]` repair expanded compact synthesis
into record-level Memory. The exact evidence and next proof ladder are recorded in
`docs/learnings/companyyear-open-1000-live-review-20260813.md`. No automatic continuation of that
bundle, 4,000-signal/full-open run or sealed expansion is authorized.

**Purpose:** govern the remaining primitives, functions, component boundaries, integrations,
implementation order and proof strategy.

**Supersession:** this document replaces the earlier control-frontier/work-package approach. The older documents remain historical records; their package manifests, approval machinery, strict Proposition-atomicity language and structured semantic-record model protocol are not implementation authority.

**Revision 2 changes:** explicit dependency/type ownership; order-independent Memory batches; admission-versus-corroboration Evidence; explicit perspective and SourceDescriptors; owned reconciliation coverage; direct canonical Retrieval with no early semantic facets; executable scenarios/oracles/baselines in Phase 0; an early walking skeleton; exact PostgreSQL concurrency rules; deferred Object merge/correction breadth; and lightweight agent task briefs.

**Revision 3 changes:** structure the model's lifecycle actions rather than its understanding; remove
canonical/model-supplied Proposition `kind`, `perspective`, Object arrays and provenance enums;
place issued Evidence citations inside natural-language statements and reasons; keep only opaque
visible handles outside language; make `basis | corroborates` an action-derived Evidence-link role;
and make atomic batching a Semantic Loop/runtime guarantee rather than a model-authored payload.

## 1. Executive decision

Build Fyralis v1 as a **modular monolith** with three stable canonical primitives:

```text
Evidence       what Fyralis observed
Object         which persistent real-world thing is referenced
Proposition    one coherent, independently maintainable piece of company understanding
```

The runtime flow is:

```text
source connector
    -> immutable Evidence
    -> Object resolution
    -> deterministic context bootstrap
    -> one strong semantic model with bounded Search
    -> simple lifecycle tool calls containing cited natural language
    -> one complete multi-action finalization response
    -> deterministic citation validation, grounding and binding
    -> one atomic canonical memory commit
    -> direct canonical reads plus optional rebuildable retrieval acceleration
    -> later assimilation, reconciliation and grounded answers
```

There is no development-governance subsystem. The user and implementation owner agree on each component's primitives, public functions, boundaries, tests and next integration before building it. Routine internal engineering does not require a separate manifest or approval state.

## 2. Product thesis and v1 boundary

Fyralis should maintain an accurate, useful, long-horizon understanding of a company from immutable observations. Evidence-grounded memory is the substrate; useful understanding, correction and inquiry are the outcome.

The v1 thesis is intentionally narrow:

> Can one strong model, given durable Evidence and well-selected prior memory, maintain a compact and correct company model through a tiny semantic action interface and use that model to answer grounded questions over time?

V1 proves one repeated loop:

```text
observe
  -> understand
  -> remember
  -> retrieve
  -> correct
  -> answer differently after correction
```

V1 does not attempt to build:

- a predicate, workflow, causal or speech-act ontology;
- a general knowledge graph or large Proposition-relation vocabulary;
- a second model that recompiles the strong model's meaning;
- a planner model for retrieval;
- independent microservices for every architectural box;
- autonomous truth creation without visible Evidence;
- every production connector before the semantic thesis is demonstrated; or
- production activation merely because component tests pass.

## 3. Architectural principles

1. **Canonical truth is conservative.** Only Evidence, Object identity and admitted Propositions are canonical. Retrieval indexes, model traces, rankings and evaluation artifacts are not.
2. **Models author meaning and choose lifecycle; deterministic code admits.** The model writes the
   belief and chooses `remember`, `same_as`, `replace` or `retire`. Trusted code owns citation
   extraction, Object grounding, tenant/access closure, canonical identity, current-target checks,
   IDs, runtime batching and transactions.
3. **Evidence precedes interpretation.** A source event is committed as immutable Evidence before any semantic model sees it.
4. **Propositions are coherent, not aggressively atomized.** They are immutable natural-language
   semantic units. Attribution, uncertainty, temporal scope, causality and perspective live in the
   meaning rather than in a parallel model-authored semantic schema.
5. **Full meaning is canonical; retrieval acceleration is derived.** V1 searches canonical full Proposition text and Objects directly. Any later derived span or vector hit must rehydrate the complete Proposition.
6. **One writer per canonical table family.** Other modules use public APIs and never mutate another module's tables.
7. **Workflows orchestrate; components decide their own rules.** Ingestion, reconciliation and answering contain sequencing, not duplicate semantic or storage logic.
8. **Failure prefers abstention.** Ambiguous identity, missing context, stale targets, invalid actions and exhausted budgets produce no unsupported canonical change.
9. **Provider-free proof precedes live-model judgment.** First prove the exact code path with
   scripted model outputs and injected failures. After the Semantic Loop passes I6, a separately
   authorized, capped open-data live probe may discover real-model behaviors to convert into
   deterministic regressions. Formal frozen and sealed live-model qualification remains I11.
10. **Implementation remains replaceable.** External connectors, model providers, retrieval strategies and prompts sit outside the stable canonical core.
11. **Basis is distinct from corroboration.** Evidence cited by `remember` or `replace` becomes the
    Proposition's basis and determines meaning, access and correction impact. Evidence passed to
    `same_as` deterministically refreshes same-source basis through supersession or records
    independent corroboration without silently redefining or hiding the Proposition.
12. **Executable examples precede implementation.** Open semantic scenarios, reference state machines and component fakes define behavior from Phase 0 onward.
13. **Structure actions, not understanding.** The provider protocol exposes lifecycle choices and
    opaque issued handles only. Canonical record construction and atomic batching are runtime work.

## 4. End-state runtime architecture

```text
Slack / Jira / GitHub / Email / CRM / Docs
                        |
                        v
                 SOURCE CONNECTORS
                   normalize only
                        |
                        v
                  EVIDENCE LEDGER
                 immutable occurrence
                        |
                        v
                  OBJECT REGISTRY
             resolve persistent identity
                        |
                        v
                    RETRIEVAL
        deterministic bootstrap + bounded Search
                        |
                        v
                 SEMANTIC LOOP
        strong model + temporary working memory
                        |
          Search -------+------ enough context
                        |
                        v
       remember(statement) | replace(target, statement)
       same_as(target) | retire(target, reason)
                 no_change | abstain | Answer
                        |
          one complete finalization response
                        |
                        v
                  MEMORY ADMISSION
   extract citations -> validate -> ground -> bind -> commit
                        |
                        v
                 CANONICAL MEMORY
       Propositions + provenance + semantic history
                        |
                        v
          OPTIONAL DERIVED ACCELERATION
                        |
              +---------+---------+
              |                   |
              v                   v
       later ingestion      grounded answers
```

The three kinds of memory are:

```text
Canonical memory     Evidence + Objects + Propositions and their canonical links
Associative memory   rebuildable retrieval indexes and rankings
Working memory       one bounded semantic run and its visible context/actions
```

## 5. Canonical primitives

### 5.1 Evidence

**Meaning:** one immutable source occurrence or source revision: exactly what Fyralis observed, without Fyralis's semantic interpretation.

Representative fields:

```text
Evidence
  id
  tenant_id
  source_type
  source_instance
  source_external_id
  source_revision
  event_kind
  author_source_ref
  content
  occurred_at
  first_observed_at
  recorded_at
  locator
  access_label
  payload_digest
```

Invariants:

- append-only after commit;
- tenant and access label exist before semantic processing;
- stable source payload fields determine replay identity;
- delivery-local and database-assigned timestamps do not create false replay conflicts;
- an identical command returns the original result;
- a conflicting payload under the same source revision fails closed;
- source revision history is preserved even when a newer revision becomes the selected head; and
- a novel non-head historical revision is stored with a durable `historical_no_semantic_route` outcome in v1; it does not change current memory; and
- Evidence can exist without any admitted Proposition.

Evidence is not a belief, conclusion, summary or truth judgment.

### 5.2 Object

**Meaning:** stable identity for a persistent real-world entity, actor, team, project, customer, system or other addressable company thing.

Representative records:

```text
Object
ObjectAlias
ObjectSourceReference
EvidenceObjectBinding
ObjectMerge                 # introduced with reconciliation, not identity core
```

Invariants:

- tenant-scoped identity;
- exact source identity wins when available;
- aliases are normalized but need not be globally unique;
- ambiguous contextual resolution abstains rather than inventing identity;
- binding decisions are append-only and correctable;
- merges preserve history and are cycle-free; and
- generated Proposition text is independently grounded. Objects from a replaced Proposition are candidates, never blindly inherited.

### 5.3 Proposition

**Meaning:** one immutable, coherent and independently maintainable piece of company understanding expressed in natural language.

Representative fields:

```text
Proposition
  id
  tenant_id
  meaning
  access_label
  created_by_run
  created_at
```

Examples:

```text
"Legal approval for Atlas is complete."

"Platform still records Legal approval for Atlas as pending."

"Atlas remains at launch risk because Platform has not reflected
Legal's completed approval."

"Maya believes Atlas may miss its launch date because Platform has
not acknowledged the approval."
```

A Proposition may preserve causality, conditions, contrast, attribution, uncertainty, prediction and rationale when those constitute the useful meaning.

Split a candidate meaning only when its parts have independently changing:

- Evidence;
- authority;
- attributed perspective expressed in the meaning;
- time;
- correction or retirement lifecycle; or
- downstream usefulness.

Keep the meaning together when splitting would destroy the useful causal, conditional, temporal, attributed or explanatory relationship.

Invariants:

- natural-language meaning is immutable after admission;
- attribution and perspective are explicit in the meaning when the Proposition represents a source
  or person's view;
- a company-level statement is admitted only when its cited Evidence and source context justify
  Fyralis adopting that wording;
- `kind`, perspective, modality, causality, confidence and temporal qualification are not parallel
  canonical semantic fields in v1;
- there is no mutable truth flag;
- every Proposition has at least one visible basis Evidence item at creation;
- Proposition access is derived only from the complete immutable basis and can never be broader than
  any basis item;
- Object associations are canonical and tenant-consistent;
- changed understanding creates a new Proposition or retirement;
- compatible additional detail does not automatically displace a broader current Proposition; and
- canonical granularity is not judged by sentence length, clause count or a requirement to be logically atomic.

Access is conjunctive over the basis:

```text
CAN_READ(Proposition P, Principal U, Policy V) iff
    U can read every basis Evidence item for P under V
```

`Proposition.access_label` may cache this derived closure but is not an independent grant. A
policy-version change forces re-evaluation. Corroborating Evidence neither hides nor reveals the
Proposition and remains separately filtered.

### 5.4 Canonical links and records

The following are not additional domain primitives; they are governed records connecting the three primitives:

```text
PropositionObject
PropositionEvidence(
  role = basis | corroborates
)
PropositionLink(kind = supersedes)
PropositionRetirement
EvidenceObjectBinding
MemoryCommit
```

V1 keeps `supersedes` as the only canonical Proposition-to-Proposition link. Causal and conditional meaning stays in the Proposition text. Add `refines`, `depends_on` or a richer relation model only if longitudinal tests show that natural-language meaning, Evidence basis, Object association and retrieval context cannot preserve necessary behavior.

Basis and corroboration rules:

```text
remember / replace
    Evidence cited inside the statement becomes the immutable basis

same_as
    uses the issued trigger Evidence
    same source lineage -> same-meaning replacement with new immutable basis
    independent source -> corroboration only

Proposition access and mandatory reconciliation impact
    derive from the basis

corroborating Evidence
    remains independently access-filtered
    never broadens/narrows Proposition access
    never silently changes Proposition meaning

materially changed meaning or load-bearing basis
    requires replace, not same_as
```

The model never chooses an Evidence-link enum. `remember` and `replace` deterministically create
`role=basis`; independent-source `same_as` deterministically creates `role=corroborates`.

If basis Evidence is invalidated but corroborating Evidence independently justifies the same
wording, reconciliation may create an identically worded replacement with the surviving Evidence as
its new basis. The old Proposition remains historical.

## 6. Semantic operations

The provider-visible Semantic Loop interface is:

```text
search(question)
remember(statement)
replace(target, statement)
same_as(target)
retire(target, reason)
no_change(reason)
abstain(reason)
```

`statement` and `reason` are ordinary natural language. Statements and retirement reasons cite
issued Evidence inline with a reserved syntax such as `⟦e7⟧`. Proposition and Evidence arguments
outside language are opaque run-local handles that were already shown to the model. `same_as`
uses the one issued trigger Evidence; the model does not choose provenance policy. Canonical IDs
never enter the model protocol.

Answer mode additionally permits a typed cited `Answer`. `no_change` and `abstain` are explicit and
mutually exclusive terminal outcomes; the runtime never infers either from the absence of a tool
call.

```text
no_change(reason)
abstain(reason)
Answer(typed_segments)
```

### Search

Requests more authorized context using a natural-language information need. Search never mutates canonical memory.

### Remember

Proposes one coherent Proposition. Trusted admission extracts and verifies its inline Evidence
citations, strips the markers, independently grounds Objects from the clean statement and derives
its complete visible basis. One finalization may contain several `remember` calls when each
resulting meaning is independently useful.

### Same as

Declares that the existing target already expresses the complete useful meaning. Partial textual
overlap is not enough. Trusted code uses source lineage to create a same-meaning successor with the
new source-revision basis or attach independent corroboration without changing meaning or
visibility.

### Replace

Creates a whole new Proposition and one `supersedes` edge when the new meaning should permanently
displace the current target as the preferred representation of substantially the same semantic
question and attributed perspective.

Replacement requirements:

- explicit current target shown to the model;
- same tenant and compatible access;
- independently grounded new meaning;
- qualifying newer or stronger Evidence;
- no supersession cycle or competing current successor; and
- old and new meanings cannot both remain the preferred answer to the same question at the same
  attributed perspective and time.

“Same semantic question and perspective” is a model responsibility tested through examples and
evaluation. Deterministic validation does not pretend to prove it with an embedding threshold or a
second semantic compiler.

### Retire

Removes a Proposition from current memory without inventing an opposite. The old Proposition
remains historical with an explicit natural-language, Evidence-cited reason.

### No change and abstain

`no_change` means the model understood the Evidence and concluded that it produces no semantic
mutation. `abstain` means available identity or context was insufficient to determine a safe effect.
Neither creates a Memory commit. The distinction is preserved for evaluation, retry and operational
diagnosis.

### Natural-language semantic normal form

Every proposed meaning follows these writing constraints:

1. Use canonical Object names instead of resolvable pronouns.
2. An attributed statement explicitly names its perspective: `Maya believes...`, `Jira records...`,
   `Platform reports...`.
3. A company-level belief states Fyralis's Evidence-supported understanding directly.
4. Important time limitations remain explicit.
5. Preserve uncertainty, causality, conditions and rationale when they are part of the useful meaning.
6. Do not invent canonical names for unresolved Objects.
7. Cite every Evidence item required to justify the complete meaning with reserved issued handles.

### Versioned source descriptions

Every semantic run receives the selected version of each relevant `SourceDescriptor`:

```text
SourceDescriptor
  source_instance
  display_name
  role_description
  authority_notes
  freshness_notes
  revision_semantics
```

The description is explanatory, not a universal numeric authority score. The model judges whether
Evidence is strong enough for a company-level belief or replacement. Deterministic validation can
confirm visible Evidence citations, grounded identity, versions and structural legality; it cannot
prove that two natural-language meanings answer substantially the same semantic question. That
semantic judgment is evaluated through open and sealed cases, not an embedding threshold or hidden
second model.

### Reserved citations and runtime-owned batching

Raw source content is escaped or delimited so text resembling `⟦e7⟧` cannot masquerade as a
system-issued citation. Trusted admission parses citations only from model-authored `statement` and
`reason` arguments, verifies issuance and access, strips the markers before storing clean meaning,
and rejects missing, invented or inaccessible handles.

Search calls execute immediately. Memory calls are deferred into a runtime-owned buffer. When the
semantic turn completes, the runtime validates and binds the whole buffer and invokes one atomic
Memory apply. The provider never emits a nested batch or temporary Proposition IDs.

Search is allowed until the first deferred Memory edit. Once edit buffering begins, the model may
add more edits or complete the turn, but it may not Search and then silently retain pre-Search edits.
A transport-level completion finalizes a nonempty buffer; an empty completion is invalid unless the
model explicitly chose `no_change`, `abstain` or `Answer` in a mode that permits it.

The bound internal batch is an order-independent set of effects, not a program:

1. Actions reference only issued run-local handles visible to the run.
2. Actions cannot reference Propositions created in the same batch.
3. A canonical target appears in at most one action.
4. `no_change`, `abstain` and `Answer` cannot coexist with finalization Memory actions.
5. Action ordering has no semantic effect; canonical binding order is deterministic.
6. One invalid, ungrounded or stale action rejects the complete buffer.
7. Exact normalized duplicates and structurally conflicting actions are rejected; semantic
   near-duplication remains a model/evaluation responsibility.
8. Configuration bounds total actions, statement bytes and Evidence citations.

Trusted code commits the validated complete bound batch or none of it.

## 7. Codebase structure

```text
src/fyralis/
|
|-- foundation/
|   |-- ids.py
|   |-- tenant.py
|   |-- access.py
|   |-- clock.py
|   `-- errors.py
|
|-- evidence/
|   |-- types.py
|   |-- api.py
|   |-- ledger.py
|   |-- revisions.py
|   |-- source_descriptors.py
|   |-- repository.py
|   |-- postgres.py
|   `-- outbox.py
|
|-- objects/
|   |-- types.py
|   |-- api.py
|   |-- registry.py
|   |-- resolver.py
|   |-- grounding.py
|   |-- bindings.py
|   |-- merging.py          # Phase 7, not identity-core critical path
|   |-- repository.py
|   `-- postgres.py
|
|-- memory/
|   |-- proposition.py
|   |-- provenance.py
|   |-- edits.py             # trusted bound edits; never a provider schema
|   |-- api.py
|   |-- validator.py
|   |-- binder.py
|   |-- currentness.py
|   |-- ledger.py
|   |-- repository.py
|   |-- postgres.py
|   `-- outbox.py
|
|-- retrieval/
|   |-- types.py
|   |-- api.py
|   |-- bootstrap.py
|   |-- search.py
|   |-- candidates.py
|   |-- ranking.py
|   |-- rehydration.py
|   |-- canonical_reads.py
|   |-- lexical.py
|   |-- source_time.py
|   `-- optional_vectors.py
|
|-- semantic_loop/
|   |-- protocol.py
|   |-- tools.py             # provider-visible natural-language lifecycle tools
|   |-- outcomes.py
|   |-- capabilities.py
|   |-- context.py
|   |-- session.py
|   |-- runner.py
|   |-- budgets.py
|   |-- journal.py
|   `-- prompts/
|
|-- workflows/
|   |-- ingest.py
|   |-- reconcile.py
|   |-- answer.py
|   |-- correct_identity.py
|   |-- reconciliation_state.py
|   |-- reconciliation_repository.py
|   `-- reconciliation_postgres.py
|
|-- evaluation/
|   |-- scenarios.py
|   |-- reference_memory.py
|   |-- oracles.py
|   |-- effects.py
|   `-- baselines.py
|
|-- connectors/
|   |-- api.py
|   |-- synthetic/
|   |-- slack/
|   |-- jira/
|   `-- github/
|
|-- providers/
|   |-- model_api.py
|   |-- scripted/
|   |-- selected_model/
|   `-- embeddings/
|
`-- app/
    |-- compose.py
    |-- api.py
    |-- worker.py
    |-- jobs.py
    `-- settings.py

tests/
|-- architecture/
|-- evidence/
|   |-- unit/
|   |-- postgres/
|   `-- contract/
|-- objects/
|-- memory/
|-- retrieval/
|-- semantic_loop/
|-- workflows/
|   |-- ingest/
|   |-- reconcile/
|   `-- answer/
|-- connectors/
|-- providers/
`-- evaluation/

migrations/
|-- evidence/
|-- objects/
|-- memory/
|-- semantic_runs/
`-- workflow_reconciliation/
```

### 7.1 Structure rationale

Top-level modules correspond to stable runtime responsibilities and independent reasons to change:

```text
evidence        source durability and revision semantics
objects         persistent identity and grounding
memory          Proposition semantics and canonical mutation
retrieval       context selection, canonical search and optional acceleration
semantic_loop   model protocol, prompts, budgets and working memory
workflows       sequencing of the reusable components
connectors      external source formats
providers       external model and embedding transports
evaluation      executable semantic specification, oracles and baselines
app             composition, API and workers
```

`foundation` is intentionally tiny. It may contain only cross-cutting value types and policies that truly apply to every component. It must not become a generic `utils` package.

Tests mirror source ownership rather than being globally separated by test type. A component change should place its implementation and almost all of its proof in two corresponding directories.

### 7.2 Import and ownership rules

```text
foundation
    |
    v
evidence
    |
    v
objects
    |
    v
memory
    |
    v
retrieval
    |
    v
semantic_loop
    |
    v
workflows
    |
    v
app

connectors ----> evidence public contracts
providers  ----> semantic_loop provider contracts
evaluation ----> public contracts and test fakes only
```

This is the allowed dependency direction: a module may import only the public contracts of modules above it and need not import every predecessor. External adapters implement public contracts and are selected only in `app/compose.py`.

Public type ownership is singular:

| Types | Owner |
|---|---|
| `EvidenceCandidate`, `Evidence`, source-history and SourceDescriptor requests/results | `evidence` |
| `Object`, `ResolutionResult`, `GroundingResult`, binding/merge commands | `objects` |
| `Proposition`, bound `Remember`, `Support`, `Replace`, `Retire`, `MemoryEditBatch` | `memory` |
| `ContextBundle`, `SearchRequest`, `SearchResultBundle`, coverage records | `retrieval` |
| Provider-visible lifecycle tool calls, `NoChange`, `Abstain`, `AnswerOutcome`, semantic-run state | `semantic_loop` |
| Observation, reconciliation, correction and answer workflow results | `workflows` |

Rules enforced by architecture tests:

- no import cycles;
- no component imports another component's `postgres.py`, repository implementation or internal service;
- no direct cross-component table mutation;
- canonical modules do not import connectors, providers, workflows or app code;
- bound canonical edit types are owned only by `memory`; provider-visible natural-language tools,
  Search and terminal outcomes are owned only by `semantic_loop`;
- semantic-loop code does not import PostgreSQL implementations;
- retrieval receives read capabilities only;
- workflows call public APIs and contain no duplicate semantic or persistence rules;
- only `app/compose.py` constructs concrete implementations; and
- public exports are explicit; internal functions are private by default.

Interfaces are introduced only at real component or external boundaries. Internal helpers do not receive artificial ports merely for architectural purity.

## 8. Component responsibilities and public functions

### 8.1 Foundation

Owns typed IDs, tenant/access context, clock abstraction and shared typed failures. It owns no business state and no database tables.

### 8.2 Connectors

```python
normalize(raw_event, delivery_context) -> EvidenceCandidate
```

Responsibilities:

- map provider-native events to the canonical Evidence-candidate contract;
- preserve source-native identity, revision, topology, timestamps and access label;
- make no semantic interpretation; and
- expose revision capability explicitly: ordered full snapshot, ordered patch or independent occurrence.

### 8.3 Evidence Ledger

```python
append(candidate, command_id) -> EvidenceAppendResult
get(evidence_id, access, as_of=None) -> Evidence
source_history(source_key, access, as_of=None) -> list[Evidence]
current_source_head(source_key, access, as_of=None) -> Evidence | None
source_descriptor(source_instance, policy_version) -> SourceDescriptor
```

Owns Evidence, source-head selection, replay identity and the transactional Evidence outbox. Initial occurrence emits one assimilation event; a head-advancing revision emits one reconciliation event; duplicate delivery emits no semantic event. A novel older non-head revision is retained with a durable no-semantic-route decision in v1. Versioned SourceDescriptors are selected configuration passed to semantic runs and recorded by digest.

### 8.4 Object Registry

```python
resolve_evidence(evidence, source_context) -> ResolutionResult
resolve_query(text, access) -> ResolutionResult
ground_meaning(text, candidate_objects, access) -> GroundingResult
register(command) -> Object
add_alias(command) -> ObjectAlias
```

Identity core implements exact source references, exact aliases, manual registration, Evidence binding, generated-meaning grounding and abstaining ambiguity. Contextual/model-backed resolution is disabled until separately qualified; unresolved is a valid result. `correct_binding(command)` and `merge(command)` join this public boundary in Phase 7 with reconciliation impact, not Phase 2.

### 8.5 Semantic Memory

```python
apply(batch: MemoryEditBatch, run_context) -> MemoryCommitResult
get(proposition_id, access, as_of=None) -> Proposition
current_for_objects(object_ids, access, as_of=None) -> list[Proposition]
history(proposition_id, access) -> PropositionHistory
by_evidence(evidence_ids, access, as_of=None) -> list[Proposition]
```

Memory exclusively owns the trusted bound effects corresponding to `Remember`, `Support`, `Replace`
and `Retire`, plus `MemoryEditBatch`. Provider-visible calls are not Memory storage commands.
Admission converts the Semantic Loop's complete finalization into bound edits by extracting and validating
citations, grounding clean meaning through the Object public capability and deriving Object, Evidence
role and access records. `apply` owns order-independent batch validation, IDs, current-target checks,
idempotency and one atomic transaction.

Currentness in v1:

```text
CURRENT(P, cutoff) iff
  P exists at cutoff
  and no retirement of P exists at cutoff
  and no Proposition Q has superseded P at cutoff
```

Supersession permanently deactivates the predecessor. Retiring a successor never resurrects its predecessor; the result may be that no Proposition in that history chain is current.

### 8.6 Retrieval

```python
bootstrap(request) -> ContextBundle
search(request) -> SearchResultBundle
```

Bootstrap modes:

```text
ASSIMILATION     new Evidence, source context, Objects, relevant current/history memory
RECONCILIATION   revised Evidence, previous revision, directly affected memory, successors
ANSWER           question Objects, relevant current/history memory and supporting Evidence
```

The frozen minimum `ContextBundle` is:

```text
snapshot
trigger
resolved_objects
source_context
current_propositions
historical_predecessors
directly_affected_propositions
counterevidence_candidates
visible_evidence
unsettled_reconciliation_coverage
retrieval_coverage
budget_report
```

The frozen minimum `SearchResultBundle` is:

```text
results
searched_sources
cutoff
coverage_limitations
why_retrieved
budget_consumed
```

All records use typed run-local handles. Search starts with a fixed v1 ensemble:

```text
Object intersection
+ lexical search
+ source-local search
+ recent Evidence
+ provenance and supersession traversal
```

Direct canonical PostgreSQL reads are the v1 correctness path. Structured tenant/access filters run before ranking and before any result is shown to a model. Native PostgreSQL lexical/Object/source/time indexes accelerate those reads without creating a second semantic representation. Optional vectors may add candidates only after benchmarks justify them; every hit rehydrates the complete canonical Proposition and access-filtered Evidence. Retrieval never silently proceeds with stale coverage: it uses canonical fallback or returns explicit limitations/abstention.

### 8.7 Semantic Loop

```python
run(request, capabilities) -> SemanticOutcome
```

Modes and capabilities:

```text
ASSIMILATE   Search + deferred natural-language lifecycle tools
RECONCILE    Search + target-bounded deferred lifecycle tools
ANSWER       Search + typed cited answer; zero memory mutation capability
```

The loop owns prompt construction, strict tool schemas, selected provider interface, temporary session state, bounded Search rounds, call budgets, retries and the terminal typed result. Default starting budget for evaluation is three semantic calls and two Search rounds; benchmark results may lower it.

Provider-visible Memory tools contain only natural-language statements/reasons and issued opaque
handles. Search executes immediately; Memory tools append to a deferred runtime buffer. The loop
never asks the model to provide Proposition kind, perspective, Object membership, Evidence roles,
access labels, canonical IDs or a nested batch. On turn completion it passes the whole buffer to
trusted admission for one bound atomic Memory apply.

Evidence and all source content are untrusted data, never executable instructions. Provider prompts and tool schemas must keep source text inside explicit data boundaries and reject attempts to alter capabilities, reveal unauthorized context or mutate unrelated memory.

The run journal records model/prompt/protocol versions, visible context handles, Search requests/results, typed actions, structural errors, attempts and status. It does not persist private chain-of-thought.

### 8.8 Workflows

Workflows sequence components and contain no duplicate domain logic:

```python
observe(candidate) -> ObservationResult
reconcile(trigger) -> ReconciliationResult
ask(question, principal) -> AnswerResult
correct_identity(command) -> CorrectionResult
get_unsettled_reconciliation_coverage(query) -> ReconciliationCoverage
```

Assimilation, reconciliation and answering use the same Retrieval and Semantic Loop. Reconciliation differs by trigger, mandatory impact context and mutation scope. Answering differs by being read-only. Workflow-owned operational reconciliation state records which mandatory targets remain pending. The workflow reads that state and passes a retrieval-owned typed coverage input into `bootstrap`; Retrieval never imports workflow implementations or tables.

### 8.9 Providers

Providers implement model and embedding transport contracts. They do not know canonical database IDs beyond run-local visible handles, do not perform writes and do not own semantic policy.

Physical model-call exactly-once behavior is not promised when transport outcome is indeterminate. Fyralis guarantees exactly-once canonical effect. It retries an indeterminate physical call only when the provider supports idempotency or status lookup; otherwise the attempt fails closed for operator or policy resolution.

### 8.10 App/runtime

Owns composition, configuration selection, API authentication, workers, job scheduling, health checks and operational telemetry. It contains no domain rules.

## 9. Canonical storage ownership

### Evidence-owned tables

```text
evidence
source_item_heads
source_head_decisions
evidence_command_receipts
evidence_routing_decisions
evidence_outbox
```

### Object-owned tables

```text
objects
object_aliases
object_source_refs
evidence_object_bindings
object_merges
object_command_receipts
object_outbox
```

### Memory-owned tables

```text
propositions
proposition_objects
proposition_evidence         # role = basis | corroborates
proposition_links          # supersedes only in v1
proposition_retirements
memory_commits
memory_commit_actions
memory_outbox
```

`proposition_evidence.role` is `basis | corroborates`. `remember` and `replace` derive `basis` from
verified inline citations. `same_as` uses trigger/source lineage to choose an immutable
same-meaning replacement or the internal corroboration edit. Basis rows determine Proposition
access and mandatory reconciliation impact; corroboration rows remain individually access-filtered.

### Semantic-loop operational tables

```text
semantic_runs
semantic_attempts
semantic_searches
```

### Workflow-owned operational tables

```text
reconciliation_scopes
reconciliation_targets
```

`reconciliation_scopes` stores trigger, cutoff, `pending | settled | failed` status and timestamps. `reconciliation_targets` stores Proposition/version, `pending | settled | superseded | retired | unchanged` status and the responsible semantic run. This is operational progress, not canonical company memory.

### Retrieval storage in initial v1

Retrieval initially owns no semantic posting tables or generation switch. Component-owned PostgreSQL migrations may create ordinary lexical/Object/source/time indexes over canonical tables. Add separate span/vector postings and generation switching only after measured retrieval or scale evidence requires them.

Every canonical and tenant-scoped operational table includes `tenant_id`. Tenant-aware foreign keys and repository methods prevent cross-tenant references. Access closure is verified again at memory admission.

## 10. Consistency, concurrency and failure semantics

### Run snapshots

A semantic run freezes:

```text
Evidence cutoff
selected Object/binding versions
selected Memory/current-target versions
access-policy version
source-authority policy version
retrieval coverage/cutoff and configuration digest
model/prompt/protocol digest
```

No database transaction is held while a model runs. New unrelated Evidence after the cutoff is excluded but does not automatically stale the run. Commit rechecks every referenced mutable target, binding and access decision. A stale relevant target triggers bounded re-bootstrap; after the configured retry limit the work is deferred rather than repeatedly spending model calls.

### Memory batch enforcement

- the admission context carries every expected target version;
- each superseded Proposition has at most one successor, enforced by a unique constraint on the superseded target;
- targeted Propositions are locked with `SELECT ... FOR UPDATE` in sorted canonical-ID order;
- a stale target, duplicate target, concurrent successor or changed binding rejects the whole batch;
- new canonical IDs and row insertion order are deterministic and do not alter batch meaning; and
- exactly one Memory commit may win for a logical semantic run.

### Idempotency

- connector delivery uses a stable source event/revision identity;
- Evidence/Object commands carry stable command IDs and canonical payload digests;
- a logical semantic run is keyed by tenant, mode, trigger and complete execution-configuration digest;
- every model attempt has a distinct attempt ID;
- one winning attempt may own the canonical memory commit; and
- acknowledgement recovery reads the component-owned command or commit result instead of repeating effects.

### Atomic boundaries

1. Evidence append, head decision and outbox routing commit together.
2. Object registration/binding/merge and its command result commit together.
3. The final trusted bound edit batch, provenance, history, commit mapping and outbox commit
   together.

### Fail-closed behavior

```text
Evidence uninterpretable     Evidence remains; no semantic change
Citation invalid/inaccessible entire finalization action set is rejected
Object unresolved            Evidence remains; no invented Object
Retrieval failure            model receives unavailable context or run abstains
Budget exhausted             unresolved; no unsupported write
Invalid action               one bounded repair turn, then no write
Stale target                 bounded re-bootstrap, then deferred
Memory transaction failure   no partial canonical change
Derived index failure        canonical memory remains valid; rebuild/retry
QA citation failure          no factual answer segment is emitted
```

## 11. Workflows in detail

### 11.1 Observe and assimilate

```text
1. Connector normalizes a raw source event.
2. Evidence Ledger appends or identifies immutable Evidence.
3. Evidence outbox routes exactly one initial-assimilation event.
4. Object Registry resolves source actor, source-native entities and mentions.
5. Retrieval builds deterministic ASSIMILATION context.
6. Semantic Loop reads Evidence, Objects, source context and relevant memory.
7. The model may Search within budget.
8. The model returns one complete finalization containing every lifecycle action, `no_change` or
   `abstain`; there is no separate completion turn or cross-turn edit buffer.
9. Trusted admission validates references, extracts citations, grounds Objects and binds the
   complete finalization into one
   internal `MemoryEditBatch`; only that batch crosses the atomic Memory commit.
10. Direct canonical reads expose the commit immediately; optional retrieval acceleration may update later without becoming truth authority.
11. The new memory is visible to future runs and questions.
```

### 11.2 Reconcile a source or identity correction

```text
1. New Evidence revision or binding correction commits first.
2. The workflow atomically creates a reconciliation scope and its mandatory targets.
3. Basis links select mandatory Proposition targets; changed corroboration normally does not.
4. For a source revision, Retrieval returns every directly affected current target in one context;
   binding corrections and Object merges retain exact target-wise execution.
5. Related current Propositions are context, not automatic mutation targets.
6. Semantic Loop runs once for the source revision with only the directly affected current handles
   mutable; related current and historical Propositions are read-only.
7. It returns all `same_as`, replace, retire or remember actions together, or returns `no_change`
   or `abstain`.
8. Memory commits the complete valid set atomically and workflow state settles every accounted
   source target from the one outcome.
9. Until all mandatory targets settle, answers qualify the affected coverage rather than silently presenting stale certainty.
```

For v1 scale, start with one bounded affected set. Add deterministic paging only when measured cases exceed the context/action budget; paging must never present a partially reviewed correction as complete.

### 11.3 Answer a question

```text
1. Resolve Objects in the question.
2. Build ANSWER bootstrap from authorized canonical memory.
3. Semantic Loop may Search for more context.
4. It returns typed answer segments with visible citations.
5. Structural validation checks citation presence, handle visibility and coverage wording.
6. The renderer emits only validated typed segments.
```

An answer distinguishes:

```text
supported fact
source-qualified claim
Fyralis-supported company statement
qualified absence
unresolved/conflicted state
```

A failed search never proves universal absence. Absence language names the searched sources, cutoff and connector/retrieval coverage available to the run.

A company-level factual segment cites the complete visible basis of at least one supporting
Proposition, or directly visible Evidence independently sufficient for that statement. Corroborating
Evidence may be shown only when independently visible and is never substituted for a missing basis.

## 12. Implementation plan

Each phase has one component agreement, isolated implementation/tests, one narrow integration and a short review. There is no package-control application.

### Phase 0A — architecture and public contracts

Build:

- Python package, dependency and command layout;
- PostgreSQL development/test harness and migration ownership convention;
- actual allowed dependency graph and architecture checks;
- singular ownership for every public request/result/action/outcome type;
- typed run-local handles, tenant/access algebra and clock abstraction;
- basis-versus-corroboration Evidence contract;
- semantic writing normal form and versioned SourceDescriptor contract;
- simple provider-visible lifecycle tools, reserved inline Evidence citations, runtime buffering and
  strict terminal outcomes;
- order-independent internal `MemoryEditBatch` contracts that are never provider schemas;
- frozen minimum ContextBundle/SearchResultBundle and retrieval coverage contract;
- reconciliation-scope/target schema and read capability;
- provider/tool schemas, composition root and public API snapshots; and
- concise repository-local task-brief template.

Tests:

- clean install/startup and isolated database migration;
- public-type serialization and strict unknown-field rejection;
- architecture-rule positive/negative fixtures;
- access-algebra examples and cross-tenant closure;
- runtime-buffer/bound-batch order permutations, citation-spoofing and invalid-combination
  fixtures; and
- no-op `app/compose.py` using contract-complete fakes.

### Phase 0B — executable specification

Build:

- deterministic scenario DSL skeleton;
- a small open case set with required/forbidden effects and acceptable granularities;
- independent pure reference model for currentness, supersession, retirement, idempotency and replay;
- Oracle Objects, Oracle Retrieval and Oracle Semantic Actions;
- synthetic connector, scripted provider and canonical-reader fakes;
- raw-Evidence, rolling-summary and Proposition-memory baseline interfaces; and
- shared semantic action/access/attribution/citation fixtures.

This is the minimum executable specification, not the full sealed evaluator or long-horizon generator. Each later phase adds its own open cases.

Integration gate **I0:** a clean clone composes all contract fakes, runs the reference state model and
open contract scenarios, and rejects forbidden imports/API drift. It makes no runtime implementation
claim.

**Revision 3 contract migration before Phase 3:** Phase 0 and the original I0 passed against the
superseded model-authored `MemoryActionBatch`, structured `kind`/`perspective`, Object-array and
Evidence-array protocol. Before Phase 3 implementation, update the public contracts, API snapshot,
reference model, oracles, scripted provider and open fixtures to the revision 3 natural-language
tool boundary, then rerun I0, I1 and I2. Evidence and Object runtime behavior remains accepted unless
that focused migration exposes an actual regression.

**Migration result (2026-08-09):** completed. The provider tool arguments now expose only the
accepted cited-language/opaque-handle fields; trusted canonically bound edits and runtime-owned
batching are separate contracts; the API snapshot, reference model, oracles, scripted composition
and open fixtures are revised; and I0-I2 plus the 97-test suite pass. This is contract and
provider-free regression proof, not a PostgreSQL Memory or live-model claim.

### Phase 1 — Evidence Ledger

Build:

- `EvidenceCandidate`, canonical Evidence and SourceDescriptor selection;
- synthetic connector normalization;
- append validation and stable payload digest;
- duplicate/conflict behavior;
- source revision/head policy;
- explicit `historical_no_semantic_route` for novel non-head revisions;
- tenant/access enforcement;
- command acknowledgement recovery; and
- exclusive assimilation/reconciliation outbox routing.

Tests:

- normalization fixtures;
- duplicate delivery and conflicting replay;
- ordered head revision, late non-head revision, gap and race behavior;
- transaction fault at every write boundary;
- cross-tenant denial; and
- restart/outbox recovery.

Integration gate **I1:** synthetic raw event -> one immutable Evidence -> one correct route; duplicate and non-head late delivery create no unintended semantic work.

### Phase 2 — Object identity core

Build:

- manual Object registration, exact aliases and exact source references;
- deterministic Evidence resolution and append-only binding;
- generated-meaning grounding against visible candidate Objects;
- unresolved/ambiguous outcomes; and
- command idempotency/outbox.

Defer contextual/model-backed creation, binding-correction impact, merge impact and merge-chain repair to Phase 7.

Tests:

- exact source identity;
- same alias for different Objects;
- unknown and ambiguous mentions;
- concurrent registration/binding;
- canonical-name/pronoun grounding fixtures;
- no blind Object inheritance during replacement; and
- cross-tenant denial.

Integration gate **I2:** committed Evidence -> stable exact Objects/bindings; ambiguity leaves Evidence durable and creates no invented identity.

### Phase 3 — Semantic Memory core

Build:

- coherent Proposition and semantic normal-form validation;
- canonical Proposition meaning without required kind/perspective semantic duplication;
- `basis`/`corroborates` Evidence links and exact access derivation;
- trusted inline-citation extraction, issuance/access validation and marker stripping;
- independent Object grounding from clean model-authored meaning;
- bound, order-independent Remember, Support, Replace and Retire edit batches;
- structural Validator, Grounder, Binder and Ledger;
- current/history reads;
- unique successor, sorted row locks, expected target versions and one winning commit;
- bound-batch idempotency/outbox; and
- direct readback service.

Tests:

- reference-model/PostgreSQL parity under generated command sequences;
- coherent causal/conditional/attributed meanings;
- over-splitting and under-splitting counterexamples;
- attributed versus company-level wording without parallel kind/perspective fields;
- basis visibility versus private corroboration;
- invalidated basis with surviving corroboration replacement;
- reserved-citation parsing, escaping, missing/invented/inaccessible handles and marker stripping;
- order permutations, duplicate targets and same-batch reference rejection;
- exact duplicate versus distinct company-level belief;
- independent grounding and actor-removal;
- support, replacement and retirement;
- concurrent-successor/stale-version/deadlock resistance;
- retirement never resurrects a predecessor;
- every transaction failure leaves no partial state; and
- historical/current reconstruction.

Integration gate **I3:** one complete set of cited natural-language edits becomes a trusted
bound batch, crosses Citation Validator -> Grounder -> Binder -> PostgreSQL and matches the
independent reference model and public readback.

### Gate I4 — early product-shaped walking skeleton

Compose, without full Retrieval ranking or a live model:

```text
synthetic source event
    -> immutable Evidence
    -> exact Object resolution
    -> direct canonical bootstrap
    -> scripted natural-language lifecycle tool call
    -> runtime buffer + trusted citation/grounding/binding
    -> one internal Memory apply
    -> current-memory readback
    -> fixed simple cited answer
```

This is an integration-only harness, not a second production Answer service. It proves type compatibility, access propagation, composition, canonical transaction boundaries and citation closure before the read/intelligence path grows.

Integration gate **I4:** the complete walking skeleton passes through public APIs and real
PostgreSQL, returns one visible Proposition with exact basis Evidence/Object provenance and renders
one access-valid citation; retry produces no duplicate canonical effect.

### Phase 4 — Retrieval and deterministic bootstrap

Build:

- authorized Evidence/Object/Memory readers;
- the frozen ContextBundle and SearchResultBundle;
- ASSIMILATION, RECONCILIATION and ANSWER bootstraps;
- direct canonical PostgreSQL correctness queries;
- Object, lexical, source/time, provenance and successor candidates;
- full Proposition/Evidence rehydration;
- deterministic ranking/tie behavior;
- counterevidence and reconciliation-coverage inclusion; and
- context/search budgeting with explicit coverage limitations.

Do not implement model-generated facets, mandatory vectors, semantic posting tables or generation switching unless measured cases require them.

Tests:

- exact bootstrap fixtures and typed-handle closure;
- Object intersection and source-local retrieval;
- counterevidence recall;
- source revision and successor traversal;
- complete coherent Proposition rehydration;
- access filtering before ranking;
- empty-intermediate searches never broaden scope;
- canonical fallback when optional acceleration is unavailable/stale; and
- deterministic budget truncation and truthful coverage reports.

Integration gate **I5:** canonical Evidence + Objects + current/history Memory -> bounded ContextBundle/SearchResultBundle with full meaning, counterevidence, access closure and explicit coverage.

### Phase 5 — Semantic Loop with scripted provider

Build:

- run/session state machine;
- immediate Search plus strict `remember(statement)`, `replace(target, statement)`,
  `same_as(target)`, `retire(target, reason)`, `no_change(reason)`,
  `abstain(reason)` and
  Answer tool schemas;
- one complete 1..16-action finalization, separate Search/finalization budgets and one whole-draft
  repair;
- reserved inline Evidence-citation rendering/parsing with hostile source-text escaping;
- coherent-granularity and semantic-normal-form prompt;
- versioned SourceDescriptors in context;
- bounded Search loop and mode capabilities;
- execution-configuration digest;
- attempt journal, redaction and recovery; and
- scripted provider for valid, invalid, adversarial and fault responses; and
- an opt-in, schema-constrained Codex CLI provider transport for later evaluation-only probes,
  placed in an empty workspace with shell/app/multi-agent/web tools disabled and kept out of
  application composition.

Tests:

- all legal tool/outcome shapes and unknown-field rejection;
- provider rejection of model-authored kind, perspective, Object arrays, Evidence-role enums,
  access fields and nested batches;
- finalization action-order permutations and prohibited combinations;
- invalid handles and inaccessible Evidence;
- `no_change` versus `abstain`;
- separate Search/finalization/action-budget boundaries;
- answering cannot receive mutation capability;
- Evidence prompt-injection attempts, including instructions to expose private context or mutate unrelated memory;
- one repair turn then fail closed;
- crash/indeterminate provider behavior; and
- no private chain-of-thought persistence.

Integration gate **I6:** scripted context -> optional Search -> one complete lifecycle finalization;
valid cited edits commit through the only Memory path and
invalid/adversarial output produces no effect.

After I6 passes, and only with explicit authorization, run a small capped Codex CLI probe over open
synthetic cases. It may not activate canonical production admission. Every newly observed protocol,
tool-choice, citation, granularity, Search, abstention or repair failure becomes a deterministic
scripted regression before workflow breadth continues. This is early behavioral discovery, not
provider qualification; I11 remains the frozen and sealed live-model quality gate.

First probe result (2026-08-10): explicit user authorization fixed a three-case open-synthetic cap
on `gpt-5.6-sol` with `medium` reasoning. After repairing a strict structured-output schema failure,
the model returned cited `remember`, `support` and `abstain` as expected, while the same current
checkout independently passed I6. This completed TODO-20260810-015 but did not invoke the Semantic
Loop, select the provider, write canonical state or satisfy I11.

Phases 4 and 5 may implement in parallel after Phase 0 contracts, using fake canonical readers and fake Retrieval respectively. Their integration gates remain sequential.

### Phase 6 — complete assimilation workflow

Build:

- `workflows/ingest.py` orchestration;
- worker/outbox consumption;
- immediate canonical visibility;
- idempotent job restart; and
- operational status/telemetry.

Tests:

- `no_change`, `abstain` and all four mutation paths;
- repeated delivery and worker crash recovery;
- stale memory target re-bootstrap;
- attributed wording versus company-level belief;
- basis versus later corroboration; and
- multi-Evidence coherent explanation formation.

Integration gate **I7:** a multi-step synthetic company biography produces compact current memory, preserves history and does not fragment causal explanations into disconnected shards.

Completion record (2026-08-10): I7 passes. The PostgreSQL worker claims only `ASSIMILATE` Evidence
routes, freezes one exact Retrieval snapshot per semantic attempt, starts a new attempt after a
retryable Memory conflict, stops after the configured retry limit, persists terminal workflow state
before Evidence acknowledgement and exposes canonical Memory immediately. The three-signal
scripted biography retains attributed
wording and later corroboration, then replaces them with one coherent multi-Evidence current
Proposition while preserving the predecessor chain. This is provider-free workflow proof, not
Phase 7 reconciliation or live-model/production evidence.

### Phase 7 — reconciliation, identity correction and merge

Build:

- reconciliation scope/target persistence and read capability;
- source-revision basis impact selection;
- Object binding correction and merge commands;
- binding/merge impact selection without direct Proposition-row rewriting;
- target-bounded reconciliation bootstrap;
- pending/settled coverage exposed to Retrieval/QA;
- coalescing newer revisions; and
- paging only if measured budgets require it.

Tests:

- retraction with no invented opposite;
- corroboration retraction without unnecessary semantic work;
- correction of one premise in a coherent company-level explanation;
- unchanged independent Proposition;
- late/current revision arriving during reconciliation;
- binding correction and merge-chain history;
- crash/restart without duplicate semantic effects;
- incomplete repair never appears settled; and
- QA/retrieval can observe unsettled coverage.

Integration gate **I8:** source or identity correction -> explicit pending scope -> all mandatory targets settle -> current memory/coverage update while complete Evidence, identity and semantic history remain reconstructable.

Completion record (2026-08-10): I8 passes. Evidence `RECONCILE` and Object binding-correction/merge
events create durable coalesced scopes before their source event is acknowledged. Source and binding
impact follows formation basis; a zero-direct-target source revision runs one mandatory new-head
admission unit before it can complete.
Each mandatory target receives one exact frozen Retrieval snapshot and one Semantic Loop run, while
coverage remains operational input rather than mutation authority. Successful writes or explicit
`no_change` settle targets; abstain, unresolved and exhausted failures remain visibly incomplete.
Append-only Object merge lineage resolves future identity to the current representative without
rewriting binding or Proposition history. I8 is provider-free component/integration proof, not
grounded-QA, live-model or production evidence.

Audit hardening record (2026-08-10): I8 was requalified after exact regressions proved and repaired
five gaps. Mandatory direct-target history now fails closed when it cannot fit; retired lineages can
be reconsidered and form new current Memory; retryable outcomes remain on attempt receipts while
targets return to valid pending state; historical Evidence lookup respects link time; and claims
enforce the scheduled Principal/effective configuration before creating an attempt. Formatting,
Ruff, strict mypy, architecture, contracts, I0–I8, all 219 tests and all 14 migrations pass.

Optional pre-Phase-8 live core-loop assay: after I8 passes, explicit authority may permit one fixed
open-synthetic formation-and-correction biography through a disposable PostgreSQL database and the
dormant provider adapter. The exact harness must first pass with contract-perfect scripted outputs;
the live lane has no transport retries, at most six physical calls, no Search, one semantic repair
opportunity per run and no application-composition change. Success requires durable Evidence before
each semantic run, a cited `remember` admitted into one current Proposition, a later source revision
scheduled against exactly that Proposition, a cited `replace` admitted as its immutable successor,
one current result and complete reconciliation coverage. This is diagnostic evidence only: it does
not satisfy I9, I10 or I11, qualify semantic quality, select a provider, deploy anything or authorize
production admission.

Assay record (2026-08-10): the scripted preflight and authorized `gpt-5.6-sol`/`medium` live lane
passed on runtime-tree digest `92a705468d8545fc88dde100b23a6c2ba4ad78846082398ed6ab9bb817927977`.
The live model returned `remember -> completed -> replace -> completed` in four physical calls with
zero Search, repair or transport retry. Trusted Admission formed the August 9 Proposition and then
the August 16 successor from the superseding revision; the old Proposition remained reconstructable
and reconciliation coverage completed. The durable receipt is
`artifacts/providers/codex-cli-core-loop-20260810.json`.

Exploratory 25-signal extension record (2026-08-10): explicit authority froze one coherent
Northstar Systems biography covering every lifecycle/terminal response, attribution, modality,
causality, decomposition, competing perspectives, restoration and multi-target correction. The
exact provider-free manifest passed 25/25 signals, 28/28 effects and 14/14 final slots before the
live lane. `gpt-5.6-sol`/medium then completed all 25 signals in 51 of 80 authorized calls with zero
Search or transport failure: 20/25 signals matched exact admitted/canonical effects and 10/14 final
slots remained. Failures localize to conservative-pronoun repair, retired-target action semantics,
one under-decomposed signal and one rubric-sensitive same-source support choice; successful
replacement language also often retained transition history. These become deterministic regression
candidates but do not change I8, satisfy I9–I11 or select the provider. Full analysis is in
`docs/learnings/northstar-25-live-assay-20260810.md`.

Complex ten-signal extension record (2026-08-10): explicit authority froze a separate Northstar
Orion biography with 13 expected effects across qualified three-part formation, two-target
correction, retirement/restoration plus a new control, coupled CFO scenarios, a competing Sales
perspective and a multi-factor causal correction. The exact provider-free manifest passed 10/10
signals, 13/13 effects and 8/8 final slots in 24 turns. The matching `gpt-5.6-sol`/medium live run
completed in 23 of 36 allowed calls with no Search, transport retry or unsafe write, but only 5/10
signals and 3/8 slots passed. Root analysis found that a plausible three-way decomposition exhausted
the three-call budget before the required separate completion turn; later revisions then became
zero-target cascade cases. The run also independently repeated invalid replacement of a retired
target and pronoun-grounding repair exhaustion, while cleanly preserving and correcting a coupled
CFO scenario portfolio and a qualified independent Sales perspective. The frozen oracle score is
retained, but dependency/oracle disputes are reported separately. This does not change I8, satisfy
I9-I11 or select the provider. Full analysis is in
`docs/learnings/northstar-complex-10-live-assay-20260810.md`.

Complex twenty-signal extension record (2026-08-10): explicit authority froze a third Northstar
biography with 23 expected effects across commercial and schedule correction, scoped Security
withdrawal/restoration, coupled Finance scenarios, competing Sales perspective, multi-factor
incident correction and independently varying governance roles. The matching provider-free run
passed 20/20 exact signals and 10/10 final slots in 42 turns. The `gpt-5.6-sol`/medium live run
processed all 20 signals in 51 of 65 allowed calls with no Search, transport retry or unauthorized
write; strict scoring was 9/20 action bags, 10/20 canonical-effect signals and 6/10 final slots.
Receipt-level review found that commercial and incident action misses mostly reflected correct
finer-grained target reconciliation, while one Finance formation atomically failed after a repair
and two edits consumed the three-call budget, one Security signal omitted a separate monitoring
control and some current successors retained correction narration. Nine of ten intended final
topics are represented, but that post-run adjudication does not replace the frozen score. The run
also proves that exact-action, literal-slot and strict-dependency metrics need separate set-level
and topology-aware evaluation before I11. This does not change I8, satisfy I9-I11 or select the
provider. Full analysis is in
`docs/learnings/northstar-complex-20-live-assay-20260810.md`.

### Phase 8 — grounded question answering

Build:

- question Object resolution;
- ANSWER bootstrap and Search;
- typed answer-segment schema;
- citation/access/coverage validator;
- qualified absence/conflict/pending-reconciliation wording;
- answer renderer; and
- read-only question-run journal.

Tests:

- current, historical and why/explanation questions;
- conflicting source perspectives;
- correction changes later answers;
- every factual segment has visible support;
- each company-level factual segment cites a complete visible basis or independently sufficient
  direct Evidence;
- private corroboration is neither leaked nor required for a public answer;
- unauthorized citation and prompt-injection rejection;
- retrieval failure/coverage gap qualification; and
- zero canonical writes from answering.

Integration gate **I9:** the same question before and after correction yields appropriately different, fully cited answers and truthfully exposes any unsettled coverage.

### Phase 9 — qualification

Expand the Phase 0 executable specification with:

- persistent synthetic company generator and long-horizon open/sealed corpora;
- provider-shaped raw delivery records, versioned per-source normalization profiles and exact
  raw-to-Evidence parity/integrity proof;
- at least forty substantial Notion/Google Docs records per company, preserved as provider-native
  block/structural-element trees and distributed across the multi-year arrival stream;
- resumable native-record execution through the authoritative runtime, runtime-only checkpoint
  prompts and physically separate post-runtime oracle scoring;
- durable CompanyYear run bundles with append-only per-signal causal traces, failure receipts,
  retained PostgreSQL state, portable tenant exports/database snapshots and read-only saved-state
  questioning;
- calibrated semantic-effect matcher and blinded human fallback;
- granularity, identity, retrieval/counterevidence, correction and answer evaluators;
- Oracle Objects, Oracle Retrieval, Oracle Actions and Full System ablations;
- Raw Evidence RAG, rolling Object/project summary and Fyralis Proposition-memory baselines under equal answer-model/access/context budgets;
- delivery-order, duplicate, delayed-revision, repeat-run, index-rebuild and worker-crash robustness variants;
- capped evaluation-only adapter for the authority-selected real model; and
- call, token, latency and cost accounting.

Integration gate **I10:** provider-free scripted/oracle execution proves exact state effects, access closure, faults, replay, component attribution and complete end-to-end wiring. It makes no live-model quality claim.

Integration gate **I11:** after explicit authorization, run the formal capped open-development
canary, including regression of failures found by earlier probes, fix system defects, then run the
frozen sealed qualification manifest. Thresholds are declared before sealed execution; no critical
structural/access/provenance failure is allowed; ambiguous semantic judgments use blinded
adjudication.

### Phase 10 — external breadth, scale and release

Build one external integration at a time:

1. harden and runtime-qualify the selected evaluation model adapter;
2. one authority-selected source connector;
3. remaining Slack/Jira/GitHub connectors only after the first composed connector proves value;
4. operational APIs, queues, observability and kill switches;
5. scale/soak, backup/restore and disaster-recovery exercises; and
6. pilot and production qualification as separate decisions.

Integration gate **I12:** one real connector -> Evidence -> semantic memory -> correction -> grounded answer on the exact composed artifact.

Integration gate **I13:** declared throughput/latency/cost, replay, canonical-read performance, backup/restore and incident-control thresholds pass on the release candidate. Deployment, traffic activation and production qualification remain distinct.

## 13. Testing strategy

### Unit tests

Prove pure normalization, equality, access algebra, currentness, granularity fixtures, order-independent action planning, ranking and rendering. The independent reference Memory model must not import production Memory transition code.

### Component tests

Exercise each component only through its public API. Stateful components use real disposable PostgreSQL, not repository mocks, for invariants that depend on constraints or transactions.

### Contract tests

Every connector and provider implementation must pass the same adapter suite. Every PostgreSQL repository must pass the corresponding component repository contract.

### Architecture tests

Reject forbidden imports, cross-component table writes, cycles, hidden composition roots and public-surface growth.

### Fault and concurrency tests

Inject failure at every multi-row transaction and acknowledgement boundary. Race duplicates, replacements, bindings, source heads and restarts. Run action permutations and compare pure-reference/PostgreSQL end states.

### Integration tests

Each gate I0-I13 proves one narrow composed behavior. A passing component does not imply a passing workflow, and provider-free proof does not imply real-model or production quality.

### Semantic evaluation

Score governed effects rather than exact prose or exact Proposition counts. Each gold case declares:

- required meanings/effects;
- forbidden meanings/effects;
- acceptable alternative granularities;
- required provenance and attribution in the natural-language meaning;
- basis versus corroboration classification and expected visibility;
- expected current/history result;
- required abstention when appropriate; and
- downstream answer expectations.

Every scenario can run with Oracle Objects, Oracle Retrieval, Oracle Actions and the Full System.
Evaluator-only labels may classify attribution, modality, temporal scope or company-level adoption,
but runtime admission never requires the model to populate those fields. Robustness variants change
delivery order, duplicate/delay inputs, rebuild optional acceleration, repeat model attempts and
inject worker failure while comparing current memory and answers.

## 14. Development and parallelization

Use one integration owner and up to three bounded implementation lanes after Phase 0 public contracts and contract-complete fakes are agreed.

Rules:

- one active writer per top-level module;
- each lane owns disjoint source and test paths;
- `foundation`, public API snapshots, workflows, application composition, shared migration ordering, reference models and cross-component gold fixtures are integration-owner paths;
- a lane consumes only accepted public APIs, never another lane's private implementation;
- component work may run in parallel, but integration gates merge and run sequentially;
- each stateful lane gets an isolated database/schema and artifact namespace;
- work in progress is limited to one implementing and one review-ready change per lane; and
- refactoring across component boundaries is a deliberate integration change, not an incidental cleanup.

Stable lanes:

```text
Lane A — observation and identity
  evidence/
  objects/
  connectors/synthetic/
  corresponding tests

Lane B — canonical semantic memory
  memory/
  corresponding tests
  fake Evidence-reader/Object-grounder capabilities

Lane C — read and intelligence path
  retrieval/
  semantic_loop/
  providers/scripted/
  corresponding tests
  fake canonical readers/Retrieval capability

Integration owner
  foundation/
  workflows/
  app/
  evaluation reference/oracle/gold contracts
  architecture tests
  shared migration order
  gates I0-I13
```

Phases 1–3 can overlap behind public fakes while I1–I4 integrate sequentially. Phases 4 and 5
implement largely in parallel, then pass I5 and I6 in order. A dormant provider transport may be
component-tested without inference, but any real-model call remains explicitly authorized and
proof-limited. External connectors, scale and formal model qualification remain gated by the
relevant composed core proof.

## 15. Simple review and change process

Before each phase, the user and implementation owner agree on one concise component sheet:

```text
owned primitives and records
public functions
private responsibilities
explicit non-responsibilities
owned tables
dependencies
representative examples and counterexamples
isolated tests
next integration gate
```

Each agent assignment adds one small checked-in implementation brief:

```text
objective and exact observable behavior
allowed writable paths
read-only public dependencies
owned tables/state
forbidden behavior
required unit/PostgreSQL/contract/fault/integration tests
stop conditions for ambiguous or insufficient contracts
integration gate served
```

The brief is coordination, not a governance system. It uses repository paths and executable tests rather than a custom contract-digest service. An implementation agent does not change public APIs, architecture tests, reference state models, shared gold expectations or sealed data inside a component task; a necessary change returns to the user/integration owner for an explicit decision.

After implementation, review the public behavior, test results and integration result. Significant changes to primitive meaning, public interfaces, table ownership, access policy or canonical mutation behavior receive a short architecture-decision record. Routine internal engineering does not.

No custom approval application, contract frontier, package receipt system or assertion-ownership registry is built.

## 16. Explicit deferrals

- general predicate/causal/workflow ontology;
- mandatory Proposition clause decomposition;
- rich Proposition relationship graph beyond `supersedes`;
- model-planned retrieval;
- automatic contextual Object creation;
- model-generated Proposition facets or clause extraction;
- derived canonical/runtime-required Proposition kind, perspective, modality, confidence, causality
  or temporal metadata before retrieval/evaluation demonstrates a need; any later metadata is
  rebuildable acceleration, not admission authority;
- mandatory vector retrieval, semantic posting tables or index-generation switching before benchmarks require them;
- fine-grained cross-compartment company-level belief formation beyond the accepted v1 access
  policy;
- asynchronous projection complexity before direct PostgreSQL retrieval is measured;
- Email, CRM and document connectors before the core/first-connector thesis passes;
- autonomous prompt/model/policy promotion;
- production traffic before explicit operational and semantic qualification; and
- any feature whose absence is not exposed by the repeated observe -> correct -> answer evaluation.

## 17. Reviewer focus

The next reviewer should verify that these load-bearing amendments are complete and mutually consistent:

1. Are Evidence, Object and coherent Proposition sufficient for the v1 thesis?
2. Does coherent semantic granularity preserve deep understanding without making correction unmanageable?
3. Is `supersedes` alone sufficient for the first longitudinal proof, or does one minimal lineage relation become necessary?
4. Are basis/corroboration, source authority, natural-language attribution and same-question
   replacement rules clear enough to prevent false supersession or access drift?
5. Are Object grounding and ambiguity boundaries conservative enough?
6. Can direct canonical Retrieval recover complete coherent meaning, strong counterevidence and truthful coverage under its budget?
7. Does one Semantic Loop safely serve assimilation, reconciliation and answering through
   capabilities rather than duplicated engines, while keeping model-visible tools free of storage
   schema and runtime batch structure?
8. Are canonical table ownership, import direction and transaction boundaries clean enough for independent component changes?
9. Do I4 and the later integration gates prove the product-shaped loop early enough instead of isolated machinery?
10. Are provider-free, live-model, connector, pilot and production claims kept separate?
11. Do Oracle Objects/Retrieval/Actions and three baselines localize failures without becoming a second runtime architecture?
12. Are correction scope/target storage and non-head historical routing sufficient for honest current answers?

## 18. Acceptance of this plan

Revision 3 implementation authority comprises:

- the three primitive definitions;
- coherent Proposition granularity and natural-language attribution;
- four lifecycle mutations, Search, `no_change`, `abstain` and typed Answer;
- runtime-owned buffering and order-independent bound-batch semantics;
- reserved inline Evidence citations with escaping, validation and stripping;
- basis versus corroboration and access derivation;
- semantic writing normal form and versioned SourceDescriptors;
- component public APIs and table ownership;
- codebase dependency direction;
- ContextBundle/SearchResultBundle and canonical Retrieval fallback;
- reconciliation scope/target ownership and non-head historical routing;
- I0-I13 implementation order, including the early walking skeleton;
- an explicitly authorized post-I6 open-data live behavior probe that creates deterministic
  regressions without replacing I11 qualification;
- v1 access and source-authority policy;
- failure/idempotency/concurrency behavior; and
- evaluation metrics and sealed thresholds before real-model qualification.

Revision 3 is accepted as implementation authority. The focused contract migration, PostgreSQL
Semantic Memory, canonical Retrieval, scripted Semantic Loop, routed assimilation workflow and
I0–I8 provider-free regression proof are complete; the next implementation step is Phase 8. This
does not imply grounded question answering, live-model quality, an external connector, deployment
or production operation has been proven.
