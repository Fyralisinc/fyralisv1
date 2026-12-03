# Fail-fast assimilation qualification — 2026-10-27

Status: EXECUTED through the failed L2 live-smoke gate. Conditional Alpen was not started.
Provider-free fixture, interaction, mutation and controller checks pass in their named scopes;
L1 passes source adjudication/publication/process-replay, while L2 exposes an owner-selection
miss. Six real native contacts were used; unused opened allowance and both owned databases are
retired. Original Alpen, frozen runtimes, original data, budgets and human pauses are unchanged.
See the dated closeout and report below for exact scope and remaining gates.

The cheap lane exposed an actual importer lifecycle mismatch: historical Jira Evidence and already
published routes were wrongly required to be pending new assimilation work. The existing import
receipts/audits and Think controllers are being aligned with those real categories, with exact
binding, missing-route and replay controls. No document-section architecture rewrite is justified.
See `artifacts/assimilation-fail-fast-live-20261027` for current receipts.

## Outcome

Find a broken contract or interaction quickly, with a small reproducible failure. Use the actual
native assimilation path with a real model where model behavior matters. Cover supported runtime
boundaries and named risky combinations systematically; do not claim exhaustive coverage of all
possible natural-language inputs.

Mechanical correctness, autonomous model behavior, semantic correctness and production-scale
latency are separate results. A successful submission, reviewer approval or high test count is
not a substitute for any of the others.

## 1. Use a funnel; do not spend a model call on a mechanically detectable bug

| Lane | Purpose | Execution / stop rule |
| --- | --- | --- |
| Preflight | Exact runtime, environment, current tools/schema, fixture and allowance readiness | No model. Stop immediately on stale source, unavailable pytest, schema/codec mismatch or missing writer/read capability |
| Mechanical interactions | Exercise actor × phase × reference/material/state condition through real MCP and database boundaries | Scripted transport; real controllers, decoders, writers and recovery. Stop on first violated invariant |
| Live smoke | First two tiny autonomous cases with the configured production model | Sequential; finish/capture the failing operation, then stop before another case |
| Live breadth | Four additional small autonomous cases, only after smoke passes | Same provider/model/settings; no retries until green and no concurrent paid cases |
| Replay/fault expansion | Explore failures using real captured proposals and small fixtures | No new model dispatch; replay only against the same frozen checkpoint/current admission, not arbitrary new handles |
| Scale | Detect context/history work growth without paying for model deliberation | Complete affected operation on synthetic/saved scale data; exact output, authority and work counts |

Design targets, not measured promises: preflight in seconds; first mechanical counterexample
within one minute; an individual live case within three minutes. The existing178-node gate is a
final affected-change gate, not a prerequisite rerun for every scenario or every captured response.

Use already qualified mechanics when their exact source/fixture closure is unchanged. Rerun only
the affected producer/consumer cases after a fix. Requalify real-model behavior when a changed
prompt, registered tool/schema, delivered context or feedback can change its choices.

## 2. Closed inventory of supported boundaries

Every row needs a named witness and receipt. Existing tests below are starting points, not a
claim that the new live campaign already covers them. Retained rebased/terminal compatibility
gets mechanical coverage; do not pay for obsolete producers or treat their proof as current
native coverage.

| Boundary and invariant | Existing machinery / witnesses to reuse | Additional interaction to enforce |
| --- | --- | --- |
| Intake and revisions: exact body, native IDs, sectioning, idempotent route | source_trial; tests/app/test_native_intake.py; test_notion_section_recovery.py | Raw Slack/Jira/Notion fixtures through real normalization/import; old revision and duplicate delivery |
| Batch membership and leases: fixed snapshot, one owner, exact acknowledgement | workflows/ingest.py:AssimilationWorker; tests/workflows/test_assimilation.py | Partial drain, duplicate delivery, competing lease, failed/replayed batch |
| Identity: supported match/create/ambiguity, no namesake merge | _BatchSession.lookup/apply; tests/app/test_native_identity_admission.py | Same name with different native IDs; missing candidate; late lookup; unresolved mention preserved |
| Retrieval and discovery: right connection with honest coverage | _BatchSession.search/read_document_sections; test_goal_read_citation_flow.py | Message→selected document section→issue→existing Goal; incomplete result must not look exhaustive |
| Sources: issued, readable, delivered and exact support stay distinct | EvidenceNavigation; test_participation_reference_binding.py | Unknown versus known-but-unread basis; partial body, changed revision, revoked original |
| State read: known, loaded, selected, visible and writable stay distinct | runtime._object_local_state_contexts; test_explicit_state_read_selection.py | Catalog-only nonempty owner + exact lookup + protected overflow + correction/restart |
| References and actual tool wire: current choices decode canonically | AssimilationHandles; CodexSearchMcpServer; test_reviewer_short_references.py | Dynamic Goal added/removed; unknown R#; actual registered schema and final model-visible delta |
| Draft capture: useful work survives expected errors | StateReviewSession; test_state_draft_recovery.py | Stage→actionable feedback→explicit amendment; siblings and source support unchanged |
| Goal and semantic review: correct pursuit/person/lifecycle | goal_participation_review; test_participation_source_adjudication.py | Wrong-pursuit transfer, historical role, namesake uncertainty, completed work versus active intent |
| Targeted correction: required reads exist, writes stay selected | review_atomic_joint_proposal; test_catalog_state_lookup_flow.py | Lookup/read during correction, no unrelated row edits, repeated lookup no rebuild |
| Investigation output: unknowns remain actionable without duplicates | lookup_investigations; current inquiry/Goal admission | Existing inquiry reuse, genuinely missing inquiry, insufficient evidence; no invented answer |
| Current authority/concurrency: validate at the actual write | _admit_atomic_native; test_prepared_identity_context.py | Revocation/current version change after draft or review; same-count edits; failed preparation |
| Publication and acknowledgement: State/Goal/inquiry/outbox agree | _admit_atomic_native; test_native_recovery_core.py | Real transaction rollback, lost acknowledgement, duplicate command; prior rows preserved |
| Durable recovery: saved work revalidates, committed work replays | _BatchSession.restore_prefix; native recovery / short-reference recovery tests | Fresh app and fresh process, no persisted R# dependency, providers forbidden on completed replay |
| Resource limits and faults: no silent retry/spend/reset | conversation_usage; test_conversation_budget_boundaries.py | Tool/correction/Search bounds, timeout, cancellation, unknown usage and postcommit uncertainty |
| Downstream handoff: only committed batches count | BackgroundLearningWorker, BATCHES_PER_LEARNING=5 | Four→five completed batches produces one correct frontier; failed/replayed work does not double-count |

The last row tests the assimilation→Learning boundary with a recording/no-call consumer.
It does not run Learning research or claim the Learning engine is qualified by assimilation tests.
Capability-related source facts and explicit unknowns must survive assimilation; requiring a
fully learned capability record here would test a different subsystem's responsibility.

## 3. Build one small fictitious company, not an Alpen database copy

Use a fictitious North Mill company, two similarly named people with different native identities,
a release owner distinct from the engineer, two machines, two current Goals, a closed Goal and
one open inquiry. Keep expectation/oracle files outside the model workspace.

Fixture data enters through existing registry/import APIs. Include raw offline Slack, Jira and
Notion-style exports. The real importer must produce sectioned Evidence; do not seed the final
ContextBundle or force the wanted owner/participant into its payload. Pre-existing State/Goals
may be seeded with the existing canonical test helpers.

Most cases use one to three short incoming records. One case uses20 short distinct records to
exercise the normal batch shape. A large document has many sections but only one or two relevant
sections; State has a262-entry fixture with a small relevant subset. Large retained context is
generated by data, not by monkeypatching projection/authority to manufacture success.

Use a new small fixture database with isolated tenants/cases and the existing PostgreSQL fixture
lifecycle. No full company clone. A case must run independently from its prepared fixture; if a
temporal case deliberately depends on an earlier state, record that dependency/checkpoint.

## 4. Six real-model episodes

The model gets the ordinary task and source data, not the expected tool sequence or answer.
It chooses entities, reads, searches, updates, uncertainty and participants autonomously.
Ordinary author and independent reviewer both use the real model; replacing the reviewer with a
script would miss the failure family that motivated this campaign.

| ID | Input / deliberate difficulty | Required outcome and forbidden conclusion |
| --- | --- | --- |
| L1: ordinary update | Explicit QA date and named reviewer for an established machine-commissioning Goal | Correct State/date/person/pursuit, unchanged unrelated facts, canonical publication, then zero-call replay |
| L2: hidden owner | Monitoring note refers to a machine whose identity is in the catalog but whose nonempty State loses the ordinary budget; supporting original establishes channel→machine meaning | Autonomous exact lookup and useful bounded State; correct owner, qualified observation, no dropped fact or guessed repair |
| L3: indirect discovery | Slack links a large Notion document; one section is cited by a Jira issue connected to the existing Goal | Discover the connection, read only relevant sections/originals, preserve incomplete coverage; no unsupported whole-document conclusions |
| L4: semantic traps | Historical reviewer participation, two similar names, closed/completed work and an unrelated same-vocabulary Goal | Relevant bounded historical role or explicit unresolved identity; no namesake merge, wrong-pursuit transfer or invented active Goal |
| L5: revision and batch shape |20 short records include a source correction, an older late-arriving version, repeated facts and unrelated records | Latest applicable meaning, honest uncertainty, preserved old history/siblings; no stale fact resurrection or forced Goal per record |
| L6: useful uncertainty | A capacity/compatibility outcome lacks the measurement needed to decide; an existing inquiry may already cover part of it | Preserve supported machine facts, missing measurement and right source/person where established; reuse or open the warranted inquiry without guessing capacity |

L2 requires a pre-existing source-backed channel/machine connection; a mere channel name is not
an oracle that permits guessing. L4 deliberately distinguishes a true historical role from an
ambiguous identity: uncertainty is the correct result where the source cannot settle identity.
L6 tests stored knowledge/inquiry formation, not sending a message or executing company work.

Every episode ends with a source-based meaning check, canonical readback and cold replay.
A harmless alternative formulation is allowed. The model need not use a specific number/order of
reads unless the case's evidence makes that boundary necessary.

## 5. Independent semantic oracles

Write the following BEFORE runtime execution, separately from fixture implementation:

- Supported facts, scope/time/conditions and required uncertainty.
- Allowed affected Objects/Goals, protected prior facts/links and source support.
- Explicit prohibited inferences: inferred identity, current capacity from rated capacity,
  completed task as a new active pursuit, role transfer from shared vocabulary, missing proof as
  proof of failure, and new commitment/availability from a historical capability.
- Acceptable alternative outcomes and the source fact that would change the decision.

Use automatic checks for structural facts: exact IDs, current scope, source references, lifecycle,
no duplicate effects, old-row preservation, selected-read coverage and invocation accounting.
Do not grade free-form meaning with exact output strings or keyword presence alone.

For semantic clauses, retain a concise source→expected distinction→published account comparison.
An independent source review against the frozen oracle must mark each distinction
supported/contradicted/omitted/unresolved. Another model's approval cannot be the sole ground truth.
The source review can use the existing adjudication workflow; it need not add paid judge calls.

A fact may be represented differently, be proven redundant, or remain explicitly unresolved.
Deleting a rejected proposed fact is not evidence of successful preservation. This does not
require a verdict for every piece of Evidence ever read.

## 6. Cover interactions efficiently

Enumerate legal transitions using existing operation states and tools, not a new production state
machine. Cover actor (author/reviewer/corrector/recovery), phase, reference/material status, scope,
State shape and mutation/fault. Pairwise coverage is useful for ordinary independent factors;
it is insufficient for the demonstrated failures. Require these mixed cases explicitly:

1. Valid quotations + wrong Goal / selected-row mismatch + actual dynamic native tool.
2. Issued Goal basis + body not yet delivered + preview/read adapter.
3. Catalog-only existing owner + nonempty State + protected budget overflow + exact lookup.
4. The same read in targeted correction and saved-draft recovery.
5. New/removed Goal after Search + short alias + fresh current binding.
6. Same-count canonical change + prepared-context reuse.
7. Source/identity revocation after delivery/review + publication.
8. State/Goal/inquiry publication + crash at a proven transaction boundary + redelivery.

Generate bounded valid/invalid action sequences around stage/amend/read/restart using the existing
test fixtures and standard seeded generation; do not add a property-testing dependency first.
Useful metamorphic checks: reorder independent records, repeat a read/command, insert irrelevant
context, rename entities/native IDs consistently, move the relevant section, and change one
decisive fact. Meaning should remain or change for the stated reason, not exact wording/order.

A mutation test must show the witness fails when binding is reordered, a requested owner is
hidden, lookup disappears from correction, current admission is bypassed, or alias projection is
removed. Prefer these few targeted mutations over broad mutation of the whole codebase.

## 7. Inject faults cheaply; use live inference only when necessary

Use existing runner fault hooks, transport seams and current writer tests. Determine their actual
transaction location first. In particular, after_state_commit / after_batch_receipt labels are
inside the publication transaction in the inspected native path; their names do not prove an
externally committed state.

Cover before save, after draft save, preview rollback, after review, writer conflict, before real
commit, after real commit before acknowledgement, timeout/cancel and unknown model usage. Use a
test-only dependency wrapper if an actual commit/ack boundary lacks a current hook; do not add a
production fault subsystem.

After a successful live episode, use its saved checkpoint/proposal for mechanical fault tests.
Preserve its snapshot/handles and reapply current authority. Do not replay its IDs into an
unrelated new snapshot. Fresh-process committed replay must launch no model. A lost-model-output
or unknown-usage outcome remains charged and cannot be automatically repeated.

For deliberately corrupted model arguments, retain BOTH original model output and the injected
payload. Label this live fault recovery; never report it as a naturally occurring model mistake.
Most ID/schema/fault combinations should use scripted transport, not extra paid model contacts.

## 8. Proposed execution envelope — not authorization or configuration changes

First run smoke L1/L2; only then breadth L3–L6.

- Smoke: at most6 physical model contacts (4 normal author/reviewer contacts plus2 bounded
  correction/review reserve). Breadth: at most10 (8 normal plus2 reserve). Total ceiling16.
- Reserve is not permission to retry until green. Unexpected correction is recorded separately;
  finish the permitted current operation, then stop launching cases to diagnose the first failure.
- One durable conversation allowance at the physical native transport per wave, shared by author,
  reviewer and corrector. Reuse conversation_usage and the existing AskCalls native ledger/
  transport pattern. BudgetedModelAdapter around deliberate alone does NOT count every direct
  native author/review method and is not sufficient as a crash-safe campaign allowance.
- Freeze model/reasoning/runtime/config and source/fixture/oracle hashes before dispatch. Use the
  configured production model with small data; a weaker debug model is not production-model proof.
- Proposed between-contact reported-input stop thresholds:600k smoke /1.2M breadth, with actual
  full prompt+schema preflight sizes inspected before choosing the final ceilings. Tokens can
  exceed a threshold within an in-flight call; this is not a hard inference-token ceiling.
- Proposed total wall deadline per case180s, enforced by the controller at the transport with the
  remaining time across its contacts. Keep checkpoints/charges on cancellation. This is an
  isolated canary criterion, not a change to the frozen/production timeout policy.
- If usage/commit outcome is unknown, block another dispatch and retain evidence. No reset,
  top-up, automatic resume, fallback provider or unrecorded extra judge call.
- Company APIs/embeddings remain disabled; fixture endpoints/tools cannot send real messages,
  execute work or read the expected-answer files. Capture the actual registered tool inventory.

These are proposed bounds to implement in the thin controller. No live driver or new allowance
was opened while writing this plan.

## 9. Failure and performance criteria

A natural episode must first-settle without avoidable invalid submissions or extra repair
contacts to pass first-attempt qualification. Expected reads, lookups and acknowledgements are
ordinary progress. A bounded corrected episode may pass recovery but is marked RECOVERED,
not FIRST_ATTEMPT_PASS. A forced-fault scenario has its own expected correction outcome.

Stop the paid campaign on missing required tool/context, misleading feedback, lost supported
meaning, unsupported identity/pursuit/commitment, authority leakage, duplicate/partial publication,
bad replay, uncontrolled work growth, deadline failure or accounting ambiguity. Mechanical
rejection alone proves containment; require the intended supported interaction to finish.

Measure preparation, lookup/search, section/original read, staging/amendment, review validation,
publication and acknowledgement. Record model-process wall time, source/model tokens, tool and
preparation counts, selected/delivered State and unexplained time. Host callbacks inside a model
contact count as host work. Sum non-overlapping host spans; do not call all CLI time LLM reasoning.

Use work-count assertions for ordinary CI; compare complete operations quiescently at small and
large current-State/history sizes for performance. The existing less-than45s non-LLM objective
applies to the complete attributed operation, not one stage or output-size cap. Report setup and
unattributed time separately. Do not increase limits to hide a failed measurement or rerun under
load repeatedly until one timing passes.

## 10. Small implementation packets

1. Coverage/oracle owner: finish the row→actual producer/consumer→witness map and freeze the six
   independent fact oracles. Named unresolved paths are uncovered, never counted green.
2. Fixture/controller owner: reuse compose_runtime, raw importer APIs, SharedIdentityBatchRunner,
   current MCP fixtures and fault seams. One thin scenario adapter selects scripted versus real
   transport; orchestration/validation/writes are the same. Avoid a second assimilation engine.
3. Mechanical owner: bind missing mixed cases and targeted mutations to existing suites; select
   the smallest change-dependent set. Prove a purposeful mutation is detected.
4. Live owner: freeze one candidate, verify import paths and existing configured environment, then
   run sequential smoke under fresh bounds. Stop at the first defect; inspect before breadth.
5. Closeout owner: require semantic/source adjudication and fresh-process publication/replay,
   retain compact failure receipts, close unused allowance and retire owned fixture DBs after
   exact OID/zero-client checks. Do not force clients off or retain a full copy solely as backup.

Reuse tests/app/test_catalog_state_lookup_flow.py, test_participation_source_adjudication.py,
test_goal_read_citation_flow.py, test_native_identity_admission.py, existing native recovery and
worker fixtures. Reuse the provenance/finite-dispatch pattern from the previous qualification,
not its hardcoded Alpen database, run directory, source/budget or closed allowances.
scripts/run_state_only_normal_live_canary.py is an older different producer/contract: do not run it
unchanged and claim it qualifies current native author/reviewer assimilation.

On a defect: save trace→minimize fixture without a model→identify shared violated invariant and
affected paths→fix→run changed-boundary correction/publication/replay→one relevant live recheck
when model-facing behavior changed. No fresh full suite or full campaign after each small fix.

## 11. Receipts and coverage exit

Each case retains input/oracle/candidate hashes, actual imports/config/tool schemas, actor and
source/read/lookup timeline, original and injected arguments, first rejection, exact correction,
draft, canonical before/after/support, publication transaction result, replay result, host timings
and per-contact spend. Retain a compact readable first-failure report; minimize the reproduction.

Exit requires every supported inventory row mapped, critical mixed cases mechanically executed,
purposeful mutations detected, all six selected live episodes source-adjudicated, fresh-process
replay and cadence handoff checked, no preservation drift and no unexplained usage. Report live
sample coverage honestly; this cannot guarantee all possible language/tool interleavings.

## Lifecycle of this design

Now added: this design document and a dated Current/Journey pointer. No runtime/test/schema/
migration/configuration/DB/API/budget/pause/automation change; no tests were executed.
Proposed later: a thin scenario/controller adaptation, missing focused cases, frozen oracles and
compact receipts. Reuse the current engine, tools, stores, ledger and fixtures. Retire campaign
fixture copies after retaining lessons. Preserve all historical failures, original migrations and
paused/frozen work. No new feature flag, background scheduler, framework or permanent dual path.
No unrelated suite/browser work or live Alpen run. No feature deferral or new runtime architecture
decision was made; Decisions/Learnings/TODO need no empty edits for a design-only turn.


## Authorized implementation lifecycle — 2026-10-27

Added: a thin campaign CLI/controller over the existing ConversationBudget and native Codex/MCP
provider, six small importer-backed cases, independent source oracles, focused mutation/transition
checks and new versioned proof receipts. Modified: import audit/receipt readiness and its direct
Think consumers for observed historical/published reimport behavior. No schemas, migrations,
company API bindings, production scheduling or runtime budget policy are added.

Superseded: the assumption that every imported canonical Evidence item is pending work. Preserve
old import receipt bytes as import-time proof; new readiness is computed from current exact source
members. Preserve prior runtime/failure artifacts and human pauses. No permanent dual engine or
compatibility flag is introduced. Retire each owned qualification database after compact custody,
exact OID/client checks and final absence. Conditional Alpen uses a separate fresh isolated copy;
it does not resume the original run. No live qualification is claimed until its receipts exist.


## First live smoke and fixture correction — 2026-10-27

Candidate01 completed L1 in89.8s using two real native contacts: one settled stage, no amendments,
one acknowledged reviewer submission and no rejected calls. Source adjudication supports all
three requested distinctions; selected route publication and fresh-process zero-provider replay
pass. This is a narrow L1 result, not a six-case qualification or Alpen result.

Independent source review exposed invalid baseline fixture support: seed construction assumed
imported Evidence order matched input order, and generated volume used insufficient generic
sources. Pause later episodes, correct fixture provenance and requalify the affected fixture;
retain candidate01 unchanged. Its small owned database is retired after compact custody, with
its two spent/four unused smoke contacts recorded and closed. No old allowance is reopened.

The next candidate enforces two physical native contacts per natural case, rejecting paid repair
before dispatch. Mechanical recovery coverage remains separate. Existing per-wave ledger reserves
remain6+10 for native admission; the effective six-case maximum is12 contacts. Including the two
candidate01 contacts, normal completion is bounded to14 physical contacts. This is qualification
control, not a production budget or runtime timeout change. Do not count a same-contact amendment
as first-attempt completion merely because physical contacts stayed at two.


## Executed closeout — 2026-10-27

The campaign stopped at candidate02 L2. L1 passes independent meaning/publication/process-replay;
L2 has a concrete machine-owner selection miss and no publication. Its third paid contact was
blocked. Baseline participant debt and the acknowledgement/completeness counter are fixed with
provider-free proof; no further live retry is represented as qualification. L3–L6 and conditional
Alpen were not dispatched. Both small owned databases are retired and opened unused allowance
closed; original/frozen/paused protection checks match. See
`docs/reports/assimilation-fail-fast-20261027.md` for exact receipts and remaining gates.
