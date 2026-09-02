# Fyralis v1 codebase navigation

**Estimated reading time:** about 25 minutes at a technical-reading pace.

This guide is the map to use before opening individual implementation files. It explains what the
repository is trying to do, which path is current, where each responsibility lives, and how to
follow a change without getting lost in the large evaluation and historical surfaces.

The guide describes the source snapshot on `main` at commit `85b2c13`. When prose and executable
behavior disagree, trust the current composition root, migrations, tests, and proof output in that
order. The files under `docs/plans/` intentionally preserve earlier designs and failed stages, so a
newcomer should not treat every planned or historically implemented path as the active one.

## 1. The system in one paragraph

Fyralis is an evidence-grounded semantic-memory system implemented as a Python modular monolith on
PostgreSQL. Connectors normalize source records into immutable **Evidence**. The Object Registry
resolves the people, companies, projects, and other entities mentioned by that Evidence. A frozen,
access-checked Retrieval snapshot gives a semantic model bounded context using opaque run-local
handles. The model can search, propose changes to compact Object-local **State**, manage unresolved
**Investigations**, or answer a question. Trusted code—not the model—binds those proposals back to
canonical IDs, verifies access, identity, provenance, temporal and epistemic rules, and commits
append-only versions. Durable workflow and semantic journals make the process replayable.

The current default write path is Object State plus Search. The older canonical Proposition ledger
still exists under `fyralis.memory`, is well tested, and is used by preserved historical lanes, but
it is not selected by the default application composition.

## 2. The architectural spine

The import direction is deliberately linear:

```text
foundation
    -> evidence
        -> objects
            -> memory
                -> retrieval
                    -> semantic_loop
                        -> workflows
                            -> answering
                                -> app
```

An item on the right may import public contracts from items on its left. A core package may not
reach back upward. Cross-component imports must go through a package's `__init__.py`, not another
component's private module. The machine-readable rule is in
[`architecture/dependencies.json`](../../architecture/dependencies.json), and
[`scripts/check_architecture.py`](../../scripts/check_architecture.py) enforces it.

Three packages sit beside the spine:

- `connectors` adapts external or synthetic sources to Evidence-facing contracts.
- `providers` adapts model transports to the `SemanticModel` and Learning protocols.
- `evaluation` builds corpora, scorers, assay runners, and provider-free controls from public
  contracts. It can observe and qualify the runtime, but it must not become canonical authority.

`app` is the only package allowed to assemble the full graph. Start at
[`src/fyralis/app/compose.py`](../../src/fyralis/app/compose.py), especially `compose_runtime`, when
you want to know what the product actually wires today.

## 3. Five concepts that unlock the repository

### Evidence is immutable source custody

Evidence is what a source delivered after deterministic normalization. It retains source identity,
revision identity, content, timestamps, access classification, provider metadata, and a stable
payload digest. Corrections append a new Evidence row and move a source-item head; they do not edit
the previous row.

The key implementation is
[`src/fyralis/evidence/postgres.py`](../../src/fyralis/evidence/postgres.py). The public types and
ports are in [`src/fyralis/evidence/types.py`](../../src/fyralis/evidence/types.py) and
[`src/fyralis/evidence/api.py`](../../src/fyralis/evidence/api.py).

### Objects are canonical identities, not extracted strings

An Object represents an entity such as a Person, Company, Project, or system. Names and aliases can
be ambiguous; source-native references can resolve exactly. Evidence bindings preserve the exact
mention span and resolution decision. Identity corrections and Object merges are append-only events
that can trigger reconciliation.

The main implementation is
[`src/fyralis/objects/postgres.py`](../../src/fyralis/objects/postgres.py), with contracts in
[`src/fyralis/objects/types.py`](../../src/fyralis/objects/types.py).

### State is the current default semantic memory

Object-local State is a bounded set of active entries. Each entry is the fused current answer to
one independently changing question about its owning Object—for example, “What is Atlas's current
deployment approval status?” State is not a list of reports and is not itself raw evidence.

Entries form immutable lineages through `ADD`, `REVISE`, and `CLOSE`; independent corroboration is a
support edge, and `KEEP` records a required review without creating a new version. The store and
most of the contract are in
[`src/fyralis/semantic_loop/object_states.py`](../../src/fyralis/semantic_loop/object_states.py).

### Proposition Memory is a preserved, explicit lane

The `memory` package stores canonical Evidence-backed Propositions with `Remember`, `Support`,
`Replace`, and `Retire` edits. It was the original semantic write surface and remains usable when a
caller explicitly selects `RunCapability.MEMORY_EDIT`. The default `compose_runtime` capabilities
are instead `{SEARCH, OBJECT_STATE}`.

This distinction explains otherwise confusing names: the package named `memory` is the Proposition
ledger, while the product's current default memory behavior is implemented as Object State inside
`semantic_loop` and stored in the `semantic_runs` schema.

### Investigations hold unresolved questions without pretending they are truth

An Investigation is durable but noncanonical working state: a material question, focus Objects,
seed Evidence, progress state, and a lifecycle such as keep open, resolve, or reject. It gives later
Evidence a route back to an unresolved issue. Investigation persistence lives in
[`src/fyralis/semantic_loop/investigations.py`](../../src/fyralis/semantic_loop/investigations.py).

## 4. Top-level repository tour

| Path | What it contains | When to open it |
| --- | --- | --- |
| `src/fyralis/` | Runtime, contracts, adapters, and evaluation library | Any implementation or diagnosis |
| `tests/` | Component, PostgreSQL integration, architecture, workflow, and evaluation tests | Before changing a contract; often the clearest executable specification |
| `migrations/` | Append-only migrations grouped by owning component | Any persistence or replay question |
| `scripts/` | Migration entry point, I0–I10 proofs, corpus runners, canaries, diagnostics, and assays | To see full-system execution or produce proof artifacts |
| `benchmarks/` | Frozen semantic worlds, manifests, expected cases, and scoring fixtures | Model-quality or semantic-policy work |
| `architecture/` | Import dependency policy and public API snapshot | Public contract or package-boundary work |
| `docs/plans/` | Accepted, historical, active, and deferred implementation plans | Rationale and lifecycle context; verify against code |
| `docs/learnings/` | Current position, decision log, TODO ledger, and reusable lessons | Before substantial work and at closeout |
| `docs/runbooks/` | Operational rehearsal instructions | Running a named demonstration or reliability lane |
| `tasks/` | Task template | Scoping formal work |
| `artifacts/` | Generated proof bundles when present locally; mostly ignored from source snapshots | Reviewing a particular run, not learning basic architecture |

The repository is intentionally heavier in evaluation code and scripts than a typical early product.
Many files exist to isolate semantic behavior, preserve failed attempts, or score a frozen corpus.
Do not infer that every runner is a production entry point.

## 5. Package-by-package navigation

### `foundation`: shared authority primitives

Start with [`src/fyralis/foundation/__init__.py`](../../src/fyralis/foundation/__init__.py). It exports
typed IDs, access labels, principal context, clocks, and base errors. Important ideas:

- IDs such as `TenantId`, `EvidenceId`, `ObjectId`, and `RunId` are distinct string types.
- `PrincipalContext` and `AccessLabel` carry tenant and compartment boundaries.
- `Clock` is injected into stateful code so tests and corpus execution can freeze time.
- `RunHandle` is an opaque, run-local reference issued by Retrieval. Models work with handles, not
  canonical database IDs.

This package should remain small. If a proposed “shared helper” contains Evidence, Object, or model
semantics, it likely belongs farther right.

### `evidence`: immutable records, revisions, documents, and routing

Read these in order:

1. [`evidence/types.py`](../../src/fyralis/evidence/types.py) for `SourceDescriptor`,
   `EvidenceCandidate`, `Evidence`, `AppendResult`, and route events.
2. [`evidence/revision.py`](../../src/fyralis/evidence/revision.py) for the head/revision decision.
3. [`evidence/postgres.py`](../../src/fyralis/evidence/postgres.py) for source registration, append,
   canonical reads, and outbox leases.
4. [`evidence/document_types.py`](../../src/fyralis/evidence/document_types.py) and
   [`evidence/document_store.py`](../../src/fyralis/evidence/document_store.py) for the separate
   atomic large-document path.

The Evidence Ledger is both the sole writer for canonical Evidence and an outbox producer. Initial
heads route to assimilation; valid head advances route to reconciliation; duplicates, historical
late arrivals, gaps, and conflicts remain recorded without normal semantic routing.

### `objects`: identity, aliases, source references, and bindings

The registry can register Objects, add aliases, add provider-native source references, bind an exact
Evidence mention, and merge Objects. Resolution is deliberately explicit: resolved, ambiguous, or
unresolved. An ambiguous name does not silently choose an Object.

Object writes have idempotent command receipts and an outbox. Corrections and merges become
reconciliation triggers. The current CompanyYear ingestion path demonstrates both textual mention
discovery and exact author resolution in
[`src/fyralis/app/companyyear.py`](../../src/fyralis/app/companyyear.py).

### `memory`: the legacy/currently-explicit Proposition ledger

Read [`memory/edits.py`](../../src/fyralis/memory/edits.py), then
[`memory/types.py`](../../src/fyralis/memory/types.py), then
[`memory/postgres.py`](../../src/fyralis/memory/postgres.py). `MemoryLedger.apply` is an atomic batch
boundary that rechecks Object and binding versions and validates Evidence. It supports current,
historical, by-Evidence, and Object-scoped reads.

This package still participates in Retrieval and reconciliation compatibility. Avoid deleting it or
assuming it is dead just because Object State is the normal write default.

### `retrieval`: frozen authorized context, not just ranking

[`src/fyralis/retrieval/postgres.py`](../../src/fyralis/retrieval/postgres.py) is large because
Retrieval owns several responsibilities:

- freeze Evidence, Object, binding, semantic, document-catalog, document-entitlement, access-policy,
  and optional embedding-generation cutoffs;
- compile trusted bootstrap seeds or model-authored natural-language Search needs;
- execute deterministic exact, Object, lexical, source, actor, temporal, revision, lifecycle, and
  optional vector programs;
- fuse candidates deterministically;
- rehydrate canonical records under access and currentness rules;
- issue opaque handles and return explicit coverage/budget reports.

Use [`retrieval/types.py`](../../src/fyralis/retrieval/types.py) as the vocabulary, then
[`retrieval/query.py`](../../src/fyralis/retrieval/query.py),
[`retrieval/algebra.py`](../../src/fyralis/retrieval/algebra.py),
[`retrieval/execution.py`](../../src/fyralis/retrieval/execution.py), and
[`retrieval/fusion.py`](../../src/fyralis/retrieval/fusion.py) to understand the stages.

### `semantic_loop`: model orchestration and trusted semantic compilation

The model-facing port is only:

```python
class SemanticModel(Protocol):
    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse: ...
```

The complexity is on the trusted side. [`semantic_loop/runtime.py`](../../src/fyralis/semantic_loop/runtime.py)
loads frozen exposure and State, reconstructs journaled attempts, calls the model, executes bounded
Search, requests protocol or semantic repair, binds effects through trusted admission, and commits
State, Investigation, or explicit Proposition Memory effects.

Use this reading sequence:

1. [`semantic_loop/types.py`](../../src/fyralis/semantic_loop/types.py): run, turn, Search, answer,
   and outcome contracts.
2. [`semantic_loop/tools.py`](../../src/fyralis/semantic_loop/tools.py): model-call schemas.
3. [`semantic_loop/prompts.py`](../../src/fyralis/semantic_loop/prompts.py): current semantic policy
   and version constants.
4. [`semantic_loop/runtime.py`](../../src/fyralis/semantic_loop/runtime.py): orchestration.
5. [`semantic_loop/admission.py`](../../src/fyralis/semantic_loop/admission.py): the model-to-trusted
   authority boundary.
6. [`semantic_loop/object_states.py`](../../src/fyralis/semantic_loop/object_states.py): State
   persistence and lineage.

The State-only prompt and protocol versions in current code are the authoritative labels. Historical
plans mention older prompt numbers because they preserve the path taken.

### `workflows`: durable ownership around semantic runs

The workflow layer turns outbox events into restart-safe work:

- [`workflows/ingest.py`](../../src/fyralis/workflows/ingest.py) owns singleton and fixed-count
  assimilation execution.
- [`workflows/batch_store.py`](../../src/fyralis/workflows/batch_store.py) stores plural batch
  membership, attempts, snapshots, and outcomes.
- [`workflows/reconcile.py`](../../src/fyralis/workflows/reconcile.py) coalesces source revision,
  binding correction, and Object merge effects into reconciliation scopes.
- [`workflows/documents.py`](../../src/fyralis/workflows/documents.py) releases aggregate document
  changes into ordinary assimilation routes.

Workflow rows are not semantic truth. They record ownership, leases, recovery identity, progress,
and terminal outcomes around canonical stores.

### `answering`: a read-only release boundary

[`answering/service.py`](../../src/fyralis/answering/service.py) bootstraps an answer snapshot, runs a
question-mode Semantic Loop with only Search and Answer capabilities, checks workflow coverage,
revalidates the snapshot and citations, and renders canonical Evidence metadata. It performs no
semantic writes. Document citations are populated from trusted manifest metadata rather than model
text.

### `app`: composition and corpus execution

[`app/compose.py`](../../src/fyralis/app/compose.py) is the production-shaped object graph. It does
not choose or contact an external provider; the caller supplies the model and connection factory.
`RuntimeApplication` exposes the shared constructed instances, which is useful in tests and assay
runners.

[`app/companyyear.py`](../../src/fyralis/app/companyyear.py) is a resumable corpus executor and the
best current full-path example. It registers sources and an entity catalog, normalizes native
records, appends Evidence, discovers mentions, resolves the provider-native author, creates Object
bindings, drains assimilation and reconciliation, optionally schedules Scientific Learning, asks
checkpoint questions, and records detailed execution receipts. It is evaluation/application
machinery, not a generic connector SDK.

### `connectors`, `providers`, and `evaluation`

`connectors` currently contains a tiny synthetic signal adapter plus a provider-neutral large-
document runtime. There are no production Google or Notion adapters in this snapshot.

`providers` contains a deterministic scripted fake and a Codex CLI adapter. Provider selection and
live-call authorization remain caller-owned.

`evaluation` is intentionally large. Files named after State history, semantic reconciliation,
world-model reliability, and CompanyYear are experiment or proof infrastructure. Look for imports
from this package in `app` carefully: a small set of provider-free/reference utilities is composed
for evaluation compatibility, but evaluation must not define canonical product truth.

## 6. The active end-to-end path

```text
native record
  -> connector/application normalization
  -> EvidenceLedger.append
  -> ObjectRegistry.bind
  -> evidence.route_outbox
  -> AssimilationWorker (possibly a fixed-count durable batch)
  -> PostgresRetrieval.bootstrap (frozen snapshot)
  -> SemanticLoop
       -> State context + model turn
       -> optional PostgresRetrieval.search
       -> TrustedAdmission
       -> PostgresObjectLocalStateStore / InvestigationStore
  -> workflow outcome persisted
  -> outbox acknowledgement
```

A source-head revision takes the neighboring path:

```text
Evidence head advance
  -> RECONCILE outbox event
  -> ReconciliationWorker schedules/coalesces a scope
  -> frozen old/new Evidence and affected context
  -> SemanticLoop in reconcile mode
  -> State review/effects and compatibility Proposition settlement
  -> scope completion
```

Question answering starts at `QuestionAnsweringService.ask`, freezes answer context, uses State as a
bounded present-tense read model, optionally searches raw Evidence, and releases only access-valid
canonical citations.

## 7. PostgreSQL layout

Each stateful component owns a schema and migration directory:

| Schema | Main contents |
| --- | --- |
| `evidence` | source descriptors/items, immutable Evidence, append receipts, route outbox, document manifests/heads/entitlements/routes |
| `objects` | Objects, aliases, source references, binding history/current bindings, merges, command receipts, Object outbox |
| `memory` | Proposition versions, Evidence roles, lifecycle links, semantic sequence, Memory outbox |
| `retrieval` | rebuildable optional Evidence/Proposition embeddings and immutable generations |
| `semantic_runs` | run journal, attempts, Searches, Investigations, Object State effects/entry versions/support, Learning state |
| `workflow_assimilation` | singleton jobs, durable plural batches, members, attempts, tenant leases |
| `workflow_reconciliation` | scopes, triggers, admissions, targets, attempts, coverage |
| `connector_runtime` | document connector checkpoints and attempts |

[`migrations/manifest.json`](../../migrations/manifest.json) fixes application order. Applied
migrations are checksummed and must never be edited; corrections use a new forward migration.

## 8. Tests and proof language

The tests mirror component ownership. Useful starting points are:

- Evidence: [`tests/evidence/test_postgres_ledger.py`](../../tests/evidence/test_postgres_ledger.py)
- Objects: [`tests/objects/test_postgres_registry.py`](../../tests/objects/test_postgres_registry.py)
- State and admission: [`tests/semantic_loop/test_object_states.py`](../../tests/semantic_loop/test_object_states.py)
  and [`tests/semantic_loop/test_trusted_admission.py`](../../tests/semantic_loop/test_trusted_admission.py)
- Semantic orchestration: [`tests/semantic_loop/test_runtime_loop.py`](../../tests/semantic_loop/test_runtime_loop.py)
- Assimilation/reconciliation: [`tests/workflows/test_assimilation.py`](../../tests/workflows/test_assimilation.py)
  and [`tests/workflows/test_reconciliation.py`](../../tests/workflows/test_reconciliation.py)
- Retrieval: [`tests/retrieval/test_postgres_retrieval.py`](../../tests/retrieval/test_postgres_retrieval.py)
- Answering: [`tests/answering/test_question_service.py`](../../tests/answering/test_question_service.py)
- Composition: [`tests/app/test_compose.py`](../../tests/app/test_compose.py)

The `evaluation` tests and benchmark runners answer a different question: whether a semantic policy
or live model performs well on a frozen corpus. Keep these proof levels separate:

1. type/contract test;
2. component test;
3. provider-free PostgreSQL integration;
4. provider-free full-system execution;
5. bounded live-model or live-connector canary;
6. production operation.

A green component test does not imply live semantic quality, and a successful live canary does not
imply deployment or production readiness.

## 9. Local development loop

The project requires Python 3.12+, `uv`, and PostgreSQL for database-backed tests.

```bash
make setup
make architecture
make contracts
make test
```

The pytest fixture connects to the local Unix-socket database `postgresql:///postgres`, creates a
disposable database, applies all migrations, and drops it afterward. If local PostgreSQL is absent,
PostgreSQL tests skip rather than proving the database path.

For a persistent database:

```bash
export FYRALIS_DATABASE_URL='postgresql:///fyralis_dev'
make migrate
```

Useful narrower commands include:

```bash
uv run pytest tests/semantic_loop/test_runtime_loop.py
uv run pytest tests/workflows/test_assimilation.py
uv run ruff check src tests scripts
uv run mypy
```

The I0–I10 scripts form a historical executable ladder from contracts through Evidence, identity,
Memory, Retrieval, Semantic Loop, workflows, answering, and later evaluation. Read the claim
boundaries in the root [`README.md`](../../README.md) before using an `I` result as evidence.

## 10. How to trace common changes

### “A source record is being classified incorrectly”

Follow normalization into `EvidenceCandidate`, then `EvidenceLedger.append`, `classify_revision`,
and the resulting outbox route. If the row is correct but the model does the wrong thing, continue
through assimilation bootstrap, the prompt, admission, and State effects.

### “The model saw or cited something it should not have”

Inspect the `RetrievalSnapshot`, `ContextBundle`, `SemanticTurnRequest.model_evidence_handles`, and
the final admission/release rechecks. Do not patch only prompt text: access authority lives in
Retrieval, admission, storage, and answer release.

### “State duplicated or lost a belief”

Inspect the issued `ObjectLocalStateContext`, its stable entry handles and write scopes, the model's
`UpdateObjectStateCall`, admission's compiled mutations, and the stored active-entry set. Distinguish
wrong model semantics from trusted rejection or persistence conflict.

### “A retry made another model call or duplicated a write”

Check three receipts in order: workflow attempt/snapshot, `semantic_runs` journal attempt/search,
and canonical State or Memory run receipt. A stable replay should reconstruct the same request and
return a terminal result without duplicating canonical effects.

### “A benchmark says the runtime is wrong”

Separate runtime failure, provider/protocol failure, semantic failure, and scorer failure. Preserve
the raw receipt. Evaluation adapters have historically produced false negatives when exact labels
or decomposition differed from valid current semantics.

## 11. Common newcomer traps

- **Treating every plan as current.** Plans are historical evidence as well as specifications.
  Verify version labels and activation claims in code.
- **Equating `memory` with the current default.** The default is Object State; Proposition Memory is
  explicit compatibility/canonical infrastructure.
- **Treating State as source truth.** Evidence is citation and audit authority. State is a bounded
  fused read/write model with exact formation lineage.
- **Letting the model choose IDs or authority.** It receives opaque handles. Trusted code owns
  canonical identity, access, grounding, and persistence.
- **Confusing Object mention with ownership.** A relation is stored once at its canonical semantic
  locus; other Objects can be participants without receiving mirrored State.
- **Holding database transactions around providers.** The code intentionally persists leases and
  snapshots, then performs Retrieval/model work without a long transaction.
- **Editing an applied migration.** Add a forward migration instead.
- **Running a broad live assay to debug a local invariant.** Reproduce with a focused provider-free
  control first, then spend live calls only on the semantic boundary under test.

## 12. Current activation and qualification map

The repository contains more implemented machinery than the default runtime activates. Use this
table when deciding whether a file represents product behavior, an optional lane, or proof
infrastructure.

| Surface | Composed by `compose_runtime`? | Active by default? | Evidence level to assume |
| --- | --- | --- | --- |
| Evidence Ledger and Object Registry | yes | yes | provider-free PostgreSQL and full-system exercised |
| Deterministic PostgreSQL Retrieval/Search | yes | yes | broad provider-free proof; live quality remains workload-specific |
| Object-local State | yes | yes | current default; provider-free and bounded live evidence, not production qualification |
| Investigation store/lifecycle | yes | yes within configured bounds | provider-free implementation and targeted live assays |
| Question Answering service | yes | callable by application | provider-free and bounded live State/Evidence answering |
| Proposition `MemoryLedger` | yes for compatibility/reads | no normal writes; explicit capability required | mature provider-free historical lane |
| Reconciliation semantic adapter | optional argument | no | preserved optional model selector; direct State is current architecture |
| Learning v2 | only if model supplied | no | historical explicit-caller lanes |
| Scientific Learning | only if model supplied | CompanyYear schedules it only when composed | provider-free integration and bounded pilots; production recovery deferred |
| Optional vector candidate backend | only if backend supplied | no | derived candidate lane; no truth authority |
| Document custody/retrieval | core stores are composed | no external connector automatically runs | provider-neutral foundation; live connectors unimplemented |
| Codex CLI provider | caller can supply it | no | adapter and bounded canaries; no automatic live authorization |
| Evaluation/benchmark runners | not as product authority | no | qualification infrastructure only |

“Active by default” does not mean “production selected.” It means the composition root constructs
or chooses the behavior when a caller builds the normal application. Deployment configuration,
credentials, schedules, external queues, and production connector selection are outside this source
snapshot.

## 13. Searching the repository efficiently

Use symbols and contracts to move between layers rather than scrolling through the largest files.
Examples:

```bash
# Find the public export and every consumer of a contract.
rg -n 'SemanticRunRequest' src tests scripts

# Find constructors of a model-facing operation.
rg -n 'UpdateObjectStateCall\(' src tests scripts

# Find every producer/consumer of a table or compatibility scope.
rg -n 'object_local_state_entry_versions|referenced_close_only' .

# List methods in a large implementation before opening ranges.
rg -n '^class |^    def ' src/fyralis/semantic_loop/runtime.py

# Locate the migration that introduced a field.
rg -n 'support_mode|affected_existing' migrations src tests docs
```

When following a public symbol, inspect its package `__init__.py` first. That shows the supported
cross-component surface. Imports of `fyralis.<component>.<private_module>` from another component
are architectural defects even if Python permits them.

For a persistence feature, use a four-way search:

1. contract/type name;
2. SQL table/column name;
3. model/tool field name;
4. serialized artifact or public snapshot key.

This catches seams where Python names and SQL names differ. It also prevents a common cleanup bug:
removing the active producer while leaving a replay reader, evaluation adapter, script, or frozen
fixture that still owns the old contract.

For a large file, start from its class method map and read the public path plus helpers it directly
calls. `retrieval/postgres.py`, `semantic_loop/runtime.py`, `semantic_loop/object_states.py`, and
`app/companyyear.py` each exceed three thousand lines because they combine a public orchestration
path with many bounded validators and projections. Reading them top to bottom is rarely the fastest
way to form the initial model.

## 14. Making changes without creating two architectures

Before a significant change, inventory the lifecycle in the same categories used by the repository
instructions:

- what is added;
- what active producer/consumer is modified;
- what behavior is superseded;
- what is retired or deleted now;
- what historical migration, receipt, failed run, compatibility reader, or optional path is
  deliberately preserved;
- what cleanup is deferred, who owns it, and the exact removal gate.

Then search every composition root, workflow, adapter, script, evaluation harness, public snapshot,
and test. A common source of confusion in this codebase is not an obviously broken replacement; it
is an older path that still runs silently beside the intended one. Capability selection in
`compose_runtime` is the canonical example: legacy Memory remains valid, but callers must request it
explicitly so the State default is unambiguous.

Documentation-only or focused test changes do not require empty edits to all learning records.
Runtime changes do require an honest closeout: update the journey's current position, add a dated
entry, record material decisions, and update TODO or reusable lessons only when their state really
changed.

## 15. A practical first-day reading route

After this guide, use the following order:

1. Read `compose_runtime` in `app/compose.py` and draw the constructed instances.
2. Read `EvidenceCandidate`, `AppendResult`, and `EvidenceLedger.append`.
3. Read `AssimilationWorker._process_batch` and the `SemanticRunRequest` it creates.
4. Read `SemanticLoop.run`, `_turn_request`, `_process_response`, and `_finalize`.
5. Read `UpdateObjectStateCall`, then `TrustedAdmission.bind_object_states`.
6. Read `PostgresObjectLocalStateStore.load` and `apply_effects`.
7. Run one focused test with `-vv`, stop in a debugger, and inspect the frozen context, turn request,
   model response, bound effect, receipt, and replay.
8. Read the companion guides [Data ingestion](data-ingestion.md) and
   [Model and memory layer](model-memory-layer.md) for the two deepest flows.

If you keep the authority chain—Evidence, Objects, frozen Retrieval, model proposal, trusted
admission, append-only persistence—in view, the repository becomes much easier to navigate.
