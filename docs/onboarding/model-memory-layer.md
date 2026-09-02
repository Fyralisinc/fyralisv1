# Model and memory layer in Fyralis v1

**Estimated reading time:** about 25 minutes at a technical-reading pace.

This guide explains how Fyralis turns bounded Evidence into durable semantic memory, how it keeps a
model inside trusted authority, and how current State, legacy Proposition Memory, Investigations,
Search, answering, and Learning relate.

The shortest accurate summary is: **the model proposes semantic operations over opaque handles;
trusted code compiles and persists only the operations justified by frozen, authorized canonical
inputs**.

## 1. Resolve the naming ambiguity first

“Memory” refers to two related but distinct representations in this repository.

| Representation | Current role | Main code | Main schema |
| --- | --- | --- | --- |
| Object-local **State** | Default semantic write/read model | `semantic_loop/object_states.py` | `semantic_runs` |
| Canonical **Propositions** | Preserved explicit legacy/canonical lane | `memory/postgres.py` | `memory` |

`compose_runtime` defaults normal write capabilities to `{SEARCH, OBJECT_STATE}`. A caller must
explicitly select `{SEARCH, MEMORY_EDIT}` to use `Remember`, `Support`, `Replace`, and `Retire`.

State is not simply a renamed Proposition:

- State is grouped by an owning Object and stable question/dimension.
- State is optimized for compact current interpretation and present-tense answering.
- Proposition Memory is a scarce set of canonical, reusable Evidence-backed statements with an
  explicit supersession/retirement graph.
- State history and formation lineage are stored even when old entries are no longer active.
- Evidence remains the audit, quotation, and released-citation authority for both.

The two paths coexist deliberately for compatibility, Retrieval, frozen artifacts, and evaluation.
Do not build a new feature assuming every semantic write goes through `MemoryLedger`, and do not
delete the Proposition path as unused.

## 2. The current semantic runtime

```text
SemanticRunRequest
    |
    v
PostgresRunJournal.begin_or_load + lease
    |
    v
canonical exposure from frozen Retrieval ContextBundle
    |
    +--> activate relevant Investigations
    +--> load current direct and relationally affected Object State
    +--> select bounded same-Object history
    |
    v
SemanticTurnRequest
  sanitized records + opaque handles + allowed tools + budgets
    |
    v
SemanticModel.deliberate
    |
    +--> SearchCall ----------> deterministic Retrieval Search ---> next turn
    |
    +--> protocol error -----> one bounded protocol correction
    |
    +--> invalid semantics --> one bounded localized semantic repair
    |
    +--> final calls
            |
            v
       TrustedAdmission
       access + issuance + identity + grounding + temporal + epistemic checks
            |
            v
       State / Investigation / explicit Proposition store receipts
            |
            v
       terminal SemanticRunOutcome journaled for replay
```

The entry point is `SemanticLoop.run` in
[`src/fyralis/semantic_loop/runtime.py`](../../src/fyralis/semantic_loop/runtime.py). Assimilation,
reconciliation, and question workflows all use this one orchestrator with different modes and
capabilities.

## 3. Input: `SemanticRunRequest`

A run request binds together:

- tenant, principal, and stable semantic run ID;
- mode: `ASSIMILATE`, `RECONCILE`, or `QUESTION`;
- exact capability set;
- a frozen Retrieval `ContextBundle` whose snapshot scope equals the run ID;
- execution configuration and version labels.

Supported write compositions are intentionally small:

- `{OBJECT_STATE}`;
- `{SEARCH, OBJECT_STATE}`;
- `{SEARCH, MEMORY_EDIT}`.

Question mode must be exactly `{SEARCH, ANSWER}` and cannot receive State or Memory mutation
authority.

The default `SemanticExecutionConfig` bounds Search rounds, questions per Search, result/character
budgets, one protocol correction, one semantic repair, action counts, Evidence references, and
Investigation creation/activation. The current composition replaces its general prompt/protocol
with the authoritative State-only versions from
[`semantic_loop/prompts.py`](../../src/fyralis/semantic_loop/prompts.py):
`semantic-object-state-only-v39` and `capability-calls-v30` in this source snapshot.

Version strings are part of replay identity. Changing prompt or protocol bytes creates a genuinely
different runtime and invalidates current-byte proof fixtures by design.

## 4. Frozen context and opaque handles

The model never receives unrestricted database access or canonical IDs. `PostgresRetrieval` freezes
a snapshot containing:

- Evidence sequence cutoff;
- Object Registry and binding cutoffs;
- Proposition semantic cutoff;
- document catalog and entitlement versions;
- access-policy version and exact principal-scope digest;
- optional embedding generation/model identity;
- Retrieval compiler, algebra, and fusion versions.

Canonical records are rehydrated under those cutoffs and issued as deterministic run-local
`RunHandle` values. A handle encodes the tenant, snapshot scope, access scope, kind, and canonical
identity through a digest. It is useful only inside that authorized run.

The `ContextBundle` is closed: every visible Evidence row references issued source and bound-Object
handles; every visible Proposition references issued Object and Evidence handles; every mandatory
target is present. This lets later admission distinguish “the model named an issued thing” from
“the model invented or guessed an ID.”

## 5. Loading Object State before the first model turn

For assimilation or reconciliation, `SemanticLoop` derives direct State target IDs from trigger
Evidence bindings, relevant activation focus, and trusted runtime context. It then calls
`PostgresObjectLocalStateStore.load` at the same frozen Retrieval snapshot.

The store returns an `ObjectLocalStateSnapshot` with targets, current State, access scope, and Object
identity context. It can also load active entries on other owners whose established grounded
relationship overlaps a directly touched Object. These are not new direct targets; they receive a
restricted write scope.

For questions, the store instead calls `search_current` with the question and any Retrieval-resolved
seed Objects. The read is bounded to at most four Objects, eight entries, and the configured State
character budget. It ranks named/seeded Objects and lexical State matches while applying snapshot
and access constraints.

### State write scopes

Each issued Object State context declares one trusted scope:

| Scope | Meaning | Allowed existing-entry operations |
| --- | --- | --- |
| `direct` | Current trigger Evidence directly binds the target Object | `KEEP`, `ADD`, `REVISE`, `CLOSE`, `SUPPORT` |
| `affected_existing` | An exact active entry is relationally affected through established provenance | `KEEP`, `REVISE`, `CLOSE`, `SUPPORT`; no indirect `ADD` |
| `visible_support_only` | State from another access partition is visible because its complete support is authorized | `SUPPORT` only |
| `referenced_close_only` | Historical compatibility shape used by preserved adapter/artifacts | `KEEP` or `CLOSE` |

The current runtime emits `affected_existing`; `referenced_close_only` remains because frozen
requests and the optional reconciliation adapter still consume it.

The scope controls what can happen to an issued entry, but it does not remove the requirement that
current Evidence establish the change. Existing provenance identifies the belief under review; it
does not authorize a new belief about an indirectly related Object.

## 6. What a State entry means

A State entry is the single fused current answer, or compact unresolved answer, to one material,
independently changing question about one Object. It has:

- stable lineage handle/entry ID;
- immutable natural-language dimension label;
- current statement;
- lineage version and immutable version ID;
- exact establishing Evidence closure and grounded Object IDs;
- optional independent corroborating Evidence;
- predecessor link for revisions/closures;
- formation mode (`observed` or Learning-generated `synthesized`);
- effective time and basis-quality flags;
- immutable creation and formation-context digests.

Examples of separate dimensions on one Project might be deployment approval status, rollback owner,
and a vendor dependency. They should not be fused merely because they appeared in the same record or
all influence “execution status.” The prompt's question-identity test asks whether plausible future
Evidence could change or close one answer while the other remains current. If yes, they are
different dimensions.

Relation ownership is similarly strict. Store an atomic predicate once under the Object it directly
characterizes. A recipient, cause, counterparty, or dependency remains a grounded participant. Do
not mirror the same relation under every mentioned Object. This canonical-locus rule is important to
downstream Learning and duplicate prevention.

## 7. Model-visible State operations

`UpdateObjectStateCall` groups all operations for one Object. Only one such call per Object is
allowed in a finalization.

### `ADD`

Create a new stable question and its first active answer. The call supplies a dimension, statement,
epistemic form, and one to sixteen issued basis Evidence handles. Trusted admission derives the
entry ID/version ID and all canonical lineage fields.

Use `ADD` only when no active entry answers the same stable question. Adding a duplicate question
instead of revising the issued lineage is rejected by State invariants or later evaluation.

### `REVISE`

Change the current answer to an existing exact question. The issued entry handle remains the stable
lineage identity; a new immutable entry version replaces the predecessor in the active set.

`support_mode=replace` means current operation Evidence fully establishes the new fused belief.
`support_mode=extend` means the new statement retains predecessor meaning and adds/reconciles a
material semantic change; the store carries forward the complete support closure within its limit.

A revision must be a complete new answer, not a patch fragment. It preserves factors that remain
current, removes only what current Evidence ends or contradicts, and adds only what current Evidence
establishes.

### `CLOSE`

End an active question with a disposition of `resolved`, `retracted`, or `no_longer_current`, a
grounded reason, and current Evidence. A closure creates an immutable version with a null statement
and removes the predecessor from the active set. Historical readers can still reconstruct the
lineage.

A terminal value does not automatically mean the question should close. If “deployment status” is
still a useful current question whose answer became complete, revise the answer to complete; close
only when the question itself no longer needs a current answer.

### `SUPPORT`

Attach one independently sourced trigger Evidence item to the exact active version without changing
the answer or creating a State version. Same-source repetition, Evidence already in the support
closure, stale replicas, and Evidence not bound to the entry's owning/grounded relationship are
rejected.

### `KEEP`

Explicitly state that an issued required-review entry remains current and unchanged. `KEEP` creates
no State effect, version, support edge, or action-budget charge. It is a semantic decision, not a
default escape hatch.

## 8. Mandatory current-world review

For every issued observed entry in `direct`, `affected_existing`, or compatibility close-only
scope, the runtime places its handle in `required_state_review_entry_handles`. Finalization must
provide exactly one disposition—`KEEP`, `REVISE`, `SUPPORT`, or `CLOSE`—under the correct owner.

Trusted code can enforce complete decision coverage even though it cannot deterministically decide
which semantic disposition is true. It rejects:

- an omitted entry;
- duplicate or conflicting dispositions;
- a disposition under the wrong Object;
- an operation outside the entry's write scope;
- a `KEEP` for a nonrequired handle.

A review-only response becomes `COMPLETED_NO_CHANGE` without State churn. This closes the old
partial-delta loophole in which a model could ignore stale entries and still return a valid-looking
subset of changes.

## 9. The model-facing request

`SemanticLoop._turn_request` produces `SemanticTurnRequest`. It is more constrained than the trusted
`ContextBundle` and contains:

- mode and phase;
- sanitized instructions and untrusted record text;
- capabilities and an exact `allowed_tools` list;
- visible Evidence handles in `model_evidence_handles`;
- source and Object context;
- current State contexts, write scopes, and required reviews;
- bounded historical State summaries when selected;
- activated Investigation handles;
- prior Search requests and compact deltas;
- model-visible signal-type definitions and authority ceilings;
- safe protocol issue codes or a frozen localized repair scope;
- remaining Search budget.

State-only runs remove current/historical Proposition records from the provider context even though
trusted Retrieval may have loaded them for closure and compatibility. The model-visible Evidence
boundary is also narrower than the complete trusted bootstrap: normally the trigger/previous/
reconciliation Evidence and explicit Search results are shown. Hidden context does not become write
authority merely because trusted code knows it exists.

The provider port is intentionally minimal:

```python
class SemanticModel(Protocol):
    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse: ...
```

`ScriptedProvider` records typed requests and returns deterministic fixtures. `CodexCliProvider`
renders the current tool schema/prompt, invokes the external CLI under a timeout, parses strict
structured output, and translates provider/protocol failures. The composition root never selects or
contacts it automatically.

## 10. Search is a continuation, not another model architecture

If `search_memory` is allowed, the model may return one `SearchCall` containing one to four unique
plain-language questions. It cannot select SQL, IDs, filters, weights, vector paths, or budgets.

Trusted runtime compiles those needs with existing anchors into a `SearchRequest` pinned to the
original snapshot. `PostgresRetrieval.search` executes the deterministic program portfolio, fuses
results, rehydrates canonical records, and returns coverage. The Semantic Loop journals the exact
request and result digest, merges newly exposed records, and makes the next stateless model turn.

Search safety rules include:

- at most the configured rounds;
- duplicate normalized questions terminate without further work;
- no-progress repeated result fingerprints terminate;
- question-mode State with exactly one candidate can become a hard Object scope;
- explicit source-detail, history, comparison, quote, or audit questions must Search raw Evidence
  instead of answering only from State prose;
- compact model deltas omit records already shown while the trusted exposure remains cumulative.

Search is not used to ritualistically reconfirm a complete current State answer. It exists for
missing meaning, source detail, history, proof, correction/conflict adjudication, or a precise
counterexample.

## 11. Trusted admission: where authority becomes canonical

The model response is still only a proposal. `TrustedAdmission` compiles it against an
`AdmissionContext` containing issued Evidence, Objects, Propositions, trigger handles, Object
Registry version, and exact current binding IDs.

For State, admission performs several classes of checks.

### Issuance and access

Every referenced handle must have been issued. Every cited/basis Evidence item is reloaded through
the canonical reader for the run's principal. An inaccessible, missing, cross-tenant, or stale-
snapshot record cannot become support.

### Object grounding and ownership

The target handle must identify an issued State target. Natural-language statements are normalized,
reserved citation markers are stripped/rejected, and Object references are grounded only against
issued candidates. Unresolved or ambiguous Person identities fail closed. `ADD` requires direct
target grounding; operations on an exact existing entry may use current Evidence overlapping its
immutable grounded provenance.

### Currentness and time

All-stale-replica bases are rejected. A new entry with only ambiguous event time is rejected.
Revisions compare reliable source effective times to predecessor support unless they are direct
source revisions. Older Evidence cannot silently replace newer current State.

### Epistemic form

Every current-wire `ADD` or `REVISE` declares:

- `governing_fact` for an unqualified fact permitted by every native signal type;
- `attributed_report` for a source-limited report or assessment;
- `qualified_synthesis` for a careful synthesis grounded in at least two source instances.

Trusted signal-type metadata sets an authority ceiling. A report-only signal cannot become a
governing fact. Attributed and synthesized entries receive an explicit textual qualifier if the
model omitted the reserved prefix, preserving the weaker authority in current State without a
separate schema column.

### Lineage and capacity

Admission derives deterministic entry IDs, version IDs, mutation digests, active-entry sets, and
formation context. It enforces unique dimensions/statements, one change per entry, complete support
closure, maximum entry/State characters, and the sixteen-operation/evidence limits. Synthesized
Learning entries cannot be recursively rewritten by ordinary observed-State work.

If a proposal is locally invalid, the runtime can ask for one bounded semantic repair using a
frozen scope that preserves valid siblings and required reviews. If the model response violates the
transport schema, the provider can receive one protocol-correction turn with safe issue codes. On
exhaustion, the run terminates without guessing.

## 12. State persistence

The trusted State compiler produces `ObjectLocalStateEffect` values. An effect freezes:

- owning Object ID/version;
- expected prior State version/effect digest;
- access-scope digest;
- ordered entry mutations;
- complete next active-entry-version set and digest;
- model-visible Evidence and Object formation lineage;
- exact turn and formation-context digests.

`PostgresObjectLocalStateStore.apply_effects` rechecks the Object and prior State under row locks,
validates current Evidence/access/transition authority, then appends:

- one row to `semantic_runs.object_local_state_effects` for the Object State version;
- one row per `ADD`, `REVISE`, or `CLOSE` in
  `semantic_runs.object_local_state_entry_versions`;
- optional independent rows in `object_local_state_entry_support_edges`.

There is no mutable “current entry” table. The latest authorized State effect carries the active
entry-version IDs; current State is reconstructed from that immutable set. This makes correction,
history, replay, and portable export auditable.

The store is partitioned by `access_scope_digest`. A principal sees the State whose complete support
is authorized in that scope, or a restricted support-only projection from another scope when its
Evidence remains visible. Access changes do not rewrite old effects.

Effect replay is keyed by `(tenant, semantic_run_id, effect_ordinal)` and exact digests. The same run
returns the existing receipt; changed effect bytes raise `ObjectLocalStateConflict`.

## 13. Journal, recovery, and failure meanings

`PostgresRunJournal` persists:

- immutable run/config/context/version digests;
- current run status and lease generation;
- every model attempt and exact request digest;
- completed response or safe error code;
- each Search request/result digest;
- frozen Investigation and Object State context;
- terminal `SemanticRunOutcome`.

Before making a new call, `SemanticLoop` replays previous attempts by reconstructing each turn and
checking its digest. If reconstructed bytes changed, it fails terminally rather than interpreting an
old response under a new prompt/context.

An attempt left `MODEL_INFLIGHT` after restart is indeterminate: the provider might have received
the call even though no response was durably recorded. Fyralis marks the run retryable with
`provider_call_indeterminate`; it does not call again inside the same semantic identity and risk
double-spending an external side effect.

Canonical State and Proposition stores use their own idempotent run receipts. The current default
does not hold one cross-store database transaction around provider, Investigation, and State work.
Instead, all proposals are validated before writes where possible, and each durable store enforces
replay identity. When changing ordering or adding another store, examine partial-commit and replay
tests explicitly rather than assuming global transactionality.

## 14. Outcomes

Every semantic run ends in a typed `SemanticRunOutcome`:

| Disposition | Meaning |
| --- | --- |
| `completed_with_writes` | State and/or explicit Proposition effects committed |
| `completed_with_investigations` | Only Investigation lifecycle effects committed |
| `completed_no_change` | Explicit no-change or review-only result |
| `abstained_no_write` | Model deliberately declined with complete trigger accounting |
| `answered` | Read-only answer with canonical citation bindings |
| `unresolved_no_write` | Search/finalization could not finish safely within bounds |
| `failed_retryable` | External/concurrent condition may succeed under a new workflow attempt |
| `failed_terminal` | Protocol, policy, or repeated invalidity makes this attempt final |

Assimilation outcomes also account for each trigger Evidence as contributed to canonical State,
contributed to an Investigation, no-change, or abstained. A plural batch cannot appear complete
while silently ignoring one member.

## 15. Read-only question answering

`QuestionAnsweringService.ask` is the public read path:

1. freeze current reconciliation coverage;
2. bootstrap an answer Retrieval snapshot;
3. run `SemanticLoop` in `{SEARCH, ANSWER}` mode;
4. recheck coverage;
5. re-bootstrap the same snapshot immediately before release to catch access/catalog drift;
6. reload every cited Evidence item under the current principal;
7. bind canonical document metadata when applicable;
8. strip reserved inline tokens and release structured segments/citations plus a trusted coverage
   statement.

The Semantic Loop can initially answer from bounded State, but factual segments must cite the full
Evidence support that establishes the selected State answer. Source-detail/history/audit questions
force raw Evidence Search. No question turn receives State or Memory write capability.

This separation is why State can be useful without becoming an independent citation authority.

## 16. Investigations

An assimilation turn can open up to the configured number of Investigations using issued focus
Objects and trigger Evidence. Trusted admission normalizes the question, grounds its Object
references, derives its access label from seed Evidence, and prevents duplicate exact identities in
one finalization.

On later assimilation, `PostgresInvestigationStore.activate` selects a bounded set using matching
Evidence and focus/lineage routes. The model may continue, resolve, or reject them. Resolved reusable
structure must be represented by related persistent State/Proposition work or related Evidence; a
model cannot simply declare an unsupported durable resolution.

Investigations are durable routing and working state, not canonical company truth. They should not
be rendered as facts in answers.

## 17. Scientific Learning

Two Learning generations are preserved:

- `PostgresLearningLoop` is an older explicit trajectory-to-State path used by historical gates.
- `PostgresScientificLearningLoop` is the current falsification-first discovery/test path and can be
  composed when the caller supplies a `ScientificLearningModel`.

The CompanyYear executor schedules Scientific Learning after a durable assimilation drain when the
loop is composed. It journals a frontier, freezes a Retrieval snapshot, processes durable seeds,
and can open an Investigation or write synthesized State through `PostgresLearningStateWriter`.

Scientific Learning consumes canonical grounded State history rather than a second Evidence-learning
ledger. Its trusted admission distinguishes trajectories, contextual nonpopulation records,
scientific roles, and a conservative Object-level episode identity. Synthesized entries retain
their exact State-version bases and Learning receipt digest and cannot recursively self-confirm.

This runtime is provider-free implemented and has bounded live evidence, but production-grade
interruption recovery, concurrency ownership, semantic Investigation dedupe, and a trusted business-
episode primitive remain explicitly deferred. Start with
[`semantic_loop/scientific_learning.py`](../../src/fyralis/semantic_loop/scientific_learning.py) and
the current TODO ledger before extending it.

## 18. The explicit Proposition Memory path

When `MEMORY_EDIT` is selected, the model can call:

- `remember(statement-with-citations)`;
- `same_as(target, evidence_handles)` for independent corroboration;
- `replace(target, new-cited-statement)`;
- `retire(target, cited-reason)`.

Trusted admission parses reserved Evidence citations, strips them from canonical meaning, reloads
Evidence, grounds Objects, checks mutable/corroboration target issuance, freezes current binding and
Object Registry versions, and compiles trusted `MemoryEdit` values.

`MemoryEditBatch` is order-independent and atomic: a target can be affected at most once and
duplicate remember semantics are forbidden. `MemoryLedger.apply` rechecks Object/binding versions,
Evidence access and identity, expected Proposition versions, duplicate meaning, and lifecycle
authority before appending a commit and semantic version.

Proposition rows retain basis versus corroborating Evidence, Object closure, derived access label,
version, supersession/retirement fields, creating run, and timestamps. Retrieval can return current
and historical Propositions with full Evidence closure.

Use this lane for compatibility or a concrete requirement that needs canonical reusable
Propositions. Do not enable both State and Memory edits in one ordinary run: the supported capability
sets intentionally prevent that accidental dual architecture.

## 19. Debugging the model/memory layer

When a semantic result is wrong, identify the first boundary that diverged.

### The model never had the needed information

Inspect:

- initial `ContextBundle` and Retrieval coverage;
- Object State snapshot and selected history;
- `SemanticTurnRequest.model_evidence_handles`;
- compact Search results and omissions;
- exact provider-rendered request if using the CLI adapter.

This is Retrieval/projection, not admission.

### The model had it but proposed the wrong operation

Compare the turn request to `SemanticTurnResponse.calls`. Ask whether the failure is dimension
identity, owner choice, currentness, operation selection, complete revision meaning, epistemic form,
or required-review coverage. Reproduce with a scripted response, then isolate live model behavior.

### The proposal was valid but trusted code rejected it

Inspect the journal attempt error code and localized repair scope. Follow the relevant path in
`TrustedAdmission.bind_object_states` or `bind_object_state_supports`. Confirm issued handles,
binding IDs, target scope, basis Object overlap, signal-type ceiling, event time, support closure,
and expected State version.

### Trusted code admitted an incorrect write

Inspect the compiled `ObjectLocalStateEffect`, not only the provider call. Verify entry mutations,
grounded Objects, active-entry set, formation context, and store transition checks. This is the
highest-risk defect because canonical bytes already changed.

### Replay called the model again

Compare workflow semantic run ID, journal request/config digests, attempt status, State receipt run
identity, and terminal outcome. A new attempt generation may legitimately have a new semantic run
ID; replay of the same completed semantic run should be call-free.

## 20. Tests to read and run

Use these as the executable specification:

- Tool and turn contracts:
  [`tests/semantic_loop/test_tool_contracts.py`](../../tests/semantic_loop/test_tool_contracts.py)
- Model orchestration, Search, repair, and journal replay:
  [`tests/semantic_loop/test_runtime_loop.py`](../../tests/semantic_loop/test_runtime_loop.py)
- Trusted model-to-canonical binding:
  [`tests/semantic_loop/test_trusted_admission.py`](../../tests/semantic_loop/test_trusted_admission.py)
- State store, lineage, access, and conflict behavior:
  [`tests/semantic_loop/test_object_states.py`](../../tests/semantic_loop/test_object_states.py)
- State capacity and complete review:
  [`tests/semantic_loop/test_state_capacity.py`](../../tests/semantic_loop/test_state_capacity.py)
- Investigation lifecycle:
  [`tests/semantic_loop/test_investigations.py`](../../tests/semantic_loop/test_investigations.py)
- State-backed question release:
  [`tests/answering/test_question_service.py`](../../tests/answering/test_question_service.py)
- Legacy Proposition atomicity/reference parity:
  [`tests/memory/test_postgres_ledger.py`](../../tests/memory/test_postgres_ledger.py),
  [`tests/memory/test_fault_atomicity.py`](../../tests/memory/test_fault_atomicity.py), and
  [`tests/memory/test_reference_parity.py`](../../tests/memory/test_reference_parity.py)
- Scientific Learning boundaries and replay:
  [`tests/semantic_loop/test_scientific_learning.py`](../../tests/semantic_loop/test_scientific_learning.py)
  and [`tests/semantic_loop/test_scientific_learning_boundaries.py`](../../tests/semantic_loop/test_scientific_learning_boundaries.py)
- Current composition/default capability:
  [`tests/app/test_compose.py`](../../tests/app/test_compose.py)

The benchmark/evaluation suites test semantic quality and scorer policy on larger frozen worlds.
They are essential before promotion, but they are not a substitute for the focused authority and
replay tests above.

## 21. Safe extension checklist

Before adding a new model tool or memory effect, answer these questions concretely:

1. Which run modes and exact capability sets may issue it?
2. Which canonical records and opaque handles may the model see?
3. What current Evidence grants authority, and what existing lineage can only identify a target?
4. How are tenant, access, currentness, Object ownership, Person identity, time, and epistemic
   strength rechecked outside the model?
5. Is the effect current State, canonical Proposition, noncanonical Investigation, synthesized
   Learning, or execution-only workflow state?
6. What stable ID, version, digest, and expected predecessor make it replayable?
7. Where is the store-owned idempotent receipt?
8. What happens if the process dies before call, during call, after response, after one store write,
   or before workflow acknowledgement?
9. How is the effect retrieved and how is it prevented from self-confirming?
10. Which historical producer/consumer, provider schema, prompt, migration, test, public snapshot,
    script, and artifact reader must change or remain compatible?

If those answers require several speculative abstractions, return to the smallest executable core.
The repository's strongest pattern is not model cleverness; it is keeping semantic judgment narrow
and surrounding it with explicit, replayable authority.
