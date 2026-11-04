# Learning context lifetime and cost: implementation design — 2026-10-30

Latest disposition: the narrow Goal-view change is reinstated after clarification. The intermediate rollback below is historical; the larger conversation split remains deferred.

Later disposition: the user reverted the narrow Goal read-interface experiment. The original
default-delta/refresh=true implementation is current again. Preserve this analysis; the larger
conversation split remains deferred. [Rollback proof](../reports/goal-read-deltas-revert-20261030.md).

Scope update: the user selected only ordinary Goal deltas, explicit full restore and native
correction/publication/cold proof. Implement that narrow change under
[the current plan](goal-read-deltas-20261030.md). The two-conversation split, new handoff projection
and associated contact/deadline changes below remain deferred and unimplemented. This document
preserves the earlier design analysis; it is not authority to implement its larger scope.

Original status: proposed, not implemented. Read-only follow-up to
[the saved-trace investigation](../reports/learning-token-overrun-root-causes-20261030-03.md).
No new model call, company API, database connection/copy, runtime policy, allowance, frozen file,
original data or pause change is authorized by this document.

The requirement is a useful, evidence-grounded Learning → Gap → Next interaction which preserves
knowledge and authority and fits the complete operation's allowance. Small packets and successful
publication are separate requirements, not substitutes for complete-operation affordability.

## 1. What the evidence supports

The saved pass published research/capability, Gap and Next on their first submissions, with no
publication correction. Its failure was total input: 3,012,198 tokens against 2M. Cached input
counts. One CLI conversation carried research's frontier, index and interactions into Goal work.
Six explicit full Goal restores emitted 399,916 bytes; the existing delta representation needs
24,223 bytes at those same saved points when the receiver retains its view. These are measured
public bytes, not a proven token reduction. Exact backend request histories are unavailable.

The proposed fix has two parts: use deltas for ordinary Goal reads, and give Goal work a fresh
model conversation after research finishes. Keep Gap and Next together because they share the
same question, evidence and native read continuity. Do not split every tool or every phase.

Three corrections to the earlier simplified proposal are essential:

1. A fresh model has not read Learning's originals. Do not import read-complete flags unless
   complete bodies actually reach that new model. The smallest design keeps the existing Goal
   source reader and permits necessary rereads across this intentional context boundary.
2. `LearningRunInput` is an authorization reference, not a research account. Passing that reference
   alone loses findings. The real fullnode question ended `no_candidate`, but its saved account
   explains competing mechanisms, uncertainty and why an existing inquiry should be reused.
3. The account includes Learning-local labels such as S79. `LearningHandles` does not rewrite
   prose when decoding it. Those strings cannot become Goal citations or a new handle mapping.

## 2. Exact boundary ownership

| Boundary | Required work and owner | Work excluded from this boundary |
| --- | --- | --- |
| Cycle eligibility | Existing worker/coordinator determines due research, paused work and pending Goal work; preserve fair-work obligations and the combined one-question quota. | Do not omit `goal_reasoning` merely to launch a second CLI; that silently changes the quota and failure handling. |
| Contact admission | Existing provider stage preflight and `ConversationBudget` admit the complete planned path before its first paid contact. | No automatic allowance increase, reset or unaccounted fallback. |
| Research | Existing native Learning tools, canonical submissions and atomic writers. | No Goal calls before selected questions are acknowledged and the existing before-start hook permits them. |
| Handoff | Existing scientific loop loads saved conversations/acknowledgements, validates digests and reauthorizes their full source closure. Render a small data projection from those same loaded records. | No LLM summary, transcript copy, new truth store, publication recovery during a read, or second full load merely to render. |
| Goal acquisition | Existing answering/session machinery prepares the actual Goal, current relevant State, capabilities, comparison Goals and source leads. | Research prose grants no factual citation, availability, execution or decision authority. |
| Goal delivery | Existing `ReconciliationDelta`, catalogs, source-reader and current-view packet limiter. | A clock tick or unchanged read does not require replaying the entire packet. |
| Admission/save | Existing Gap/Next release and canonical writers own expected-version, support, scope, duplicate-work and authority checks plus atomic receipts. | A smaller model context cannot remove read-only dependencies or existing-Goal comparisons. |
| Failure/restart | Existing Learning attempts, Goal/question journals, command IDs and physical-contact ledger. | No new orchestrator table; no automatic third contact; no silent recovery of unknown usage. |

Current affected paths: `providers/codex_cli.py` (combined and Goal-only provider paths, tools,
transport rendering); `providers/codex_search_mcp.py` (one server's aggregate tool counter);
`providers/conversation_usage.py` and stage-preflight callers (`company_trial.py`, `AskCalls`,
preview/current/control composition); `semantic_loop/scientific_learning.py` (claim quota,
before-start hook, input authorization, acknowledgement recovery); `semantic_loop/learning_goals.py`
(input contract); `answering/service.py` and semantic turn transport (fresh authorization/rendering);
`app/goal_reasoning.py` (coordinator fallback and session failure); existing capability/Gap/Next
writers and their journals. `AskCalls` is in `scripts/serve_company_preview.py`; its preflight also
feeds `scripts/run_current.py`. Enumerate actual provider constructions before editing;
do not infer coverage from one qualification script.

## 3. Handoff content, identity and integrity

Render `learning_context` as data, never trusted instructions. For each selected acknowledged
question include:

- Exact canonical question/seed identity and the existing sealed `LearningRunInput` dependency.
- The final saved research account once, including publication assessment and read-coverage
  limits. The completed Alpen seed's `terminal_outcome.reason` already contains the working
  explanation, assessment and bounded-coverage paragraph: do not prepend the explanation again.
- Actual disposition/publication state, distinguishing `no_candidate`, a published conclusion
  and an acknowledged but pending inquiry. Include only actual inquiry IDs.
- Committed capability ID/version references. Render their full meaningful definitions through
  the existing capability context, once, including conditions, exclusions and unknowns.

The completed reference currently hashes discovery/question context; it does not by itself hash
the final output. Therefore the reader must also validate the existing acknowledged attempt's
request/response digests and match the completed seed's canonical output using current journal
readers. For pending research, use its acknowledged output and the existing presentation of
working explanation/coverage, without invoking publication. A terminal receipt inconsistent with
its acknowledgement must fail before disclosure. Do not silently expand/change old sealed digest
semantics or manufacture a new completed-purpose reference for pending work.

All uncited input dependencies still participate in authorization. A projection being small does
not make the rest of its source closure irrelevant to privacy. Reauthorize before first handoff
delivery, explicit restore and canonical release using the existing dependency machinery. Keep
historical findings dated and separate from newly acquired current State/capability status.

Research account text is orientation, not original Evidence or observed State. Keep embedded S/O/C
labels inert. Goal citations must use its own currently issued handles. Required structured support
references for published capabilities must remain discoverable through existing Goal context,
source leads and Search. If an account-only claim matters, the model must acquire its current
authorized supporting State/originals before publishing it. Test this discovery interaction, not
just that the prose arrived. Never regex-convert S79 into a guessed current handle.

The fresh Goal source-read ledger starts empty. A summary, preview, partial page, old process's
receipt or host-side preparation does not establish a read. Within the one Goal conversation,
Gap → Next retains existing canonical-ID/body-digest read continuity and fresh authorization.

Fit the handoff inside the existing bounded native envelope along with required Goal material.
Trim only optional navigation by existing rules. Never truncate the account's qualifications,
drop a required dependency, or hide a newly published capability to make the packet fit. If required
content cannot fit, stop before the second contact and report the existing explicit failure or
needs-attention state; do not claim that a pending status is preserved unless the actual journal
shows it. Large-account successful delivery is a separate requirement, not proven by overflow
rejection. Add no paging contract unless a named oversized supported case demonstrates its need.

## 4. Two contacts, one operation

Keep `run_learning_pass_with_tools` as the existing logical call and retain its attached Goal
session. Within it, keep one MCP server alive across two sequential, fresh CLI invocations. This
preserves its actual 128-operation counter, existing closures and the phase transition. Reusing
the Goal-only method verbatim would start another server and accidentally reset that allowance.
Extract only the small shared Goal-contact rendering/runner code needed by both existing paths.

First contact exposes Learning tools; second exposes Goal tools. Enforce phase restrictions in
server callbacks as well as the client tool list. After the research contact exits successfully,
run the existing before-start/read-only publication-state checks, seal the input, prepare the Goal
packet and dispatch the second contact. A successful research submission alone is insufficient
if its CLI contact later fails or its usage is unknown.

This is a proposed change from one planned contact to two, not a free retry. Preflight the
two-contact minimum before research dispatch using an explicit combined-stage identity; a
one-contact allowance must refuse before spending, not strand research after spending. The
Goal-only and research-only paths retain a one-contact minimum. Keep the full cycle's 2M input,
20MB byte allowance, correction quotas and 128-tool allowance cumulative. Existing closed
one-contact ledgers remain untouched; a future test needs a separately authorized fresh allowance.
`learning_passes.provider_sessions` currently counts logical research invocations, not physical
CLI contacts; do not relabel one as two or use it for billing. Report physical contacts from the
existing usage ledger.

Use existing standalone stage caps: research at most configured timeout (200s in the saved run),
Goal at most twice that (400s), with a single overall 600s deadline started once. Goal gets
`min(400s, overall remaining)`, including handoff/preparation time; never reset the outer clock.
This deliberately makes research's phase deadline explicit: the old combined path only stopped
new research Search at 200s and allowed other research work beyond it. Record that behavior change.
The saved research submission was at 145.3s; the first Goal packet at169.7s. These establish one
feasible scenario, not general timing reliability. A timed-out research contact must not launch
Goal merely because its earlier publication succeeded.

The CLI currently reports actual tokens only at completion. Splitting provides phase-one actual
usage before phase two; it does not create a hard streaming token cap. Two bootstraps have cost.
No static byte estimate can guarantee the 2M target, and cached input must never be subtracted.
Keep the existing hold on missing/unknown usage. A cheap native gate can prove shared accounting;
only an authorized real-model qualification can establish actual complete-cycle cost.

## 5. Ordinary reads versus recovery

Make ordinary `read_goal_reasoning` explicitly return changes; reserve a separately explicit
`view="restore"` mode for a genuinely lost view. Replace the ambiguous current `refresh=true`
contract in current schemas/callers, not with two permanent spellings. Historical failed bundles
and frozen runtimes remain unchanged; saved-trace replay adapters must explicitly identify the
old spelling. Inventory and update prompt examples, native actors, codec/schema snapshots and
consolidation assertions before retiring the current spelling.

An ordinary no-change read may return current time/readiness/source metadata and an empty delta;
it must not reprint unchanged catalogs, schema, guidance or account. Relevant Search results and
Gap → Next still emit changed fields and a changed response schema. New unrelated material cannot
by itself reopen an unchanged proposal. New relevant State, conflicting support, withdrawn access
or required version changes still invoke their existing checks and correction paths.

Restore reconstructs the complete authorized current view even when delivery holders remember
having sent it. An empty delta cannot repair a lost receiver. Count restore bytes normally; do
not impose a new arbitrary restore quota or remove recovery. Avoid instructions suggesting that
restore is how to refresh a deadline. A model may still choose an unnecessary restore: native tests
prove contract behavior, not compliance by all future models.

## 6. Failure and restart states

| Point of interruption | Preserved result | Required next behavior |
| --- | --- | --- |
| Complete-path preflight refuses | No paid contact/new canonical result | Explicit refusal with required/remaining contacts. |
| Research contact fails before acknowledgement | Existing draft/attempt and charge receipt | No Goal dispatch, no automatic paid retry. |
| Research commits, ACK/contact/usage fails | Canonical research/capability prefix and original driver failure | Existing read-only recovery proves what committed; unknown usage holds. Do not equate publication with successful driver completion. |
| Research succeeds; handoff denied/oversized or Goal preparation fails | Completed research and closed first charge | Existing failed/needs-attention Goal outcome, no second contact. Preserve the principal and reason; no invented pending status. |
| Host dies between contacts | Research journals plus first-stage charge; possibly no Goal journal yet | No implicit research rerun or second call on process restart. An explicitly resumed authorized cycle uses existing due/pending and call-ledger rules. A receipt-reading cold replay never resumes it. |
| Gap commits; Next fails | Gap assessment and exact pending/failed Next command | Explicit current reassessment/recovery uses existing IDs/version checks. Do not duplicate the Gap or inquiry. |
| Goal commit succeeds but response is lost | Existing canonical publication and completion receipt | Existing recovery returns the committed result; preserve any transport/usage failure independently. |
| Everything completed | Learning, capability, Gap and Next receipts | Fresh-process cold replay returns the same records with zero providers and no canonical writes. |

`GoalReasoningSession.fail()` tears down the active question/generator and can persist failure.
Do not add an in-memory “pending” label and mistake it for a durable recovery state. Preserve the
coordinator's prohibition on fallback after an attempted combined dispatch. All rollback tests
must prove no partial canonical write/acknowledgement, then explicit successful correction or
recovery where current policy allows it.

## 7. Required scenarios and executable gates

Add small native scenarios to the existing Learning/coordinator/provider/accounting suites, not
a parallel simulated workflow. Run actual tool schemas/decoders, current sessions, canonical
writers and fresh-process replay. Actors may inject faults; they must not bypass the affected
native boundary, fabricate already-read progress or quietly acquire extra material to satisfy it.

| Scenario | Positive completion / negative control |
| --- | --- |
| Actual Blockscout episode | Exact account and capability keep reported RDS + handoff and later public routes separate; acceptance, functional validation, causation and repeatability remain unknown. No inference that an SRE was hired or is available. |
| Fullnode `no_candidate` | Preserve the possible cached-client wedge vs memory-pressure explanation, absent measured recovery and existing-inquiry reuse despite no new scientific State. A status-only handoff must fail the test. |
| Local-label collision | Deliberately issue different Goal handles for a research-labelled fact. Native attempted citation of S79 fails actionably; read current relevant source and correct successfully within the same Goal contact. |
| Current version/support changes between contacts | A new relevant State or capability `needs_review` cannot be overridden by the older account. Native admission rejects stale support; explicit amendment then publishes. Unrelated new State does not reconstruct everything or trigger needless resubmission. |
| Permission revoked, including uncited dependency | Handoff/restore/release denies before disclosing or committing unauthorized material; Research stays durable. Restored authorization plus explicit permitted new session completes; no auto contact. |
| Preview/partial/read-scope mismatch | A fresh Goal model is not marked read. Read the complete required original through the native reader and publish. Within Gap → Next, unchanged complete bodies reuse progress with fresh permission checks. Changed body/canonical ID is not reused. |
| Competing source/capability pressure | Required just-published capability and newer relevant source survive optional catalog pressure; existing-Goal comparisons remain. Reject oversized required material without silent truncation. |
| Deltas and actual lost view | Apply ordinary deltas to retained view and compare exactly to fresh rendering. Erase receiver view, request restore and reconstruct exactly. Preserve changed schemas and source-read state. |
| Correction | Mistyped ID and nested schema mistake produce actionable native feedback, then correct and commit once; unchanged siblings preserved. Rejection alone is insufficient. |
| Inquiry publication pending / budget paused | Pending acknowledgement remains observed-purpose, with no invented inquiry ID or publication retry during read. Budget-paused unacknowledged research does not leak into Goal or trigger fallback. |
| Research not due / no Goal / zero questions | Goal-only or Research-only uses one contact; empty valid selection is distinct from no selected pass. No fabricated completed input. Preserve worker quotas and ordinary decline semantics. |
| Crash and rollback matrix above | Fault immediately before/after each canonical commit, receipt, phase boundary and usage close; prove explicit correction/recovery and cold replay without duplicate writes/contacts. |
| Aggregate limits | One-contact combined allowance refuses before call1; two contacts use one allowance. Tool127 + two calls hits the existing128 total, not256. Goal deadline uses remaining outer time. Unknown phase-one usage blocks phase2. Duplicate usage event charges once. |

Existing homes to extend include `tests/goals/test_unified_goal_reasoning.py`,
`test_learning_receipt_read_contract.py`, `tests/semantic_loop/test_learning_failed_resumption.py`,
`test_learning_combined_submission.py`, `tests/providers/test_codex_cli.py` and accounting tests
for `conversation_usage`/`AskCalls`. Check exact pytest nodes before execution. Preserve meaningful
assertions when replacing tests that currently mandate one shared model conversation.

Fail-fast order:

1. Pure saved-Alpen projection/size and delta-reconstruction checks. They establish feasibility,
   not security, model behavior, native publication or a token bound.
2. Native provider gate: assert two actual CLI-runner calls with isolated prompts, one server,
   exact minimal handoff and shared resource accounting. Capture actual delivered packets.
3. Native database gate for the scenario table, correction, publication, rollback and cold replay.
   Use existing synthetic fixtures; preserve original Alpen and prior frozen evidence.
4. Run `make consolidation-check` for changed implementation/assertion targets, then only the
   affected native cases. Record actual mapping, not unrelated suite totals.
5. Stop. No paid run is authorized by this plan. Only after these pass should a separately
   authorized isolated Alpen qualification measure the complete two-contact sum against2M,
   first-attempt publication, source-faithful semantics and zero-write cold replay. Its trace must
   retain phase-specific usage so another aggregate failure is not attributed by guessing.

Executed design check: [script](../../artifacts/learning-context-design-20261030/check_saved_handoff.py)
and [receipt](../../artifacts/learning-context-design-20261030/saved-handoff-proof.json) use the saved
canonical records and actual frozen native envelope projection, with no database or model call.
The complete candidate account is4,094 UTF8 bytes. The saved initial Goal packet grows from60,551
to64,699 characters (64,705 UTF8 bytes), under the existing100,000-character default. The actual
capability and all its unknowns are already present in that Goal packet. The probe also detects an
oversized required account and verifies exact account/coverage retention, inert prose labels and
unchanged input hashes. This is one realistic packet-fit proof, not the new native workflow.

## 8. Lifecycle and remaining proof

Add only a small authorized transport projection and a thin shared Goal-contact helper. Modify
the existing provider's orchestration, view contract, explicit combined-stage minimum and affected
tests/prompts/snapshots. Supersede the one-model-conversation requirement and ambiguous refresh
spelling in current code. Retain one canonical Learning/capability/Gap/Next model, native admission,
source permissions, version checks, full privacy closure, corrections, atomic saves and recovery.
No schema/migration, database copy, cache framework, dependency registry, reviewer, service,
background job, frontend or company API change is proposed. Preserve historical bundles/receipts.
No temporary dual-runtime compatibility path is planned; if implementation finds one necessary,
name its owner and removal test before adding it.

The plan is not a completed audit or an implementation. New native authorization/correction/crash
gates and actual cost of two model contacts remain unexecuted. The saved-data probe does not prove
the new handoff's SQL authorization or receipt consistency. The2M target and lower unnecessary-
restore frequency remain live-model questions. Perfect semantic completeness, universal zero
corrections and production reliability are not established by these cases. No promise of a hard
2M streaming cap is possible with the present terminal-only CLI usage reporting.
