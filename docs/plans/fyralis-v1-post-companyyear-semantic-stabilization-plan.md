# Fyralis v1 Post-CompanyYear Semantic Stabilization Plan

Status: implemented and provider-free gated on 2026-08-13. Live v9 confirms the pronoun,
repair-drift, compact-prompt and circuit-breaker mechanics, including a 58,313-character maximum
under the 60,000 hard limit. The canary then stopped at 700 signals on persistent routine
over-materialization and action-count pressure. Stabilization is complete as system work; the
remaining failure is live semantic selectivity, not permission to weaken the quality gate.

The plan separates confirmed production defects from evaluation gaps. The only core runtime changes should be pronoun grounding and prompt rendering. Everything else should reuse existing journals, retrieval, workflows, evaluators, and CompanyYear orchestration.

## Guiding constraints

- Preserve identity, Evidence, Memory, access, and lifecycle authority.
- Do not add canonical primitives.
- Do not add automatic subsumption or fuzzy Proposition merging.
- Do not redesign Retrieval.
- Keep diagnostic and qualification logic inside `fyralis.evaluation` or the CompanyYear runner.
- Prove provider-free behavior before any real-model call.
- Never resume the preserved v6 execution after runtime changes.
- Keep the Investigation Frontier as a separate work package, but make the stabilization work below a prerequisite for its next live canary.

## Phase 0 — Freeze the evidence and establish acceptance fixtures

Before changing runtime behavior:

1. Preserve the v6 run bundle and database unchanged.
2. Extract small immutable fixtures from its saved attempts:
   - the compact six-action response rejected by `unknown_object[its]`;
   - the nineteen-action repair;
   - one later 17–20-action routine batch;
   - all four `it/its` repair examples;
   - the three hidden-story primary/corroboration sequences;
   - the one long-document input and accepted Propositions.
3. Store only the minimum provider-visible content and opaque handles needed for deterministic replay.
4. Record fixture digests so tests cannot silently drift.

Suggested new fixture directory:

```text
tests/semantic_loop/fixtures/companyyear_v6/
```

Suggested files:

```text
pronoun_six_action.json
pronoun_nineteen_action_repair.json
later_routine_batch.json
hidden_story_corroboration.json
long_document_plan.json
```

Exit condition:

- Fixtures reconstruct the observed action counts, citations, and failure codes.
- No provider call is needed.
- No preserved execution artifact is modified.

## Phase 1 — Fix pronoun/coreference grounding

### 1.1 Narrow behavior change

Modify:

- `src/fyralis/objects/resolution.py`
- potentially `src/fyralis/semantic_loop/admission.py`
- focused tests only.

Current behavior treats every matched pronoun as an unresolved Object. Replace it with:

```text
canonical name or alias
    → normal Object grounding

closed-class pronoun with a prior grounded name in the same statement
    → grammatical reference; no additional Object required

closed-class pronoun without a local grounded antecedent
    → unresolved_reference

unknown proper name
    → unknown_object

ambiguous proper name
    → ambiguous_object
```

Do not implement general-purpose coreference resolution.

A sufficient deterministic rule is:

1. Ground exact canonical names and aliases as today.
2. Detect pronouns not already inside a grounded canonical name such as `IT`.
3. Find the preceding sentence boundary.
4. If the same sentence contains an earlier, unambiguous grounded Object, treat the pronoun as locally referential and do not create another Object match.
5. Otherwise return it as an unresolved reference.
6. Continue rejecting `former` and `latter`; their referents are less safely determined.

Pronouns covered:

```text
he
she
they
it
him
her
them
his
hers
their
theirs
its
```

Do not make `this` and `that` canonical Object candidates. They are normally determiners or discourse references, not identities.

### 1.2 Preserve the Person firewall

The locally resolved pronoun does not independently authorize a Person.

For:

> “Maya Chen said she approved Atlas.”

the action still must cite Evidence that binds Maya Chen. The grounded Person is Maya Chen; `she` does not add or select another identity.

### 1.3 Tests

Update or add:

- `tests/objects/test_postgres_registry.py`
- `tests/semantic_loop/test_trusted_admission.py`
- `tests/semantic_loop/test_runtime_loop.py`
- `tests/workflows/test_assimilation.py`

Required cases:

1. `IT approved Atlas` still grounds canonical organization `IT`.
2. `Project Atlas moved its launch date` passes.
3. `Maya Chen said she approved Atlas` passes only when cited Evidence binds Maya.
4. `It approved Atlas` fails as `unresolved_reference`.
5. `The former approved Atlas` remains rejected.
6. Unknown named Object remains `unknown_object`.
7. Ambiguous Object remains `ambiguous_object`.
8. A visible but action-unauthorized Person remains rejected.
9. Remember, Replace, and Retire apply the same rule.
10. The exact six-action fixture commits in one model response with zero repair.
11. Action count remains six.
12. The two multi-Evidence syntheses remain multi-Evidence actions.

Exit condition:

- All four persisted `it/its` drafts no longer require repair.
- No identity, citation, or access test is weakened.

## Phase 2 — Measure repair drift without building a repair framework

The reviewer is correct that repairs can change semantic topology. The simplest first response is measurement and evaluation gating, not a new generic repair language.

### 2.1 Add an evaluation-only drift calculator

New file:

```text
src/fyralis/evaluation/repair_drift.py
```

Input:

- rejected complete finalization;
- subsequent repair finalization;
- rejection code;
- issued trigger Evidence handles.

Output:

```python
class RepairDriftObservation:
    error_code
    actions_before
    actions_after
    action_kinds_before
    action_kinds_after
    targets_before_digest
    targets_after_digest
    cited_evidence_before_digest
    cited_evidence_after_digest
    trigger_coverage_before
    trigger_coverage_after
    multi_evidence_actions_before
    multi_evidence_actions_after
    no_change_count_before
    no_change_count_after
    meaning_characters_before
    meaning_characters_after
    topology_preserved
```

Use digests instead of copying raw generated meanings into additional receipts.

### 2.2 Reuse existing attempts

Do not add a database table.

The necessary data already exists in:

```text
semantic_runs.attempts.response_json
semantic_runs.attempts.error_code
```

Calculate repair drift:

- during CompanyYear runtime-trace extraction;
- during final bundle analysis;
- during deterministic fixture tests.

Persist aggregate observations in:

```text
analysis.json
events.jsonl runtime trace
```

### 2.3 Canary safety policy

For the next live evaluation:

- any repair records drift metrics;
- a repair that changes action count, action types, targets, or multi-Evidence topology raises a quality-gate violation;
- complete the current database transaction safely;
- close out and preserve the partial bundle;
- do not continue feeding the changed Memory into later batches.

This protects evaluations immediately.

### 2.4 Do not introduce a universal topology lock yet

A hard topology lock would be unsafe for:

- illegal targets;
- unauthorized identities;
- inaccessible Evidence;
- missing support;
- conflicting actions.

After the pronoun fix, there is no remaining observed “wording-only” repair class requiring a new protocol. Add a locked wording-only repair mode only if another concrete surface-only failure is observed.

Tests:

```text
6 → 19 repair is measured as topology drift
1 → 1 wording rewrite is measured as preserved
same count but changed target is drift
same targets but lost multi-Evidence basis is drift
semantic repair is measured but not automatically blocked outside evaluation
```

## Phase 3 — Compact the provider prompt

This is the second confirmed production problem.

### 3.1 Keep the trusted request unchanged

Do not change `ContextBundle` authority or the journaled request initially.

Instead, add a compact provider projection inside:

- `src/fyralis/providers/codex_cli.py`
- `src/fyralis/evaluation/model_adapter.py`

Suggested helper:

```python
def compact_provider_payload(
    request: SemanticTurnRequest,
) -> dict[str, object]:
    ...
```

The journal still stores and digests the full request. The model receives a smaller semantic projection.

### 3.2 Retain model-required fields

Keep:

```text
mode
phase
capabilities
trusted instructions
trigger
remaining Search rounds
mutable Proposition handles
corroboration Proposition handles
Evidence content and handles
Object handle/kind/name
source handle/type/role/authority
current Proposition meaning and handles
direct lifecycle targets
coverage limitations
prior Search questions and new semantic results
```

### 3.3 Remove model-irrelevant diagnostics

Keep these in receipts but omit them from the model prompt:

```text
Retrieval program IDs
candidate counts per internal program
fusion scores
why_retrieved ranking traces
full BudgetReport internals
snapshot digests and cutoff versions
descriptor versions
repeated search-round bookkeeping
provider-neutral receipt metadata
```

### 3.4 Compact Objects and sources

Objects already appear once. Reduce their payload:

```text
handle
kind
canonical_name
aliases actually occurring in visible Evidence or Proposition meanings
```

Do not render every registered alias.

Sources:

```text
handle
source_type
semantic_role
concise authority note
concise freshness note only when temporally relevant
```

### 3.5 Compact Search history

The stateless model still needs newly retrieved content, but it does not need verbose historical round structure.

Render:

```text
questions already asked
cumulative new Evidence
cumulative new Propositions
new Objects/sources needed by those records
coverage omissions
truncated/unavailable flags
```

Do not repeat a record already present in bootstrap or an earlier Search result.

### 3.6 Preserve Evidence authority

Do not summarize or truncate the text of an issued Evidence item without making that omission explicit.

First reduce:

- how many optional records are selected;
- metadata around them;
- repetition.

Full trigger Evidence remains mandatory.

### 3.7 Rendered-prompt hard limit

Extend `EvaluationOnlyModelAdapter` with:

```python
rendered_prompt_character_limit: int | None
```

For the next CompanyYear canary:

```text
hard maximum = 60,000 characters
target median = 40,000 characters
```

Before a physical call:

1. Render the exact provider prompt.
2. Measure characters.
3. If above the hard maximum, make no provider call.
4. Return a typed evaluation failure.
5. Close out the run and preserve state.

Median compliance is measured over windows and at closeout.

### 3.8 Prompt projection tests

Add:

- `tests/providers/test_codex_cli.py`
- `tests/evaluation/test_phase9_model_adapter.py`
- new `tests/evaluation/test_prompt_projection.py`

Prove:

- every Evidence handle in generated actions can be mapped to issued full Evidence;
- every Object and Proposition handle remains issued;
- no canonical IDs leak;
- access-hidden items remain absent;
- mutable/corroboration authority is unchanged;
- compact rendering is deterministic;
- full request digest remains unchanged;
- exact rendered size is recorded;
- representative v6 prompts meet the 60k maximum;
- the fixture median is at or below 40k before another live run.

Versioning:

```text
semantic prompt: v7 → v8 if trusted wording changes
provider protocol: compact-search-v2 → compact-search-v3
```

Because the frontier plan currently reserves prompt v8, update that plan to use v9 if these changes are implemented first.

## Phase 4 — Add windowed canary quality gates

New file:

```text
src/fyralis/evaluation/canary_quality.py
```

Integrate only into:

- `src/fyralis/app/companyyear.py`
- `src/fyralis/app/companyyear_bundle.py`
- `scripts/run_companyyear_corpus.py`

Do not place this policy inside Memory or the Semantic Loop.

### 4.1 Window definition

Use completed assimilation batches as the atomic boundary.

Recommended initial window:

```text
5 completed batches
approximately 100 trigger signals
evaluated after each batch
```

Use overlapping trailing windows.

### 4.2 Over-materialization metrics

Per window:

```text
routine Evidence count
routine Proposition count
routine retention ratio
single-Evidence basis ratio
multi-Evidence action ratio
Evidence characters
new Proposition characters
character compression ratio
actions per batch
repeated Object concentration
rendered prompt p50/max
repair drift count
```

Initial stop rule:

- flag if at least two materialization metrics fail in one window;
- stop if the condition persists for two consecutive windows;
- stop immediately after safe batch closure for repair topology drift or hard prompt overflow.

Thresholds should be configuration fields included in the run digest.

Suggested starting thresholds:

```text
routine retention warning: >25%
routine retention hard failure: >40%
compression warning: <3:1
compression hard failure: <2:1
single-Evidence basis warning: >80% when routine retention is also high
actions per 20-trigger batch hard failure: >12 for two windows
```

These are canary thresholds, not Memory admission rules.

### 4.3 Under-extraction metrics

Use hidden evaluation expectations, never provider-visible oracle data:

```text
durable facts expected so far
durable facts immediately captured
durable facts eventually retrievable
scheduled question score
required current state present
known multi-Evidence patterns synthesized
citation completeness
```

A healthy run must not pass merely by creating nothing.

### 4.4 Stop receipt

Add an immutable closeout record:

```python
class CanaryQualityStop:
    window_start
    window_end
    failed_metrics
    observed_values
    configured_thresholds
    last_completed_batch
    next_ordinal
```

The process should:

1. Stop after the current durable batch boundary.
2. Produce normal portable export and database dump.
3. Mark the run `partial`.
4. Record `quality_gate_stop`, not a system failure.
5. Leave the database queryable.

## Phase 5 — Strengthen immediate durable-fact evaluation

Reuse existing evaluation machinery.

Extend:

```text
src/fyralis/evaluation/open_cases.json
tests/evaluation/test_open_scenarios.py
```

Add cases for:

- ownership change;
- confirmed blocker;
- customer commitment;
- deadline shift;
- authorization;
- authorization withdrawal;
- material dependency;
- significant metric movement;
- provisional metric noise;
- repeated routine status noise.

Each case declares:

```text
required immediate effect
permitted delayed effect
forbidden effects
required qualifiers
required Object bindings
required Evidence basis
```

Score:

```text
immediate recall
eventual recall
false-positive retention
topology quality
```

Provider-free scripted cases prove harness correctness. A real-model score remains a separately authorized gate.

## Phase 6 — Verify corroboration without changing production behavior

Extend:

```text
src/fyralis/evaluation/semantic_topology_cases.json
tests/evaluation/test_semantic_topology.py
tests/semantic_loop/test_runtime_loop.py
```

Required fixed-state fixtures:

1. Existing complete Proposition + independent complete restatement → Support.
2. No existing Proposition + one Evidence → Remember.
3. No existing Proposition + primary found through Search + corroboration → one Remember with joint basis.
4. Existing qualified Proposition + partial restatement → no Support.
5. Existing Proposition + new qualifier → new or updated durable meaning, not Support.
6. Same-source complete refresh → lifecycle-authorized basis replacement.
7. Independent disagreement → separate attributed perspective or conflict, not Support.
8. Attribution difference that does not alter truth condition → Support.
9. Attribution difference that changes truth condition → distinct Proposition.

Production changes are permitted only if these fixed-state cases expose an actual admission/runtime defect.

The observed three hidden-story topologies alone do not justify rewriting `same_as`.

## Phase 7 — Build the Memory-feedback A/B/C experiment

New provider-free/live harness:

```text
scripts/run_memory_feedback_ablation.py
tests/evaluation/test_memory_feedback_ablation.py
```

### 7.1 Arms

```text
A: compact six-action Memory
B: noisy nineteen-action Memory
C: noisy Memory exists but is excluded from bootstrap
```

Everything else stays identical:

```text
trigger Evidence
snapshot
principal/access
Objects and sources
prompt version
Search budget
model/reasoning effort
rendered context budget
```

### 7.2 Provider-free proof

First prove:

- only Memory visibility differs;
- all access and handle closures remain valid;
- all three prompts are digest-recorded;
- no canonical writes occur;
- replay is deterministic;
- receipt cannot be overwritten with different content.

### 7.3 Live experiment

This requires explicit authorization.

Recommended evidence level:

```text
3 repetitions per arm
9 physical calls total
no canonical writes
```

Measure:

```text
actions
routine remembers
multi-Evidence actions
basis Evidence per action
output characters
Search requests
no_change coverage
```

Do not add fixed exemplar Propositions before completing this experiment; exemplars would introduce another imitation variable.

## Phase 8 — Add answerability-driven checkpoints

Reuse the existing grounded question-answering service.

### 8.1 Early schedule

Create an evaluation-only question schedule with checkpoints around:

```text
ordinal 200
ordinal 400
ordinal 600
ordinal 800
ordinal 1,000
```

The schedule must be stored outside provider-visible runtime corpus data.

Questions should cover:

```text
current blocker
recent change
customer commitment
cross-source disagreement
recurring implementation delay
causal explanation
ownership
material risk
emerging pattern
```

### 8.2 Three equal-budget lanes

At each frozen checkpoint compare:

```text
Evidence-only Retrieval
Proposition Memory + Evidence fallback
Proposition Memory + Investigation Frontier
```

Hold constant:

```text
principal
snapshot time
answer model
rendered prompt budget
Search rounds
answer output budget
```

### 8.3 Scoring

Do not use exact normalized text alone.

Use deterministic requirements:

```text
required entities
required values
required dates
required qualifiers
required currentness
forbidden stale claims
minimum citation set
access assertions
acceptable abstention conditions
```

Measure:

```text
answer correctness
citation correctness
current-state accuracy
temporal accuracy
conflict handling
context characters
Search calls
latency
```

This is the primary product-level evaluation for the frontier.

## Phase 9 — Strengthen long-document semantic evaluation

Do not modify document primitives or ontology.

Reuse the existing eight document kinds and document revision pipeline.

Add:

```text
tests/evaluation/test_long_document_semantics.py
tests/workflows/test_document_semantic_revision.py
```

Scenarios:

1. Strategy/project plan.
2. Meeting transcript.
3. Board-style operating review.
4. Policy/playbook.
5. Incident postmortem.
6. Financial/operating plan.
7. Customer case/proposal.
8. Technical design.

For each document, verify:

```text
independent facts split correctly
qualifiers remain attached
numbers and dates remain exact
opinions remain attributed
cross-section synthesis cites all necessary sections
one changed section affects only related Propositions
unchanged sections do not create new Memory
removed sections stop supporting current claims
narrow fact retrieval does not hydrate unrelated sections
```

Provider-free tests prove deterministic structure and workflow behavior. A later live canary should use one document per shape rather than relying on corpus order to encounter them.

## Phase 10 — Positive lifecycle qualification

No production change should be needed.

Create a small deterministic/live scenario runner reusing existing workflows:

```text
scripts/run_positive_lifecycle_canary.py
tests/evaluation/test_positive_lifecycle_canary.py
```

Cases:

```text
current state + direct source revision → Replace
forecast + explicit retraction/no successor → Retire
current fact + independent confirmation → Support
```

Provider-free first:

- exact targets;
- exact effects;
- no Search authority leakage;
- complete Evidence basis;
- correct history.

Then, with explicit authorization:

- fresh database;
- 10–20 signals;
- hard physical-call cap;
- exact runtime/configuration digest;
- immutable receipt;
- no CompanyYear continuation.

## Phase 11 — Integrate with the Investigation Frontier

Before the frontier's first live canary, require:

- pronoun regression passing;
- repair-drift measurement active;
- rendered prompt hard limit active;
- windowed over/under-extraction gates active;
- early answerability checkpoints available.

Frontier implementation should then update versioning to:

```text
semantic prompt: v9
provider protocol: compact-search-v4 if the response schema changes
investigation frontier: investigation-frontier-v1
```

Do not combine frontier database work with lifecycle, document, or identity changes.

## Proof ladder

### Gate A — Focused unit tests

```text
pronoun/coreference
Person authorization
repair-drift calculator
compact provider projection
rendered prompt limit
window calculations
corroboration fixtures
```

### Gate B — Focused PostgreSQL/workflow tests

```text
assimilation with local pronouns
reconciliation with local pronouns
repair journal replay
quality stop after durable boundary
portable state after quality stop
positive lifecycle
document revision locality
question snapshot/replay
```

### Gate C — Full provider-free suite

Run:

```text
Ruff formatting/check
strict mypy
architecture dependency gate
public API snapshot
migration tests
full pytest suite
I0-I10
```

### Gate D — Provider-free evaluation matrix

Require:

- exact six-action response admitted;
- no identity regressions;
- prompt fixture median ≤40k;
- prompt fixture maximum ≤60k;
- window monitor catches the known 207/228 regime;
- under-extraction monitor catches deliberate missed durable facts;
- answerability ablation receipts are deterministic;
- no live calls.

### Gate E — Small authorized live diagnostics

Separately authorized:

1. Nine-call Memory-feedback A/B/C.
2. Tiny positive lifecycle canary.
3. Optional eight-document semantic canary.

Each uses a fresh database and immutable digest-separated receipt.

### Gate F — Fresh capped CompanyYear canary

Only after all prior gates pass:

- open partition only;
- exactly 1,000 signals;
- fresh database and execution bundle;
- hard rendered prompt limit;
- windowed automatic stop;
- scheduled answer checkpoints;
- sufficient physical-call allowance including questions;
- no sealed partition;
- no resumption across changed bytes.

## Completion criteria

This work is complete when:

1. The six-action response commits unchanged.
2. Unknown names and unauthorized Persons still fail.
3. Repair drift is measurable and cannot silently contaminate a canary.
4. Complete rendered prompts meet the 40k median/60k maximum targets.
5. A global average can no longer hide a failed trailing regime.
6. Immediate durable-fact recall is scored separately from eventual recall.
7. Corroboration is consistent under fixed prior-Memory states.
8. Replace, Retire, and Support have a bounded positive live proof.
9. Long-document semantic quality is tested across multiple shapes and revisions.
10. Memory feedback is either demonstrated or rejected through the A/B/C experiment.
11. Fyralis is evaluated by grounded company-question answerability, not only Proposition counts.
12. Identity, access, Evidence, lifecycle authority, and canonical closure remain unchanged.

The recommended implementation order is:

```text
pronoun fix
→ repair drift
→ prompt compaction
→ windowed gates
→ durable-fact/corroboration evaluations
→ Memory-feedback ablation
→ answerability checkpoints
→ long-document evaluation
→ provider-free full gates
→ small live diagnostics
→ Investigation Frontier
→ fresh 1,000-signal canary
```
