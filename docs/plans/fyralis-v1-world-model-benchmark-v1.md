# Fyralis v1 gold world-model benchmark plan

## Objective

Freeze a small, human-comprehensible company history before more scale work. At every meaningful
Evidence update, specify which Object and State dimension changes, the correct fused current belief,
the lifecycle operation, its exact basis and what must remain only in Evidence or history.

The executable asset is `benchmarks/world_model_v1/`. Its semantic contract is independent of the
current prompt, provider, persistence schema and free-text State representation.

## Scope and lifecycle accounting

Added:

- one 32-Object synthetic Northstar world;
- 100 ordered Evidence events in 20 batches;
- gold State, operation and relationship lifecycle streams;
- five full checkpoints and 15 answerability questions;
- one separate five-trajectory Learning mini-world;
- a versioned loader, integrity validator, structural scorer, CLI and focused tests;
- a SHA-256 freeze manifest.

Modified: evaluation source, focused tests, current-position/journey records and the material design
decision/lesson created by this work.

Unchanged: production Semantic runtime, prompts, provider protocol, State/Memory persistence,
Retrieval, schemas, migrations, configuration, composition, access policy and deployment.

Superseded, retired and deleted: none. Historical receipts and prior evaluation assets remain
immutable. No feature flag, compatibility path, dual read/write or provider call is introduced.

## Gates

1. Corpus shape: 25-35 Objects, exactly 100 Evidence events, 20 batches of five and checkpoints at
   E020/E040/E060/E080/E100.
2. Referential integrity: every source/Object/dimension/Evidence reference resolves; event time
   never exceeds arrival time.
3. Lifecycle integrity: ADD targets absent State, REVISE/CLOSE target active State, supersession is
   exact and CLOSE retains no hot meaning.
4. Reconstruction: applying gold State and relationship transitions produces byte-equivalent
   checkpoint structures.
5. Negative admission: every Evidence event has an explicit disposition, including routine,
   rumored, stale, late, restricted and descriptive cases.
6. Access: company-wide predictions cannot cite restricted Evidence; restricted relationships are
   scoped explicitly.
7. Scorer calibration: the gold submission passes every metric; a wrong semantic value and a
   restricted-basis leak fail only their relevant structural boundaries plus any directly affected
   basis metric.
8. Freeze: all benchmark-contract files match `manifest.json` SHA-256 digests.

## Use after closeout

For a prompt or architecture change: produce gold-blind predictions, run this structural benchmark,
inspect semantic divergences, then consider a separately frozen small live assay. Only after that
should a 100-200-signal adversarial canary or larger scale run be authorized. Passing this benchmark
does not itself qualify live-model quality, scale, deployment or production operation.

## 2026-08-28 reliability extension

`benchmarks/world_model_reliability_v1/` composes the immutable semantic oracle with a separately
versioned runtime matrix. It adds nine bounded cases for baseline runtime integrity, two batch
partitions, restricted-input public noninterference, both exposed assimilation crash windows, a
transient provider failure, the real PostgreSQL Learning loop and identical-input repeatability.
Its manifest also retains an explicit 17-surface coverage ledger and names—but does not implement
or run—500/3,000/10,000/50,000-signal tiers.

The runtime adapter drives the real Evidence, Object, Retrieval, workflow, State, Answer and
Learning composition. It maps opaque runtime identifiers back to benchmark identifiers only in the
evaluation receipt; it does not inject gold operations or expected answers into the system under
test. The Learning case seeds the frozen public mini-world as observed Evidence-grounded State,
runs the connected Learning loop, requires one synthesized write and verifies call-free replay.

Lifecycle accounting for this extension:

- added the versioned reliability manifest, runtime/evaluator modules, two runners and focused
  tests;
- modified evaluation wiring, the world-model preflight destination, the accepted 40,000
  CompanyYear bootstrap default, the deterministic provider-free control's textual tie-break and
  public `semantic_loop` exports for existing Learning-trajectory/Object-State effect contracts;
- superseded no semantic oracle, schema, migration, production selector or live-provider gate;
- retired and deleted nothing; all frozen assets, failed receipts and historical migrations remain;
- deliberately left large tiers and live-model qualification inactive.

The first current-byte matrix exposed a prerequisite failure: fresh ingestion generated different
opaque canonical IDs, while equal-score Retrieval fusion used canonical ID as its final tie-break.
That failed matrix remains preserved at `runs/20260829T004608Z/`.

`integer-rrf-v4` now orders tied canonical candidates by stable domain semantics before retaining
canonical ID as the last fallback. Three consecutive fresh-database `WM-R009` qualification runs
passed, then `WM-R003` and `WM-R004` passed without changing their evaluator. The complete durable
matrix at `runs/20260829T011300Z/` is 9/9 green, records zero external provider calls and leaves all
named large reliability tiers disabled. This is provider-free canonical Retrieval/runtime proof;
it does not qualify an optional vector backend, live-model quality, deployment or production.

## 2026-08-29 current-runtime E100 attempt

After the user waived a proposed zero-call semantic-scorer replay, clean commit `de07846` passed a
fresh provider-free 100-event infrastructure preflight and started the frozen live runner. All 106
attempted `gpt-5.6-sol` medium calls succeeded, but the lane stopped at E089 before Learning,
projection and final scoring.

The E089 response correctly closed the completed VL-4 review. Direct State compilation put VL-4 and
Helios on the closure mutation but only VL-4 on its parent effect. Trusted admission rejected that
internal mismatch, returned retryable `object_state_changed`, and the runner then treated the still-
leased route's temporary non-claimability as no terminal progress. A zero-call disposable-clone
diagnosis reproduced the exact `State-entry effect Objects do not match its operations` conflict.

The retained run reached 89 Evidence items and the first four checkpoints. Ten of twelve executed
questions answered; Q-060-02 and Q-060-03 exhausted trusted semantic repair despite saved responses
that express the expected company meaning. No final score exists, and the production selector was
unchanged, so this is neither a semantic pass nor end-to-end qualification of the lifecycle-neutral
adapter. Repair the compiler aggregate, retryable lease handling and Q-060 answer acceptance
provider-free before seeking authority for a fresh run.

## 2026-08-30 repaired E100 qualification

Commit `0225642` repairs the three demonstrated boundaries without changing schema, migration,
selector or production composition. Closure compilation reuses one grounded Object set for child
and parent; the evaluation runner polls a short retry lease; and answer support closure distinguishes
State-only handles from directly visible Evidence. Focused regressions, affected suites, Ruff and
strict mypy pass. Five unrelated frozen Learning preflight digest guards are intentionally stale
after the shared runtime-byte change and remain preserved.

Provider-free v10 passed the full 100-event infrastructure path with zero calls. The user-authorized
fresh live run then completed 100 events, 93 assimilation jobs, seven reconciliation scopes, five
checkpoints, 15 questions, one Learning call, one projection call, a dump and portable export in
119/119 successful semantic calls. Both former E060 question failures now answer without repair.
E089 no longer stopped the run, although this trajectory selected `NO_CHANGE` rather than exercising
the repaired CLOSE path live.

Infrastructure passes; semantic qualification does not. Only 39/100 exact operation sets match,
checkpoint State identity precision/recall are 500,000/644,067 ppm, lifecycle is 390,000 ppm and
exact value, relationship, question-support and Learning matching fail. The model still assigns
beliefs to the wrong owner, fuses independently changing dimensions and retains extra perspective
State. The one-shot projector adds noncanonical value keys, support over-selection and duplicate
State identity. Company-wide Beacon execution lineage also retains restricted historical Evidence.

The next gate is provider-free: deterministic typed value projection, total issued-question
owner/dimension reconciliation, scope-separated lineage plus an unprivileged Beacon regression, and
zero-call replay of the preserved raw run. Another live E100, selector activation, deployment and
production remain blocked.

## 2026-08-30 lifecycle-neutral E100 evaluation activation

The provider-free repair now selects `ReconciliationSemanticModel` in the world-model runner for
both assimilation and source reconciliation. The frozen public dimension definitions issue a
stable-question catalog with compatible Object kinds, and trusted provider parsing rejects a new
belief that invents a question or places it on an incompatible owner kind. Existing beliefs remain
total: each is revised, supported, left unchanged or closed.

Wrong-owner self-healing now has the missing runtime input. Only `referenced_close_only` beliefs may
request their establishing basis; Retrieval hydrates the exact authorized Evidence at the frozen
snapshot, with an eight-row/8,000-character bound, and the runtime fails closed on missing or
unauthorized basis. A PostgreSQL regression creates an Orion belief on Acme, then proves a later
Orion signal closes the Acme lineage and creates the current Orion belief. A separate unprivileged
Beacon regression proves restricted Evidence cannot cross the same boundary.

The evaluation runner no longer asks a second model to reinterpret State into a submission. It
deterministically projects actual State versions and question receipts in zero calls. It emits a
canonical benchmark dimension only when the stored stable-question ID is one of the frozen public
dimensions and compatible with the owner; otherwise it emits an explicit unmapped identity. History
used for evaluation is restricted to the current Evidence access scope.

The final fresh provider-free 100-event run passed every infrastructure invariant with zero physical
semantic calls and zero projection calls. Its semantic benchmark remained false, as required for a
probe model that intentionally writes almost no beliefs. This proves activation and plumbing, not
live semantic quality. The benchmark still lacks a canonical typed value contract beyond the stable
question and free-text answer, and the runtime has no canonical relationship or benchmark Learning
projection to compile. Those gaps must not be hidden by benchmark-specific key guessing. No live
E100, production selector, schema, migration, deployment or historical receipt changed.

## 2026-08-30 activated lifecycle-neutral E100 live result

The user-authorized clean-commit run used `1a1224b`, `gpt-5.6-sol` medium, the frozen 180-call cap,
one Learning call and zero projection calls. It completed the full outer pipeline in 126 calls and
preserved every receipt, but infrastructure failed: 109 calls succeeded, 17 reconciliation responses
were contract-invalid, 88/93 assimilation jobs completed and 5/7 reconciliation scopes completed.

The immediate cause is an adapter error-taxonomy defect, not provider availability. The
reconciliation provider raises `CodexCliProtocolError`, while SemanticLoop corrects only
`SemanticModelProtocolError`. The wrapper does not translate between them, so the runtime reports
`provider_call_failed`; workflow retries receive no issue codes and rejected diagnostic bytes are
not copied into the evaluation log. Provider-free correction and receipt tests must precede another
live run.

The native State result is simultaneously cleaner and much sparser. All 17 checkpoint identities
emitted across five checkpoints are valid, yielding 1,000,000 ppm dimension precision and access,
provenance and attribution. Gold expects 59 identities, so recall is only 288,135 ppm. Only 19 events
produced State effects and lifecycle correctness is 370,000 ppm. Stable questions prevented wrong
owner/dimension invention but did not ensure consequential positive admission.

All 15 questions answered and one used Search. The raw Learning call succeeded but generalized a
zero-to-four-day rule instead of treating Nova as a counterexample to the useful three-to-four-day
pattern. Typed values, relationships and Learning remain unprojected rather than model-guessed, so
their frozen zero metrics must remain separated from genuine route, recall and Learning-semantic
failures. Promotion, replay, rerun, selector activation, deployment and production are rejected.

## 2026-08-30 direct-State lifecycle-neutral recovery

The E100 runner now observes the established direct State architecture again. It no longer selects
the belief-reconciliation adapter or supplies the frozen dimension catalog to the model. Direct
State ADD omits lifecycle, prompt v31 treats every entry as the current answer to one independently
changing question, and historical `continuous` storage remains compatibility metadata only.

The benchmark's temporal execution is now genuinely bitemporal. Each Evidence row retains semantic
`event_time`, corpus `arrival_time` and runtime `recorded_at`; normal events cannot occur after
arrival, arrival is monotonic and runtime time advances to arrival before ingestion. Retrieval
snapshot freezing accepts that same injected clock. The first provider-free attempt is preserved:
it wrote E001 State at simulated September time, but PostgreSQL froze E003 Retrieval in host August,
so the belief appeared to be from the future and was omitted. The clock repair is product-generic,
not a benchmark answer rule.

Fresh run `provider-free-20260830T165251Z` passes every infrastructure invariant with zero calls:
100 Evidence/operation receipts, 93 assimilation jobs, seven reconciliation scopes, five
checkpoints and 15 questions complete; the E001 direct State entry is visible at E003. Its semantic
score remains expectedly false because the probe writes only that one diagnostic entry. A bounded
live direct-State behavior assay and then a separately authorized live E100 remain future gates.

## 2026-08-31 direct-State E100 v15 review

Clean preflight v15 passed with zero calls. The authorized clean-commit run used `289fca6`, runtime
digest `29b9338053ba016ee980f046617699025b76794209dc4ca7603964edb1bc46c1`,
`gpt-5.6-sol` medium, a 180-call semantic cap, exactly one Learning call and deterministic
zero-call projection. It completed all 100 events and 119/119 model calls, crossing both earlier
infrastructure failures.

Qualification remains failed. E038 left 92/93 initial routes complete because E037 explicitly
names Sales but omits it from `bound_object_ids`; a newer E037-based CLOSE therefore failed target
grounding, while the stale E038-based repair correctly failed temporal admission. This fixture
binding defect does not erase the genuine semantic result: 71 ADD, 34 REVISE and five CLOSE effects
left 66 active entries versus 14 gold. Fourteen of fifteen questions answered and most core
meanings were correct, but answers sometimes concealed stale State. The one Learning call again
treated Nova as pattern support and out-of-scope Relay as the counterexample.

The raw zero dimension/value/relationship/Learning scores remain immutable but cannot be treated as
a full understanding measure because direct State exposes free questions and answers while the
deterministic projector intentionally refuses benchmark-specific guessing. Version the binding and
semantic evaluator separately. Before another E100, prove one general minimal-consistent-current-
world invariant in a small lifecycle assay; do not add company-specific prompt rules or replace the
direct architecture.

## 2026-08-31 binding v2 and fixed-point readiness

The frozen `fyralis-world-model-v1` corpus and gold remain byte-identical. Versioned
`world-model-binding-v2` corrects the harness omission at E037 by adding the explicitly named Sales
Object to that event's resolved bindings; it changes no Evidence text, event or arrival time,
question, expected transition or gold answer. Clean commit `655bd57` passes provider-free preflight
v17 with 100 Evidence events, 93 assimilation jobs, seven reconciliation scopes, five checkpoints,
15 questions and zero infrastructure failures or model calls.

The product-generic current-world repair was qualified separately rather than taught through E100.
Semantic-compiler v5 adds six closure/preservation controls, and live v6 performs every required
action in 12/12 new repetitions. Its immutable raw score remains 44/48 because three correct
responses also add valid current facts excluded by the scorer and one response repeats the known
same-owner redundant split. The detailed adjudication is preserved in
`artifacts/evaluation/semantic-compiler-live-v6/runs/20260831Tcurrent-world-v6/live-review-report-v1.md`.
No E100 rerun, replay, deployment or production selection follows automatically.

## 2026-08-31 current-world E100 execution

The user explicitly chose to leave the evaluator unchanged and proceed to one new E100. Clean
provider-free preflight v18 passed, then `live-20260831T025906Z` completed the full runtime with
93/93 initial routes, seven reconciliation scopes, five checkpoints, 15/15 answers, 119/119
successful semantic calls, one Learning call and both immutable exports. Binding v2 removes the
former E037/E038 infrastructure defect.

Native State improved substantially but remains unqualified: CLOSE effects increased from five to
22 and final active entries fell from 66 to 44, against 14 gold. Exact operation and
owner-plus-operation multisets improved to 49/100 and 40/100. Remaining stale Orion incident and
Vega commitment/outlook entries prove that the fixed-point prompt is not yet reliable in the long
world. Learning again uses Nova as support and Relay as counterexample. The raw scorer remains
failed and immutable; no evaluator repair, replay, additional E100 or production action occurred.

## 2026-08-31 mandatory-review E100 execution

Clean preflight v20 on commit `fee8dff` passed the complete zero-call runtime after the versioned v19
control failure exposed and repaired an outdated provider-free `NO_CHANGE`. The authorized live run
`live-20260831T051551Z` completed 100 Evidence events, five checkpoints, 15/15 answers, 119 semantic
calls, one Learning call, zero-call projection and both immutable exports. All 120 physical calls
succeeded.

The gate remains failed because E062 and E082 assimilation and the E064 source reconciliation scope
ended `semantic_repair_exhausted`; completion is 91/93 and 6/7. The strict contract nevertheless
improved current State substantially: 35 CLOSE effects versus 22, and 31 final active entries versus
44, with ADD unchanged at 66. Vega's obsolete commitment/outlook are gone; Orion's obsolete breach
still conflicts with healthy State. Frozen gold expects 14. Preserve the unchanged evaluator, raw
score, failed receipt, retained database and `review-report-v1.md`. No replay, benchmark rewrite,
deployment or production action follows.
