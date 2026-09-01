# Fyralis v1 Semantic Loop structural repair plan

- Status: implemented, provider-free proven and exploratory live-canary exercised on 2026-08-10
- Position: bounded pre-Phase-8 repair; it does not create a new product phase
- Authority: user request plus the reviewer structural-repair specification, amended below to
  preserve accepted canonical invariants and the current evaluation-only provider transport
- Proof boundary: provider-free implementation/regression proof plus one explicitly authorized
  open-synthetic live canary; no provider selection, I9-I11, deployment or production claim

## 1. Objective

Make one Evidence signal or source revision produce one complete semantic draft, validate the whole
draft deterministically and commit all admitted effects atomically. Remove the separate completion
turn and the coupling between semantic width, repair and provider-call count.

Preserve the existing architecture:

```text
immutable Evidence
stable Object identity
natural-language Proposition
immutable Proposition creation basis
basis/corroboration access semantics
supersession and retirement history
deterministic Retrieval snapshots
Trusted Admission
one atomic PostgreSQL Memory apply
idempotent journals and fail-closed recovery
```

Do not add a canonical primitive, semantic compiler, closure-review model, general coreference
resolver, ontology, planner, projection or speculative paging mechanism.

## 2. Accepted amendments to the reviewer specification

### 2.1 Finalization is a transport draft, not a canonical batch

The current Codex CLI adapter returns one schema-constrained JSON value rather than native parallel
tool calls. Introduce one provider-visible finalization response containing an ordered tuple of
semantic lifecycle calls. The tuple is only a transport draft: it contains natural-language calls
and issued handles, no canonical IDs, Object arrays, Evidence roles, access labels, transaction
metadata or temporary IDs. Runtime validation remains order-independent and creates the internal
`MemoryEditBatch`.

Preserve typed read-only Answer finalization for Phase 8.

### 2.2 `same_as` reuses existing canonical primitives

Replace model-facing `support(target, evidence)` with `same_as(target)`. The runtime uses the single
trigger Evidence and deterministically derives the canonical effect:

- newer revision from the same source-native lineage as the target's basis: create a same-meaning
  `Replace` using the trigger as the new immutable basis;
- independent source: create the existing internal `Support` corroboration effect.

Do not mutate creation basis in place and do not add a `current_basis` view. Same-source persistence
therefore keeps access and future source-revision impact aligned through existing immutable
supersession semantics.

### 2.3 Reference preflight supplements Object grounding

Add a small deterministic generated-statement reference check before Object grounding. It returns
all unsupported pronoun/deictic spans in one safe diagnostic. Keep the existing conservative Object
Grounder check as defense in depth and do not change source-level identity ambiguity behavior.

### 2.4 Consolidate source revisions first

One source revision must reconcile all directly affected current Propositions in one semantic
transaction. Preserve target rows and coverage receipts, but one scope-level attempt owns the
source-revision draft and settles all current targets only after its atomic outcome.

Initially retain exact per-target execution for Object binding corrections and Object merges. The
live evidence demonstrated source-revision fanout; it did not establish that broad identity events
need the same consolidation.

### 2.5 Full request bodies remain assay-only

Production journals continue storing typed attempts, digests, safe diagnostics and effects without
duplicating complete source/context bodies. Evaluation harnesses may persist sanitized full requests
and responses in explicit assay receipts.

## 3. Provider protocol

### Investigation response

```text
search(question)
```

Search is allowed only before finalization and uses the frozen Retrieval snapshot.

### Mutation finalization response

Exactly one of:

```text
actions = [remember | replace | same_as | retire, ...]  # 1..16
no_change(reason)
abstain(reason)
```

The response boundary closes the complete draft. There is no `completed` field and no staged edit
buffer across provider turns.

### Answer finalization response

Exactly one of:

```text
answer(segments, coverage_statement)
abstain(reason)
```

Question mode never receives Memory mutation capability.

### Budgets

```text
max_search_rounds = 2
max_finalization_attempts = 2  # initial plus one complete-draft repair
max_actions_per_finalization = 16
```

Provider/harness physical-call ceilings remain separate operational limits.

## 4. Deterministic preflight

Validate the complete draft before Memory apply:

1. response shape and action count;
2. issued Evidence citations and Proposition references;
3. target membership in the explicit mutable-target set;
4. citation syntax and nonempty cleaned language;
5. all unsupported generated-reference spans;
6. explicit Object grounding against issued Objects;
7. tenant/access closure;
8. one compatible action per target and no duplicate remembers;
9. expected versions, Object Registry and selected binding identity;
10. Memory's existing target-currentness, concurrency, supersession and atomicity checks.

One invalid action rejects the entire draft. A repair regenerates the complete response; the
runtime never retains valid siblings from a rejected draft.

Safe diagnostics include a stable code plus authorized details such as offending spans or target
handles. Unknown or ambiguous source referents still require `abstain`; generated-reference repair
must not guess source identity.

## 5. Semantic contract

The finalizer instructions must require:

- read the complete trigger Evidence;
- identify every independently maintainable durable meaning;
- compare each meaning to current Memory;
- emit all necessary actions in one response;
- preserve attribution, modality, time, qualification and causal roles in language;
- use `same_as` only when the current target already expresses the complete meaning;
- use clean current-state replacement wording unless transition narration is itself durable;
- cite the smallest sufficient Evidence basis;
- use explicit Object names and referentially closed noun phrases;
- use `retire` only when a current assertion should cease without a justified successor;
- use `no_change` only when the Evidence is understood and produces no durable semantic effect;
- use `abstain` when safe semantic effect or identity cannot be determined.

Lifecycle policy:

- explicit meaningful negative state, such as clearance withdrawn: `replace`;
- forecast/claim retracted without successor state: `retire`;
- negative current state later restored: `replace`;
- new truth after a genuine retirement with no current state: `remember`.

Use concise observed-failure examples. Do not add a large hypothetical example catalog to every
prompt.

## 6. Source-revision reconciliation

For `SOURCE_REVISION` only:

```text
route revision
  -> persist/coalesce one scope and its affected roots
  -> refresh every root to current target or latest retired history
  -> bootstrap one context containing all current mutable targets plus read-only history
  -> one finalization response
  -> one Trusted Admission bind
  -> one atomic Memory apply or one terminal no-write
  -> settle every accounted target and complete the scope
```

If there are no current targets, keep the existing newest-head zero-target admission and allow
`remember`. Ensure its canonical delta and semantic outcome appear in the same accounting path.

If a required set cannot fit current Retrieval/action budgets, fail the scope visibly. Do not add
paging until a measured regression requires it.

## 7. Evaluation and receipts

Keep exact structural checks for target legality, citations, access, provenance, currentness,
supersession, retirement, atomicity and canonical deltas.

Add predeclared semantic obligations that can be evaluated across the complete current Proposition
set:

- required meaning fragment groups;
- forbidden meanings;
- independent-maintainability constraints;
- qualification requirements;
- allowed lifecycle outcomes;
- local versus global forbidden-current-content scope;
- expected target availability.

Run dependency-bearing cases in two provider-free tracks:

1. cumulative biography using actual predecessor state;
2. oracle-seeded local state isolating each signal's behavior.

No LLM evaluator is introduced. The initial evaluator uses explicit deterministic obligations and
human-adjudicated open fixtures.

One workflow receipt/read model must expose trigger, mode, affected/mutable handles, Search
receipts, finalization attempts, safe diagnostics, proposed actions, Memory result, canonical delta,
terminal status, versions and timings. Reuse existing component journals and workflow rows rather
than duplicating canonical state in another table.

## 8. Work packages and owned files

### SR1 — finalization contracts and runtime

Primary files:

- `src/fyralis/semantic_loop/types.py`
- `src/fyralis/semantic_loop/tools.py`
- `src/fyralis/semantic_loop/runtime.py`
- `src/fyralis/semantic_loop/journal.py`
- `src/fyralis/semantic_loop/payload.py`
- `src/fyralis/providers/codex_cli.py`
- scripted providers, public exports and contract snapshot

Proof:

- three independent remembers in one response and one commit;
- repair followed by two or more valid edits;
- no completion field in public schema;
- Search/finalization budget separation and replay;
- Answer remains read-only.

### SR2 — admission, `same_as`, target legality and prompt

Primary files:

- `src/fyralis/semantic_loop/admission.py`
- `src/fyralis/semantic_loop/prompts.py`
- `src/fyralis/semantic_loop/errors.py`
- related tests and gate scripts

Proof:

- same-source persistence becomes same-meaning replacement with new basis;
- independent `same_as` becomes corroboration;
- retired/historical target is read-only before Memory apply;
- exact unresolved-reference spans drive one complete-draft repair;
- true source ambiguity abstains;
- clean successor and multi-fact deterministic scenarios.

### SR3 — source-wide reconciliation

Primary files:

- `src/fyralis/workflows/reconcile.py`
- `src/fyralis/workflows/types.py`
- `src/fyralis/retrieval/api.py` or existing request use only if required
- reconciliation tests and I8 gate script

Proof:

- keep A/change B/keep C uses one Semantic Loop invocation and one commit;
- granted -> withdrawn -> restored uses legal current targets;
- epistemic retirement and later true-retirement restoration remain distinct;
- zero-target recovery is complete and recorded;
- object correction/merge target behavior remains unchanged;
- crash/retry/coalescing/coverage semantics remain durable.

### SR4 — evaluation and assay receipts

Primary files:

- `src/fyralis/evaluation/` only if a small reusable contract is warranted;
- existing open scenarios/evaluators and assay helpers;
- provider-free manifests and tests.

Proof:

- commercial meaning can be satisfied across two current Propositions;
- globally forbidden stale value fails even when one clean Proposition matches;
- cumulative and oracle-seeded tracks distinguish cascades;
- zero-target creations count as observed effects;
- safe repair codes and complete drafts appear in receipts.

## 9. Required regression ladder

Before closeout:

1. focused contract/tool/provider tests;
2. Semantic Loop runtime/admission tests;
3. assimilation and reconciliation workflow tests;
4. deterministic cases A-Q from the reviewer specification, adapted to immutable-basis
   `same_as` semantics;
5. architecture and public contract snapshot checks;
6. I0-I8;
7. full `make check`;
8. all three historical assay manifests provider-free under the repaired protocol, producing new
   receipts without altering old receipts or scores.

No real-provider call is authorized by this plan. A later live repeat requires a fresh explicit
authorization after provider-free proof and receipt review.

## 10. Stop conditions

Stop and return to design if implementation would require:

- mutable in-place Proposition basis;
- a new canonical primitive;
- a second semantic model or LLM evaluator;
- weakening Object ambiguity, access or current-target checks;
- model-authored canonical IDs, Object arrays, Evidence roles or access labels;
- paging without a measured oversize failure;
- changing production journal privacy to persist raw/full source context; or
- collapsing Object correction/merge work into one unbounded transaction without separate proof.

## 11. Completion criteria

The repair is complete only when:

- `completed` no longer exists in the provider protocol;
- one finalization can carry 1..16 lifecycle calls;
- one repair does not reduce semantic action capacity;
- every rejected draft remains atomic and regenerates in full;
- current mutable target authority is explicit and historical targets are read-only;
- `same_as` deterministically preserves immutable-basis provenance semantics;
- source revisions reconcile all current targets in one semantic transaction;
- zero-target recovery shares complete outcome/effect accounting;
- set-level evaluation covers both missing and globally stale meanings;
- typed Answer remains read-only;
- I0-I8 and the full suite pass; and
- documentation separates provider-free repair proof, exploratory live behavior and formal
  qualification.

## 12. Implementation closeout

All four work packages are complete. The repaired public contract uses one discriminated
`SemanticFinalization`, `same_as` provenance policy is bound by Trusted Admission, source revisions
claim one set-level admission attempt, and deterministic current-set obligations cover split
meaning plus globally stale content. The provider-free proof ladder passed focused contracts,
runtime/admission, assimilation/reconciliation, I0-I8 and all three historical assay manifests.

Passing repaired-protocol receipts:

- `artifacts/providers/northstar-25-semantic-v2-preflight-20260810-v4.json`
- `artifacts/providers/northstar-complex-10-semantic-v2-preflight-20260810-v2.json`
- `artifacts/providers/northstar-complex-20-semantic-v2-preflight-20260810.json`

After this plan's provider-free closeout, a separately authorized live canary first exposed an
unsupported `oneOf`/`discriminator` Structured Outputs schema and failed before semantic output.
The transport adapter now preserves the internal discriminated union while exporting nested
`anyOf`, the harness fails fast on transport errors, and the exact provider-free 25-signal proof
passes on the repaired bytes. A fresh `gpt-5.6-sol`/medium canary then completed in 26 calls with no
transport failure, 22/25 strict action/canonical matches and 13/14 frozen final slots. The three
strict misses all selected `replace` for explicit withdrawal state where the frozen oracle expected
`retire`; the Atlas withdrawal/restoration pair follows the current prompt policy and reaches the
intended final state, while hiring withdrawal remains a lifecycle-policy/evaluator ambiguity.

Additional receipts:

- `artifacts/providers/northstar-25-semantic-v2-codex-cli-20260810.json` (failed schema canary)
- `artifacts/providers/northstar-25-semantic-v2-schema-repair-preflight-20260810.json`
- `artifacts/providers/northstar-25-semantic-v2-schema-repair-codex-cli-20260810.json`

A later separately authorized repeat of the frozen complex-10 biography aligned that harness with
the repaired one-response protocol and fail-fast transport policy. Its provider-free lane passed
10/10 exact signals and 8/8 slots in ten calls. The live run also completed in exactly ten calls
with no Search, repair, retry or transport failure. Its frozen score was 1/10 exact
action/canonical signals and 3/8 proposition-local slots because the model formed twelve
fine-grained current Propositions instead of seven. Human set-level inspection found all eight
intended final topics present and stale values/causes absent; that observation is explicitly not a
replacement score. The run proves that the structural repair removed the historical lost-work and
retired-target failure modes, while leaving granularity policy, minimal source impact and migration
of historical harnesses to predeclared current-set obligations unresolved for formal evaluation.

Complex-10 receipts:

- `artifacts/providers/northstar-complex-10-semantic-v2-schema-repair-preflight-20260810.json`
- `artifacts/providers/northstar-complex-10-semantic-v2-schema-repair-codex-cli-20260810.json`

The separately authorized repaired-protocol complex-20 repeat also completed after aligning its
harness to twenty expected calls, a forty-call repair ceiling and fail-fast transport handling. The
provider-free lane passed 20/20 exact signals and 10/10 slots in twenty calls. The live lane used 21
calls because one multi-action draft required a successful full regeneration; it had no Search,
retry or transport failure. Frozen scoring was 8/20 exact action/canonical signals and 7/10
proposition-local slots. Human current-set inspection found all ten final topics present and every
tested stale value/cause absent; that observation is not a replacement score. The remaining live
weaknesses are representation granularity, unnecessary Security-to-schedule expansion,
strict-result-based dependency labels and semantic support for `same_as`, not the repaired
transaction-width or transport boundary.

Complex-20 receipts:

- `artifacts/providers/northstar-complex-20-semantic-v2-schema-repair-preflight-20260810.json`
- `artifacts/providers/northstar-complex-20-semantic-v2-schema-repair-codex-cli-20260810.json`

This remains exploratory behavior evidence, not formal provider qualification or activation.
