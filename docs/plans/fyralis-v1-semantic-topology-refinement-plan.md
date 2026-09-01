# Fyralis v1 semantic-topology refinement plan

- Status: implementation code complete; execution verification intentionally paused
- Position: bounded post-repair refinement before further live semantic evaluation
- Authority: user approval of the 2026-08-10 reviewer verdict and recommendations
- Architectural boundary: preserve the repaired one-finalization transaction, Trusted Admission,
  immutable Evidence/Proposition provenance and canonical Memory writer
- Concurrency boundary: do not edit Retrieval, migrations, composition, shared gate scripts or the
  Retrieval-algebra plan while the separate Retrieval session is active
- Verification boundary: add deterministic fixtures and tests, but do not execute tests or gates
  until the user confirms the Retrieval implementation has finished

## 1. Objective

Refine the model's semantic topology without redesigning the Semantic Loop. One complete semantic
transaction must produce a **minimal local semantic cover**: complete enough that no directly
asserted durable meaning is lost, minimal enough that no fact is redundantly stored, coherent enough
that qualifications and explanations survive, and local enough that one source signal does not
rewrite dependent state it did not directly change.

The implementation must not add:

- a canonical primitive or relationship graph;
- another model or semantic-review pass;
- model-authored storage metadata;
- semantic heuristics inside Trusted Admission that pretend to prove entailment; or
- a Retrieval dependency in evaluation-owned policy.

## 2. Accepted semantic policy

### 2.1 Minimal local semantic cover

The finalizer optimizes four properties together:

1. **Coverage** — represent every independently durable meaning directly asserted by the trigger.
2. **Minimality** — every Proposition contributes meaning not already fully housed elsewhere.
3. **Coherence** — keep qualifications, modality, comparisons and causal roles attached when
   separation weakens interpretation or normally changes lifecycle together.
4. **Locality** — mutate only meanings for which the trigger directly supplies a new preferred
   answer; do not materialize downstream logical closure as a canonical write.

At one perspective, scope and time, each durable fact should have one primary current home.

### 2.2 Granularity

Split only when meanings can change independently, remain useful and understandable independently,
and neither substantially contains the other. Keep together scenario portfolios, number-defining
qualifications and causal clauses whose separation loses comparative or explanatory meaning.

### 2.3 Lifecycle

- Replace a positive operational state with a directly asserted durable negative state.
- Retire an epistemically withdrawn claim, forecast or commitment when no successor answer exists.
- Replace a current negative operational state when it is restored.
- Remember new truth only when the earlier assertion was genuinely retired and no current successor
  exists.

### 2.4 Sameness

Use `same_as` only when the trigger explicitly expresses or unambiguously restates the target's
complete useful meaning. Omission, compatibility, common source lineage and non-contradiction are
not sameness. Patch omission requires no action; a full-snapshot connector must include a repeated
field in Evidence if it is intended to support explicit persistence.

### 2.5 Current prose

Reference closure remains mandatory. Prefer referentially closed declarative forms that avoid
pronouns, unnecessary repeated names, obsolete values and transition-heavy narration.

## 3. Work packages

### ST1 — freeze policy and prompt

Status: implemented, not yet executed.

Owned files:

- `src/fyralis/semantic_loop/prompts.py`
- `src/fyralis/semantic_loop/types.py`
- new evaluation-owned lifecycle policy and sealed fixture files

Deliverables:

- prompt version 3 with coverage/minimality/coherence/locality objective;
- operational-negative versus epistemic-retirement matrix;
- explicit `same_as` eligibility and omission rules; and
- safe canonical-writing examples.

### ST2 — authoritative set-aware evaluation

Status: implemented, not yet executed.

Owned files:

- `src/fyralis/evaluation/obligations.py`
- new `src/fyralis/evaluation/topology.py`
- new `src/fyralis/evaluation/signal_policy.py`
- the three assay harnesses, excluding Retrieval implementation

Deliverables:

- required meanings evaluated across the complete current set;
- alternative literal forms without an evaluator model;
- global forbidden-current checks;
- non-blocking topic density, duplicate fact-home, reconstruction-size and readability metrics;
- predeclared dependent-target and unsupported-`same_as` findings; and
- legacy exact action/slot scores retained as separate receipt fields.

### ST3 — dependency reporting

Status: implemented, not yet executed.

Owned file:

- `scripts/run_complex_20_assay.py`

Deliverables:

- oracle-predecessor match, current-target availability, execution mode and missing-target
  dependence reported separately;
- no `cascade` claim based only on exact action-bag mismatch.

### ST4 — sealed fixtures and unexecuted regression specifications

Status: implemented, tests intentionally not run.

Owned files:

- new semantic-topology fixture JSON;
- new evaluation and prompt test modules.

Cases:

- good independent split;
- subsuming overlap;
- qualifier that must stay attached;
- coherent scenario portfolio;
- minimal causal decomposition;
- redundant standalone duration;
- gate change with unchanged schedule;
- explicit/partial/omitted semantic sameness;
- lifecycle archetypes; and
- safe but awkward reference repair.

## 4. Assay migration rules

Each harness will retain its frozen outputs and add independent families:

1. `structural` — existing exact action/canonical legality and deltas;
2. `semantic_obligations` — complete-current-set required and forbidden meaning;
3. `topology` — non-blocking density, duplicate-home and readability findings;
4. `locality_provenance` — direct-target rewrite and `same_as` policy findings; and
5. `dependency` — actual target availability and execution path.

Historical receipts and scores are immutable. New evaluator fields apply only to future receipts.

## 5. Verification ladder after Retrieval completion

Do not execute this ladder while the concurrent Retrieval work is active.

1. inspect concurrent diffs and resolve only overlapping public-contract/version changes;
2. formatting and static lint/type checks for changed semantic/evaluation files;
3. focused prompt, lifecycle, obligation, topology and signal-policy tests;
4. focused Semantic Loop and three assay-module tests;
5. provider-free 25-, complex-10- and complex-20 runs producing new receipts;
6. I0-I8 and full `make check`;
7. update shared journey/decision/learning/TODO records after concurrent ownership clears; and
8. no live-model run without fresh user authorization.

## 6. Completion boundary

The paused ladder ran successfully after Retrieval ownership cleared. The refinement remains a
provider-free semantic-policy/evaluation result; it does not select a provider or authorize
production operation. Phase 8 and I9 were subsequently completed through their own bounded plan.

## 7. Verified implementation closeout

Implemented on 2026-08-10:

- semantic finalization prompt v3 and its execution-config default;
- versioned lifecycle, obligation, topology and locality/provenance policies;
- twenty sealed reviewer-derived topology/lifecycle/sameness fixtures;
- alternative-fragment semantic obligations and global stale-meaning checks;
- non-blocking topic density, obligations-per-Proposition, fact-home overlap,
  reconstruction-size and readability findings;
- structural, semantic, topology and locality/provenance receipt families in all three assays;
- per-revision action counts and per-correction canonical target-touch counts;
- complex-20 reporting that separates exact predecessor mismatch, predeclared mutable target
  availability, execution path, actual missing state and causally attributable cascade; and
- unexecuted regression specifications for the prompt, lifecycle matrix, obligations, topology,
  locality, fixtures and dependency target reporting.

Verified on 2026-08-10 after the Retrieval session completed:

- the active prompt/config/snapshot use `semantic-finalization-v3`,
  `cited-finalization-v2` and `deterministic-algebra-v1`;
- focused formatting, lint, strict typing and semantic-policy tests pass;
- the 25-, complex-10- and complex-20 provider-free assays match every frozen action, canonical
  effect, slot and semantic obligation with no locality/provenance failure;
- each assay retains one non-blocking topology warning: duplicate Atlas date homes, three privacy
  homes and three Security homes respectively;
- the first 25-signal receipt preserves an evaluator false positive caused by an overbroad phrase
  prohibition; the corrected rule distinguishes the attributed report from the official claim and
  has a regression test; and
- architecture/contracts, I0-I9 and the complete repository suite pass. No live-provider command
  was run as part of this verification.
