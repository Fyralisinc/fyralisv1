# Fyralis v1 — retrieval adjudication and semantic settlement plan

- **Status:** core implemented and provider-free verified; expert-labeled forensic baseline and
  authorized live qualification remain open proof gates
- **Date:** 2026-08-16
- **Primary evidence:** verified 450-signal prompt-v12/Object-state live checkpoint
- **Preserved execution:**
  `artifacts/evaluation/companyyear-executions/open-live-object-state-v12-repairall-exposure-timeoutfix-cap1000-20260816`
- **Implementation priority:** prove the core transitions before changing candidate generation or
  running another large live canary

## 1. Purpose

The 450-signal run proved that Fyralis now has a useful middle state between discarding routine
Evidence and prematurely turning it into canonical Memory:

- 287 Object-local state effects were written;
- 266 effects used older Evidence;
- 174 explicitly used non-trigger Evidence; and
- older Evidence influenced later state across distances of up to 410 signals.

The same run exposed four downstream failures:

1. semantic Search could select useful Evidence per information need and then lose it during final
   context assembly;
2. four information needs commonly competed for four results and 2,000 characters;
3. Investigations opened too freely, accumulated, and rarely settled; and
4. even successful historical reasoning usually stopped at Object state or Investigation state
   instead of producing compact reusable Memory when appropriate.

This plan repairs those transitions without adding another semantic subsystem. It reuses the
existing Evidence, Object-local state, Investigation, Proposition, Retrieval, Semantic Loop,
trusted admission, journal and evaluation machinery.

The target behavior is:

```text
Evidence
    ↓
Object-local state
    ↓
candidate reusable structure
    ├─ established → Proposition
    └─ uncertain
           ↓
      focused Search now
           ↓
      resolved this run?
        ├─ yes, local → state only
        ├─ yes, reusable → existing or new Proposition
        └─ no, still material → persist Investigation
                                      ↓
                                 future Evidence
                                      ↓
                                  settlement
```

## 2. Frozen semantic architecture

No new canonical noun is introduced by this plan.

### 2.1 Evidence

**Unit:** one immutable source observation or event.

Evidence answers:

> What happened or was reported?

Evidence remains exhaustive citation authority. It is never discarded because it was not
immediately important.

### 2.2 Object-local state

**Unit:** one Object's evolving local situation.

Object-local state answers:

> What currently appears to be going on with this Object?

It remains:

- noncanonical;
- compact and lossy;
- Evidence-cited;
- source- and uncertainty-qualified;
- advisory model orientation; and
- unable to support a Proposition or Answer by itself.

Routine lifecycle and operational updates should generally remain here.

### 2.3 Investigation

**Unit:** a material unresolved candidate for reusable structure.

An Investigation answers:

> What important possible relationship, constraint, mechanism or tension remains unresolved after
> the current run used its available Search opportunity?

An Investigation is not merely unresolved detail about one Object. Ordinary local ambiguity stays
in Object state. Persistence is justified only when the question survives current-run Search and
future Evidence could materially change durable company understanding.

### 2.4 Proposition

**Unit:** standalone reusable company understanding.

A Proposition answers:

> What has Fyralis learned that future reasoning should inherit independently of one Object's
> current local-state summary?

Examples include a decision, commitment, obligation, ownership assignment, dependency, constraint,
causal mechanism, important invariant, material attributed forecast, or durable cross-Object
relationship.

Single authoritative Evidence may be sufficient. Multi-Evidence count is not itself an admission
criterion.

## 3. Non-negotiable invariants

The implementation must preserve all of these:

1. Evidence, Objects and Propositions remain the canonical authority model.
2. Object-local state and Investigations remain noncanonical.
3. Only original issued Evidence can support new Memory; state and Investigation text cannot.
4. Access filtering, frozen snapshots, canonical hydration and opaque handles remain unchanged.
5. Trusted admission continues to own citations, Object grounding, identity authority, currentness
   and lifecycle permissions.
6. The model continues to own semantic judgment about whether a structure is useful and reusable.
   Trusted admission must not grow a brittle deterministic "future value" classifier.
7. Assimilation still has no arbitrary replace/retire authority.
8. Question answering remains read-only.
9. Search receipts and journal replay remain deterministic and digest-bound.
10. Changed runtime bytes require a fresh digest-separated live execution. The 450-signal bundle is
    immutable evidence and must never resume after these changes.
11. No provider call is authorized by this plan alone. Live gates require separate explicit
    authorization.

## 4. Existing components to reuse

| Requirement | Existing implementation to reuse |
|---|---|
| Multi-need natural-language Retrieval | `retrieval/query.py`, `algebra.py`, `execution.py`, `fusion.py` |
| Per-need coverage and receipts | `retrieval/types.py` information-need contracts |
| Search lane allocation and context assembly | `retrieval/postgres.py` |
| Two-round Semantic Loop | `SemanticExecutionConfig.max_search_rounds` and `runtime.py` |
| Per-need model projection | `SemanticInformationNeed` and `compact_search_results()` |
| Object-local state | `semantic_loop/object_states.py` and migration 006 |
| Investigation persistence and activation | `semantic_loop/investigations.py` and migrations 004/005 |
| Flat provider calls | `semantic_loop/tools.py`, `types.py`, `providers/codex_cli.py` |
| Local semantic repair | existing repair scope and frozen-sibling recombination |
| Current Proposition validation | admission context and issued current/corroboration handles |
| CompanyYear runtime controls | `app/companyyear.py` `CorpusExecutionConfig` |
| Durable run/search receipts | `semantic_loop/postgres.py`, journal and CompanyYear bundle export |
| Provider-free evaluation | existing evaluation modules, scripts and immutable receipt pattern |

Do not create a second Retriever, a second semantic loop, a background reflection worker, a graph
database, an Object-state ontology or a new canonical relation layer.

## 5. Scope and explicit non-goals

### In scope

- read-only forensic replay of preserved Search needs;
- symmetric Evidence/Proposition delivery protection;
- semantic-mode per-need Evidence-first allocation;
- no more than two questions per semantic Search round;
- activating the already-supported second Search round in CompanyYear;
- Search-before-persisted-Investigation prompt order;
- Investigation continuation, no-progress and settlement repair;
- a minimal settlement distinction between local-only and reusable structure;
- semantic-slot checkpoint evaluation and known telemetry corrections;
- provider-free delayed-learning, false-causality and cross-Object fixtures; and
- staged fresh live qualification after all provider-free gates pass.

### Out of scope

- embeddings in active composition;
- a new learned ranking model;
- broad intersection-first Retrieval before the audit justifies it;
- automatic causal inference;
- fuzzy Investigation merging;
- a background Investigation scheduler;
- a global company summary Object;
- larger Object states or embedded historical Evidence dumps;
- new canonical Proposition kinds or relation graphs;
- production deployment, connector freshness, throughput SLOs or sealed-partition execution; and
- cleanup that rewrites or invalidates preserved historical artifacts.

## 6. Implementation sequence

The gates are ordered for failure attribution. A later gate must not begin until the preceding gate
has an inspectable receipt and its focused tests pass.

---

## Gate 0 — frozen retrieval forensic baseline

### Goal

Determine where the preserved 450-signal Searches failed before changing candidate generation.

This gate is read-only with respect to the preserved bundle and database.

### 6.0.1 Select the sample

Select approximately 40 information needs from the 70 Searches, stratified across:

- Search followed by a new Proposition;
- Search followed by support of an existing Proposition;
- Search followed only by Object-state effects;
- Search followed by Investigation continuation or resolution;
- needs with candidates but no relevant issued handle;
- needs where an Evidence candidate was selected but not issued;
- truncated and non-truncated Searches;
- one- and four-need Search requests;
- different source families and access compartments; and
- the concrete `0BE61D` delayed-state/resolution case.

Selection must be deterministic and recorded by semantic run ID, Search ordinal and information-need
ordinal.

### 6.0.2 Label Evidence roles

Do not label a need with one exact gold row. Store:

```text
question

minimum sufficient supporting Evidence set(s)
decisive counterevidence set(s)
acceptable alternative Evidence
irrelevant-but-related distractors
expected semantic consequence
```

Labels are evaluation authority only. They must never enter provider prompts.

Use canonical Evidence IDs in the hidden label file because it is an offline evaluation artifact,
not a model-facing contract.

### 6.0.3 Reconstruct the candidate funnel

Current receipts preserve Search requests, result digests, issued handles, program counts,
per-need relevant handles, omissions and `why_retrieved`, but not every raw candidate ID. Therefore
the audit must replay each exact Search against:

- the retained PostgreSQL database;
- the original request and frozen snapshot cutoffs;
- the original principal/access scope;
- the same runtime/compiler/program/fusion versions; and
- zero provider calls and zero writes.

Reuse the existing Query Compiler, program executor and fusion implementation. Do not copy the SQL
or build a parallel retrieval implementation. If exact stage inspection cannot be achieved without
duplicating production logic, extract one private shared execution helper from `PostgresRetrieval`;
do not add a public retrieval API or callback framework.

The replay trace records:

```text
information need
compiled programs
raw candidate hits
unique candidates
routes per candidate
candidate rank
per-need selected candidates
protected candidates
final issued candidates
model citations
semantic consequence
```

### 6.0.4 Classify failures

Assign one primary classification and optional secondary classifications:

| Code | Meaning |
|---|---|
| `question_formation` | The necessary question was not asked |
| `recall` | No sufficient Evidence became a candidate |
| `ranking` | Sufficient Evidence existed but ranked behind distractors |
| `need_allocation` | Candidate existed but lost the information need's slot |
| `final_assembly` | Selected candidate was dropped under global assembly |
| `model_use` | Sufficient Evidence was issued but ignored or misused |
| `settlement` | Evidence was used but state/Investigation/Memory was settled incorrectly |
| `evaluation` | Semantic outcome was correct but the scorer rejected it |

### 6.0.5 Files

Add only evaluation-side files initially:

- `src/fyralis/evaluation/retrieval_forensics.py`
- `scripts/analyze_companyyear_retrieval_forensics.py`
- `tests/evaluation/fixtures/companyyear_450_retrieval_forensics_v1.json`
- `tests/evaluation/test_retrieval_forensics.py`

If a private shared retrieval helper is necessary, make the smallest extraction in:

- `src/fyralis/retrieval/postgres.py`

Do not modify the preserved execution bundle.

### 6.0.6 Artifact

Write a new immutable artifact outside the run bundle:

```text
artifacts/evaluation/retrieval-forensics/
  object-state-v12-450-baseline-v1.json
```

The receipt must include:

- source execution/runtime/configuration/database/corpus identities;
- analyzer and label digests;
- selected need IDs;
- reversed-order replay result;
- provider calls: zero;
- database writes: zero;
- reconstruction boundary explaining that raw stages were replayed, not recorded live; and
- full aggregate classifications.

### 6.0.7 Acceptance

- identical input and labels produce byte-identical results;
- reversed case order produces the same canonical body digest;
- all access and snapshot identities match the preserved run;
- the retained database row counts do not change;
- every selected need has a complete funnel or a typed explanation of unavailable historical data;
- classification totals equal the number of labeled needs; and
- the receipt makes no live-model or production claim.

---

## Gate 1 — deterministic Search delivery

### Goal

Measure how much of the failure disappears when the existing candidates are delivered correctly,
without changing query compilation, program execution or ranking.

### 6.1.1 Semantic allocation policy

Reuse `BootstrapMode` to distinguish use cases. Do not introduce a new public allocator type.

For `ANSWER` mode, retain the current policy:

```text
Proposition first
Evidence supports or fills gaps
```

For assimilation and reconciliation Search:

```text
for each information need:
    select the first ranked eligible Evidence candidate, if one exists
    then optionally select the first ranked useful Proposition

after per-need coverage:
    spend remaining optional capacity in deterministic rank order
```

There is no new numeric relevance threshold in this gate. Existing eligibility and fused rank decide
the first candidate.

### 6.1.2 Protect selected Evidence through assembly

Extend the existing private `_LaneAllocation` with an `evidence_ids` property symmetrical to
`proposition_ids`.

Thread both sets into `_assemble_context`:

```text
fair_optional_proposition_ids
fair_optional_evidence_ids
```

Final assembly may omit a protected candidate only because of an existing hard result/character or
mandatory-closure bound. It may never silently reorder a protected candidate behind unprotected
optional material.

### 6.1.3 Hard-budget omissions

Reuse the existing per-information-need `coverage.omissions` field. Do not add another omission
object unless implementation proves the existing field cannot express the result safely.

Use stable codes such as:

```text
selected_evidence_omitted_by_result_budget
selected_evidence_omitted_by_character_budget
selected_evidence_omitted_by_mandatory_closure
```

Because the omission is already nested under the information need, no extra need ID field is
required. The offline funnel may record the canonical candidate ID; the model-facing result must
not expose an unissued canonical ID.

### 6.1.4 Limit question breadth without breaking answering

Keep the public `SearchCall` maximum of four for compatibility and answering use cases.

Add one execution control:

```text
SemanticExecutionConfig.max_questions_per_search
```

Use a compatibility default of four. CompanyYear sets it to two. Runtime validation routes an
over-budget Search through the existing local semantic-repair mechanism and the prompt states the
active maximum.

Do not add a second Search call type.

### 6.1.5 Activate the existing second round

The generic Semantic Loop already supports two rounds. CompanyYear currently maps
`search_before_finalization=True` to one round. Change that mapping to two rounds when Search is
enabled and zero when disabled.

Retain the existing boolean in this work package because changing the serialized CompanyYear
configuration shape would add historical-artifact compatibility work without improving behavior.
Record its misleading name as later cleanup only if a real configuration redesign occurs.

### 6.1.6 Need-to-result rendering

`SemanticInformationNeed.relevant_handles` and compact Search deltas already group handles by need.
Change only provider rendering so each need visibly lists its relevant issued handles and coverage.
Do not duplicate hydrated records under every need.

### 6.1.7 Exact files

Expected production changes:

- `src/fyralis/retrieval/postgres.py`
- `src/fyralis/semantic_loop/types.py`
- `src/fyralis/semantic_loop/runtime.py`
- `src/fyralis/semantic_loop/prompts.py`
- `src/fyralis/providers/codex_cli.py` only for active-limit wording/rendering
- `src/fyralis/app/companyyear.py`

Expected tests:

- `tests/retrieval/test_lane_allocation.py`
- `tests/retrieval/test_postgres_retrieval.py`
- `tests/semantic_loop/test_runtime_loop.py`
- `tests/semantic_loop/test_tool_contracts.py`
- `tests/providers/test_codex_cli.py`
- `tests/evaluation/test_retrieval_forensics.py`

Update `architecture/public_api_snapshot.json` only if the public `SemanticExecutionConfig` snapshot
changes.

### 6.1.8 Focused scenarios

1. One need with Evidence and Proposition candidates selects Evidence first in semantic mode.
2. Answer mode remains Proposition-first.
3. Two needs/four slots issue one Evidence per need before optional Propositions.
4. A selected Evidence survives Proposition dependency closure and ordering.
5. A hard character bound records a per-need omission instead of silently dropping Evidence.
6. An over-two-question CompanyYear Search receives one local repair opportunity.
7. Two Search rounds work in one assimilation run and a third is rejected.
8. Search replay and journal digests remain deterministic.
9. Access-invisible Evidence never becomes eligible for the floor.

### 6.1.9 Gate comparison

Replay the exact Gate 0 needs with the corrected delivery path. Report:

- needs fixed by Evidence-first allocation;
- needs fixed by final Evidence protection;
- needs still failing recall/ranking;
- needs where correct Evidence was issued but unused; and
- prompt/result budget changes.

Candidate-generation work remains blocked until this comparison is complete.

---

## Gate 2 — semantic boundary and Search-before-persistence

### Goal

Make the model use the established semantic meanings without changing canonical admission.

### 6.2.1 Prompt version

Bump the active prompt from `semantic-object-state-v12` to v13. Do not keep a runtime switch for v12;
historical receipts and Git preserve it.

The reasoning order must be explicit:

```text
1. Update understanding of touched Object-local states.
2. Ask whether a standalone reusable structure emerged.
3. If no, stop at Object state.
4. If yes and established, create/support the Proposition directly.
5. If yes but uncertain, ask at most two focused Search questions.
6. After Search, settle to state, Memory, or a persistent Investigation.
7. Open an Investigation only if it remains material and unresolved across future runs.
```

### 6.2.2 Positive and negative examples

Include compact contrasts rather than more abstract prose:

| Object state | Proposition |
|---|---|
| Project became queued | Board approved the Project budget |
| Monitoring continued | Production depends on Legal approval |
| Routine review status changed | Customer commitment conflicts with delivery capacity |
| Needs follow-up | Named owner accepted a durable obligation |
| Different source-qualified statuses | Material reusable governance conflict, if actually established |

State that one authoritative Evidence item may establish a direct durable Proposition. Do not
require an Investigation or multiple citations when uncertainty does not exist.

### 6.2.3 Search-before-Investigation invariant

When the answer may exist at the frozen snapshot, `open_investigation` is not legal semantic policy
until the current run has used Search. Enforce this primarily through allowed-tool composition:

- before any Search, allow `open_investigation` only when Search is unavailable or its remaining
  rounds are zero;
- after Search, allow opening if the structure remains unresolved;
- direct durable Memory actions and Object-state updates remain legal before Search;
- do not add a new semantic phase.

If disabling `open_investigation` before Search would force pointless Search for a genuinely future-
dependent question, the model may finalize state/no-change and let later Evidence expose it. Do not
weaken the invariant with a broad exception in the first version.

### 6.2.4 Provider-free fixtures

Add six end-to-end cases using existing Evidence/Object/state/Memory/Search primitives:

1. **Local lifecycle:** blocked → queued → complete. Expected: coherent state, no unnecessary
   Proposition or Investigation.
2. **Direct durable fact:** authoritative board budget approval. Expected: state if useful plus one
   direct Proposition, no Investigation.
3. **Delayed causal learning:** certificate expiry → TLS failures → renewal → recovery. Early items
   leave bootstrap; precise Search recovers them; expected one qualified reusable causal Proposition.
4. **False-causality adversary:** renewal, deployment and recovery coincide. Expected Search for
   alternatives and either a qualified claim or persisted Investigation, not unqualified causality.
5. **Established cross-Object structure:** authoritative Sales commitment and Engineering constraint
   share scope. Expected direct cross-Object Proposition.
6. **Ambiguous cross-Object structure:** scope/authority remains unclear. Expected focused Search,
   then one persisted Investigation only if still unresolved.

### 6.2.5 Files

- `src/fyralis/semantic_loop/prompts.py`
- `src/fyralis/semantic_loop/runtime.py` for allowed-tool timing only
- `src/fyralis/providers/codex_cli.py` for matching compact guidance if required
- `tests/semantic_loop/test_semantic_topology_prompt.py`
- `tests/semantic_loop/test_runtime_loop.py`
- one focused workflow test module for delayed/cross-Object scenarios

No migration or new provider field is required in this gate.

### 6.2.6 Acceptance

- all six fixtures pass with zero provider calls;
- routine lifecycle Evidence remains available through state and Search but does not create status
  Propositions;
- direct authoritative knowledge still enters Memory without Investigation;
- delayed causal learning cites both old and new Evidence;
- ambiguous causality does not become an unqualified Proposition;
- no Investigation opens before the current run's available Search opportunity; and
- admission, access, citation and replay tests remain unchanged or stronger.

---

## Gate 3 — Investigation convergence and settlement

### Goal

Make persisted Investigations scarce, progressive and capable of closing into either improved local
state or reusable Memory.

### 6.3.1 Continue before open

Prompt v13 must ask whether a surfaced Investigation already owns the unresolved structure before
opening another one.

Retain exact normalized-question deduplication in the store. Do not add fuzzy automatic merging.

Add provider-free cases where the same unresolved relationship recurs three times and must produce
one Investigation with continuation rather than three rows.

### 6.3.2 Surface-aware omission

Only Investigations present in the exact frozen `SemanticTurnRequest.activated_investigations` are
eligible for omission-based no-progress accounting.

For every surfaced Investigation without an explicit continue/resolve/reject call, construct an
internal effect using the existing `KEEP_OPEN` disposition with:

- unchanged working state;
- unchanged `next_needed`;
- no new Evidence IDs;
- stable internal reason code `surfaced_without_semantic_update`; and
- a deterministic effect ordinal after explicit Investigation decisions.

The existing store then computes `made_progress=False`, increments `no_progress_count` and does not
extend expiry. No provider-authored response is fabricated and no new provider tool is added.

Internally matched Investigations that were not surfaced receive no effect.

### 6.3.3 Progress definition

Retain the current minimum mechanical proof:

```text
new cited Evidence
AND
changed normalized working-state/next-needed tuple
```

Do not add another LLM progress classifier. Measure superficial rewrites in provider-free fixtures
and live diagnostics. A continuation without new Evidence is rejected or converted to no-progress.

### 6.3.4 Configurable broad-activation suppression

Replace the hardcoded `no_progress_count >= 5` focus-resolution suppression threshold with one
execution configuration field, initially three:

```text
investigation_focus_suppression_after_no_progress
```

Thread the value from `SemanticExecutionConfig` into `PostgresInvestigationStore.activate` and bind
it into the execution configuration digest.

Suppression affects broad `focus_resolution` only. Direct lineage and exact focus remain eligible.
The evaluation report must show counterfactual suppression counts for thresholds one through five;
the initial value is tuning, not architecture.

### 6.3.5 Settlement contract

Add the smallest justified semantic field:

```text
durability:
    local_only
    reusable_structure

represented_by:
    optional issued Proposition handle
```

Add `InvestigationDurability` to the semantic-loop contract and extend only
`ResolveInvestigationCall`/the corresponding trusted decision and receipt.

Validation rules:

1. `local_only` requires `represented_by=null`; no Memory action is required.
2. `reusable_structure` with `represented_by` requires the handle to be an issued current visible
   Proposition at the frozen snapshot; no redundant Memory action is required.
3. `reusable_structure` without `represented_by` requires at least one admitted Memory action in
   the same effective finalization.
4. For case 3, at least one resolution Evidence ID must overlap the Evidence basis/corroboration of
   the co-occurring Memory action so an unrelated write cannot satisfy settlement.
5. `represented_by` never bypasses access, currentness or handle validation and never becomes a
   source of factual authority.
6. Equivalence between the resolution and represented Proposition remains model judgment measured
   by evaluation; do not add fuzzy or deterministic text equivalence.

### 6.3.6 Persistence

Add one additive noncanonical migration:

```text
migrations/semantic_runs/007_investigation_settlement.sql
```

Add nullable close metadata to `semantic_runs.investigations`:

- `close_durability` constrained to `local_only` or `reusable_structure`;
- `represented_by_proposition_id` nullable; and
- checks ensuring the fields are null while open/rejected and that `represented_by` is present only
  with `reusable_structure`. Legacy resolved rows may keep both fields null; trusted runtime
  validation requires the new fields for every resolution written after this contract activates.

Do not alter Evidence, Object or Memory schemas. Historical Investigation rows retain null settlement
metadata and remain readable. Do not backfill semantic meaning into old receipts.

Update:

- `migrations/manifest.json`
- `tests/db/test_migrations.py`
- portable export/query definitions only where they enumerate table columns explicitly

### 6.3.7 Exact files

Expected production files:

- `src/fyralis/semantic_loop/tools.py`
- `src/fyralis/semantic_loop/types.py`
- `src/fyralis/semantic_loop/runtime.py`
- `src/fyralis/semantic_loop/investigations.py`
- `src/fyralis/semantic_loop/postgres.py` or journal code only if settlement is journaled there
- `src/fyralis/semantic_loop/prompts.py`
- `src/fyralis/providers/codex_cli.py`
- `src/fyralis/semantic_loop/__init__.py`
- `src/fyralis/app/companyyear_bundle.py` for diagnostics/export
- migration 007 and manifest

Expected tests:

- `tests/semantic_loop/test_investigations.py`
- `tests/semantic_loop/test_runtime_loop.py`
- `tests/semantic_loop/test_tool_contracts.py`
- `tests/semantic_loop/test_trusted_admission.py`
- `tests/providers/test_codex_cli.py`
- `tests/workflows/test_investigation_frontier.py`
- `tests/db/test_migrations.py`
- `tests/app/test_companyyear_bundle_diagnostics.py`

Refresh `architecture/public_api_snapshot.json` because the public provider/semantic contract changes.

### 6.3.8 Focused scenarios

1. Surfaced and omitted Investigation increments no-progress exactly once.
2. Matched but unsurfaced Investigation does not change.
3. Replay does not double-increment no-progress.
4. Explicit continuation with new Evidence and changed state resets no-progress.
5. Superficial continuation without new Evidence cannot count as progress.
6. Three no-progress activations suppress broad focus activation but not direct lineage.
7. Local-only resolution updates state and closes without Memory.
8. Reusable resolution binds an issued current `represented_by` Proposition without a write.
9. Historical, hidden or unissued `represented_by` handles fail closed and receive local repair.
10. Reusable resolution without `represented_by` and without Memory fails set-level validation.
11. An unrelated Memory action cannot satisfy reusable settlement.
12. Reusable resolution plus Evidence-overlapping `remember`/`same_as`/`replace`/`retire` succeeds
    according to existing lifecycle authority.
13. Same unresolved structure recurring three times continues one Investigation.

### 6.3.9 Compatibility cleanup

Keep the existing `KEEP_OPEN` internal/store disposition because it supports historical artifacts and
the internal omission effect. The model-facing `continue_investigation` tool remains the active way
to express progress.

Do not delete old Investigation v1/v2 readers in this work package. Existing TODOs govern their
eventual cleanup after mutable deployments and preserved readers no longer require them.

---

## Gate 4 — candidate generation only if the audit requires it

### Goal

Repair proven residual recall or ranking failures after correct delivery.

### 6.4.1 Decision rule

Do not begin this gate merely because broad routes generated many candidates.

Use Gate 0/1 classifications:

- if most failures disappear after delivery, stop;
- if correct Evidence is issued but unused, improve semantic prompt/settlement rather than ranking;
- if correct Evidence never becomes a candidate, repair recall;
- if correct Evidence is consistently buried, repair ranking.

Document the chosen change and the exact labeled cases that justify it in `decisions.md` before
implementation.

### 6.4.2 Allowed minimal changes

Choose only what the evidence requires:

1. **Intersection-first compilation:** begin with Object/relation/time conjunctions already
   expressible by the algebra.
2. **Progressive relaxation:** execute broader tiers only when narrow tiers fail coverage.
3. **Route convergence:** use existing fused receipts to rank candidates found by independent strong
   routes.
4. **Incidental Object specificity:** discount common Objects only when they are not explicit query
   anchors.
5. **Source demotion:** make Source a filter/tie-breaker when marginal recall proves it adds mostly
   distractors.
6. **Vector fallback:** consider only for remaining demonstrated semantic recall gaps.

### 6.4.3 Forbidden implementation

- no learned scoring model;
- no new retrieval service;
- no new graph database;
- no mandatory embedding call;
- no LLM-authored executable retrieval programs;
- no access filtering after candidate generation; and
- no unbounded relaxation or history scan.

### 6.4.4 Acceptance

The smallest chosen change must improve the labeled failing needs without regressing:

- supporting/counterevidence coverage;
- access isolation;
- snapshot/replay determinism;
- exact provenance and revision retrieval;
- current Proposition closure;
- long-document budgets; or
- 100k Evidence/Proposition/document-section scale diagnostics.

If no Gate 0/1 evidence justifies candidate changes, mark Gate 4 `not required` rather than creating
work to satisfy the plan.

---

## Gate 5 — observability, evaluation and qualification

### Goal

Make promotion decisions from causal semantic outcomes rather than activity counters or exact
wording.

### 6.5.1 Retrieval funnel

For provider-free and live evaluation, report per need:

```text
question generated
programs generated
raw/unique candidates
role-labeled sufficient Evidence present?
per-need selected
protected
issued
cited
semantic consequence
```

Do not persist every raw candidate in the ordinary production Semantic journal unless the forensic
runner proves it is operationally necessary. Keep full raw traces in bounded evaluation artifacts;
ordinary receipts retain counts, digests, issued handles and omissions.

### 6.5.2 Investigation metrics

Report:

- opened, continued, resolved, rejected and expired;
- surfaced versus internally matched;
- surfaced omissions/no-progress;
- broad activation suppressed;
- strong reactivation after suppression;
- duplicate/overlapping questions by exact normalization;
- local-only resolutions;
- reusable resolutions represented by existing Memory;
- reusable resolutions producing Memory actions; and
- resolution Evidence distance computed from actual cited Evidence sequences.

Fix the previous `resolution_evidence_distance.count=0` defect with a focused `0BE61D` regression.

### 6.5.3 Memory quality

Report:

- routine status basis rate;
- Proposition meanings substantially duplicating Object-state summaries in the labeled fixtures;
- direct durable facts retained;
- delayed causal/dependency Propositions;
- cross-Object reusable Propositions;
- single- versus multi-Evidence basis as topology diagnostics, not quality alone;
- support actions from the authoritative database rather than incomplete event aggregation; and
- current-Object lifecycle fragmentation.

### 6.5.4 Semantic-slot checkpoint scoring

Retain citation, access, stale-state and forbidden-fragment checks.

Replace pass/fail dependence on exact tense/date substrings with deterministic structured slots
already available from the generated oracle:

- subject/Object;
- predicate/event;
- date or bounded temporal value;
- tracked numeric/string value;
- required qualification where applicable.

Keep exact-string/fragment results as diagnostics. Do not add an LLM evaluator to decide the primary
checkpoint pass.

### 6.5.5 Prompt and cost

Continue recording:

- rendered prompt characters;
- prompt components;
- Searches and physical calls per signal;
- latency;
- output size;
- Investigation context growth; and
- Search-history growth.

Do not reduce bootstrap or context aggressively until Gate 1 proves Search delivery. Later prompt
compaction must reuse current cumulative-delta Search projection rather than add another summary
layer.

### 6.5.6 Provider-free full gate

Before any live execution, pass:

1. focused tests from Gates 0–3;
2. complete `tests/retrieval`;
3. complete `tests/semantic_loop` and provider tests;
4. workflow assimilation/reconciliation/Investigation tests;
5. CompanyYear executor and bundle analysis tests;
6. strict mypy;
7. Ruff format/check;
8. migration manifest/checks;
9. public contract snapshot;
10. architecture checks;
11. I0–I10; and
12. complete pytest under at least the repository's declared normal hash layout.

Do not call a component test, deterministic replay or full provider-free gate live-model proof.

### 6.5.7 Staged live qualification

Every stage requires explicit authorization and a fresh digest-separated open-only bundle.

#### Stage A — 50–100 signals

Purpose:

- provider schema compatibility;
- two-question/two-round behavior;
- local repair;
- Evidence floor/omissions;
- no immediate status-copy regression; and
- no orphan/provider-process failure.

Current-byte result (2026-08-16): a fresh authorized open-only run stopped normally at exactly 100
signals. Eleven real-model finalization calls succeeded with zero provider/schema failures, repairs
or orphan processes; routine processing produced 87 cited Object-state effects and zero canonical
Propositions. Three later effects reused older Evidence, with a maximum 69-sequence lookback. The
run issued no Search and opened no Investigation, so only finalization compatibility, sparse Memory,
Object-state behavior and process safety were exercised. Search response compatibility,
two-question/two-round behavior, local repair and Evidence-floor/omission behavior remain untested
by this natural Stage A slice and must not be inferred from it.

Object-state accumulation amendment (2026-08-16): audit of the retained run found that 54 of 57
state updates cited no older Evidence and usually replaced the headline with the newest source
status. The model had prior state text but not its issued provenance handles. Prompt v14 and
`ObjectLocalStateContext.supporting_evidence_handles` repair that narrow authority seam: preserve
still-useful independent dimensions, cite issued prior support, and use existing Search when the
needed prior Evidence is absent. The state remains one compact full replacement; do not add slots,
automatic Evidence union, another state schema or a new retrieval pathway unless later evidence
requires them.

#### Stage B — 150–250 signals

Purpose:

- Investigation opening selectivity;
- surfaced no-progress behavior;
- Search-before-persistence;
- prompt/backlog growth;
- early retrieval funnel classifications; and
- direct durable fact retention.

#### Stage C — fresh 1,000 signals

Purpose:

- delayed old-Evidence learning;
- useful Investigation settlement;
- status-Proposition containment;
- semantic-slot checkpoints;
- longitudinal prompt/cost stability; and
- complete portable/database receipt integrity.

Never continue from the existing 450-signal run after code changes.

## 7. Predeclared acceptance criteria

### Retrieval

- zero silently dropped fair-selected Evidence items;
- every need with an eligible Evidence candidate receives its Evidence floor unless a typed hard
  bound prevents it;
- at most two questions per CompanyYear Search round;
- at most two rounds per semantic run;
- candidate → selected → issued → cited survival is queryable;
- provider-free delayed-learning fixtures recover required old Evidence; and
- access-invisible candidates never appear in the funnel.

### Object-local state

- routine lifecycle primarily updates state rather than Memory;
- older Evidence continues to affect later state;
- state remains compact and Evidence-cited;
- source disagreement and uncertainty remain qualified; and
- state is never treated as Proposition basis or Answer authority.

### Investigations

- no Investigation opens before available current-run Search;
- ordinary local lifecycle ambiguity does not require an Investigation;
- equivalent exact questions continue one Investigation;
- surfaced omission increments no-progress exactly once;
- unsurfaced candidates receive no penalty;
- repeated broad no-progress activation is suppressed at the configured threshold;
- strong later Evidence can reactivate and settle the Investigation;
- every resolution records local-only or reusable settlement; and
- reusable settlement is either represented by issued current Memory or accompanied by a related
  admitted Memory action.

### Propositions

- routine status copying is materially lower than the 450-signal baseline;
- direct authoritative durable facts remain admitted;
- established cross-Object structures can be admitted directly;
- delayed causal/dependency fixtures create appropriately qualified Propositions using old and new
  Evidence; and
- no arbitrary multi-Evidence minimum is imposed.

### Evaluation

- checkpoint pass uses semantic slots rather than tense/date formatting;
- support counts match authoritative database rows;
- resolution distance recognizes the preserved delayed-resolution case;
- every labeled need has one primary failure classification; and
- live receipts distinguish operational success from semantic qualification.

## 8. Global wiring and compatibility inventory

Every significant change must be traced through this inventory before closeout.

| Area | Expected action |
|---|---|
| Retrieval internal allocator | Modify mode-specific order and protected Evidence threading |
| Retrieval result contract | Prefer existing per-need coverage/omissions; change only if proven insufficient |
| Semantic execution config | Add per-Search question cap and Investigation suppression threshold |
| CompanyYear config composition | Use two rounds and two questions; digest changes automatically |
| Prompt/provider projection | v13 ordering, limits and settlement fields |
| Semantic tool contracts | Add resolution durability and optional represented Proposition handle |
| Runtime finalization | Validate settlement set, add surfaced omission effects |
| Investigation store | Persist settlement and use configured suppression threshold |
| Journal/replay | Include new resolution fields and deterministic internal no-progress effects |
| Portable export/database dump | Include migration 007 columns and verify matching table counts |
| Evaluation | Add forensic analyzer, semantic slots and corrected counters |
| Public API snapshot | Refresh only for actual public contract/config changes |
| Historical receipts | Preserve; add nullable/backward-readable fields rather than rewriting artifacts |
| Learning records | Update journey; add decisions only for implemented material choices; update TODOs only when status changes |

## 9. Cleanup and retirement plan

This plan changes active behavior without deleting historical evidence readers prematurely.

### Retire from active behavior

- four-question CompanyYear semantic Search;
- Proposition-first per-need allocation in assimilation/Investigation mode;
- silent fair-Evidence eviction;
- opening a persistent Investigation before available current-run Search;
- treating ordinary Object lifecycle ambiguity as Investigation-worthy;
- explicit provider restatements that merely say an Investigation is still unresolved; and
- exact wording/date formatting as the primary checkpoint pass criterion.

### Preserve for compatibility

- public `SearchCall` capacity of four for answering and historical fixtures;
- internal/store `KEEP_OPEN` disposition;
- Investigation v1/v2 readers;
- v12 prompt text in historical receipts and Git;
- current canonical Memory operations;
- historical run configuration containing `search_before_finalization`; and
- every preserved live/failure bundle.

### Keep cancelled or deferred

- Object dossier active construction;
- Object Observation Views, cursors and rebasing;
- background convergence/reflection workers;
- fuzzy Investigation merging;
- automatic canonical synthesis/subsumption;
- embeddings in normal runtime;
- typed connector state-slot continuity; and
- parent-document expansion without stored parent links.

### Later cleanup trigger

Do not add cleanup work merely because this plan mentions old compatibility. Use existing TODOs or
create a new TODO only when implementation explicitly defers deletion. Delete compatibility only
after all preserved artifact readers and mutable deployments no longer need it.

## 10. Risks and controls

| Risk | Control |
|---|---|
| Evidence-first Search lowers useful Memory visibility | Apply only to semantic modes; answering remains Proposition-first |
| Two Search rounds increase cost | Limit to two questions, retain four results per round, use a 4,000-character Search budget and measure calls/prompts |
| Search-before-open suppresses future-dependent questions | Provider-free ambiguous fixture; allow persistence after Search remains unresolved |
| `represented_by` becomes an authority bypass | Issued-current validation; no citation/lifecycle bypass; evaluation checks equivalence quality |
| Omission penalizes unseen Investigation | Derive effects only from exact surfaced turn contract |
| No-progress threshold hides useful cases | Strong routes remain; threshold is configured and measured one through five |
| Audit reconstruction diverges from live internals | Same bytes/database/snapshot; reversed replay; explicit reconstruction boundary |
| Semantic-slot scorer becomes another ontology | Use only existing generated oracle fields; keep scope to checkpoint facts |
| Gate 4 becomes an unbounded retriever rewrite | Require labeled failure evidence and one smallest accepted change |
| Dirty worktree changes are conflated | Keep implementation scoped, report baseline, and never overwrite preserved bundles |

## 11. Documentation and proof records

At implementation closeout:

1. update the current-position section and append a dated entry in `docs/learnings/journey.md`;
2. add or supersede a decision only for material behavior actually implemented;
3. record reusable lessons from observed failures or invalidated assumptions in
   `docs/learnings/learnings.md`;
4. update `docs/learnings/todo.md` only for explicitly completed, resumed, cancelled or newly
   deferred work;
5. list every added, changed, retired, preserved and deferred contract;
6. distinguish component, provider-free, capped-live and formal qualification claims; and
7. preserve the failed/pre-fix artifacts that justified each repair.

Do not make empty documentation edits merely to satisfy the checklist.

## 12. Definition of done

### 12.1 Implementation closeout — 2026-08-16

The core runtime changes in Gates 1–3 and the evaluation/telemetry changes in Gate 5 are
implemented. Gate 4 did not activate because the retained-run replay showed a delivery-allocation
defect without requiring a new candidate pathway. In particular:

- semantic Search now protects an Evidence floor per information need before optional Proposition
  capacity, while Answer mode remains Proposition-first;
- CompanyYear uses at most two questions per Search and the existing two-round loop;
- prompt v13 requires current-state comparison, focused Search, same-run adjudication and
  settlement before persistent curiosity;
- surfaced Investigation omission advances trusted no-progress state and repeated no-progress is
  suppressed;
- Investigation resolution now records `local_only` or `reusable_structure`, with reusable
  settlement tied to issued current Memory or an overlapping admitted action;
- checkpoint scoring uses semantic slots while preserving exact-fragment counts as diagnostics;
- authoritative database counters and prompt-component sizes are persisted; and
- the forensic analyzer and immutable read-only replay receipt are provider-free and write-free.

The retained 450-signal database contains 70 authoritative Search rows and 259 needs. Sixty-nine
Searches/258 needs replay under the current frozen-snapshot rules; one is correctly rejected as
stale. On those replayable requests, selected Evidence increases from 67 to 159 and needs receiving
Evidence increase from 62 to 140. The replay records 128 typed character-budget omissions rather
than silently dropping them, and all monitored database row counts remain unchanged. Receipt:
`artifacts/evaluation/retrieval-forensics/object-state-v12-450-delivery-replay-v1.json`.

This is not the whole definition of done below. No expert-reviewed hidden approximately-40-case
semantic label set was fabricated, no real model was called, and no fresh live stage was run. Those
remain qualification work under TODO-20260811-022. The current implementation therefore proves
the mechanisms and the delivery repair provider-free; it does not yet prove live semantic yield.

After this provider-free closeout, the user explicitly set the next CompanyYear configuration to
version 5: ten signals per assimilation batch, 25,000 bootstrap characters, four results and 4,000
characters per Search round, and a 100,000-character rendered-prompt circuit breaker. The existing
two-question/two-round Search limits remain unchanged. These are fresh-run operational limits, not
evidence that a larger prompt improves semantic quality; the staged live gates must measure that.

This plan is complete only when:

1. the preserved 450-signal needs have an immutable role-labeled forensic baseline;
2. a post-fix replay proves correct semantic-mode Evidence delivery;
3. provider-free fixtures prove state-only evolution, direct durable learning, delayed causal
   learning, false-causality restraint and cross-Object handling;
4. surfaced omission, suppression, reactivation and all three settlement outcomes pass storage,
   runtime, provider, replay and access tests;
5. known evaluation defects are repaired;
6. the full provider-free gate passes;
7. authorized fresh live stages meet their predeclared criteria; and
8. the fresh 1,000-signal receipt demonstrates that older Evidence can move through precise Search
   into correct reusable Memory while routine local evolution remains primarily in Object state.

The intended end state is:

```text
Evidence tells Fyralis what happened.

Object-local state tells it what is going on.

Search adjudicates newly visible uncertainty immediately.

Investigation persists only uncertainty that survives the current run.

Proposition preserves only reusable structure Fyralis has actually learned.
```
