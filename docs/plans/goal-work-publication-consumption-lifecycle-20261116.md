# Goal-to-Work publication, consumption, continuation and replay

Audit and implementation plan only — 2026-11-16. No application/test/runtime code, migrations,
configuration, company data or trial state changed; no model requests or application test suites
were run. Native probes used PostgreSQL read-only transactions and model methods that raise.
Company accounts remain disconnected, frontend deferred and all previous allowances closed.
[Source pins, native probe results and preservation checks](../../artifacts/goal-work-lifecycle-audit-20261116/audit.json).

## Required outcome

An abstract Goal states the desired business outcome. Assessment determines its current position,
conditions and unknowns; Next selects one supported commitment; native preparation/authoring makes
that commitment executable; Work acts under current permissions and exact approvals; observations
and Outcome feed a fresh assessment. Current business achievement alone permits canonical closure.
Execution completion, an answered question and causal credit are separate facts.

Every committed result must be consumable immediately and after restart, subject to current access.
Permitted changes made by publishing that result must not invalidate the result itself. A saved
result remains readable history when circumstances change; new actions still require current input,
Goal, approval, tool, budget and pause checks. Recovery must reuse confirmed identities and charges.

## Deepest systematic cause

The system has no consistent shared distinction between:

1. **Saved-result authorization:** integrity and today's permission to its complete original inputs.
2. **Current applicability:** whether its dependencies still describe the situation being acted on.
3. **Committed continuation:** which dependency changes are the exact result of its own admitted
   publication/execution, with native receipts proving that relationship.

`QuestionAnsweringService.reauthorize` combines the first two. `require_current_coverage=False`
only skips coverage comparisons: inquiry inputs are still compared with their live pre-publication
state, and Goal processing warnings are still compared. Other paths already separate these
concepts: historical feedback authorization, Outcome readback, explicit adoption transaction IDs,
exact approval-change receipts and tool output authorization/currentness. The policy is fragmented.

A second gap is incomplete dependency fencing: a delivered Gap generation is sometimes treated as
proof of current input, while required-source changes and pending source-change events have separate
lifecycles. A reader must validate the input set actually required now, at the operation's fence.

The verification gap is equally concrete. The selected test
`test_answered_native_inquiry_settles_once_from_cited_original` publishes an assessment, checks the
inquiry resolved, and replays refresh status. It never calls current/history read, Next, Work or the
pursuit consumer. The 323-case gate therefore includes the producer of this failure while omitting
its required consumption transition. Counts and test names do not establish lifecycle coverage.

## Findings and evidence strength

| ID | Finding | Evidence and consequence |
| --- | --- | --- |
| F1 | Publication invalidates its own input receipt | **Captured and natively reproduced.** Gap publication resolves an inquiry, then pursuit readback rejects the old open-inquiry receipt. The model's valid not_achieved assessment is durable but unusable. `goal_gaps.py:554–615`, `goal_pursuit.py:1936–1942`, `investigations.py:731–780`. |
| F2 | Historical reading still demands mutable inquiry currentness | **Natively reproduced.** The latest published assessment fails both reauthorize modes, disappears from Gap history, while the same originals pass historical-feedback authorization. `answering/service.py:862–969`, `goal_gaps.py:784–807`. Processing warnings also remain unconditional at the end of reauthorization. |
| F3 | Saved/adopted Next recovery can fail before its intended historical fallback | **Natively reproduced on the original adopted read Next.** `GoalNextService.read` leaks SemanticRunConflict; it catches GoalNextConflict/QuestionAnsweringError, while this error belongs to another family. The same shared path supplies accepted Work/preparation origins. The earlier completed blue Work's source custody still reads successfully; not every old Work is affected. `goal_next.py:292–323`, `goal_pursuit.py:531–592,1018–1051`. |
| F4 | Publication's final inquiry validation is outside the inquiry-writer fence | **Source-grounded race; native interleaving gate required before patch.** Gap reauthorization occurs before its publication transaction. The transaction takes Goal/routing locks; the inquiry writer takes the tenant lock and validates open/visible status, not the original read digest. External progress can occur between precheck and settlement. An own-run-only exception would risk concealing that progress. `goal_gaps.py:554,582–615`, `goal_gap_store.py:79–89`, `investigations.py:959–989,1216–1268`. |
| F5 | Closure does not explicitly bind the latest mandatory source set or undelivered changes | **Source-grounded; native failure gates required.** Supplying sources during active/close replaces required_source_ids but retains close/assessment_id. Closure checks the stored Gap generation and Goal version, without comparing the current native GoalAssessmentContext/source heads or explicitly catching up relevant pending changes. Existing coverage checks may catch some changes; they do not establish the missing source-set obligation. `goal_pursuit.py:2198–2246`, `goal_pursuit_closure.py:34–47,81–112`. |
| F6 | Current supporting-question/reply paths reuse frozen issuance as current state | **Source-grounded; native gate required.** Gap readback returns admission.questions verbatim. Fresh clarification checks issued ID and latest assessment, but does not check that the canonical inquiry is still open. A newly opened output inquiry is not necessarily in the answer's input receipts, so the generic input guard cannot stand in for this check. `goal_gaps.py:828,897`, `goal_clarifications.py:305–386`. |
| F7 | Existing native qualification stops at producer prefixes | **Test-source confirmed.** Settlement refresh status passes, but downstream authorization is not asserted. Scripted full-loop models need explicit valid side-effect variants, rather than only the default no-settlement answer. `tests/goals/test_goal_pursuit_assessment.py:109–187`, `scripts/qualify_goal_work_loop.py:22–68`. |

Read-only native results on the retained case:

- Current answer authorization: SemanticRunConflict.
- `require_current_coverage=False`: the same conflict.
- The same receipt as historical feedback: authorized.
- Current Gap: unavailable; published assessment `gga_50d7b4d9d867801544a1e095d111296f51baaa39`
  is omitted from its history response.
- Next preparation: needs_gap_refresh.
- Original adopted read Next: SemanticRunConflict.
- Original completed blue Work input custody: completed and readable.

The inquiry was open in the original bundle and is now resolved by exactly this assessment's
question_run_id. Its original sources are still authorized. These probes do not reproduce F4–F6;
those remain source-grounded obligations to prove before implementing corresponding changes.

## Complete lifecycle boundary inventory

| Producer / committed change | Immediate and later consumers | Required validation / recovery | Current position |
| --- | --- | --- | --- |
| Goal declaration/version and pursuit admission | assessment, Next, origins, closure, successor | Same declared abstract target/version; fresh actor/scope; no implicit resume | Existing boundaries retained; include revision controls |
| Semantic terminal answer / release receipt | Gap/Next/Outcome publisher; cached answer/replay | Complete typed receipt, original visibility and pre-publication current inputs | Shared authorization fix applies here |
| Saved Ask conversation / interrupted finalization | display, stored-answer recovery, native message/Goal/Work finalizer | Frozen conversational history stays readable; current answer caches remain current; finalization retains fresh native action authority | Include both computed coverage-switch consumers in answering/product_requests.py |
| Gap plus admitted inquiry openings/reuse/settlements | current/history Gap, prior leads, clarification, Next, pursuit assess/close | Valid post-publication state; history remains historical | F1/F2/F4/F6 |
| Next publication and atomic acceptance | handoff, owner wait, child wait, historical read, retry | Exact proposal and native destination/expectation; fresh adoption once | Preserve fence_next and native adoption/approval provenance; F3 |
| Draft/compiled method/PreparedWorkCommand | admission, Work inputs, saved-method reuse and recovery | Exact reviewed values, references, tool scope and native origin | Existing authoring/preparation readers retained; test with changed inquiry dependencies |
| Human approval/requester reply | exact pending action and resumed Work | Actor, action, arguments, thread/question/version; approval is not Goal achievement | Preserve exact approval receipts; F6 for Goal inquiry replies |
| Action prepared/sending/confirmed and Work results | execution continuation, reconciliation, observation, readback | Reconcile same command; no repeated write/charge; authority independent of output currentness | Existing journals and result refresh retained |
| Work completion and observation Evidence | reassessment and Outcome | Confirmed business originals; completed Work alone cannot close | Preserve native observation IDs and publication idempotency |
| Outcome publication / expectation promotion / Gap invalidation | feedback, fresh Gap, parent/child continuations, historical Outcome | Historical original authorization plus separate freshness; preserve causal uncertainty | Existing Outcome/feedback split is a reference pattern |
| New required sources or relevant source revisions | active/waiting pursuit, current assessment, closure | Latest mandatory originals must be assessed before closure | F5; retain pending/confirmed effect identities |
| Canonical Goal closure plus pursuit achieved | terminal read, lost-response replay, worker | Atomic once-only closure at a valid current-input fence | Existing atomic transition retained; strengthen F5 proof |
| Reserve/contact/settle, pause, expiry, fresh restart | every dispatch and recovery path | Known/unknown charges preserved; no new contact from proof alone | Existing source/budget/pause guards retained; no spending change |

Saved-method Action, oneoff Action, operational-read Action, factual-new/reused Question, owner
choice, managed child and no_next keep their existing executability rules. This plan changes no
Next option set, tool scope or unsupported/new-child policy.

## Minimal ordered implementation

### 0. Establish the failing lifecycle cases first

Extend the existing settlement test through actual current read, historical read and Next
consumption. Add the not_achieved and achieved pursuit branches using existing worlds. Add the
F4–F6 state/interleaving cases before patching those paths. Preserve every current positive and
negative assertion. A suspected gap that an existing fence already prevents needs no new guard.

Acceptance: reproduce F1–F3 through the public native boundaries; record exact failures for F4–F6
or identify their existing effective protection. Model adapters remain forbidden.

### 1. Make saved authorization distinct from current applicability

In `answering/service.py`, retain strict `reauthorize` for current/pre-publication use and add one
explicit `reauthorize_saved` entry point sharing its integrity/access implementation. Saved reads
use the existing historical exposure/inquiry authorization, while retaining principal, receipt
integrity, complete uncited support, identity, capability, native snapshot/ACL and revocation checks.
Processing freshness comparisons belong to current use, including Goal processing warnings.

Replace all literal and computed uses of require_current_coverage with the intended operation.
Current search/answer/adoption retains current checks. Saved Gap/Next/Work/clarification provenance
uses saved authorization; effects retain their separate current Goal/adoption/tool/approval fences.
There are eleven explicit/computed coverage-switch call sites, including two in
`answering/product_requests.py`. Keep ordinary current-answer caches strict. Frozen user-message
answers use saved authorization, while interrupted/replayed message finalization still requires
its exact current native Goal/Work/reply target and idempotent action receipt. Preserve the existing
own-reply correction path without labeling an old assessment current.

Normalize mutable-input conflicts at the answering boundary into one typed
`QuestionInputsChanged` within the question error family. Preserve access denial as denial.
Remove string matching for this failure family; callers must receive historical/stale/denied
results consistently instead of an escaped semantic exception or a disappeared authorized record.
No automatic retry policy is added.

Acceptance: G1–G3 and G10 below. In particular, changing an inquiry preserves authorized history,
but never authorizes adopting an obsolete Next or dispatching a new effect.

### 2. Give every Gap consumer one publication-aware authorization path

Add `GoalGapService.reauthorize_assessment` and route Gap current/history/prior leads, Next's Gap
dependency, pursuit assessment/closure, Goal Work assessment custody and clarification through it.
It must not call `get` recursively. Current use validates the exact native view/Goal and the
published answer; saved use retains the immutable assessed record and current access.

For current use, permit only the exact inquiry settlements committed by this publication. Reuse:

- the published GapAssessment and its exact ReleasedQuestionAnswer;
- the existing admitted/rejected inquiry-admission row;
- answered_inquiries, its cited Evidence and deterministic native effect ordinals/digests;
- the canonical inquiry's status and last_effect_run/ordinal/disposition/digest;
- the frozen change snapshot and existing bounded, access-filtered change provenance.

A native helper derives this permission from stored publication/admission/effect records. The
model cannot supply an exemption list. A matching run ID alone is insufficient. Foreign progress,
missing/rejected admission, a different effect digest, later external changes, or revoked support
must not receive an own-publication exception. The complete original answer/receipt remains byte
identical. There are at most three answered inquiries per assessment.

Move final inquiry validation inside the publication transaction under the existing inquiry writer
fence, using the established lock ordering. Then publish the assessment and admit its effects in
the same transaction. Revalidate before mutation, not by waiving all changes afterward. Preserve
rejection/savepoint behavior and obsolete/failed result handling. Use existing native metadata;
no new database, table, event bus, general workflow engine or blanket historical waiver is planned.
Older receipts without sufficient native proof remain historical and cannot mint current authority.

Acceptance: G1, G4, G7–G9. The captured assessment must become readable/consumable through native
read interfaces without rewriting it, reopening its closed model allowance or rerunning its answer.

### 3. Bind terminal decisions to the inputs required now

In `goal_pursuit.py` and `goal_pursuit_closure.py`, validate the published assessment against the
current native GoalAssessmentContext: pursuit/Goal/version plus the canonical required Evidence
identities and roles, current source heads and relevant observations. Do not use wall-clock or
quota changes as semantic input changes. Treat an assessment missing newly required originals as
stale before Next/closure; do not mutate or erase a confirmed intervention.

At canonical closure, check relevant, authorized changes since the assessment's frozen snapshot,
including pending change deliveries, under the existing short transaction/fence. Reuse the scoped
change-query/fencing logic already used by Next; preserve bounds and privacy. A change already
visible at the closure fence must not be ignored because a worker has not delivered it. Concurrent
writers must have a valid serial order or cause a rollback/conflict; never leave Goal and pursuit
partially closed. Recognized own-publication effects remain permitted by their exact proof.

Use the existing explicit replan recovery for typed stale-input failures across affected phases.
Keep unknown usage/effects, revoked authority, exhausted capacity and human pauses held. This does
not authorize a model retry, a fresh job, a changed Goal or continuation of any closed allowance.

Acceptance: G5/G6/G8/G9/G10. Achievement and causal attribution remain independent.

### 4. Resolve current question outputs and fresh replies by canonical identity

In `goal_gap_inquiries.py`, add one bounded authorized lookup for the known admitted inquiry IDs,
using the existing investigation store and its support/identity visibility checks. This is a
current projection, not a new source of truth or a fuzzy retrieval query.

In Gap readback, distinguish current-question projection from the immutable as-assessed history.
Current question lists omit closed/superseded/inaccessible needs. History retains its original
text and issuance. Keep the existing public response shape; no frontend enhancement is planned.

In `goal_clarifications.py`, a fresh supporting-inquiry reply must target a current open native
inquiry under the current Goal/assessment and authorized actor. Check that state at the native
write fence. Existing exact reply replay preserves its original Evidence ID and text under saved
source authorization, even after legitimate resolution; it must not reopen the inquiry or create
a second reply. Root Goal factual reports retain their separate existing rules.

Acceptance: G3/G4/G8. Add no mandatory user classification or new approval interaction.

### 5. Make the qualification gate enforce the missing lifecycle obligations

Extend the existing qualification selector with explicit named lifecycle cases, rather than
adding another test framework. Add `tests/product/test_goal_work_publication_lifecycle.py` and the
existing `tests/goals/test_inquiry_input_provenance.py::test_large_input_closure_admits_and_survives_native_access_correction`
(source/document/object variants) to NODES; retain the already selected settlement test and other
current cases. The changed node list/source hashes already invalidate older proof receipts, so a
new proof schema/version is unnecessary. Bind those cases to the affected producers/consumers in the table
below. Tests must exercise native publication, subsequent consumption, explicit continuation and
fresh-process replay, not stub the authorizers or patch the result to ready/current.

Use focused cases during implementation, then one final current-source gate. Reuse matching
unchanged proof; do not rerun unrelated frontend or application suites. Model dispatch must reject
missing/failed/stale/foreign proof before reservation/contact. A passing proof still grants no
model authority and makes no claim of broad autonomous or company reliability.

## Exact native acceptance gates

All tests use synthetic native fixtures, provider-forbidden adapters and existing authority. Exact
node names below are the proposed implementation targets, not claims that those tests exist today.

| Gate / target | Native sequence and required result |
| --- | --- |
| G1 — extend existing `test_answered_native_inquiry_settles_once_from_cited_original` | Read open inquiry → publish cited Gap resolving it → current Gap read is current → Next prepare/resolve consumes it → permitted Work begins. Same assessment/answer digest and one settlement. Repeat with achieved → canonical close. G4/G10 cover explicit correction after external-change rejection. |
| G2 — `test_saved_goal_receipts_survive_legitimate_inquiry_changes` | External progress, resolution, rejection, expiry and supersession → old Gap/history/Next/source custody remain authorized historical records; latest changes require reassessment for new effects. Missing support, private Evidence/Object/identity and native ACL/snapshot denial still deny. No source text or receipt is rewritten. |
| G3 — `test_current_question_projection_and_reply_use_canonical_state` | Newly admitted question → resolve it without delivering the Gap change event → current list omits it and a fresh reply is rejected actionably. Existing reply replay returns its original Evidence once. Valid open-question reply and subsequent assessment still succeed. |
| G4 — `test_gap_publication_fences_interleaved_inquiry_changes` | Controlled external writer between semantic answer/precheck and publication → serialize and revalidate, or reject/obsolete without partial settlement/current publication. Own settlement succeeds and can be consumed. Same-run wrong ordinal/digest, another run and rejected admission never qualify. Retry uses native explicit recovery and preserves every charge. |
| G5 — `test_new_required_original_blocks_old_achievement_closure` | Reach active/close from achieved Gap → supply another already-stored authorized original as mandatory input → closure cannot use the old assessment. Use already stored data to isolate this from coverage/ingestion timing. Explicit native reassessment includes the new context, then closes only on its valid achievement verdict. Same Goal/version; zero repeated effects. |
| G6 — `test_closure_checks_undelivered_relevant_changes` | After achieved assessment, commit a relevant watched source revision with delivery intentionally pending → no closure from the old snapshot. Unrelated/private events cannot block or disclose private existence. Source/owner revocation denies. Inject closure-fence concurrency: valid serial order or complete rollback, then once-only native closure/replay. |
| G7 — `test_published_gap_flows_through_every_supported_next_route` | Parameterize saved Action, oneoff Action, operational read, factual new/reuse, owner choice, managed child and no_next. Each starts from a Gap with real inquiry side effects. Reach actual Work/Decision/dependency wait as applicable; native response/observation resumes the same route. no_next waits without idle spend and wakes on relevant evidence. |
| G8 — `test_goal_lifecycle_commit_ack_recovery` | Lose acknowledgement after semantic completion, Gap+inquiry commit, Next acceptance, reviewed draft/compilation, Work issuance, reusable method Learning/binding publication/activation, exact approval, confirmed action, observation, Outcome promotion and canonical closure. Reconstruct fresh services/processes; reuse the committed IDs/results/decisions. No duplicate write, publication, approval or charge. Unknown effects/usage and pauses remain held. Reuse existing matching fault gates instead of rebuilding them. |
| G9 — `test_goal_loop_settles_inquiry_and_completes_after_unsuccessful_work` | Abstract same-Goal case: first approved Work completes but measured failures stay18/100 → Gap settles consumed inquiry → current Next/authoring/Work continue → exact second approval and copper effect → independent0/100 → canonical Goal closure and cold read. Separate achieved case leaves causal attribution inconclusive/open. All required originals survive the loop. |
| G10 — `test_stale_inputs_are_typed_and_recoverable_without_authority_expansion` | Current stale input yields typed conflict/replan; saved read yields historical; inaccessible original yields denial. Exercise native APIs plus affected backend response adapters. Explicit replan completes under its existing finite test authority. No model contact from diagnosis, history, replay, idle wait or failed authorization; no string-based recovery decision. |
| G11 — existing source/allowance gates extended to the named lifecycle cases | Missing/failed/stale/foreign proof blocks before provider construction/reservation; closed allowances stay closed; exact limits, known/unknown settlements, source restrictions and human pauses survive native replay. Collection must include the new cases with no skips. |

G7 is a finite route matrix. G8 uses every durable commit boundary in the inventory. Apply mutation
controls only to routes whose inputs are actually affected; no unbounded Cartesian test expansion.
Each case asserts durable native consumer state and effects, not only an internal flag or rejection.
The actual-model trial remains a separate later qualification after explicit bounded authorization.

## Cleanup and completion criteria

- Added: one saved-authorization entry point, one native publication-aware assessment reader,
  typed stale-input normalization, bounded canonical-question lookup and focused lifecycle gates.
- Modified: existing publication/closure fences and affected consumers; existing native proof
  selector to include the explicit lifecycle obligations and exclude incomplete earlier qualification.
- Removed: the ambiguous require_current_coverage switch after all literal and computed callers
  migrate; duplicated Gap reauthorization calls; string matching for this stale-input family.
- Preserved: native original receipts, failed bundles, Goal/Work/action IDs, exact approvals,
  historical migrations, finite grants, journals, causal uncertainty, human pauses and all charges.
- SQL schemas/migrations/configuration/dependencies: none planned; current native records already
  contain the necessary identity/effect/change provenance. No temporary feature flag or dual path.
- Frontend/browser/company connectors: unchanged and deferred. Backend response shape remains stable;
  typed error/source guards and current-vs-historical content get native/API contract checks.
  The two shared Ask request consumers receive native finalization/replay checks because they use
  the same changed authorization API; no unrelated UI or browser suite is added.
- Old incomplete publication records remain immutable. Insufficient proof permits authorized history,
  not fabricated current authority; fresh assessment requires its own still-valid authorization.
- Retire only owned temporary synthetic test databases after compact receipts and exact OID/client/
  catalog checks. Retain the original unfinished case and its 22 charges; reopen no allowance.
- At implementation closeout, update current/journey and meaningful reusable learnings. Update
  decisions only for a material resolved choice, TODO only for explicit agreements. This audit
  creates no new runtime deferral or readiness claim.

Completion means G1–G11 pass through their real native consumers with the source-bound gate current,
with no remaining unmapped producer/consumer in this inventory. That establishes the named native
lifecycle contract. Broad semantic reliability, frontend and production operation remain separate.
