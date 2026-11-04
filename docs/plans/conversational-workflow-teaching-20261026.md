# Conversational workflow teaching — implementation plan

**Implementation evidence — 2026-10-26:** P0–P8 paths are implemented on the preserved current
branch. G0 preceded the authoring migration; separately closed actual-model authoring cohorts
and actual-app supplier teaching/correction/reuse, onboarding and Alpen release have independent
native output-byte review. The [implementation report](../reports/conversational-workflow-teaching-20261026.md)
maps every named gate to its executed tier and remaining browser variants. Native/component
coverage is not relabelled as browser proof, and this is not an autonomous-company or production
qualification claim. The original planning text and requirements below remain historical evidence.


**Implementation update — 2026-10-26:** the latest human instruction authorizes the full plan on the current branch, parallel independent tasks and actual-app verification without company APIs. The earlier planning-only status below is historical. P0 baseline is `/tmp/fyralis-workflow-teaching-20261026-01/baseline`; G0 remains a prerequisite to durable layers. Existing pauses and closed allowances are not reopened.

## 0. Status, objective and boundaries

**2026-10-26: planned; implementation is held.** The human requests this plan and explicitly
says not to implement. Creating this document does not authorize runtime edits, migrations,
provider calls, integration connections, new grants, a scheduler or resumption of paused work.

Inspected branch: `codex/company-harness-20261023`; HEAD
`09154c36be6d7188629f214f9439816a7fdbdbcd`. Substantial tracked and untracked implementation
already exists. HEAD alone does not identify the current implementation. Before later edits,
snapshot the actual affected source, client, schema and dirty/untracked inventory. Preserve
independent Ask/founder, harness, recipient, native-learning and visual changes.

Product objective: an employee requests useful work. Fyralis reuses an applicable method or
derives a proposed method from authorized knowledge and installed tools. It presents a concise
plan and decision-changing uncertainties. The employee adds nuances in conversation; Fyralis
executes a reviewed bounded trial, checks the result, and can save a validated method for future
cases. Reuse must work with different wording and fresh inputs, without a developer writing a
company-specific interpreter, recipe or test-host learning callback.

The reusable description has five parts: **Outcome, Context, Method, Checks, Limits**. A case
plan and a dated execution remain separate. An employee teaches judgment; the system owns
tool wiring and validation. This extends one capability store, admission path, runner,
dispatcher and native knowledge boundary. It does not create a second company truth store.

Read with [current position](../learnings/current.md), [decisions](../learnings/decisions.md),
[existing modular plan](company-harness-modular-expansion-20261024.md), its
[actual proof and compatibility limits](../reports/company-harness-modular-20261024.md),
[work visual integration](../reports/company-harness-work-visuals-20261026.md),
[journey](../learnings/journey.md), [learnings](../learnings/learnings.md) and
[TODO](../learnings/todo.md). This plan supersedes the **default teaching experience and authored
teaching interpretation**, not the prior native execution or historical proof contracts.

## 1. Current code and concrete gaps

| Boundary | Reuse | Evidenced gap / required change |
| --- | --- | --- |
| Saved methods | `semantic_loop/capabilities.py`, `capability_store.py`: versioned definitions, conditions, exclusions, unknowns, supported steps, components, handoffs, episodes | A descriptive capability is not automatically an executable method. Keep its evidence/meaning requirements; do not publish an invented observed practice just to get a trial ID. |
| Executable methods | `app/capability_execution.py`: exact capability/binding versions, demonstrations and correction basis, schema validation, native publication | A binding requires a published capability and demonstration. Trial a new method before promoting it; add a draft admission identity rather than fabricate a capability. |
| Common preparation | `app/preparation.py`, `execution/preparation*.py`, `grounding.py` | `select_command` uses name matches, then all eligible options; a lone unrelated option can be selected. It cannot establish semantic applicability or draft a missing method. Add explicit applicable/ambiguous/no-method/needs-review outcomes without converting denial into a drafting opportunity. |
| Ask interpretation | `providers/message_wire.py`, `semantic_loop/types.py`, `product/conversation.py` | Current work intent delegates straight to `prepare_intent`; failure returns a scope/procedure message. No durable reviewed draft, correction scope or authoring operation exists. |
| Saved conversation | `answering/product_requests.py`, `product/ask.py` | Per-turn request/release/effect recovery exists. It is not a mutable multi-turn authoring head with compare-and-set review and promotion recovery. Keep Ask receipts as references into an operational authoring journal. |
| Demonstrations | `app/demonstrations.py`, `product/demonstrations.py` | Native attributed capture/import and corrections exist. The primary UI asks for Start/Stop and multiple form fields. Plain conversational corrections need exact-passage custody and scoped intent, including text-only teaching. |
| Teaching interpretation | `tests/support/modular_company_teaching.py`, browser host private `learn` control | `learn_supplier_correction` explicitly uses authored interpretation. It is qualification scaffolding, not automatic production learning. Replace its role in new app qualification with the actual generic coordinator/provider path. Preserve old receipts. |
| Work execution | `execution/contracts.py`, `runner.py`, `store.py`, `handoffs.py`, `service.py`, `worker.py` | Reuse plan-before-effects, typed transfers, immutable terms, wait/reply, charged attempts, fencing, Stop and reconciliation. Current `BoundStep` identities require a canonical capability; add a narrowly typed draft alternative. |
| Tools and artifacts | `app/company_work_installation.py`, `tools/*`, `connectors/operations/local_formats.py` | Discovery, versioned files, tables, documents, repository operations and closed tabular qualification exist. The new proposer must use discovered schemas and declare unsupported operations. |
| Independent verification | `table.verify_reconciliation`, native qualified-profile checks | Current release/onboarding demonstrations also use `fixture.release.verify` / `fixture.onboarding.verify`. Those are controlled proof adapters. New generic onboarding teaching needs an installed source-preservation verifier; do not present fixture semantics as normal hosting. |
| Normal hosting | `scripts/company_work_preview.py`, `serve_company_preview.py`, `app/compose.py`, `product/goals.py` | Reviewed config lists exact bindings and sets `can_manage=False`; new binding versions are deliberately denied. Add an explicit bounded authoring policy and activation reader. Do not turn `can_manage` on globally or silently widen the list. |
| Company reuse across employees | Capability disclosure readers plus existing principal-scoped execution binding store | A teacher's binding row is not automatically available to a second operator. Resolve a shared activated method through native disclosure and materialize an exact operator-local binding only under that operator's current policy/grants. Never reuse the teacher's WorkRequest or admission. |
| App | `App.tsx`, `WorkHub.tsx`, `WorkReceipt.tsx`, `api/work.ts`, `model.ts`, `design/work.css` | Preserve the current visual language and work/file controls. Add inline method review/correction and replace the recording form as the default path after its replacement gates pass. |
| Improvement | `app/improvement.py`, `execution/improvement.py` | Existing comparison requires sourced adoption and matched measurements. Reuse it; trial completion alone is not measured improvement. |

## 2. Fixed design decisions for implementation

1. Reusable method = current canonical capability plus exact executable binding and supporting
   evidence. Five parts are the authoring/review projection, not five new business stores.
2. New-method drafts are **proposals**. A model-generated draft or its summary cannot establish
   that employees already perform it, that it succeeds, or that company policy authorizes it.
3. A new method gets one concise employee review before its first trial. Already applicable,
   currently authorized methods retain the routine execution path; no new blanket approval on
   every run or every tool call.
4. The employee confirms business meaning and scope. Native policy resolves identity, access,
   allowed effects, budgets and deadlines. An accepted draft cannot manufacture permissions.
5. Ordinary conversation is the teaching interface. Ask only for information that affects the
   decision, correctness, scope, a required commitment or the permitted next action.
6. Distinguish **this case** from **future cases in this scope**. Ambiguous correction scope gets
   one concise clarification; do not guess a lasting company policy.
7. Existing tool semantics implement supported decision rules. Do not add a universal branch
   language or arbitrary generated host code. Unsupported rules remain explicit gaps.
8. One existing Work engine executes trials and subsequent work. Method revisions do not rewrite
   admitted work. Existing currentness checks may stop stale work; explain and explicitly recover
   within its terms or admit a new trial. Never silently substitute the latest method.
9. Publishing meaning, publishing a binding, and making it reusable are distinct recoverable
   effects. A partially promoted method must never be advertised as executable.
10. “Weekly” can describe applicability without activating a recurring job. Maintenance continues
    to require an explicit finite mandate, existing authority and an aware end time.

## 3. Five-part contract and provenance

Add pure authoring contracts under `execution/workflow_authoring.py` (proposed path). App owns
native readers/writers; execution contracts must not import app, product or semantic_loop.

### 3.1 Draft shape

`WorkflowDraft` has `format_version=1`, a server-issued draft reference and immutable digest,
`name`, `provider_object_id`, optional exact base capability/binding reference, and:

| Part | Required representation | Existing destination after promotion |
| --- | --- | --- |
| Outcome | Desired result and expected output descriptions | `CapabilityDefinition.outcome/outputs`; admitted `WorkRequest.outcome` |
| Context | Applicability, exclusions, named typed input slots, source/reference proposals, freshness requirements, required human roles, material unknowns | Capability inputs/conditions/exclusions/unknowns; `PreparationSlot`, resource selectors, native `GroundedReference` and `WorkInput` |
| Method | Local step keys, action/role, input/output descriptions, dependencies, proposed exact installed tool refs or existing component refs, and rule explanations | Capability steps/handoffs/components; binding `StepTool`; typed preparation arguments and transfers |
| Checks | Named completion checks using discovered verifier schemas and exact expected values; mapping from material rule to its enforcement/check | `CompletionCheckTemplate`, `CompletionCheck`, trusted qualification profile |
| Limits | Requested scope/effects and stop/escalation conditions; server-rendered policy ceiling separately identifies allowed resources/tools, calls and deadline | Native host policy/admission, exclusions, Work waits, immutable limits; never a model grant |

The compiler input also includes proposed `PreparationTemplate` data. It uses local draft step
keys before canonical IDs exist. The host resolves qualified IDs/keys on promotion; do not
compare model handles or draft keys directly with persisted canonical IDs.

Use existing slot/value/resource/check/handoff shapes where compatible. A proposal can cite
original Evidence, exact file revisions, native State observations or an authenticated user
passage. Label the basis as instruction, reported practice, example, hypothesis or unknown;
do not relax canonical `CapabilityStep.support` to accept unsupported drafts. The Learning
writer constructs canonical observations only from admitted native State/Evidence.

No two independently editable copies of method meaning: the human summary is a deterministic
projection of this draft. After promotion, reads project the canonical definition plus binding.
Draft snapshots remain historical proposals supporting review and trial custody.

Bounds: inherit the current 12 executable-step, 64-slot, 24-check and 100-handoff limits; use
existing string/JSON bounds. Current authoring state references native sources rather than
embedding file bytes or unlimited conversation history. Native authority can narrow these limits.

### 3.2 Rules and compilation

Every material rule must map to one of: validated tool arguments; existing typed transfer;
trusted verifier/profile; an explicit human-decision wait; or an acknowledged unsupported gap.
Prose that merely says “do the right thing” is not sufficient to enable reuse.

Verifier semantics come from a trusted installed profile, not just a model-selected schema path.
For example, reconciliation requires the installed verifier's `valid=true` plus its declared
coverage/currentness semantics; proposing `valid=false` cannot turn a bad report into completion.
Reuse trusted profile factories/mappings alongside ToolBindings rather than add another registry.
The compiler rejects weakened predicates, arbitrary self-grading checks and output-exists-only
checks for a stronger business claim. A new verification meaning needs an installed read module
and independently authored expectations, or an explicit human decision. G0 must correct a
weakened-check proposal and then complete under the proper predicate.

First supported examples: configurable reconciliation columns/keys/date policy; aggregation;
source-preserving document assembly; exact-version repository evidence; installed qualified
tabular comparisons. Numeric/date/unit decisions use native tools rather than generated prose.
Do not reinterpret `tabular_function_v1` as arbitrary computation.

Compilation validates discovered tool/version availability, complete schema shapes, pointers
(including nested arrays), order/dependencies, required inputs, resources, output custody and
checks. Expose actionable path-specific feedback and allow bounded explicit repair. A malformed
pointer must be corrected and successfully executed in proof; rejecting it alone is insufficient.

## 4. Applicability, conversational entry and concise review

Add a pure `WorkflowSelection` result: `applicable`, `ambiguous`, `no_applicable_method`, or
`needs_review`, carrying only host-issued eligible refs and cited applicability reasons. Native
access/authority failures stay separate denials. No numeric confidence threshold grants access.

Selection uses the requested outcome, scope, required inputs, exclusions and current method
metadata. Exact names are useful hints; a single eligible candidate is not proof of relevance.
The model proposes a selection; native code validates the issued ref, currentness and required
inputs. Denied/retired/stale selected methods do not become fresh drafts to evade their controls.
An empty visible catalog may start a draft only inside an explicit authoring policy using visible
knowledge and available tools. Do not disclose hidden method names or sources.

Ask flow:

1. Explicit work request -> current authorized discovery -> applicable method -> ordinary
   existing preparation/execution. Preserve the original direct message and values.
2. No applicable method -> derive a proposed five-part draft from current knowledge/tool schemas.
3. Missing decision-changing input -> ask one focused question; preserve the draft and sources.
4. Display a short review: outcome, two to four meaningful actions, important boundary and one
   unresolved decision when needed. Full five-part detail is expandable. This is a review of a
   proposed method; the runner still saves its ordinary case plan before effects.
5. Employee corrects in ordinary text, supplies an example or explicitly chooses **Run this plan**.
6. Native approval binds exact draft digest, source closure, input values and allowed trial terms.
7. Trial -> independent checks -> result/feedback -> explicit future-use confirmation -> promotion.
8. A later differently worded request selects the exact reusable method without authoring again.

Add one optional `workflow_control` proposal to MessageInterpretation/wire/decoder; operation
values: `answer`, `revise_case`, `revise_method`, `approve_trial`, `save_method`, `cancel`.
Require a verbatim current passage and a server-issued authoring reference from an authorized
receipt. Operations are mutually exclusive with work-control/work-proposal for the same target.
Questions, quoted instructions, old messages and explanation preferences cause no mutation.
Buttons call the same native commands directly; do not use model interpretation as proof that
the employee clicked or approved. Existing ordinary company reports retain their native path;
one teaching correction must not be written twice as unrelated Goal feedback and teaching.

Goal/Request origins retain their exact version/terms/commitment pins. A Goal can open a teaching
draft linked to its task; a Request may teach its permitted gathering subtask. Fulfillment
cannot bypass unresolved terms or replace a committed capability in place. A changed fulfillment
method needs the existing explicit Request revision/reassessment/commitment path.

## 5. Minimal executable core before durable machinery (G0)

Implement a pure proposal decoder, five-part projection and compiler first. No migration,
authoring worker, registry or projection table before this gate.

G0a: with discovered schemas and real local fixture files, compile a proposed method into the
existing runner contract, correct a deliberately wrong pointer/argument through actionable
feedback, and produce independently verified output. Include an unfamiliar composition of
installed operations, not only the supplier `overdue_only` toggle. Reject unsupported operations
with a useful next step. Component fixtures here prove mechanics, not semantic learning.

G0b: with a separately authorized, fresh bounded model allowance, the actual provider reads an
employee instruction/correction and examples, proposes a method without a keyed recipe/helper,
and applies the rule to a held-out local case. Keep company APIs disconnected. Preserve exact
rendered request, model output, native compiler feedback, charged attempts and result review.
This small gate establishes the teaching core's semantic value before adding the durable layer.
If model contacts are not authorized, stop at the component prototype and report G0b unmet;
do not build later operational layers merely to make a scripted path appear complete.

G0 limits come from the selected host/campaign, recorded before contact; proposed qualification
ceiling is six authoring contacts including protocol repair, not permission to spend six calls.
No retries obtain fresh budgets. No old closed allowance or paused campaign is reopened.
Accounting must cover every actual provider path used by the operation: original Ask, draft,
repairs, any identity/State intake and Learning. A wrapper around only the authoring transport
does not establish complete accounting. Trial Work counters remain in the existing Work ledger;
report both per-stage and total contacts without double-counting or concealing contacts elsewhere.

## 6. Reviewed draft trials through the existing execution path

P1 defines `DraftBoundStep` beside the unchanged `BoundStep` for the pure compiler/runner core;
after G0, P4 wires its durable native admission. It is a closed type containing a
literal `origin_kind="workflow_draft"`, local step key, server-issued draft Evidence ID/digest,
admitted step key and exact allowed tool refs. Use a strict union for `step_bindings`; legacy
BoundStep encoding must remain byte-identical and cannot decode as a draft. Do not fake a
`capability_id` such as `draft:*` to satisfy a canonical contract.

Define the pure `WorkflowTrialPreparationContext` in P1 and wire it in P4 to the existing
PreparationContext union: exact
authoring ID/revision, draft digest, approval reference and native source origin. The origin
reader resolves these references server-side. A client cannot supply a trusted WorkRequest.
The common parameterized builder produces the trial WorkRequest with capability pins absent,
draft step bindings present and an exact draft/approval `WorkInput(kind="evidence")`.

Extend PreparationRecipe's step type and factor only the necessary schema-validation helper
out of `CapabilityExecutionService` so both draft and canonical bindings use the same checks.
Preserve canonical bound-step derivation. Update every `step_bindings` consumer: preparation,
WorkRequest validation, runner plan filtering/invocation-step tracking, handoff materialization,
work-provider schema/guidance, exports, snapshots, fixtures and public frontend projections.

Native draft admission checks current source access, exact employee approval, actor, policy,
case values, allowed effects, tools/resources, independent check coverage and immutable limits.
The host clamps limits; model/candidate/employee text cannot increase a policy ceiling. A draft
cannot execute before review. Only declared local effects are allowed in the no-API pilot.

Trial execution uses the existing WorkService/Runner/Store/Worker, native action journal,
plan-before-effects, corrections, waits and reconciliation. Existing result/currentness readers
stay active. Human-backed steps use existing explicit human-decision waits; external events do
not impersonate employee answers. Missing tool access produces an unavailable/denied explanation.

Before admission, any draft/input/terms change invalidates its pending approval. After admission,
the accepted draft is immutable historical custody; a later authoring head alone must not make
the old receipt disappear. Actual source/grant revocation still prevents further effects.
Case steering remains within admitted terms. Changed checks/outcome/resources require a new
review and new admission, linked to the prior trial; do not mutate the old WorkRequest.

## 7. Durable authoring and recovery after the core gate

One **operational** journal is justified by multi-turn CAS and crash recovery; it stores no
parallel company facts or reusable workflow catalog. Proposed migration:
`migrations/tool_execution/009_workflow_authoring_events.sql` (recheck next available number).
Do not edit historical migrations.

One append-only table `tool_execution.workflow_authoring_events`:
`tenant_id`, `principal_id`, `authoring_id`, positive `revision`, `command_id`, `intent_digest`,
`phase`, `event_json`, `created_at` and nullable server-derived capability/version/binding columns
for completed activation events (all three present together). Primary key =
tenant/principal/authoring/revision; unique command
identity = tenant/principal/authoring/command_id. The primary index supports latest-state reads.
One partial activation lookup index on tenant/capability/version/binding where phase=`reusable`
supports exact company-method lookup without scanning accumulated event history. Validate these
derived columns against the typed event. No head table, dual-write catalog, semantic index or
worker queue is needed for this release.

Each event records a bounded `AuthoringFrame`: phase, parent/root Ask receipt refs, current
draft Evidence ID/digest, exact base method ref when revising, teaching Evidence refs, source
closure, current question, latest exact review/approval, trial work refs, verification refs,
promotion checkpoints and immutable allowance/deadline references. Actual Work progress remains
in WorkFrame, not copied into an independent execution status machine.

Phases: `drafting -> needs_input/review -> trial -> verification -> save_review -> promotion ->
reusable`; `blocked` and `cancelled` retain the last confirmed custody and explicit recovery
action. Corrections return to a new draft/review; they never mutate an earlier draft.

Commands carry `command_id`, `expected_revision`, exact target/digest and typed payload. Same
command plus same intent returns its saved result; same command with another intent conflicts.
The root command gets one reserved event. Later stage/checkpoint events use deterministic
derived command IDs and retain that root reference; a retry finds the root and recovers its
stage/result rather than attempting to append the same unique command again.
Use a short per-authoring native lock and revision check for appends. No model/tool call runs
under that lock. Reserve each external reasoning/publication stage before contact using existing
Ask/semantic-run journals and deterministic stage IDs. A late completion cannot overwrite a newer
revision; the contact remains charged and its output remains preserved.

Draft snapshots become immutable native Evidence explicitly labelled generated proposals, with
supporting input closure. They are not independent evidence that their rules are true. Reads
reauthorize full current custody; missing/denied/internal-error are distinct, with no replacement
session created on an internal fault. Unknown contact/publication state is recovered from its
native receipt or held for explicit recovery; do not silently regenerate or reexecute.

Ask `message_receipt.workflow` contains a versioned opaque authoring reference and current
authorized projection, not arbitrary client-provided session state. Native read handlers recover
the same session on reload; GET never drafts, promotes, executes or spends an allowance.

### 7.1 Native routes and operation ownership

Proposed routes use the ordinary authenticated app prefix (the frontend addresses `/api/...`):

- `GET /workflows/authoring/{id}` returns the authorized frame/review projection, source links,
  exact current revision and linked work refs; denied/missing follows current privacy behavior.
- `POST /workflows/authoring/{id}/commands` accepts a closed envelope with `command_id`,
  `expected_revision`, operation, target draft digest and typed operation payload. Operations:
  `advance`, `answer`, `revise_case`, `revise_method`, `approve_trial`, `save_method`, `cancel`.
- A new work intent begins authoring through ProductConversation/CompanyWorkPreparation; an
  explicit example/correction action can also create it from an authorized saved work receipt.
  Never accept a client actor, principal, policy ceiling or trusted origin.

`approve_trial` carries the exact reviewed case values and draft digest; `save_method` also pins
the successful trial/qualification refs and reuse scope. `answer` identifies the current native
question; `revise_*` carries exact current employee text and optional selected file revisions.
Material changes create a new review digest. Do not accept a bare “approved=true”.

`ProductConversation.apply` records/resolves the authoring entry and cheap native receipts;
it must not call an authoring model or Learning while the current ProductRequests finalizer
holds its transaction. `advance` claims a bounded stage under a short lock, releases it, then
uses the provider/semantic-run journal outside the transaction. The client may issue the first
idempotent advance for the explicit original work instruction; later unknown interrupted stages
show their native recovery action. No polling GET advances a stage. No new scheduler or queue.
Record/recover the exact provider request and charge before contact using the selected native
attempt ledger; a provider tool wrapper may not hide an uncounted model call.

The independent authoring-model interface reuses the current structured provider transport,
authorized retrieval, native tool descriptions and bounded source readers. It proposes data only.
Keep authoring contracts out of semantic_loop imports if that violates the current dependency
graph; the message wire carries only its closed intent/ref fields, and app coordinates the model.

## 8. Conversational evidence, Learning and promotion

Use the current human-source custody and DemonstrationService import/correction readers.
Add an app entry that captures the authenticated current teaching passage and approved-draft
reference. For text-only teaching, the original passage is native Evidence and may be a
`DemoArtifact` support reference (which is an Evidence/revision pair, not necessarily a file).
Do not force an invented file or weaken the legacy file-capture contract. Actual action receipts
and file examples are additional support when present. Preserve instruction versus reported
practice versus inference; “run this trial” is not approval of a permanent company policy.

After a successful trial, gather actual execution/check evidence and employee feedback. A
future-use instruction must identify scope and the exact reviewed method. Qualify on independent
cases covering the changed rule and its boundary/unknown behavior. Candidate-generated answers
are not trusted labels. Frozen employee/fixture expectations and native verifiers own grading.
Keep training, qualification and later improvement cases distinct.

The app invokes the existing targeted scientific Learning path with the admitted teaching and
trial sources. Production must not import `tests.support` or use `AuthoredSupplierCorrection`.
Learning creates or revises the same canonical capability through its ordinary writer, retaining
attribution, scope, exclusions, unknowns and support. Real trial evidence supports reported action;
one accepted method must not be written as a universal claim of company performance.

Promotion has durable checkpoints, each with a deterministic native command:

1. Reserve the exact candidate/teaching basis, base capability version, qualification digest,
   employee future-use consent, host authoring policy and native publication run.
2. Publish supported canonical meaning through Learning; save the returned canonical IDs/versions.
3. Resolve local step refs into exact canonical bound-step refs and publish the reviewed binding
   through CapabilityExecutionService. Use the next binding version and existing schema checks.
4. Record source-backed activation/adoption for that exact version, policy and scope. Reusable
   selection requires all stages and current authorization. Do not introduce another method head.

These services currently use separate transactions; do not claim atomicity across them. After
host loss, recover the recorded native stage before proceeding, without another inference call.
A capability published without its binding may be descriptive but is not executable. Show the
partial stage and repair it explicitly; do not fall back to an obsolete binding or delete history.
Publication conflicts require rebase/review of the material difference, not last-writer-wins.

## 9. Normal installation and authority

Extend reviewed local installation config with an optional, explicit `workflow_authoring` policy:
existing author/operator identity, provider/scope, tools/resources, supported profiles, allowed
local effect classes, existing role-based author/use/promote rights, publication authority,
finite model/tool/repair ceilings and aware expiry.
Absent policy keeps authoring unavailable. Construction creates no grants or worker/model calls.
Existing exact binding allowlists continue unchanged for non-authoring installations.

For an opted-in installation, binding authorization may additionally recognize an exact completed
activation receipt under that policy, with current demonstration/capability/tool/source checks.
The model's candidate or an employee's free-form “yes” cannot insert an arbitrary allowlist entry.
Learning uses the existing native Learning principal; runtime tools/actions use the real operator.
Disclose canonical knowledge to that operator only through the existing full source reader.

For company reuse, discover current canonical method refs through the existing scoped reader,
then use the indexed exact activation lookup. Before disclosing or selecting, check the second
employee's policy, full supporting-source custody, method currentness and installed tools. Read
the teacher's published binding only through a trusted source-binding reader with independent
recipient disclosure checks; do not expose arbitrary principal lookup to a client. Reuse its
validated method template, never its case values or granted resources. The normal publisher may
materialize that exact template as a principal-local binding after validation under the recipient's
own reuse policy. This is an operator-specific executable projection of the same canonical method,
not another company definition, model inference or an implicit grant. Resolve all per-case inputs
again. Verify a canonical program digest over capability ref, step tools, preparation and complete
demonstration bases; exclude only operator-local binding version/identity metadata. Never compare
another operator's numeric binding version as though it names the recipient's row. Record the
exact source binding/activation and recipient-local version in the native materialization receipt.
No author/promote permission is needed merely to use an already activated method when
the host's explicit use policy and native grants allow that exact binding. Denied supporting
sources remain denied; teaching does not silently make private examples company-readable.

Wire the same services through `app/compose.py`, CompanyWorkInstallation, ProductGoalBrowserHttpApp,
ordinary Ask and reviewed preview hosting. Tool adapters depend on foundation/tools; app composes
native knowledge and execution; product authenticates/projects. Do not activate the feature only
inside a private qualification route or a second runtime. Preserve session/CSRF actor-at-issuance
fences, charged model ledgers, human pauses and existing absolute deadlines.

## 10. App experience and direct controls

Add a small `WorkflowReview` component used by Ask and Work; reuse current tokens/styles. It
shows the proposed outcome, a concise approach, one material question, review state, and an
expandable five-part description with source links. Its summary is derived from the reviewed
draft, and the approval references that same digest. Summaries cannot omit a material effect
(such as sending a message) from the trial review.

Actions: **Run this plan**, **Change the approach**, **Use this example**, and after verified
work **Use this method next time**. Existing chat supplies text corrections. File/example selection
uses current artifact upload/index/preview/download; support text-only corrections. Direct
commands share native handling with conversational intent. Disable stale controls and show the
actual conflict/recovery, retaining the employee's unsent text.

The normal page must not ask for tool IDs, JSON pointers, comparison IDs or a recording start/stop
to teach a method. Manual tool diagnostics and existing comparison reads remain advanced features.
Show the existing WorkReceipt for saved case plans, actual progress, questions, Stop and results.
Label case-level guidance versus proposed reusable changes and a partially promoted method.
Keep completed work readable when returning to the draft or an older method version.

## 11. Concrete no-company-API scenarios

All examples below are authored local company fixtures, not authentic Alpen employee policy.
Use original local files, native PostgreSQL, real tools/files and ordinary app controls.

### Supplier: new method, correction and reuse

Install tools/current actor policy but **no eligible supplier workflow**. Include an unrelated
eligible binding to prove that one candidate is not automatically applicable. The employee asks
for a supplier-exceptions report using supplied orders/receipts and an explicit reporting time.

Give receipts both `received_quantity` and `accepted_quantity`; a case where they differ prevents
the words “accepted” from being decorative. Use the existing configurable `received_column`
argument to select the intended quantity. The employee correction teaches `accepted_quantity`
and `overdue_only=true`. Missing due dates remain `unknown` and visible for review. Do not imply
that `overdue_only` alone implements a separate review file; require a supported composition or
keep the unknown rows explicitly visible in the generated report.

Independent cases: future partial delivery stays pending; overdue partial flags the correct
remaining quantity; delivered-but-unaccepted stock does not count as accepted; absent date stays
unknown; duplicate/unmatched receipt or unit mismatch asks for correction. Due-date equality and
timezone handling use explicit semantics consistent with the admitted native tool. Confirm whether
exclusions such as consignment are supported by input filtering; unsupported exclusions block reuse.

The next natural-language request supplies changed file revisions and order IDs. It reuses the
canonical method/binding and produces fresh independently verified outputs. No private `learn`
endpoint, hard-coded supplier-key interpreter or preinstalled candidate may perform the promotion.

### Onboarding: different workflow and new composition

With no onboarding binding, an employee supplies a source document and asks for source-preserving
handoffs in chosen formats. The same authoring path proposes extraction, document rendering,
exact output readback and verification. A missing owner gets one grounded human clarification;
a case-only owner must not become the default owner for future cases.

Install a narrowly scoped normal `document.verify_handoff` read ToolBinding only if the core
exposes this missing verification boundary. Reuse exact artifact readers/extractors. Its first
profile checks source revisions, full extraction, exact required clauses, requested output formats
and the explicitly grounded owner; unsupported semantic paraphrase equivalence remains unknown.
Use a trusted employee-supplied/source-derived checklist, not requirements invented by the candidate.
Move reusable verification logic out of fixtures where applicable; keep old fixture contracts
explicitly scoped. Test a changed source plus a newly requested format through the same generic
draft/compiler/promotion path, with independent output-byte/coverage review.

### Alpen release: compatibility and human boundaries

Run the existing controlled F-77/Alpen release flow on the changed shared step/preparation schemas.
Preserve exact finding, code/test revision, reviewer, native Request terms, ordinary plan, wait,
verification and explicit acceptance boundaries. Fixture release checks still prove only their
declared local consistency semantics. Do not claim project CI, security adequacy, employee approval
or real delivery. Existing real company runs, requests and accounts remain untouched.

## 12. Verification levels and actual-app gates

Mechanical app qualification runs with authored provider responses through the **production
coordinator**, native services and actual served client; those responses are explicitly labelled.
It must exercise generic candidate processing, not perform business mutations via fixture helpers.
Disable outbound company/model/embedding transports and credential fallback; verify the guard.
Only loopback app HTTP and local PostgreSQL are allowed for this zero-contact tier.

A separate semantic tier uses the same production path with an explicitly bounded actual model
and local supplied data, still without company integrations. Budget/authorization and exact source
closure must be recorded before contact. Passing authored app tests does not satisfy this tier or
production readiness. If an allowed model transport is unavailable, report that gate unmet.

| Gate | Actual app interaction and required result |
| --- | --- |
| A1 applicability | Natural wording reuses a relevant saved method; a lone unrelated method leads to a draft; an ambiguous pair asks a scoped question. |
| A2 missing method | Supplier request derives a five-part draft from current tools/examples with no installed supplier recipe. No trial effects before exact review. |
| A3 concise review | Outcome, 2–4 meaningful actions, material effects/limit and decision-changing question are readable; full five parts/source originals open on demand. |
| A4 teaching | Ordinary correction changes the proposed rule/column; text-only and uploaded examples enter exact attributed custody. This-case guidance and reusable scope remain distinct. |
| A5 native correction | A mistaken pointer/type/unsupported tool receives actionable feedback; bounded correction passes schema checks and completes through the same native trial boundary. |
| A6 review races | Two tabs approve/revise different heads; stale approval conflicts, no effect runs from it, unsent correction survives, corrected current approval can run. |
| A7 first trial | Approved draft creates one Work with a saved plan; actual local outputs satisfy independent checks; the trial is not already advertised as a learned method. |
| A8 waiting and Stop | A required human fact pauses; the exact authorized reply continues; Stop prevents later actions; pending effects reconcile through existing controls. |
| A9 save/reuse | Exact future-use approval plus qualification promotes the native capability/binding; later differently worded request with new inputs selects it without another authoring pass. |
| A10 corrections/versions | A reusable correction creates the next method version; a case-only exception leaves it unchanged. Prior reports/history remain readable and in-flight terms never silently change. |
| A11 restart/replay | Restart during draft/review/trial and after each promotion checkpoint; recover the same IDs/allowances/effects. Read-only reload causes zero new inference, publication or execution. |
| A12 access/currentness | Revoke a source/role/tool between review and dispatch; details/effects are denied. Restore exact authority/source, explicitly refresh/review, and complete successfully. Actor switch/late response cannot reveal or approve another actor's draft. |
| A13 transfer | Fresh supplier boundary cases and the different onboarding composition pass through the same coordinator; no keyed business helper or copied completed output. |
| A14 existing paths | Supplier, onboarding and release ordinary saved bindings plus Ask/Goal/Request origins retain their previously relevant plan, transfer, acceptance and readback behavior. |
| A15 unsupported scope | Missing integration, unsupported rule/check/profile or absent publication authority yields a precise gap; no guessed tool, broadened grant, fake policy or success. |
| A16 ordinary host | Reviewed normal preview composition, not only test host, supports configured authoring/reuse and clean restart. Unconfigured hosts retain the old bounded behavior. |
| A17 visual continuity | Current panel/desktop/mobile layouts, keyboard focus, review states, long names, downloads, saved answer return and recovery are usable; capture screenshots of the actually served build. |
| A18 second employee | An authorized second operator uses the shared activated method with their own binding, fresh inputs and grants, without another authoring inference. An unauthorized operator sees no private method/example or teacher resources; restore explicitly permitted access and prove successful use. |
| S1 semantic extraction | Actual authorized model extracts the employee nuance and applies it to held-out cases using tools; preserve mistakes, explicit correction, charged attempts and independent judgment. |
| S2 generalization | An unfamiliar local composition succeeds without adding company-specific production code or a keyed interpreter. Unsupported requests remain explicit. |

Relevant existing regression targets (confirmed to exist):
`test_legacy_binding_codec_keeps_exact_stored_bytes_and_requires_new_marker`,
`test_handoff_schema_checks_real_artifact_shape_not_only_object_type` in
`tests/execution/test_preparation_contracts.py`;
`test_race_lost_submission_full_command_replay_custody_and_forgery` and
`test_reviewed_literal_argument_is_immutable_at_admission` in
`tests/execution/test_parameterized_preparation.py`;
`tests/execution/test_ask_work_values.py`, `tests/execution/test_modular_teaching.py`,
`tests/execution/test_company_work_installation.py`, `tests/execution/test_modular_origins.py`;
`tests/providers/test_work_values.py`; `tests/product/test_company_work_preview.py`;
`tests/capabilities/test_request_work.py`, `tests/capabilities/test_request_work_events.py`;
`web/src/app/WorkHub.test.tsx`, `web/src/app/WorkHubImprovement.test.tsx`,
`web/src/app/WorkNavigation.test.tsx`, `web/src/app/WorkReceipt.test.tsx`, and
`web/src/app/GoalWorkLaunch.test.tsx` for the shared contracts/origins they consume.
Do not delete their substantive assertions to make new contracts pass.

Proposed new targets: pure draft/compiler/applicability; authoring CAS/recovery; draft trial
admission/handoffs; conversational scope/provenance; native promotion checkpoints/normal-host
activation; provider schema/correction; WorkflowReview and authoring actor races; actual-app
qualification support. Mark these as new until implemented. Generate/update the public API
snapshot and TypeScript contracts for the changed shapes. Run only affected suites, frontend
type/build and scoped diff checks; do not use unrelated suite counts as confidence.

## 13. Implementation packets and ownership

All names below are proposed. Contract owner freezes the shapes after G0 and updates this plan;
dependent agents cannot invent alternate schemas. Parallel work begins only after that checkpoint
and when later implementation/delegation is authorized.

| Packet / owner | Dependencies | Deliverable and exit gate |
| --- | --- | --- |
| P0 integrator | implementation authorization | Record actual dirty source closure, current runtime and preserved incoming behavior; no branch consolidation is implicit. |
| P1 contract/compiler owner | P0 | Five-part drafts, applicability, concise projection, shared schema validation, actual provider prototype; G0a/G0b before durable layers. |
| P2 custody/recovery owner | P1 gate | One authoring event journal/migration, exact-passage source capture, CAS/read/replay/approval custody; A4/A6/A11/A12 component/native gates. |
| P3 conversation/provider owner | P1; integrates P2 | Applicable-method selection, missing-method draft, bounded questions and scoped corrections; same Ask/semantic journals and closed schemas. A1/A2/A5/S1. |
| P4 execution owner | P1; P2 for persisted trial | DraftBoundStep/trial origin, ordinary builder/runner/handoffs/currentness, unchanged old codecs; A5/A7/A8/A14. Add normal document verifier only at its evidenced missing-check gate. |
| P5 Learning/activation owner | P2/P3/P4 | Production targeted Learning, canonical publication/binding activation and staged recovery; no test-helper imports. A9/A10/A11/A15. |
| P6 frontend owner | frozen P1 contract; P2 endpoints | Shared WorkflowReview, conversational corrections/examples, current WorkReceipt/files/style; A3/A4/A6/A12/A17. May develop against closed fixtures while native owners work. |
| P7 integrator/qualification owner | P2–P6 | Normal composition/config, no-API app scenarios and separately authorized semantics; A1–A18/S1/S2 with independent output review. |
| P8 integrator | P7 replacement gates | Retire obsolete default teaching UI/helpers in active new path, map assertions, verify saved history, close lifecycle records and owned-resource cleanup. |

Shared hot files (App/model, compose, message wire/types, public snapshot, preparation contracts,
manifest) have one packet owner at a time; route dependent edits through the integrator. Native
qualification scenario authoring can run independently after contract freeze.

## 14. Add/change/preserve/retire accounting

| Category | Add or modify | Preserve / retire gate |
| --- | --- | --- |
| Pure contracts | New authoring contracts/compiler/selection; draft step and trial origin additions | Preserve old canonical BoundStep, WorkRequest and binding stored bytes/digests; do not migrate old payloads by read. |
| App runtime | Proposed `app/workflow_authoring.py` and `app/workflow_authoring_store.py`; native Learning adapter; reviewed activation reader; composition wiring | Same stores/writers/runner/dispatcher. No generic workflow engine, parallel facts or new authoring scheduler. |
| Product/API | Proposed `product/workflow_authoring.py`; optional Ask receipt/control projection and authenticated read/command routes | Current Ask, work controls, reports, file/demonstration endpoints and Goal/Request constraints remain. New command endpoint uses current CSRF/session rules. |
| Schema | One forward authoring-events migration after G0; manifest/public snapshot changes | Historical migrations, capability/binding/Evidence/action tables and original receipts preserved. No backfill or database copy is needed to plan. |
| Config | Explicit optional authoring policy on normal installation; finite allowance references | Default remains unavailable; preserve exact existing config hashes/allowlists. This is a durable authority setting, not an indefinite transition flag. |
| Tools | Existing modules; narrow document source-preservation verifier if required | Closed profiles retained; no arbitrary host code, connector install, cloud delivery or broadened account scope. |
| Frontend | WorkflowReview and conversational example/correction affordances in Ask/Work; current style reused | Preserve file/manual-tool/improvement/progress/readback features. Remove default Start/Stop recording form only after A4/A6/A11/A12/A17. |
| Tests | New authoring boundaries plus exact affected regression tests | Preserve historical controlled teaching/fixture receipts. New semantic proofs cannot call old authored learning callbacks. |
| Proof/artifacts | Versioned no-API and semantic reports with actual source/client/config hashes | Keep failures and original run bundles; no edited success receipts or transferred proof claims. |
| Documentation | This plan, current/journey, planned decision and explicit hold; later outcome/cleanup report | Historical modular plans/proofs retain their original bounded status. |

Cleanup ownership: P8 integrator. Before removing old WorkHub recording state/handlers, map its
tests for explicit file inclusion, same-command retry, denial clearing, late upload, late stopped
trace and actor epochs to the corresponding new conversational cases. Keep upload/read coverage
in the surviving Files component. The legacy native `/demonstrations/capture` and import/read
contracts remain supported source adapters; they are not the new primary UX. No silent dual
learning architecture: remove the private authored `learn` control from the **new** qualification
host once the production coordinator passes A9/S1; keep historical helper/tests as labelled
mechanical evidence, isolated from production imports and current semantic qualification.

Existing WorkTemplate/WorkPreparer, non-installed Request fallback, Python Goal launch and older
Alpen review compatibility have separate prior cleanup gates. Do not remove them as incidental
teaching cleanup. Record unresolved cleanup owners/gates in TODO before implementation closeout.

## 15. Source-preservation, operational cleanup and completion

If later implementation consolidates branches, inventory each incoming implementation and
substantive assertion against its exact revision before merging. This checkout currently lacks
the named `make consolidation-check` gate; absence is not a pass. Carry that gate when importing
affected behavior, or execute and record equivalent implementation/assertion/target checks.
No consolidation is required or performed by this planning task.

App qualification should use an owned small seeded database when isolation is necessary; record
why, source/target/OID and current consumers. A full existing-data copy requires a concrete need,
not convenience. Retain compact failures, model/tool requests/results, source/client hashes,
rendered screenshots and independent output reviews. After the human demo/proof no longer has a
current consumer, verify exact OID and zero clients, retire only owned checkouts/databases with
normal native cleanup, verify final absence and free space. Preserve original hosts, data,
credentials, ledgers, closed allowances and paused campaigns. No cleanup scheduler is introduced.

Completion requires a report mapping each requirement to affected paths, executed proof and
remaining gaps. Separate component mechanics, actual app/provider-free work, real-model semantic
learning, human adoption and production operation. Update current/journey, material decisions,
reusable lessons and explicit TODO status meaningfully. No implementation-complete or autonomous
workflow-learning claim is allowed while G0b/S1/S2 or the named native/app gates remain unmet.

**Planning result:** contracts, gaps, dependencies, replacement owners and proof requirements are
specified. No runtime behavior, schema, config, data, provider allowance or running process is
changed by this document.
