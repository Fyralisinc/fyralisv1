# Fyralis v1 direct-State lifecycle-neutral recovery plan

- Status: the atomic-question, canonical-relation and semantic-delta repairs are implemented. The
  prompt-only current-world fixed point improved E100 closure but remained unreliable: active State
  fell from 66 to 44 while stale entries still survived despite being visible. Mandatory explicit
  active-State review is now implemented provider-free: each issued observed entry must receive one
  KEEP, REVISE, SUPPORT or CLOSE disposition before any write. Focused, static and refreshed
  zero-call-preflight gates pass. The complete suite reached only the expected public-contract
  snapshot drift; the regenerated snapshot and its exact three-test gate pass. Clean preflight v20
  then passed, but live E100 `live-20260831T051551Z` remains failed: active State fell from 44 to 31
  while two assimilation routes and one reconciliation scope exhausted semantic repair. The
  demonstrated KEEP admission inconsistency and both failed repair shapes are now fixed and
  provider-free qualified under prompt v38/state-only v37. Another E100, production selection and
  cleanup remain unauthorized.
- Branch: `codex/direct-state-lifecycle-neutral-recovery`.
- Scope: restore the established direct Object-State semantic loop as the E100 execution path,
  remove lifecycle prediction from that model-facing contract, and preserve bitemporal execution.
- Governing principle: the benchmark observes the product architecture; it does not supply belief
  identities, typed values or answers to the runtime.

## Result

Every model-facing State entry is one current answer to one independently changing Object question:

```text
new question -> ADD
same question, changed answer -> REVISE
same question, useful independent corroboration -> SUPPORT
question no longer needs a current answer -> CLOSE
no material effect -> NO_CHANGE
```

The model does not classify a new entry as `continuous` or `episodic`. Trusted storage continues to
write the historical `continuous` default as compatibility metadata, so no migration or historical
receipt rewrite is required.

## Architectural lifecycle

### Added

- State-only prompt v33 and protocol v27 for the lifecycle-neutral direct contract.
- Frozen semantic-compiler benchmark v2 with lifecycle-free fixtures and paired question-separation
  controls.
- Semantic-identity scorer v3 over bounded dimension-plus-answer meaning.
- Frozen semantic-compiler benchmark v3 with atomic-question, revision-preservation and canonical
  relation-locus controls.
- Atomic-State scorer v4 over action topology, revision meaning and forbidden mirrored relations.
- Explicit E100 bitemporal input validation and per-event corpus-clock advancement.
- An injectable Retrieval snapshot clock, including a regression for future simulated time.
- Provider-free E001-write/E003-read coverage through the direct State interface.

### Modified

- The direct provider schema and parser no longer request an ADD lifecycle label.
- State admission language protects materially complete company understanding without requiring an
  artificial immediate-action consequence.
- The E100 runner calls the direct semantic model for assimilation and source reconciliation.
- E100 receipts identify `direct_state_lifecycle_neutral` and record event, arrival and runtime
  recording time separately.

### Superseded in the E100 lane

- Mandatory `ReconciliationSemanticModel` selection.
- Benchmark-issued stable-question/Object-kind catalogs.
- The belief-reconciliation-specific trace and provider-free probe.

### Preserved deliberately

- Direct State persistence, entry identity, provenance, access checks, Search, questions and
  Learning boundaries.
- Existing lifecycle columns, enums, migrations, historical values and immutable receipts.
- The optional reconciliation adapter and its focused benchmarks as non-selected experimental and
  compatibility evidence.
- Exact referenced-active State retrieval, including access-bound basis hydration.
- Every failed and passing E100 artifact and retained diagnostic database.

### Retired now

- No runtime or schema is physically deleted in this recovery.
- The E100 composition dependency on the catalog and adapter is removed.
- The direct model-facing lifecycle field is removed.

### Deferred cleanup gate

Delete the optional adapter or physical lifecycle metadata only after all consumers are inventoried,
historical replay remains intact, the direct lifecycle-neutral path passes a separately authorized
live semantic gate, and production composition explicitly selects the qualified path. Until then,
there is one active E100 architecture and preserved non-active compatibility code, not two
accidentally selected architectures.

## Bitemporal contract

For each event:

- `event_time` is when the represented event happened;
- `arrival_time` is when Fyralis received it;
- `recorded_at` is the runtime processing time and must equal the simulated arrival time in E100.

The event must not occur after arrival, arrivals must be monotonic, and Retrieval snapshots must use
the same injected runtime clock as Evidence, State and workflows. The first provider-free attempt
proved why this is necessary: State was written at simulated September time while Retrieval froze
at the host's August transaction time, making the new State appear to come from the future.

## Validation sequence

1. Focused prompt/schema/parser tests.
2. Direct and referenced State runtime/admission tests.
3. Retrieval clock and application-composition tests.
4. Assimilation/reconciliation and world-model runner tests.
5. Fresh provider-free E100 from an empty database.
6. Ruff, strict mypy and one complete repository suite.
7. A separately authorized live semantic gate; do not infer authority from provider-free proof.

## Provider-free evidence

- Failed diagnostic: `provider-free-20260830T165000Z`; retained database
  `fyralis_world_model_6eabe150cc56`. E001 State existed, but E003 could not see it because Retrieval
  used real transaction time.
- Passing gate: `provider-free-20260830T165251Z`; retained database
  `fyralis_world_model_f55dd2c129dd`. All 100 events, 93 assimilation jobs, seven reconciliation
  scopes, five checkpoints and 15 questions completed with zero physical model calls. The direct
  visibility probe persisted one State entry, and every infrastructure invariant passed.
- The semantic benchmark is expected to fail for this probe because it intentionally writes only
  one diagnostic belief. This receipt proves architecture, persistence and time coherence, not
  model quality.
- The first complete repository suite exposed only the removed lifecycle field in the frozen
  semantic-compiler transport and five expected prompt-byte Learning guards. The compiler assay now
  scores ADD owner/dimension/action without lifecycle. New zero-call preflights v58, v56 and three
  v64 receipts pass without rewriting any predecessor. The affected tests and the second complete
  repository suite pass, as do Ruff, strict mypy and `git diff --check`.

## Next gate

Before another E100, version the incomplete E037 Object binding and prove one general
minimal-consistent-current-world invariant in a small direct-State lifecycle assay. The assay must
improve closure of fulfilled dependencies, resolved blockers, completed activities and superseded
commitments without losing independently current facts. Separately version semantic evaluation for
free stable questions and answers; do not generate relationship, typed-value or Learning answers
from benchmark gold. A new live E100 still requires a reviewed small result and explicit authority.

## Bounded live v2 result

Clean runtime digest `95c0817a701d917e6178316e91d5228084aec0bdaadcd20653a3e33e8fc1f32d`
passed the fourteen-case provider-free gate with zero calls. The authorized live lane then used
exactly 28 `gpt-5.6-sol` medium calls, two repetitions per case, no retries and no provider/schema/
parser failures.

The immutable raw scorer passed 14/28. Review found twelve label/topology false negatives and two
genuine stable-question failures: one fused Legal dependency into execution status, and one labeled
a Quill launch dependency as generic execution status. Equivalent labels such as `approval
dependency`, `migration window commitment` and `measured value` were rejected; valid independent
SUPPORT of PX-4 and authoritative current Harbor release State were also treated as extras. A
digest-bound review records 26/28 semantically consistent responses without changing the raw failed
gate. No rerun or E100 is authorized.

## Provider-free v3 semantic-identity repair

The root prompt no longer says that every condition controlling a Project's progress belongs inside
one execution-status belief. It now applies one domain-neutral identity test: two answers share a
dimension only when they have the same owner, relation or type, identity-defining participants and
scope, and cannot plausibly change or close independently. Relevance, explanation, causation and
constraint alone do not establish identity.

Benchmark v2 preserves the fourteen scenarios without lifecycle labels and adds two paired controls:
one closes a dependency while supporting an unchanged phase, and one revises the phase while
supporting the unchanged dependency. Evaluator-only identity metadata is not rendered into model
requests. Scorer v3 accepts bounded synonymous new-dimension labels only when dimension plus answer
retain required meaning; owner, action, issued authority, Evidence and scope remain strict.

All sixteen contract-perfect cases pass the exact strict schema/parser and scorer with zero calls.
The immutable v2 live receipt replays through scorer v3 as 26/28: the same two genuine fusion errors
fail, while the twelve known label/optional-action false negatives pass. The new pair has no stored
live response and therefore remains unqualified live. Historical benchmark and receipt bytes are
unchanged. Ruff, strict mypy, the public contract snapshot, five refreshed immutable zero-call
Learning preflights and the complete repository suite pass.

## Bounded live v3 result

Clean commit `79e46a5` and runtime digest
`d91d73c796c2c95e575b0694b99497d5a9e101e68530412009f5345dd589ec44` ran the
sixteen cases twice with exactly 32 `gpt-5.6-sol` medium calls and no retries. Provider, strict schema
and parser passed 32/32. The immutable raw semantic gate failed at 29/32.

The stable-question repair itself held: SC01, SC05 and both paired counterfactual cases preserved
independent questions in all eight relevant attempts. The three failures expose the next general
boundary. SC01 twice used a valid `Legal approval status` identity but replaced execution status
without retaining the still-current deployment-review phase. Scorer v3 rejected the label but did
not detect the deeper answer loss. SC04 once mirrored one Customer Success promise under both maker
and recipient.

No automatic rerun is justified. The next provider-free repair must define one canonical semantic
locus for each atomic relation and score retained plus newly established meaning in revision
statements. Replay the stored 32 outputs before seeking any new live authority.

## Provider-free v4 atomic-State repair

Prompt v34/State-only v33 now gives each atomic predicate one semantic locus: the Object whose
action, position, obligation, attitude, condition or property the predicate directly describes.
Other participants remain references unless Evidence asserts a second independently changing
predicate. The prompt also determines an issued entry's exact question from its dimension and
complete current answer together, so a broad label cannot absorb a separate blocker. A revision is
the complete new answer to that exact question and must preserve every predecessor factor that
remains current.

Frozen `semantic_compiler_v3` contains eighteen cases. SC01 leaves an unchanged workflow phase
untouched while adding a separate blocker; SC17 requires a partial revision to retain the remaining
Security blocker with extending support; SC18 confirms that one-locus ownership does not suppress a
separate recipient acceptance predicate. Scorer v4 evaluates revision statement meaning and support
mode, rejects a mirrored relation explicitly, and keeps all evaluator metadata outside requests.

All eighteen contract-perfect cases pass strict schema/parser/scorer preflight with zero provider
calls. The immutable v3 live outputs replay 29/32: both SC01 attempts fail only because they revise
the unchanged phase, and SC04 repetition 1 fails only because it mirrors one promise. SC17 and SC18
have no stored live outputs. Five prompt-byte Learning/shadow preflights pass with zero calls. The
focused gates, public contract snapshot, Ruff, strict mypy and one complete repository suite pass.
No model call, E100, selector, deployment, production or persistence change occurred.

The final clean-source preflight is bound to commit `c62d87762de05ecddc2648578fd9bffa8f658a28`
and runtime digest `955ab598294a1f2da918f339404a1bbdbbdef0e673578c67b4757636b09797de`.
Its receipt SHA-256 is `8636d8e3c84718db360415a35f861d29d83f0b23e1a6bdf511d015f2f31d2207`;
the matching stored-response replay SHA-256 is
`02f3d98c674b615f47a634ea696f8d5f1b3dc00caadbe671cacf2154d77466dd`.

## Bounded live v4 result

The authorized lane ran clean commit `c62d87762de05ecddc2648578fd9bffa8f658a28` and runtime digest
`955ab598294a1f2da918f339404a1bbdbbdef0e673578c67b4757636b09797de` for exactly 36
`gpt-5.6-sol` medium calls, two repetitions per case and no retries. Provider, strict schema and
parser passed 36/36. The immutable raw scorer passed 28/36, so its gate remains failed.

The repair targets passed. SC01 left the unchanged phase untouched twice; SC04 stored the promise
only under its maker twice; SC17 retained the still-current Security blocker twice; and SC18 emitted
the intended promise plus separate acceptance twice. Review identifies seven scorer false negatives:
five bounded, directly asserted Legal-owned predicates were rejected as undeclared extras, and the
SC18 lexical matcher rejected `accepts`/`acceptance`. One attempt genuinely chose `REVISE` instead
of `SUPPORT` for Cedar's unchanged Legal dependency, although its complete current answer remained
correct. The digest-bound review records 35/36 transition-contract passes without changing the raw
receipt. No E100, rerun, selector, deployment or production action occurred.

## Provider-free v5 semantic-delta repair

Prompt v35/State-only v34 now chooses the operation before writing a replacement statement. It asks
whether a correct answer to the exact issued question would actually differ after applying current
Evidence. More explicit wording, clarification and already implied meaning do not justify a
revision; `extend` is available only after changed answer meaning has been established.

Frozen `semantic_compiler_v4` preserves all eighteen product cases. It admits only bounded,
Evidence-grounded Legal-owned approval predicates in SC10, SC15 and SC16, accepts the intended SC18
acceptance inflections, and keeps SC16's unchanged Cedar dependency strict. Clean commit `f03c497`
and runtime digest `cbc6bb8939cb81a28f9df95ef55c07e3adc0f27f1efb52b4daa0af6b2ee6ac0c`
pass all 18 contract-perfect cases with zero calls. The exact 36 live v4 responses replay 35/36 with
only SC16 repetition 1 failing for `REVISE` instead of `SUPPORT`.

Focused and prompt-consumer tests, the public contract, Ruff, strict mypy and five refreshed
zero-call Learning/shadow preflights pass. The complete suite reached 100% with one unrelated
PostgreSQL session-count failure; its exact test passed immediately in isolation. No live model,
E100, schema, persistence, selector, deployment or production change occurred.

## Bounded live v5 result

The separately authorized gate ran clean detached commit `d23641139fdaee8af59fe48e64a066cf03206695`
with runtime digest `cbc6bb8939cb81a28f9df95ef55c07e3adc0f27f1efb52b4daa0af6b2ee6ac0c`.
It completed exactly 36 `gpt-5.6-sol` medium calls, two per frozen case, with no retries. All 36
provider responses passed strict schema and parsing. Scorer v5 passed 34/36, so the raw gate remains
failed.

The target repair passes: SC16 chooses `REVISE` for the changed phase and `SUPPORT` for the unchanged
dependency in both repetitions. Both failures are SC01. Repetition 1 adds the required Cedar blocker
and a Legal-owned pending-approval predicate; review identifies an evaluator inconsistency because
SC16 permits the same bounded Legal predicate. Repetition 2 creates two Cedar entries for one
blocker-plus-explanation answer; this is a genuine smallest-question/compactness miss. Reviewed
transition compliance is therefore 35/36 without changing the immutable raw receipt.

The next slice is provider-free: align the bounded optional-action policy, add one general
smallest-nonredundant-State rule after decomposition, add a paired control proving truly independent
same-owner predicates remain separate, and replay the immutable live output. No live rerun, E100,
schema, persistence, selector, deployment or production change is authorized by this result.

## First accepted E100 attempt and admission repair

The user accepted the reviewed 35/36 v5 result without repairing its minor redundant-State miss and
authorized the next E100 stage. Clean commit `322defb` and runtime digest
`1a65b4c35ef65970f873d8886ee79928ce1680d6f4c7bbe6f9a8bc8c085879ac` passed preflight v13:
100 Evidence events, 93 assimilation jobs, seven reconciliation scopes, five checkpoints and 15
questions completed with zero calls and no infrastructure failure.

The live run `live-20260830T235333Z` then stopped after twelve successful semantic calls. Exact
referenced-State basis hydration added an access-authorized participant Object to the frozen
execution context. The exposure and model request issued its handle correctly, but trusted admission
looked its kind up only in the original pre-hydration request context and raised `KeyError` before
admitting the twelfth response.

The repair changes only that lookup from `request.context.resolved_objects` to
`state.context.resolved_objects`. A focused regression reproduces the additional hydrated Person
and fails before the change. Afterward it and the existing referenced-close cases pass, as do the
focused runtime/E100 tests, Ruff, strict source mypy, five refreshed zero-call Learning/shadow
preflights and the complete repository suite. Preserve the failed run and database. Generate a new
clean E100 preflight after commit; perform at most one fresh live rerun under explicit authority.
No semantic prompt, State contract, persistence, schema, migration, selector or production wiring
changes.

## Live E100 v14 aggregate-basis failure and composition repair

Clean commit `6195375` and runtime digest
`a1d802b1f72e82b7c509a92307fb946067d0ec934a30e6a5c99746da80f7f7ab` passed preflight v14.
The fresh run `live-20260831T001915Z` crossed the former call-13 failure and completed 110/110
provider/schema/parser calls. Before the next call, E095 surfaced nine active beliefs on indirectly
referencing Objects. The referenced-State loader permits sixteen entries, but unconditional exact
historical-basis hydration rejected their aggregate provenance above eight Evidence items.

Direct State already decides referenced closure from the active entry's current answer plus current
trigger Evidence; an existing regression proves this for both stored lifecycle values without a
hydrator. Exact historical-basis hydration belongs to the optional `ReconciliationSemanticModel`
adapter. Composition now injects that dependency only when the adapter is explicitly selected.
Preserve the adapter, its hydration/access regression, all State lineage and both failed live runs.
Add no new limit, prompt, schema, migration, retry, fallback or compatibility mode. Focused tests,
Ruff, strict source mypy, five refreshed zero-call Learning/shadow guards and the complete repository
suite pass. A commit-bound E100 preflight and one fresh live attempt remained at that boundary.

## Live E100 v15 result

Clean commit `289fca6` and runtime digest
`29b9338053ba016ee980f046617699025b76794209dc4ca7603964edb1bc46c1` passed preflight v15.
Live run `live-20260831T010731Z` crossed both prior crash points and completed all 100 Evidence
events, seven reconciliation scopes, five checkpoints, fifteen questions, immutable exports and one
Learning call in 119/119 successful physical calls. DEC-228 is therefore live-confirmed.

The gate remains failed. E038 was the only terminal route because E037 explicitly names Sales but
omits Sales from its frozen bindings: the correct E037-based CLOSE failed target grounding, while
the E038-based repair correctly failed temporal regression. Native State also produced 71 ADD, 34
REVISE and only five CLOSE effects, leaving 66 active entries against 14 gold. Fourteen questions
answered, but several answers concealed still-active dependencies, blockers or commitments. The
Learning call repeated the wrong Nova/Relay counterexample boundary.

Preserve the raw run and detailed `review-report-v1.md`. Before another E100, version the E037
binding, add a small general current-world fixed-point assay and strengthen closure without
company-specific prompt rules. Separately version semantic scoring for free question/answer State;
do not supply benchmark identities to the model. No source prompt, schema, migration, selector,
deployment or production path changes at this closeout.

## Current-world fixed-point result

Commit `655bd57a892e4cb1b32d1e2db846f4c517010860` adds one final check to the existing direct-State
model call: after decomposing the new Evidence, inspect every affected active answer and keep only a
minimal mutually consistent current world. Close fulfilled, ended, withdrawn or superseded answers;
revise changed answers; preserve independently current facts, rules and obligations. No second
model, deterministic text interpreter, schema, migration, State type or compatibility path was
added.

Frozen semantic-compiler v4 remains unchanged. Versioned v5 extends it with six product-generic
cases covering fulfilled dependencies, resolved blockers, completed activities, executed
commitments, independently surviving obligations and instance-versus-rule closure. The clean
provider-free lane passes 24/24 with zero calls. The authorized live v6 lane completed 48/48
provider/schema/parser calls without retries. Every required new action passed twice, for 12/12
fixed-point behavior. The immutable raw score is 44/48: three failures are valid extra current facts
outside the scorer's closed optional set, and one is the known SC01 redundant same-owner split.

`world-model-binding-v2` corrects only E037's omitted Sales binding. Clean preflight v17 completes
100 events, 93 routes, seven reconciliation scopes, five checkpoints and 15 questions with zero
calls and no infrastructure failure. The frozen E100 Evidence, gold, questions, timestamps and
content remain unchanged. No new E100 or Learning live call ran. Preserve all raw receipts and use
`live-review-report-v1.md` as the separate adjudication boundary.

## Current-world E100 result

At the user's direction, evaluator alignment was skipped and one unchanged-evaluator E100 ran from
clean commit `0ee5a62`. Preflight v18 passed with zero calls. Live run
`live-20260831T025906Z` then passed infrastructure, all 93 routes, all seven reconciliation scopes,
all five checkpoints and all 15 questions in 119/119 successful semantic calls plus one completed
Learning call.

The prompt repair materially improves but does not complete reconciliation. CLOSE rises from five
to 22, final active State falls from 66 to 44, exact operation multisets rise from 45/100 to 49/100
and exact owner-plus-operation multisets rise from 36/100 to 40/100. Gold has 14 final active
entries. Stale Orion incident answers, Vega's completed commitment/outlook and several completed
actions remain active. The E095 trace proves the model received the affected entries and still did
not close them. Learning repeats the wrong Nova/Relay boundary. Preserve the raw failed score and
review; no replay, second run, deployment or production selection is authorized by this result.

## Mandatory explicit active-State review

The deepest demonstrated failure was omission, not inability: the model could see an active entry
and still return a valid response without deciding whether that entry remained current. Trusted
code cannot determine the semantic truth of free text, but it can require a complete decision set.
The direct semantic turn therefore issues every active observed entry in direct or
`referenced_close_only` scope as a required review target. Every target must receive exactly one
model disposition:

```text
unchanged and still useful -> KEEP
changed answer             -> REVISE
unchanged plus new support -> SUPPORT
no longer current/useful   -> CLOSE
```

KEEP is a positive model assertion with a reason, not a runtime guess. Trusted finalization rejects
an omitted, duplicated, conflicting or wrong-owner disposition as
`object_state_review_incomplete`, performs bounded semantic repair and admits no partial write.
Review-only KEEP calls produce `COMPLETED_NO_CHANGE`; they do not create a State version, receipt,
outbox record or action-budget charge. Referenced-close-only targets admit only KEEP or CLOSE.

### Lifecycle accounting

- Added: `required_state_review_entry_handles`, the nonmutating `StateEntryKeep` transport and the
  deterministic completeness validator.
- Modified: direct-State prompt v37/state-only v36, protocols v16/v28, strict provider schema and
  parser, trusted admission, provider-free reference models, longitudinal controls and Learning
  downstream controls.
- Superseded: prompt-only review as the sole stale-State safeguard. The optional belief reconciler
  remains available for cold-start turns, but existing-State turns use direct reconciliation because
  the adapter cannot express mandatory KEEP coverage.
- Retired or deleted: no schema, migration, State lineage, historical receipt or benchmark is
  removed. There is no compatibility flag or dual write.
- Preserved: bitemporal State versions, complete provenance, lifecycle-neutral identity, access
  checks, frozen benchmarks, failed live runs, historical prompt receipts, synthesized Learning
  State as read-only context and the zero-call replay contract.
- Deliberately unchanged: canonical typed-value, relationship and Learning projections; they remain
  independent gates and are not inferred from benchmark gold.
- Remaining gate: run one separately authorized live semantic qualification from clean committed
  bytes. Runtime completeness is proven provider-free; whether the model chooses the semantically
  correct disposition under long-world pressure is not yet live-proven.

### Provider-free closeout

Ruff passes across `src`, `scripts` and `tests`; strict mypy passes on all touched source modules;
and the five current-byte immutable preflights pass with zero physical calls: shadow Learning v72
in all three lanes, Learning runtime v64 and Learning E2E v66. The complete repository suite reached
100% with one expected failure in the public API snapshot because the new request and KEEP contracts
were absent from the checked-in schema. The snapshot was regenerated and its exact three-test gate
plus the standalone snapshot checker pass. Source and ordinary test bytes did not change after the
complete run, so the unchanged full suite was not repeated. Historical preflights, including the
intermediate current-byte v71/v63/v65 receipts, remain immutable evidence.

## E100 preflight v19 control repair

The first clean-commit E100 preflight after mandatory review stopped correctly before any live call.
Its probe model created one Orion visibility entry at E001, then continued returning `NO_CHANGE` on
turns where that active entry was explicitly required for review. Trusted completeness rejected 19
of 93 assimilation jobs and two of seven reconciliation scopes. The retained failed run
`provider-free-20260831T051206Z` therefore proves the gate and atomic no-write behavior; it does not
indicate a provider or canonical-State failure.

The smallest repair changes only `_ProviderFreeProbeModel`: when required handles are present, it
returns one consolidated review-only `update_object_state` call per owner with KEEP for each issued
entry. The control still performs exactly one diagnostic ADD, no provider call and no extra State
write. A focused regression proves two required entries are both kept in one owner call. Preflight
v20 must pass from the new clean commit before the authorized live E100 may start. Preserve v19,
its database, dump, export and failure receipts; do not weaken the runtime invariant.

## Mandatory-review live E100 result

Clean commit `fee8dff66690df2b6230fc84f75bc9538bf3d8db` and runtime digest
`36c395ef11ccbbba80aea83ec8d6c02dcdadbf2e7ac0a357958d897bfd763e14` passed v20 with
93/93 assimilation jobs, 7/7 reconciliation scopes, five checkpoints, 15 questions and zero model
calls. The authorized live run `live-20260831T051551Z` then completed all 100 Evidence events,
15/15 answers, 119 semantic calls, one Learning call, deterministic projection, database dump and
portable export. All 120 physical calls succeeded within the frozen 180-call cap.

Qualification still fails. E062 and E082 assimilation plus E064 source reconciliation exhausted
two semantic-repair attempts each, leaving 91/93 assimilation jobs and 6/7 reconciliation scopes
complete. E062 tried to close an Omar-owned assessment without current Person authorization and then
returned no required repairs. E082 repeated SUPPORT for a `referenced_close_only` entry where only
KEEP/CLOSE is legal. E064 exposed one runtime inconsistency: a KEEP-only review explicitly required
by the runtime was rejected by mutation-only trigger grounding; its repair then omitted all required
reviews.

The semantic pressure is materially effective. ADD remains 66, CLOSE rises from 22 to 35, and final
active State falls from 44 to 31. The old Vega delivery commitment and Sales outlook no longer
survive; the executed USD 4.2 million renewal does. Orion's obsolete error-budget breach still lives
beside healthy error-rate and service-health entries, and gold expects 14 active entries. Learning
repeats the Nova/Relay boundary error. Preserve the failed receipt and detailed
`review-report-v1.md`; do not rerun automatically.

The smallest next implementation is provider-free: admit an explicitly issued KEEP-only review
without applying Evidence grounding that exists to authorize mutation. Preserve active-handle,
owner, scope and version checks. Separately qualify repair behavior for replacing unauthorized
mutation with KEEP and replacing indirect SUPPORT with KEEP. Another E100 requires new authority.

## Mandatory-review repair closeout

The direct-State admission gate now distinguishes review from mutation at the point where trigger
grounding is enforced. A call containing ADD, REVISE, CLOSE or SUPPORT still requires the target to
be bound to current trigger Evidence. A KEEP-only call does not, because it creates no State
mutation or support edge. It still must reference an issued active entry in the correct owner and
permitted scope, and trusted mandatory-review coverage still rejects omission, duplication,
conflict or wrong ownership.

Repair guidance is versioned as prompt v38/state-only v37. An unauthorized Person-bearing mutation
may no longer be repaired by dropping the required review: it must preserve the issued disposition,
using KEEP when the mutation cannot be authorized and the current answer remains. A
`referenced_close_only` SUPPORT, REVISE or ADD must become CLOSE only when the answer ended;
otherwise it must become KEEP.

Provider-free proof covers the exact three live failure shapes: direct KEEP on a target absent from
trigger binding, an Omar-owned unauthorized CLOSE repaired to KEEP, and indirect SUPPORT repaired
to KEEP. All complete with zero writes where appropriate, while the existing unbound-mutation and
referenced-mutation rejections remain intact. The complete affected admission, runtime, prompt and
public-contract tests plus Ruff, touched core-source strict mypy and snapshot verification pass.
The complete repository run failed only five intentionally current-byte preflight guards; new
immutable shadow v73 in all three lanes, Learning runtime v65 and Learning E2E v67 receipts pass
with zero calls, and those exact five guards then pass. One pre-existing Learning E2E decorator
annotation remains outside this semantic repair. No provider call, replay, E100, schema, migration,
feature flag, evaluator change or historical-artifact rewrite is part of this repair.

Lifecycle accounting: modify trusted admission and versioned repair guidance; add focused
provider-free regressions and refresh the generated public contract snapshot. Supersede the old
rule that applied direct trigger grounding indiscriminately to every State call. Retire or delete
nothing. Preserve all mutation authority, bitemporal State, prior receipts, frozen benchmarks,
optional adapter behavior and the E100 failure as evidence. Remaining work is a separately
authorized clean E100 quality gate, followed by the independent Orion-staleness and Learning
boundary questions if they persist.

## Predecessor-authorized closure repair

The smallest post-E100 repair changes only closure identity authority. An issued active entry's
provenance may authorize the Persons named in the reason for closing that exact entry; current
Evidence still must establish the ending and overlap the target or a predecessor-grounded Object.
Admission and persistence enforce the same rule. ADD, REVISE, SUPPORT and indirect write scope are
unchanged. Focused provider-free tests, Ruff and touched-source mypy pass. A clean zero-call E100
preflight and one live E100 remain the next gates; the later scale run uses batches of 20.

## Relational affected-existing repair closeout

The closure failure was one symptom of a broader authorization mismatch. The active direct-State
path now distinguishes two questions:

1. May this Evidence create a new belief on this Object? Only direct target grounding permits ADD.
2. May this Evidence reconsider this exact existing belief? The issued entry and its immutable
   provenance identify the belief; current trigger Evidence must overlap that established
   relationship and prove the changed answer.

`affected_existing` is the bounded model-visible form of the second question. It permits exactly
KEEP, REVISE, SUPPORT and CLOSE. It cannot create a new entry. Required-review validation, trusted
admission and PostgreSQL persistence use shared policy functions, so no downstream gate silently
reinstates direct-owner-only authorization. The compact provider payload now carries non-direct
scope. Exact close-plus-recreate of an active normalized dimension is rejected; a continuing stable
question changes through REVISE and keeps one bitemporal lineage.

### Lifecycle accounting

- Added: `ObjectLocalStateWriteScope`, the shared operation matrix and basis-authority predicate,
  `affected_existing`, provider projection and focused relational regressions.
- Modified: referenced active-entry selection, mandatory review, admission for REVISE/CLOSE/SUPPORT,
  persistence validation, direct-State prompt/version bytes, public contract snapshot and immutable
  provider-free preflight versions.
- Superseded: direct owner binding as a universal rule for existing-entry mutation; prompt wording
  that described a write scope the provider payload omitted; new emission of close-only scope.
- Retired or deleted: nothing. Historical requests and the optional reconciler still read
  `referenced_close_only` until TODO-20260831-059's explicit cleanup gate.
- Preserved: direct-only ADD, current-trigger grounding, Person admission, access closure, atomic
  finalization, bitemporal State versions, migrations, frozen benchmarks, failed runs and all prior
  receipts. Physical lifecycle compatibility metadata remains non-model-facing.
- Deliberately deferred: deterministic free-text truth judgment, typed-value/relationship/Learning
  projections, evaluator alignment, deployment and production activation.

### Proof boundary and next gate

Focused direct-State behavior, the optional-adapter compatibility suite, Ruff and strict source
mypy pass. The complete repository run produced 1098 ordinary passes and six expected stale
generated-contract/preflight guards; after versioned immutable refresh, those exact six pass.
World-model provider-free preflight v23 completes all 100 events with zero physical calls. It uses
pre-resolved benchmark Object bindings and therefore proves neither live semantic quality nor the
user-required full ingestion/retrieval E2E path. TODO-20260831-058 owns that next width-20 gate; no
10,000-signal run should begin before its 100-signal receipt is reviewed.

## 2026-08-31 — Relational existing-State authority is unified provider-free

The active direct-State architecture now lets a signal reconsider an exact belief stored on a
different Object when the signal overlaps that belief's established grounded relationship. The
model sees `affected_existing`; it must review every issued entry, may KEEP, REVISE, SUPPORT or
CLOSE it, and cannot ADD through that scope. Trusted admission and persistence use the same rule.
The stable-question lineage remains bitemporal and exact close/re-add is rejected.

The implementation passes focused, compatibility and static gates. One complete suite run reached
1098/1104 because six checked-in generated byte guards correctly detected the new contracts. Fresh
zero-call receipts and the public snapshot make all six pass separately. E100 provider-free v23
completed the entire pre-bound 100-event route with zero provider calls. No live model run occurred,
and no full natural-ingestion E2E claim is made.

## Full-system natural-ingestion E100 amendment

### Executable core

Use the existing CompanyYear corpus and runtime. Select 100 unique routine native deliveries plus
one causally valid revision whose predecessor is in that set. Runtime Object binding begins only
from normalized author metadata and catalog names or aliases found in Evidence text. Corpus
`entity_ids`, oracle rows and checkpoints cannot direct binding, semantic writes or answers.

Assimilate the 100 routine records through exactly five durable batches of 20, reconstruct the
executor after 40, and route the revision through source reconciliation. Then exercise authorized
and unauthorized Retrieval, one Search-dependent cited source question, one State question, one
actual Learning selection and terminal replay, portable export and PostgreSQL dump.

### Lifecycle accounting

- Added: catalog-wide mention discovery, a 100-signal provider-free runner, focused binding/slice/
  receipt tests and immutable run artifacts.
- Modified: CompanyYear native-author resolution, binding receipt validation and journal detail.
- Superseded: treating evaluation `signal.entity_ids` as runtime binding instructions.
- Retired or deleted: nothing.
- Preserved: source/native bytes, public catalogs, Object Registry ambiguity, direct State,
  bitemporal Evidence and State, access checks, Retrieval, Learning, migrations and prior receipts.
- Deferred: live semantic quality, deployment, production activation and any 10,000-signal rerun.

### Gates

1. Focused binding and harness tests, Ruff and strict mypy pass.
2. Run one complete repository suite because CompanyYear ingestion is a shared contract boundary;
   refresh only versioned zero-call receipts whose byte guards correctly detect the change.
3. Commit implementation and documentation, then generate one clean committed-byte provider-free
   receipt. Verify its digest and exact scope with a focused guard.
4. Review the receipt before requesting a separately authorized live-model lane. Provider-free
   success cannot authorize or imply live quality.

Provider-free gates 1–3 are complete at clean commit `fea7ac0`: preflight v2 has runtime digest
`215cc71c`, receipt digest `03281c0a`, five completed 20-member batches and zero physical calls.
Gate 4 remains open; no live or 10,000-signal execution follows automatically.

Gate 4 was subsequently executed once on clean commit `d89b965` with a frozen 40-call total cap. It
completed in eight successful semantic calls but failed qualification: the exact answer used
Retrieval bootstrap without Search expansion, and the selected routine stream produced no eligible
three-Object Learning cohort. Preserve the raw failure. The replacement fixture must contain natural
connected trajectories and a question that exceeds bootstrap; the control must not manufacture
relations from co-occurrence. No rerun or 10,000-signal gate follows automatically.

## Full-system natural-ingestion E100 v2 fixture repair

The v1 live failure is preserved. V2 changes only assay coverage: 97 routine native deliveries are
combined with three existing unrestricted long documents that explicitly state three independent
Project dependencies on one Vendor and the Vendor's corresponding ownership. They are placed at
ordinals 20, 40 and 100 so the unchanged width-20 bootstrap envelope remains executable. An exact
source-report question activates trusted raw-Evidence Search and must cite its expected Evidence.

The provider-free control projects those exact reciprocal assertions and no relationship from mere
co-occurrence. Focused/static checks and a complete development provider-free run pass, including
one six-transition connected cohort, one Learning request and replay. No prompt, schema, migration,
runtime selector, persistence contract or Learning eligibility changed. Preserve every old and new
attempt. Next gates are one clean committed-byte preflight and the separately authorized single live
rerun; no 10,000-signal execution follows automatically.

The clean live v2 run on `d4686ad` subsequently completed all 100 signals, five batches, restart,
revision, natural binding, access checks, Search, two correct cited answers and preservation in 11
successful calls. It passed 12/13 invariants. Learning inspected 40 transitions but made no call:
live State contained two correct Project-owned dependency rows grounded to the shared Vendor, no
third Project row and no reciprocal Vendor-owned rows. The selector's reciprocal-cohort requirement
conflicts with State's canonical-locus/no-mirroring contract. Preserve the failed receipt and
`review-report-v1.md`; prove a representation-aligned selector or explicit relation projection
provider-free before another live run.

## Direct-State epistemic-authority amendment

The full-system review exposed a separate direct-State defect: visible Evidence carried exact
native signal types, but the direct provider projection dropped them and State writes expressed no
machine-checkable claim strength. The prompt could warn against promotion while trusted admission
could only verify that Evidence existed and was bound to an Object.

The smallest executable repair keeps the lifecycle-neutral State architecture and adds one semantic
boundary:

- every model-facing ADD and REVISE declares `governing_fact`, `attributed_report` or
  `qualified_synthesis`;
- the trusted turn request projects each visible governed signal type's exact definition and
  strongest permitted single-record claim;
- trusted admission rejects a governing fact when any cited governed signal is report-only and
  rejects synthesis that does not span at least two source instances;
- attributed reports and qualified syntheses receive durable visible prefixes before the existing
  State writer, so their reduced certainty survives without a State-table migration;
- source-owned native observations retain a catalogued `governing_fact` ceiling only within the
  exact scope stated by their signal definition.

Lifecycle accounting:

- Added: epistemic-form and signal-ceiling enums, governed signal metadata in the turn request,
  structural admission checks and focused positive/negative tests.
- Modified: signal catalog v2, direct provider projection/schema/parser, State prompt and protocol
  versions, provider-free CompanyYear control, preserved optional reconciliation compiler and the
  public contract snapshot.
- Superseded: prompt-only enforcement of source authority.
- Retired or deleted: nothing.
- Preserved: State tables and immutable versions, lifecycle-neutral question identity, bitemporal
  Evidence/State, provenance, Retrieval, Search, Learning, migrations and all historical receipts.
- Compatibility: pre-contract programmatic fixtures may omit the internal field temporarily; the
  strict provider wire always requires it. Remove that default after every active nonhistorical
  producer declares the form and current-byte preflights are versioned from clean bytes.
- Deferred: a new live semantic-quality run, production activation, historical receipt rewriting
  and the unrelated Learning E2E selector/fixture mismatch found by the complete suite.

### EXTEND full-support and constrained-repair follow-up

Implementation status: passed provider-free and in one fresh bounded live 200-signal gate on exact
commit `da1131719fce5a29498e75135f2c01312d734af8`.

The partial v10 pilot `live-20260901T201740Z` completed 100 signals before an operator stop and is
preserved as `stopped_not_qualified`. At signal 100, five correct unresolved EXTEND revisions were
rejected because direct-State epistemic admission checked only each revision's new Evidence basis.
That delta contained one source even though the complete fused belief retained one or more
independent predecessor sources. The unconstrained repair then changed all five revisions to
REPLACE and discarded predecessor meaning.

The smallest repair keeps the existing State lineage and support contract:

1. ADD and REPLACE epistemic admission continue to inspect current operation basis only.
2. EXTEND epistemic admission inspects the deduplicated union of predecessor full-support Evidence
   and current operation basis.
3. A genuine insufficient-source repair may change only the invalid synthesis statement and its
   epistemic form. Trusted runtime freezes target, operation count/order, entry or dimension
   identity, lifecycle, support mode, Evidence handles and every unaffected operation.
4. State-only prompt v41 explicitly forbids converting EXTEND to REPLACE or dropping predecessor
   support or meaning. Protocol v30 remains unchanged.

Lifecycle accounting: modify admission, bounded repair validation, prompt guidance and focused
regressions. Supersede delta-only epistemic validation and generic semantic authority for this exact
repair diagnostic. Add no State field, migration, provider tool, persistence path, source trust
score, durable index or new model call. Preserve State version history, Evidence provenance,
historical migrations, prompt/protocol receipts, the retained database and every partial/failed run.

Acceptance passed. The zero-call preflight and live artifact
`/Users/rachinkalakheti/Documents/ChatGPT/fyralis-state41-pilot-200-artifacts/da113171/runs/live-20260901T205325Z`
use runtime digest `fc8b3e8af6f2eabf4c512927761d83b902885cac100fd87b6ccea5f39ae27a27`.
Checkpoint 100 admitted the predecessor-plus-delta EXTEND cohort first-pass. One later genuine
same-source synthesis invoked localized repair and completed while retaining EXTEND topology. The
run completed ten width-20 batches, restart at 100, revision reconciliation and zero-call replay in
14/14 semantic calls; its maximum State prompt was 71,109 characters. Twenty-nine of 32 active
overall-status heads enumerate every known value. Project 28ABA7 omits `queued`, Project 87EB68
omits initial `needs follow-up`, and Project F216BC omits initial `queued`; the unresolved heads and
complete Evidence/history remain durable. This is bounded semantic incompleteness, not duplicate,
stale or failed State. TODO-20260901-070 owns further measured escalation if it becomes systematic.
No 1,000-signal, interruption-recovery, deployment or production claim follows.

### Wrong-dimension revision guard

Implementation status: State-only prompt v42/protocol v30 passes focused provider-free admission,
prompt and repair checks. No new preflight or live/provider qualification has run on v42.

The stopped 1,000-signal lane preserved two semantically invalid revisions within its first 60
durable signals. Evidence saying only that Project E6D1BF was `complete` and Project 207249
`needs follow-up` revised existing `release_readiness_status` entries. The Evidence was grounded to
the Project and the model produced epistemically cautious unresolved synthesis, but it did not
address whether approval, deployment or release readiness had changed. The current free-text entry
handle was sufficient mutation authority, and trusted admission had no question-address check.

The narrow v42 repair keeps the lifecycle-neutral lineage and adds one trusted guard. After removing
generic status words from the predecessor dimension, revision basis Evidence must contain at least
one remaining dimension anchor. An invalid single revision is repaired by retaining the issued
entry exactly and optionally adding at most one distinct current question from the same Evidence.
Trusted runtime freezes target, operation slots, unaffected siblings, support and Evidence handles;
the recombined turn still receives full validation before an atomic write. Broad dimensions made
only of generic terms remain revisable rather than becoming impossible to update.

Lifecycle accounting: modify admission, localized repair guidance/validation, State-only prompt
version and focused regressions. Supersede the assumption that grounded Evidence necessarily
addresses every State question on its Object. Add no schema, migration, State field, provider tool,
model call, ontology, durable registry or compatibility path. Preserve bitemporal State versions,
stable dimension lineages, provenance, Retrieval/Search, Scientific Learning v10, protocol v30,
historical migrations and every passed, failed or operator-stopped receipt.

The token overlap rule is intentionally conservative and can false-reject a valid synonym or
paraphrase with no shared lexical anchor. It is not the final stable-question identity model.
Structured question/relation/participant identity is deferred under TODO-20260901-071 and should be
introduced only when evidence demonstrates that this bounded guard is insufficient.

### V42 live KEEP-order follow-up

The fresh v42 provider-free 1,000-signal gate passed. Its live counterpart exercised the new
dimension repair at batch 120: the model kept both invalidly revised readiness entries, added the
independent product-readout questions on the exact Evidence and preserved every frozen sibling. It
prepended each required KEEP before an existing frozen KEEP. Runtime rejected the response because
its validator required that new KEEP to appear last, although the prompt and semantic contract do
not assign meaning to that list position. The batch failed atomically with no State write.

The smallest fix changes only trusted runtime comparison. A required KEEP may occur anywhere if
removing it restores the exact frozen KEEP sequence; every other operation and authority check is
unchanged. State-only prompt v42, protocol v30, schemas, migrations and provider projection are
preserved. Focused provider-free proof covers the prepended form. The stopped run and receipt remain
immutable, and a fresh provider-free gate plus separately authorized live rerun are still required.

### V43 ADD question-address guard

The direct rerun used the user's explicit `--skip-provider-free-preflight` override on clean commit
`727efaf9eac9931dca724cc998ba9c3fab0f9e6c`. Its first attempt proved the checkpoint-20 Scientific
batch-schema repair, then timed out at checkpoint 40 under the 240-second call limit. A fresh
480-second attempt crossed that boundary, completed 25 exact width-20 batches and restarted cleanly
at 500 with zero replay calls. Semantic review then found State pollution created by ADDs in batches
24-25, covering signals 461-500. The operator stopped the run while batch 501-520 had durable
Evidence and membership but no terminal outcome.

The preserved run is not qualification evidence. Its State cursor remains 501, semantic attempt 2
for batch 501-520 is inflight, and exact resume would fail that attempt closed without removing the
already completed pollution. The retained dump and self-digesting receipt are under
`/Users/rachinkalakheti/Documents/ChatGPT/fyralis-state42-scale-1000-artifacts/727efaf9/runs/live-20260901T232310Z`;
receipt digest `2fba1cfc8fd2b7898b3eaee983349514da018a3b7f68730700b25941e466c8e3`.

The smallest repair extends the existing v42 lexical question-address rule to ADD. Every new
dimension must have at least one meaningful non-generic anchor in its basis Evidence; catch-all
generic dimensions remain Evidence.
For this diagnostic, localized repair may remove or replace only the offending ADD, and any
replacement must use the same basis with an anchored dimension. The recombined turn still receives
complete frozen validation before one atomic write.

Lifecycle accounting: modify State-only prompt/admission and this one localized repair envelope;
supersede the assumption that direct ADD grounding proves its model-authored question is addressed.
Add no typed identity, schema, migration, provider tool, call, durable index or authority. Preserve
protocol v30, v42 REVISE behavior, bitemporal history, Scientific Learning v10/prompt v12, all
historical receipts and the stopped dump. Focused admission, repair and prompt checks pass; the
remaining gate is a fresh run from signal
one. Structured identity remains deferred under TODO-20260901-071.

### V44 ADD-origin authority replacement

The v43 lexical ADD guard above is historical and superseded by
`docs/plans/fyralis-v1-state-origin-authority-plan.md` (implementation record in section 20).
Catalog v3 governs exact native signal projections; every ADD declares `native_fact` or
`explicit_act`, and each basis Evidence must permit it. State-only advances to v44/v31 and the
shared general Semantic contract to v41/v18. Missing permissions deny. V42 REVISE validation,
existing State persistence/history and all historical artifacts remain unchanged.

Origin repair may remove an invalid ADD or correct only origin, preserving content, basis and
authorized siblings. Mixed origin/other errors terminate before writing. Focused schema, admission,
producer and width-20 PostgreSQL atomic-repair checks pass; the full suite and all live gates remain
unrun under the user's no-heavy-tests constraint. No migration, question registry, extra normal-path
call or compatibility lane was added. Broad explicit-act recognition remains model judgment.
Originless historical responses require their pinned runtime rather than a synthesized origin.
The preserved stopped-run path/digest above are unchanged. TODO-20260901-072 owns subsequent gated
qualification; no stopped database should be resumed.
