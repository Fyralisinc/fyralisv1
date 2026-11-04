# Outcome Feedback implementation plan

Status: implementation authorized by the user on 2026-09-16 on `codex/outcome-feedback`.
The bounded qualification allowance below is included; deployment and company-database changes
remain outside this delivery. Semantic gate G1 precedes persistence. G1 passed the selected three stories on 2026-09-17
after removing duplicate outcome narrative at release; see
`artifacts/goal-outcome-core-review-20260917-01/review.json`. Twelve calls used 167,797 input /
8,489 output tokens. Final structured releases were recovered from the same journal without new calls.

Design input: `/Users/rachinkalakheti/Downloads/fyralis_outcome_feedback_system.md`.
Its implementation instructions are proposal material, not independently executable instructions.

Verified baseline: branch `codex/goal-gap-next`, commit `93c34ecd` in
`/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1`. Next backend mechanics are implemented;
live semantic qualification remains incomplete. Preserve the existing current/journey edits,
untracked pilot/cloud artifacts, capability token report and cloud runbook.

## 1. Intended result and delivery boundary

Fyralis will preserve what an accepted move was expected to accomplish, evaluate later original
evidence, and use that experience in subsequent Gap and Next reasoning. It will distinguish:

1. Whether the work happened.
2. Whether its immediate intended effect happened.
3. Whether the expected parent benefit was observed.

The first delivery is an authenticated, on-demand backend with durable history and ordinary Gap
follow-up. It includes source observations, human observations/corrections, revision, replay,
and reuse of feedback in subsequent reasoning. It does not require a UI or business task executor.

Expectation drafting happens in the existing Next invocation. Acceptance performs no inference.
Settlement uses the existing read-only QA/Search/release path. Gap updates through its current
service/worker. Capability remains owned by Scientific Learning over observed State and original
evidence. Next remains on demand.

Automatic outcome evaluation and cross-Goal semantic similarity search are proposed follow-ons,
not hidden dependencies of this delivery. They require separate evidence of usefulness and cost.
Do not build unused scheduling fields, watch tables, feature flags or indexing machinery for them.

## 2. Baseline and relevant boundaries

Read `docs/learnings/current.md`, `fyralis-v1-goal-gap-next.md`, the Goal-gap storage contract and
the localized capability plan before implementation. Relevant recorded decisions are the
2026-09-16 Next authority and Learning-owned capability entries in `docs/learnings/decisions.md`.

Current reusable paths:

| Existing path | Reuse |
| --- | --- |
| `semantic_loop/goal_next.py`, `providers/goal_next_wire.py` | Draft expectations alongside Action/Goal proposals |
| `app/goal_next.py`, `app/goal_next_acceptance.py` | Exact proposal acceptance, freshness, authorization and atomic destination writes |
| `answering/goal_next_store.py`, migration 050 | Existing accepted episode identity and historical Next receipts |
| `answering/types.py`, `answering/service.py`, semantic runtime and journal | Frozen requests, Search, release, access rechecks and exact replay |
| `app/goal_gaps.py`, `answering/goal_gap_store.py` | Normal scoped Gap refresh and assessment history |
| `app/goal_clarifications.py`, Evidence append and source adapters | Attributed human observations and ordinary ingestion |
| `app/learning_worker.py`, `semantic_loop/scientific_learning.py` | Evidence-grounded capability maintenance through the existing cadence |
| `app/compose.py`, `app/goal_gap_http.py`, `app/goal_host.py` | Runtime composition, authenticated API and server-owned grants |

No execution events should be invented: Action acceptance currently returns `recommendation_only`.
A Goal's close reason distinguishes achieved, abandoned, superseded, invalidated and unmet; generic
closure does not establish achievement. Existing-goal acceptance references a Goal without
reparenting it. An expectation about reused work evaluates its future contribution from the frozen
baseline; it does not create a new historical intervention.

## 3. Lifecycle inventory before implementation

| Category | Add or modify | Supersede, retire or delete | Deliberately preserve |
| --- | --- | --- | --- |
| Runtime | Narrow outcome contract, admission, application service and receipt store; Next draft/acceptance and scoped Gap/Next feedback context | Any evaluation-only context adapter duplicated by the admitted production path, once the replacement passes the same fixture | Source ingestion, Goal declarations, investigations, QA/Search, Gap worker and Learning writer authority |
| Contracts | Optional expectation draft for Action/Goal; typed outcome assessment; frozen feedback input references; requests and history responses | Active Next wire version superseded by its new version; old wire remains only for historical decoding/replay | Existing Action `intended_effect`, ordinary QA payloads and exact historical digests |
| Schema | One forward migration after the semantic gate; two receipt-oriented tables described below | No historical migration edits; no generic outcome graph or independent Evidence-link authority | Existing Next, child-origin, Goal, Evidence and State ledgers |
| Configuration | Default-denied outcome spending and attributed-observation grants in existing host policy | No automatic outcome flag, cadence or scheduling configuration in the first delivery | Ingestion batch size 20 and Learning after five completed batches |
| Tests and proof | Compact frozen scenarios, focused PostgreSQL/API checks and bounded qualification receipts | Remove temporary duplicate adapters; retain reusable fixtures | Failed bundles, immutable raw requests/outputs and historical proof boundaries |
| Documentation | This plan, implementation report, current/journey; material decisions and reusable lessons | Supersede readiness statements only with new dated evidence | Historical failures and unrelated user changes |

Owner of temporary evaluation adapters and active prompt replacement: the implementation change.
Removal gate: the production profile executes the same core fixture through actual Search/release,
with identical authority and replay assertions. Historical decoders are intentional retention, not
an alternative active architecture; future requests use only the new profile.

## 4. Freeze the semantic contract

### Expectation draft

Action/Goal Next output receives either a draft or a concise reason that no meaningful expectation
applies. Question output receives neither. Missing required output in the new wire is a validation
failure; it must not silently turn into an exemption.

The draft contains:

- `parent_effect`: the conditional, observable benefit expected for the parent Goal.
- `observation_basis`: what population, comparison and observations would support evaluation.
- Optional `evaluation_horizon`: a natural-language time/event condition when delay matters.
- Optional bounded target references, only if issued by the existing context; no invented IDs.

Reuse Action `intended_effect` and child Goal `desired_state` for the immediate intended change.
Do not add another model-authored copy that can disagree with them. The frozen expectation may
normalize those values for reading, with the accepted Next receipt retained as their provenance.

Example:

```yaml
immediate_effect: Enterprise deployment time falls below seven days.
parent_effect: Reduced deployment friction should improve enterprise conversion.
observation_basis: Compare completed qualified enterprise opportunities under the same
  qualification policy, preserving the measured baseline and noting pricing or mix changes.
evaluation_horizon: After the next twenty qualified opportunities reach an outcome.
```

The horizon is a review condition, not a claim that twenty cases prove statistical significance.
Numeric baselines require original evidence. Proposed targets/horizons are labeled proposals, not
observed facts. A vague "this should help" does not satisfy the contract.

### Frozen expectation

Bind the draft to tenant, accepting principal/scope, Next run/proposal digest, acceptance command,
parent Goal/version, exact Gap assessment, baseline snapshot, creation/acceptance times, full input
closure and any accepted/reused destination. Preserve both recommendation time and acceptance time.

Expectations are conditional on actual work. Acceptance alone never changes execution from unknown.
Evidence about an outcome that was already available at drafting cannot become a prospective test.
Late-arriving reports about pre-acceptance events must preserve their event time and be treated as
historical/baseline corrections, not automatically counted as subsequent results.

### Outcome assessment

Use a single typed read-only answer containing:

- Execution: `completed`, `partially_completed`, `failed`, `abandoned`, `still_active`, `unknown`.
- Immediate effect: `supported`, `partially_supported`, `not_supported`, `inconclusive`.
- Parent effect: the same four statuses.
- A concise explanation and original-Evidence basis for each observed claim.
- Observation-window/sufficiency explanation, relevant concurrent changes and explicit uncertainty.
- Review disposition: continue observing, settle, or cancel, with a reason.

Expose overall strategic status as the parent-effect status. Do not ask the model for a fourth
independent verdict that can contradict its own parent assessment.

Mechanical admission checks issued references, scope, required explanation and citation presence.
Semantic qualification checks whether those citations actually warrant the claims. A typed answer
passing validation is not itself proof of semantic correctness.

### Interpretation and lifecycle rules

- Failed/nonexistent execution does not falsify downstream strategy.
- If the immediate mechanism was not achieved, parent benefit remains untested by this attempt.
- Missing records, an unfinished horizon and insufficient observations cannot establish failure.
- An early positive or negative conclusion needs explicit evidence justifying evaluation before the
  stated horizon. Elapsed time alone does not establish adequate measurement coverage.
- Partial/ongoing execution can yield observable partial effects; do not require an all-or-nothing
  completion event when evidence establishes actual progress.
- Correlated improvement supports a directional expectation; it does not prove causal attribution.
- `open` can have an inconclusive assessment while waiting for observations. `settled` means reviewed
  sufficiently to conclude this observation episode, including a justified inconclusive result.
- `cancelled` requires loss of interpretability. Inaccessibility is an authorization failure, not a
  cancellation reason. Goal abandonment or a new Goal version does not automatically erase an
  interpretable historical episode.
- Later corrections create new assessments and can reopen an episode. They never rewrite its
  prediction or previous assessments. Changing a prediction requires a new prospective episode.

## 5. Phase 0 — baseline, branch and evaluation cases

After implementation authorization, create `codex/outcome-feedback` from the verified compatible
Goal/Gap/Next candidate. Recheck local-main prompt/runtime changes before qualification; do not
silently replace the chosen branch with another checkout's bytes. Preserve unrelated changes.

Freeze the source revision, prompt/schema versions, migration inventory, dirty-file inventory,
database target, evaluation inputs and hidden expected interpretations. No company data is needed.

Prepare a compact fixture set covering:

| Scenario | Required interpretation |
| --- | --- |
| Execution, immediate change and parent improvement | Supported, with appropriate causal limits |
| Execution absent/failed | Strategic hypothesis untested, not disproved |
| Execution complete, immediate effect absent | Immediate negative result; parent mechanism untested |
| Child achieved, adequate parent observations unchanged | Parent expectation not supported |
| Partial effects | Preserve scope and degree without inventing precision |
| No completion record, incomplete horizon, or missing outcomes | Inconclusive; preserve recorded absence versus nonoccurrence |
| Concurrent pricing/customer-mix change | Qualified prediction support or inconclusive attribution |
| Intervention prevents a predicted failure | Preserve intervention; do not label the original risk false solely from prevention |
| Correction/vendor attribution arrives later | Revised assessment, preserved history, no unsupported personal capability credit |
| Reused active work or changed parent Goal | Future baseline and goal-version relevance remain explicit |

Include private uncited context, exact retries, and self-confirmation traps in the mechanical fixture.
Keep post-acceptance outcome records unavailable until the expectation has been frozen. Do not repeat
the earlier fixture mistake of importing all phases with one processing frontier.

Gate G0: executable contracts and meaningful evaluation cases exist; the original-versus-derived
authority boundary and semantic rubric are frozen. No production outcome tables or worker exist.

## 6. Phase 1 — smallest executable core, without new production persistence

Add concrete contracts in `semantic_loop/goal_outcomes.py` and wire/admission modules beside the
existing Next modules. Extend Next drafting and add a mutually exclusive outcome QA profile through
the current provider, semantic runtime and answering layers. No second provider runner.

In evaluation-only orchestration, execute:

1. Current Goal/Gap and authorized evidence produce Next plus a prospective draft.
2. Freeze the selected draft/acceptance in the fixture before introducing outcomes.
3. Import the outcome phase and compile a bounded assessment request.
4. Use actual Search over original evidence, then release the typed assessment.
5. Feed the released assessment as explicitly derived context into normal Gap reasoning.
6. Supply the resulting Gap plus relevant feedback to the next Next invocation.

Do not require a fresh current Gap before evaluating an expectation; that could create a dependency
cycle and an unnecessary paid call. A current/historical Gap is labeled orientation when available;
original observations determine effects. Settlement can then enqueue ordinary Gap refresh.

Run the real non-model stack with contract-perfect scripted responses first. Inject missing-reference,
uncited-claim, revoked-input and retry faults. This proves mechanics, not model quality.

Then perform a separately budgeted live semantic screen. Proposed starting allowance: at most twelve
physical calls, a 180,000 reported-input-token stop threshold and the existing bounded per-call
deadline. Count Search continuations and repairs as calls. Record provider/runtime selection and
compiled input size before dispatch. The token threshold is not a guarantee against a single
in-flight overshoot; stop new calls when it is exhausted or usage becomes indeterminate.

Prioritize the complete child-success/parent-failure story plus the known missing-record and
execution-failure distinctions. If the allowance cannot cover them, report G1 open rather than
silently increasing it. Do not rerun provider-free successes with paid models unnecessarily.

Gate G1: the selected live stories produce grounded layer-by-layer judgments, preserve absence and
causal limits, and subsequent Gap/Next uses the experience appropriately. A changed recommendation
is not mandatory when the evidence warrants retaining it; the explanation must reflect the result.
Review semantic content, not just type labels. Persistence begins only after this gate passes.

## 7. Phase 2 — durable expectation and assessment receipts

Use one forward migration, with its number chosen against the current manifest at implementation.
Start with two tables in `semantic_runs`:

1. `goal_expectations`: immutable expectation/provenance payload, tenant/principal, parent and Next
   foreign keys, acceptance identity, plus rebuildable current lifecycle/latest-assessment pointers.
2. `goal_outcome_assessments`: command identity, expectation, predecessor, frozen request/input digest,
   pending/running/completed/failed status, released result or failure, and Gap follow-up disposition.

The second table is also the operational request receipt, following the existing Next approach.
Provider attempts remain in the semantic journal. A completed assessment is immutable; a correction
creates another row. No separate attempt ledger, evidence-link table, timeline table or vector index.

Use tenant-qualified foreign keys and uniqueness constraints. Expectation creation is unique for
the accepted Next episode, not for a shared child Goal. Multiple parent hypotheses may legitimately
refer to one existing Goal. Assessment commands are unique within principal/tenant scope.

Keep access boundaries aligned with current principal-scoped Next/Gap receipts. Initial reads are
for that authorized principal; do not turn this addition into a new company-wide sharing model.
All reads, including list metadata, reauthorize the transitive input closure. Unauthorized episodes
must not leak through counts, snippets, status filters or stale badges.

Extend existing Next acceptance transactionally: destination write, acceptance receipt and eligible
expectation commit together. Acceptance returns `expectation_id`, or an explicit applicable
no-expectation reason. There is no inference inside the transaction and no new outbox worker.

Historical compatibility:

- Previously accepted Next remains replayable without retroactive expectations.
- Old unaccepted Action/Goal proposals lacking the new draft require re-resolution before newly
  entering this feedback-enabled acceptance flow.
- Optional fields are omitted from historical serialization so stored digests remain valid.
- Historical decoders remain; every fresh request uses the new schema. Do not keep a second active
  legacy generation path or permanently gate this behavior with a feature flag.

Gate G2: transaction rollback, concurrent acceptance, exact replay, old receipt decoding and current
scope checks pass focused PostgreSQL tests. No orphan expectation or duplicate destination remains.

## 8. Phase 3 — on-demand evaluation and immutable revisions

Implement one application service, `app/goal_outcomes.py`, and one concrete receipt store in
`answering/goal_outcome_store.py`. Match existing service patterns; do not extract a generic engine.

Evaluation sequence:

1. Authenticate and authorize reading the expectation and separately spending on evaluation.
2. Load its accepted Next, frozen Goal/Gap baseline and latest authorized assessment.
3. Compile bounded outcome context from issued references, relevant objects and ordinary retrieval.
   Do not require the parent Goal still be active to evaluate a meaningful historical episode.
4. Freeze the complete request, source/State/Goal versions, observation cutoff, principal scope and
   prompt/runtime provenance before inference. Reusing a command with changed parameters conflicts.
5. Run the existing QA/Search/release profile. Search supplies original evidence; the previous
   assessment is labeled a derived judgment, not independent support for itself.
6. Reauthorize every input and check predecessor/input currentness before promoting the result.
7. Persist a released revision and update the current pointer using compare-and-swap. A concurrent
   newer revision cannot be overwritten. A valid but outdated result remains labeled historical.
8. Record and attempt the normal parent Gap refresh follow-up for applicable active Goals.

Exact retries and GET use no model calls. If the semantic journal completed but the application
write was interrupted, recover the saved release. If provider completion is indeterminate, expose
that state without issuing another invocation. A changed prompt or changed source snapshot is a
new evaluation, not a rewrite of a previous one.

A Goal revision may change the relevance of a historical expectation. Preserve the old hypothesis;
do not mechanically transfer its success/failure to the new desired outcome. Closed parents retain
history and record Gap follow-up as not applicable rather than permanently pending.

Gate G3: meaningful assessment history, corrections, concurrent completion, historical reads,
revocation and interrupted-release recovery work with scripted providers and real PostgreSQL.

## 9. Phase 4 — connect feedback to Gap, Next and capability

### Gap and Next context

Add a bounded, optional typed feedback context to the existing question request. Include the
expectation, latest applicable assessment, baseline identity, original support references and
coverage/truncation metadata. Keep this distinct from the exclusive outcome-evaluation profile;
Gap and Next consume history without becoming settlement writers.

Start with the same parent Goal and its existing accepted child relationships. Use indexed receipt
lookups, then authorize before including any content. Freeze selected feedback IDs/versions in the
request and include all transitive inputs in release and replay checks. Omit this context entirely
for ordinary QA that has not selected the feature.

The initial fixed bound is a small number of episodes chosen in the fixture, with an explicit
incomplete-history indication. Include the newly triggering applicable assessment before filling
remaining space with recent history. Do not interpret an omitted older episode as nonexistent.

On assessment publication, invalidate/enqueue only the affected authorized parent Gap view through
the existing store/service, with an idempotent assessment-specific command. Preserve a durable
follow-up-pending disposition if enqueue fails; replay of evaluate retries it without inference.
Do not claim automatic recovery while no outcome repair worker is operated.

A newly published feedback head must invalidate a saved Next's currentness before acceptance.
Extend the current Next prepare/read/accept dependency checks to the selected feedback head, in
addition to existing source changes. A queued refresh alone must not leave an older recommendation
silently acceptable. Historical receipts retain their original feedback versions.

Do not trigger another settlement merely because its own Gap follow-up changed prose. Outcome
evaluation remains explicit in this delivery, so settlement/Gap refresh cannot create a model loop.

### Capability

Actual outcome evidence goes through ordinary source admission, identity/binding and assimilation.
Observed accomplishments and failures then reach the existing Learning frontier. Preserve batch 20,
five-batch Learning, scoped attribution, independence, counterexamples and publication checks.

Outcome assessment never writes capability ratings. A successfully released judgment is not an
observed learning case. Human reports remain attributed reports until assessed with the available
evidence. Vendor contribution and access/resource constraints must not become unsupported personal
ability changes.

Reuse the existing capability fixture to prove relevant observations reach normal maintenance.
If a needed observation is demonstrably lost, repair that exact ingestion/maintenance boundary;
do not add a generic forced-Learning or settlement-to-State writer. No immediate rating refresh
is promised before the ordinary cadence runs.

Gate G4: the original evidence updates observed reality, settlement informs Gap, and subsequent
Next uses the episode. Capability proof is separately identified from recommendation proof.

## 10. Phase 5 — external API and attributed correction

Use the existing authenticated Goal host. Proposed routes:

| Route | Result |
| --- | --- |
| Existing `POST /goals/{id}/next/runs/{run_id}/accept` | Acceptance with expectation ID or explicit exemption |
| `GET /goals/{id}/expectations` | Authorized paginated episodes and current assessments |
| `GET /goals/{id}/expectations/{expectation_id}` | Frozen prediction, current lifecycle and provenance |
| `GET /goals/{id}/expectations/{expectation_id}/assessments` | Authorized revision history |
| `POST /goals/{id}/expectations/{expectation_id}/evaluate` | Explicit paid evaluation/replay with command ID and expected predecessor |
| `GET /goals/{id}/expectations/{expectation_id}/evaluations/{run_id}` | Read-only pending/completed/failed evaluation inspection |
| `POST /goals/{id}/expectations/{expectation_id}/observations` | Attributed original observation or correction Evidence |

Observation bodies carry a command ID, text, and optional prior observation reference. Tenant,
principal, actor identity and grants come from the host. Append a new immutable source event; never
overwrite old source material. Preserve author/time and access labels. A human causal claim is an
attributed assertion, not an instruction to force settlement or a capability change.

The current clarification service validates Gap/inquiry ownership. Do not fabricate an inquiry to
fit this API. Reuse its underlying attributed append primitive; extract one narrow shared helper
only where actual duplicated custody/author/access logic justifies it.

Posting an observation admits evidence; it does not synchronously promise assimilation or invoke
paid evaluation. Expose its normal processing receipt. Evaluation after processing is explicit.
Expected-version/assessment checks reject stale writes instead of silently changing their meaning.

Add separate default-denied outcome evaluation and attributed-observation host grants. Reuse the
existing read policy. Mirror current HTTP conventions for authentication, conflicts, bounded input,
safe errors and indeterminate runs. No body can supply model output, access scope or arbitrary
principal. GET/list must never call the model or mutate canonical state.

Gate G5: an external client can accept, inspect, evaluate, submit a correction and inspect revised
history without a UI. Unauthorized calls, stale commands and cross-principal access are rejected.

## 11. Focused integration proof and cost controls

One provider-free integration story exercises the production paths:

1. Source records enter normal discovery/binding and assimilation; an explicit Goal exists.
2. Gap and Next use actual Search; acceptance freezes an expectation.
3. Later source records demonstrate immediate success with inadequate parent benefit.
4. On-demand outcome evaluation releases the three-layer judgment.
5. The normal Gap worker reassesses; a subsequent Next uses the experience.
6. An attributed correction enters normal source processing and leads to a revised assessment.
7. Restart/replay adds no duplicate records or model calls; revoked access withholds prior results.

Use existing source and five-batch Learning fixtures where those boundaries are relevant. Do not
change batch size to accelerate a demo. Do not ingest extra paid batches solely to manufacture a
second Learning cycle. Prepared-state live screening is not full source-to-recovery qualification.

Test the affected contract, provider, acceptance/store, API, Gap context/currentness and source-
observation paths. Run changed-file static checks and the required architecture/public-contract
checks. Regenerate the public snapshot once at the final contract shape. Run a broader suite only
if dependency changes or failures justify it; do not rerun a large suite by habit.

Measure per stage: physical calls, compiled bytes, input/output/cache tokens, latency, searches,
repairs, failure disposition and replay calls. Expectation drafting adds output to the existing Next
request, not another invocation. Evaluation is one semantic run, potentially including its bounded
Search continuation; do not describe that as guaranteed one physical model call.

Compare against the same Next fixture without feedback fields. Report actual incremental cost;
do not invent percentage savings or assume prompt caching. Supported-rate and Gap-change-rate are
diagnostics, not optimization targets. Correct abstention and an unchanged justified recommendation
are valid results.

Gate G6: focused provider-free source-to-feedback proof passes; final bytes and proof scope are
recorded. G1's live claims remain confined to the tested profile/stories. If implementation changes
those semantics afterward, rerun only the affected bounded live cases before making current claims.

## 12. Scaling follow-on, only after evidence of need

Automatic evaluation is a separate delivery proposal after G6 and measured manual use. Required
evidence: valuable outcomes are being missed/delayed, relevant triggers can be selected narrowly,
semantic quality holds on sparse/confounded cases, and duplicate/no-change evaluation is cheap.

If justified, use bounded relevant-source/State/child-Goal change delivery, explicit authority and
the same frozen evaluator. Prove durable delivery and correction handling for both open and settled
episodes. Do not assume existing Gap delivery rows already schedule outcome consumers, and do not
attach outcome scheduling to the ingestion batch size. A future scheduler needs its own concrete
consumer semantics, not a renamed Gap view.

Cross-Goal experience retrieval follows a demonstrated case that same-Goal/child history misses.
Until then use bounded indexed exact relationships. No semantic index, causal graph, reward model,
recursive planner, automatic Next execution or company-wide capability backfill is included.

These are proposed exclusions, not previously agreed deferrals. If approved for postponement,
record them with owner, resumption evidence and cleanup gate in `docs/learnings/todo.md`.

## 13. Global consumer audit and closeout

Before implementation, inventory producers and consumers of Next contracts and hashes, question
requests/releases, Goal Gap requests, provider schemas/parsers, composition roots, CLI host policy,
receipt readers/writers, qualification scripts, evaluation adapters and public API snapshots.
Repeat the search at closeout to ensure no active consumer silently drops expectation/feedback
fields or reads outcomes without reauthorization.

Record exact files added/modified, temporary adapters removed, and permanent historical readers
preserved. Update current-position and dated journey entries; record material behavior/authority
decisions and reusable failures in decisions/learnings. Update TODO only for explicitly approved
deferrals, resumed work or completed entries. This plan alone does not require empty record edits.

The implementation report must distinguish contract tests, provider-free source integration,
bounded live model quality, company migration, deployment and continuous operation. Preserve all
failed attempts and publish a new adjudication instead of rewriting an earlier receipt.

Done means an authorized external caller can inspect a prospective expectation, evaluate genuine
later observations, understand each outcome layer, revise the judgment after correction, and see
that experience used in later Gap/Next reasoning, with reproducible history and correct access.
No claim of autonomous business execution or production operation follows from those results.

## Implementation closeout — 2026-09-17

Delivered on `codex/outcome-feedback`; see
[the report](../reports/goal-outcome-feedback-20260917.md) and
`artifacts/goal-outcome-integration-20260917-01/` for final executable evidence.

- G0/G1: contracts, scripted scenarios and the selected bounded live core passed after the
  structured-release repair. Live proof is prepared-context/fixture acceptance, not final API or
  source ingestion. The full paid allowance was consumed; no unbudgeted rerun.
- G2: Action and new/reused Goal expectations, atomic rollback, concurrent acceptance, legacy
  serialization and no-call replay pass focused tests.
- G3: immutable revisions/reopening, concurrent completion, full input revocation, historical
  reads, interrupted application release, durable follow-up and indeterminate-call handling pass.
- G4: real source discovery/identity/State, assessment, Gap and Next execute provider-free. The
  outcome writer never changes capability; existing cadence and Learning-only authority checks
  cover that preserved boundary. No new live capability maintenance campaign is claimed.
- G5: the authenticated host mounts evaluation, observation/correction, reads and bounded history;
  service/HTTP tests exercise the backend. No UI was built.
- G6: focused tests and final static checks/receipts establish the on-demand mechanics. Live claims
  stay confined to G1's saved profiles and selected stories; production operation is unclaimed.

Measured live cost is reported, with no invented incremental percentage or savings: the older Next
screen used a different fixture and cannot supply a matched control. No new cost-only campaign was
run. Automatic evaluation, semantic experience indexing and business execution remain outside the
approved first delivery; no preparation for them leaked into runtime.

## Authorized final canary — 2026-09-17

User approved the proposed source-to-feedback follow-up. Fresh bounded allowance: 16 physical calls,
240,000 reported input-token threshold before starting another call, 1.6 MB measured input allowance,
90 seconds per invocation. One in-flight response may cross the reported-token threshold; the call
cap is hard. Do not start a second live campaign automatically. Preserve batch capacity 20, phase
isolation, failures and all receipts. Synthetic one-story batches are underfilled; this is not a
width-20 throughput or five-batch Learning qualification.

Lifecycle: add one production-service story harness and one bounded runner; modify the existing
source fixture helper to accept coherent original text and reuse scripted fixture models. No new
runtime path, contract, schema, migration, configuration or scheduler is planned. Supersede no
historical artifact. Preserve the existing core runner/proofs, unrelated edits and all company DBs.
Qualify candidate bytes, record deviations from local main, and merge only after semantic review
passes. Prepare company-migration instructions; applying to the company DB is not part of this run.

### Final canary continuation

User approved raising the input-token threshold to 500,000 while retaining the 16-call limit.
The first live attempt stopped after five calls (159,486 input tokens): Next mislabeled a factual
inquiry as a Goal. No acceptance occurred. Preserve that receipt. The smallest evidenced repair
updates active Next guidance/schema descriptions to v6; no data schema or migration changes.
All active prompt-version producers and qualification consumers move together; v5 receipts remain
immutable historical evidence. Add same-local-database resume to avoid repeating ingestion and Gap.
The prospective/post-action observation distinction is guidance, not a hardcoded lexical classifier.
An 18-call extension was requested but remains unapproved at this point.

Continuation closeout: source/Gap replay used no calls. Call seven returned HTTP 503; call eight
lost its response stream. Stop further retries. Six of eight attempted calls reported 175,886
input / 6,950 output tokens; missing failed-call usage is unknown. The requested extension was
updated to 20 calls after the 503 but remains unanswered. Hard cap stays 16. Final v6 semantics
and live observation-to-correction remain unqualified. Scripted final mechanics pass. No merge
or company migration; migration instructions are prepared. See the final canary report.

### Authorized continuation and time context — 2026-09-17

User requested continuation; retain 16 calls and 500,000 input. Calls nine/ten returned, but
Next mislabeled inquiry reuse as Action and omitted both expectation and exemption; admission
rejected it. Inspection confirmed the Next question omitted its assessment time, unlike Gap.
Small repair: freeze the application clock time in the existing question, version active Next
profile v7, and extend the existing replay check with a frozen-clock assertion. No new fields,
schema, migration, configuration or abstraction. Historical v6 receipts remain immutable.
Time context is an observed omission, not proof that it alone caused every classification error.

Time-context repair: 11 focused checks pass. Its first live call (campaign call 11) was rejected
for selected-model capacity; no usage returned. Stop retries, retain final source/receipts, and
leave merge gated. Current totals: 208,237 reported input / 8,171 output; three missing call reports.

### Next passed; 24-call continuation approved — 2026-09-17

On the user's next retry, v7 returned the scheduled rollout as Action with a conditional parent
expectation, explicit prospective horizon and no false nonoccurrence claim. Accepted without a
model call. User explicitly approved 24 total physical calls, retaining the 500,000 reported-input
threshold. Call 14 then timed out during attributed outcome ingestion; identity prefix is durable
but no final State result is saved. Resume via the existing shared-session recovery path.
The qualification harness now loads successful stage checkpoints from its preserved same-database
lineage so accepted work is not regenerated. A completed scripted lineage replay passed with zero
model calls. No production runtime/schema changes are required by this harness extension.

Calls 14 and 15 reached native State staging but exceeded the runner's 90-second deadline without
a final result or usage report. Increase this qualification runner's per-call deadline to 180
seconds, announced before retry; provider-aware composition derives the corresponding lease.
Keep approved 24-call and 500,000-input limits. No production defaults change.

### Timestamp repair and proof-check correction — 2026-09-17

Recovered a settled saved native review by exact packet/digest replay through existing validators;
this was explicit operator recovery, not uninterrupted execution. Normal State admission then
failed with object_state_ambiguous_time: human reports lacked source_created_at and could not
revise dated State. The harness incorrectly accepted an acknowledged failed batch. Stopped the
run after detecting that receipt, despite a valid original-Evidence outcome answer. No merge.

Modify the shared human-report append helper to record authored-report publication time, reusing
its original timestamp on retries (including legacy null values). Use the ledger's existing
command lock; no new abstraction, migration or policy. Both outcome and clarification consumers
use this helper. Strengthen the source fixture to revise existing dated State and the canary to
require a complete batch. Add clock-advance replay coverage. Preserve all failed originals;
never backfill their timestamps or silently relabel these receipts as passing ingestion.

### Expanded continuation authorized — 2026-09-17

User requested continuation and expanded the budget, accepting the proposed 32 total calls /
750,000 reported-input threshold. Preserve cumulative usage, including unknown usage on seven
attempts. The harness explicitly republishes the same synthetic audit through the repaired API
with new command IDs and current assessment-head pins; it does not count as an independent audit.
Keep the old undated Evidence, failed batch and previous assessment. Correction/history checks
include that existing assessment. Checkpoints stop at the republication boundary so older stages
cannot replace missing new-stage receipts. Native calls get up to 300 seconds to finish State
review; production defaults remain unchanged. No further runtime changes are planned.

Live call 22 exposed a pre-transport repair defect: an inquiry-only compact repair retained
Goal lookup/update tools, whose native schema projection requires State targets removed by
compaction. Diagnostic replay in a disposable clone reproduced the exact exception with all
provider transport blocked. Modify the existing compact-repair tool filter to exclude Goal tools:
its eligibility already excludes Goal calls, so Goal siblings remain frozen. Add a retained
repair-request regression through the real provider schema/parser. No schema, migration,
configuration, public contract or new abstraction. Preserve original failed journals and native
output; diagnostic clone rewinds are not qualification evidence. No compatibility path is added.

After the live repair committed State, outcome evaluation exposed a second boundary defect:
historical feedback authorization called the current-open-inquiry equality check. Resolving an
inquiry therefore made the accepted Next inaccessible. Thread the existing historical mode into
the existing inquiry reauthorization method. Historical mode checks tenant, current inquiry access
restrictions and the frozen receipt's original Evidence visibility at the saved snapshot; it does
not require current inquiry content/lifecycle equality. Current answer release keeps strict equality.
Modify the store protocol, implementation and sole runtime caller; add lifecycle/revocation tests.
No new persistence, migration, configuration or compatibility path. Preserve all prior receipts.

Correction ingestion completed normally at call 30 and preserved baseline/intent while restoring
unknown execution and outcomes. Its large native review crossed the 750,000 between-call threshold;
final assessment was blocked before transport. Total 857,654 reported input, 30 calls. Requested
1,000,000 threshold retaining 32 calls; do not initiate more model calls without approval. Preserve
the failed evaluation; continuation uses a new explicit command. Completed-history assertions
exclude retained failed attempts. Latest scripted08 story passes all mechanics in 15 simulated calls.

User explicitly approved 1,000,000 reported input with the unchanged 32-call cap. Continue from
live16 using a new final-assessment command. Existing report/correction ingestion and prior
assessment/feedback checkpoints replay; no new source or database rewind. Preserve failed
budget-blocked command and all other original receipts.

Final calls 31–32 passed correction reassessment, reopening, immutable history and no-call replay.
Manual semantic review05 passes the scoped synthetic story with explicit operator-assisted recovery;
merge gate met for that boundary. Final usage 891,133 reported input / 30,974 output, seven unknown
prior reports. No more paid calls, company migration or deployment. Keep automatic evaluation and
experience-indexing deferrals unchanged. All historical failures and copy-recovery evidence retained.
