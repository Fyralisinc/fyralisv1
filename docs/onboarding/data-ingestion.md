# Data ingestion in Fyralis v1

**Estimated reading time:** about 25 minutes at a technical-reading pace.

This guide follows data from a source-native record to immutable Evidence, Object identity, durable
workflow ownership, and semantic assimilation or reconciliation. It covers both ordinary records
and the provider-neutral large-document path.

The most important boundary is this: **ingestion first establishes custody and identity; semantic
interpretation happens afterward**. A connector does not write State or Proposition Memory, and a
semantic model does not decide what source revision is canonical.

## 1. The complete ingestion picture

```text
source-native record
    |
    v
deterministic normalization
    |  EvidenceCandidate
    v
EvidenceLedger.append
    |  immutable Evidence + source head + command receipt
    |
    +--> ASSIMILATE route: first valid head
    |
    +--> RECONCILE route: valid head advance
    |
    +--> no route: duplicate, late history, gap, or conflict
    |
    v
Object discovery/resolution and Evidence bindings
    |
    v
durable outbox claim and workflow attempt
    |
    v
frozen Retrieval bootstrap
    |
    v
Semantic Loop -> trusted admission -> State/Investigation or explicit Proposition effects
    |
    v
workflow terminal receipt -> outbox acknowledgement
```

The first half is deterministic and database-owned. The second half is semantic, bounded, and
recoverable. Keeping that split explicit makes failures diagnosable: a malformed source revision is
not a model-quality problem, and a bad State delta is not fixed by changing Evidence identity.

## 2. Core ingestion vocabulary

### Source descriptor

A `SourceDescriptor` tells Fyralis what one configured source instance is and how its revisions
behave:

- `source_instance_id` is stable within a tenant;
- `source_type` identifies the adapter/source family;
- `semantic_role`, `authority_notes`, and `freshness_notes` describe how the source should be
  interpreted;
- `revision_capability` is one of `full_snapshot_total_order`, `patch_predecessor_chain`, or
  `immutable_event`;
- descriptor versions are append-only.

The revision capability cannot change for an existing source instance. Reinterpreting an immutable
event stream as ordered snapshots would change source-item semantics and is rejected rather than
silently migrated.

### Evidence candidate

Normalization produces an `EvidenceCandidate` with:

- tenant and source instance;
- stable provider item key and revision key;
- optional predecessor key and total-order number;
- kind (`message`, `document`, `ticket`, or `event`);
- normalized content;
- source-created/source-updated time;
- author locator and source locator;
- immutable arrival `AccessLabel`;
- sorted, unique attributes such as native signal type or quality flags.

The candidate contains no canonical Evidence ID. `EvidenceLedger.append` derives that ID
deterministically from the immutable payload.

### Evidence

An `Evidence` record adds the canonical ID, a tenant-wide monotonic Evidence sequence, the selected
source descriptor version, a stable payload digest, and Fyralis's `recorded_at` time. It is never
updated in place.

Do not collapse the three clocks:

- source-created/source-updated time describes when the source says something happened or changed;
- `recorded_at` is when Fyralis accepted the observation;
- Retrieval's `frozen_at` is the read snapshot used for a particular run.

The CompanyYear executor additionally uses a monotonic corpus arrival clock so bitemporal tests do
not accidentally consult the machine's wall clock.

### Source item and head

A source item is identified by `(tenant, source_instance_id, source_item_key)`. It has an immutable
history of Evidence revisions and at most one current head. Moving the head and appending the new
Evidence happen in one transaction.

### Route event

Only a semantically actionable head transition creates an `EvidenceRouteEvent` in
`evidence.route_outbox`. The event records whether the downstream work is `ASSIMILATE` or
`RECONCILE`, the old and new heads, lease state, and attempt count. The outbox is the handoff between
canonical arrival and semantic work.

## 3. Step one: normalization

The generic connector port is intentionally small. A connector polls a source and emits normalized
`EvidenceCandidate` values. The synthetic example is in
[`src/fyralis/connectors/normalization.py`](../../src/fyralis/connectors/normalization.py): it maps a
`SyntheticRawEvent` into the canonical candidate without database or model access.

A real adapter should own provider-specific concerns before this boundary:

- pagination and remote cursors;
- native payload parsing;
- stable item/revision identity;
- normalized text and locators;
- source timestamps;
- honest access classification;
- deterministic attributes and native signal type;
- provider response integrity and retry behavior.

Normalization must be deterministic. Replaying the same source revision with changed normalized
bytes causes an Evidence payload conflict. This is intentional: idempotency is meaningful only when
the command and immutable payload agree.

The current source snapshot does not include a production email, CRM, Google Drive, or Notion
connector. `SyntheticConnector`, CompanyYear native-record adapters, and the provider-neutral
document connector runtime are executable foundations and evaluation paths, not production source
qualification.

## 4. Step two: source registration and atomic Evidence append

`EvidenceLedger.register_source` stores versioned descriptor facts. Exact replay returns the same
descriptor; changed bytes at the same descriptor version fail. The method uses a transaction-level
advisory lock scoped to source identity.

`EvidenceLedger.append(candidate, command_id)` then performs the main custody transaction:

1. lock the tenant/command identity;
2. return the original result if the exact command is replayed;
3. load the latest source descriptor;
4. create and lock the source item;
5. detect exact revision replay and payload conflict;
6. classify the candidate against the current head;
7. allocate a tenant-wide Evidence sequence;
8. insert immutable Evidence;
9. move the source-item head when authorized;
10. record a gap/conflict anomaly when applicable;
11. insert a route-outbox event for `ASSIMILATE` or `RECONCILE`;
12. insert the immutable command receipt.

All of these database statements share one transaction. A fault cannot expose an Evidence row
without the corresponding head/route/receipt state.

### Revision classification

[`src/fyralis/evidence/revision.py`](../../src/fyralis/evidence/revision.py) is a small but important
state machine:

| Source capability and arrival | Disposition | Move head? | Semantic route |
| --- | --- | --- | --- |
| First valid item | `inserted_initial` | yes | `assimilate` |
| Newer total-order snapshot | `inserted_head_advance` | yes | `reconcile` |
| Older total-order snapshot | `inserted_historical` | no | none |
| Patch whose predecessor is current head | `inserted_head_advance` | yes | `reconcile` |
| Patch branching from a known non-head revision | `inserted_revision_conflict` | no | none |
| Patch naming an unknown predecessor | `inserted_revision_gap` | no | none |
| Second revision for immutable-event item | `inserted_revision_conflict` | no | none |
| Same revision key and same payload | `duplicate` | no | none |
| Same revision key and changed payload | exception | no write | none |

Late or anomalous Evidence is preserved because it is useful custody evidence, but it is marked
`historical_no_semantic_route` and does not become the current head. This prevents a late delivery
from silently rolling back current State.

## 5. Step three: Object identity and Evidence binding

Evidence content is not enough to authorize a semantic claim about a canonical Object. Fyralis
stores explicit binding decisions for exact mention spans.

The general sequence is:

1. register known Objects, their aliases, and source-native references;
2. discover mentions in normalized Evidence;
3. build a `BindEvidenceRequest` containing the Evidence ID, exact span, resolver version,
   principal, and optional source reference;
4. resolve the mention as `resolved`, `ambiguous`, or `unresolved`;
5. append the binding decision and update the current binding pointer;
6. emit an Object outbox event if a later decision corrects the binding.

The registry stores binding history, not just the current result. Trusted admission later freezes
the current binding IDs and Object Registry version. If either changes between model context and
commit, the proposed semantic write becomes retryable rather than landing under stale identity.

### CompanyYear's concrete example

`CompanyYearCorpusExecutor._register_catalog` registers each source and entity. `_ingest_one` then:

- converts the paired native record/signal to `EvidenceCandidate`;
- calls `EvidenceLedger.append` with a stable command ID;
- requires and resolves the provider-native author locator to a Person Object;
- records that source reference once;
- discovers textual catalog mentions in the actual Evidence content;
- binds every exact span through `ObjectRegistry.bind`;
- records resolution counts and receipt details;
- advances the resumable corpus ordinal.

Gold `signal.entity_ids` remain evaluation metadata and are not fed directly into runtime binding.
That matters: otherwise a full-system identity test would preselect the correct Objects and bypass
the open-world discovery boundary it claims to exercise.

## 6. Step four: the outbox and durable workflow ownership

Evidence append does not call a model. It inserts a pending outbox event. Workers claim events using
`FOR UPDATE SKIP LOCKED`, a bounded lease, and an exact worker identity. Expired processing leases
can be reclaimed. Only the holding worker can acknowledge an event.

This design avoids a database transaction around Retrieval or provider execution. The durable
handoff is instead protected by:

- immutable event input;
- workflow ID and request digests;
- leased ownership;
- persisted attempt number;
- persisted Retrieval snapshot;
- Semantic Loop journal;
- canonical run receipts;
- terminal workflow outcome before outbox acknowledgement.

If the process crashes after the semantic commit but before acknowledgement, the next worker loads
the same workflow and semantic run. The journal returns or reconstructs the terminal outcome, and
the canonical store rejects a changed replay.

## 7. Initial assimilation

`AssimilationWorker` consumes only `ASSIMILATE` events. The default batch size is one, but the
current application can select fixed-count plural batching.

For a singleton, `_process`:

1. validates that the worker owns a genuine initial-head event;
2. creates or loads the workflow job and its attempt;
3. calls `PostgresRetrieval.bootstrap` in assimilation mode;
4. persists the frozen Retrieval snapshot on the first attempt;
5. creates `SemanticRunRequest(mode=ASSIMILATE)` with the configured capabilities;
6. runs the Semantic Loop;
7. converts retryable, terminal, or successful outcomes into workflow state;
8. acknowledges the outbox only when the job is complete or failed.

The bootstrap always includes every mandatory trigger Evidence item and its closed Object/source
context, then uses bounded deterministic Retrieval for optional context. If mandatory triggers alone
exceed `bootstrap_max_characters`, the workflow fails once as
`mandatory_trigger_set_too_large`; retrying the unchanged policy would not help.

### Fixed-count plural batches

`FixedCountBatchPolicy(N)` waits for exactly `N` ordered ASSIMILATE events. An explicit
`drain=True` can release a final nonempty partial batch. The claim is all-or-none for the requested
minimum.

Plural processing adds a tenant-scoped coordinator lease and durable rows for:

- immutable ordered members;
- policy identity and target size;
- principal/config digests;
- current attempt and semantic run ID;
- frozen Retrieval snapshot;
- terminal outcome.

One batch produces one semantic run. The model sees all triggers together, and a successful result
must account for every member as contributed, no-change, or abstained. State effects from the turn
are applied through the same trusted boundary. The older plan describes one atomic
`MemoryEditBatch`; in the current default State lane, Object State effects are independently
version-checked store writes under the same terminal Semantic run, while legacy Proposition edits
still use the atomic Memory batch when explicitly enabled.

Recovery gives existing durable batch membership priority over forming a new batch. This prevents a
retryable partial batch from being mixed with freshly arrived events.

## 8. The semantic handoff

Assimilation does not give the model an arbitrary database view. Retrieval freezes a snapshot with
cutoffs for Evidence, Objects, bindings, Proposition semantic version, document catalog and
entitlements, access policy, and optional embedding generation. It returns a closed `ContextBundle`
in which every Evidence/Proposition references issued Object and source handles.

The Semantic Loop augments this with bounded current Object State and relevant Investigations. The
model receives:

- sanitized untrusted Evidence text;
- opaque handles instead of canonical IDs;
- current State entries and their stable entry handles;
- exact write scopes and required review handles;
- source/signal-type descriptions and epistemic ceilings;
- an allowed-tool list derived from run mode and capability;
- explicit remaining Search and repair budgets.

The model may request a bounded Search or return a State/Investigation/terminal proposal. Trusted
admission then reloads canonical Evidence and Object grounding, checks the frozen authority, and
compiles permitted effects. The companion [Model and memory layer](model-memory-layer.md) guide
continues at this boundary.

## 9. Source revisions and reconciliation

A valid head advance routes to `RECONCILE`, not a second initial assimilation. The event includes
both old and new Evidence heads.

`ReconciliationWorker.route_evidence_once`:

1. claims one revision outbox event;
2. loads both authorized Evidence versions;
3. verifies that their source-item identity is unchanged;
4. determines affected legacy Proposition roots through Evidence lineage;
5. schedules or coalesces a durable reconciliation scope;
6. acknowledges the source route only after the scope exists.

The scope has a generation, trusted instruction, admission work for the complete source revision,
and zero or more exact Proposition targets. Zero Proposition targets do not make the revision
irrelevant: the admission turn can still review current Object State affected by the old/new
Evidence and relationship context.

`work_once` claims either a scope-level admission or one exact legacy target. It revalidates current
impact identity, bootstraps old/new Evidence and required context under a frozen snapshot, persists
that snapshot, and runs the Semantic Loop in reconciliation mode. The State-only semantic runtime
issues active relevant State entries for mandatory review, so the model must return exactly one
`KEEP`, `REVISE`, `SUPPORT`, or `CLOSE` disposition for every required entry.

Object binding corrections and Object merges take the parallel route through `objects.object_outbox`
and `route_object_once`. They have trusted identity-specific instructions and no fabricated source
revision.

The workflow's compatibility target tables still use Proposition roots because the legacy canonical
Memory lane remains preserved. Do not read that as evidence that current State reconciliation is
inactive; the Semantic Loop loads and reviews State independently inside the same run.

## 10. Large-document ingestion

Large documents use the same Evidence authority but a distinct aggregate custody path. One complete
document cannot safely be flattened into a giant Evidence item or activated section by section.

### Connector and checkpoint

`DocumentConnector.fetch` returns a `DocumentPollPage` containing complete `DocumentOccurrence`
values and/or entitlement updates. `DocumentConnectorRunner.sync_once`:

1. loads a durable source checkpoint;
2. starts a sync-attempt record;
3. fetches pages without a database transaction;
4. stops and marks `requires_full_resync` if a cursor gap appears;
5. normalizes and durably writes every occurrence/entitlement observation;
6. advances the checkpoint only after the page sequence has receipts;
7. records a failure without advancing the checkpoint if processing raises.

Replaying after “commit before checkpoint” is safe because command IDs are deterministic from the
document/revision or entitlement change.

### Deterministic section normalization

`normalize_document` converts ordered provider-neutral blocks into sections. The policy is
heading-aware, nonoverlapping, deterministic, and bounded to 8,000 characters per section. Stable
native block IDs and prior sections support exact/digest/structural alignment. Unchanged or moved
sections can retain Evidence identity; edits create a successor Evidence version. Ambiguous
alignment creates a new identity rather than guessing.

### Atomic document activation

`EvidenceLedger.append_document_revision` delegates to the Evidence-owned document store and, in
one transaction:

- validates command/revision replay and head progression;
- advances or observes current entitlement;
- inserts the immutable document revision;
- reuses unchanged/moved section Evidence;
- inserts Evidence only for added/changed sections;
- inserts the complete revision manifest;
- records one document head transition and updates the active head;
- inserts one aggregate document route containing added, changed, and removed members;
- writes the ingest receipt.

Ordinary readers therefore see either the previous complete manifest or the new complete manifest,
never a half-activated revision.

### Releasing document changes

`DocumentRouteCoordinator` claims the aggregate document route. Acknowledgement atomically inserts
ordinary `ASSIMILATE` outbox events for every member with a `new_evidence_id`—added and changed
sections—and publishes the aggregate event. Removed sections do not create singleton assimilation
events.

This is a deliberately incomplete boundary. The repository proves active-section custody,
entitlement filtering, bounded neighbor Retrieval, exact citations, and ordinary assimilation of
new/changed sections. It does **not** yet implement full document-affine change-set reconciliation
for removed sections or multi-section semantic lineage. The current gaps are recorded in
[`docs/plans/fyralis-v1-large-document-proof-matrix.md`](../plans/fyralis-v1-large-document-proof-matrix.md).

### Entitlement overlay

Document Evidence has two access constraints:

1. the immutable arrival `AccessLabel`; and
2. the current document entitlement (principal/group/tenant visibility and active status).

Visibility is their intersection. Tightening access hides current document Evidence and any
basis-dependent legacy Proposition immediately; it does not wait for semantic reconciliation or
rewrite history. Retrieval pins document catalog and entitlement versions, and answer release
rechecks them.

## 11. Persistence map for ingestion

| Stage | Tables to inspect |
| --- | --- |
| Source registration | `evidence.source_descriptors` |
| Item/head custody | `evidence.source_items`, `evidence.items`, `evidence.tenant_sequences` |
| Append replay/anomalies | `evidence.append_receipts`, `evidence.revision_anomalies` |
| Semantic handoff | `evidence.route_outbox` |
| Object catalog | `objects.objects`, `objects.object_aliases`, `objects.object_source_refs` |
| Evidence binding | `objects.evidence_binding_decisions`, `objects.evidence_binding_objects`, `objects.current_evidence_bindings` |
| Identity route | `objects.object_outbox` |
| Singleton assimilation | `workflow_assimilation.jobs`, `workflow_assimilation.attempts` |
| Plural assimilation | `workflow_assimilation.tenant_leases`, `batches`, `batch_members`, `batch_attempts` |
| Reconciliation | `workflow_reconciliation.scopes`, `triggers`, `admissions`, `targets`, `attempts` |
| Document custody | `evidence.document_revisions`, `document_revision_sections`, `document_heads`, `document_head_transitions` |
| Document access/routes | `evidence.document_entitlements`, entitlement transitions/receipts, `document_route_outbox`, `document_route_members` |
| Connector recovery | `connector_runtime.document_checkpoints`, `document_sync_attempts` |

Use the owning forward migrations under `migrations/` to understand exact constraints. Current code
can include compatibility reads that are not obvious from the latest table definition alone, so
read the migration sequence in order.

## 12. Failure and replay model

It helps to classify ingestion failures by boundary:

| Boundary | Example | Expected behavior |
| --- | --- | --- |
| Normalization | incomplete document or invalid timestamp | reject before canonical append |
| Custody identity | same revision key, different payload | fail transaction with conflict |
| Revision history | missing predecessor or equal order conflict | preserve anomalous Evidence, do not move head or route |
| Object identity | ambiguous name | persist explicit ambiguous binding; grant no Object authority |
| Outbox lease | worker dies while processing | reclaim after lease expiry |
| Bootstrap policy | mandatory triggers exceed character budget | terminal workflow failure, no provider call |
| Retrieval availability | temporary database/candidate failure | retryable workflow attempt |
| Provider call | outcome indeterminate after crash | semantic journal fails retryably rather than guessing |
| Trusted admission | unissued handle or unauthorized grounding | bounded semantic repair, then atomic no-write failure |
| Concurrent State | expected State version changed | retryable `object_state_changed` |
| Post-commit crash | terminal State exists, event not acknowledged | replay journal/store receipt, then acknowledge without duplicate write |

There is intentionally no catch-all “try again” wrapper. Retryability is classified at the boundary
where the system knows whether repeating could be safe and useful.

## 13. How to debug one ingested signal

For one signal ID or Evidence ID, inspect the chain in this order:

1. Normalized candidate and stable payload digest.
2. `evidence.items` and `source_items` head.
3. Append receipt and route-outbox event.
4. Current Object binding decisions for the Evidence mention spans.
5. Assimilation job or batch membership and current attempt.
6. Persisted Retrieval snapshot.
7. `semantic_runs.runs`, attempts, and Searches.
8. Terminal outcome and trigger accounting.
9. Object State receipt/effect/entry versions or explicit Memory commit.
10. Outbox publication state.

In tests, place a breakpoint in `AssimilationWorker._process_batch` or `SemanticLoop._turn_request`
and inspect the typed objects rather than reconstructing context from logs. In a retained database,
the immutable receipt digests are useful for determining whether a replay changed bytes.

## 14. Tests that define the ingestion contract

Read these as executable specifications:

- Candidate and payload behavior:
  [`tests/evidence/test_payload_and_normalization.py`](../../tests/evidence/test_payload_and_normalization.py)
- Revision classification:
  [`tests/evidence/test_revision_policy.py`](../../tests/evidence/test_revision_policy.py)
- PostgreSQL append, outbox, access, and faults:
  [`tests/evidence/test_postgres_ledger.py`](../../tests/evidence/test_postgres_ledger.py)
- Object resolution and binding:
  [`tests/objects/test_postgres_registry.py`](../../tests/objects/test_postgres_registry.py)
- Singleton/plural workflow and restart:
  [`tests/workflows/test_assimilation.py`](../../tests/workflows/test_assimilation.py)
- Reconciliation routing, targeting, and replay:
  [`tests/workflows/test_reconciliation.py`](../../tests/workflows/test_reconciliation.py)
- Document normalization:
  [`tests/connectors/test_document_normalization.py`](../../tests/connectors/test_document_normalization.py)
- Document checkpoint replay:
  [`tests/connectors/test_document_runtime.py`](../../tests/connectors/test_document_runtime.py)
- Atomic document custody and entitlements:
  [`tests/evidence/test_document_store.py`](../../tests/evidence/test_document_store.py)
- Full application-shaped ingestion:
  [`tests/evaluation/test_corpus_executor.py`](../../tests/evaluation/test_corpus_executor.py)
  and [`tests/scripts/test_full_system_e2e_100.py`](../../tests/scripts/test_full_system_e2e_100.py)

Start with the focused tests. A CompanyYear or E100 test spans many additional semantic and scoring
assumptions and is a poor first tool for diagnosing a local append or lease defect.

## 15. Adding a new ordinary source connector

The smallest safe implementation sequence is:

1. Define the provider-native record outside core Evidence contracts.
2. Freeze stable source instance, item, revision, predecessor/order, locator, and access semantics.
3. Choose the honest `RevisionCapability` and register a versioned `SourceDescriptor`.
4. Implement deterministic normalization to `EvidenceCandidate`.
5. Add replay tests showing mapping-order noise does not change bytes and meaningful source changes
   do.
6. Add connector checkpoint/retry behavior outside canonical transactions.
7. Prove exact append replay, payload conflict, late arrival, gap/conflict, and head advancement.
8. Bind actual textual or source-native identity; do not feed evaluation target IDs into runtime.
9. Exercise ordinary assimilation through the existing outbox and composition root.
10. Add live-source qualification only after provider-free custody, replay, access, and outage gates
    pass.

Avoid creating a new source-specific semantic worker. New sources should converge on the same
Evidence, Object, Retrieval, Semantic Loop, and workflow authority unless a demonstrated source
property makes the shared contract insufficient.

## 16. What is implemented versus still open

Implemented and exercised provider-free:

- deterministic candidate normalization seams;
- immutable Evidence and source-head custody;
- revision classification and anomaly preservation;
- exact command replay and fault atomicity;
- Object registration, aliases, source references, and binding history;
- leased singleton and fixed-count assimilation;
- frozen Retrieval handoff and Semantic Loop replay;
- source revision, binding correction, and Object merge reconciliation;
- provider-neutral document normalization, atomic manifests, entitlements, checkpoints, aggregate
  route release, active-section Retrieval, and exact section citations;
- CompanyYear natural-ingestion evaluation through the composition root.

Not established by this snapshot:

- a production source connector or live freshness/SLA qualification;
- Google Drive/Docs or Notion consistency and permission behavior;
- production throughput, monitoring, deployment, or background-worker operation;
- full document-affine removal and multi-section reconciliation;
- broad live-model semantic quality for arbitrary ingested sources.

That boundary is part of the design. Fyralis preserves custody and recovery evidence even when the
semantic layer is not yet qualified to interpret every workload correctly.
