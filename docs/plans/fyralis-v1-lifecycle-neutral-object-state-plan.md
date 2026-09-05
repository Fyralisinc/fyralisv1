# Fyralis v1 lifecycle-neutral Object State plan

- Status: preserved non-selected architecture. Lifecycle-neutral currentness-before-admission
  reconciliation is implemented and completed its bounded live qualification, but its activated
  E100 failed protocol integration and recalled only 17/59 checkpoint identities. DEC-20260830-220
  therefore restores the direct State path and removes lifecycle prediction there; the current plan
  is `docs/plans/fyralis-v1-direct-state-lifecycle-neutral-recovery-plan.md`. V6 versions only v5's demonstrated
  `release`/`released` morphology defect and passes 18/18 strict transport, semantic and compiler
  cases provider-free on clean committed bytes. The full eighteen-case, two-repetition live lane
  used exactly 36 calls with no retries: transport and compiler behavior passed 36/36. Its immutable
  raw semantic result is 27/36; digest-bound zero-call adjudication records 36/36 company meaning
  and operational behavior with no genuine model or compiler failure. The user waived the optional
  zero-call scorer replay and authorized E100. That run stopped at E089 after 106 successful calls
  when direct closure compilation produced inconsistent child versus parent Object grounding and
  the runner mishandled the resulting retryable route lease. Learning, projection and final scoring
  did not run. The production selector remained unchanged. This adapter remains preserved for
  compatibility and evidence but is not selected by E100 or production.
- Scope: remove `continuous` versus `episodic` from the active model-facing Object-State contract
  and derive State mutations from stable-question reconciliation, while preserving historical
  storage and receipts.
- Primary runtime: normal State-only assimilation and reconciliation.
- Learning boundary: Learning already does not choose `continuous` versus `episodic`; this plan
  proves compatibility without redesigning the scientific Learning decision contract.
- Proof boundary: provider-free contract, compiler, PostgreSQL, access, replay and Learning gates
  precede a separately authorized bounded live qualification. The 100-event world-model benchmark,
  activation, scale, deployment and production remain later gates.

## Core decision

Remove `continuous` versus `episodic` from the model-facing semantic contract entirely.

Every active State entry is:

> The current answer to one stable question about one Object.

The model declares desired current meaning. Trusted code derives storage mechanics:

```text
new stable question
-> ADD

existing handle + non-null changed answer
-> REVISE

existing handle + null answer + independent Evidence
-> SUPPORT

existing handle + null answer + duplicate or stale Evidence
-> NO_CHANGE

explicitly ended belief
-> CLOSE
```

The model never predicts how a belief will behave in the future and never emits a lifecycle label.

## Target semantic contract

The model-facing response contains four possible semantic outcomes.

### Existing belief

```text
- issued belief handle
- null current answer when unchanged, otherwise one complete changed answer
- supporting Evidence
```

The stable question comes from the issued belief context. The model does not repeat or rename it.

### New belief

```text
- stable question
- current answer
- establishing Evidence
```

### Ended belief

```text
- issued belief handle
- ending Evidence
- reason it is no longer useful current State
```

### No effect

```text
- each issued belief marked unaffected
- trigger Evidence handles marked no-change
```

The current semantic fields needed for authority, retained predecessor meaning, consequence and
Investigation handling remain. This change does not introduce a second model, ontology, persistent
claim layer or relationship store.

## V3 corroboration repair after the bounded v2 gate

The failed v2 live gate showed that a desired current answer alone did not reliably distinguish an
unchanged belief from a reporter-only paraphrase. V3 makes that distinction structural without
adding a second model or semantic layer:

1. An existing belief returns `current_answer: null` when its answer is unchanged.
2. Trusted parsing restores the issued predecessor answer byte-for-byte.
3. An existing non-null answer is therefore an actual answer change.
4. Trusted compilation derives SUPPORT for useful independent Evidence and NO_CHANGE for duplicate,
   stale or nonmaterial Evidence using the existing source-lineage authority.
5. A new belief still requires a non-null answer and is rejected otherwise.

`semantic_reconciliation_v3` preserves all fourteen company scenarios while requiring independent
corroboration, including restricted corroboration, to use the unchanged shape. It also versions two
scorer corrections: a new stable question is graded across question plus answer meaning, and
closure ending semantics are independent from literal wording. SR14 follows the active newsroom
epistemic ceiling and therefore closes the readiness assessment without fabricating governing
release status.

## V4 total issued-belief repair after the bounded v3 gate

V3 still permitted a sparse final response: the model could return one plausible effect while
silently omitting another issued stable question. Trusted code could not distinguish "unaffected"
from "forgotten," so SR01 and SR14 both compiled valid but incomplete State transitions.

V4 makes reconciliation total over the bounded set already issued in `current_beliefs`:

1. Every issued belief appears exactly once as `current`, `unaffected` or `remove`.
2. `current` means the answer changed or useful independent support was supplied. Existing unchanged
   support still uses `current_answer: null`.
3. `unaffected` means no answer or useful-support effect and requires an exact null/empty shape.
4. New beliefs use `current` and are considered only after every issued question is decided.
5. Trusted parsing rejects missing, duplicate, wrong-owner and malformed decisions.
6. `referenced_close_only` beliefs may only be `unaffected` or removed;
   `visible_support_only` beliefs must be `unaffected`.
7. The parser drops `unaffected` rows before constructing the existing typed
   `BeliefReconciliationOutput`; the compiler, State model, database and replay contract do not
   change.

`semantic_reconciliation_v4` preserves all fourteen v3 scenarios and historical bytes. It corrects
SR11 to require the SUPPORT mandated by policy alongside CLOSE, splits SR04's reordered phrase
fragments and versions ordinary singular/plural morphology for SR05. Contract-perfect v4 passes
14/14 strict transport/parser, semantic and compiler cases with zero provider calls. Focused tests,
adjacent State/composition/Learning integration and the complete repository suite pass after only
the five expected digest-bound preflights and the versioned 27,000-character compactness ceiling
were refreshed. This is provider-free proof, not live-model qualification.

## V5 currentness-before-admission repair after the bounded v4 gate

V4 made every issued decision explicit, but both SR14 responses still treated historical truth
compatibility as current usefulness: Harbor's successful release did not contradict the Council's
earlier readiness assessment, so the model marked it `unaffected`. The stable question had
nevertheless ended.

V5 makes the decision order explicit without changing the wire contract:

1. Decide whether every issued stable question still needs a useful current answer.
2. Remove a question established as resolved, fulfilled, withdrawn, replaced or otherwise ended.
3. If it remains active, return `current` only for a changed answer or useful independent support;
   otherwise return `unaffected`.
4. Only after those decisions, judge whether Evidence can establish new governing State.
5. Closure does not require or imply admission of replacement State. A completion signal may end a
   pre-event assessment, prerequisite or dependency without authorizing an unqualified completion
   belief.
6. Forecasts, plans, expectations and readiness claims do not prove that a question ended.
7. `referenced_close_only` evaluates only whether the exact issued meaning ended; it still cannot
   revise, support or add State.

The provider schema, total-decision parser, typed output, compiler, State model, PostgreSQL schema,
migrations, replay, selectors and Learning contract are unchanged. State-only prompt v30/protocol
v26 identify the changed semantic bytes.

`semantic_reconciliation_v5` preserves all fourteen v4 scenarios and adds four paired controls:
completion versus expectation, ended dependency versus enduring commitment, cleared blocker versus
broader execution status, and missed deadline revision versus closure. Scorer v5 separately fixes
the six digest-bound v4 false negatives through nonredundant issued identity, unordered phrase
meaning, narrow commitment/dependency synonyms and wording-independent ending semantics. V1-v4
benchmark and receipt bytes remain immutable.

Focused and adjacent provider-free gates pass 105/105, the five byte-bound Learning preflights were
refreshed as zero-call v56/v54/v62 artifacts, the final complete repository suite passes, and Ruff
plus strict mypy pass. Clean commit `0b34ba6d09d5262b092146c0d5cb7be79e4a033f` records 18/18
transport, semantic and compiler cases with zero calls and runtime digest
`852bf46fe2fabde245a8e0b1bbbaffb0740e2978e309ea82af8f546e5aaceb2f`. Receipt SHA-256 is
`a916d5f9a2a458204ceabe2c594c857d0a16479312bae25272cbffd966eb41cd`; prompt-log SHA-256 is
`760304e1003dc8b4bcb8612b438515523d772c6112cc0a64fbbe273c38134521`.

The runner exposes a three-repetition SR14/SR15 repair gate with an exact six-call cap. Passing it
cannot authorize E100. A subsequent full v5 gate is eighteen cases twice with an exact 36-call cap.
Neither live lane is authorized by provider-free proof.

### Bounded v5 repair result

The user authorized only the exact SR14/SR15 repair lane. Clean commit
`9333ab9c93dc324a05fbacea56af9dc00e3b6891` ran three repetitions per case using
`gpt-5.6-sol` medium with six physical calls, no retries and no stop condition:

- transport and strict parsing: 6/6;
- deterministic compiler behavior: 6/6;
- SR14 exact readiness-assessment CLOSE with no replacement release State: 3/3;
- SR15 forecast NO_CHANGE without premature closure: 3/3;
- raw semantic scorer: 3/6;
- zero-call adjudicated company meaning and operational contract: 6/6.

All three raw semantic failures are one scorer defect. The responses used ordinary noun phrasing
such as “Harbor's successful release ends the readiness assessment,” while the frozen requirement
used “released successfully.” V5's rooter maps `released` to `releas` but leaves `release` as
`release`. Topology, owner, issued identity, disposition, ending meaning, Evidence basis and CLOSE
compilation all passed. Preserve the raw failed receipt; do not rewrite it.

Raw receipt SHA-256 is
`a7a4f4c87000933f5833060c9982a7615e2587a54f38f9811caa986a3a67318a`; model-call-log SHA-256 is
`7e97d58f3510e03926f29bfbb65e79798490e28074e58fb5f9ac310521bad135`; adjudication SHA-256 is
`d205b4f1c4322aa11e73d8f146fdebee71c338f899985c331a42b4c9f75cdee6`.

This proves only repeatability of the repaired completion-versus-expectation pair. A full v5 live
gate still requires fresh explicit authority and must preserve or version-correct the scorer before
execution. E100 and every later activation or cleanup gate remain blocked.

### Full v6 live qualification result

V6 preserves every v1-v5 benchmark and receipt byte and versions only the narrow noun/verb
canonicalization demonstrated by the six-call repair. Clean commit
`090a57e1f647408b73f90ce55fc3c7274cb3efe1` passed all eighteen strict transport, semantic and
compiler cases provider-free with zero calls, `git_dirty=false` and runtime digest
`2e0dca7496f23847dad4094e8442649c37b5df8a2ed306eaf7f8cb590527ff70`.

The user then authorized the complete eighteen-case lane at two repetitions. It used
`gpt-5.6-sol` medium, exactly 36 physical calls, no retries and no stop condition:

- transport and strict parsing: 36/36;
- deterministic compiler behavior: 36/36;
- raw semantic scorer: 27/36;
- zero-call adjudicated company meaning: 36/36;
- zero-call adjudicated operational contract: 36/36;
- genuine model or compiler failures: zero.

Every raw miss had the exact expected owner and belief topology, exact Evidence accounting, no
unexpected semantic channel and the minimal expected compiled operations. Five removal reasons use
`ending`, which the frozen scorer omits from its ending forms; one uses `approval has been granted`;
two express an overdue commitment as still outstanding and not yet provided; and one relies on the
exact issued Harbor belief identity instead of repeating `Harbor` inside the removal reason.

Preserve the raw failed receipt and score. The bounded behavioral gate is qualified by the
digest-bound zero-call adjudication, but the scorer still requires a new version and zero-call
replay over these exact 36 stored outputs before E100 is reviewed. No more live semantic calls are
justified for this gate. E100, selector activation, scale, deployment, production and physical
cleanup remain separate and unauthorized.

### E100 attempt after the scorer replay was waived

The user explicitly waived the proposed zero-call scorer replay and authorized the frozen E100
runner. Clean commit `de0784685faf15233f20214e7027b616bf084f2c` passed its 100-event provider-free
infrastructure preflight with zero calls. The live lane then completed 106/106 provider calls before
stopping at E089. It had appended 89 Evidence items, settled 88 routes, reached four checkpoints and
executed twelve questions; ten questions answered and two Q-060 questions exhausted answer repair.

E089 says that Vanta archived the completed VL-4 review and no review remains active. The model
correctly closed the issued VL-4 review entry. Direct closure compilation put both VL-4 and Helios
on the child mutation but only VL-4 on its parent effect. Trusted persistence rejected the
inconsistent aggregate as `State-entry effect Objects do not match its operations`. The workflow
correctly made the outcome retryable, but `_drain_event` immediately polled while the route retained
its five-minute processing lease and incorrectly raised no-terminal-progress.

A zero-call disposable-clone diagnosis reproduced the exact compiler conflict with newly issued
handles. No Learning call, projection or final semantic score ran. The selector remained unchanged,
so this attempted E100 gate exercised the current canonical imperative State-only provider path and
the shared trusted admission compiler; it did not prove the lifecycle-neutral adapter end to end.

The scorer replay is no longer a prerequisite by user decision. Before another live E100 attempt,
repair and prove the parent/child grounding union, retryable-lease drain behavior and the two Q-060
answer rejections provider-free, then obtain fresh live authority. Do not resume the retained failed
database as final proof.

## Phase 1: Freeze the replacement contract

Create `semantic_reconciliation_v2`. Do not edit `semantic_reconciliation_v1`, its scorer, raw
receipts or adjudication.

For model-visible reconciled beliefs, replace:

```text
topic
lifecycle
statement
```

with:

```text
stable_question
current_answer
```

Contract rules:

1. A new belief supplies `stable_question` and no belief handle.
2. An existing belief supplies its issued handle and no new stable question.
3. The runtime obtains an existing belief's question from its issued context.
4. Existing belief identity cannot be renamed or transferred to another Object.
5. The model continues selecting natural owner, current meaning, Evidence and explicit removal.
6. The model does not select `ADD`, `REVISE`, `SUPPORT`, `CLOSE`, `NO_CHANGE` or lifecycle type.

Internally, `stable_question` initially maps to the existing State `dimension` field and
`current_answer` maps to `statement`. This avoids a database migration and preserves the existing
State-entry lineage as the only belief primitive.

Primary contract changes belong in:

- `src/fyralis/semantic_loop/belief_reconciliation.py`
- `src/fyralis/providers/codex_cli.py`
- focused provider and reconciliation tests

## Phase 2: Remove lifecycle from the provider boundary

Update the reconciliation prompt, exact payload, strict schema and parser:

1. Delete the lifecycle instruction section.
2. Remove lifecycle from current-belief payloads.
3. Remove lifecycle from new-belief output schema.
4. Stop parsing lifecycle from provider responses.
5. Replace lifecycle wording with:

   ```text
   Every belief is the current answer to one stable question.
   Revise it while that question remains useful.
   Remove it when the belief should no longer be active.
   ```

6. Preserve owner, authority, currentness, Evidence accounting, support and removal instructions.
7. Advance the reconciliation and State-only protocol versions. Preserve every old protocol and
   request artifact.

Provider acceptance tests must prove:

- the generated reconciliation schema contains no lifecycle field;
- ideal v2 output validates against the exact strict schema;
- parsing round-trips to the exact expected typed output;
- existing beliefs use issued handles rather than restated question strings;
- historical v1 artifacts and digests remain unchanged.

## Phase 3: Make compilation lifecycle-neutral

Modify deterministic reconciliation compilation:

- New belief -> `StateEntryAdd` with its stable question mapped to `dimension`.
- Existing handle plus changed answer -> `StateEntryRevision`.
- Existing handle plus byte-identical answer and independent trigger -> `StateEntrySupport`.
- Existing handle plus byte-identical answer and same-lineage, stale or already-attached Evidence ->
  mechanical no-change.
- Explicit removal -> `StateEntryClosure`, regardless of the predecessor's stored lifecycle value.

During compatibility, new additions may receive the internal legacy value `continuous`. The value
must not be provider-visible or influence compilation, candidate selection, closure authorization
or benchmark scoring.

Preserve trusted checks for:

- issued Object, belief and Evidence handles;
- natural write scope;
- active predecessor identity;
- normalized stable-question uniqueness;
- duplicate current answers;
- complete trigger accounting;
- independent support provenance;
- temporal non-regression;
- access visibility;
- one update call per Object;
- the existing operation and character bounds.

## Phase 4: Generalize referenced closure safely

2026-09-03 amendment: the aggregate sixteen-entry read bound in item 9 below and its Phase 8
regression are superseded by DEC-20260903-261. The current loader returns every matching visible
active entry; per-Object mutation limits and application prompt guards remain independent.
The original plan text is preserved for provenance. See the subsequent repair scope in
`docs/plans/claim-fidelity-500-qualification-20260903.md`.

Replace:

```text
load_referenced_episodic(...)
```

with:

```text
load_referenced_active(...)
```

The PostgreSQL query should select active beliefs whose grounded Object references intersect the
directly changed Objects. Remove only the lifecycle predicate.

Preserve these controls:

1. Current active State version only.
2. Exact tenant and frozen access scope.
3. Frozen Object and Evidence snapshot.
4. Explicit grounded-Object intersection.
5. Directly targeted Objects excluded from the indirect set.
6. Returned Objects remain `referenced_close_only`.
7. Referenced candidates may only be closed, never added, revised or supported.
8. Admission rechecks the active predecessor and reference binding in the write transaction.
9. Use the existing sixteen-operation ceiling as a fail-closed referenced-entry bound; never
   silently truncate potentially affected beliefs.

Remove the episodic requirement from both cross-owner closure gates:

- semantic admission;
- PostgreSQL State-effect admission.

The resulting authority rule is:

```text
active issued belief
+ exact reference to a directly affected Object
+ visible ending Evidence
+ referenced-close-only scope
-> closure may be considered
```

## Phase 5: Preserve physical compatibility

Do not remove or rewrite Migration 014 during the semantic repair.

Preserve initially:

- `ObjectLocalStateLifecycle`;
- the `lifecycle` database column;
- existing `continuous`, `episodic` and historical `NULL` values;
- lifecycle fields in immutable stored records and digests;
- existing State entry/version identity and history;
- old provider protocols and benchmark receipts;
- the imperative State provider as an unselected compatibility path.

Once runtime behavior no longer branches on the column, it becomes inert compatibility metadata.
A later forward migration may remove it only after all readers, writers, exports, replay fixtures,
public contracts and activated databases have been audited.

No historical migration, State row, failed receipt or artifact is rewritten.

## Phase 6: Prove Learning compatibility

The current Learning model contracts already select learned meaning and an add/revise/close
transition without choosing `continuous` or `episodic`. Do not redesign scientific Learning in this
change.

Provider-free Learning gates must prove:

1. A synthesized stable question can be added.
2. Its current answer can be revised.
3. It can be closed when no longer valid.
4. Existing observed-versus-synthesized formation authority remains enforced.
5. State-version and learning-receipt provenance remain exact.
6. Restart and replay make no additional provider calls.
7. Access changes cannot expose or mutate unavailable synthesized State.

Internal error wording such as `lifecycle target` may become `State transition target` only where
changing it cannot invalidate historical receipt identity. Otherwise defer wording cleanup.

## Phase 7: Build behavior-based benchmark v2

Preserve `semantic_reconciliation_v1` exactly. Add v2 with separate semantic and compilation
scores.

### Semantic score

Measure:

- correct natural owner;
- correct stable-question meaning, not exact spelling;
- correct current-answer meaning;
- correct existing-handle reuse;
- correct active-versus-ended judgment;
- complete material claim decomposition;
- permitted Evidence basis: trigger plus visible predecessor basis;
- no unexpected additional belief or output channel.

For an existing belief, identity is its issued handle. For a new belief, the scorer uses owner plus
versioned stable-question and answer meaning requirements. It must not treat orientation wording as
database identity.

### Compilation score

Measure:

- correct `ADD`, `REVISE`, `SUPPORT`, `CLOSE` or `NO_CHANGE`;
- exact issued handle use;
- one update call per Object;
- minimal write count;
- complete trigger accounting;
- no lifecycle field or lifecycle-dependent decision.

### Required longitudinal sequences

1. Service health: `degraded -> recovering -> healthy`, one lineage and two revisions.
2. Legal blocker: add while pending, support while unchanged, close after approval.
3. Same-source duplicate: no new version or support edge.
4. Stale Evidence: no regression.
5. Independent corroboration: one SUPPORT edge and no new version.
6. Multi-meaning Evidence: revise an existing status and add a separate dependency.
7. Release completion: close readiness assessment and establish current release status.
8. Cross-owner closure of a historically `continuous` entry.
9. Cross-owner closure of a historically `episodic` entry; behavior must be identical to case 8.
10. Restricted support and closure without visibility leakage.
11. Restart and exact replay with zero additional model calls.
12. Learning-produced add/revise/close behavior under the unified State semantics.

## Phase 8: Provider-free validation

Run gates in this order:

1. Typed contract validators.
2. Exact strict-schema/parser round-trip.
3. Deterministic compiler action matrix.
4. Referenced-active selection and sixteen-entry fail-closed bound.
5. Direct and cross-owner closure admission.
6. Access and restricted-Evidence tests.
7. PostgreSQL add/revise/support/close/restart/replay.
8. Learning add/revise/close compatibility.
9. Composition proof for one model call and no dual write.
10. Benchmark v2 contract-perfect execution.
11. Ruff and strict mypy for touched modules.
12. The relevant integration gate.
13. One complete repository suite because the State contract, provider boundary and composition
    path changed.

Refresh affected zero-call preflights as new versions. Never rewrite an old preflight or receipt.

## Phase 9: Bounded live qualification

Only after committed-clean provider-free proof:

1. Obtain a fresh explicit live-call cap.
2. Run the frozen current-version cases with predeclared repetitions.
3. Disable retries.
4. Preserve every prompt, schema, response and failure.
5. Score transport, company meaning and deterministic compilation separately.
6. Do not change prompts, scoring or expectations during the run.
7. Require every attempt to pass before proceeding.

The bounded receipt does not authorize the 100-event benchmark, scale, deployment or production.

### Bounded v3 result

The committed-clean v3 lane ran all fourteen cases twice in exactly 28 no-retry calls using
`gpt-5.6-sol` at medium reasoning:

- transport and strict parsing: 28/28;
- raw semantic score: 20/28;
- raw compiler score: 22/28;
- target ordinary/restricted corroboration: 4/4 exact null-unchanged SUPPORT;
- adjudicated company meaning: 26/28;
- adjudicated operational contract: 24/28.

Two lexical scorer misses and two SR11 benchmark-policy conflicts do not change the failed decision.
SR01 twice collapsed an issued execution-status revision and a new Legal dependency into one new
belief. SR14 twice returned NO_CHANGE instead of closing the exact readiness assessment issued under
`referenced_close_only`. E100 and every later activation/cleanup gate remain blocked.

### Bounded v4 result

The committed-clean v4 lane ran all fourteen cases twice in exactly 28 no-retry calls using
`gpt-5.6-sol` at medium reasoning:

- transport and strict parsing: 28/28;
- every issued belief explicitly decided: 20/20;
- raw semantic score: 20/28;
- raw compiler score: 26/28;
- adjudicated company meaning: 26/28;
- adjudicated operational contract: 26/28;
- SR01 required REVISE plus ADD decomposition: 2/2;
- SR14 required referenced CLOSE: 0/2.

Six raw semantic misses are digest-bound scorer false negatives with correct compiler behavior.
They cover redundant detail placement, entailment, morphology, issued-identity context and phrase
order. The remaining failure is genuine under the frozen contract: both SR14 responses explicitly
returned the issued assessment as `unaffected` and compiled to NO_CHANGE. V4 therefore solved silent
omission but not the authority/currentness judgment for ending a pre-release assessment. E100 and
every later activation/cleanup gate remain blocked.

## Phase 10: Activation and cleanup

After a perfect bounded live gate:

1. Select the lifecycle-neutral reconciliation path with a qualified provider contract at the
   sole application composition root.
2. Verify CompanyYear selects the same path and same caller-owned provider instance.
3. Run the 100-event world-model benchmark under separately approved authority.
4. Verify Learning, questions, Retrieval, Search, access and replay as separate gates.
5. Scan every producer and consumer of direct provider-authored State operations.
6. Retire the imperative assimilation path only after E100 passes.
7. Remove lifecycle from public State-add and context contracts only after compatibility proof.
8. Add a forward migration to remove the physical column only if it remains semantically inert and
   every activated database has passed the cleanup gate.

## Acceptance criteria

The semantic repair is provider-free complete only when:

- no reconciliation prompt, payload, schema, parser or scorer contains lifecycle classification;
- every ideal v5 response passes the exact provider boundary;
- every issued stable question receives exactly one current, unaffected or removal decision;
- missing, duplicate, wrong-owner and malformed unaffected decisions fail closed;
- all storage operations are derived deterministically;
- any active referenced belief can be considered for close under exact authority checks;
- historical `continuous`, `episodic` and `NULL` entries behave identically when revised or closed;
- service health revises one lineage instead of closing and recreating it;
- temporary blockers close when ended without requiring an upfront type;
- support and no-change create no unnecessary State versions;
- restricted Evidence cannot broaden State visibility;
- Learning add/revise/close, restart and replay remain exact;
- every v1-v4 benchmark, migration and historical receipt digest remains unchanged.

Live promotion requires a separate perfect bounded receipt. E100, selector activation, deployment
and production require their own later gates.

## Significant-change lifecycle accounting

### Add

- Reconciliation v2 request/response contract.
- V3 nullable unchanged-answer wire contract.
- V4 total issued-belief decision wire contract.
- V5 currentness-before-admission semantic ordering with the unchanged v4 wire contract.
- Behavior-based benchmarks and scorers v2 through v5.
- Referenced-active selection tests.
- New versioned provider-free and, when separately authorized, live receipts.

### Modify

- Reconciliation prompt, payload, schema and parser.
- Declarative compiler.
- Current qualification runner and scorer selection.
- Referenced closure selection.
- Admission and persistence closure authorization.
- Composition selector only after qualification.
- Current-position, decision, TODO, learning and plan records during implementation closeout.
- V5 changes only prompt ordering, qualification/scorer selection and version markers; it does not
  modify the payload, schema, parser, compiler, persistence or composition selector.

### Supersede

- Model-visible lifecycle classification.
- Lifecycle-based referenced-closure filtering.
- Exact topic-label semantic scoring.
- V2's string-only representation of both unchanged and changed existing answers.
- The conflicting v2 press-room expectation as the current qualification rule.
- Sparse existing-belief output and v3 as the current qualification contract.
- V4 as the current provider-free qualification contract; its live result remains immutable.

### Retire during semantic cutover

- Lifecycle in the active reconciliation response.
- Lifecycle instructions in the active reconciliation prompt.
- Lifecycle predicates in active cross-owner closure selection and admission.
- Reporter-only paraphrase as a valid representation of an unchanged answer.
- Omission as an implicit unaffected decision.

### Preserve

- Evidence and Source Descriptors.
- Object identity and access authority.
- State entry/version identity and history.
- Dimension and statement database fields.
- Support edges.
- Migration 014 and all historical rows.
- Historical lifecycle values and receipts.
- Frozen v1-v3 benchmark bytes, raw live receipts and adjudications.
- PostgreSQL temporal, access and replay guards.
- Learning receipt and formation provenance.
- Imperative compatibility code until its exact cleanup gate.

### Delete initially

- Nothing.

### Defer

- Physical lifecycle-column removal.
- Public lifecycle-enum removal.
- Historical backfill or data rewrite.
- Imperative-path deletion.
- E100, scale, deployment and production activation.
- Any v4 live repeat until changed frozen bytes, clean provider-free proof and a fresh explicit cap.

## Explicit non-goals

Do not add in this change:

- a second LLM or verifier;
- prompt examples tailored only to the failing fixtures;
- a global ontology or stable-question registry;
- persistent atomic claims;
- a relationship graph;
- embeddings or a new retrieval service;
- dual reads or dual writes;
- background lifecycle reclassification;
- schema configuration for hypothetical future behaviors.

The smallest complete result is one lifecycle-neutral total current-belief contract, one
deterministic compiler, one access-safe referenced-active closure path and one behavior-based
qualification gate.

## 2026-08-30 supersession boundary

This plan's model-facing insight remains accepted: lifecycle prediction is unnecessary. Its second
semantic adapter and total reconciliation wire contract are no longer the active E100 solution.
They remain intact for historical receipts, focused experiments and possible explicitly authorized
reuse. The direct-State recovery applies the accepted lifecycle-neutral principle to the simpler
existing product contract without a benchmark-issued stable-question catalog.
