# Fyralis v1 — core-first Object-centered Semantic Loop plan

- **Status:** approved implementation plan, revision 2
- **Date:** 2026-08-15
- **Implementation state:** P0-P4 complete; the dossier is retired; narrow P5a is provider-free complete
- **Live-model authority:** the one authorized 15-call P4 assay is complete; no further live call is authorized
- **Canary limit if later authorized:** fresh digest-separated open run, at most 1,000 signals

## 1. Purpose

This plan governs the next Semantic Loop repair after the preserved v11 CompanyYear run. It revises
the earlier proposal with the reviewer's mandatory amendments and makes one implementation priority
explicit:

> Prove the semantic core before building persistent working-state machinery around it.

## Revision 2 amendment — minimal Object state that activates precise Search

The failed P4 dossier gate disproved a presentation hypothesis: indexing already-issued historical
Evidence by Object did not make the model use that Evidence. It did **not** disprove the
Object-centered model. The reviewer and user subsequently approved a different, narrower
hypothesis:

> Preserve a compact, Evidence-cited, noncanonical working state only for Objects touched by the
> current signal. When a later trigger makes that state suggest a recurrence, dependency, contrast
> or change, the same Semantic turn asks a precise Object-relative Search question and canonical
> Memory still cites the retrieved Evidence itself.

The authorized P5a core is deliberately smaller than the cancelled Observation View design:

1. one append-only full-replacement Object-state effect table and one frozen journal field;
2. one flat `update_object_state` call using the existing issued Object and Evidence handles;
3. targets derived only from Objects bound to current trigger Evidence and, for reconciliation, its
   predecessor Evidence;
4. prompt v12 guidance that compares trigger Evidence with current Object state and asks precise
   historical Search questions in the same Semantic run; and
5. existing Search, canonical exposure, trusted grounding, Memory admission and replay machinery.

It adds no Object-view projection, considered-through cursor, rebase algorithm, background worker,
state ontology, second retrieval domain or canonical truth path. Object state is advisory
orientation only. It cannot support a Proposition or Answer; a later Memory action must retrieve
and cite the original Evidence.

Provider-free acceptance is now proven: an early Atlas stall creates only Object state; fourteen
later routine Atlas records push that Evidence outside the next bootstrap; a later Atlas stall sees
the prior state, asks a precise historical question, Search recovers the omitted Evidence, and one
new Proposition cites exactly the old and new Evidence. Access-scope isolation, append-only version
replacement, idempotent replay, frozen journal reconstruction, target binding, current-trigger
citation and action-local Person identity authorization are separately tested.

This is system-mechanism proof, not live-model quality. No real model was called and the 1,000-signal
canary remains unauthorized. The broad P5 Observation View, its cursor/rebase/worker machinery and
the retired dossier remain cancelled.

### Revision 2 lifecycle inventory

| Category | Current disposition |
|---|---|
| Added | Minimal Object-state effect store, one update call, frozen run context, prompt v12 policy and provider-free proof |
| Changed | Semantic runtime, trusted admission, provider transport, write outcome, active composition, CompanyYear prompt digest and public contract snapshot |
| Retired | No active dossier was restored; the failed dossier remains inactive |
| Preserved | Evidence, Objects, canonical Memory, Retrieval/Search, Investigation Frontier, flat protocol, localized repair and historical receipts |
| Still cancelled | Persistent Observation Views, cursors, rebasing, workers, convergence machinery and broad background rescans |
| Deferred | Cross-principal state sharing, explicit state deletion/retirement and live-model qualification until a measured case justifies them |

## Implementation status — 2026-08-15

P0-P3 and both halves of P4 are complete. The flat capability-shaped call protocol, one bounded
protocol correction, localized zero-to-many semantic repair and Investigation auto-carry remain in
the active core. The on-demand handle-only Object dossier passed provider-free safety and replay
proof, but failed the authorized paired live semantic-value gate: it was strictly better on zero of
the two predeclared hard cases. The active Semantic Loop therefore no longer constructs dossiers.
The compatibility types, projection support and frozen assay reader remain evaluation-only so the
receipts stay inspectable; TODO-20260815-033 owns their eventual deletion.

The live gate used 15 successful real-model calls: a three-call current-schema smoke and six paired
baseline/dossier cases (12 calls). All 12 paired calls parsed, both lanes had zero authority
failures, disagreement was preserved, routine copying did not increase and dossier prompt growth
was 5.8514%. Nevertheless, neither delayed relevance nor distributed cross-Object emergence caused
older Evidence to participate in Memory in either lane. P4 therefore selected "Dossier adds no
material value." P5 is cancelled, P6 cleanup has started at the active composition root, and P7 is
not authorized. Historical response envelopes remain readable through the existing compatibility
adapter; TODO-20260815-032 owns its separate eventual removal.

The current core is:

1. a provider protocol that exposes only the small set of semantic operations legal for the current
   turn;
2. localized repair that preserves valid semantic work instead of regenerating a complete draft;
   and
3. minimal Object-local working state that orients a later turn and activates precise Search without
   becoming Evidence or Memory. The earlier dossier remains retired from active composition.

The broad persistent Object Observation View was not implemented. P4 failed its prerequisite
semantic-value gate, so that P5 remains cancelled. Revision 2's P5a is a new, separately approved
hypothesis with a much smaller persistence and authority surface.

This plan does not resume, reinterpret or modify the preserved v4, v6, v7, v8, v9, v10 or v11
execution bundles. Changed runtime bytes require a new execution identity and a fresh digest.

## 2. Evidence motivating the change

The latest preserved v11 run proved selectivity containment but failed semantic usefulness:

- 1,000 native records and 985 Evidence rows were processed;
- only seven Propositions were present;
- no routine Evidence became Proposition basis;
- labelled durable holdings in the frozen evaluation slice were missed;
- all five checkpoint scores failed; and
- 31 of 97 real-model calls failed strict provider schema validation, leaving failed batches and a
  retryable batch after workflow retry.

Earlier runs exposed the opposite failure mode. A compact six-action response containing useful
multi-Evidence synthesis was rejected over deterministic grounding and repaired into nineteen mostly
record-level memories. Routine retention then rose sharply and compression collapsed.

Together, these runs show three distinct problems:

1. **Transport fragility:** the model is asked to construct a large nested response with fields that
   are irrelevant to the current turn.
2. **Repair instability:** one invalid item can destroy valid siblings and change the semantic
   topology of the entire result.
3. **Missing local organization:** routine Evidence is either ignored or promoted too early because
   the model lacks a compact Object-centered view of related observations and unresolved questions.

The response is not to add a larger ontology, a second truth graph or a background pattern engine.
It is to simplify the model boundary, preserve good model work, and test whether better organization
of existing governed records solves the semantic problem.

## 3. Architectural boundary

### 3.1 Canonical authority remains unchanged

```text
Evidence       immutable source occurrences and revisions
Objects        governed persistent identity
Propositions   admitted durable company understanding
```

Only those records and their admitted links are canonical.

### 3.2 Noncanonical semantic working state

```text
Investigations             material unresolved questions
Object Observation Views  optional Evidence-derived local observation cache
```

Investigations remain noncanonical. Object Observation Views do not exist until the post-dossier
gate authorizes them.

### 3.3 Execution-only state

```text
retrieval snapshots
opaque run handles
provider attempts
repair scopes and frozen sibling digests
validation diagnostics
journal and replay receipts
evaluation artifacts
```

Execution state never becomes a second source of company truth.

## 4. Core-first rule

### 4.1 Core phases

Phases P0 through P4 are the core:

```text
P0  freeze contracts, fixtures and gates
P1  capability-shaped flat provider protocol
P2  item/subset semantic repair
P3  on-demand Object dossier
P4  provider-free and bounded semantic value gate
```

### 4.2 Work forbidden before P4 passes

Do not implement any of the following before the P4 gate:

- an Object-view migration or persistent Object-view tables;
- Object-view repositories, projections or effect application;
- considered-through cursors;
- view rebasing;
- a background worker, queue or scheduler;
- a convergence subsystem or multi-seed bridge service;
- a new retrieval architecture;
- an Object-state ontology or typed workflow-state framework;
- broad live CompanyYear execution; or
- compatibility dual-writes between old and new provider protocols.

Tests and evaluator fixtures for later phases may be specified during P0, but runtime implementation
must remain blocked.

### 4.3 Persistence authorization rule

P5 may start only when P4 proves both:

1. Object-centered organization materially improves reasoning over the same governed records; and
2. repeatedly reconstructing the useful local context from Evidence is sufficiently costly or
   lossy that a persistent Evidence-derived cache is justified.

A dossier improvement alone does not automatically authorize persistence if the on-demand dossier is
already adequate.

## 5. End-to-end target flow

```text
source signal
    |
    v
immutable Evidence append
    |
    v
Object resolution and Evidence bindings
    |
    v
route + frozen Retrieval bootstrap
    |
    +--> current Propositions
    +--> relevant Evidence
    +--> Objects and binding handles
    +--> relevant Investigations
    +--> optional Observation View only after P5
    |
    v
deterministic Object dossier index
    |
    v
provider receives one capability-shaped schema
    |
    +--> Search-only response, or
    +--> final semantic calls, or
    +--> Answer/abstain
    |
    v
protocol validation
    |
    +--> one bounded protocol correction if structurally invalid
    |
    v
independent call admission
    |
    +--> one bounded zero-to-many local repair for invalid scope
    |
    v
recombine frozen siblings + repaired scope
    |
    v
whole-set validation
    |
    v
atomic accepted effects
    |
    +--> canonical Memory
    +--> Investigation working state
    +--> optional Observation View effect only after P5
    |
    v
journal terminalization and same-partition release
```

Only Search may interrupt the provider loop. Every other accepted effect is buffered and applied
after complete validation.

## 6. Non-negotiable invariants

1. Provider-visible capability is not trusted authority. Admission rechecks every handle, citation,
   access boundary, identity, frozen selection and lifecycle target.
2. Assimilation does not gain `replace` or `retire` merely because schemas become dynamic. Those
   operations appear only when deterministic lifecycle authority exists.
3. A model response never supplies canonical IDs, versions, digests, access labels, binding
   sequences or concurrency metadata.
4. One invalid semantic call cannot cause unrelated valid calls to be regenerated.
5. Local repair may return zero, one or several replacement calls.
6. Whole-set admission and effect application remain atomic after local repair.
7. The dossier is an index over issued records. It does not duplicate or expand hidden records.
8. Observation Views, if authorized later, are Evidence-derived and noncanonical. They are neither
   citation authority nor accepted durable knowledge.
9. A future canonical action informed by an Observation View must Search or rehydrate original
   Evidence and cite issued Evidence handles.
10. Plural perspectives are preserved. The system must not turn disagreement into false consensus.
11. A same-partition run cannot start while a prior accepted run has unapplied canonical or
    working-state effects.
12. Historical migrations, failure bundles, receipts and frozen fixtures are evidence and are not
    rewritten.

## 7. P0 — freeze contracts, fixtures, metrics and cleanup inventory

### 7.1 Contract inventory

Before implementation, enumerate every current producer and consumer of:

- `SemanticTurnResponse`;
- `SemanticFinalization`;
- `SearchCall`;
- all Memory and Investigation provider call types;
- provider JSON-schema generation;
- prompt projection;
- journal attempt response serialization;
- evaluation call ledgers;
- workflow outcome/disposition classification;
- CompanyYear model-call and frontier diagnostics;
- assay and replay scripts;
- public API snapshots; and
- frozen execution-bundle readers.

The inventory must name the current file, role, new contract and retirement disposition. A broad
`rg` scan is required again at cleanup; the initial inventory is not assumed complete forever.

### 7.2 Freeze historical evidence

Preserve read-only fixtures from the available v6, v9 and v11 receipts:

- the exact rejected v6 compact six-action finalization where available;
- a v9 overactivation/overmaterialization slice;
- v11 protocol-failure counts, holding misses and checkpoint outcomes; and
- prompt-size and call-accounting records.

Do not fabricate unavailable raw provider bytes. A synthetic response reproducing a recorded failure
shape must be labelled synthetic and cannot be described as exact v11 replay.

### 7.3 Capability matrix

Freeze a table for every turn phase:

| Turn state | Allowed provider operations |
| --- | --- |
| Search available and requested | `search_memory` only |
| Assimilation finalization, no lifecycle authority | `remember`, eligible `same_as`, Investigation operations, `no_change`, `abstain` |
| Reconciliation with mutable targets | prior set plus `replace` and `retire` constrained to issued mutable handles |
| Reconciliation without mutable targets | no `replace` or `retire` |
| Question finalization | `answer`, `abstain` |
| Question Search turn | `search_memory` only |

Investigation operations appear only for Investigations deterministically issued and actionable in
that turn. The schema engine may support other modes later, but the protocol migration must not
broaden current authority without separate evidence and tests.

### 7.4 Core fixture matrix

Create provider-free fixtures for:

1. valid multi-action finalization;
2. structural response correction;
3. zero-replacement repair;
4. one-replacement repair;
5. one-to-many repair;
6. smallest connected set-conflict repair;
7. ordinary Object evolution;
8. plural disagreement;
9. a direct durable fact;
10. delayed Evidence promotion;
11. a distributed cross-Object relationship; and
12. same-partition crash recovery between accepted effect families.

The distributed case must have two variants:

```text
presentation-controlled
    all bridge Evidence is already issued; tests dossier organization

retrieval-realistic
    ordinary Retrieval must discover the bridge; tests exposure coverage
```

This prevents a Retrieval miss from being misdiagnosed as a dossier failure.

### 7.5 Predeclared quality metrics

Define exact calculations and denominators before running a model:

- durable holding recall;
- unsupported canonical action rate;
- routine Evidence-to-Proposition promotion rate;
- multi-Evidence Proposition rate;
- current local-state recall;
- unsupported Observation View content;
- plural-perspective preservation;
- false-consensus rate;
- stale-observation retention;
- view/Proposition duplication;
- view/Investigation duplication;
- Evidence-to-view compression;
- view-update selectivity;
- incremental-versus-rebased view divergence;
- latent Evidence promotions; and
- rendered prompt size by component.

`latent_evidence_promotion` means that an earlier Evidence item produced no Proposition, influenced a
noncanonical Investigation or Observation View, and later became cited basis alongside newer
Evidence in a canonical Proposition. This is participation evidence, not proof of causal necessity;
paired ablation is required for a causal claim.

### 7.6 P0 gate

P0 passes only when:

- the contract inventory is complete enough to trace every current runtime composition root;
- all fixtures are frozen and labelled by proof level;
- all quality metrics have deterministic definitions;
- the capability matrix is accepted; and
- the old-to-new lifecycle table in section 15 has an owner and cleanup gate for every temporary
  compatibility item.

## 8. P1 — capability-shaped flat provider protocol

### 8.1 Internal semantic call contract

Replace the provider mega-envelope with one internal ordered list:

```python
SemanticTurnResponse(calls: tuple[SemanticCall, ...])
```

The internal semantic variants are:

```text
search_memory
remember
replace
same_as
retire
open_investigation
continue_investigation
resolve_investigation
reject_investigation
no_change
abstain
answer
```

Keep the canonical lifecycle names `replace` and `same_as`. Do not introduce aliases such as
`revise` or `support` that would create needless compatibility work.

### 8.2 Transport schema generation

Build one small deterministic schema factory from:

```text
run mode
turn phase
Search availability
issued mutable Proposition handles
issued corroboration Proposition handles
issued actionable Investigation handles
```

The generated schema includes only legal call variants. Handle fields use enums containing only the
issued eligible opaque tokens for that operation.

Do not create a permanent class for every combination. The implementation should generate the
small JSON schema from a finite mapping of call definitions and the current handle sets.

### 8.3 Structural rules

- `search_memory` is exclusive and may appear only when Search remains available.
- Final effect calls cannot contain Search.
- `no_change`, `abstain` and `answer` are terminal and exclusive from effect calls.
- Question mode never exposes Memory or Investigation mutation operations.
- `replace` and `retire` are absent when no mutable target exists.
- `same_as` targets are constrained to issued corroboration handles.
- Omitting an activated Investigation is legal auto-carry, not a schema failure.

### 8.4 Investigation auto-carry

An issued Investigation omitted from the provider response:

```text
remains unchanged
records no progress effect
does not advance its semantic watermark
does not extend expiry
does not create a keep-open receipt
```

Only explicit `continue_investigation`, `resolve_investigation` or `reject_investigation` calls count
as progress. Trigger Evidence accounting remains independently mandatory.

### 8.5 Protocol correction

Replace the overloaded finalization retry with:

```text
max_protocol_corrections = 1
max_semantic_repairs = 1
```

A protocol correction handles only structural decoding/schema failure. It receives at most four
safe issue descriptors containing paths, expected types and stable issue codes. It must never expose:

- canonical IDs;
- hidden records;
- private payload values;
- chain-of-thought;
- raw database errors; or
- unrelated valid model output.

The failed protocol attempt and the correction attempt are separate physical calls and separate
journal attempts.

### 8.6 Journal and telemetry

Persist enough information to distinguish:

```text
initial provider attempt
protocol correction
semantic repair
Search turn
final accepted turn
```

Prefer the existing attempt JSON and status model. Add a migration only if current rows cannot
reconstruct the attempt kind and lineage without ambiguity. Do not add a migration merely to make
queries aesthetically cleaner.

Report separate counters for protocol corrections and semantic repairs. Retire the ambiguous single
`repairs` interpretation from new reports, retaining private legacy reading only where historical
artifacts require it.

### 8.7 P1 gate

P1 passes provider-free only when:

- each capability matrix row emits the expected minimal schema;
- illegal operations are absent, not merely rejected later;
- admission still rejects forged or stale authority even if a payload bypasses schema validation;
- the recorded v11 failure shapes are either accepted by the smaller schema or corrected once;
- auto-carried Investigations receive no false progress;
- Search and final calls remain mutually exclusive;
- journal replay reproduces the accepted response; and
- no current composition root uses `SemanticFinalization` or the old `search/finalization` envelope.

## 9. P2 — localized item and conflict-subset repair

### 9.1 Independent call binding

Refactor trusted admission only enough to bind one semantic call at a time and return either:

```text
bound valid call
or
typed safe admission issue
```

Do not build a generic compiler framework. Reuse the existing citation extraction, Object grounding,
Person authorization, lifecycle and duplicate checks.

### 9.2 Frozen siblings

After independent validation:

- valid calls are frozen with their ordinal and digest;
- invalid calls form repair scopes;
- unrelated valid calls are not sent back for semantic regeneration; and
- the repair prompt identifies the allowed replacement scope and whole-set constraints.

### 9.3 Zero-to-many replacement contract

One invalid scope may produce zero, one or several calls. Stable identity is:

```text
original_call_ordinal
replacement_ordinal
```

Do not encode repair order as floating-point numbers. Replacement calls occupy the original scope;
unrelated sibling order and digests remain unchanged.

### 9.4 Conflict graph

Detect set-level conflicts after independent binding, including:

- two lifecycle transitions against one target;
- duplicate Remember calls;
- a call both creating and retiring equivalent state;
- incompatible Investigation decisions for one handle; and
- terminal calls mixed with effects.

Repair only the smallest connected conflicting subset. The subset may resolve to zero-to-many
replacement calls. Unconnected siblings remain frozen.

### 9.5 Recombination and atomicity

After repair:

1. recombine frozen siblings and replacements deterministically;
2. repeat independent admission for repaired calls;
3. validate the complete set;
4. enforce complete trigger accounting;
5. freeze one accepted effect digest; and
6. apply the whole accepted set atomically through existing idempotent component operations.

If repair fails, no canonical or working-state effect is applied.

### 9.6 P2 gate

P2 passes only when:

- zero-, one- and multi-call repairs are proven;
- unrelated siblings preserve byte/digest identity;
- the exact available v6 six-action fixture remains compact rather than becoming nineteen actions;
- a multi-Evidence action survives an unrelated invalid call;
- connected-subset repair cannot mutate unconnected calls;
- complete-set validation catches conflicts introduced by replacement calls;
- crash/replay produces exactly one accepted effect set; and
- protocol correction and semantic repair budgets are independently enforced and counted.

## 10. P3 — on-demand Object dossier

### 10.1 No new canonical or persistent state

P3 is presentation only. It uses records already present in the frozen Retrieval exposure.

Add to model-facing Evidence context:

```text
bound_object_handles: tuple[RunHandle, ...]
```

Populate it only from exact current resolved Evidence bindings already included in the canonical
exposure. Ambiguous and unresolved mentions expose no bound Object handle. Validate that every
handle refers to an Object issued in the same run.

### 10.2 Touched Objects

Derive touched Objects deterministically:

```text
assimilation
    Objects bound to trigger Evidence

reconciliation
    Objects bound to current and previous revision Evidence
    plus Objects on directly affected Propositions

question
    unchanged in the initial dossier experiment
```

Do not add model-selected dossier scopes.

### 10.3 Dossier layout

Render records once in a compact catalog. Add an index for each touched Object:

```text
Object handle and visible label
    current Proposition handles
    direct lifecycle target/history handles
    trigger Evidence handles
    optional relevant Evidence handles
    source/perspective groupings
    relevant activated Investigation handles
```

Unbound Evidence appears in an explicit unresolved bucket. The dossier index contains handles only;
it does not repeat full Evidence or Proposition text.

### 10.4 Investigation placement

Link an Investigation to an Object dossier only through trusted focus Objects or issued supporting
Evidence bindings. Do not infer focus from model prose. If no trusted relationship exists, keep the
Investigation in a separate run-level section.

### 10.5 Prompt behavior

Explain the three semantic roles without imposing an ontology:

```text
Propositions     accepted durable knowledge
Evidence         governed observations
Investigations   material unresolved questions
```

Remove the active provider-facing `record -> case -> holding` taxonomy. It may remain as an
evaluation label for historical comparisons, but it should not burden the semantic protocol.

### 10.6 Retrieval control

The initial A/B must use the identical frozen record set in chronological and dossier projections.
This isolates presentation value.

If the presentation-controlled distributed fixture succeeds but the retrieval-realistic fixture
fails, test one minimal Object-coverage candidate lane within the existing Retrieval architecture.
Do not build convergence or a new index before that evidence exists.

### 10.7 P3 gate

P3 passes only when:

- dossier and baseline contain the same canonical records and handles;
- no hidden Object shape or access information leaks through group membership;
- full records are stored/rendered once;
- dossier ordering is deterministic;
- prompt-component accounting exactly reports catalog and index characters;
- unresolved/ambiguous bindings remain unassigned;
- current lifecycle authority remains unchanged; and
- all existing retrieval/access/citation closure tests remain green.

## 11. P4 — semantic value gate before persistence

### 11.1 Provider-free proof

Run the complete fixture matrix with scripted responses and fault injection. Provider-free proof must
establish mechanics, access safety, replay, repair and exact expected state. It does not establish
real-model semantic quality.

### 11.2 Paired small real-model assay

Only after provider-free P0-P3 pass, request separate authorization for a small public/synthetic
paired assay. Target approximately 12-20 physical calls, not a CompanyYear continuation.

Compare:

```text
A  identical records in chronological projection
B  identical records plus deterministic Object dossier index
```

Use fixed prompts, model, reasoning effort, records, access scope and budgets. Reverse presentation
order across pairs to reduce ordering bias.

### 11.3 Predeclared pass thresholds

The dossier qualifies only if:

1. both lanes have zero access, citation, identity and unsupported-write failures;
2. dossier output is no worse on every deterministic expected fact in the provider-free matrix;
3. dossier output is strictly better than baseline in at least two predeclared hard cases, one of
   which must be delayed relevance or distributed cross-Object emergence;
4. plural disagreement is preserved in every disagreement case;
5. routine one-Evidence/one-Proposition copying does not increase in the paired cases;
6. protocol-invalid rate does not increase;
7. the dossier index adds no more than 10% rendered characters when the underlying record set is
   identical; and
8. any claimed Retrieval improvement is reported separately from presentation improvement.

The sample is diagnostic, not statistically conclusive and not production qualification.

### 11.4 P4 decision

At P4 closeout choose exactly one:

```text
Dossier adds no material value
    retire the dossier experiment and do not build persistent views.

Dossier adds value and on-demand reconstruction is adequate
    keep dossiers; do not build persistent views.

Dossier adds value and persistent Evidence compression is justified
    authorize P5 with an explicit decision record.
```

No persistence work begins by default.

### 11.5 Recorded outcome — 2026-08-15

P4 selected the first outcome: **Dossier adds no material value.** The authoritative score-v3
reanalysis found zero strict improvements across the two required hard cases. The dossier lane was
safe and sometimes changed topology, but did not cause historical Evidence to participate in the
delayed or distributed synthesis cases. The active runtime no longer constructs dossiers; P5 is
cancelled and no CompanyYear continuation was run.

Evidence:

- successful 12-call paired receipt:
  `artifacts/evaluation/object-dossier-p4/object-dossier-p4-v2-gpt-5-6-sol-medium-20260815.json`
  (`sha256:8683d929eda8a11c7bc5aa68491716d0a19affaaf5660c776be4b17b7ed0081e`);
- authoritative score-v3 reanalysis:
  `artifacts/evaluation/object-dossier-p4/object-dossier-p4-v2-analysis-score-v3-20260815.json`
  (`sha256:a43779e792d4d65d5373af1a9f9eecb05a573e51345c1b6aced53c70859eb544`);
- current-schema three-call smoke:
  `artifacts/evaluation/object-dossier-p4/schema-smoke-capability-v6-20260815.json`
  (`sha256:d3f15c13e4fa64096f9f448b1fa7d0dcf46718652966d140e464d6816a2f6d43`).

## 12. P5 — optional persistent Object Observation Views

P5 is conditional and remains unimplemented unless P4 explicitly authorizes it.

### 12.1 Definition

An Object Observation View is:

> A compact, source- and time-qualified summary of recent and continuing Evidence about one Object
> within one governed semantic access scope.

It is not:

- a Proposition;
- canonical state;
- a residual after subtracting Propositions;
- an Investigation;
- a citation source;
- a consensus view;
- a user-specific profile; or
- permission to omit original Evidence from future canonical admission.

The dossier presents three distinct lanes:

```text
Durable knowledge          current Propositions
Observed local activity    Object Observation View
Material unresolved state  Investigations
```

### 12.2 Provider operation

The model-facing operation is only:

```json
{
  "tool": "update_object_view",
  "object": "oh_atlas",
  "summary": "Legal reports complete ⟦eh_8⟧; Platform reports pending ⟦eh_9⟧."
}
```

The model never supplies `expected_version`, digests, sequences or access metadata.

Trusted compilation attaches:

- issued Object ID;
- frozen view summary version;
- previous effect digest;
- frozen Object/binding/access cutoffs;
- producer model and prompt provenance;
- view protocol version;
- cited canonical Evidence IDs; and
- considered-through range.

### 12.3 Summary and consideration are independent

Maintain:

```text
summary_version
considered_through_evidence_sequence
```

A successful run with no semantic view change advances only the considered-through position. A view
update advances the summary version and considered-through position. Provider/admission failure
advances neither.

Use one immutable effect row containing the full resulting summary plus both before/after dimensions.
This is simpler than separate summary and cursor event systems while preserving their independent
semantics.

### 12.4 Complete-prefix cursor rule

The cursor may advance only through a complete access-visible prefix of Object-bound Evidence.

Fetch unseen Evidence in ascending sequence and issue a bounded complete prefix. If a row within the
range was not issued, do not advance past it. The cursor is scoped to the governed semantic access
partition, not a user identity.

`considered` means only that the successful semantic run evaluated that Evidence against the local
summary. The Evidence remains immutable, searchable and eligible for future Investigation or
Proposition synthesis.

### 12.5 Persistence model

Add only after authorization:

```text
migrations/semantic_runs/006_object_observation_views.sql

object_observation_view_effects   immutable lineage
object_observation_views          current projection
```

The effect records at minimum:

```text
tenant and governed access scope
Object ID
prior and resulting summary version
prior and resulting considered-through sequence
full resulting summary
newly cited Evidence IDs
complete-prefix cutoff receipt
Object/binding/access cutoffs
view protocol version
producer model and prompt versions
previous effect digest
effect digest
created sequence/time
```

Persist canonical Evidence IDs in effects. Do not persist run handles. The rendered stored summary is
advisory and provides no citation authority.

### 12.6 Access and invalidation

Use one stable semantic access-scope digest. Do not create per-user view rows. Question answering does
not consume Observation Views in v1.

Invalidate or force governed rebuild when:

- Object identity or merge state changes;
- relevant binding resolution changes;
- access scope/policy is incompatible;
- `view_protocol_version` changes;
- effect lineage fails verification; or
- a required governed input is no longer valid.

Model and ordinary prompt-version changes are provenance changes, not automatic invalidation. A
prompt change that alters the semantic meaning of a view must explicitly bump `view_protocol_version`.

### 12.7 On-touch rebase

No background worker is added. On the next normal touch, rebuild from a governed Evidence dossier
after an experimental threshold such as:

```text
20 summary effects
or
200 newly considered Evidence items
or
identity/access/view-protocol invalidation
```

The rebase emits a full replacement summary and records its reason and complete Evidence cutoff.
Measure incremental-versus-rebased divergence, perspective loss, stale-content retention and summary
growth. Thresholds remain evaluation configuration until evidence justifies a stable default.

### 12.8 Working-state authority

Observation Views are operationally authoritative only for their own noncanonical projection:

- expected summary/cursor versions are checked deterministically;
- stale effects fail and replay from the accepted journal response;
- the view may orient the next model turn;
- the view cannot authorize a canonical claim;
- any canonical claim must rehydrate and cite original Evidence.

### 12.9 Same-partition effect barrier

The run lease/fence must enforce:

```text
accepted response
    -> Memory applied or replayed
    -> Investigation effects applied or replayed
    -> Observation View effects/cursor applied or replayed
    -> terminal outcome persisted
    -> next same-partition run may begin
```

Test crashes after every boundary. A later run must never observe newly committed Memory with a stale
view from an incompletely applied prior run.

### 12.10 P5 gate

P5 passes only when:

- migration upgrade and fresh-install paths pass;
- effects and projection match after replay;
- summary and cursor dimensions advance independently;
- incomplete Evidence coverage cannot advance the cursor;
- all view statements are supported by cited Object-bound Evidence;
- plural disagreement is preserved;
- model/prompt upgrades do not cause unnecessary cold rebuilds;
- view-protocol changes do cause governed rebuilds;
- rebase removes seeded drift without creating false consensus;
- access restriction and identity/binding invalidation fail closed; and
- crash injection proves the same-partition barrier.

## 13. P6 — outcome wiring, replay, cleanup and full gates

### 13.1 Generalize working-state outcomes

If Observation Views are implemented, replace Investigation-specific successful outcome names:

```text
COMPLETED_WITH_INVESTIGATIONS
    -> COMPLETED_WITH_WORKING_STATE

CONTRIBUTED_TO_INVESTIGATION
    -> CONTRIBUTED_TO_WORKING_STATE
```

Update every workflow classifier and report consumer in the same change. The earlier v7 failure proved
that adding a valid terminal disposition without updating workflow success classification is a real
system defect.

If P5 is not implemented, do not generalize these names merely in anticipation of it.

### 13.2 Mandatory consumer inventory

Update and prove all affected:

- semantic runtime and admission;
- journal memory and PostgreSQL readers/writers;
- provider adapter and prompt projection;
- Retrieval exposure contracts;
- ingestion, batching and reconciliation workflows;
- answering boundaries;
- CompanyYear execution and bundle diagnostics;
- evaluation model adapter and scoring;
- assay, replay, migration and reporting scripts;
- architecture/public API snapshot;
- fixtures and test helpers;
- learning records and current plan references.

### 13.3 Obsolete live paths to retire

Remove from current runtime/public contracts:

- `SemanticFinalization`;
- `response.search` / `response.finalization` envelope;
- whole-finalization semantic regeneration;
- exhaustive Investigation decision boilerplate;
- `max_finalization_attempts` as a combined retry concept;
- provider-facing `record -> case -> holding` instructions;
- model-facing Object-view `expected_version` if any prototype introduced it;
- ordinary model/prompt-change view invalidation;
- “residual Object view” terminology; and
- Investigation-specific working-state outcome names only if P5 activates generalized state.

### 13.4 Compatibility boundary

Historical bundles and migrations remain immutable. If old journal payloads must still be parsed,
place parsing in a private `legacy_protocol.py` reader:

- no public export;
- no current provider composition;
- no current runtime writes;
- explicit tests against frozen historical payloads; and
- a TODO naming the evidence required for deletion.

Do not dual-write old and new protocols.

### 13.5 Reference-scan gate

After migration, obsolete names may remain only in:

```text
private legacy reader
frozen historical fixtures
historical plans/learnings
explicit negative cleanup tests
```

Any current provider, runtime, workflow, script default, evaluation adapter or public snapshot still
using them fails P6.

### 13.6 Full proof ladder

Run proportionate gates in this order:

1. contract and schema tests;
2. provider adapter tests;
3. admission and repair tests;
4. runtime/journal/replay tests;
5. Investigation tests;
6. dossier and Retrieval exposure/access tests;
7. conditional Observation View migration/store/rebase tests;
8. workflow assimilation/reconciliation/answering tests;
9. CompanyYear provider-free execution and diagnostics;
10. public API snapshot and architecture checks;
11. Ruff, formatting, strict mypy and diff checks;
12. I0-I10 provider-free chain;
13. full test suite; and
14. scale and artifact-integrity checks affected by the changed contracts.

Provider-free success is not live-model quality or production proof.

## 14. P7 — fresh bounded live proof

P7 requires explicit user authorization after P0-P6 pass.

### 14.1 Transport/semantic canary first

Before CompanyYear, run the small public/synthetic assay described in P4 against the exact final
protocol bytes. Stop if:

- schema failures persist;
- local repair changes frozen sibling topology;
- unsupported canonical actions occur;
- dossier prompt growth breaches the limit; or
- plural disagreement collapses into false consensus.

### 14.2 Fresh CompanyYear canary

Only after the small assay passes:

- create a new execution ID and digest-separated bundle;
- use the open partition only;
- process at most 1,000 signals;
- preserve complete journal, model-call, database and portable export receipts;
- never resume an older bundle across changed bytes; and
- do not open the sealed partition.

### 14.3 Live stop conditions

Close normally at a durable partial checkpoint if any trailing window shows:

- renewed routine one-Evidence/one-Proposition copying;
- persistent silence on labelled durable holdings;
- repeated protocol/schema failure after the one correction;
- repair expansion or sibling drift;
- unsupported Observation View content if P5 is active;
- false consensus across conflicting sources;
- prompt overflow;
- access/citation/identity failure; or
- unapplied working-state effects at the partition barrier.

### 14.4 Claim boundary

A passing 1,000-signal open canary qualifies only that exact model, prompt, protocol, runtime digest,
corpus partition and access configuration. It does not qualify:

- the remaining 51,047 open signals;
- the sealed partition;
- production activation;
- another provider/model version; or
- automatic continuation.

## 15. Significant-change lifecycle table

| Area | Add or modify | Supersede or retire | Preserve | Cleanup gate |
| --- | --- | --- | --- | --- |
| Provider protocol | Capability schema factory, flat calls | Mega-envelope and universal turn union | Historical payload fixtures | P1/P6 reference scan |
| Repair | Protocol correction plus localized zero-to-many repair | Whole-finalization regeneration | Failure receipts | P2 replay and sibling-digest proof |
| Prompt | Capability and dossier instructions | Exhaustive Investigation decisions; record/case/holding provider policy | Historical prompt versions | P1/P3 snapshot tests |
| Retrieval context | Evidence bound Object handles and dossier index | No canonical Retrieval lane | Existing canonical closure | P3 access/closure proof |
| Investigations | Explicit progress calls plus auto-carry | Mandatory keep-open boilerplate | Existing Investigation records/effects | P1 Investigation replay tests |
| Object view | Nothing before P4; conditional Observation View after authorization | Residual-view concept | Canonical Propositions and Investigations | P4 decision then P5 gate |
| Journal | Attempt-kind/repair lineage using existing rows where possible | Ambiguous combined repair count | Old journal rows | P1/P2 replay proof |
| Outcomes | Conditional working-state generalization | Investigation-specific names only if P5 activates | Historical serialized values privately | P6 all-consumer scan |
| Migrations | Conditional `006_object_observation_views.sql` | No historical migration | Migrations 001-005 | P5 authorization and migration tests |
| Scripts/evaluation | New metrics and flat-call readers | Current defaults using old envelope | Historical artifact readers | P6 script/default scan |
| Public API | New current contracts | Old live/public response types | Private legacy reader if needed | Snapshot and API gate |
| Live artifacts | New digest-separated run only after authorization | No old-run resume | v4-v11 bundles unchanged | P7 receipt audit |

## 16. Expected file ownership and impact

The exact list must be refreshed from current bytes at implementation time. Expected core files are:

```text
src/fyralis/semantic_loop/types.py
src/fyralis/semantic_loop/runtime.py
src/fyralis/semantic_loop/admission.py
src/fyralis/semantic_loop/errors.py
src/fyralis/semantic_loop/prompts.py
src/fyralis/semantic_loop/journal.py
src/fyralis/semantic_loop/postgres.py
src/fyralis/providers/codex_cli.py
src/fyralis/retrieval/types.py
src/fyralis/retrieval/postgres.py
src/fyralis/evaluation/model_adapter.py
src/fyralis/app/companyyear.py
src/fyralis/app/companyyear_bundle.py
src/fyralis/workflows/ingest.py
src/fyralis/workflows/reconcile.py
src/fyralis/workflows/batch_store.py
architecture/public_api_snapshot.json
```

Conditional P5 files:

```text
migrations/semantic_runs/006_object_observation_views.sql
src/fyralis/semantic_loop/object_views.py
```

Add a separate store abstraction only if runtime tests need both a fake and PostgreSQL implementation.
Keep it to the smallest `load/apply_effects` boundary; do not introduce repositories for every
semantic type.

Tests should remain organized beside their current subsystem. Add one focused file only when an
existing test module would otherwise mix unrelated contracts.

## 17. Implementation discipline

### 17.1 Serial semantic gates

The following decisions are serial even if code preparation is parallelized later:

```text
freeze SemanticCall contract
    -> protocol integration
    -> repair integration
    -> dossier proof
    -> P4 decision
    -> optional persistence
```

No agent or workstream may start P5 runtime code before the P4 decision.

### 17.2 Smallest justified change

- Reuse current Memory action types and trusted admission.
- Reuse current Investigation store/effects.
- Reuse existing Retrieval exposure and handle registry.
- Reuse existing journal attempts and lease/fence when they satisfy the new invariant.
- Reuse current idempotent component application and replay order.
- Add no schema during P0-P4 unless current journal bytes make protocol replay impossible.
- Add no new service, worker, event bus, ontology or retrieval backend.

### 17.3 Documentation and learning records

During implementation:

- record material design resolutions in `docs/learnings/decisions.md`;
- record explicit deferrals and conditional P5 status in `docs/learnings/todo.md`;
- update `docs/learnings/journey.md` after each completed gate;
- add reusable failure lessons only when new evidence justifies them; and
- never rewrite historical run evidence to match new behavior.

## 18. Definition of done

### Core done

The core closeout is done when P0-P3 pass, P4 produces an evidence-backed decision, and:

- the provider sees only legal operations for the current authority set;
- schema failure is either eliminated or corrected once without semantic mutation;
- one bad call no longer destroys or expands good siblings;
- valid multi-Evidence synthesis survives localized repair;
- any active Object-centered presentation has passed access/duplication proof and the P4 semantic
  gate; an experiment that fails that gate is removed from active composition;
- the P4 decision does not reinterpret secondary metrics as improvement in delayed or cross-Object
  behavior;
- the repository has no current runtime dependency on the superseded mega-envelope.

At that point the independently proven semantic core may remain useful without Object dossiers or
persistent Object views. Retiring a failed presentation experiment is a valid P4 closeout outcome,
not a claim that the delayed-relevance problem is solved.

### Optional persistence done

Only if P5 is authorized, persistence is done when:

- Observation Views remain Evidence-derived, plural and source/time qualified;
- summary and considered-through state replay independently;
- cursors advance only through complete visible prefixes;
- future canonical claims still cite rehydrated Evidence;
- on-touch rebase controls drift;
- access/identity/view-contract invalidation fails closed; and
- the same-partition barrier prevents incoherent subsequent reasoning.

### Live proof done

Only after explicit authorization, P7 is done when the small assay and fresh at-most-1,000-signal
open canary close with complete receipts and no safety or quality stop. That result remains a bounded
development qualification, not production activation.

## 19. Final decision

Implement the semantic core first:

```text
smaller legal provider surface
    + localized stable repair
    + Object-centered organization of existing records
```

Do not assume persistent Object state is necessary. If the dossier proves valuable and persistent
Evidence compression is then justified, add one narrow Object Observation View as a replayable
noncanonical effect/projection. Keep canonical knowledge, observations and unresolved inquiry visibly
separate, and keep deterministic software responsible for authority, versions, access, replay and
atomicity.
