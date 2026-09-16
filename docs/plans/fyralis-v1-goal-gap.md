# Goal gap implementation plan

Status: implemented and bounded qualification completed on 2026-09-16 following the user’s “Go for it”.
See [implementation and proof](../reports/goal-gap-implementation-20260916.md) for exact results,
preserved failures and limits.
The approved scope includes the bounded 24-physical-call qualification campaign. Deployment and
changes to existing company databases remain outside this isolated implementation. The pre-gap
candidate is preserved under artifacts/goal-gap-baseline-20260916-01.

## Outcome and scope

A person or source establishes a Goal through the existing declared-Goal paths. The backend then
maintains an authorized, cited explanation of remaining conditions, consequential unknowns and
supported constraints relative to that exact GoalVersion. The explanation has assessment times,
freshness, history and a small set of material supporting inquiries. New relevant information,
explicit refreshes and justified time boundaries can cause reassessment. A future UI can read this
through an authenticated API without implementing its own reconstruction logic.

This plan covers the backend from declaration/source ingestion through automatic refresh, inquiry
evolution, read release and recovery. UI rendering, automatic messages to people, action execution,
and production deployment are separate delivery surfaces. Human clarification is supported as a
readable question and authenticated submitted response; it does not require outbound messaging.

## Verified starting point

Use the existing isolated `/Users/rachinkalakheti/Documents/ChatGPT/fyralis-goal-layer` candidate
on `codex/goal-layer`, based on local main `17783168`. Preserve its uncommitted implementation and
immutable receipts before further edits. Do not start from main and silently omit the Goal additions.

- `app.goal_declarations.create` and the ASGI declaration adapter already accept authenticated
  explicit intent, without a model call.
- `QuestionAnsweringService.ask` already selects Goals, supplies history, invokes Search and
  releases cited answers after current access/coverage checks.
- Goal versions and question runs are durable. A generic persistent Question/AnswerRevision
  dependency system is not implemented.
- Investigations hold unresolved work with progress, resolution, rejection and expiration. They
  are suitable for supporting uncertainties, not a permanent Goal root.
- QUESTION mode currently permits Search/Answer/Abstain, not Investigation writes. Supporting
  inquiry admission from a refresh requires a narrow explicit addition.
- Background Learning remains independent at five completed batches. Gap refresh does not change
  its cadence or make ingestion wait for either worker.

Relevant baseline records: `fyralis-v1-goal-layer.md`, the Goal declaration report, current.md and
Goal decisions in decisions.md. Earlier test counts are historical; none qualify this new feature.

## Core contracts

1. Goal intent and gap assessment have separate authority. Gap generation cannot revise, close,
   reopen or otherwise write the Goal or State. No known blocker does not establish achievement.
2. A root question has deterministic identity from tenant, GoalVersion and the `goal_gap` role.
   Keep the root outside Investigation. Render the wording relative to the actual owner/desired
   outcome, rather than assuming every owner is a company.
3. The logical root can have multiple authorized views. Never publish one privileged paragraph to
   every reader who can see the Goal. Initially isolate views by principal plus current access/policy
   fingerprint; do not optimize sharing between readers before proving equivalent visibility.
4. Facts resolve to original Evidence. Prior gaps, State and Investigation working material are
   orientation, not independent factual support. Preserve uncertainty and disagreement.
5. Preserve the complete model-visible input provenance, including uncited inputs, source/document
   revisions and supporting State/Goal/Investigation material. Revalidate access on every release.
6. A current projection points only to a successfully released assessment for the current active
   Goal head. A saved semantic terminal answer alone is not proof of successful release.
7. Record reassessment separately from textual revision. Unchanged wording can have new support,
   coverage or permissions. Failed refreshes do not make the previous explanation current.
8. Current means assessed against a stated snapshot/time and known processing coverage, not proof
   that Fyralis has observed all company information.

## Read shape

Expose one read model, without altering immutable GoalVersion records:

```text
GoalView
  goal: existing GoalVersion
  current_gap:
    root_question_id
    goal_version_id
    assessment_id
    question_run_id
    text_revision_id
    text / existing cited answer segments
    citations
    coverage_statement
    assessed_at
    as_of / Retrieval snapshot reference
    freshness: unassessed | current | stale | unavailable
    refresh_state: idle | pending | running | failed
    supporting_questions
```

When no released answer exists, `text` is absent: the API must not manufacture an explanation.
History returns paginated assessment receipts and text changes under current authorization. A fresh
check with unchanged text still creates an assessment receipt; it can reference the prior text
revision. Old assessments remain pinned to their original GoalVersion and knowledge snapshot.

## Lifecycle and cleanup inventory

| Category | Planned change |
| --- | --- |
| Add | Gap request/view/assessment contracts, refresh orchestration, narrow storage, refresh worker, authenticated read/refresh/history APIs, source-to-refresh qualification |
| Modify | Answering release provenance; Goal read composition; narrowly scoped inquiry admission; durable change notifications where existing receipts are insufficient; composition and operational command |
| Storage/migrations | New forward migrations for authorized views, assessment receipts, reverse watches, delivery/recovery bookkeeping, and later inquiry links; allocate numbers after checking the current manifest |
| Provider contracts | Versioned gap guidance and optional inquiry proposals using the existing provider/compiler path; preserve normal QA behavior |
| Configuration | Bounded refresh budget and trusted worker principal/authorization wiring; no second provider stack or generic scheduling framework |
| Preserve | Goal declarations, four Goal lifecycle operations, immutable Evidence/State/Goal history, normal QA, source normalization/identity/Search, five-batch Learning, old SQL and all proof bundles |
| Supersede | Only an evaluation-only gap wrapper when its proven behavior moves into the production service |
| Retire/delete | Experimental duplicate runtime wiring after promotion; retain evaluation scripts as reproducibility tools outside the installed package |
| Deliberately absent | Canonical Gap world entity, duplicate company metrics, percentage-complete ontology, Goal writes from synthesis, generic Question framework, automatic outbound messaging |

Temporary wrapper owner: Goal-gap implementation. Removal gate: production refresh service passes
its same core cases and package/architecture checks. No dual writer, silent fallback or indefinite
feature flag. Further graph machinery is gated by a named necessity test below, not built in advance.

## Phase 0 — Freeze baseline and executable boundaries

Snapshot current source hashes, branch/base, dirty files, Goal contract and existing receipts. Read
current local-main prompts and compatible runtime alongside the candidate; record why candidate
Goal-specific additions differ. Establish the lifecycle inventory above and a consumer map.

Freeze the read shape, root/view identity, error behavior, semantic rubric and initial bounded work:
three active linked uncertainties per root, no recursive expansion in the first executable core,
existing bounded Search/repair controls, and one root synthesis per refresh. These are initial gate
limits, revisited only with evidence. Separate refresh permission/cost authority from permission to
read a Goal or declare company intent. The host supplies trusted policies; JSON cannot choose a
principal, actor, role or privileged access scope.

Gate G0: contracts and frozen examples are reviewable; baseline artifacts remain intact. No schema,
worker or normal write-path change before the semantic core gate.

## Phase 1 — Prove a useful gap answer using selected-Goal QA

Build an evaluation-only adapter around the current answering service. Inputs: exact selected Goal,
assessment time, authorized current/historical context and explicit root question. Search must find
original material absent from the initial packet. State and prior answers remain orientation.

Output is the existing GroundedAnswer with gap-specific guidance: known unfinished conditions,
uncertain observations, supported explanations and disagreements; no recommendations or unsupported
causal conclusions. Deadlines and revised intent must not masquerade as progress. No invented success
criteria for qualitative Goals.

Freeze cases for launch, revenue, personal/team Goals, qualitative intent, maintenance periods,
conflicting sources, missing acceptance, target revision and initially undiscovered procurement.
Compare the proposed answer with ordinary selected-Goal QA before introducing persistent inquiry.

Gate G1: cited answer has demonstrated value over a generic status recap; true Search discovery is
observed; no critical access, factual or intent-authority failure. Passing scaffolding tests alone
cannot establish semantic quality. Preserve unsuccessful cases and receipts.

## Phase 2 — Add released assessment provenance and minimal persistence

Extend the single answering implementation to expose an internal successful-release receipt without
changing ordinary `ask()` behavior or granting it writes. It records the complete model-visible
input closure, exact versions/snapshot, current authorization check and returned GroundedAnswer.
Search expansion and prior-answer/inquiry context must contribute to this closure. On cached read,
revalidate the closure, not merely final citations. Conservatively withhold a stale/unauthorized
cached answer rather than trying to remove a few citations from already-influenced prose.

Create narrow operational records:

- Authorized view: deterministic root reference, principal/access identity, latest released
  assessment pointer, requested/completed generation, due time and worker lease/fence.
- Immutable assessment receipt: refresh command/request fingerprint, QA run reference, exact
  released answer payload, snapshot/time, support/input manifest, text revision reference and outcome.
- Reverse watches: view to consulted Evidence/source lineage, State entry, Goal, Object and later
  Investigation identifiers. These are refresh subscriptions, not new company facts.
- Delivery bookkeeping: independently claimable/acknowledged canonical change IDs. Reuse producer
  receipts where they provide durable delivery; add domain-owned change receipts only for missing
  mutation paths. Do not consume or acknowledge another workflow's single-consumer outbox.

The logical root needs no separate Question table. Assessment history is a released read receipt,
not a second Evidence/answer authority. Database uniqueness enforces command idempotency and one
current view per authorized scope. Use foreign keys/indexes for head lookup, watches and due work.

Gate G2: database create/read/history/replay, changed-command conflict, two-reader isolation,
revoked/uncited private support and historical authorization tests pass on disposable PostgreSQL.
Migrations install from empty and upgrade from the Goal baseline. No company database is migrated.

## Phase 3 — Implement refresh, publication and crash recovery

`GoalGapService.refresh(principal, goal_id, command_id)` resolves the current Goal and freezes a new
refresh request once. The fingerprint includes expected GoalVersion, prior assessment, assessment
clock, Retrieval snapshot, input/question revisions and prompt/schema/runtime versions. An exact
retry resumes that request; a genuinely fresh assessment uses a new command and question run ID.

Execution: claim with a short lease/fencing transaction; gather/release authorized context; perform
Search and synthesis outside database locks; run final release checks; store the assessment and
advance the view atomically only if the current Goal head/status, view predecessor and captured
generation still match. New changes during the call must remain pending. A useful older result can
be retained as history but cannot overwrite a newer current view or clear newer dirty work.

Faults after model completion resume journaled work without reinterpreting the same accepted result.
Completed exact retries use no new model call. Indeterminate in-flight provider execution is marked
explicitly; do not claim exactly-once external inference or blindly repeat an uncertain call.

Semantic materiality governs text history, not whether to record assessment/access changes. An
unchanged result may reuse its text revision while updating fresh provenance. Failed refreshes retain
readable prior history only with stale/failed status, subject to current access checks.

Gate G3: injection before/after provider completion, release, assessment write and pointer update;
duplicate commands; expired leases; concurrent refresh; new input during work; GV1 finishing after GV2;
closure/reopen during work; and access drift all behave correctly. No inference under SQL locks.

## Phase 4 — Expose the complete backend API

Add a thin ASGI adapter using the declaration adapter's trusted authentication convention:

- `GET /goals/{goal_id}`: Goal view including the current authorized gap status/answer.
- `GET /goals/{goal_id}/gap`: same gap view without the Goal envelope.
- `GET /goals/{goal_id}/gap/history`: paginated authorized assessment/text history.
- `POST /goals/{goal_id}/gap/refresh`: command ID; enqueue/coalesce work and return a durable refresh
  ID/status. Reading and polling do not implicitly charge an inference call.
- `GET /goals/{goal_id}/gap/refreshes/{refresh_id}`: authorized progress/result/recovery status.

Expose the corresponding service methods through `compose_runtime`; bind authenticated policy and
principals server-side. Keep declaration HTTP behavior unchanged: creating intent commits even if
the gap has not been assessed. A new view returns `unassessed/pending`, never fabricated initial text.

Gate G4: real ASGI -> service -> PostgreSQL -> stubbed bounded provider -> released view/history,
including authentication, command replay, denial, body validation and safe error handling. No UI needed.

## Phase 5 — Add progressive supporting inquiries

Root synthesis may propose only consequential unresolved questions, with materiality, resolution
need and exact allowed Object/Evidence references. The application orchestrator separately admits
these proposals through existing Investigation rules and its own narrow inquiry capability. Do not
grant QA State or Goal write access to obtain Investigation tools.

Look up existing Investigations first; lexical similarity proposes candidates, not semantic equality.
Reuse only when owner/scope/condition/temporal meaning and permissions fit. Persist a root-to-inquiry
link, why it matters, and the exact inquiry progress revision used. Keep the existing resolve/reject/
expiry lifecycle. Removing one root link does not retire an inquiry used by another root. Resolved
prerequisites may remain dependency watches when future correction would matter.

A rejected inquiry proposal must not discard an otherwise valid released root answer. Journal
admission so replay cannot turn the same rejected proposal into an accepted one. Inquiry progress
triggers root reassessment; its working text is never promoted to original factual evidence.

Gate G5: progressive precision beats repeated generic questioning; duplicate/reworded proposals are
controlled; hidden inquiries stay hidden; resolution, correction, expiry and Goal revision refresh
only affected roots. Compare output quality and total physical-call cost against root-only refresh.

## Phase 6 — Add targeted automatic refresh

One independent worker consumes durable changes and maintains views. Normal ingestion does not wait
for it. Route changes through indexed reverse watches, including Goal owner/grounded Objects so
previously unknown blockers on those Objects can be discovered. Do not restrict discovery to Evidence
that supported the previous answer.

Cover Goal changes, observed and synthesized State changes, support-only changes, relevant newly
bound Evidence, source correction/revision, processing completion, Investigation progress and Object
binding/merge changes. Inspect existing producer receipts first; fill only real delivery gaps with
small domain-owned transactionally written change receipts. Earlier components must not import Goal
or Gap merely to announce their own change. ACL changes always revalidate at read release; add
notifications where the host supplies them, without treating a missing callback as authorization.

The downstream router claims exact event IDs, joins watched canonical IDs, increments affected view
generations and acknowledges delivery in one transaction. Filter routing by the view's authorized scope: a private
event must not make a public view visibly stale merely by existing. Hidden delivery counters/reasons
remain internal; public freshness reflects authorized changes and processing coverage. Never treat
`MAX(sequence)` as a universal
commit watermark: a lower allocated sequence can commit later. Exact deliveries plus lease/retry
avoid this omission. Duplicate changes coalesce into one pending view; record enough trigger lineage
to explain reassessment without retaining an unbounded event list per model call.

Root bootstrap is idempotent and covers both user-created and source-derived Goals, as well as Goals
already present at worker activation. Use bounded current-head enumeration, not historical `active`
versions. Compute automatically only for explicitly registered trusted worker/read scopes; do not
fan out to every possible user. Fresh user scopes can request their own view.

Add per-tenant work/call limits, bounded concurrency and fair selection. Budget exhaustion leaves
honest pending/stale status. Use existing workflow leases and provider accounting patterns, not an
external queue platform. No idle or unrelated change should invoke the model. Learning remains on
its independent five-batch cadence.

Gate G6: no lost event after crash/late commit; duplicate delivery; multiple workers; bounded fan-out;
large unrelated volumes; source events which produce no State change but alter gap-relevant Evidence;
and an unexpected blocker absent from the previous question set. Inspect actual query plans at a
frozen representative scale and measure calls per relevant batch and per unchanged assessment.

## Phase 7 — Time, lifecycle and human clarification

Pin the assessment clock. A justified next reassessment time is a scheduling hint associated with
an assessment, never a second canonical Goal deadline. Derive it only from explicit grounded temporal
meaning; reject unsupported/past/unbounded values, preserve timezone assumptions, and leave ambiguity
as a question. Due-time work uses the same generation/lease/refresh path, not periodic model polling.
Test deadline passage with no new Evidence, missed original deadlines, maintenance periods and time
zone boundaries. Do not automatically close a Goal when a deadline passes.

Every new current active GoalVersion gets its own logical root. Close stops current refresh without
deleting history; reopen creates a new active-version assessment. Original late-achievement and
promise/forecast distinctions remain intact.

Expose material clarification questions in the read model. Add an authenticated submission service
and `POST /goals/{goal_id}/gap/clarifications` recording the answer as original Evidence, with trusted
author attribution and idempotency, then normal identity/routing/refresh. Factual clarification does
not imply organizational authority. A response that changes desired intent must use an explicit
expected-version Goal REVISE command with the existing owner declaration authorization, not alter
intent inside a gap. No automatic email/Slack sending is part of this backend.

Gate G7: response attribution, duplicate response replay, malicious/unauthorized content, contradiction
and revised success criteria; no silent Goal mutation from factual inquiry processing.

## Phase 8 — Dependency propagation only after a necessity gate

Test the concrete case: permission to begin integration changes a schedule question, which changes
the root. First determine whether bounded root reassessment plus existing inquiry progress handles
it accurately and economically. Do not introduce a graph because the document draws one.

If persistence of dependent inquiries is needed to pass that case, add only sparse root/inquiry
links carrying exact consumed progress/assessment revisions and a semantic dependency reason. Reject
cycles; bound depth, fan-out and active count; use the same durable work queue. Mark affected
assessments stale before processing, recompute prerequisites before dependents, and keep unresolved
status if the work budget is exhausted. A changed prerequisite cannot leave a dependent marked fresh.
Do not build a generic graph engine, copy State, or trust child answer text as Evidence.

Gate G8: the prerequisite-change case plus cycles, diamond fan-out, shared inquiries, partial failure,
access revocation and replay. Adopt edges only if the simpler bounded solution fails its named
correctness/cost gate. Either result closes the requirement with evidence, rather than leaving an
unnecessary framework partially implemented.

## Phase 9 — End-to-end qualification and operational closeout

Provider-free: focused semantic contracts, PostgreSQL migration/storage, routing/fault/concurrency,
real HTTP integration, original Goal/QA/State nonregression, lint/types/contracts/architecture/package
checks. Run the complete repository suite on the final candidate, preserving its source manifest.

Live semantic qualification is a separate finite execution gate within the now-authorized plan.
Before running, freeze cases, exact model/settings, latest-main and candidate prompt/runtime hashes,
rendered request/schema receipts, expected distinctions and physical-call ceiling. Proposed first
ceiling: 24 total physical calls, including failures/repairs; reserve calls for the full story. Stop
on a critical failure or exhausted budget and preserve the receipts. A resumed campaign gets an
explicit new budget rather than silently extending this one.

The full story must exercise:

1. Real source normalization -> automatic identity/binding -> Assimilation; no manually prebound gold.
2. Source-derived Goal and direct authenticated Goal creation.
3. Initial gap whose correctness depends on actual Search over initially omitted material.
4. Admission/reuse of a material supporting inquiry.
5. New evidence which changes an answer, plus an unexpected blocker outside prior questions.
6. Transactional dirty delivery -> automatic refresh -> cited authorized read.
7. Source correction and changed Goal intent, preserving historical answers and independent promises.
8. Two-reader isolation, withheld/revoked support, interrupted refresh and exact completed replay.
9. Deadline-only change and human clarification through the backend boundary.

Record semantic quality, reliability, cost and latency separately. The screen is bounded proof, not
universal accuracy or production qualification. Measure full run cost, including discovery, supporting
inquiry work, unchanged assessments, failed attempts and repairs.

Closeout: update current.md and journey.md with the actual position, decisions.md for material
choices, learnings.md for demonstrated lessons, and todo.md only for explicit agreed deferrals.
Inventory all producers/consumers: Goal readers/writers, source/identity workflows, State/Learning,
Investigation admission, answering/release, provider schemas, composition, CLI/API, migrations,
contracts, evaluation and docs. Remove temporary runtime wiring; preserve historical artifacts.
Enable the worker only for a deliberately selected qualification/rollout scope after its gates pass.
Rollback stops worker claims and leaves canonical Goal creation/QA and all history usable. No broad
backfill, original database migration or production activation is implied by plan completion.

## Parallel execution plan

Root/integrator owns frozen contracts, composition, lifecycle inventory, cross-component routing,
review and final proof. Once G1 passes, three independent workstreams can run concurrently:

- Storage/recovery: assessment/view/watch/delivery schema, idempotency, leases, generation fencing,
  migrations, failure/concurrency tests.
- Answering/inquiry: cited synthesis, full input manifest, versioned provider contract, bounded
  proposals, separate trusted inquiry admission and semantic fixtures.
- API/independent verification: ASGI reads/refresh/history/clarification, authentication/permission
  boundaries, independent privacy tests and source-to-refresh harness.

Freeze shared contracts before delegation; assign file ownership. Integrate persistence with the
proven answering core before parallelizing router/timer and inquiry dependency work. Final end-to-end
qualification runs against one frozen combined candidate; parallel partial passes are not sufficient.
