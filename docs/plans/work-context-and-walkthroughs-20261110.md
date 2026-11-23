# Contextual company learning and plant-pilot implementation plan

Date: 2026-11-10. Status: P1–P6 implementation and native qualification complete;
real-model learning/read, cold proof and independent value review complete for one synthetic case.
The two observed precision findings have prompt-policy and provider-free regression fixes;
autonomous accuracy of the revised prompts and practitioner/production quality are unqualified.
The [ten-contact real-model check](../reports/inquiry-precision-live-20261110.md) passes procedure
provenance and useful gain, but still fails incident-scope prevention before explicit correction.
P7 requires the selected plant environment, sources and participants.
Branch: `codex/learning-from-people-20261109`.
Starting revision: `61d671b4` (clean before this planning work).

Follow-on implementation: [inquiry precision policy, lifecycle and executed gate](../reports/inquiry-precision-20261110.md).

This extends the implemented [human inquiry loop](learning-from-people-implementation-20261109.md)
and follows the [source review](../reports/plant-pilot-foundations-review-20261110.md).
It applies to digital companies and manufacturing. Plant objects, terminology and capture channels
are deployment inputs; no manufacturing-specific semantic engine is proposed.

## 1. Result and first complete slice

An employee selects an authorized company/process context, explains real work, receives a useful
follow-up, corrects the account and sees what changed. Another permitted employee can use that
understanding in a situation review or handover. A consequential next step uses the existing
decision, expectation or inquiry-follow-up path.

The first complete slice is:

> No prior State or Goal → one artifact-free explanation → native observed State from that original
> → a worthwhile ordinary inquiry → saved reply/correction → same inquiry reconsidered
> → another reader's cited, context-specific account → restart replay.

Trusted company/Person identities and permissions may exist initially. Company beliefs, intended
missing facts, recipient choice and conclusions must not be fabricated as setup.

Prove this core before adding the new read projection, contact adaptations or optional media.
The existing employee panel and native Ask are sufficient to demonstrate the core's value.

## 2. Architecture and reuse

| Owner | Continue using it for |
| --- | --- |
| Source onboarding, raw custody and Evidence | Originals, exact revisions, source metadata and access. |
| Objects, aliases, source references and State | Company identity, equipment/process relationships, observed versus synthesized meaning and history. |
| Scientific Learning and canonical investigations | Selecting questions, searching, interpreting replies, inquiry matching and evolving understanding. |
| HumanInquiryService and HumanInquiryWorker | Save-first reports, issued replies, targeted review and processing recovery. |
| CapabilityDefinition and episodes | Descriptive operating knowledge, conditions, exclusions, steps, handoffs and actual-case limits. |
| Existing Ask, receipts and original readers | Explicit interpretation, citations, saved-answer recovery and current authorization. |
| Reviewed workflow teaching, Decisions, Requests, Work and Goal Outcomes | Their actual existing review, authority, execution and outcome scopes when selected and installed. |

Add context and small product surfaces to these owners. Keep human explanation distinct from an
approved executable method. Neither a report nor a question grants spending or execution authority.

No new interview database, semantic agent, SOP catalog, graph database, generic job framework,
calendar service or general experiment subsystem is required for this slice.

## 3. Delivery order

| Stage | Deliverable | Dependency | Completion evidence |
| --- | --- | --- | --- |
| P0 | Pin branch and add first failing native regressions | Current source review | Exact current paths/proof inventory; relevant failures reproduced. |
| P1 | Typed contextual reports and exact corrections | P0 | Multi-scope save, original/replay compatibility and correction succeed with models unavailable. |
| P2 | Sparse-input walkthrough and same-inquiry continuation | P1 | Native core plus separately authorized bounded semantic value gate. |
| P3 | Work-centered understanding view and context-aware reading | P2 core/value gate | Useful authorized read, source disclosure, correction and reader recovery. |
| P4 | Chosen contact policy and inquiry-quality refinements | P2; P3 for presentation | Eligibility/attention behavior and successful permitted interactions. |
| P5 | Existing decision/outcome paths exposed in context | P3 | A real Goal outcome path and a no-Goal observation path retain their distinct contracts. |
| P6 | Verified team composition and exact release qualification | P1–P5 selected scope | Same installed build supports save, bounded processing and permitted reads/Ask. |
| P7 | Named plant data, people and deployment gates | P6; selected adapter only | Prospective employee value, actual source/device operation and recovery proof. |

The branch already has a usable baseline UI and native services. Do not make unrelated newer
Work/UI imports a prerequisite. Where an actual dependency requires an incoming fix, inventory its
independent implementation/assertions and run the existing consolidation preservation gates.
The original worktrees and deliberately unpromoted Work changes remain intact.

## 4. P0 — Pin and reproduce the exact gaps

Record the branch SHA, dirty state, prompt/runtime/provider profile and selected native proof.
Reuse matching proof for unchanged behavior. Check all planned existing test targets actually exist.

Inventory these observed boundaries. Start with the first failing native save regression;
add each remaining regression immediately before its implementation stage:

1. A no-Goal report cannot choose among multiple permitted reporting owners.
2. A voluntary correction lacks the exact original-evidence target available on question replies.
3. A useful explanation whose observed State belongs to a selected process is reviewed against
   that process rather than an unrelated first-64 slice of owner State.
4. A first explanation with no prior State can establish real observed State before inquiry review;
   an explanation yielding no usable anchor remains saved with an actionable status.
5. The verified team launcher cannot currently compose model-backed processing/Ask; it must retain
   its existing model-disabled default while admitting a separately explicit bounded installation.

Reuse tests in `tests/capabilities/test_human_inquiry_loop.py`,
`tests/app/test_human_requests.py`, `tests/product/test_product_human_feedback.py`,
`tests/product/test_company_operator_host.py` and their actual working fixtures.
New scenarios below are proposed coverage, not already-executed proof.

## 5. P1 — Contextual human reports

### Contract

Extend `HumanFeedbackRequest` in `app/goal_clarifications.py` with bounded optional context:

| Field | Meaning and admission |
| --- | --- |
| `owner_object_id` | Explicit reporting owner; must be in trusted reporting grants and readable now. |
| `subject_object_ids` | Up to eight unique selected process/equipment/project objects; exact current native visibility is required. |
| `occurred_at` | Optional timezone-aware time of the described event; never a guessed timestamp from vague language. |
| `related_evidence_ids` | Up to sixteen exact accessible originals for selected reading context. |
| `investigation_id` | Optional existing inquiry association, authorized through its native inputs; a lead for reconsideration, not permission to answer as an issued recipient. |
| `corrects_evidence_id` | Exact readable original of this employee's report in the same reporting scope. |

Old clients may omit the new fields. If no owner is selected, preserve the existing single-owner
behavior; multiple permitted owners require explicit selection without fabricating a Goal.
A Goal-scoped request must agree with that Goal's actual owner and current version.

Use the existing `context` field for the employee's stated walkthrough intent and reading context.
Do not introduce a second semantic mode or a stored interview plan to distinguish the entry button.

An employee can submit a differing account of another person's report as a new attributed report
with related evidence. Do not label it as that other person's amended statement.

### Save and custody

- Keep `/ask/feedback`, the existing authorizer and `append_human_report`.
- Resolve actor identity from the authenticated grant. Validate owner, objects, references,
  correction target and inquiry association before appending.
- Preserve text verbatim. Store typed context in existing Evidence attributes and event payload;
  source creation/publication time remains distinct from `occurred_at`.
- Include selected objects/originals in existing disclosure/support custody. Browser-supplied
  references confer no new read access or assertion authority.
- Commit original Evidence and the processing event atomically. No identity, Learning or Ask call
  runs inside the save transaction.
- Validate final HTTP/status/contribution payloads through their declared DTOs and frontend decoders.

### Replay compatibility

Adding defaulted model fields can change `goal_digest(request)`. Preserve exact legacy request
projection and digest for legacy-shaped requests. Context-bearing requests use a versioned
canonical projection, with its version retained in the existing attributes/payload.
Replay reads the saved version; historical receipt bytes and hashes are not rewritten.

Same command/same normalized payload returns the original receipt. A changed owner, subject,
event time, correction target or text under that command rejects with actionable feedback.
The explicitly corrected request can save under the appropriate new command without duplicates.

### Scope and UI discovery

Extend the existing human HTTP adapter with a small model-free context-options read, proposed
`GET /human-reports/context`. Return only authorized reporting owners and bounded visible subject
choices. Scope names require the same native identity access as their IDs. Reuse existing object
lookup where possible; no unfiltered plant directory is returned.

### Gate G1

Models disabled: select between two reporting owners, save a process-specific report, replay it,
reject a changed command payload, save an explicit correction, withdraw/restore source access and
recover after restart. Old-client replay still returns the same receipt. Rejected scope can be
corrected and successfully submitted with the writing preserved.

## 6. P2 — Native walkthrough and sparse-input processing

### Processing

Extend `HumanInquiryService.review_report` to use the validated report context.
After native identity/Assimilation, obtain actual affected State from the completed intake and
bounded current observed State for selected subjects/owner. Pin report-derived anchors first.
Use existing loaders and source membership; avoid a company-wide accumulated-history scan.

Reuse `HumanInquiryNeed`, `answer_evidence_id`, native inquiry matching and
`resume_investigation_id`. An explicit association to an open inquiry continues that inquiry;
a settled one is historical context, not permission to reopen or overwrite it.
An issued reply still follows `submit_answer/process_answer` and its exact recipient rules.

The first explanation must become original Evidence before its derived State is used as an anchor.
Keep the existing minimum supported-anchor requirement.

### Needs-context and recovery

Migration 106 already permits `processing_state='blocked'`; reuse it.
When completed intake produces no usable observed anchor:

- Retain the accepted report and completed intake.
- Store one small typed `needs_context` processing hold in the existing result JSON.
- Extend the result reader to distinguish that hold from the existing native completed-review
  result; historical complete rows keep their exact representation.
- Show a typed actionable status and allow an explicit contextual update/reconsideration.
- Never create fake State, repeat completed intake or poll models until something happens.

A blocked context item must not starve unrelated eligible reports. Reconsideration retains the
original report and native processing ownership. Existing unfinished/indeterminate native attempts
remain explicit recovery holds; context correction cannot reopen them or replenish allowance.

### Walkthrough experience

Add “Explain this work” to the existing contribution composer, with context selection and a prompt
for one recent real example. Do not require a file, Goal, capability or Work request.
Use existing identity-owned drafts, save receipt, contribution history and current inquiry return.
A correction is explicit and linked; preview/editing a proposed account is never a direct State edit.

### Inquiry quality

The active guide already covers useful unknowns, successful practices, uncertainty, retrieval,
correction and evidence choice. First evaluate it on the new flow. If it fails, add only concise
guidance for the evidenced gap: actual steps, decision cues, conditions, exceptions and countercases.
Keep one primary question; follow what the person actually said. No leading desired explanation,
forced recommendation or obligation to ask.

Update the active delivered prompt owner/version, render/schema assertions and proof hashes
together if wording changes. Do not add a scoring/critic service.

### Gate G2 — Required core/value gate before P3 expansion

Native authored flow: no initial State/Goal/artifacts; first report → real intake-derived State
→ ordinary question → wrong premise corrected → same-ID reconsideration → colleague's native cited
Ask → independent-process provider-blocked replay. Include no-State-change reply and needs-context
correction, plus an already-documented/no-question control.

Semantic value is separately tested with current real models before expanding the product layers.
Reuse the existing human-inquiry qualification harness/provider/usage ledger. A proposed first
canary is one full episode, at most eight contacts and 25 minutes, with an explicitly authorized
fresh allowance. The prior five-million reported-input threshold is post-inference admission
control, not an in-flight token cap. Do not infer new spend from this plan.

Do not supply the model the intended missing fact, recipient or conclusion. Keep reviewer
expectations separate. Assess the persisted inquiry, actual reply interpretation, colleague answer
and useful remaining direction, not just model prose. Reserve evaluator capacity in the finite
run; insufficient budget or an unsettled call leaves the semantic gate incomplete.

## 7. P3 — Work-centered understanding and reading

Add one small application projection and authenticated read adapter, proposed
`GET /understanding?owner_object_id=...&subject_object_id=...&since=...`.
The request has an explicit bounded time window and pagination. Validate all returned content
against one typed reading contract.

Read existing current Objects/State, relevant capability versions/episodes and canonical inquiry
views. Include exact source references and visible limits. Display:

1. What is currently understood, distinguishing reported observations and synthesized accounts.
2. Relevant operating practices, conditions, unknowns and review/freshness warnings.
3. Supported changes within the selected period.
4. Open questions, differing accounts and the next needed evidence.

This is a projection, not another authored facts store. A missing section says coverage is
incomplete; it is not filled with invented plant knowledge. Relevant adjacent subjects remain
available; the selected person or machine must not accidentally become a hard global source filter.

Reuse current Ask for explicit interpretation and save/recover the resulting cited answer through
its normal receipt. Extend `ProductAskRequest` and the native request preparation with validated
subject/period context, preserving old request digest/replay and current source authority.
A page GET performs no inference; reopening a saved account does not regenerate it.

Add the view to existing navigation and source-reading/return flows. It supplies the initial
process map, situation account and handover material without separate new dashboards.

### Gate G3

A distinct permitted employee selects the process/period, reads actual supported changes and an
inquiry, opens the original and returns without losing position/writing. A generated cited account
saves and replays without another call. Later contradiction, source withdrawal/restoration, account
switch and restart show the correct authorized account. Verify desktop and phone transitions for
this changed flow; do not launch an unrelated UI audit.

## 8. P4 — Contact timing and focused quality qualification

Add only the selected pilot's trusted contact-window configuration to the existing roster/host
policy: timezone, agreed local windows and optional review time. Keep one web delivery surface.

Separate internal inquiry publication from proactively attracting a person's attention.
Windows constrain proactive highlighting; employees can deliberately open their permitted inbox
and can submit an observation outside those windows. Existing snoozes, declines and native access
remain authoritative. Preserve `next_eligible_at` and user-set snooze time; a policy refresh cannot
shorten it. Use the existing change/eligibility path for actual window transitions.

No calendar integration, recurring message service or new notification delivery is required.
A later external channel must have its own explicit contact mandate.

Use current Learning to judge priority among available opportunities and native matching for
semantic overlap. Current responsibility/participation evidence supports recipient nomination;
historical involvement does not establish current duty, availability or authority.
Collect lightweight optional feedback such as already-known, wrong person or useful clarification
through the existing interaction/report mechanisms.

### Gate G4

Prove agreed-window behavior, overnight/timezone boundaries where configured, snooze across
restart, declined and unanswered questions, role/source change and successful permitted referral.
Timing controls must not prevent an explicitly permitted reply or become a claim that silence
disproves a report. No duplicate contact or changed grants arise from a refresh.

Quality cases cover a valuable exception, successful practice, wrong premise, historical owner,
conflicting accounts, unknown/referral and no-question outcome. Practitioner usefulness and
response burden remain a separate human gate from authored mechanical checks and model evaluation.

## 9. P5 — Existing decisions and outcomes in context

Expose only operations already installed and authorized for the selected context.
Use the current operation-availability/session contract; native services reauthorize each action.

- For an adopted Goal and accepted Next episode, link existing expectations, observations,
  evaluation and maintenance. Preserve execution, immediate effect and parent benefit separately.
- For an ordinary inquiry, “Record what happened” appends a contextual report linked to that
  inquiry's discriminating observation. Later native Learning can revise the account without a Goal.
- A descriptive practice remains descriptive. Creating/reviewing an executable method uses the
  existing workflow-authoring lifecycle only when that operation is installed and explicitly chosen.

The newer founder Work integration is human-deferred. This plan does not resume that tranche,
promote its dirty files or enable plant actions. The selected company-understanding flow and
Goal outcome path can be qualified without it.

### Gate G5

A real Goal/Next expectation takes an attributed outcome observation/correction, evaluates it and
reuses the feedback through the existing native path. A no-Goal inquiry accepts later evidence and
updates its account without constructing a Goal. Wrong/stale/unauthorized input receives feedback,
and an explicit permitted correction succeeds. No reported result is relabelled as verified causation.

## 10. P6 — One verified team release with bounded processing

The current verified team mode supports save/read but constructs NoModel profiles and rejects
model activation. Extend the existing launcher/composition deliberately; adding flags alone is
not sufficient.

1. Preserve the current provider-disabled default and existing shared session/router/access store.
2. Keep named employee save/read profiles separate from the processing identity. Saving a report
   grants neither model spend nor company execution.
3. Install one explicitly configured processing runtime for the first team's authorized source
   scope, using the current human worker, native identity/Learning providers and finite ledger.
   Do not instantiate an autonomous company learner or a fresh allowance for every employee.
4. Enable on-demand team Ask only for explicitly permitted principals under the same declared
   allowance authority; otherwise provide the typed projection and permitted saved reads.
5. Scope question preparation so recipients can read its complete original input basis.
   A broadly privileged worker must not leak private knowledge through a seemingly innocuous question.
6. Reuse existing human-report/processing authorization inputs and source-bound dispatch gate.
   Update the team configuration, preview gateway, availability contract and release verification
   together. Do not turn “company processing” into blanket Goal/Work mutation authority.
7. Bind source/frontend/schema and the chosen execution configuration to the exact installation.
   Dispatch checks proof before reservation/contact; proof never grants allowance or resumes pauses.

Affected owners include `scripts/serve_company_preview.py`, `scripts/company_host_config.py`,
`app/compose.py`, `app/goal_host.py`, `app/pilot_worker.py`, operation availability, release
verification and their existing native/session consumers.

### Gate G6

On the exact installed artifact, employee A saves a report while models are disabled/unavailable.
The authorized worker later processes it; employee B reads the revised, correctly cited account.
Show per-person isolation, denied-source restoration, processing-identity ownership, configured Ask,
budget exhaustion, provider failure and restart without duplicate effects or pause reopening.
Retain the existing hard refusal for an unconfigured model-enabled installation.

## 11. P7 — Selected plant adapters and prospective pilot

Choose one plant work area, source, recurring situation and small named roster.
Use actual equipment/process identifiers, event times, units, languages and access scopes.

Reuse current source acquisition/normalization. Add a plant-source mapping only if the chosen
records cannot follow an existing admitted route. Source replay, replacement, author identity,
permission withdrawal and actionable correction must traverse native custody into Learning.

Select voice, photo extraction, translation or durable offline submission only when the actual
workflow requires it. These are adapters to the same Evidence path. Existing transcript import
does not establish recording/transcription, and existing export ingestion is not mobile offline
submission. No unused media tables, upload queues or compatibility flags are created in earlier stages.

Before invitations, qualify the actual deployed environment: schema/migration, database plus
originals/receipts restore, named-user access, HTTPS, processing outage/recovery and support ownership.
Record source lag, queue age, failure/held status, save latency, review turnaround and cost per useful
completed loop at a representative workload. A small successful fixture does not establish scale.
Optimization claims additionally require the repository's complete-operation performance gates.

Use an initially reviewed employee pilot. Agree success criteria before observing results:
consequential new knowledge, useful follow-up direction, avoidable questions, employee effort,
colleague/hand-over usefulness and contribution to one real decision versus today's baseline.
An archived later report does not establish that a question elicited a useful employee answer.

## 12. Lifecycle, compatibility and cleanup

| Category | Added/modified | Superseded or removed | Preserved |
| --- | --- | --- | --- |
| Runtime | Context admission, anchor selection, typed hold/reconsideration, derived read and selected team composition. | Sole-owner/Goal-only scope selection as the only general reporting route; unqualified owner-wide anchor selection for contextual reports. | Native Evidence, State, Learning, inquiry matching, workers, authority, budgets and pauses. |
| Contracts | Optional report context, exact correction target, typed processing hold/read view, bounded Ask context and selected roster policy. | Unchecked dict-only additions and ambiguous processing output decoding on changed paths. | Exact legacy request projections/digests and historical native completed-review decoding. |
| Persistence | Existing Evidence attributes and human-event payload/result/state first. | No report/session/SOP truth store or dual write is introduced. | Historical SQL, reports, source originals and immutable receipts. Migration 106 already supports blocked state. |
| Migrations/indexes | None presumed for the first core; add a new forward migration only for a demonstrated required storage/query boundary. | No editing of historical migration bytes. | Existing schema manifest; any necessary new SQL updates its manifest and actual upgrade/recovery proof. |
| Product | Context selector, walkthrough entry, current work view and existing outcome entry points. | Local text-only selection as the sole reporting experience. | Existing identity-owned drafts, Ask/source return, Goals/Requests/Work and contribution history. |
| Proof/config | Existing qualification runner, source gate, public snapshots and selected native/frontend/release assertions. | Stale proof is replaced by new versioned evidence, never treated as current. | Prior failures, ledgers and historical proof bundles. |
| Documentation | Plan, current/journey, meaningful decisions/learnings and eventual qualification closeout. | No history deletion or claims that planning is implementation. | Existing explicit Work and live-run holds. |

Legacy report digest support and historical event decoding are supported receipt readers, not a
temporary dual architecture. New paths use one Evidence writer and one native Learning owner.
If implementation introduces any genuinely temporary adapter, record its owner, removal evidence
and exact cleanup gate before committing it.

Do not pull the experimental separate operating-program library into this branch. The native
capability/State representation already covers the first selected need; its separate historical
comparison did not establish added decision value.

## 13. Executable acceptance and stopping rule

For each stage: first reproduce its smallest complete failing flow, patch its actual
producers/typed consumers, then traverse successful correction, persistence and recovery.
Keep unchanged proof when it still binds the source. Do not replace successful-path proof with
rejection tests or increase unrelated test counts.

Existing entry points to reuse and extend:

- `tests/capabilities/test_human_inquiry_loop.py`
- `tests/app/test_human_requests.py`
- `tests/app/test_human_inquiry_qualification.py`
- `tests/product/test_product_human_feedback.py`
- `tests/product/test_company_operator_host.py`
- `tests/product/test_company_release.py`
- `tests/product/test_browser_session.py`
- `web/src/app/HumanQuestions.test.tsx`

New projection/context-specific cases can be added beside their actual owners. Verify their node
names before declaring a runnable command. Update all final DTO/schema consumers and the public
contract snapshot; include source-visibility, frozen-input and historical replay assertions.

After changed boundaries pass, extend `scripts/qualify_human_inquiries.py` to include the new
native/context/read/team checks and bind any newly necessary host/runner inputs in the dispatch
fingerprint. Keep proof versions and old receipts; do not rewrite an old successful artifact to
claim it tested new behavior.

`make test-human-inquiries PILOT_PYTHON=.venv/bin/python` is the existing native gate entry;
its current default output points at the earlier bundle. For this extension, retain that bundle
and invoke the same runner with a fresh versioned output:

```sh
PYTHONPATH=.:src .venv/bin/python scripts/qualify_human_inquiries.py \
  --output docs/reports/artifacts/work-context-20261110/native-proof.json
```

Use that exact new path for the selected host/dispatch configuration. Do not overwrite historical
proof merely to satisfy the default target path.

Before separately authorized paid Learning qualification, require matching `make test-learning-audit`
evidence as mandated by AGENTS.md. Run `make consolidation-check` and the affected preservation/
behavior gates when integrating or replacing their named paths; inspect witness changes rather than
refreshing hashes to silence a failure.

No application tests are required for this documentation-only plan. Future implementation closes
as requirement → affected paths → executed proof → remaining gaps, distinguishing native mechanics,
model semantics, employee usefulness and production operation.

## 14. Commit sequence and first assignment

Use reviewable commits for P1 contracts/save, P2 native walkthrough, P3 read/UI, P4 attention/quality,
P5 outcome wiring and P6 composition, with matching proof and lifecycle records at each boundary.
Keep P7 adapters as separately selected commits; exclude company source payloads, credentials and
private model transcripts from Git. Do not deploy or push merely because a stage passes.

Start with P0 and P1 only: two authorized reporting scopes, one equipment/process subject,
an original explanation and one exact correction, all through the actual HTTP/native save boundary.
Then complete P2's no-prior-State and same-inquiry value gate before expanding the product surface.


## Implementation position — 2026-11-10

The contextual native loop, typed current reading/Ask, employee contribution controls, attention
windows, existing outcome links and finite verified team composition are implemented on this
branch. The first real-model episode generated a grounded question for the correct employee and
exposed an application scope mismatch. Explicit reporting authority is now distinct from reasoning
focus, with immutable legacy-request recovery. New source-bound native/audit proof and separately
authorized continuation are required before claiming the full semantic episode. All original
receipts, pauses and closed allowances remain intact. See [actual changes, failures and proof](../reports/contextual-company-learning-20261110.md).


## Final bounded review — 2026-11-10

The separately approved eighth contact confirms worthwhile inquiry and supported knowledge gain.
It flags two precision findings: do not infer a reported occurrence’s line from the selected focus,
and do not promote a single attributed account to documented procedure. Keep these open in pilot
review; neither broad semantic reliability nor employee usefulness is established by this case.
All eight contacts are settled, all ledgers closed, cold saved reading passes and the owned study
database is retired. No further models or runtime/prompt changes were made. [Final verdict](../reports/contextual-company-learning-20261110.md#final-independent-verdict-and-cleanup--2026-11-10).
