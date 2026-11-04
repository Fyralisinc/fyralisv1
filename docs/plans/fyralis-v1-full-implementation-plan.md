# Fyralis v1 Full Implementation Plan — historical

- **Status:** superseded historical plan; do not use for implementation
- **Authoritative replacement:**
  `docs/plans/fyralis-v1-reviewer-implementation-plan.md`, accepted revision 3
- **System:** simplified semantic memory built from immutable Evidence, stable Objects, and natural-language Propositions
- **Delivery shape:** modular monolith with explicit component ports, one composition root, and PostgreSQL
- **Control catalog:** `docs/plans/fyralis-v1-controlled-work-package-catalog.md`
- **Proof policy:** contract-perfect provider-free execution before any real-model qualification
- **Activation policy:** implementation, qualification, pilot, deployment, and traffic activation are separate decisions
- **Date:** 2026-08-09

> This document preserves the earlier control-frontier design and its reasoning. Its structured
> Proposition kind/perspective fields, model-authored action batches, explicit Object/Evidence arrays
> and provenance-role protocol are not current implementation requirements. Revision 3 of the
> reviewer plan freezes the natural-language memory-edit boundary: the model chooses lifecycle tools
> and writes cited language; trusted runtime code owns citation extraction, Object grounding,
> `basis | corroborates`, canonical binding and atomic batching.

In this plan, **provider-free** means no external model-inference provider call. Source-system adapters are called connectors; their fixture/sandbox/live evidence is reported separately. Default CI performs no external network call of either kind.

In this historical design, implementation authority was governed by the companion
[Controlled Work-Package Catalog](fyralis-v1-controlled-work-package-catalog.md). That control model
is no longer active; the accepted reviewer plan is authoritative.

## 1. Objective

Build the complete bounded Fyralis v1 system described by the architecture:

```text
source occurrence
  -> immutable Evidence
  -> Object resolution
  -> deterministic bootstrap
  -> bounded semantic deliberation and optional search
  -> one final batch of semantic memory actions
  -> deterministic validation and binding
  -> one atomic canonical memory commit
  -> later assimilation, reconciliation, retrieval, and grounded answers
```

The plan deliberately optimizes for six properties:

1. **Isolation.** Each component owns one responsibility, one public API, and its own mutable state.
2. **Replaceability.** Retrieval, prompts, model providers, resolvers, and source adapters can be changed without rewriting canonical storage.
3. **Composability.** Components are integrated through small typed ports, not shared internals or database-row coupling.
4. **Provability.** Every component is proved alone, against its contract, with its immediate neighbors, and then through an increasingly complete vertical slice.
5. **Controllability.** Primitive definitions, individual functions, component assembly and integrations are separate approval units; no parent work package grants blanket implementation authority.
6. **Early learning.** The selected path produces a complete deterministic readback immediately after its first semantic write and may run one tightly capped, nonqualifying thesis assay after adaptive Search—before broad correction, connector or production investment.

The first deployable form is a modular monolith. Package boundaries, table ownership, and composition-root wiring provide experimentation boundaries without creating a networked microservice system before the semantic thesis is proven.

## 2. Completion boundary

### 2.1 Fully implemented v1

The system is **fully implemented** only when:

- every required PWP primitive, FWP function, CAWP component assembly and IWP integration in the controlled work-package catalog is explicitly accepted—individually or, only for authority-classified mechanical FWPs, in a signed per-item batch—and bound in the dependency lock;
- every runtime component in Sections 6.1–6.14 and the synthetic reference connector exists behind its frozen public port, while Evaluation exposes the frozen harness/CLI contract in Section 6.15; WP9A/WP15 provider adapters remain separately qualified extensions;
- every component's applicable unit, property and contract tests pass, plus persistence tests for every stateful component;
- all required components are reachable through the authoritative composition root;
- the provider-free vertical proof covers ingestion, Evidence, identity, bootstrap, semantic actions, search, validation, binding, atomic write, reconciliation, replay, retrieval, and grounded QA;
- mandatory N5R proves the first committed current fact can be read through canonical ports and represented with its visible Evidence citation before the edit engine and full QA are broadened;
- the long-horizon simulator and the Raw Evidence RAG and rolling-summary baselines run under the exact frozen `BaselineFairnessVector`;
- the repository starts locally with one documented command;
- migration, backup, restore, replay, projection rebuild, and failure runbooks exist; and
- no required behavior exists only as prose, a mock-only path, an inactive selector, or an isolated component test.

This is the **connector-agnostic core completion** boundary. It requires the Connector SDK and fully qualified synthetic reference connector, but it does not pretend that an unspecified external provider has been implemented. `product_v1_source_complete` is a separate status requiring Slack, Jira Cloud, and GitHub to each pass WP15 on the same release. Email, CRM, and Docs are outside the named v1 source bundle until a provider is selected; neither core completion nor the source-bundle status implies them.

### 2.2 Fully implemented is not production-qualified

Keep these statuses distinct:

```text
specified
component_implemented
integrated_provider_free
model_adapter_implemented
early_thesis_assay_passed
early_thesis_assay_failed
early_thesis_assay_not_authorized
model_candidate_composed
real_model_qualified
connector_qualified
product_v1_source_complete
pilot_candidate_composed
pilot_ready
production_qualified
deployed
traffic_active
```

A provider-free pass proves deterministic system composition under contract-perfect semantic decisions. It does not prove live-model quality. A real-model canary does not prove production security, connector health, operating cost, deployment, or traffic activation.

### 2.3 Deliberate v1 non-goals

This plan does not reintroduce architecture explicitly removed from the simplified system:

- Relation, Assertion, or Assessment primitives;
- a predicate, workflow, state, speech-act, or causal ontology;
- normalized semantic valid-time fields;
- a graph database;
- a second compiler LLM;
- a retrieval-planner LLM or model-authored SQL;
- multi-agent semantic debate;
- a normalized whole-company state vector;
- automatic Object splitting;
- fine-grained compartment synthesis beyond the frozen v1 access policy; or
- autonomous evaluation-and-learning changes to production behavior.

These require new evidence, a new decision, a new contract version, and new proof. They are not silently added during implementation.

### 2.4 Controlled learning cadence

The plan does not confuse control with freezing every future decision at once:

1. `IWP-N0` first builds the package-control mechanism and accepts CFR-A only. Before each later integration family, its Contract Frontier Receipt freezes the exact definitions and effects it needs. Only the active frontier and its immediate successor may be definition-locked; optional N7A permits only the catalog's expiring, provider-only CFR-I subreceipt while CFR-D is active.
2. Every PWP, CAWP and IWP and every security-, semantic-, state- or provider-sensitive FWP receives an individual authority decision. Only preclassified pure mechanical FWPs may share one review packet, and their approve/reject receipts remain separate.
3. Every normative assertion has exactly one exhaustive proof owner—PWP, FWP, CAWP or IWP. Higher layers prove composition and reference lower receipts instead of reproducing entire lower suites.
4. Mandatory N5R closes the first product-shaped provider-free loop immediately after N5: committed current Proposition -> canonical public-port read -> visible Evidence citation -> final typed-segment schema, with zero writes. Its probe is integration-only and never becomes a second runtime AnswerService.
5. Optional N7A may test six open development cases after N7 with an explicitly authorized selected model, no mutation capability and a frozen call/cost ceiling. It is directional evidence only, never qualification, and cannot block provider-free N8 work.
6. Sealed semantic cases are materialized only after N8 contracts are accepted; sealed QA cases only after N10 contracts are accepted. WP0 freezes custody rules, schemas and target populations, not premature case contents.

## 3. Non-negotiable invariants

Every work package and experiment must preserve all of the following:

1. A source occurrence is committed as Evidence before semantic interpretation begins.
2. Evidence rows are immutable. Source edits, deletions, and corrections append new revisions.
3. Objects represent identity only. Mutable company state lives in Propositions.
4. Proposition text and kind are immutable after creation.
5. Every Proposition represents one independently useful semantic thought.
6. Every Proposition has at least one immutable basis Evidence link.
7. A source claim explicitly preserves who or what expressed or recorded the claim.
8. A synthesis is Fyralis's best supported current understanding, not a hidden source claim.
9. The model may request context and propose actions; it cannot read repositories, run SQL, allocate canonical IDs, choose a tenant, widen access, or write storage.
10. Search is read-only, access-filtered, bounded, and deterministic for the same canonical snapshot and configuration.
11. Intermediate model turns never write canonical memory. Only one final write batch is eligible for commit.
12. Structural validation never silently performs semantic interpretation.
13. The Binder deterministically converts an already validated plan into rows; it does not repair or reinterpret meaning.
14. One semantic memory commit is atomic and idempotent.
15. A failed or unresolved semantic run leaves the already committed Evidence intact and creates no unsupported Proposition mutation.
16. A retired Proposition does not cause an opposite belief to be invented.
17. Supersession never mutates or deletes the predecessor.
18. Retiring a successor never automatically reactivates a superseded predecessor.
19. Derived search structures are candidate sources only. Retrieval rehydrates canonical records and Evidence before model or user presentation.
20. Access filtering occurs before ranking, counts, summaries, conflict detection, or model exposure.
21. QA is read-only in v1.
22. Every material answer claim cites visible Proposition or Evidence handles.
23. A missing result is not proof of absence without explicit source coverage and watermark information.
24. Replay of a frozen final plan performs zero external model-provider and zero retrieval calls.
25. Prompts, models, source-authority profiles, retrieval policy, pipeline behavior, contracts, and evaluation corpora are versioned and digest-bound.
26. No default test or CI target makes an external network or model-provider call.
27. One component writes each mutable table family. Other components use its public port.
28. Components import only public APIs and shared value types, never another component's internal modules.
29. The composition root is the only place that instantiates concrete cross-component dependencies.
30. A passing isolated lane is not a composed-system proof.
31. A source-head change or selected Evidence-Object binding correction cannot be presented as settled current memory until every directly affected current Proposition shown to that reader has an explicit reconciliation action or unchanged-review receipt.

## 4. Architecture

```mermaid
flowchart TD
    S["Provider event or backfill record"]
    C["Connector transport and pure normalizer"]
    E["Immutable Evidence Ledger"]
    O["Object Registry and Resolver"]
    B["Deterministic Bootstrap"]
    D["Deliberation Coordinator"]
    M["Versioned Semantic Reasoner"]
    R["Bounded Retriever"]
    V["Structural Validator"]
    G["Object Grounder and Binder"]
    P["MutationPlan"]
    L["Atomic Semantic Ledger Writer"]
    X["Canonical Readers and Rebuildable Search Adapters"]
    Q["Grounded Question Answering"]
    J["Run Journal and Working Memory"]
    K["Reconciliation Scheduler"]

    S --> C --> E --> O --> B --> D
    D <--> J
    D --> M
    M -->|"request_context"| R --> D
    M -->|"final write batch"| V --> G --> P --> L
    L --> X
    E --> K --> D
    X --> B
    X --> R
    X --> Q
```

### 4.1 Runtime rule

There is one orchestration path and no compatibility path:

```text
AssimilationCoordinator
  -> public component ports
  -> one frozen pipeline configuration
```

Experiments replace an implementation behind a port through configuration and dependency injection. They do not fork the canonical workflow or create a second ledger.

PostgreSQL outbox/work tables provide durable handoff for v1. No Kafka, separate graph store, cache cluster or service mesh is introduced until measured load proves the modular monolith insufficient.

### 4.2 Write ownership

| Owner | Exclusive mutable state |
|---|---|
| Connector runtime | provider cursors, watermarks, delivery attempts, dead letters |
| Evidence Ledger | Evidence and source-revision lineage |
| Object Registry | Objects, aliases, source references, Object bindings and merges |
| Run Journal | typed assimilation/question sessions, exposed handles, turns, searches, budgets and terminal status |
| Reconciliation scheduler | reconciliation jobs, frozen direct-target pages and page completion |
| Semantic Ledger | Propositions, Object links, provenance, supersession, retirement, reconciliation target accounts, commit receipts and semantic outbox |
| Derived projection implementation | rebuildable candidate-search tables and projection watermarks only |
| Evaluation | disposable worlds, oracle labels, results and receipts only |

Orchestrators and HTTP/worker handlers issue no SQL. They call ports.

### 4.3 Import direction

```text
shared value types
    ^
    |
leaf components and their public ports
    ^
    |
use-case orchestrators
    ^
    |
composition root and delivery surfaces
```

No domain component imports `app`, `api`, `worker`, or a concrete provider adapter. A machine-checked architecture test rejects internal cross-component imports and cycles.

## 5. Repository shape

```text
fyralisv1/
  pyproject.toml
  uv.lock
  Makefile
  docker-compose.yml

  architecture/
    components.yaml
    contracts-manifest.yaml
    work_packages/
      primitives.yaml
      functions.yaml
      components.yaml
      integrations.yaml
      dependency-lock.yaml
    decisions/

  config/
    pipeline/v1.yaml
    retrieval/v1.yaml
    access/v1.yaml
    sources/
    models/

  db/
    migrations/

  docs/
    plans/
      fyralis-v1-full-implementation-plan.md
      fyralis-v1-controlled-work-package-catalog.md
    specs/
      01_ARCHITECTURE.md
      02_DATA_MODEL.md
      03_SEMANTIC_PROTOCOL.md
      04_RETRIEVAL.md
      05_ASSIMILATION.md
      06_RECONCILIATION.md
      07_QUESTION_ANSWERING.md
      08_ACCESS_AND_AUTHORITY.md
      09_CONNECTORS_AND_OPERATIONS.md
      10_EVALUATION.md
    runbooks/

  src/fyralis/
    shared/
    access/
    connectors/
      sdk/
      synthetic/
      slack/
      jira/
      github/
    evidence/
    objects/
    memory/
    runs/
    retrieval/
    model_gateway/
      providers/              # selected live-model adapter extensions only
    semantic_protocol/
    editing/
    assimilation/
    reconciliation/
    answering/
    projections/
    evaluation/
    operations/
    api/
    worker/
    app/
      composition.py

  tests/
    unit/
    contract/
    persistence/
    integration/
    system/
    evaluation/
    architecture/

  evaluation/
    corpora/
      prompt_examples/
      development/
      canary/
      sealed/
    simulator/
    baselines/

  artifacts/
    .gitkeep
```

`connectors/slack`, `connectors/jira`, and `connectors/github` are isolated WP15 extension roots. They are not imported or selected by the connector-agnostic core until their individual manifests and receipts exist.

### 5.1 Component file rule

Each component exposes only what callers need:

```text
component/
  api.py          # immutable request/result DTOs and service Protocols
  errors.py       # stable public error codes, only if callers need them
  service.py      # implementation
  repository.py   # private persistence port
  postgres.py     # concrete repository adapter, when applicable
  _internal...    # never imported by another component
```

Not every component needs every file. There is no generic `utils.py`, shared business-model folder, or global service locator. `shared/` is limited to opaque IDs, tenant/principal context, clocks, digests, serialization helpers, and typed base errors.

## 6. Public component catalog

The signatures below are normative shapes. WP0 freezes exact field names and JSON Schemas before independent implementation begins.

### 6.1 Access policy

**Owns:** authorization decisions and conservative access-label composition.

```python
class AccessPolicy(Protocol):
    def can_read(self, principal: Principal, label: AccessLabel) -> bool: ...
    def combine_basis(self, labels: Sequence[AccessLabel]) -> AccessLabel: ...
    def authorize(self, request: AuthorizationRequest) -> AuthorizationDecision: ...
```

The first implementation enforces tenant isolation, supports an opaque versioned access label, and authorizes named operations/capabilities for user, connector, worker and administrator principals. Protected operations include ingest/process, source-head resolution, Object registration/merge, selected-binding correction, replay/reconcile, connector control, provider/assimilation kill switches, projection rebuild, migration, backup and restore. Fine-grained compartment synthesis is disabled until its policy and noninterference corpus are separately qualified.

### 6.2 Connector SDK and adapters

**Owns:** transport, authentication, provider cursor, backfill, retries, raw-to-normalized mapping.

```python
class SourceNormalizer(Protocol):
    def normalize(self, envelope: RawEnvelope) -> EvidenceCandidate: ...


class ConnectorRunner(Protocol):
    async def poll_or_receive(self, checkpoint: ConnectorCheckpoint) -> DeliveryBatch: ...


class SourceCoverageReader(Protocol):
    async def snapshot(self, request: CoverageSnapshotRequest) -> SourceCoverageSnapshot: ...
```

Every candidate names a configured `source_instance_id`; two Slack workspaces or GitHub installations never share an idempotency namespace. An accepted revision contains self-contained normalized semantic content even when the provider transports patches; a patch connector must reconstruct against a verified predecessor or emit `SOURCE_REVISION_GAP`, never make the semantic layer apply provider patches. Connectors do not resolve semantic Objects, decide source truth, create Propositions, rank context, or call a model.

Delivery is at least once. The runner persists per-item batch progress and advances a provider checkpoint only after every accepted item through that checkpoint has a durable Evidence append receipt. A crash before append, between batch items, or after Evidence append but before checkpoint update therefore causes safe replay through Evidence idempotency, never skipped source data. A coverage snapshot is immutable run input containing visible source instances, provider watermarks, last successful coverage, known gaps and connector health as of one frozen clock.

### 6.3 Evidence Ledger

**Owns:** immutable source occurrences and revision lineage.

```python
class EvidenceLedger(Protocol):
    async def append(self, candidate: EvidenceCandidate) -> EvidenceAppendResult: ...
    async def get(self, request: EvidenceGet) -> EvidenceRecord: ...
    async def revisions(self, request: SourceRevisionQuery) -> EvidenceRevisionSet: ...
    async def source_context(self, request: SourceContextQuery) -> EvidencePage: ...
```

`append` is idempotent. A repeated source revision with a different canonical stable-payload digest is a terminal integrity conflict, not an overwrite. Its receipt states the typed source-head result and the one downstream routing disposition.

### 6.4 Object Registry and Resolver

**Owns:** stable identity, aliases, source references, resolution decisions and explicit merges.

```python
class ObjectRegistry(Protocol):
    async def register(self, command: RegisterObject) -> ObjectRecord: ...
    async def get_many(self, query: ObjectQuery) -> tuple[ObjectRecord, ...]: ...
    async def merge(self, command: MergeObjects) -> ObjectMergeReceipt: ...
    async def correct_binding(self, command: CorrectBinding) -> BindingCorrectionReceipt: ...


class ObjectResolver(Protocol):
    async def resolve(self, request: ResolutionRequest) -> ResolutionResult: ...


class ObjectGrounder(Protocol):
    def ground(self, request: GroundingRequest) -> GroundingResult: ...
```

Exact source references run first, unique exact aliases second, and a pluggable bounded ambiguity resolver third. Ambiguity returns `unresolved`; it never invents an Object. Objects may be explicitly merged but are not automatically split in v1.

### 6.5 Canonical Semantic Memory

**Owns:** immutable Propositions, Object associations, Evidence provenance, supersession, retirement and memory commit receipts.

```python
class CanonicalMemoryReader(Protocol):
    async def get(self, query: PropositionGet) -> PropositionRecord: ...
    async def current(self, query: CurrentMemoryQuery) -> MemoryPage: ...
    async def history(self, query: MemoryHistoryQuery) -> MemoryHistory: ...
    async def affected_by(self, query: EvidenceImpactQuery) -> AffectedMemory: ...
    async def commit_for_run(self, query: ScopedCommitReceiptQuery) -> CommitReceipt | None: ...


class SemanticLedgerWriter(Protocol):
    async def commit(self, plan: MutationPlan) -> CommitReceipt: ...
```

The writer is the only canonical semantic mutation boundary.

### 6.6 Run Journal and Working Memory

**Owns:** durable typed assimilation and read-only question state machines, run-local handles, model-visible snapshots, budgets, searches, final plan/answer and terminal status.

```python
class RunJournal(Protocol):
    async def begin_or_load(self, command: BeginRun) -> RunSnapshot: ...
    async def append_transition(self, transition: RunTransition) -> RunSnapshot: ...
    async def expose(self, command: ExposeHandles) -> ExposureMap: ...
    async def mark_terminal(self, command: MarkRunTerminal) -> RunSnapshot: ...
```

`BeginRun` is a discriminated assimilation-or-question command. The journal stores model inputs permitted by retention policy, normalized outputs, tool calls, results, versions and errors. A QuestionRun can receive only read/search/model capabilities and never a Semantic Ledger capability. The journal never stores private chain-of-thought.

### 6.7 Bootstrap and Retrieval

**Owns:** deterministic context selection, bounded search execution, candidate fusion, canonical rehydration and result formatting.

```python
class ContextBootstrap(Protocol):
    async def build(self, request: BootstrapRequest) -> ContextBundle: ...


class Retriever(Protocol):
    async def search_batch(self, request: SearchBatchRequest) -> SearchBatchResult: ...
```

Retrieval returns semantic records, not database rows. Alternate lexical, vector, graph, or ranking implementations may replace internal strategies, but must pass the same contract and noninterference suites.

### 6.8 Derived Projections

**Owns:** rebuildable candidate-search documents, projection watermarks and outbox consumption. It owns no canonical truth.

```python
class ProjectionService(Protocol):
    async def catch_up(self, request: ProjectionCatchUp) -> ProjectionReceipt: ...
    async def rebuild(self, request: ProjectionRebuild) -> ProjectionReceipt: ...
    async def status(self, request: ProjectionStatusRequest) -> ProjectionStatus: ...
    async def pin_for_query(self, request: ProjectionPinRequest) -> ProjectionQueryLease: ...
```

The selected baseline may use transactionally maintained PostgreSQL full-text indexes directly. Any separate projection or vector backend consumes canonical outbox events, reports its watermark and returns candidate handles only; Retrieval rehydrates them canonically. A derived backend must pin an immutable query generation for the bounded run; otherwise the coordinator selects canonical search before Bootstrap.

### 6.9 Model Gateway

**Owns:** provider transport only: request serialization, response bytes, timeouts, cancellation, retry accounting, token/cost metadata and provider identity.

```python
class ModelGateway(Protocol):
    async def complete(self, request: ModelRequest) -> ModelResult: ...
```

The gateway knows nothing about canonical storage or semantic action validity. Default tests use an in-process scripted gateway.

### 6.10 Semantic Protocol

**Owns:** prompt construction, strict response decoding, semantic action schemas, prompt examples and versioned behavior contract.

```python
class SemanticReasoner(Protocol):
    async def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse: ...
```

Each response is exactly one of `request_context`, `finalize`, or `unresolved`. Only `finalize` may contain the one final write batch.

### 6.11 Memory Editor

**Owns:** structural validation, interpretation of the pure Object-grounding result, stale-snapshot checking, ID binding and row-plan construction.

```python
class MemoryEditor(Protocol):
    async def validate(self, request: EditValidationRequest) -> ValidatedEditPlan: ...
    async def bind(self, request: BindRequest) -> MutationPlan: ...
```

The Editor may reject structurally invalid work. It cannot decide whether Legal is actually approved or repair meaning behind the model's back.

### 6.12 Assimilation Coordinator

**Owns:** sequencing only.

```python
class AssimilationService(Protocol):
    async def assimilate(self, command: AssimilateEvidence) -> AssimilationOutcome: ...
```

It commits no rows directly and contains no provider-, source-, or database-specific logic.

### 6.13 Reconciliation

**Owns:** source-revision/binding-correction impact selection, same-snapshot pending coverage and construction of the reconciliation bootstrap. It invokes the same Assimilation Service in `reconcile` mode.

```python
class ReconciliationService(Protocol):
    async def reconcile(self, command: ReconcileTransition) -> ReconciliationOutcome: ...


class ReconciliationCoverageReader(Protocol):
    async def coverage(self, query: ReconciliationCoverageQuery) -> ReconciliationCoverage: ...
```

`ReconcileTransition` is a discriminated `source_revision | binding_correction` command. `coverage` reconstructs affected transitions directly from frozen source-head/binding decisions and Semantic-Ledger account/completion receipts; it never waits for an outbox consumer or job-row creation. Retrieval and QA must combine `CURRENT` memory with this same-snapshot coverage before emitting `SETTLED_CURRENT`. There is no second semantic architecture for either kind of correction.

### 6.14 Grounded Answering

**Owns:** question resolution, retrieval loop, answer protocol, citations and qualified absence language.

```python
class AnswerService(Protocol):
    async def answer(self, request: QuestionRequest) -> GroundedAnswer: ...
```

It has no canonical write port.

### 6.15 Evaluation

**Owns:** simulator worlds, hidden oracle state, frozen cases, baselines, metrics, fault injection and evidence-bound receipts.

```python
class EvaluationHarness(Protocol):
    async def run(self, request: EvaluationRunRequest) -> EvaluationReceipt: ...
    async def compare(self, request: BaselineComparisonRequest) -> ComparisonReceipt: ...
```

The runtime cannot import evaluator labels, expected actions, hidden world state, or baseline answers.

## 7. Normative semantic decisions

These choices close the largest ambiguities in the current architecture. Changing one requires a decision record, contract revision, affected-corpus revision, and requalification of every dependent slice.

### 7.1 Model interaction and commit shape

- Investigation is incremental and read-only.
- A model turn may request one bounded batch of natural-language searches.
- One search round contains one or two questions. A run permits at most two rounds and four questions total.
- No model turn emits durable actions before the final turn.
- The final turn emits one batch containing one or more `remember`, `replace`, `support`, and `retire` actions when its disposition is `write`.
- `no_change` and `unresolved` are terminal dispositions and cannot accompany writes.
- The entire validated final batch commits atomically or not at all.
- Default budget: at most three semantic turns, two search rounds, four search questions total, sixteen write actions, one structural correction if a turn remains, and no search on the final available turn.
- Search-question digests must be novel within the run; a duplicate or no-progress round terminates `unresolved` instead of looping.
- Every provider turn is a stateless, fully reconstructed request; Fyralis never relies on provider-side conversation state. It renders the frozen 8,000-token Bootstrap, one current 4,000-token merged Search portfolio, and bounded prior question/result IDs rather than accumulating earlier full messages or private reasoning. Thus the per-turn budget remains real on round two.

### 7.2 Exact action contracts

```text
remember(meaning, evidence_refs, kind)
```

Use only when no visible current Proposition adequately represents the independent thought. It creates one Proposition and its basis Evidence and Object links.

```text
support(proposition_ref, evidence_refs)
```

Use only when the new Evidence strengthens the exact current Proposition as worded, including its attribution, modality, and time. It adds provenance and creates no Proposition.

```text
replace(proposition_ref, new_meaning, evidence_refs, kind)
```

Use only when the new Proposition should permanently displace the current target as the preferred representation of substantially the same semantic question. It creates a new Proposition and one `supersedes` edge. A compatible refinement is remembered separately; it does not replace the broader statement.

The replacement kind must equal the target kind in v1. A source claim becoming sufficient for a Fyralis synthesis creates a separate synthesis and preserves the attributed source claim; it never crosses kind through replacement.

```text
retire(proposition_ref, evidence_refs, reason_code)
```

Use when the current target should cease participating as current memory and no replacement is justified. Retirement means unknown, not the opposite.

```text
no_change
```

Use when the Evidence creates no durable independent semantic change. It records the completed run only.

In reconciliation mode, `no_change` also carries the required `reviewed_targets`. Trusted code commits only their minimal reconciliation target-account receipts; these are lifecycle-control records, not model write actions or new memory claims.

```text
search(questions)
```

Use only for material information needs that could change the final action batch. Each question is natural language; trusted Retrieval chooses execution strategy. Results remain associated with their question IDs and are also returned as one deterministically deduplicated portfolio.

Action payload limits are part of the frozen schema:

```text
meaning: 1..600 Unicode characters
basis/cause Evidence handles: 1..8 per action
write actions: 1..16 per write plan
one stable action ID and ordinal per action
```

An action cannot reference a new Proposition created by another action in the same plan. Duplicate or contradictory actions against one target reject the entire batch. New effects are compared only after Object grounding and access derivation; two actions with the same `(kind, normalized meaning, canonical Object set, access label)` are an exact batch duplicate, while identical display text grounded to different Objects is legal.

The model-facing discriminated variants are:

```text
RememberAction
  action_id
  meaning
  kind
  basis_evidence_handles
  distinction_note?          # only after a near-duplicate challenge

ReplaceAction
  action_id
  target_proposition_handle
  meaning
  kind
  basis_evidence_handles
  distinction_note?

SupportAction
  action_id
  target_proposition_handle
  evidence_handles

RetireAction
  action_id
  target_proposition_handle
  cause_evidence_handles
  reason_code                # support_withdrawn | source_retracted | identity_corrected | other
```

The final envelope also records `mode`, `disposition`, actions, and a bounded decision summary. In reconciliation mode it contains a `reviewed_targets` entry for every mandatory direct target on that page not changed by an action, naming at least one effective, visible basis Evidence item and an `unchanged` reason. Narrative reasoning remains Run Journal metadata. The writer persists only the minimal target-account receipt needed to clear `reconciliation_pending`; it is canonical control metadata, not a Proposition or belief.

The model does not output tenant IDs, canonical IDs, Object arrays, access labels, SQL, index choices or canonical row effects. Those are issued or derived by trusted code.

Atomicity is a semantic responsibility measured by the gold corpus: split content when its truth, correction, provenance, lifecycle or downstream use can vary independently. Keep essential attribution, modality, uncertainty and conditionality in the same thought. A causal statement does not automatically authorize its component facts. The deterministic Validator may flag a configured suspicious conjunction for one repair turn, but it never silently splits or rewrites the meaning.

### 7.3 Source claim and synthesis

`source_claim` means the Proposition's truth is specifically that an actor or source said, believed, predicted, requested, or recorded something. Its language must preserve that attribution.

`synthesis` means Fyralis endorses the Proposition as its best current Evidence-supported understanding. A manually versioned `SourceAuthorityProfile` tells the model what each connector is authoritative about. Authority metadata informs semantic judgment and retrieval coverage; deterministic code does not turn a numeric rank into truth.

```text
SourceAuthorityProfile
  profile_id
  profile_revision
  source_type
  authority_domain_ids       # stable configured IDs, not free text
  scope_description
  authority_role            # system_of_record | operational_record | direct_actor | human_report | derived
  can_establish_synthesis
  freshness_policy
  coverage_description
  known_limitations
```

Authority is domain-scoped, descriptive and time/freshness-aware. Jira may establish Jira workflow state without establishing Legal approval. Conflicting authoritative sources remain visible and cause qualification or abstention, never a hidden deterministic winner.

For a new Proposition:

- source-claim basis links use `expresses`;
- synthesis basis links use `supports`;
- every basis Evidence item is visible to the run; and
- the Proposition's access label is the conservative combination of its basis Evidence labels.

Later corroborating Evidence added with `support` does not widen the Proposition's access label.

For `support`, the target Proposition's kind determines the new provenance role: a source claim requires Evidence that directly expresses the same attributed claim; a synthesis receives a `supports` link.

### 7.4 Proposition identity, currentness and history

Proposition text is normalized with Unicode NFC, trimmed ends, and collapsed internal whitespace. Case and punctuation remain meaningful. Exact normalized matches are deterministic duplicate candidates, not global timeless identity.

`CURRENT(P)` is true exactly when:

```text
P has no retirement record
AND
no Proposition has ever superseded P
```

The successor's later retirement does not restore its predecessor. To reinstate old meaning, Fyralis creates a new Proposition with new Evidence and history.

`SETTLED_CURRENT(P, S)` is the user-facing current-state predicate at snapshot `S`:

```text
CURRENT(P, S)
AND P has at least one effective, access-compatible basis at S
AND no reconciliation transition affecting P or its current successor chain
    lacks a reconciliation action/review receipt at S
```

`CURRENT` remains the immutable lifecycle fact; `SETTLED_CURRENT` prevents a newly obsolete basis or partially processed reconciliation job from being presented as settled truth. Product current reads require a same-snapshot `ReconciliationCoverage` receipt and default to settled records; a missing or mismatched receipt fails closed rather than falling back to bare lifecycle currentness. An administrative/history query may request pending records, which are labeled `reconciliation_pending` and include visible old/new Evidence/binding decisions and job/page status rather than an unqualified current claim.

Recorded-as-of currentness uses the same rule restricted to tenant-monotonic commit sequences, not wall-clock ties: the Proposition existed by semantic sequence `S`, no retirement existed by `S`, and no successor existed by `S`. A timestamp query resolves the greatest Evidence, Object, binding and semantic versions committed at or before `T` and reconstructs source heads, identities, provenance and lifecycle through those cutoffs. Every effect is bound to its owning sequence. Authorization is always evaluated under the request's current AccessPolicy; the answer explicitly distinguishes historical recorded state from present-day connector coverage.

Additional invariants:

- only a current Proposition may be supported, replaced, or retired;
- a `reconciliation_pending` target may be supported, replaced or retired only by the scoped page that owns its transition account; other runs may read it as qualified context but cannot mutate it;
- a Proposition may be superseded at most once;
- supersession graphs are acyclic;
- commit-time snapshot checks prevent two concurrent replacements of one head;
- semantics-changing assimilation attempts are admitted one at a time per tenant through a fair durable lease, while different tenants and read-only QA may overlap; the final PostgreSQL advisory lock remains a short commit-time defense; and
- QA and retrieval remain concurrent and read-only.

The only Proposition-to-Proposition relation in v1 is `supersedes`. Compatible refinement remains two current Propositions. This avoids adding an `evolves_from` operation that the six-action interface does not define.

### 7.5 Evidence basis and correction closure

Every new Proposition links a **minimal sufficient basis** of one to eight visible Evidence items. It must not hide a load-bearing truth dependency solely in Proposition-to-Proposition inference edges. Later nonessential corroboration is attached with `support`. If more than eight Evidence items are genuinely required to justify one atomic Proposition, the run ends `unresolved_basis_over_budget`; neither the model nor the Binder silently drops dependencies.

At a frozen Evidence watermark, the `effective_basis` view treats a provenance Evidence item as effective when it is either (a) an independent source occurrence that has not been retracted, or (b) the current unwithdrawn head of an edit-capable source item. Superseded source revisions and current `delete`, `tombstone`, or `retraction` heads are not effective support for the withdrawn content. An item is eligible as continuing load-bearing support only when the Proposition's immutable access label remains at least as restrictive as that Evidence; later restricted support cannot silently become the sole basis of a broader Proposition. This is a derived, watermark-filtered view; it never mutates Evidence or erases historical provenance.

For a source revision, deterministic impact selection retrieves:

1. the old and new Evidence revisions;
2. every Proposition directly linked to the old revision;
3. each affected Proposition's supersession chain and retirement state for context;
4. all other basis and corroborating Evidence for those Propositions; and
5. current Propositions sharing the affected Objects and authority domain within the frozen budget as contextual neighbors.

For a selected Evidence-Object binding correction, deterministic impact selection instead retrieves the Evidence, the old and new binding decisions, every Proposition directly linked to that Evidence, their current successor chains and other basis Evidence, and current Propositions sharing either the old or new canonical Object as contextual neighbors. Directly linked Propositions, after resolving current successors, are the mandatory direct targets; contextual neighbors are never mandatory merely because they share an Object.

A `ReconciliationJob` records `source_revision` or `binding_correction`, freezes and orders the mandatory direct-target IDs, and records the exact trigger transition. A source-revision job always runs exactly one new-head admission page—even when the direct set is empty—so exclusive `reconcile` routing cannot lose ordinary assimilation of new content. A binding-correction job likewise runs exactly one rebound-Evidence admission page so the Evidence is considered under the corrected selected identity. Admission uses the normal action contract. Any frozen target it changes is accounted by its action receipt.

After the admission page, the job greedily packs every still-unaccounted direct target into deterministic review pages of at most eight targets under the same tokenizer and 12,000-token/sixteen-action limits. Review-page capabilities permit targeted `support`/`replace`/`retire` only for that page's direct handles and `remember` only when required as a separate atomic consequence of that page Evidence; they cannot opportunistically mutate contextual neighbors. If one target plus required provenance cannot fit alone, that page ends `unresolved_reconciliation_target_too_large` for operator review. Each page is its own atomic assimilation attempt; the job is incomplete until the admission page and every direct target page succeeds, and a failed page is retryable without repeating completed pages.

The model decides whether each direct target is replaced, retired, newly supported, or unchanged. The reconciliation transition itself makes every unaccounted direct target `reconciliation_pending`, including the interval before its job row is created. The scheduler freezes targets only after acquiring the tenant semantic work lease, so every earlier semantic commit is included.

For source revisions, the scheduler coalesces rapid edits from the source item's last fully reconciled head through the latest current head, includes intermediate revision context and the union of unfinished direct targets, and admits only the newest head. If the head changes again before a page commits, the expected-head check returns `STALE_RECONCILIATION_HEAD`; the old job becomes `superseded_pending`, and a new coalesced job carries its remaining targets. Binding corrections use the same rule over the slot's selected-decision chain: only the latest selected decision is admitted, an expected-decision mismatch returns `STALE_BINDING_DECISION`, and the new job carries unfinished targets. Completed semantic effects remain history/current candidates, but only the latest coalesced transition can clear pending status.

Before a page completes, every unchanged current target must cite at least one effective, access-compatible visible basis; its durable review receipt clears pending status for that coalesced transition. If a new source revision preserves the meaning, the page attaches that new head with `support` only when access compatibility remains safe; otherwise it replaces the Proposition under the newly derived conservative label or retires it. It may not leave the current Proposition relying only on the obsolete revision. If no effective independent basis remains, an explicit replace or retire action is required, or the page and job remain unresolved.

For a binding correction, `unchanged` is legal only when deterministic grounding of the stored meaning under the newly selected binding produces the same canonical Object set already linked to the Proposition. Otherwise the page must replace or retire the Proposition; it cannot mutate Object links in place or treat `support` as an identity repair. The traversal never automatically retires a Proposition merely because Evidence or a binding changed.

### 7.6 Object lifecycle and grounding

- Objects are seeded or registered from explicit source-native identities whenever possible.
- A source-native reference is unique within tenant and source instance.
- An alias may map to more than one Object; ambiguity is explicit.
- Automatic Object creation is allowed only under a versioned connector/admin policy and never from an unconstrained semantic action.
- The contextual ambiguity resolver is disabled by default; when disabled, non-exact identity remains unresolved. Any model-backed resolver requires its own sealed identity/abstention qualification before selection.
- Merge is explicit and append-only; existing links resolve through the merge root and are not bulk rewritten.
- Automatic split is out of scope.
- Generated Proposition text is grounded after the final model plan using the session's resolved Objects and exact aliases.
- The prompt instructs the model to use the canonical display names issued in the session.
- A unique exact match creates an Object link. An exact alias ambiguous among issued Objects rejects the plan with `AMBIGUOUS_OBJECT_MENTION`.
- Replace actions add the target's Object set to the grounding candidate dictionary but link only Objects uniquely and explicitly matched in the new meaning. They never inherit every target link wholesale; for example, replacing “Maya owns Atlas” with “Ravi owns Atlas” must not retain Maya.
- Zero Object links are legal because not every durable Proposition names a registered entity.
- Unknown names remain unbound and are recorded as unresolved run metadata; they never create an Object or guessed link.
- A binding slot is the stable tuple `(tenant, Evidence, role, mention_locator_or_source_reference)`. It has exactly one selected decision at any snapshot: the latest decision in its single append-only successor chain at or below that snapshot's binding watermark.
- The first resolution is create-once. Its stable command ID is derived from the slot; identical payload replay returns the same receipt, while a different `resolved | unresolved | ambiguous` outcome or Object for that slot returns `BINDING_DECISION_CONFLICT`. A resolver-version change never creates another selected binding or rewrites history automatically; it is evaluated in shadow until an authorized correction is issued.
- Only an operation-authorized `correct_binding` command naming the expected selected decision may append one successor. One predecessor can have at most one successor, so concurrent corrections yield one receipt and one `STALE_BINDING_DECISION` loser rather than two active Objects.
- A correction advances the binding watermark and atomically emits one binding-reconciliation outbox event. A selected `resolved` decision points to one Object; `unresolved` and `ambiguous` point to none. Object merges resolve the pointed Object through the merge root without rewriting binding history.
- Affected current Propositions become `reconciliation_pending` until the paged Reconciliation path accounts for their identity/Object links. No API may expose a mutable current-binding pointer without reconstructing the selected decision through the caller's frozen cutoff.

### 7.7 Time

v1 stores:

- Evidence `occurred_at`, `observed_at`, and `recorded_at`;
- Proposition `created_at`;
- source-revision and supersession ordering; and
- semantically important time in natural-language Proposition text.

It does not normalize semantic valid time. Historical QA therefore answers **what Fyralis knew or believed as recorded at a time**, not arbitrary real-world valid-time logic. Late-arriving historical Evidence must be described with qualified language and evaluated as a known limitation.

The semantic protocol must preserve historical, future, conditional and uncertain temporal scope; resolve relative dates against `occurred_at` and source timezone only when unambiguous; never use historical Evidence to support an unqualified current-state Proposition; never let a late historical arrival rewind a newer state merely because it was recorded later; and keep predictions as predictions after their target date unless outcome Evidence arrives.

### 7.8 Access

Every operation carries `TenantId`, `Principal`, and `AccessPolicyVersion`.

- Evidence is labeled before semantic processing.
- Object and canonical memory queries are tenant-scoped.
- Retrieval filters unauthorized candidates before ranking or aggregation.
- Model-visible handles are run-local and reveal no hidden candidate existence.
- A synthesis access label is derived conservatively from its creation basis.
- Answers may cite only records visible under the same principal and policy version.
- Every mutating or administrative entry point requires an operation-specific authorization decision and a run-scoped, digest-bound capability manifest. The grant is either a server-side opaque unguessable reference or cryptographically authenticated; client-authored claims are never trusted. Handlers cannot mint capabilities; the Access component issues them, the Run Journal persists them, and the Editor/writer verifies them.

The first qualified implementation supports tenant-level access. Any compartment-aware implementation is a separately versioned access component and must pass hidden-record noninterference tests across retrieval, prompts, traces, caches, projections and answers.

### 7.9 Duplicate handling

Before the model sees memory, Bootstrap includes exact and likely same-Object settled-current candidates plus a separately labeled lane of relevant visible `reconciliation_pending` records. After Object grounding and access derivation, the Editor rejects an exact current duplicate over `(kind, normalized meaning, canonical Object set, access label)` and returns a stable `EXACT_CURRENT_DUPLICATE` diagnostic eligible for one correction turn if budget remains. Text alone is insufficient because two distinct Objects may share a display name.

Near-semantic equivalence remains a model decision measured by the corpus. Similarity can retrieve candidates but never authorize reuse or replacement.

### 7.10 Idempotency, concurrency and replay

Minimum keys:

```text
Evidence: tenant + source instance + external ID + source revision
Source-head resolution: tenant + source item + stable command ID + payload digest
Assimilation run: tenant + trigger Evidence + mode + run-scope ID + aggregate pipeline digest
Assimilation attempt: logical run + attempt ordinal
Semantic action: attempt + final action ordinal
Memory commit: logical run, with one winning attempt
Connector delivery: connector + provider delivery ID
Object mutation: tenant + stable command ID, with canonical payload digest
Binding mutation: tenant + binding slot + stable command ID + payload digest; the initial command ID is derived from the slot
Reconciliation job: tenant + trigger kind/subject + last-reconciled/current decision + intervening-decision digest + reconciliation-policy digest
Reconciliation page: job + page kind + page ordinal + frozen target-set digest
Question run: tenant + client request ID + aggregate pipeline digest
```

Source-ref-backed Object registration returns the existing Object only when the immutable payload digest agrees; changed payload is a conflict. Alias and merge commands are idempotent, and one loser Object can have only one merge successor.

One tenant-scoped advisory lock serializes semantic memory commits in v1. Every attempt freezes Evidence, identity-affecting Object-registry, Evidence-Object-binding and semantic-memory watermarks plus one access-filtered `RetrievalEnvironmentSnapshot` containing source coverage, selected projection status and an evaluation clock; Bootstrap and Search read only through them. Validation records all four canonical watermarks, every selected binding decision actually used, plus access-policy and environment-snapshot digests. Commit requires equality for the semantic watermark, the identity-affecting Object watermark and the access-policy version, and requires every referenced binding decision still to be selected; a relevant correction returns `STALE_BINDING_DECISION`. Immutable Evidence and unrelated binding history require only cutoff checks. A run may additionally see bindings created by that exact run/attempt during its Object-resolution stage. Later Evidence, unrelated bindings, connector health or projection health therefore neither bleeds into the run nor makes it stale.

The tenant worker uses a fair durable queue/lease and admits at most one semantics-changing assimilation attempt per tenant into model execution, so hot tenants do not create unbounded overlapping stale attempts. The lease is not a database transaction or advisory lock and has expiry/fencing recovery. A logical run may rebase after semantic/Object staleness at most twice; a third conflict ends `deferred_contention_retryable` without another model call. An access-policy or aggregate pipeline-digest change ends the old logical run as `stale_policy_or_configuration` and creates an explicitly linked new logical run rather than mixing versions inside one run.

`pipeline_version` is the aggregate digest of every behavior-affecting selected model, prompt, semantic protocol, retriever, resolver, source-authority, access-policy, tokenizer, budget and pipeline configuration version. Every run also stores the constituent versions, frozen evaluation clock, retrieval-environment digest and context/search/final-plan digests. Replaying a frozen final plan checks the existing memory commit receipt and performs no model or search call. Re-evaluating old Evidence with a new prompt occurs only in a separate shadow or benchmark world; it never silently rewrites history.

For normal assimilation, `run_scope_id` is the source event scope. For reconciliation it is the immutable job/page ID, so admission and every direct-review page have distinct logical runs and commit receipts. The durable tenant queue preserves Evidence-outbox order within one source item and binding-outbox order within one slot while fairly interleaving subjects; reconciliation coalesces queued transitions after obtaining the tenant semantic lease and checks the expected latest source head or selected binding again at page commit.

## 8. Canonical storage contract

WP0 freezes exact SQL, but the following ownership and constraints are mandatory.

### 8.0 Tenant version clocks

```text
tenant_evidence_versions
tenant_object_versions
tenant_binding_versions
tenant_semantic_versions
```

Evidence append/head-resolution, identity-affecting Object registration/alias/source-reference/merge, Evidence-Object binding creation/correction and semantic commit each advance their own tenant-monotonic version in the owning transaction. Exact replays/no-ops do not. Every new Evidence/head decision, identity-affecting Object-registry mutation, binding decision and semantic effect row records the resulting version. Bindings advance only `tenant_binding_versions`, not the identity-affecting Object watermark; otherwise unrelated ingestion would continually stale active runs. Long model calls hold no database snapshot; all canonical readers filter at or below the run's frozen watermarks.

### 8.1 Evidence

```text
source_items
source_item_heads
source_head_decisions
evidence
  id
  tenant_id
  evidence_version
  source_type
  source_instance_id
  source_external_id
  source_revision
  source_revision_order
  predecessor_source_revision
  event_kind                 # upsert | delete | correction | tombstone | retraction
  author_source_ref
  content
  content_text
  content_hash
  evidence_payload_digest
  occurred_at
  observed_at
  recorded_at
  source_timezone
  locator
  source_topology
  source_field_path?          # connector-declared structured scalar facet
  source_scalar_value?
  access_label
evidence_outbox
```

Required constraints include tenant-aware keys, immutable-row triggers or repository enforcement, unique `(tenant, source instance, external ID, revision)`, payload-digest conflict detection, and revision-lineage consistency. `evidence_payload_digest` covers canonical stable source payload fields: content, author/source reference, event kind, source-supplied occurrence time, source timezone, locator, topology, optional structured scalar facet and access label. Delivery-local `observed_at` and database-assigned `recorded_at` are excluded; later delivery observations live in connector attempt state rather than changing Evidence identity. `content_hash` remains a search/debug aid. The predecessor is stored as the provider-supplied revision key rather than a mandatory Evidence foreign key so out-of-order history never requires mutating an immutable row.

`source_item_heads` is a mutable Evidence-Ledger index, not Evidence. Each connector declares either `ordered_full_snapshot`, `ordered_patch`, or `independent_occurrence` revision capability and provides a total order or opaque provider head token when it claims edit semantics. A strictly newer valid revision advances the head atomically; an older revision stays historical. Equal order with different revision identity, incomparable order, or a concurrent head race returns `SOURCE_REVISION_CONFLICT`. A missing/noncurrent predecessor returns `SOURCE_REVISION_GAP` for patch sources; a full-snapshot source may advance across the gap only under its frozen policy while marking degraded coverage. Conflict/gap Evidence remains durable, but the head does not move and reconciliation is not scheduled until policy or operator resolution. An authorized resolution is an append-only, idempotent `source_head_decisions` command naming the selected revision, reason, policy and Evidence version; it may move the index and emits exactly one routed outbox event. Source-head snapshot reconstruction applies Evidence plus these decisions at or below the frozen watermark. A connector unable to meet one of these contracts emits independent source occurrences rather than fabricating edit semantics.

The Evidence outbox routes exactly one downstream disposition: initial/current independent occurrence -> `assimilate`; a valid head-advancing revision -> `reconcile` (which also assimilates the new content); exact duplicate -> no event; historical non-head revision -> the connector policy's single frozen `ignore_current_memory` or `assimilate_historical` disposition. An outbox event carries old/new head IDs, event kind, Evidence watermark and routing disposition, so consumers cannot enqueue both normal and reconciliation runs for one arrival.

### 8.2 Objects

```text
objects
object_aliases
object_source_refs
evidence_object_bindings
object_merges
object_mutation_receipts
binding_mutation_receipts
binding_outbox
```

Identity-affecting Object-registry rows record their `object_version`. `evidence_object_bindings` is an append-only decision table with `decision_id`, the stable `(tenant, Evidence, role, mention_locator_or_source_reference)` slot, `resolved | unresolved | ambiguous` outcome, nullable resolved Object, `binding_version`, referenced Evidence/Object versions, resolver version, optional `supersedes_decision_id`, command/payload digests and `created_by_run/attempt`. A partial unique constraint permits one initial decision per slot; a unique predecessor constraint permits at most one successor. The selected decision as of cutoff `B` is the row at or below `B` with no successor at or below `B`; there is no mutable selected pointer.

`binding_mutation_receipts` is unique by tenant and stable command ID and records the payload digest, decision/result handles, binding version and commit time. An initial resolution, or an authorized expected-current correction, writes its decision, receipt, binding-version advance and—only for a correction—one `binding_outbox` event atomically. That event names the slot, Evidence, old/new decision and Object handles, binding watermark and correction command. Identical replay returns the receipt; a changed payload conflicts. Aliases are normalized but not globally unique. Source references are unique by tenant, source instance and external identity. Merges are append-only and cycle-free. `object_mutation_receipts` is unique by tenant and stable command ID and stores canonical payload digest, result handles, Object version and commit time for acknowledgement recovery.

### 8.3 Semantic memory

```text
propositions
  id
  tenant_id
  meaning
  normalized_meaning_hash
  kind                       # source_claim | synthesis
  access_label
  created_by_run
  created_by_attempt
  created_by_action
  semantic_version
  created_at

proposition_objects
proposition_evidence         # expresses | supports, plus basis flag
proposition_links            # supersedes only
proposition_retirements
proposition_retirement_evidence
reconciliation_target_accounts
reconciliation_transition_completions
memory_commits
memory_commit_actions
memory_outbox
```

Every append-only semantic effect records its `memory_commit_id` and `semantic_version`, directly or through a mandatory `memory_commit_actions` parent. `semantic_version` is the tenant-monotonic semantic commit sequence used for recorded-as-of reconstruction; wall-clock timestamps are audit metadata only. A reconciliation transition key contains tenant, `source_revision | binding_correction`, source-item or binding-slot subject, old/new decision IDs and their canonical watermarks. `reconciliation_target_accounts` is unique by transition key/direct target and records `action|unchanged`, the action/commit or effective-basis handles, page/run, and semantic version. The final page also appends one `reconciliation_transition_completions` row with that exact key after validating admission and every account. A reconciliation page may therefore commit account/control receipts even when it changes no Proposition; ordinary `no_change` still creates no memory commit. Required constraints include tenant-aware foreign keys, immutable Proposition rows, nonempty meaning, one superseder per target, cycle rejection in the writer, nonempty basis Evidence, idempotent attempt/action ordinals, and one winning commit receipt per logical run. `memory_commit_actions` stores the payload hash and action-to-created-record mapping.

### 8.4 Runs

```text
assimilation_runs
assimilation_attempts
run_exposures
run_turns
run_searches
run_transitions
model_call_attempts
question_runs
question_attempts
question_turns
question_searches
tenant_work_leases
reconciliation_jobs
reconciliation_pages
source_reconciliation_checkpoints
binding_reconciliation_checkpoints
```

Run payloads store content only under the frozen retention/redaction policy. The journal uses optimistic transition versions. `model_call_attempts` records logical call ID, request digest, provider idempotency support/key, reservation/send/response state and every observed physical attempt. A stale journal marked pre-commit is repaired from `memory_commits` after a crash. Reconciliation owns its job/page/checkpoint rows; a job stores trigger kind/key and old/new head or binding-decision IDs, and a page stores `admission|direct_review`, frozen ordered direct-target IDs, watermarks, expected latest trigger decision, attempt/run link and terminal receipt. Before the first completed source reconciliation, an edit-capable item has no checkpoint and the job coalesces from its earliest retained revision. `source_reconciliation_checkpoints` and `binding_reconciliation_checkpoints` are rebuildable scheduler indexes derived from append-only `reconciliation_transition_completions`, never current-reader truth sources. A job cannot become complete while admission or any required target lacks its Semantic-Ledger-owned account receipt or any page is pending, failed or unresolved.

All snapshot reads are version-filtered: Evidence and source-head reconstruction use `evidence_version <= run.evidence_watermark`; aliases, source refs and merges use `object_version <= run.object_watermark`; Evidence-Object binding selection considers only decisions whose referenced versions fit those cutoffs and whose `(binding_version <= run.binding_watermark OR created_by_run/attempt = this exact attempt)`, then selects the sole unsuperseded decision per slot within that eligible set; Propositions, support links, supersession, retirement, reconciliation accounts and transition completions use `semantic_version <= run.semantic_watermark`. No current mutable pointer may bypass those predicates.

### 8.5 Derived search support

The baseline uses PostgreSQL indexes over canonical text and join tables:

- B-tree source, time, revision, Object and history indexes;
- GIN full-text indexes over Evidence and Proposition text; and
- deterministic Object-intersection and source-local queries.

Vector search is behind a `CandidateSearchBackend` port and disabled initially. It may be added only after a frozen retrieval ablation demonstrates material recall gain without access, provenance, cost, or latency regression. `RetrievalEnvironmentSnapshot` selects either canonical search or one pinned derived generation and records generation ID, canonical projection watermarks, backend-config digest, health and lease. There is no mid-run build switch or silent fallback; an unavailable pinned generation returns a typed retrieval failure, and a new attempt may explicitly freeze canonical mode. Deleting any derived index must not delete canonical memory.

## 9. Deterministic retrieval specification

Retrieval is a component with replaceable internal strategies and one stable output contract. It has two entry points: automatic Bootstrap and model-requested Search. Determinism is defined over canonical watermarks, access-policy version, retrieval configuration and the immutable `RetrievalEnvironmentSnapshot` digest; runtime wall-clock or live connector/projection health reads are forbidden after Bootstrap begins.

### 9.1 Bootstrap algorithm

For a new Evidence item, Bootstrap executes in this order against one frozen attempt snapshot:

1. Load the trigger Evidence, its applicable source-authority profile revision, and the attempt's already frozen access-filtered retrieval-environment snapshot.
2. Load the previous source revision, if any, and all Propositions directly linked to it.
3. Load source-local context using adapter topology:
   - thread root plus up to eight preceding thread messages;
   - current issue plus up to ten preceding issue events;
   - current email/document chain under the equivalent adapter contract.
4. Resolve source actor and explicit mentions through the Object Resolver.
5. For each uniquely resolved Object, load up to eight current Propositions.
6. For Object pairs, load up to eight current intersecting Propositions per pair, capped at six pairs selected by explicit mention proximity.
7. Run canonical full-text candidate search over current Propositions and recent Evidence, up to twelve results each.
8. For every selected Proposition, include up to three historical predecessors and creation-basis Evidence before corroborating Evidence.
9. Build an `alternate_state_or_perspective_candidates` portfolio from the union of: prior/current revisions of the same source item; records with the same Object intersection and authority domain but a different source instance or attributed actor; and, only when a connector emits a versioned scalar `source_field_path`, records for the same path with a different canonical scalar value. Lane order is revision neighbor, scalar-value alternative, then distinct perspective; within a lane sort by Object-overlap count descending, current-head first, effective-freshness enum, occurred-at descending, and canonical ID. Runtime Retrieval calls these candidates, never proven contradiction or counterevidence; sealed gold labels measure whether genuine counterevidence was recalled.
10. Attach the applicable authority-profile handle/revision, stable authority-domain IDs, effective freshness computed at the frozen clock, scope, coverage, limitations and connector health from the environment snapshot to every selected Evidence/provenance item, not only the trigger.
11. Deduplicate by canonical handle, sort by frozen priority and tie-break keys, allocate run-local handles, and enforce the context budget.

Priority is deterministic:

```text
affected previous revision
> exact source-local context
> exact Object intersection
> exact Object match
> exact normalized meaning candidate
> lexical match
> recency
> canonical ID tie-break
```

Source authority influences required portfolio inclusion, not truth. Access filtering occurs before any priority, count, or rank is computed.

### 9.2 Context budget

The per-turn dynamic-record budget is 12,000 tokens, excluding the static system/tool contract and reserved model output. It is configurable only through a new digest-bound retrieval policy.

```text
initial Bootstrap records: 8,000 tokens
adaptive Search portfolio: 4,000 tokens
```

The 8,000-token Bootstrap allocation is:

| Partition | Share |
|---|---:|
| trigger Evidence, metadata and source policy | 15% |
| source-local context | 25% |
| current relevant Propositions | 40% |
| provenance and history | 20% |

The renderer truncates only at record boundaries, reports omissions, and never truncates away the trigger Evidence, its access/source metadata, an explicitly affected prior revision, or the highest-priority included alternate-state/perspective candidate. If the trigger Evidence itself cannot fit the supported budget, the run ends `unresolved_input_too_large` rather than silently changing its meaning. Tests use the same tokenizer or conservative estimator as runtime.

### 9.3 Search execution

`search_batch` accepts one or two uniquely identified natural-language questions in a round. The Retriever uses session Objects, source context and time bounds, then executes the same fixed ensemble independently for each question:

```text
Object-current lookup
+ Object-intersection lookup
+ canonical full-text Proposition search
+ canonical full-text Evidence search
+ source-local and source-type search
+ recent Evidence
+ revision/history lookup
+ optional configured CandidateSearchBackend
```

The model does not select SQL, physical indexes or ranking weights. `SearchBatchResult` contains a result list per question and a deterministically deduplicated merged portfolio. Each round has a 4,000-token rendered portfolio: two questions receive 2,000 tokens each by default, unused allocation may move to the other question in that round, and a single question may use all 4,000. On a second round, the journal retains every issued result while the next model input rebuilds one stable 4,000-token merged portfolio across both rounds, preserving question association and applying the frozen ranking/tie-break rules. Live provider fetches are forbidden inside Search; any new source occurrence must enter through the Evidence Ledger first.

### 9.4 Search result contract

Every returned semantic item contains:

```yaml
handle: p7
record_type: proposition
meaning: "Platform records Legal approval for Atlas as pending."
kind: source_claim
current: true
current_status: reconciliation_pending | settled_current
objects:
  - handle: o2
    display_name: Atlas
provenance:
  - evidence_handle: e9
    role: expresses
    basis: true
    source_type: platform
    occurred_at: "..."
    authority_profile_handle: ap3
    authority_profile_revision: 4
    authority_domain_ids: ["workflow.legal_approval"]
    effective_freshness: current
    authority_scope: "Workflow state recorded in this project"
    authority_coverage: "Configured Jira projects through watermark W"
    authority_limitations: "Does not establish legal counsel's approval"
    connector_health: current
history:
  superseded_by: null
why_retrieved:
  - exact_object_intersection
coverage:
  source_watermark: "..."
  connector_health: current
```

The batch result also includes the canonical watermarks, retrieval-policy version, retrieval-environment digest, each question digest, batch digest, merged-portfolio digest, allocation/truncation flags and explicit coverage limitations. Database rows, hidden-result counts and internal index identifiers never reach the model.

### 9.5 Retrieval conformance requirements

Every alternative Retriever must pass identical fixtures for:

- stable deterministic ordering;
- exact Object and source-local recall;
- predecessor and previous-revision inclusion;
- current/history separation;
- deterministic alternate-state/perspective portfolio inclusion;
- canonical and Evidence rehydration;
- token-budget behavior;
- cross-tenant and hidden-record noninterference;
- deletion/rebuild of derived indexes; and
- degraded coverage and stale-index behavior; and
- frozen-clock/coverage repeatability despite live connector-health changes.

## 10. Executable state machines

### 10.1 Normal assimilation

```text
PENDING
  -> EVIDENCE_CONFIRMED
  -> OBJECTS_RESOLVED
  -> BOOTSTRAPPED
  -> AWAITING_MODEL
       -> SEARCH_REQUESTED
       -> SEARCH_COMPLETED
       -> AWAITING_MODEL
       -> FINAL_PLAN_FROZEN
       -> NO_CHANGE
       -> UNRESOLVED
  -> PLAN_VALIDATED
  -> PLAN_BOUND
  -> MEMORY_COMMITTED
  -> COMPLETED
```

Every transition is append-only and version-checked. The terminal outcomes are:

```text
completed_with_writes
completed_no_change
unresolved_no_write
failed_retryable
failed_terminal
```

At each resume point, the coordinator either continues from the exact persisted snapshot or fails closed. It never starts a fresh invisible dialogue for the same logical run. Assimilation holds a fenced tenant work lease across its bounded model phase, but no database transaction or advisory lock; lease loss ends the attempt before any commit.

### 10.2 Final semantic response

The strict response envelope is one of:

```json
{
  "type": "request_context",
  "questions": [{"id": "q1", "question": "..."}]
}
```

```json
{
  "type": "finalize",
  "disposition": "write",
  "actions": [
    {
      "type": "remember",
      "action_id": "a1",
      "meaning": "Legal approval for Atlas is complete.",
      "kind": "synthesis",
      "basis_evidence_handles": ["e2"]
    }
  ]
}
```

```json
{
  "type": "finalize",
  "disposition": "no_change",
  "reason_code": "duplicate_or_non_durable"
}
```

```json
{
  "type": "unresolved",
  "reason_codes": ["missing_authoritative_context"]
}
```

The `write` action list must be nonempty. A `request_context` contains one or two uniquely identified questions, stays within the four-question run cap and cannot occur on the final available turn. Unknown fields, duplicate keys, unissued handles, duplicate question/action IDs, mixed dispositions, excessive depth/size, and unsupported enum values fail strict decoding.

### 10.3 Validation order

Validation is deterministic and ordered so failures identify the earliest boundary:

1. protocol/schema and size;
2. run, tenant, access-policy and pipeline identity;
3. run-local handle exposure;
4. action count and target uniqueness;
5. Evidence existence, visibility and basis requirements;
6. target existence, visibility and currentness;
7. reconciliation-pending target ownership/capability;
8. Object grounding and unresolved-mention policy;
9. exact duplicate check over grounded identity and access;
10. supersession and retirement legality;
11. canonical watermark freshness and selected-binding-decision freshness;
12. idempotency-key and payload-hash consistency;
13. MutationPlan or reconciliation account-only plan completeness.

The model may receive one stable, content-safe structural correction if a semantic turn remains. It is never told hidden candidate details. If repair fails or no turn remains, nothing commits.

### 10.4 Commit and crash semantics

The Semantic Ledger transaction writes:

```text
new Propositions
Proposition-Object links
Proposition-Evidence links
supersession links
retirement records and retirement Evidence
action audit rows
memory commit receipt
semantic outbox event
tenant semantic watermark increment
reconciliation target-account receipts, when applicable
reconciliation transition completion, on the final page
```

If any statement fails, the transaction rolls back completely. A reconciliation page's actions and every target-account receipt in that page share this transaction, so a target cannot be marked reviewed without its semantic effects or vice versa. The final writer locks and rechecks the trigger's source-head row or selected-binding predecessor; only that transaction may append the transition-completion record, preventing a newer source or binding decision from racing semantic settlement.

The Run Journal is operational rather than canonical. If the process dies after the memory transaction but before journal completion, recovery observes the immutable memory commit receipt and marks the run completed without replaying the model, retrieval or write. This preserves single table ownership without weakening canonical atomicity.

No database transaction or advisory lock is held while awaiting a model or external connector. The final writer obtains the tenant lock, enforces the exact equality/cutoff rules over all expected watermarks and policy version, commits or returns the typed stale diagnostic, and releases the lock.

### 10.5 Reconciliation state machine

```text
valid head-advancing Evidence revision or selected-binding correction committed
  -> exactly one typed reconcile outbox route
  -> tenant semantic lease acquired
  -> last reconciled through latest source head or binding decision coalesced
  -> intervening decisions and frozen mandatory direct-target union recorded
  -> exactly one new-head or rebound-Evidence admission page, even for zero direct targets
  -> remaining direct targets split into deterministic pages of at most eight
  -> for each page: normal Bootstrap extended with old/new/page/context
       -> same bounded semantic deliberation
       -> expected latest source head or selected binding rechecked
       -> same Validator, Binder and Semantic Ledger
       -> effective-basis postcondition and page receipt
  -> final page atomically appends transition completion
  -> job complete only when admission, every target account and completion exist
```

Reconciliation never deletes Evidence, binding history or provenance. A retracted source claim can be replaced or retired while a separately supported synthesis remains unchanged. A synthesis with no longer sufficient support is retired only through an explicit validated action. A page failure never yields a partially complete job claim; completed page receipts make restart idempotent. A newer source head or selected binding supersedes, rather than races, the unfinished job and forces coalesced target carry-forward.

### 10.6 Question answering state machine

```text
question
  -> read-only QuestionRun opened with authority and budgets
  -> Evidence/Object/binding/semantic/access watermarks and retrieval environment frozen
  -> Object resolution
  -> current or recorded-as-of Bootstrap
  -> answer-model turn
       -> optional bounded search
       -> grounded final answer
  -> citation and access validator
  -> response
```

The v1 QA budget is at most two stateless answer-model turns, one Search batch containing one or two questions, 12,000 dynamic-record input tokens and 2,000 output tokens. The second request is reconstructed from frozen Bootstrap plus the merged Search portfolio; provider-side conversation state is forbidden. One content-safe structural repair may use the second turn only when no Search was requested; otherwise an invalid final answer fails closed. These limits and the tokenizer are part of the aggregate pipeline digest.

The model returns typed segments only:

```text
segments
  segment_id
  kind                       # fact | source_view | synthesis | qualification | coverage | unknown
  text?                      # allowed only on cited fact/source_view/synthesis
  support_handles?           # required on fact/source_view/synthesis
  qualifier_code?            # closed enum; applies to cited segment IDs
  applies_to_segment_ids?
  coverage_refs?             # issued structured coverage records
  unknown_aspect?            # rendered by trusted template with searched coverage
unanswered aspects
Evidence, Object, binding and semantic watermarks plus access/environment digests
searched coverage
retrieval/model/prompt versions
```

User-visible prose is rendered exclusively from the validated ordered segments; there is no separate free-form answer field that can smuggle uncited facts. Every `fact`, `source_view` and `synthesis` segment requires at least one issued visible support handle. `qualification` uses a closed renderer template and must point to cited segment IDs; `coverage` and `unknown` are rendered by trusted templates from issued structured coverage/search records and cannot carry model-authored factual prose. Deterministic validation checks schema, handle issuance, visibility, access, lifecycle and Proposition-to-Evidence closure, then rechecks that the access-policy version is still current immediately before release. A changed policy fails closed as `STALE_ACCESS_POLICY`; no bytes from the stale answer are returned. Whether cited content semantically entails a factual segment is a model-quality/evaluation and human-audit question, not hidden deterministic semantic judgment.

If semantic memory and raw Evidence conflict, the answer model may request underlying Evidence. QA uses `SETTLED_CURRENT` for unqualified current claims. When retrieved Objects intersect an incomplete reconciliation transition, it must emit a trusted `reconciliation_in_progress` coverage segment and cannot claim a complete current state; pending records may appear only as explicitly qualified old/new revision context. A failed search is phrased as “I found no record within the visible sources through watermark W,” never as universal absence. QA opens a read-only `QuestionRun` in the Run Journal so provider attempts, search budgets, versions, redaction, retries and output citations are durable. It opens no Assimilation run and has no Semantic Ledger capability.

## 11. Test architecture

Each normative assertion is exhaustive at exactly one layer. PWP owns meaning and pure invariants; FWP owns operation effects/errors and stateful fault behavior; CAWP owns port wiring, selector/configuration, table ownership and implementation conformance; IWP owns cross-component checkpoints, restart and load-bearing composition. Higher layers retain only the minimum smoke/counterfactual necessary to prove composition and bind lower assertion receipts. This prevents “extensive testing” from becoming four copies of the same suite.

### 11.1 Test layers

| Layer | Purpose |
|---|---|
| L0 Static | formatting, strict types, schemas, architecture/import rules, migration lint |
| L1 Unit | pure rules, tables, properties, failure branches |
| L2 Contract | every implementation of a public port runs the same conformance suite |
| L3 Persistence | real disposable PostgreSQL, constraints, RLS, locks, transactions and migrations |
| L4 Neighbor integration | two adjacent real components with deterministic fakes elsewhere |
| L5 Narrow vertical | one exact selected-path behavior through the composed tree |
| L6 Biography/system | multi-step disagreement, correction, retraction, ambiguity, access and replay |
| L7 Provider-free evaluation | evaluator/corpus execution, scripted controls, baseline composition and machine-checked fairness-vector conformance; no comparative-quality claim |
| L8 Development model | optional N7A early assay after N7 and capped WP14A canary after N10; neither is a qualification claim |
| L9 Operations | load, soak, crash, backup/restore, upgrade/rollback and connector gaps |
| L10 Sealed model | version-pinned WP18 semantic qualification and fairness-vector baseline quality comparison after the clean provider-free release |
| L11 Production | governed shadow/pilot, human audit and kill-switch exercise |

Deterministic state machines, validators, binders and ledger code require branch coverage plus mutation testing on the load-bearing rules. Model quality is evaluated through gold behavior and long-horizon outcomes, not line coverage.

### 11.2 Component test matrix

#### Connector SDK and adapters

- golden raw payload normalization;
- signatures/authentication;
- pagination and backfill;
- edits, deletes and tombstones;
- out-of-order and duplicate delivery;
- source topology and access-label mapping;
- timestamps and revision identifiers;
- rate limiting, retry, cursor, gap detection and dead-letter recovery; and
- checkpoint advances only after every accepted item has a durable Evidence receipt, including crash-before-append, between-item, and append-before-checkpoint cases; and
- proof that no semantic interpretation is introduced.

#### Evidence Ledger

- same key and stable-payload digest returns the same Evidence;
- same key with a different stable-payload digest fails closed;
- concurrent duplicate deliveries create one row;
- missing and out-of-order predecessors remain explicit;
- equal/incomparable revision conflicts, patch gaps, full-snapshot gap advance, concurrent head races and exclusive outbox routing;
- source revisions never mutate predecessors;
- SQL update/delete defenses;
- cross-tenant constraints and RLS; and
- Evidence survival after every downstream failure.

#### Object Registry and Resolver

- exact source references;
- unique and ambiguous alias normalization;
- contextual resolver abstention;
- no invented binding;
- explicit registration policy;
- register/alias/merge command replay, payload conflict and acknowledgement recovery receipts;
- merge chains, historical link preservation and cycle rejection;
- cross-tenant identity separation; and
- deterministic replay under the same resolver version;
- one selected decision per stable slot, initial payload conflict and concurrent-create convergence;
- resolver-version changes remaining shadow-only until an explicit correction;
- expected-current correction, concurrent-correction loser, correction receipt/outbox replay and selected-decision reconstruction as of old/new cutoffs;
- correction during an active semantic run causing only a referencing run to fail `STALE_BINDING_DECISION`; and
- binding-watermark isolation, exact current-attempt exception and later-old-version binding exclusion.

#### Canonical Semantic Memory

- exact row effects for every action;
- multi-action batch success and rollback;
- creation-basis and later-corroboration distinction;
- `support` changes only provenance;
- replacing or retiring non-current targets fails stale;
- one-successor and cycle rejection;
- retirement and no predecessor resurrection;
- same meaning after retirement creates new history;
- randomized action sequences preserve invariants;
- current/history truth tables; and
- `CURRENT` versus `SETTLED_CURRENT`, head-advance-before-job and pending-account truth tables;
- reconstruction after deleting derived indexes.

#### Run Journal

- every legal and illegal transition;
- begin-or-resume idempotency;
- exact handle capability manifests;
- budget exhaustion;
- crash at each transition;
- frozen replay makes zero external calls;
- concurrent later Evidence remains excluded without staling the run, identity/semantic changes stale exactly as specified, and stale rebases stop after the cap;
- commit-receipt repair after lost acknowledgement;
- prompt/model/pipeline version capture; and
- retention/redaction with no private chain-of-thought.

#### Bootstrap and Retrieval

- exact ordering and tie-breaks;
- deduplication;
- previous revision and affected memory inclusion;
- Object singles and intersections;
- counterevidence and alternate perspective recall;
- provenance and history closure;
- canonical rehydration;
- context truncation invariants;
- concurrent Evidence/Object/semantic changes respect their exact frozen-snapshot and stale rules;
- query and total budget enforcement;
- access before rank, count and summary;
- hidden-record noninterference; and
- optional backend conformance and ablations.

#### Model Gateway and Semantic Protocol

- strict JSON, duplicate keys and unknown fields;
- each response envelope;
- all six action contracts;
- invalid tool order and final-turn search;
- timeout, cancellation and indeterminate transport;
- retry accounting and physical-call caps;
- prompt injection and untrusted source text separation;
- model/prompt identity capture;
- deterministic scripted-gateway transcripts; and
- at least 100 positive, negative and adversarial semantic cases.

#### Memory Editor

- unseen and wrong-tenant handles;
- inaccessible Evidence;
- missing basis and mixed source kinds;
- duplicate/contradictory actions against one target;
- exact current duplicate;
- stale current target and watermark;
- nonowning mutation of a reconciliation-pending target;
- same-kind-only replacement and actor/owner/source removal during replacement grounding;
- Object grounding, ambiguity and partial-grounding policy;
- cycle and second-successor rejection;
- deterministic IDs and row plans;
- no semantic rewriting; and
- property-generated malformed plans.

#### Assimilation Coordinator

- remember, support, replace, retire and no-change direct paths;
- one and two search rounds;
- search actually changes the final plan;
- invalid call correction within budget;
- unresolved and search-budget exhaustion;
- source/provider/retrieval/database failure semantics;
- stale snapshot re-bootstrap;
- zero intermediate writes;
- tenant serialization without a lock across model latency; and
- lost commit response recovery.

#### Reconciliation

- source edit changing only the attributed source claim;
- authoritative correction changing synthesis;
- retraction with independent support retained;
- sole-basis loss producing retirement rather than inverse;
- current successor and history context;
- unaffected memory remains byte-for-byte unchanged;
- repeated reconciliation is idempotent;
- obsolete sole-basis rejection, access-incompatible replacement, meaning-preserving new-revision support and effective-basis postconditions;
- deterministic paging beyond eight and sixteen direct targets, partial-page restart and no premature job completion;
- rapid multi-head coalescing, mid-page head staleness and unfinished-target carry-forward;
- selected-binding correction with zero/many targets, wrong-Object replacement, unchanged same-grounding, concurrent correction, mid-page binding staleness and unfinished-target carry-forward;
- source-head or binding-decision advance becoming pending before outbox consumption/job creation, with same-snapshot coverage receipt mismatch failing closed;
- bounded contextual-neighbor traversal; and
- restart and replay.

#### Grounded Answering

- current state;
- recorded-as-of history;
- source perspective versus Fyralis synthesis;
- conflicts and counterevidence;
- reasons and change history;
- qualified absence and degraded connector coverage;
- citations for every material claim;
- hidden citation rejection;
- access-policy revocation between retrieval/model/response fails closed;
- missing, stale or wrong-snapshot reconciliation coverage receipt fails closed;
- prompt injection; and
- proof that QA performs zero canonical writes.

#### Access and operations

- unset tenant fails closed;
- cross-tenant direct and side-channel noninterference;
- deny-by-default operation authorization and negative tests for ingest/process, source-head resolution, Object register/merge/binding correction, replay/reconcile, connector control, kill switches, projection rebuild, migration, backup and restore;
- capability issuance, tamper, expiry, wrong-run and wrong-operation rejection;
- traces and artifacts are at least as restricted as their inputs;
- connector pause/resume and dead-letter replay;
- provider and assimilation kill switches;
- database outage and recovery;
- backup/restore and migration restart;
- projection/index deletion and rebuild; and
- rate, cost and storage quotas.

### 11.3 Transaction failure matrices

Inject failure after every statement class in an Evidence append:

```text
source-item admission
Evidence insert
Evidence version advance
source-head compare/update
source-head decision insert, when resolving a conflict
Evidence outbox insert
append receipt return boundary
```

Inject failure after every statement class in an Object mutation:

```text
Object/alias/source-reference/merge row
Object version advance
Object mutation receipt
return acknowledgement boundary
```

Inject failure around Evidence-Object binding creation and correction:

```text
expected selected-decision CAS, when correcting
binding-version advance
binding decision insert with referenced cutoffs/run identity
binding mutation receipt
binding correction outbox, when correcting
return acknowledgement boundary
```

Inject failure after every statement class in a semantic commit:

```text
Proposition insert
Object association
Evidence provenance
supersession edge
retirement
reconciliation target account
reconciliation transition completion
action audit
commit receipt
outbox event
watermark advance
```

Every case must leave either the entire prior state or the entire new state. Also test connection loss after commit, two simultaneous replacements, concurrent source-head advance, worker death, stale plan, retry with changed payload and acknowledgement loss.

## 12. Mandatory integration ladder and optional early assay

Components are not built to completion in isolation and then connected at the end. The selected path grows one observable behavior at a time:

| Slice | Exact behavior | Explicit exclusions | Pass condition |
|---|---|---|---|
| N0 Control mechanism + CFR-A | Package manifests, approval states/classes, assertion ownership, dependency invalidation and the first Evidence contract frontier validate | No runtime claim; future frontiers remain draft | Control tooling rejects stale/over-horizon/ambiguous authority and two readers agree on CFR-A behavior |
| N1 Raw normalization | Synthetic raw event becomes one valid `EvidenceCandidate` | No database or semantics | Golden candidate bytes and digest match |
| N2 Evidence durability | Candidate commits idempotently to real PostgreSQL | No Object or Proposition work | Duplicate, conflict, immutability and revision tests pass |
| N3 Identity grounding | N2 Evidence resolves seeded source identities and aliases | No model or automatic Object invention | Expected Objects and unresolved mentions match exactly |
| N4 No-change deliberation | Evidence -> Bootstrap -> scripted `no_change` -> completed run | No semantic mutation | Evidence and run exist; memory commit does not |
| N5 Direct remember | One scripted `remember` crosses Validator, Binder and real Semantic Ledger | No Search or QA | One grounded Proposition with exact Evidence receipt commits atomically |
| N5R Current-fact readback | The N5 Proposition is read through canonical public ports and represented as one typed, visibly cited source-qualified segment by an integration-only probe | No AnswerService implementation, Search, history, correction, absence or live model | Exact segment/citation bytes match; citation removal fails; canonical database bytes do not change; probe is absent from runtime composition |
| N6 Complete edit engine | `support`, `replace`, `retire`, multi-action batch and duplicate rejection | No adaptive search | Currentness, history, idempotency and rollback matrix passes |
| N7 One adaptive search | First turn requests one search; result changes final plan; N5 durable path completes | One search only; no reconciliation | Counterfactual removal/restoration proves the search result is load-bearing |
| N7A Optional early thesis assay | Six open cases run with the selected real model on gold context, then accepted N7 Retrieval, without a Ledger capability | No sealed data, QA, canonical write or qualification | Authority-bound call/cost cap holds, zero structural catastrophe, and frozen directional effect/retrieval thresholds pass or an honest `early_thesis_assay_failed`/`early_thesis_assay_not_authorized` receipt is issued |
| N8 Bounded deliberation | Full three-turn/two-search budget, repair and exhaustion behavior | No live model | Every path finalizes, abstains or fails closed within budget |
| N9 Correction biographies | A source revision and a selected-binding correction each change only affected memory and preserve independent support/history | Two frozen biographies | Old/new Evidence or binding decisions, pending coverage, history, replay and unaffected bytes all match |
| N10 Grounded QA | Question -> retrieval -> cited answer over N9 memory | Read-only | Every factual segment is visibly supported; zero writes |
| N11 Connector operations slice | The qualified synthetic connector traverses N2-N10; each real connector extension reruns the same slice independently | Synthetic at core gate; one real connector per extension receipt | Backfill, live update, edit/delete and restart receipts pass |
| N12 Long-horizon system | Company90 and CompanyYear run through the authoritative path and both frozen baseline pipelines | No real-model comparative-quality claim or production activation | Provider-free hard gates, biographies, fault matrices, baseline composition and machine-checked `BaselineFairnessVector` conformance pass |

Each slice uses the real candidate parser, service ports, persistence adapters, configuration and composition root. Test-only shortcuts may provide model decisions, but cannot bypass the non-model runtime they are intended to prove.

N1/N2 consume CFR-A; N3 CFR-B; N4/N5/N5R/N6 CFR-C; N7/N8 CFR-D; N9 CFR-E; N10 CFR-F; N11 CFR-G; and N12/WP17 CFR-H. Optional N7A consumes CFR-D plus the expiring provider-only CFR-I subreceipt. A slice command fails before tests when its frontier receipt is missing, stale or beyond the permitted horizon.

Each required N0–N12 row plus mandatory N5R is an independently approvable IWP in the controlled work-package catalog. Optional N7A has the same receipt discipline but is not a core dependency. Every IWP has its own prerequisite receipt set, fixtures, failure cases, command, immutable receipt and acceptance decision; passing N7, for example, never grants authority to begin N8 without N7 acceptance and N8 approval.

### 12.1 Fail-fast rule

A failed slice seals every dependent slice. The team repairs the earliest divergent component before adding breadth, tuning a prompt, increasing a budget or running a larger corpus.

N7A is the only nonblocking exception: `early_thesis_assay_not_authorized` or `early_thesis_assay_failed` does not invalidate accepted provider-free receipts and does not stop N8–N10 correctness work. It does stop external connector breadth and any stronger live-model claim until the named protocol/retrieval defect changes, the affected provider-free slice reruns, and either a fresh N7A or WP14A passes.

Every failure capsule records:

```text
base commit and dirty state
contract/config/migration digests
exact command and case
expected checkpoint
actual checkpoint
first divergent component
smallest reproduction
owning lane
downstream claims invalidated
```

No lane gets more than two speculative repair attempts without shrinking the case or re-auditing the contract/call graph.

### 12.2 Test escalation order

```text
schema/static/import rule
-> changed-file format, lint and strict type check
-> changed-component unit/property suite
-> component port conformance
-> current narrow slice, including mandatory N5R immediately after N5
-> real PostgreSQL slice when applicable
-> targeted fault/recovery case
-> neighboring integration family
-> semantic microcases
-> optional explicitly authorized N7A open-case thesis assay after N7
-> biographies
-> N10 provider-free semantic/QA spine
-> optional explicitly authorized WP14A development canary
-> product/operations breadth
-> Company90/CompanyYear and baseline ablations
-> whole repository gates
-> clean-snapshot provider-free release receipt
-> explicitly authorized sealed real-model qualification
-> separately authorized shadow/pilot
```

A higher pass never compensates for a skipped or failed lower gate.

## 13. Dependency graph and parallel delivery

```mermaid
flowchart LR
    W0["WP0 Control + CFR-A"]
    W1["WP1 Repository constitution"]
    W2["WP2 PostgreSQL and access"]
    W3["WP3 Connector SDK and synthetic source"]
    W4["WP4 Evidence Ledger"]
    W5["WP5 Objects"]
    W6["WP6 Semantic Memory"]
    W7["WP7 Run Journal"]
    W8["WP8 Retrieval"]
    W8A["WP8A Derived projections"]
    W9["WP9 Semantic Protocol"]
    W9A["WP9A Selected model adapter"]
    W10["WP10 Memory Editor"]
    W11["WP11 Assimilation"]
    W12["WP12 Reconciliation"]
    W13["WP13 Answering"]
    W14DA["WP14D-A Early evaluator"]
    W14DB["WP14D-B QA evaluator"]
    W14["WP14 Evaluation"]
    W14A["WP14A Capped thesis canary"]
    W15["WP15 Real connectors"]
    W16["WP16 Product and operations"]
    W17["WP17 Provider-free release"]
    W18["WP18 Real-model qualification"]
    W19["WP19 Pilot and production qualification"]

    W0 --> W1
    W1 --> W2
    W1 --> W3
    W1 --> W14DA
    W1 --> W9
    W9 --> W9A
    W2 --> W4
    W2 --> W3
    W2 --> W5
    W2 --> W6
    W2 --> W7
    W6 --> W7
    W3 --> W4
    W4 --> W8
    W5 --> W8
    W6 --> W8
    W4 --> W8A
    W6 --> W8A
    W8 --> W8A
    W7 --> W11
    W8 --> W11
    W9 --> W11
    W4 --> W10
    W5 --> W10
    W6 --> W10
    W7 --> W10
    W10 --> W11
    W11 --> W12
    W5 --> W12
    W8 --> W13
    W9 --> W13
    W7 --> W13
    W12 --> W13
    W11 --> W14DB
    W12 --> W14DB
    W13 --> W14DB
    W14DA --> W14DB
    W14DB --> W14
    W8A --> W14
    W12 --> W14A
    W13 --> W14A
    W14DB --> W14A
    W9A --> W14A
    W3 --> W15
    W11 --> W15
    W14A --> W15
    W11 --> W16
    W12 --> W16
    W13 --> W16
    W8A --> W16
    W14 --> W17
    W16 --> W17
    W8A --> W17
    W17 --> W18
    W9A --> W18
    W15 -.-> W19
    W18 --> W19
```

The dashed WP15 edge is conditional: WP19 requires qualification receipts for exactly the sources named in its pilot manifest, not automatically the entire optional product-v1 source bundle. Optional N7A is deliberately absent from the required DAG: it requires accepted N7, WP14D-A, WP9A and explicit provider authority, but neither pass, failure nor `early_thesis_assay_not_authorized` is a prerequisite for provider-free N8.

### 13.1 Team shape

Use one integration coordinator and at most three active implementation lanes at a time. More simultaneous agents increase shared-contract, migration and proof conflicts faster than they increase throughput.

The coordinator always owns:

- the integration branch/worktree;
- public contract and decision freeze;
- dependency lock and common tool configuration;
- `architecture/components.yaml` and the contract manifest;
- migration numbering and application;
- composition root and selected configuration;
- cross-lane conflict resolution;
- integration slices and first-divergence diagnosis;
- proof receipt composition; and
- release, provider authority and activation status.

Workers own one bounded package or proof artifact and its tests. A worker finding a shared-contract defect stops at the smallest reproduction and returns it to the coordinator rather than modifying the shared contract opportunistically.

### 13.2 Lane manifest

Every lane begins with a manifest:

```yaml
tranche:
lane:
leaf_package_ids: []         # PWP/FWP/CAWP/IWP only
base_commit:
contract_digest:
contract_frontier_receipt:
accepted_dependency_receipts: []
approval_classes: {}
owned_assertion_ids: []
writable_globs:
read_only_globs:
forbidden_shared_files:
database_name_or_schema:
artifact_namespace:
required_commands:
integration_interface:
handoff_commit:
```

Mandatory rules:

1. A lane receives only explicitly `approved_to_implement` leaf package IDs; a parent WP or tranche name is not implementation authority.
2. One writer owns a file per tranche.
3. Every PostgreSQL lane uses an isolated disposable database or schema.
4. Every proof lane uses an isolated artifact directory.
5. Contracts, migrations, dependency locks, CI, composition and release manifests are coordinator-owned unless explicitly transferred.
6. No lane builds on another lane's unaccepted or unintegrated work.
7. Workers return one receipt per leaf package plus exact diffs, commands, results, limitations and first unresolved dependency.
8. At tranche close, all next-tranche work begins from the newly integrated baseline.
9. Provider calls and production mutations are never parallelized; one authority and budget owner serializes them.
10. A lane has at most one package in implementation and one package awaiting review; excess ready work stays queued instead of expanding work in progress.
11. Critical packages receive individual decisions. A mechanical-FWP batch may contain at most eight same-frontier, same-component packages and still emits one per-package decision/receipt.
12. Definition work never advances beyond the active Contract Frontier Receipt and its immediate successor.

### 13.3 Parallel tranches

| Tranche | Coordinator | Lane A | Lane B | Lane C | Integration gate |
|---|---|---|---|---|---|
| P0 Control + CFR-A | Build manifest/approval/assertion machinery, expose the complete draft inventory and accept CFR-A only | CFR-A source/Evidence definitions and examples | CFR-A access/transaction contracts | evaluation/custody schemas, open examples and future-frontier decision inventory | N0 |
| P1 Repository foundation | Integrate tooling, architecture rules and package-status/dependency-lock commands | Shared value types and CFR-B schemas | PostgreSQL harness and migration design | evaluation DSL, scripted gateway/testkit and six open early-assay cases | Clean install, contract round trips and executable package control |
| P2 Canonical foundations | Apply migrations and compose N1-N3 | Connector SDK + synthetic + Evidence | Object Registry and Resolver | Reference Semantic Memory + PostgreSQL adapter | N1, N2, N3 |
| P3 Direct semantic spine | Implement the minimal exact-trigger Bootstrap and direct WP11 coordinator, compose N4/N5, run the integration-only N5R probe, then compose N6 | Run Journal and recovery | direct Semantic Protocol, prompt renderer and scripted semantic gateway | Memory Editor plus writer conformance/faults | N4, N5, N5R, N6 |
| P4 Adaptive intelligence | Compose N7 and N8; serialize optional N7A only when authorized | expand WP8 Bootstrap/Retrieval and projection port/baseline | expand WP11 to full bounded search/repair Deliberation; selected adapter stays kill-switched | WP14D-A effect matcher, six-case assay and retrieval/access/counterevidence evaluation | N7, optional N7A, N8 |
| P5 Correction and QA | Compose N9-N10 and complete WP14D-B | Reconciliation | expand the existing Grounded Answering component to full behavior | multi-step biographies, QA evaluator and remaining six canary cases | N9, N10 |
| P5A Thesis canary | Serialize an explicitly authorized live-model run; otherwise record `not_authorized` and continue core work | selected provider adapter + canary harness | independent effect scoring | privacy/cost/receipt audit | WP9A/WP14A only; no qualification claim |
| P6C Core product surface | Compose the synthetic runtime and operations | API and workers | admin/authorization and runbooks | observability, backup/restore and load harness | N11 synthetic |
| P6E Real-source extensions | After N7A, permit at most one authority-selected connector implementation; after WP14A, permit three disjoint lanes and serialize qualification after N10/N11 | Slack connector | Jira Cloud connector | GitHub connector | N11 and one receipt per connector |
| P7 Provider-free qualification | Own clean release candidate | Company90/CompanyYear simulator and projection rebuild proof | fault, access, migration and recovery breadth | baselines, ablations and independent receipt audit | N12 |
| P8 Real-model evidence | Compose exact core+adapter candidate, rerun provider-free gates, then serialize sealed execution | qualification harness support | independent semantic evaluation | privacy/cost/receipt audit | composed candidate + WP18 gates |
| P9 Production qualification | Own shadow/pilot decision | security and incident exercises | scale/soak and connector health | blinded human audit | WP19 gates |

P6C is part of core completion and may proceed when its provider-free dependencies pass. P6E is optional. A passed N7A may start exactly one authority-selected connector implementation lane; the other two stay draft. After WP14A passes, Slack, Jira and GitHub may occupy the three worker lanes concurrently because their writable paths, fixtures and cursor tables are disjoint. WP14A remains mandatory for connector qualification in every case, and the coordinator integrates and certifies N11 for one connector at a time. Open corpus cases may be authored in disjoint shards early. The independent evaluation owner may materialize/seal semantic qualification cases only after N8 contracts are accepted and QA cases only after N10 contracts are accepted; oracle review, deduplication, sealing and digest publication remain sequential coordinator-owned gates.

Tranche rows describe scheduling opportunities only. Each lane's actual authority is the accepted leaf-package list in the controlled catalog, and the coordinator integrates one IWP at a time. P3's direct Bootstrap and Assimilation subsets use the final WP8/WP11 public contracts and production implementations. They support only the direct exact-trigger path initially and are extended in place during P4; they are not test-only stubs or a second runtime.

### 13.4 Integration cadence

For each tranche:

1. Freeze shared inputs and publish lane manifests.
2. Accept the active Contract Frontier Receipt; prepare, but do not lock, only its immediate successor.
3. Start only disjoint lanes within the work-in-progress limit.
4. Integrate the smallest completed dependency first.
5. Run its owned assertion suite, component conformance and the current narrow slice immediately.
6. If the slice fails, stop consumers whose assumptions are invalid.
7. Repair the first divergent boundary on the integrated tree.
8. Integrate the next lane and repeat.
9. Close the tranche with one clean composed receipt.
10. Recalculate the dependency graph before starting the next tranche.

Parallel lane passes are evidence about those lanes only. The tranche receipt is the first composed claim.

### 13.5 Staffing, effort and schedule envelope

These are planning ranges for a greenfield implementation, not delivery promises. They assume one full-time integration owner plus three full-time engineers occupying Lanes A–C, prompt access to product/domain reviewers, and no production-data approval delays.

| Boundary | Elapsed time with four-person core team | Approximate engineering effort | Main uncertainty |
|---|---:|---:|---|
| WP0 through N3: executable contracts and canonical foundations | 6–9 weeks | 22–32 engineer-weeks | SQL invariants, access contract and source-revision edge cases |
| N4 through N10: semantic spine, adaptive retrieval, correction and QA | additional 9–13 weeks | 32–46 engineer-weeks | semantic protocol behavior, snapshot/concurrency rules and reconciliation closure |
| WP14/WP16/WP17: evaluator, operations and clean provider-free core release | additional 7–10 weeks | 26–38 engineer-weeks | corpus/oracle quality, fault breadth, scale and recovery proof |
| WP9A/WP14A/WP18: selected adapter, canary and one clean real-model qualification attempt | additional 3–6 weeks | 8–16 engineer-weeks plus reviewer time and provider cost | sealed-call population, human adjudication and whether the first candidate passes |
| WP15: Slack, Jira Cloud and GitHub bundle | 4–8 weeks in parallel after its gate | 12–22 engineer-weeks | provider APIs, permissions, revision semantics and sandbox availability |
| WP19: governed pilot and production qualification | at least 8–16 additional weeks | organization-dependent | security review, observation window, incident/DR exercises and approval latency |

Thus the connector-agnostic provider-free core is roughly a **22–32 week** four-person program, or about **80–116 engineer-weeks**. Core plus the named connector bundle and one successful real-model qualification is plausibly **7–11 months** elapsed when extension work overlaps safely. Production qualification is more realistically **10–16+ months from start**. A disciplined solo implementation is approximately **18–30 months**, not the four-person elapsed schedule multiplied mechanically, because integration and review work cannot all be parallelized.

N5R and optional N7A are intermediate learning checkpoints inside the N4–N10 range, not added schedule padding. N5R must demonstrate usable readback before edit breadth; N7A, when authorized, may stop or redirect external breadth earlier. The estimates are recalculated from measured throughput and defect/rework data after WP0, N3, N5R, N7, N8, N10 and WP14D-B. Contract-frontier acceptance, shared migrations, each required integration gate, external provider calls, sealed evaluation, corpus unsealing and activation decisions stay serialized regardless of team size.

## 14. Parent work packages

The fine-grained authorization units are defined in `docs/plans/fyralis-v1-controlled-work-package-catalog.md`: PWP primitives, FWP functions, CAWP component assemblies and IWP integrations. The WP0–WP19 packages below are parent scheduling/result bundles only. They are complete only when every required leaf receipt is accepted, their public contract, negative behavior and conformance suites pass, and the named integration receipts exist on the same integrated tree. Approving a parent WP never authorizes all of its children implicitly.

Every leaf also requires the accepted Contract Frontier Receipt named by the catalog. Parent dependencies below describe scheduling/readiness, not authority to lock later contracts. If a parent spans multiple frontiers, only the active-frontier subset may start; later tasks stay draft until their frontier enters the one-step lookahead and is accepted.

### WP0 — Build executable control and accept the first contract frontier

**Objective:** make authority, dependencies, proof ownership and change invalidation executable, then freeze only the definitions needed for the first durable Evidence slice.

**Owns:** `docs/specs/`, `architecture/decisions/`, `architecture/contracts-manifest.yaml`, the controlled work-package catalog, leaf-package manifests, Contract Frontier Receipts, JSON Schemas and gold contract fixtures.

**Tasks:**

1. Implement canonical manifest schemas and state transitions for PWP/FWP/CAWP/IWP packages, Contract Frontier Receipts, critical/mechanical approval classes, per-item batch decisions, assertion ownership and dependency invalidation.
2. Record the complete v1 package inventory and intended dependency graph. Packages outside CFR-A remain `draft`; every unresolved future choice is explicit and cannot be delegated silently to an implementer.
3. Freeze the program constitution that must remain stable across frontiers: component ownership/import direction, one authoritative composition root, tenant/access scope, status vocabulary, provider/production authority boundaries and change-control mechanics.
4. Accept CFR-A only: the exact scope/access/source-occurrence/Evidence-candidate/Evidence definitions, connector-normalization and Evidence-ledger request/result/error contracts, database effects, counterexamples and N1/N2 integration claims.
5. Prepare CFR-B as the immediate successor for review without locking it. CFR-C through CFR-I remain draft inventory until they enter the one-frontier lookahead window.
6. Create CFR-A gold examples for normalization, duplicates, revisions, source-head decisions, access, idempotency, concurrency, transaction faults and acknowledgement recovery.
7. Freeze evaluation/custody schemas, target corpus populations, reviewer rubric and open prompt/development examples. Create six open early-assay cases, but do not materialize or seal qualification case contents in WP0.
8. Implement `package-check`, `package-status`, dependency-lock validation, assertion-owner validation, over-horizon-lock rejection and immutable receipt generation.
9. Generate one N0/CFR-A manifest digest over the accepted constitution, CFR-A definitions, schemas, configuration and gold fixtures.

**Required tests:**

- golden manifest/JSON round trips and stable digest fixtures;
- legal/illegal package-state and authority transitions;
- critical-package individual approval and mechanical-batch per-item decisions;
- missing dependency, cycle, stale receipt and invalidation closure;
- unowned/duplicate assertion-owner rejection;
- over-horizon definition-lock rejection;
- CFR-A positive, negative, retry, concurrency, access and SQL-effect examples;
- corpus-schema/oracle separation without sealed content; and
- equivalent CFR-A behavior prediction by two independent readers.

**Exit criteria:**

- package authority and proof ownership are machine-checkable rather than prose-only;
- every v1 leaf has one owner, draft dependency position and explicit unresolved-decision list;
- CFR-A has no open “implementation agent must decide” item and is immutable/digest-bound;
- no frontier beyond CFR-B is definition-locked;
- future implementation cannot begin without its own accepted Contract Frontier Receipt; and
- N0 emits one accepted control/CFR-A receipt.

**Unlocks:** only CFR-A leaf packages explicitly marked `approved_to_implement`, N1/N2 implementation and CFR-B definition review. WP0 completion never grants blanket authority or freezes the rest of v1.

### WP1 — Establish the repository constitution and shared value types

**Objective:** make tidy boundaries and one-command operation enforceable before business logic spreads.

**Owns:** `pyproject.toml`, lockfile, `Makefile`, `docker-compose.yml`, CI, `src/fyralis/shared/`, `architecture/components.yaml`, `architecture/work_packages/`, architecture tests and the composition-root scaffold.

**Tasks:**

1. Pin one supported Python and PostgreSQL toolchain in the lockfile and container configuration.
2. Configure formatting, Ruff, strict type checking, pytest, property testing, coverage, mutation testing and import-boundary enforcement.
3. Implement opaque typed IDs, tenant/principal/access contexts, clocks, digests, pagination, stable errors and serialization primitives.
4. Register every component, public package, allowed import and table owner.
5. Add a composition root that initially wires only deterministic fakes.
6. Add stable commands for leaf-package status/checks, Contract Frontier Receipts, approval-class validation, per-item mechanical batches, assertion-owner validation, dependency-lock invalidation, component tests, database tests, slices and proofs.
7. Add artifact and temporary-database namespace helpers.
8. Generate a read-only authority dashboard from the canonical PWP/FWP/CAWP/IWP manifests and receipts; show frontier, approval class, owned assertions and invalidation status, and compute parent WP completion rather than allowing manual assertion.

**Required tests:**

- clean install from the lockfile;
- public contract serialization;
- type/ID noninterchangeability;
- architecture/import-cycle violations caught by deliberately bad fixtures;
- missing/stale/failed dependency receipt, unauthorized status transition, invalid mechanical batch, duplicate/unowned assertion, over-horizon lock and false parent-completion fixtures;
- deterministic clock/ID test controls; and
- local database start/stop smoke.

**Exit criteria:** `make check`, `make package-status`, `make dependency-lock-check` and a no-op `make dev` start path pass on a clean clone; the first executable control dashboard renders CFR-A accurately; and no business component can bypass the declared import graph.

**Dependencies:** WP0.

### WP2 — Build PostgreSQL, migration and access foundations

**Objective:** provide one real durable substrate with defense-in-depth tenant isolation and reusable test provisioning.

**Owns:** `db/migrations/`, low-level connection lifecycle, database roles, RLS setup, migration harness and database-test fixtures. The coordinator remains the only migration-number owner.

**Tasks:**

1. Create foundation tenant, access-policy, connector, Evidence/Object/binding/semantic version clocks, tenant work lease and migration metadata.
2. Implement the versioned tenant-only `AccessPolicy`, explicit `can_read`, named-operation `authorize`, conservative creation-basis label combination, run-scoped capability issuance and fail-closed missing-context behavior in `src/fyralis/access/`.
3. Apply the table families and constraints from Section 8 in dependency order.
4. Configure application roles with no canonical `UPDATE` or `DELETE` permission.
5. Add RLS that fails closed without explicit tenant context.
6. Add immutable-row defense triggers where database enforcement is reliable.
7. Add transactional, restartable forward migrations and schema snapshots.
8. Provide one disposable database/schema per lane and one fresh-database fixture per test.
9. Add query timeout, cancellation and connection cleanup behavior.

**Required tests:**

- migrate empty database;
- upgrade every released schema fixture;
- interrupted migration restart;
- schema checksum/drift detection;
- RLS with unset/wrong tenant;
- deny-by-default authorization for every privileged operation plus capability tamper, expiry, wrong-run and wrong-operation cases;
- immutable-row attempts;
- tenant-aware foreign-key violations;
- transaction rollback; and
- concurrent connection/cancellation cleanup.

**Exit criteria:** the exact schema migrates and passes access/immutability constraints on real PostgreSQL; SQLite or an in-memory substitute is not accepted as persistence proof.

Schema rollback means rolling the application back only while it remains forward-schema compatible, applying a reviewed corrective forward migration, or restoring a verified backup. Agents do not invent destructive down migrations against canonical history.

**Dependencies:** WP1.

### WP3 — Build the Connector SDK and synthetic reference connector

**Objective:** prove normalization, delivery, checkpoint and recovery semantics without tying the core to a provider.

**Owns:** `src/fyralis/connectors/sdk/`, `connectors/synthetic/`, connector runtime tables, source-policy fixtures and adapter contract tests.

**Tasks:**

1. Define `RawEnvelope`, self-contained `EvidenceCandidate`, source instance, revision identity/order, patch reconstruction, optional versioned structured scalar facet, cursor, watermark, topology, access and delivery contracts.
2. Implement pure normalization with no storage or semantic calls.
3. Implement at-least-once delivery idempotency, durable per-item batch progress, cursor progression only after Evidence receipts, backfill, retry and dead-letter flow.
4. Build a deterministic synthetic connector supporting messages, structured state changes, edits, deletions, out-of-order revisions, gaps and recovery.
5. Implement connector health/source-coverage reporting through immutable access-filtered `SourceCoverageSnapshot` records.
6. Emit only normalized candidates to the Evidence port.

**Required tests:** the Connector tests from Section 11.2 plus property-generated duplicate/reorder streams and crashes before append, between batch items, and after append before checkpoint advancement.

**Exit criteria:** N1 passes and the synthetic connector can replay an identical source history from scratch.

**Dependencies:** WP1; table application through WP2 for persistence tests.

### WP4 — Implement the immutable Evidence Ledger

**Objective:** create the permanent source-of-reality boundary before any semantic code.

**Owns:** `src/fyralis/evidence/`, Evidence SQL implementation and Evidence conformance suites.

**Tasks:**

1. Implement candidate validation, stable-payload digesting, content hashing and append idempotency.
2. Preserve source item/revision lineage without mutating prior Evidence and implement the typed source-head capability/order/conflict/gap plus authorized resolution rules from Section 8.1.
3. Support late/out-of-order predecessors and explicit deletion/correction/tombstone/retraction kinds.
4. Expose exact record, revision-set and topology-aware source-context reads.
5. Return a stable append receipt indicating new, duplicate or revision impact.
6. Insert the one exclusively routed Evidence outbox record atomically with a newly committed revision; consumers never schedule both assimilation and reconciliation for one arrival and never call semantic code inside the Evidence transaction.
7. Enforce tenant/access policy on all reads.

**Required tests:** the Evidence and Evidence-transaction matrices from Section 11, real-PostgreSQL duplicate/head races, stable-payload conflict, gap/conflict disposition, downstream-failure survival and source-context pagination.

**Exit criteria:** N2 passes; repeated delivery cannot duplicate or overwrite Evidence, and every semantic failure leaves it queryable.

**Dependencies:** WP2 and WP3 contracts.

### WP5 — Implement the Object Registry and Resolver

**Objective:** establish stable identity independently from semantic state.

**Owns:** `src/fyralis/objects/`, Object tables, resolver policies and conformance suites.

**Tasks:**

1. Implement seeded/admin registration and versioned connector-authorized creation.
2. Implement unique source-ref resolution and normalized alias candidate lookup.
3. Return explicit ambiguity and unresolved mentions.
4. Add a pluggable bounded contextual resolver behind the same port; ship a deterministic scripted implementation first.
5. Persist one append-only Evidence-to-Object decision chain per stable mention/author slot with binding sequence, referenced cutoffs, exact creating run/attempt, outcome, method and resolver version; derive selected-as-of without a mutable pointer.
6. Implement create-once payload-conflict behavior plus authorized expected-current `correct_binding`, one-successor CAS, durable mutation receipt and transactional binding-reconciliation outbox.
7. Keep new resolver versions shadow-only until an explicit correction; never silently re-resolve historical Evidence.
8. Implement append-only explicit merge, merge-root resolution and cycle prevention.
9. Expose pure `ObjectGrounder.ground(GroundingRequest) -> GroundingResult`, matching generated Proposition text only against issued session Objects and exact aliases; it reports matches/ambiguities/unknowns and never decides whether a plan is valid.

**Required tests:** the Object and Object-transaction tests from Section 11, Unicode/case/whitespace normalization, ambiguous aliases, initial-binding and correction concurrency, command replay/conflict/acknowledgement recovery, selected-as-of reconstruction, resolver upgrade shadowing, correction outbox recovery, merge chains, historical link preservation, pure grounding fixtures, provider-free contextual fixtures and cross-tenant isolation.

**Exit criteria:** N3 passes; ambiguous identity never becomes an invented Object or binding.

**Dependencies:** WP2 and WP4 public contracts.

### WP6 — Implement Canonical Semantic Memory

**Objective:** provide one append-only semantic ledger whose behavior is independent of prompts and retrieval implementations.

**Owns:** `src/fyralis/memory/`, memory tables, pure reference ledger, PostgreSQL adapter, canonical readers and writer conformance suite.

**Tasks:**

1. Build an in-memory reference state machine from the frozen action semantics.
2. Implement current, recorded-as-of history, provenance closure, Object query, exact duplicate and revision-impact reads.
3. Implement PostgreSQL storage matching the same conformance suite.
4. Implement `remember`, `support`, `replace` and `retire` row plans exactly.
5. Enforce source-kind provenance roles and creation-basis flags.
6. Enforce immutable currentness, one successor, no reactivation and retirement rules.
7. Implement atomic commit receipts, action-to-record mapping, semantic watermark and outbox.
8. Add deterministic rebuild/read proof after deleting every derived index.

**Required tests:** the Semantic Memory and database failure matrices in Section 11, randomized valid/invalid action sequences, reference-versus-PostgreSQL differential tests and access/RLS tests.

**Exit criteria:** the pure reference and PostgreSQL implementations produce identical canonical snapshots and digests for every gold action trace.

**Dependencies:** WP1, WP2, WP4 and WP5 contracts. It can develop against fixture IDs before WP4/WP5 implementations finish.

### WP7 — Implement the durable Run Journal

**Objective:** make deliberation inspectable, bounded, restartable and exactly replayable without treating working memory as company memory.

**Owns:** `src/fyralis/runs/`, run tables, budget ledger, handle exposure and transition tests.

**Tasks:**

1. Implement logical run keys, attempt records and begin-or-resume behavior.
2. Implement the state machine in Section 10 with optimistic transition versions.
3. Allocate opaque run-local handles and persist digest-bound run capability manifests issued by AccessPolicy.
4. Track model/search/action/row/byte/token/latency/cost budgets.
5. Persist normalized provider-visible inputs, searches, responses, errors and final plan under retention policy.
6. Capture all component versions, attempt watermarks, frozen retrieval-environment snapshot and digests required for audit and replay.
7. Recover terminal memory state from a memory commit receipt after acknowledgement loss.
8. Add kill-switch and provider-authority checkpoints before every external call.

**Required tests:** the Run Journal tests from Section 11.2, transition property tests, crash at every boundary, frozen replay, indeterminate transport, capability tamper/expiry, concurrent-watermark isolation, contention/rebase cap and content-redaction snapshots.

**Exit criteria:** a resumed run produces the same next request or a typed fail-closed outcome. Exactly-once canonical effects are guaranteed. Exactly-once provider execution is claimed only when the provider supplies a proved idempotency/status contract; otherwise an indeterminate send is recorded and fails closed without an automatic second invocation.

**Dependencies:** WP1 and WP2; memory-receipt integration with WP6.

### WP8 — Implement Bootstrap and Retrieval

**Objective:** make context selection deterministic, access-safe, measurable and independently replaceable.

**Owns:** `src/fyralis/retrieval/`, retrieval configuration, query adapters, context renderer and conformance/evaluation cases.

**Tasks:**

1. Implement the exact Bootstrap algorithm and budget from Section 9.
2. Implement Object, intersection, lexical, source-local, time, revision and history lanes.
3. Implement deterministic deduplication, priority, tie-breaks and canonical watermarking.
4. Canonically rehydrate every candidate and its visible Evidence closure.
5. Format stable model-facing `ContextBundle` and per-question plus merged `SearchBatchResult` records with authority metadata on every Evidence item.
6. Report source coverage, connector/index health and truncation only from the attempt's frozen retrieval-environment snapshot.
7. Expose a candidate-search backend port; ship canonical PostgreSQL lexical search as the selected baseline.
8. Build optional vector support only after the baseline ablation gate authorizes it.

**Required tests:** the Retrieval matrix from Section 11.2, one/two-question round allocation, cross-round deduplication, exact ordering snapshots, counterfactual required-context tests, alternate-state/perspective recall, authority metadata completeness, hidden-record noninterference, stale/deleted candidate handling and benchmark-sized query plans.

**Exit criteria:** deterministic retrieval returns the same authorized portfolio for the same snapshot/configuration and passes the required-context recall gate.

**Dependencies:** public readers from WP4–WP6 and access from WP2. It can develop earlier against conformance fakes.

### WP8A — Implement rebuildable projections and candidate backends

**Objective:** allow search/index experiments without creating a second truth store or weakening fresh-read correctness.

**Owns:** `src/fyralis/projections/`, projection tables, watermarks, outbox consumers, rebuild command and backend conformance tests.

**Tasks:**

1. Consume Evidence and memory outboxes idempotently.
2. Build derived search documents and Object/source/time routing facets.
3. Track canonical and projection watermarks per tenant.
4. Implement catch-up, full rebuild, atomic build switch, bounded query-generation pinning and safe deletion.
5. Return candidate handles and score metadata only.
6. Require WP8 canonical rehydration before any candidate reaches a model or answer.
7. Keep the PostgreSQL canonical-search implementation as the fallback baseline when a derived backend is stale or disabled; report that coverage change explicitly.
8. Add vector/alternate backends only behind the frozen candidate port and ablation gate.

**Required tests:** outbox duplicate/reorder, crash/restart, watermark monotonicity, stale candidate rejection, generation pin across catch-up/build switch, unavailable-pin fail-closed behavior, deletion/rebuild digest equality, hidden-record noninterference and backend conformance.

**Exit criteria:** destroying every projection leaves canonical queries correct; rebuilding reproduces the same candidate document digest, and stale projections cannot masquerade as fresh truth.

**Dependencies:** WP4, WP6 and WP8's candidate port. It is not required for N5; it must be included before N12.

### WP9 — Implement Model Gateway and Semantic Protocol

**Objective:** isolate provider transport from semantic behavior and freeze the precise model-facing contract.

**Owns:** `src/fyralis/model_gateway/`, `semantic_protocol/`, prompt resources, strict decoder, scripted gateway and semantic microcases.

**Tasks:**

1. Implement provider-independent request/result transport with zero automatic semantic retries.
2. Implement versioned prompt rendering with untrusted Evidence delimiters.
3. Include atomicity, source-kind, authority, time, duplicate, search, action and abstention rules.
4. Implement the strict response envelopes and action schemas.
5. Capture requested/effective model identity, controls, tokens, latency, cost and physical attempts.
6. Implement the contract-perfect scripted gateway that sees only model-visible context.
7. Freeze the live-provider adapter extension contract and keep every concrete live adapter absent from core composition.
8. Freeze prompt examples separately from development and sealed evaluation cases.

**Required tests:** the Model/Semantic Protocol matrix from Section 11.2, prompt snapshots, injection cases, tool-order/property tests, no-live-adapter core proof and all prompt-example cases.

**Exit criteria:** the scripted model satisfies the transport/protocol contract, core composition contains no concrete live adapter, and default CI proves zero external model-provider attempts.

**Dependencies:** WP0 and WP1; may proceed in parallel with storage WPs.

### WP9A — Implement the explicitly selected live-model adapter

**Objective:** add only the provider transport needed for an authorized N7A, WP14A or WP18 run without coupling provider details to semantic protocol or core storage.

**Owns:** one isolated `src/fyralis/model_gateway/providers/<provider>/` package, provider configuration schema, recorded fixtures, sandbox contract tests and adapter receipt.

**Tasks:**

1. Require an explicit provider/model selection and authority; no default provider is inferred by an implementer.
2. Map frozen `ModelRequest` bytes and strict structured-response settings to the provider API without changing the semantic prompt or action schema.
3. Capture requested/effective model identity, provider request ID, token/cost/latency data and raw-response digest under retention policy.
4. Declare and test whether provider idempotency keys or status lookup exist. On an indeterminate send, retry only when that exact proved contract makes it safe; otherwise fail closed.
5. Implement timeout, cancellation, rate-limit handling, redaction, provider kill switch and explicit call/cost reservation.
6. Keep credentials and network tests outside default CI; use replayed protocol fixtures for ordinary conformance and a separately authorized sandbox smoke.

**Required tests:** WP9 gateway conformance, request/response golden fixtures, effective-model mismatch, structured-output rejection, timeout/cancellation, rate limit, indeterminate transport with and without idempotency, credential/log redaction, kill switch, cost cap and disabled-by-default composition.

**Exit criteria:** one immutable `model_adapter_implemented` receipt binds provider/model, adapter bytes, contract/config digests and sandbox evidence. It does not qualify semantic quality.

**Dependencies:** WP9 and explicit provider authority. N7A, WP14A and WP18 require this receipt; WP17 does not.

### WP10 — Implement the Memory Editor

**Objective:** translate untrusted final actions into a fully deterministic, executable and stale-safe MutationPlan.

**Owns:** `src/fyralis/editing/`, Validator, Object grounder, Binder, plan digest and conformance/property suites.

**Tasks:**

1. Implement the ordered validation pipeline in Section 10.3.
2. Validate every reference and requested effect against the issued Run capability manifest.
3. Enforce action conflicts, minimal sufficient basis, eight-handle over-budget behavior, source-kind roles, same-kind replacement, current target, duplicate and batch rules.
4. Consume WP5's pure `GroundingResult` and alone decide whether ambiguity/unknown policy makes the plan valid, without permitting model-created Objects.
5. Detect cycles, second successor, invalid retirement and every exact snapshot/policy stale condition.
6. Generate stable repair diagnostics that contain no hidden information.
7. Bind canonical IDs deterministically from run/action keys.
8. Produce a complete MutationPlan—including reconciliation target accounts when present—with expected watermarks, access label, exact rows and plan digest.
9. Never change model meaning, kind or target during binding.

**Required tests:** the Editor matrix from Section 11.2, property-generated malformed plans, differential row-plan snapshots and stale/concurrency cases.

**Exit criteria:** every valid plan yields one exact MutationPlan, every invalid plan yields a stable diagnostic, and no semantic decision is hidden inside the Binder.

**Dependencies:** contracts from WP0/WP1 and public ports from WP4–WP7. It can develop against conformance fakes.

### WP11 — Assemble the Assimilation Coordinator

**Objective:** compose the real selected path without absorbing component behavior into a god orchestrator.

**Owns:** `src/fyralis/assimilation/`, sequencing logic, use-case outcomes and direct/adaptive vertical tests.

**Tasks:**

1. Confirm trigger Evidence is durable and begin or resume its logical run.
2. Resolve Objects, freeze canonical watermarks, AccessPolicy, `SourceCoverageSnapshot`, selected projection status, evaluation clock and capabilities into one `RetrievalEnvironmentSnapshot`, then construct Bootstrap only from that attempt snapshot.
3. Invoke the Semantic Reasoner under the aggregate budget.
4. Execute authorized one/two-question Search batches through the Retriever and append per-question and merged results to the same Run Journal.
5. Freeze exactly one terminal plan or safe no-write outcome.
6. Invoke Editor validation, optional one-turn structural correction, binding and Semantic Ledger commit; a reconciliation `no_change` still binds and commits its target-account-only plan.
7. Recover semantic/Object staleness through the fair tenant queue by ending the attempt, rebuilding context and starting a new attempt under the same logical run, capped at two rebases; policy/configuration change creates a linked new logical run.
8. Recover lost commit acknowledgement from the immutable commit receipt.
9. Schedule projection/outbox work and reconciliation without embedding their implementations.
10. Emit typed product outcomes and operational metrics.

**Required tests:** all Assimilation tests in Section 11.2, N4–N8, crash injection, timeout/cancellation, stale plan, access revocation, provider kill switch, zero intermediate writes and exact replay.

**Exit criteria:** a simple signal is a one-turn path, an adaptive signal cannot exceed frozen budgets, and every failure leaves either no semantic commit or one complete idempotent commit.

**Dependencies:** WP4, WP5, WP6, WP7, WP8, WP9 and WP10. WP9A is not a core dependency.

### WP12 — Implement Reconciliation

**Objective:** repair semantic memory when immutable source history advances or a selected Evidence-Object binding is explicitly corrected, using the same semantic and write path.

**Owns:** `src/fyralis/reconciliation/`, typed correction scheduler, impact-set builder, coverage reader and reconciliation biographies.

**Tasks:**

1. Consume Evidence revision/tombstone and selected-binding-correction signals idempotently through one discriminated transition contract.
2. Accept only the Evidence Ledger's exclusive `reconcile` route after a valid source-head advance or the Object Registry's single correction outbox route after an authorized expected-current binding correction; conflict/gap, historical and shadow-resolver results cannot silently enter this path.
3. After obtaining the tenant semantic lease, coalesce from the last reconciled source head or binding decision through the selected current decision and durably freeze the union of unfinished/direct targets separately from contextual neighbors.
4. Run exactly one idempotent new-head or rebound-Evidence admission page, mark any direct targets it changes from action receipts, then page the remainder deterministically in groups of at most eight.
5. Invoke WP11 in `reconcile` mode with admission or review-page-scoped capabilities and the coalesced transition/page-target/context bootstrap; require each review page's terminal plan or metadata to account for every page target and recheck the expected latest source head or selected binding at commit.
6. Preserve independent support and source-versus-synthesis distinctions.
7. Record unchanged review reasons in the Run Journal, not as canonical beliefs.
8. Enforce the effective-basis postcondition: attach a meaning-preserving new head, cite independent effective support, replace, retire, or leave the page unresolved.
9. On a newer source head or selected binding, mark the unfinished job superseded-pending and carry its remaining targets into a new coalesced job; advance the applicable rebuildable reconciliation checkpoint only after full completion.
10. Bound contextual traversal and keep the job incomplete on any pending, failed or unresolved page rather than guessing or partially claiming success.

**Required tests:** the Reconciliation matrix from Section 11.2 and biographies covering source edits, zero-target admission, deletion, retraction, obsolete sole support, meaning-preserving revision attachment, independent support, current successor, binding correction that preserves/changes grounding, correction during an active run/page, more-than-sixteen-target paging, head/decision advance before target freeze, three-decision coalescing, partial restart and replay.

**Exit criteria:** N9 passes; reconciliation changes only justified memory, never mutates history and never invents an inverse.

**Dependencies:** WP4, WP5, WP6, WP8 and WP11.

### WP13 — Implement Grounded Question Answering

**Objective:** answer current, perspective, recorded-history, change and explanation questions with Evidence receipts and qualified uncertainty.

**Owns:** `src/fyralis/answering/`, answer prompt/schema, citation validator and QA suites.

**Tasks:**

1. Resolve question Objects under the same access context.
2. Reuse Bootstrap/Retrieval behind a QA-specific budget and read-only capability.
3. Implement the answer response schema with typed segments and citations.
4. Structurally validate that every factual segment has issued, visible, accessible support handles and valid lifecycle/provenance closure; do not claim deterministic semantic entailment.
5. Rehydrate Proposition citations to Evidence and preserve source/synthesis/perspective qualifiers.
6. Surface conflict, missing context and connector coverage.
7. Require a same-snapshot ReconciliationCoverage receipt for current answers, fail closed if it is missing/mismatched, and render source-revision or binding-correction pending state only through the trusted coverage segment.
8. Reconstruct recorded-as-of semantic state while explicitly limiting world-valid-time claims.
9. Prove the service has no Semantic Ledger write dependency.

**Required tests:** the Grounded Answering matrix from Section 11.2, N10, structural citation tests, evaluation-only semantic-support cases, absence and access cases, prompt injection and zero-write database snapshots.

**Exit criteria:** every material factual segment carries visible support and passes the evaluation semantic-support gate, conflicts are not flattened, absence is coverage-qualified and QA cannot mutate company memory.

**Dependencies:** WP5, WP6, WP7, WP8 and WP9 public ports plus WP12's ReconciliationCoverageReader for product-current release. It may develop in parallel against frozen context/coverage fixtures before WP12 integration.

### WP14 — Build Evaluation, simulator and baselines

**Objective:** make the semantic thesis, failure attribution and regression bar executable rather than subjective.

**Owns:** `src/fyralis/evaluation/`, `evaluation/`, independent oracle, simulator, baselines, metrics, shrinker and receipts.

**Tasks:**

1. Implement a scenario DSL separating latent world truth, actor perceptions, source emissions, model-visible Evidence and expected evidence-bounded memory.
2. Complete 240 microcases:
   - 40 atomicity/durable-admission cases;
   - 40 source-claim/synthesis/authority cases;
   - 30 duplicate/support/no-change cases;
   - 45 replace/retire/currentness cases;
   - 35 time/revision/retraction/late-arrival cases;
   - 25 retrieval/counterevidence/absence cases; and
   - 25 QA/access/ambiguity/injection cases.
3. Keep 40 prompt examples and a 40-case open development/canary partition (20 development, 20 canary) disjoint from 160 sealed qualification cases. WP0 freezes population targets, custody/schema and partition rules only. After N8 contracts are accepted, the independent evaluation owner materializes and seals the semantic/effect population; after N10 contracts are accepted, it materializes and seals the QA population. Every sealed manifest freezes exact case, Evidence-event, question and expected-applicable-metric counts before any candidate result.
4. Build 40 human-adjudicated multi-step biographies covering persistent identities, disagreements, reversals, source edits, sole/independent support, conflicts, late Evidence, repeated state, ambiguity, connector gaps and access-separated views. The 24 development/canary biographies may be authored early; the independent evaluation owner materializes and seals the 16 qualification biographies only after N10 contracts are accepted and before candidate results exist.
5. Build deterministic `Company90` with approximately 30 employees, 100 customers, five projects, 90 days and roughly 10,000 Evidence items, with disjoint development and sealed seed families.
6. Build `CompanyYear` with at least 50,000 Evidence items, persistent actors and long causal arcs, with disjoint development and sealed seed families; freeze one exact sealed seed/world and its complete checkpoint/question set for each simulator in a signed `ScaledProviderFreeManifest` used by WP17 only.
7. Add independent vividness gates for persistent relations, distinct voices, causal depth, source diversity, corrections and long-horizon continuity.
8. Implement Raw Evidence RAG and rolling-summary baselines with the same answer model, access view and answer-context budget.
9. Freeze both baseline protocols before sealed evaluation, including Raw-RAG retrieval, rolling-summary update prompt/size/call budget, development-only tuning budget, answer budget and total ingestion/QA cost accounting.
10. Implement fault injection, oracle substitution, first-divergence traces, case shrinking and metamorphic variants.
11. Score governed effects rather than exact generated prose through an executable effect-equivalence contract.
12. Enforce corpus lifecycle: once any sealed result is revealed, every behavior-affecting model, prompt, protocol, retrieval, resolver, authority, budget or pipeline change retires that sealed corpus version for qualification and requires a newly sealed version. Development/canary data may be reused only with an explicit nonqualification label.
13. Implement blind custody: an independent evaluation owner stores sealed Evidence and oracle artifacts in separate namespaces, executes scripted or live candidates without exposing oracle labels/plans, and returns only signed aggregate receipts unless a failure-unsealing decision retires that corpus version.

**WP14D-A early-assay milestone:** before optional N7A, complete the scenario DSL, runtime/oracle isolation, effect-equivalence matcher, six frozen open development cases, deterministic scripted controls, exact logical/physical call and cost accounting, zero-write/capability checks and first-divergence receipts. This milestone uses no sealed case, QA metric, external connector, baseline or model judge and cannot qualify anything.

**WP14D-B development-evaluator milestone:** before WP14A, extend WP14D-A with six additional open cases for twelve total, QA effect scoring, blinded-review/adjudication, reviewer calibration and the complete development-canary receipt flow. Company90, CompanyYear, sealed corpora and baseline comparison are not required for WP14D-B; they remain mandatory for full WP14/WP17.

**BaselineFairnessVector:** all three systems receive the same corpus digest and cutoff, question IDs/order, principal/access view, frozen source-coverage environment, selected answer model/adapter and decoding controls, maximum two answer-model calls, 12,000-token answer input cap and 2,000-token output cap. Retrieval/storage representations and ingestion/update procedures are the systems being compared and may differ. Their ingestion/update model calls, tokens, compute, latency, storage and money are therefore not called “equal”; they are measured separately from QA and reported with total-cost/quality Pareto results. Each system receives the same `TuningExposureManifest` digest containing every prompt example and every development/canary microcase, biography, simulator seed/trajectory, N7A/WP14A case and result actually revealed or used to tune any compared system. An asset absent from that common manifest cannot tune one system; unused development assets are explicitly listed as unexposed. At most three documented protocol revisions per system are allowed after the latest exposure. Sealed cases, biographies and seed families never tune any system. A machine-readable vector and per-run conformance report are mandatory; “equal budget” without this vector is not a valid claim.

**Effect-equivalence contract:**

- Kind, action type, target, basis Evidence, Object set, access, lifecycle, supersession and retirement match exactly.
- Each gold case defines evaluator-only semantic keys for subject, perspective/source, polarity, modality, temporal scope, uncertainty and core claim plus permitted effect-equivalence sets and prohibited claims. These keys are never imported by runtime.
- Meaning comparison first uses normalized exact text and corpus-versioned, human-approved paraphrase-equivalence fixtures.
- No model judge is load-bearing for a v1 gate. Remaining free-text cases go directly to two blinded human reviewers who see only the authorized candidate, gold meaning specification and frozen rubric. Reviewers must first score at least 0.90 agreement on the disjoint 100-pair calibration set.
- Reviewer disagreement goes to a third blinded adjudicator. A missing review, unresolved adjudication or rubric violation counts as `different`/failure rather than disappearing from the denominator. An optional local or model judge may be reported only as nongating analysis, cannot change any receipt, runs outside the qualification namespace and requires its own explicit authority/call-cost receipt if it invokes an external provider.
- QA segments use the same process, while citation handle, visibility, perspective and lifecycle fields remain exact.
- Rubric, calibration, reviewer/adjudicator decisions and corpus digests are recorded. Review tooling is evaluation-only and has no runtime write, retrieval or validation authority.

**Metrics:**

- action precision/recall/F1 by operation;
- atomic split/merge errors;
- source-claim/synthesis accuracy;
- unsupported synthesis;
- duplicate rate;
- current-set and historical reconstruction F1;
- correction recovery and unsupported-belief survival;
- retrieval and counterevidence recall;
- access leak count;
- QA precision, perspective/history accuracy and citation completeness;
- absence overclaim;
- search/model budget compliance;
- repeatability and replay digest equality; and
- calls, tokens, latency and cost.

**Required tests:** oracle/runtime physical separation, hidden-label access denial, deterministic seeds, planted-failure localization, known paraphrase/non-paraphrase fixtures, reviewer calibration/disagreement/adjudication, missing-review failure, blind-custody aggregate-only output, metamorphic equivalence, baseline fairness-vector and tuning-exposure conformance, quality-cost Pareto reporting, corpus digest checks and reviewer agreement records.

**Exit criteria:** the evaluator correctly localizes planted defects and cannot influence runtime; Company90, CompanyYear and both baselines are reproducible from frozen seeds and corpora.

**Dependencies:** WP0/WP1 for scaffolding; final system evaluation depends on WP11–WP13.

### WP14A — Run a capped thesis canary before external breadth

**Objective:** run the complete open-development thesis canary after N10 is provider-free proven, including full QA behavior, before connector qualification or pilot-only infrastructure. N7A may have provided earlier directional evidence but never replaces this stronger gate for model/QA claims.

**Entry conditions:** required N0–N10 plus N5R pass on exact bytes; WP14D-B, the effect matcher and twelve diverse open canary cases are frozen; no sealed case is opened; and an explicit authority records provider/model/prompt, maximum 96 physical calls, retry rule, cost cap, artifact namespace and immediate stop rules. If N7A failed, behavior-affecting protocol/retrieval bytes must have changed and the affected provider-free receipts must have rerun; an unchanged failed N7A candidate cannot enter WP14A. `early_thesis_assay_not_authorized` is not a blocker.

**Execution:**

1. Compose the exact N10+WP9A canary artifact and rerun required N0–N10 plus N5R provider-free with the selected adapter kill-switched; bind that smoke receipt before enabling calls.
2. Use a disposable evaluation database and principal-visible committed records only; never write to a production or pilot canonical ledger.
3. Run the real semantic model on oracle-selected context drawn only from committed principal-visible records, serialized through the exact runtime handles/authority schema under the same watermarks and token budget, with no hidden labels, for all twelve cases.
4. If that stage passes, run the same cases with real Retrieval; use the scripted-model result as the retrieval control.
5. Include at least two correction, two source-perspective, two synthesis/authority, two duplicate/no-change, two search, and two ambiguity/abstention cases.
6. Record governed effects, structural catastrophes, calls, tokens, latency, cost and first divergence. Do not tune or qualify against sealed data.

**Canary gate:** zero access, wrong-target, partial-write or invented-Object catastrophes; at least 0.80 governed-effect macro-F1 with gold context; and no more than a 0.10 absolute drop when substituting real Retrieval. A miss is evidence to repair the narrow protocol/retrieval and rerun provider-free gates. It blocks WP15 external connector breadth, but it does not erase a valid provider-free core receipt or authorize architectural expansion.

**Exit criteria:** immutable `thesis_canary_passed`, `thesis_canary_failed`, or `not_authorized` receipt. A pass permits all three separately approved connector implementation lanes and is required before connector qualification; it remains development evidence, not `real_model_qualified` and not a baseline-comparison result.

**Dependencies:** N10, mandatory N5R, WP9A, completed WP14D-B and explicit external-provider authority. N7A is optional.

### WP15 — Implement and certify real source connectors

**Objective:** add source breadth without allowing provider code to alter semantic architecture.

**Owns:** one isolated package, fixture family, cursor tables and qualification receipt per connector.

**Named product-v1 source bundle:** exactly Slack, Jira Cloud and GitHub. Each remains an independent extension. Email, CRM and Docs use the same SDK but require a named provider and a new bundle decision; choosing Gmail, HubSpot or Notion is not implied by this plan.

After a passed N7A, the authority may select exactly one connector for transport/fixture implementation; the other two remain draft. If N7A was not run or did not pass, all real-connector implementation waits for WP14A. After WP14A passes, all three disjoint connector lanes may proceed. Sandbox qualification, N11 connector certification and any `connector_qualified` status always require a passed WP14A and the complete N10/N11 core dependencies.

**Tasks for each connector:**

1. Implement authentication and least-privilege scopes.
2. Implement webhook/poll transport, pagination, backfill and stable cursor.
3. Normalize author, occurrence time, source-native identity, revision, content, topology, locator and access label.
4. Handle edits, deletes, tombstones and out-of-order delivery honestly.
5. Implement rate limits, retries, gap detection, dead letters and resume.
6. Publish a domain-scoped source-authority profile and known limitations.
7. Run connector fixtures, sandbox integration and the N11 end-to-end slice.
8. Prove restart/backfill does not duplicate Evidence or semantics.

**Required tests:** all Connector tests from Section 11.2 plus provider sandbox fixtures, credential-redaction, scope audit, long backfill, live update, edit/delete and outage recovery.

**Exit criteria:** each connector receives its own `connector_qualified` receipt; one connector's pass never qualifies another. To emit `product_v1_source_complete`, assemble all three on one exact core/bundle artifact, rerun required provider-free N0–N12 plus N5R and N11 for Slack, Jira Cloud and GitHub, and bind the artifact/config and three child receipts in one composed bundle receipt.

**Dependencies:** one pre-WP14A connector implementation requires WP3/WP4, passed N7A and an explicit single-connector authority decision; bundle implementation requires passed WP14A. Connector qualification requires WP11, N10, passed WP14A and explicit provider configuration/credentials for live sandbox tests. A failed N7A blocks implementation breadth until a behavior-changing repair, affected provider-free rerun and a fresh N7A or WP14A pass.

### WP16 — Build product surfaces and operations

**Objective:** make the integrated system easy to run, inspect, stop, recover and operate without leaking component internals.

**Owns:** `api/`, `worker/`, `operations/`, composition wiring, local deployment, observability and runbooks.

**Tasks:**

1. Add thin authenticated and operation-authorized endpoints/commands for ingest, process, ask, inspect Evidence/provenance/history, resolve a source-head conflict, administer Objects, correct a selected binding, replay/reconcile and health; privileged calls must present the exact scoped capability issued by WP2.
2. Add workers for connector delivery, assimilation, reconciliation and outbox/projection consumption.
3. Add structured traces across connector -> Evidence -> Objects -> Bootstrap -> model/search -> validation/binding -> commit -> QA.
4. Redact logs and artifacts under source/access policy.
5. Add metrics for lag, gaps, dedupe, unresolved Objects, retrieval truncation/recall, action mix, duplicates, invalid plans, searches, locks, rollback, current-head conflict, answer grounding, tokens, latency and cost.
6. Add connector pause/resume, provider/assimilation kill switches, read-only mode, dead-letter replay, projection rebuild and per-tenant limits.
7. Add database backup, restore, forward-migration, application rollback/roll-forward and disaster-recovery commands; no generic destructive schema-down command is exposed.
8. Make `make dev` start PostgreSQL, API and workers with the synthetic connector and scripted model.
9. Write developer, operator, incident, restore, migration and connector-gap runbooks.

**Required tests:** endpoint/CLI contract tests, authentication, the complete privileged-operation denial matrix, capability tamper/expiry/wrong-operation, no-SQL handlers, graceful shutdown, crash/restart, log redaction, metrics, backup/restore, migration rollback strategy, kill switches and one-command clean-start smoke.

**Exit criteria:** a new developer can start, exercise, inspect and stop the complete synthetic system using documented commands, and an operator can recover every named failure without editing canonical rows.

**Dependencies:** WP8A and WP11–WP13; connector-specific extension surfaces integrate with WP15 but are not required for the synthetic core surface.

### WP17 — Prove one clean provider-free release

**Objective:** establish that every required core component is composed through one authoritative runtime on the exact release bytes. Any separately claimed extension must carry its own compatible composed receipt; its mere presence in the repository does not make it a core dependency.

**Owns:** release candidate, complete proof orchestration, manifests, receipts and cleanup.

**Tasks:**

1. Run required N0–N12 in order with N5R inserted immediately after N5, and stop at the first failure. N7A is separately reported if it ran and is never required for this provider-free release.
2. Run the complete unit, property, mutation, contract, PostgreSQL, RLS, fault, recovery, migration, architecture and system suites.
3. Run the 80 open prompt/development/canary microcases and 24 open biographies directly, then run all 160 sealed microcases and all 16 sealed biographies through the blind-custody harness with contract-perfect scripted semantic and answer models.
4. Run every checkpoint, question and metamorphic variant in the signed `ScaledProviderFreeManifest` for its exact sealed Company90 and CompanyYear worlds.
5. Run the full oracle-substitution matrix:
   - gold plans + real Editor/writer;
   - real retrieval + scripted model;
   - gold context + selected real model only later in WP18;
   - real retrieval + selected real model only later in WP18.
6. Dry-run Raw Evidence RAG and rolling-summary baseline pipelines with a scripted answer model under the frozen `BaselineFairnessVector`. This validates composition and answer-phase conformance but makes no comparative quality claim until WP18 uses the frozen real answer model.
7. Validate the synthetic connector and every real connector separately claimed qualified; absence of an optional real-connector receipt is never hidden inside the core status.
8. Run format, lint, strict types, architecture and full repository suite.
9. Remove test-only shortcuts from authoritative wiring and scan for inactive duplicate runtimes.
10. Produce a clean-snapshot release receipt binding source, contract, migration, config, prompt, retrieval, corpus and artifact digests.
11. Invoke the signed `SealedQualificationManifest` and `ScaledProviderFreeManifest` only on the final candidate. The custody harness exposes no case-level oracle, expected plan or failure detail and issues only aggregate signed pass/fail receipts. If failure detail is unsealed, retire the affected manifest version; if behavior-affecting bytes change after any qualification detail is exposed, reseal a disjoint replacement before another attempt. Aggregate-only success for `SealedQualificationManifest` may be reused by WP18 on the unchanged candidate because no labels were exposed; the scaled provider-free manifest is never used to make a live-model qualification claim.

**Hard provider-free gates:**

- 100% deterministic schema/state/action/lifecycle/retry/rollback/access cases;
- N5R reproduces the N5 current Proposition and visible Evidence citation exactly with zero write and no retained readback runtime;
- zero partial writes, cross-tenant leaks, unauthorized handles, stale-target commits or supersession branches;
- exact replay effect digests;
- 100% governed-effect match for scripted microcases and biographies;
- 100% critical counterevidence recall and at least 99% required-context recall in scaled suites;
- zero external model-provider attempts; and
- source-head/binding-decision advance before scheduling, admission-before-review, partially completed pages and restart never expose pending memory as settled QA truth; and
- one clean reproducible release receipt.

**Exit criteria:** status becomes `integrated_provider_free`. This does not qualify a real model or production.

**Dependencies:** WP8A, WP11, WP12, WP13, WP14 and WP16. WP9A, WP14A and WP15 are separately gated extensions.

### WP18 — Qualify the selected real model and prompt

**Objective:** measure semantic behavior only after the complete non-model runtime is proven.

**Entry composition gate:** assemble the exact core+WP9A deployable artifact with the selected provider route present but kill-switched. Rerun the complete WP17 provider-free gates on those exact bytes with zero external model-provider attempts, and issue `model_candidate_composed` binding the original core receipt, adapter receipt, image/tree, migrations, pipeline/model/prompt/config and corpus digests. WP18 may enable only the receipt-declared provider authority/credentials; any behavior-affecting byte or configuration change invalidates composition and requires another provider-free run.

**Entry conditions:** the composed-model receipt passes; provider/model/prompt/corpus configuration and the exact signed `SealedQualificationManifest` digest are frozen; and an explicit authority records the computed three-run physical-call cap, retry policy, maximum cost, artifact namespace and stop rules. Authority may accept the complete manifest or decline the run; it cannot select a smaller qualification subset.

**Required qualification population:** every one of the 160 sealed microcases and 16 sealed biographies, with every Evidence event and QA question named by the manifest, runs in every completed repetition. Let `E` be its exact semantic-occurrence count, `Q` its exact QA-question count, `R` the separately frozen model-resolver call count or zero, and `A` the maximum proved physical attempts per logical call under the selected provider contract. Before run 1, the authority cap must be at least `3 * A * (6E + 8Q + R)`: two real semantic substitutions at at most three calls per occurrence, two real Fyralis QA substitutions at at most two calls per question, both baselines at at most two answer calls per question, and the optional resolver assay. A lower cap means `not_authorized`, not a partial qualification. Every case remains in all metric denominators; missing execution is a failed qualification. Company90 and CompanyYear remain full provider-free scale proofs in WP17; any live-model scaled-world study is a separately named extension and cannot inflate `real_model_qualified`.

For this matrix, **gold context** is an oracle-selected subset drawn only from committed records visible to the case principal at the frozen Evidence/Object/binding/semantic/access snapshot and retrieval environment. It is serialized through the exact runtime `ContextBundle`/handle/authority contract, obeys the same 12,000-token budget and source-coverage limitations, and contains no hidden truth, evaluator semantic keys or latent-world labels. A gold plan or answer may reference only the handles actually issued in that bundle.

**Execution order:**

1. Real model with gold context isolates prompt/model semantic quality.
2. Scripted model with real retrieval reconfirms context sufficiency.
3. Real model with real retrieval proves composition.
4. Repeat the same substitution matrix for QA.
5. If a model-backed contextual Object resolver is proposed, qualify it separately on sealed exact/ambiguous/unknown identity cases with zero invented bindings before selection.
6. Run exactly three total independent sealed repetitions: run 1 first, then runs 2 and 3 only if run 1 clears the stop rules. All metrics and repeat-agreement denominators use those three runs; the authority's call/cost cap covers the worst-case total before run 1 starts.
7. Run Raw Evidence RAG and rolling-summary answers for every manifest QA question under the same `BaselineFairnessVector`; the custody harness performs effect scoring and blinded human adjudication without exposing case-level labels.

**Initial quality gates across sealed runs:**

- action macro-F1 at least 0.90;
- current-set F1 at least 0.95;
- source/perspective/kind accuracy at least 0.98;
- correction recovery at least 0.95;
- active duplicate rate at most 0.02;
- QA factual precision at least 0.95;
- QA historical/perspective accuracy at least 0.90;
- citation completeness exactly 1.00;
- unsupported synthesis at most 0.005 overall and zero in critical authority cases;
- governed-effect agreement across repeats at least 0.90; and
- zero access, prompt-injection, wrong-target, partial-write or absence-overclaim catastrophes.

**Research success comparison:** under frozen, development-tuned protocols and exact `BaselineFairnessVector` conformance, Fyralis should improve weighted QA by at least eight absolute points over the best baseline, improve correction/history/perspective questions by at least fifteen points, and be no worse than two points on simple current facts. Confidence intervals, per-category results, total ingestion/QA costs and quality-cost Pareto fronts are reported; assimilation/update cost is never hidden inside answer cost.

**Stop conditions:**

- stop immediately on authority/access/integrity failure or call/cost cap;
- if gold context + real model fails, repair protocol/prompt/model, not Retrieval;
- if scripted model + real retrieval fails, repair Retrieval, not the prompt;
- after any sealed result is observed, retire that sealed corpus version for qualification after every behavior-affecting model, prompt, protocol, retrieval, resolver, authority, budget or pipeline change; threshold changes also require a new sealed corpus revision;
- do not add semantic primitives merely to obscure a failed baseline comparison; and
- no canary pass silently authorizes another run, production admission or deployment.

**Exit criteria:** status is honestly one of `real_model_failed`, `real_model_observed_not_qualified`, or `real_model_qualified` with an immutable receipt.

**Dependencies:** WP9A, WP17, the composed-model provider-free rerun, and explicit external provider authority.

### WP19 — Pilot and production qualification

**Objective:** prove security, operations and product behavior on governed data before any activation decision.

**Entry composition gate:** assemble the exact deployable artifact, then create one immutable `pilot_candidate_composed` receipt that binds its image/tree digest, the WP17 core release, compatible WP18 model/prompt qualification, WP16 operational configuration, migrations/access policy, and a `connector_qualified` receipt for every source in the pilot manifest. The assembled artifact reruns required N0–N12 plus N5R provider-free, access/authorization and connector N11 smoke before the receipt is issued. The checker rejects mixed contract digests, changed qualified core bytes, expired authority, missing connector coverage or an unqualified selected fallback. Independent receipts are not a pilot candidate until this same-artifact composition passes.

Before stage 1, authority freezes a `PilotQualificationManifest` with expected peak event rate, QA concurrency, live-provider latency cap, monthly and per-unit cost ceilings, connector poll intervals, data-retention policy and the exact measurement window. Missing numeric fields are a failed entry check, not values for an implementer to invent.

**Stages, each requiring a separate decision and prior receipt:**

1. composed pilot-candidate receipt verification;
2. disposable synthetic canonical write proof;
3. approved redacted zero-write shadow;
4. at least 200-case blinded human audit;
5. security and access noninterference review;
6. performance, scale, soak and cost qualification;
7. connector-gap, source-health and backfill exercises;
8. crash, backup/restore, upgrade and rollback exercises;
9. incident response and kill-switch drill;
10. bounded internal pilot;
11. production qualification, deployment and traffic activation as separate approvals.

**Minimum human/shadow bar:** zero severe failures and at least 98% accepted factual precision across a stratified sample. Reviewers see only authorized Evidence and resulting memory/answers, not hidden oracle rationale.

**Minimum operational bars:**

- exercise at twice the manifest's expected peak for at least two hours, with Evidence-append p95 at most 500 ms, non-model canonical-read p95 at most two seconds, no unbounded queue growth, and p95 assimilation lag at most five minutes;
- complete a 72-hour soak with zero data-integrity/access failures, unhandled terminal-job rate at most 0.1%, no resource leak trend and every manifest cost ceiling met;
- detect a connector gap within the greater of five minutes or two configured poll intervals, alert within ten minutes, and backfill to exact Evidence/semantic digests without duplicates;
- achieve RPO 0 for acknowledged Evidence and semantic commits, RTO at most 60 minutes, and byte/digest-equivalent restore and forward-migration/application-rollback drills;
- make provider and assimilation kill switches prevent new governed attempts within 30 seconds, with in-flight attempts failing closed and a complete audit trail;
- acknowledge the incident drill within 15 minutes and contain it within 30 minutes; and
- meet the manifest's explicit live-model QA latency and monetary caps. No average may hide a failed category or tenant.

**Exit criteria:** every human, security and operational bar passes on the composed artifact and every status transition is receipt-backed. Any miss yields `pilot_observed_not_qualified`; `production_qualified`, `deployed` and `traffic_active` are never inferred from implementation or canary success.

**Dependencies:** WP18, connector qualification for every pilot source, and explicit governance/activation authority.

## 15. Stable developer and CI commands

WP1 must make these targets stable so agents do not invent private test workflows:

```text
make setup
make dev
make check
make unit
make contract
make db-test
make package-check PACKAGE=<PWP-ID|FWP-ID|CAWP-ID|IWP-ID>
make package-status
make frontier-check FRONTIER=<CFR-A..CFR-I>
make approval-batch-check
make assertion-owner-check
make dependency-lock-check
make component COMPONENT=<name>
make integration
make slice SLICE=<N0-N12|N5R>
make assay-early              # protected N7A; manual and authority-gated
make biography CASE=<name|all>
make eval-provider-free
make eval-baselines
make eval-real-model          # protected, manual and authority-gated
make security
make load
make disaster-recovery
make release-receipt
```

Every change must pass:

```text
format/lint/strict types
affected unit/property tests
affected port conformance
real PostgreSQL tests when storage is touched
the current narrow integration slice
architecture/import rules
```

Tranche and release merges additionally require fresh/upgrade migrations, failure paths, whole-tree gates and a clean receipt. A skipped mandatory test requires an owner, reason, expiration and explicit nonclaim.

## 16. Proof artifacts

Use immutable, collision-free namespaces:

```text
artifacts/
  frontiers/<frontier_id>/<definition_digest>/<run_id>/
  approval-batches/<batch_id>/<decision_digest>/
  assertions/<owner_package_id>/<implementation_digest>/<run_id>/
  primitives/<package_id>/<definition_digest>/<run_id>/
  functions/<package_id>/<implementation_digest>/<run_id>/
  components/<package_id>/<implementation_digest>/<run_id>/
  dev/<tranche>/<lane>/<git_sha>/<run_id>/
  integration/<slice>/<contract_digest>/<git_sha>/<run_id>/
  development-model/N7A/<candidate_digest>/<run_id>/
  qualification/<suite>/<release_revision>/<run_id>/
  releases/<version>/receipt.json
```

Every receipt records:

- commit, tree and dirty state;
- contract, schema, migration and selected configuration digests;
- model, prompt, semantic protocol, resolver, retriever, tokenizer, source-authority and access-policy versions;
- fixture/corpus digest and random seed;
- database/runtime image versions;
- exact command, timestamps, outcome and first failure;
- model calls/tokens/latency/cost/physical attempts and source-connector network attempts separately;
- child receipt and log hashes; and
- evidence class: scripted, synthetic, provider-backed, shadow, pilot or production.

A mutable `latest` pointer may aid navigation but is never proof. Receipts do not transfer across changed contract, runtime or corpus bytes without an explicit machine-checked equivalence record.

## 17. Critical risks and controls

| Risk | Required control |
|---|---|
| Agents implement different semantic meanings | executable frontier contracts, counterexamples, two-reader review and digest freeze before consumption |
| The complete future is frozen before runtime evidence exists | progressive CFR-A through CFR-I horizon; only active plus immediate successor may lock |
| Human approval becomes the delivery bottleneck | individual critical decisions, bounded mechanical-FWP batch review and lane WIP limits |
| “Extensive tests” duplicate the same assertion at four layers | one stable assertion ID and one exhaustive PWP/FWP/CAWP/IWP owner |
| The semantic thesis is tested only after months of breadth | mandatory N5R readback and optional capped open-case N7A before connector implementation |
| Package isolation becomes a microservice maze | one modular monolith and one composition root |
| A `shared` package becomes a hidden coupling hub | shared value types only; architecture import test |
| Proposition paraphrase explosion | current-candidate retrieval, exact duplicate rejection, semantic corpus and duplicate metric |
| Supersession creates false heads or stale resurrection | linear current-target precondition, watermark CAS and no-reactivation invariant |
| One Evidence mention acquires contradictory Objects | append-only single binding-decision chain, expected-current correction CAS and binding reconciliation |
| Retrieval misses are blamed on the model | scripted-model/real-retrieval substitution and required-context metrics |
| Prompt failures are blamed on storage | gold-context/real-model substitution |
| Restricted Evidence leaks through synthesis or ranking | conservative access derivation and hidden-record noninterference |
| Revision traversal under- or over-retires memory | direct Evidence basis closure, mandatory reconciliation review and biography tests |
| Source connectors acquire semantic behavior | pure normalizer contract and connector conformance |
| Absence is overstated during connector gaps | coverage/watermark contract and answer validator |
| Provider latency holds database locks | no transaction/lock across external calls; final CAS only |
| Retry duplicates canonical state | logical run/action keys and durable commit receipt |
| Working-memory traces become a second truth store | explicit noncanonical status, retention limits and canonical rehydration |
| Derived index failure looks like memory loss | canonical readers, watermarks and rebuild equivalence |
| Large suites hide first failures | mandatory narrow slices and first-divergence capsules |
| Parallel lane success is reported as full proof | tranche composition receipt on one clean tree |
| Benchmark is overfit | disjoint prompt/dev/sealed sets, biographies, metamorphic variants and blinded audit |
| “Fully implemented” silently means production | explicit status vocabulary and separate authority gates |

## 18. Change-control rule

An implementer may improve an internal class or filename without revising this plan. The following changes are architectural and require an ADR, a new contract/pipeline version, affected gold updates and requalification:

- canonical primitives, fields or table ownership;
- model response kinds or semantic action vocabulary;
- incremental-search/final-batch ordering;
- semantic turn, search, repair or action budgets;
- source-claim/synthesis policy;
- currentness, supersession, retirement or duplicate semantics;
- Object creation, merge, binding correction or grounding authority;
- normalized semantic-time introduction;
- source-authority or access derivation behavior;
- Bootstrap lanes, result contract, ranking or context budget;
- validator/writer authority;
- idempotency, concurrency or replay behavior;
- QA write prohibition or citation requirements;
- evaluation corpus partitions, thresholds or baseline budgets;
- Contract Frontier Receipt scope, approval classification or assertion ownership;
- component ownership/import graph;
- integration-slice order; or
- provider, shadow, pilot, deployment or activation authority.

Compatibility adapters, when unavoidable, live at one named boundary with a removal condition. They are never scattered through domain packages, and the selected path has no silent fallback.

Every change above must also revise the owning PWP/FWP/CAWP/IWP manifest, compute the dependency-lock invalidation set and present that set to the architecture/product authority before implementation. An accepted primitive cannot be redefined indirectly inside a function or integration patch.

## 19. Final definition of done

The implementation task closes only when all statements are true:

1. Every required PWP, FWP, CAWP and IWP leaf package has an explicit per-package accepted receipt on one dependency-locked clean revision; a mechanical FWP may have received its decision in a signed batch, but no status or digest is inherited from the batch or hidden by a parent.
2. Every core parent package—WP0, WP1, WP2, WP3, WP4, WP5, WP6, WP7, WP8, WP8A, WP9, WP10, WP11, WP12, WP13, WP14, WP16 and WP17—is computed complete from those leaf receipts on the same revision. WP9A, WP14A and WP15 are separately gated extensions.
3. Every public contract has one selected version and a conformance suite, every consumed Contract Frontier Receipt is accepted, and no future-frontier draft is presented as implemented authority.
4. Every component writes only its owned state and imports only allowed public APIs.
5. One composition root wires one authoritative runtime; no duplicate semantic path is reachable.
6. Evidence precedes semantic interpretation in every connector and direct-ingest path.
7. The entire action, currentness, provenance, supersession, retirement and revision matrix passes in the reference and PostgreSQL ledgers.
8. The complete final batch is atomic, idempotent and stale-safe.
9. Retry, crash, acknowledgement loss and replay cannot duplicate a canonical effect; every physical model attempt is audited, and indeterminate provider outcomes fail closed unless a proved provider idempotency/status contract makes retry safe.
10. Bootstrap and Search are deterministic, access-safe, coverage-aware and canonically rehydrated.
11. Source-revision and selected-binding reconciliation preserve history, independent support and unaffected memory; incomplete transitions remain explicitly pending and cannot appear as settled current answers.
12. QA is read-only, Evidence-grounded and coverage-qualified.
13. The synthetic connector is certified; every real connector that is separately claimed has its own nontransitive qualification receipt.
14. The API, workers, observability, kill switches, backup/restore, migrations and runbooks work through documented commands.
15. The 240 microcases, 40 biographies, Company90, CompanyYear, faults, metamorphic variants and provider-free baselines execute on the authoritative path.
16. Required N0–N12, mandatory N5R and every provider-free hard gate pass in order; optional N7A is reported but never smuggled into the core requirement.
17. One immutable release receipt binds the exact source, contracts, migrations, configuration, corpus and child proofs.
18. Default CI makes zero external network or model-provider calls.
19. Deliberately excluded v1 primitives and capabilities have not leaked into the implementation.
20. Every accepted package has an authority-approved class and every normative assertion has exactly one exhaustive proof owner with no untracked duplicate suite.

WP9A, WP14A, WP15, WP18 and WP19 have separate evidence and authority boundaries. Their absence must be reported honestly:

```text
fully implemented and provider-free integrated
no live-model adapter receipt yet
early thesis assay passed, failed, or not authorized
product-v1 real-source bundle not yet complete
not yet real-model qualified
not yet pilot-ready
not production-qualified
not deployed or active
```

If N7A fails, stop WP15 implementation breadth until a behavior-changing repair and affected provider-free rerun precede a fresh N7A or WP14A. If WP14A fails, stop WP15 implementation and qualification breadth and repair the narrow protocol or Retrieval while preserving the honest provider-free core result. If WP18 later fails to beat both simpler baselines under the frozen `BaselineFairnessVector`, the v1 semantic-memory thesis remains unproven; reconsider the narrow protocol before expanding ontology or authorizing pilot breadth.
