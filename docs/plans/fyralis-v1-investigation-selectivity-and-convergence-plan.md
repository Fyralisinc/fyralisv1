# Fyralis v1 Investigation Selectivity and Convergence Plan

Status: implemented through the bounded v11 evidence gate; convergence was not added, and the plan
remains incomplete on provider reliability and live durable-holding/answerability quality.

Date: 2026-08-13

Supersedes: the sequencing in the reviewer proposal that begins with multi-seed convergence. It does
not supersede the implemented Investigation Frontier plan or DEC-20260813-067. It is the next-stage
plan for repairing the selectivity failure observed in the preserved v9 run.

## 1. Executive decision

The reviewer has identified two real but distinct capabilities:

1. **Selective case handling:** routine Evidence that is relevant to an unresolved question should
   remain noncanonical case material until it supports a narrow durable conclusion.
2. **Cross-signal discovery:** several new Evidence records should be able to reveal a shared
   historical structure before Fyralis already knows the right question to ask.

Both belong in the long-term design, but they must not be implemented in the reviewer's proposed
order.

The latest v9 run proved a selectivity failure, not a convergence-recall failure:

- one investigation activated 29 times;
- activated contexts were associated with 57 Memory actions;
- 27 multi-Evidence Propositions came from those contexts;
- routine Proposition retention reached 60.42% in the final quality window;
- one batch produced 15 actions;
- the quality circuit breaker correctly stopped the run at 700 durable signals.

Adding broader multi-seed convergence first would increase model-visible relationships and likely
increase action pressure before Fyralis can reliably keep case material out of canonical Memory.

Therefore the implementation order is:

```text
freeze evaluation truth
        ↓
record → case → holding prompt policy
        ↓
material Investigation contract
        ↓
precise passive activation
        ↓
incremental working state and no-progress control
        ↓
controlled provider-free and capped-model replays
        ↓
only if a measured discovery miss remains:
multi-seed convergence
        ↓
provider reliability repair
        ↓
fresh digest-separated live canary
```

This is the simplest sequencing that responds to the evidenced failure without discarding the
reviewer's useful convergence design.

## 2. Target behavior

```mermaid
flowchart TD
    E["New Evidence batch"] --> M{"Does current Memory explain it?"}
    M -->|"Yes"| N["No canonical change"]
    M -->|"Durable changed understanding"| U["Remember / Replace / Retire / Support"]
    M -->|"Material unresolved residual"| I["Open or advance Investigation"]

    I --> C["Noncanonical case state"]
    C --> A["Precise future activation"]
    A --> S["Existing high-recall Search"]
    S --> D{"Enough Evidence for a durable holding?"}
    D -->|"No"| K["Update working state and next needed"]
    D -->|"Yes"| U
    K --> C

    E -. "only after selectivity proof" .-> G["Bounded multi-seed convergence"]
    G --> B["Candidate bridge, never fact"]
    B --> M
```

The authority boundary remains:

- **Evidence is the complete record.**
- **Investigation is a temporary noncanonical case.**
- **Proposition is a durable holding future reasoning should inherit.**
- A bridge is model context only. It is not Evidence, an Investigation, a Proposition, support, a
  citation, or lifecycle authority.

The implementation will continue to use the code term `Investigation`. The reviewer term `Issue`
is useful product language, but renaming the implemented type, table, metrics and receipts would
create migration and compatibility work without changing behavior.

## 3. Non-negotiable boundaries

The following remain unchanged throughout this plan:

- canonical Evidence, Object, Proposition and Memory schemas;
- the four canonical Memory operations and their trusted admission rules;
- action-local Person identity authorization;
- access-first Retrieval and canonical rehydration;
- current Search as the high-recall research mechanism;
- current Semantic journal, frozen snapshot and replay discipline;
- questions remain absent from factual answers and Proposition basis;
- the 60,000-character prompt preflight and existing quality circuit breaker;
- v7, v8 and v9 bundles, databases, receipts and runtime/configuration digests;
- the rule that changed runtime bytes require a fresh digest-separated execution.

This plan does **not** add:

- a new canonical primitive;
- a hypothesis graph;
- a background investigation worker;
- a second retrieval engine;
- a separate slow-pattern pass;
- automatic Proposition creation from case state;
- model-generated Object-ID arrays or retrieval programs;
- fuzzy Investigation merging in the first correction;
- a hard deterministic ban on all single-source Propositions;
- a full CompanyYear rerun before bounded replays pass.

## 4. Phase 0 — Freeze the evaluation truth before changing behavior

### Goal

Create stable assays that distinguish discovery, activation precision and Memory selectivity. This
prevents a lower Proposition count from being mistaken for better company understanding.

### Add

1. A provider-hidden evaluation manifest for three controlled regions:

   - **Discovery fixture:** purpose-built distributed arcs in which no individual Evidence record
     states the latent relationship.
   - **Vendor region:** the v9 question region, with labels for genuinely advancing versus merely
     adjacent activations.
   - **Ordinals 561–700:** labels for record, case material and durable holding.

2. A replay report schema with four independent metric families:

   - curiosity/discovery;
   - Investigation quality;
   - Memory quality;
   - answerability/cost.

3. An immutable baseline receipt derived from the preserved v9 bytes and current evaluator.

### Modify

- Extend evaluation-only code under `src/fyralis/evaluation/` and focused tests.
- Extend CompanyYear analysis only where existing receipts already contain the required facts.
- Keep hidden labels outside provider-visible prompt payloads.

### Retire or delete

- Retire “more multi-Evidence Propositions” as a success metric by itself.
- Retire raw Proposition count as a proxy for understanding.
- Delete no runtime code in this phase.

### Acceptance gate

The same frozen input must produce byte-identical labels and scores under reversed fixture order.
The assay must separately report:

- activation precision;
- no-progress activation rate;
- routine source-local copy rate;
- useful durable holdings;
- checkpoint answerability;
- prompt characters, calls and latency;
- bridge recall/precision only in the purpose-built convergence fixture.

If ordinals 1–120 contain no intentionally generated distributed arc, they must not be used as a
convergence-failure claim.

## 5. Phase 1 — Make record → case → holding explicit in the prompt

### Goal

Repair the evidenced over-materialization behavior with no migration and no new trusted authority.

### Change

Bump the Semantic prompt version and replace the current general Investigation guidance with these
operational rules:

1. A source report is already preserved as Evidence.
2. Evidence related to an open Investigation is case material; activation does not lower the Memory
   admission threshold.
3. Source disagreement is not automatically a durable Proposition.
4. Keep unresolved reports in Investigation state until they support a narrow reusable conclusion.
5. Create or update Memory only for a durable holding: a current state, decision, commitment,
   requirement, ownership, material risk, reusable dependency/explanation, major event, or compact
   synthesis future reasoning should inherit.
6. If a report independently has durable company significance, one authoritative source may still
   be enough. The policy is semantic selectivity, not a mechanical source-count rule.
7. A plural batch does not require one action per signal, and an activated Investigation does not
   require a Memory action.

### Exact runtime files

- `src/fyralis/semantic_loop/prompts.py`
- `src/fyralis/providers/codex_cli.py` only if compact transport wording/schema changes
- prompt and provider tests
- `architecture/public_api_snapshot.json` only if the public contract changes

### Superseded behavior

- Supersede the interpretation that every independently maintainable source perspective should be
  materialized merely because it is visible in an Investigation context.
- Supersede wording that allows “another operational perspective” to serve as sufficient durable
  value without explaining why future reasoning needs it.

### Cleanup

- Do not keep a runtime prompt-version switch for old behavior. The previous prompt survives only
  in immutable v9 receipts and Git history.
- Replace old prompt assertions instead of duplicating them under a second test class.
- Do not add the optional single-source admission challenge yet. Add it only if the controlled
  replay still produces source-local copies after the prompt correction.

### Acceptance gate

Provider-free fixtures must show:

- routine status Evidence can end with no canonical action;
- the same Evidence can update noncanonical case state;
- a narrow multi-Evidence holding can be remembered and the Investigation resolved atomically;
- an independently material single-source event remains admissible;
- answerability does not regress on established durable facts.

## 6. Phase 2 — Introduce Investigation contract v2

### Goal

Make Investigation creation material and resolvable enough to support precise activation.

### API change

Change:

```python
investigate(question, seed_evidence_handles)
```

to:

```python
investigate(
    question,
    materiality,
    resolution_need,
    seed_evidence_handles,
)
```

Meanings:

- `question`: the disconfirmable uncertainty;
- `materiality`: why resolving it could change durable company understanding;
- `resolution_need`: what supporting, countervailing or authoritative Evidence would resolve it.

All three are natural language. The model does not send canonical Object IDs.

### Trusted admission

Trusted code will validate only structural authority:

- all fields are nonempty and bounded;
- at least one seed is current trigger Evidence;
- every seed is issued, visible and access-valid;
- exact normalized question/access duplicates are rejected or deduplicated as today;
- question, materiality and resolution need ground completely against issued Objects;
- Person mentions remain authorized only by the cited seed Evidence;
- grounded focus Objects are derived by trusted code from `resolution_need`, not accepted from the
  model;
- at least one focus Object is required for passive activation v2.

Trusted code does not decide whether the question is intelligent. That remains an evaluation and
model-quality concern.

### Schema change

Add a new migration, for example:

`migrations/semantic_runs/005_investigation_selectivity.sql`

Do not edit `004_investigations.sql`; it is part of the bytes used by preserved v9 evidence.

Add to `semantic_runs.investigations`:

```text
frontier_contract_version
materiality
resolution_need
focus_object_ids
working_state
next_needed
state_evidence_ids
progress_count
no_progress_count
last_progress_evidence_sequence
```

The text-array fields are operational references, not canonical facts. The store must verify every
referenced Object/Evidence against the tenant and frozen access scope before writing or issuing it.
No new canonical table is needed.

### Compatibility policy

- Preserved v9 is never migrated or resumed.
- Migration 005 tags pre-existing rows as contract v1 and creates new rows as v2.
- The v2 runtime does not silently infer materiality or resolution need for v1 rows.
- Before enabling v2 against an existing mutable deployment, preflight must require zero open v1
  investigations. They must be explicitly closed under their original bytes or the database kept
  read-only.
- There is no indefinite v1 activation fallback in the new runtime.

### Superseded behavior

- Question text alone no longer defines passive activation.
- Seed Evidence Objects are no longer treated as an undifferentiated future focus set.
- A merely interesting but materially irrelevant question no longer satisfies the provider
  contract.

### Cleanup gate

After all activated deployments report zero v1 open rows and the v2 replay matrix passes:

- remove v1 activation code rather than keeping a feature flag;
- retain v1 fields only in historical artifact readers;
- add a later cleanup migration that can make v2-required fields non-null if database evidence
  shows no v1 rows must remain mutable;
- do not drop v1 rows or alter preserved exports.

## 7. Phase 3 — Replace broad passive activation with precise activation

### Goal

Prevent an open question from becoming a semantic gravity well while preserving high-recall Search
after a genuine activation.

### Current behavior to retire

The v1 store activates when either:

- any resolved Object overlaps between trigger and seed Evidence; or
- any non-stop-word from the question overlaps trigger text.

That makes generic Objects and terms such as project, blocking, dependency, owner and status capable
of waking a question repeatedly.

For v2 rows, delete that policy and use these deterministic routes:

1. **Exact focus coverage** — a new Evidence item contains all focus Objects when there is one focus
   Object, or at least two focus Objects when there are several.
2. **Focus plus resolution signal** — a new Evidence item contains a focus Object and matches a
   specific non-generic term compiled from `resolution_need` by the existing deterministic query
   compiler/lexical normalization.
3. **Direct lineage** — a revision, source-native item or thread is directly connected to seed or
   previously decisive Evidence using existing provenance fields.

Generic lexical overlap without a focus Object is not an activation route.

### Search remains separate

- Passive activation is high precision: “this new Evidence may advance this case.”
- Existing model-directed Search remains high recall: “now investigate broadly at the frozen
  snapshot.”

Do not reuse Search results as passive-activation authority and do not make Investigation state a
new Search domain.

### Runtime contract change

Replace the v1 booleans:

```text
matched_by_object
matched_by_lexical
```

with a typed activation-route list:

```text
exact_focus
focus_resolution
direct_lineage
```

The provider sees route labels and only newly matched Evidence handles. Historical v9 analysis may
continue to normalize old booleans inside the artifact reader; the active runtime should not carry
both contracts.

### Exact files

- `src/fyralis/semantic_loop/investigations.py`
- `src/fyralis/semantic_loop/types.py`
- `src/fyralis/semantic_loop/admission.py`
- `src/fyralis/semantic_loop/runtime.py`
- `src/fyralis/semantic_loop/payload.py`
- `src/fyralis/providers/codex_cli.py`
- migration manifest and public API snapshot
- Investigation, provider, workflow and bundle-analysis tests

### Cleanup

- Remove the active-runtime query against the v1 question `search_document` for v2 rows.
- Do not immediately drop the old generated column because historical rows and readers still exist.
- Isolate old receipt decoding in `companyyear_bundle.py`; do not spread compatibility checks through
  runtime code.
- Delete any temporary activation comparison flag immediately after the A/B receipt is frozen.

### Acceptance gate

On the vendor replay:

- all previously labelled advancing events activate;
- generic adjacent project/status events do not;
- activation precision materially exceeds v9;
- Search can still retrieve broad counterevidence after activation;
- access, snapshot and replay invariants remain exact under reversed trigger order.

No numeric production threshold is hard-coded until the frozen assay establishes a justified one.

## 8. Phase 4 — Add incremental working state and no-progress control

### Goal

Let the Investigation accumulate semantic potential without copying unresolved reports into Memory
or reconsidering the same case from scratch on every activation.

### Decision contract

For `keep_open`, require:

```python
keep_open(
    investigation,
    reason,
    working_state,
    next_needed,
    evidence_handles,
)
```

Rules:

- `working_state` is a compact provisional summary, explicitly labelled noncanonical;
- `next_needed` names what could advance or disconfirm the case;
- cited Evidence must be issued and visible;
- state does not become Proposition support, answer authority or lifecycle authority;
- resolved/rejected decisions retain a reason and Evidence references but do not require new working
  state.

### Deterministic progress rule

Do not trust a model-supplied `progress=true` flag.

Count material progress only when:

- the state/next-needed digest changes; and
- the decision cites at least one newly matched Evidence item not already in the stored state basis;

or the Investigation is resolved/rejected.

Otherwise increment `no_progress_count`.

### Expiry and suspension behavior

Retire the current rule that every `keep_open` extends expiry by the full inactivity window.

- A progress-making keep-open may extend expiry and resets `no_progress_count`.
- A no-progress keep-open advances the evaluated watermark but does not extend expiry.
- After five consecutive no-progress activations, broad focus-resolution activation is suppressed.
- Direct lineage and exact full-focus matches may still wake the Investigation.
- Keep status `open`; do not add a separate suspended state or background scheduler in v2.

The threshold starts as an evaluation configuration, not an unrestricted product knob. It becomes a
stable default only after the controlled replay supports it.

### Prompt rendering

For each activated Investigation show only:

- question;
- materiality;
- compact working state;
- next needed;
- activation route;
- newly matched Evidence.

The current runtime already shows only newly matched trigger Evidence rather than all 260 historical
matches. Working state is therefore for semantic continuity and progress control, not a fix for a
nonexistent full-history rehydration problem.

### Atomicity and replay

- Working state is written in the same idempotent frontier effect transaction as the decision.
- The complete state, next-needed text, Evidence references, progress counters and disposition are
  included in the effect digest.
- Changed replay fails closed.
- Canonical Memory still commits before frontier effects under the existing crash-safe ordering.
- A holding and Investigation resolution remain one Semantic finalization and one replayable
  workflow outcome.

### Cleanup

- Replace v1 `keep_open` rather than retain two provider operations.
- Historical v9 receipts remain readable through the analysis adapter, which supplies empty legacy
  state fields.
- Remove temporary no-progress threshold overrides after the replay selects one policy.
- Do not add typed supporting/counterevidence roles yet; keep a verified Evidence reference list and
  natural-language state until evaluation demonstrates a need for more structure.

## 9. Phase 5 — Controlled proof before convergence

### Provider-free proof ladder

1. Contract validation and trusted admission.
2. PostgreSQL migration, access, activation and replay tests.
3. Workflow tests for no-op, keep-open, progress, no-progress, resolution and crash boundaries.
4. Historical receipt reader tests for v9 compatibility.
5. Complete repository Ruff, strict mypy, architecture, contract snapshot and test gates.
6. Current-byte I0–I10 provider-free gates.

### Targeted model replay

Run only explicitly authorized, capped interactions over frozen slices:

- record/case/holding without convergence;
- precise activation without convergence;
- full Investigation v2 without convergence.

Do not call this a live CompanyYear qualification. It is a targeted behavioral assay.

### Proceed-to-convergence gate

Add convergence only if both are true:

1. selectivity improves without answerability regression; and
2. the purpose-built discovery fixture still shows a concrete question-discovery miss because no
   existing bootstrap/Search context brings the distributed arc together.

If the ordinary Retriever already exposes the needed relationship, do not build convergence.

## 10. Phase 6 — Add bounded multi-seed convergence only if justified

### Goal

Discover candidate shared historical structures before the model already knows the question.

### Minimal design

Add one runtime-only module:

`src/fyralis/retrieval/convergence.py`

with a small API:

```python
discover_bridges(
    triggers,
    snapshot,
    principal,
    *,
    per_seed_k,
    max_bridges,
) -> tuple[Bridge, ...]
```

The implementation must call the existing `Retriever.search` contract using:

- the same frozen snapshot;
- trusted seed Object/source anchors;
- current access scope;
- a very small per-seed result/character budget;
- existing `why_retrieved` route receipts.

It must not query retrieval tables through a second private engine.

### Bridge contract

`Bridge` is provider context only:

```text
trigger Evidence handles
shared anchor handle
historical Evidence/Proposition handles
retrieval routes
distinct provenance roots
```

No Bridge table or canonical write is added.

### Independence and ranking

Count convergence by independent provenance, not merely route count.

Deterministic ranking order:

1. distinct trigger Evidence count;
2. distinct source/native-root count;
3. anchor specificity within the accessible frozen snapshot;
4. route-family diversity;
5. aggregate retrieval rank;
6. stable handle tie-break.

Exclude:

- candidates from the current batch itself;
- repeated revisions of one source-native item from independence count;
- generic high-frequency Objects unless paired with a specific anchor;
- hidden or post-snapshot records;
- vector-only hits when the optional embedding generation is unavailable.

Start with deterministic Object, lexical, source and provenance paths. The optional embedding lane is
not a prerequisite and must not be activated as part of this change.

### Bounds

Initial evaluation bounds:

- at most 20 seeds;
- at most 4 candidates per seed, not 8 by default;
- at most 3 rendered bridges;
- an independent character budget for bridge context;
- zero additional model calls.

The evaluation must record physical query/program count as well as output count. “20 × 4 candidates”
does not prove bounded database work if each seed compiles many programs.

### Provider wording

Every bridge is labelled:

> Candidate relationship only. Not an established fact and not citation authority.

The model may ignore it, Search, open an Investigation or act on independently sufficient Evidence.
It may never cite the Bridge itself.

### What this changes

- Add a `cross_signal_bridges` field to the trusted turn context and compact provider projection.
- Add bridge-size telemetry and retrieval receipts to evaluation ledgers.
- Update prompt/protocol versions and public contracts.

### What this does not replace

- ordinary bootstrap Retrieval;
- model-directed Search;
- Investigation activation;
- canonical Memory admission;
- Evidence/Proposition hydration.

### Deletion gate

Convergence ships only if the controlled fixture improves useful Investigation discovery without
regressing routine retention, activation precision, answerability or prompt budget.

If it fails that gate:

- delete `convergence.py`;
- remove `cross_signal_bridges` from active contracts and provider payloads;
- remove its configuration fields and runtime wiring;
- retain only the immutable ablation receipt and learning record explaining the rejection.

Do not keep a disabled feature flag or dormant second retrieval path “for later.”

## 11. Phase 7 — Evaluate related Investigations and single-source challenge separately

These reviewer suggestions are conditional, not part of the first implementation:

### Similar/related Investigations

Keep TODO-20260813-026 deferred unless the new replay produces repeated semantically equivalent open
questions. Exact normalized deduplication remains. Do not add fuzzy/embedding similarity merely to
render “related issues.”

### Single-source admission challenge

Add one repairable challenge only if prompt v10 still produces routine source-qualified copies. The
challenge must be based on trusted evaluator/runtime metadata that actually exists. The synthetic
CompanyYear `routine` label is not a general production Evidence attribute and must not leak into
canonical admission.

If implemented, the challenge must:

- never prohibit independently material single-source facts;
- return one typed diagnostic before writes;
- allow one constrained repair;
- record challenge/accept/reject counts;
- have a removal gate if it creates false rejections without improving replay quality.

## 12. Phase 8 — Provider reliability remains a separate workstream

Classify the 16 preserved v9 `CodexCliProtocolError` calls without changing semantic policy:

```text
missing/empty output
invalid JSON or schema
subprocess/transport failure
truncation
tool/protocol incompatibility
other
```

Only after classification:

- schema-only failure may receive one constrained protocol retry;
- transport-only failure may receive one transport retry;
- deterministic preflight failures receive no provider retry;
- no retry may cross an already committed semantic effect;
- retry counters and final classifications must be durable.

Do not combine provider retry tuning with the selectivity A/B test. Otherwise a behavior change and a
reliability change would be impossible to attribute.

## 13. Phase 9 — Fresh live canary

Only after all earlier gates pass:

- create a fresh runtime/configuration digest;
- use a fresh database and run directory;
- use the same real model/reasoning settings unless a separate provider decision changes them;
- cap one clean run at exactly 1,000 signals, with a mandatory 500-signal quality checkpoint that
  stops the same run early if the quality windows fail;
- retain the existing quality stop and prompt circuit breaker;
- never resume v7, v8 or v9 across changed bytes.

The canary succeeds only if it demonstrates all of the following:

- materially lower routine source-local Proposition retention;
- fewer no-progress Investigation activations;
- no loss of checkpoint answerability;
- durable holdings remain Evidence-grounded and useful;
- no authority, identity, access, replay or workflow regression;
- bounded prompt, query, call and latency cost;
- if convergence is present, useful new question discovery attributable to a bridge.

Processing the numerical cap is not success if the quality circuit breaker fires first.

## 14. File ownership map

The likely implementation surface is:

| Area | Files | Purpose |
|---|---|---|
| Frontier contracts | `src/fyralis/semantic_loop/types.py`, `tools.py` | material Investigation and working-state contracts |
| Trusted authority | `src/fyralis/semantic_loop/admission.py` | seed visibility, grounding, Person authorization, focus derivation |
| Frontier persistence | `src/fyralis/semantic_loop/investigations.py` | v2 storage, precise activation, progress and replay |
| Runtime | `src/fyralis/semantic_loop/runtime.py`, `payload.py` | activated context, effect binding, atomic outcome |
| Prompt/provider | `src/fyralis/semantic_loop/prompts.py`, `src/fyralis/providers/codex_cli.py` | record/case/holding policy and compact wire projection |
| Migration | new `005` migration and `migrations/manifest.json` | additive frontier-v2 fields; preserve `004` |
| Optional convergence | new `src/fyralis/retrieval/convergence.py` plus narrow composition wiring | existing-Retriever bridge aggregation only after gate |
| Evaluation | `src/fyralis/evaluation/`, `src/fyralis/app/companyyear_bundle.py` | frozen labels, behavior/cost metrics, historical receipt compatibility |
| Contracts | `architecture/public_api_snapshot.json` | intentional API changes only |
| Focused tests | `tests/semantic_loop/`, `tests/workflows/`, `tests/evaluation/`, optionally `tests/retrieval/` | component, PostgreSQL, replay and assay proof |
| Records | learning records and both relevant plans | accepted decisions, evidence, deferrals and closeout |

Implementation should be sequenced by file ownership so contract/migration work lands before runtime
and provider updates. Do not let multiple parallel tasks edit the same Semantic Loop contract files.

## 15. Test matrix

At minimum, focused tests must prove:

### Creation and authority

- materiality/resolution need required and bounded;
- current trigger Evidence seed required;
- invisible seed rejected;
- ambiguous/unresolved Object rejected;
- Person mention authorized only by its cited Evidence;
- exact duplicate question/access deduplicated;
- question remains noncanonical and absent from answers.

### Precise activation

- one generic shared Project Object alone does not activate;
- full exact focus activates;
- focus plus specific resolution term activates;
- direct revision/source lineage activates;
- hidden or post-cutoff Evidence does not activate;
- ordering is deterministic above the result cap;
- v1 open rows cannot silently execute under v2 policy.

### Working state

- keep-open persists state, next-needed and visible Evidence references;
- changed replay rejects;
- no-progress does not extend expiry;
- progress resets the count and may extend expiry;
- five no-progress decisions suppress broad activation;
- exact/lineage evidence can still reactivate;
- only newly matched Evidence is rendered;
- state cannot support Memory or answers.

### Record/case/holding

- three routine conflicting reports remain case material;
- authoritative corroboration creates one narrow holding;
- holding and resolution are one replay-safe finalization;
- material one-source legal/regulatory event remains admissible;
- activated context may legitimately end with no Memory action.

### Convergence, if implemented

- same historical anchor from independent seeds creates one bridge;
- same source-native lineage does not count as independent;
- generic high-frequency anchor loses to specific anchor;
- current batch cannot bridge to itself;
- ACL/snapshot exclusion is exact;
- optional vector absence is recorded, not silently replaced;
- reverse seed/result order yields the same bridge order and digest;
- query/program budget and context budget are both enforced;
- bridge cannot be cited or used as Memory authority.

### Whole-system gates

- workflow status consumes every new terminal outcome;
- crash after Memory before frontier effect replays without duplicate writes;
- prompt preflight terminalizes initial/Search/repair turns;
- portable state and database dump include new fields;
- old v9 analysis still works without mutating v9 artifacts;
- Ruff, strict mypy, architecture, public contracts, full tests and I0–I10 pass.

## 16. Cleanup and retirement ledger

This ledger must be updated during implementation rather than recreated at closeout.

| Item | Action | When | Removal/retention condition |
|---|---|---|---|
| Prompt v9 active wording | supersede | Phase 1 | keep only in Git/v9 receipts; no runtime switch |
| Broad question lexical activation | retire for v2 | Phase 3 | remove from active runtime after v2 tests; historical reader only |
| Any-seed-Object activation | retire for v2 | Phase 3 | replace with exact focus/focus-resolution/lineage routes |
| `matched_by_object` / `matched_by_lexical` runtime fields | retire | Phase 3 | translate only in historical artifact reader |
| Unconditional keep-open expiry extension | retire | Phase 4 | replace with progress-sensitive extension |
| Stateless keep-open provider contract | retire | Phase 4 | legacy receipt decoding only |
| Migration `004_investigations.sql` | preserve immutable | always | never rewrite; add `005` |
| v7/v8/v9 bundles and databases | preserve immutable | always | never resume or rewrite across changed bytes |
| v1 open Investigation behavior | no fallback in v2 | Phase 2 | explicit preflight requires zero before activation |
| Old generated `search_document` column | retain temporarily | Phase 3 | drop only in later migration after no mutable v1 rows |
| Replay comparison toggles | delete | after frozen A/B receipt | no production feature flag |
| Multi-seed convergence code | conditional add | Phase 6 | delete entirely if discovery/selectivity gate fails |
| Similar-Investigation retrieval | defer | TODO-026 | implement only from measured duplicate/miss evidence |
| Single-source challenge | defer conditionally | Phase 7 | add only if prompt replay still fails; give its own removal gate |
| Background worker/hypothesis graph | reject for this plan | always | reopen only from measured trigger-local insufficiency |

Every implementation closeout must report, in this vocabulary:

```text
added
modified
superseded
retired
deleted
preserved
deferred
```

If a category is empty, state that explicitly.

## 17. Decision and TODO records expected during implementation

Create or update records only when the corresponding decision is actually accepted:

- a decision for Investigation contract v2 and precise activation;
- a decision for progress-sensitive expiry/no-progress suspension;
- a separate decision for convergence only if the proof gate authorizes it;
- update TODO-20260813-026 only if similar-Issue work changes status;
- add a TODO for any compatibility cleanup that cannot be completed in the same change, including its
  owner, exact removal trigger and affected files;
- update the current-position and dated journey entry with narrow proof boundaries;
- add a reusable learning only for a newly evidenced guardrail, not to repeat this plan.

## 18. Stop conditions

Stop and preserve evidence rather than expanding the design if:

- prompt-only record/case/holding does not improve the frozen replay;
- v2 activation loses labelled decisive events;
- working state begins acting as factual authority;
- query amplification violates the bounded scale gate;
- convergence increases routine retention or prompt pressure without new useful questions;
- answerability falls while Proposition count improves;
- any access, identity, journal, replay or workflow invariant fails;
- provider failures cannot be distinguished from semantic outcomes.

The next response should then be the smallest diagnosed correction, not another subsystem.

## 19. Definition of done

This plan is complete only when:

1. record/case/holding behavior is explicit and passes the controlled replay;
2. passive activation is precise and deterministic;
3. working state advances incrementally without canonical authority;
4. no-progress questions stop consuming normal batches indefinitely;
5. answerability and durable holding quality do not regress;
6. convergence is either proven valuable and retained or proven unnecessary/harmful and deleted;
7. provider failures are separately classified and repaired only where justified;
8. a fresh bounded live canary passes quality gates;
9. the cleanup ledger is closed with no unexplained dual paths, flags or deprecated contracts;
10. preserved run evidence and historical migrations remain unchanged.

The governing design principle is:

> Retrieval may surface possible relationships. Investigations hold materially unresolved cases.
> Evidence remains the complete record. Propositions contain only durable conclusions worth
> inheriting. New machinery survives only when controlled evidence shows that it improves that
> separation.

## 20. Implementation closeout — 2026-08-14

The accepted sequence was implemented through the first fresh 1,000-signal canary. The result is a
useful stop, not a full success claim.

### Added

- Investigation contract v2: materiality, resolution need, trusted focus Objects, compact working
  state, next-needed state, Evidence basis and progress/no-progress counters.
- Precise activation routes: exact focus, focus plus specific resolution language and direct
  lineage.
- Provider-hidden selectivity scoring and immutable v9/v11 receipts.
- Durable provider failure categories and provider-prompt component telemetry.
- Migration `005_investigation_selectivity.sql`; migration 004 remains immutable.

### Modified

- Prompt v10 now states record → case → holding explicitly and does not make activated case
  material canonically valuable by default.
- Keep-open expiry is progress-sensitive; five no-progress decisions suppress broad
  focus-resolution activation while exact focus and lineage remain available.
- CompanyYear configuration v4 keeps the 40,000-character bootstrap ceiling but bounds each Search
  delta to four results/2,000 characters so a valid follow-up stays under the unchanged 60,000
  rendered-prompt limit.
- The selectivity assay claim boundary now names its source execution instead of being hard-coded to
  v9.

### Superseded and retired

- Prompt v9 active wording, broad question-only lexical activation, any-seed-Object activation,
  stateless keep-open and unconditional expiry extension are superseded in active v2 execution.
- Old activation booleans are retained only by historical artifact compatibility; they are not an
  active v2 contract.

### Deleted

- No canonical data or historical evidence was deleted.
- No temporary convergence path or feature flag exists because convergence failed its add gate:
  the ordinary plural bootstrap already exposes the purpose-built shared dependency in
  `test_plural_bootstrap_exposes_the_purpose_built_shared_dependency_without_convergence`.

### Preserved

- v7, v8, v9, v10 and v11 bundles, databases and receipts remain separate evidence.
- Migration 004, the v9 reviewer analysis and the v9 run/state hashes were verified unchanged after
  v11 closeout.
- Evidence, Object, Proposition, Memory, Retrieval and lifecycle authority contracts remain
  canonical and unchanged by Investigation state.

### Deferred with explicit cleanup gates

- Drop the old generated Investigation `search_document` and legacy v1 compatibility only after
  every mutable deployment proves zero open v1 rows and historical readers remain green.
- Do not add fuzzy/related-Investigation retrieval without measured duplicate-question evidence.
- Do not add a constrained provider retry until validation location/type is durably captured; the
  existing whole-batch retry repeated the same schema-invalid class and exhausted 12 batches.

### Evidence and stop result

- The full current-byte provider-free gate passes: Ruff, strict mypy over 107 source files,
  architecture, public contracts, I0–I10 and 517 tests.
- v10 stopped safely at `next_ordinal=521` when a Search follow-up rendered 61,143 characters; the
  smallest configuration-only Search bound produced fresh digest-separated v11.
- v11 reached exactly `next_ordinal=1001` with 1,000 native records, 985 Evidence rows, zero
  ambiguous/unresolved bindings, seven Propositions, one open Investigation and no quality stop.
  All 957 routine signals produced zero routine Proposition basis.
- The improvement over v9 is real but incomplete: record/case action rate in the frozen 561–700
  assay fell from 61.5942% to 0%, while both labelled durable holdings were missed and all five
  checkpoint scores failed. The live model made 97 calls; 31 were classified
  `protocol_schema_invalid`, leaving 12 failed batches and one retryable batch. One missed labelled
  story holding occurred in a Search-follow-up batch whose finalization was schema-invalid.
- The final v11 database, custom dump and 35,478-row/63-table portable export match exactly; no
  Semantic run or process remains active. This proves selectivity containment and artifact
  integrity, not I11 semantic qualification.

The next work must diagnose the exact schema-validation failures and recover durable-holding and
answerability recall without reopening the v9 materialization cliff. The stop conditions prohibit
adding convergence or running another live canary before that smaller correction is provider-free.
