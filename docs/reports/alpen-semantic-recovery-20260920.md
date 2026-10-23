# Alpen semantic recovery: implementation and bounded qualification

2026-09-20. The original Alpen run remains paused. This is a partial qualification result,
not a successful full recovery or permission to resume the frozen 50% prefix.

## Implemented boundaries

- Terminal execution and semantic success are separate receipt/status counts. Unresolved
  abstentions stop continuation; published routes alone no longer establish exact batch completion.
- Ordinary inquiries no longer expire because unrelated intake advances a global Evidence sequence.
  Explicit closure and historical lifecycle fields remain intact.
- The company CLI selects the existing shared identity/State/Goal conversation, with every physical
  invocation, including internal provider repair, budgeted and recorded. State-only remains an
  explicitly frozen component/historical profile. The actual full envelope is checked before calls.
- Migration `evidence/009_explicit_reassessment_routes.sql` permits named, linked reassessment
  routes while preserving original intake uniqueness and original outcomes. The helper verifies
  visibility and currently supports only unguarded Assimilation. Recovery runs select exact route
  IDs on clones; no generic-worker handoff of mixed historical/reassessment queues is qualified.
- User-authorized inferred pursuits reuse `standing=inferred` as proposed Goals. Wire, admission,
  persistence and lifecycle now support it. Model lifecycle updates preserve standing and cannot
  promote proposals to declared intent. Next execution, decisions and delegations require declared
  standing. The frontend labels inferred Goals as proposed. No adoption API or new Goal schema is
  introduced. Prompt versions are v82/plain and v83/native; old preflights cannot silently execute
  the changed policy. Deferred State-length wording was not changed.

## Deterministic proof

Focused tests passed for Goal grounding, independent State preservation on rejected Goals,
proposal lifecycle and exact replay, admission/store rejection of implicit promotion, native wire
and frozen-review preservation, Next denial, neighboring decisions/delegations, shared exact-route
execution, reassessment staging/replay, missing-membership rejection, abstention reporting,
physical-call accounting, lookup forwarding and inquiry lifecycle. No broad full-suite claim.

Ruff, mypy on nine affected implementation modules, public API snapshot and frontend TypeScript
checks passed. Historical migrations, unrelated working-tree edits and failed artifacts remain.

## Live proof and failures

Private artifacts: `~/fyralis-company-trial-alpen/semantic-recovery-20260920/`.
`qualification-status-v1.json` records immutable receipt hashes and database counts.
All model calls used `gpt-5.6-sol` at medium reasoning.

1. Clone1 rejected the joint envelope at 150,954 characters before invoking the model. Preserved.
2. Clone2 used a reviewed 200,000-character limit. Its first invocation timed out at 120 seconds;
   the resumed journal succeeded with a 300-second timeout, reused accepted identity decisions,
   wrote three State effects and replayed with zero model calls.
3. Clone3 reassessed two historical records through linked routes. It corrected STR-3847 to Done
   and closed the superseded pending-testing State. It created no Goal and used no native Search.
4. After the explicit inferred-Goal policy decision, clone4 reassessed the CEO Office Hours source
   and clone5 reassessed the Stefano/Tarek QA planning source, one physical call each. Both
   completed as no-change with zero Goals. Saved requests contain the new inference guidance,
   source text, Goal capability and an empty complete Goal catalog. Thus missing capability or the
   former inferred-standing rejection cannot explain these two omissions. The exact semantic
   reason for not proposing Goals is not proven. Do not classify this as successful extraction.
   The final batch replayed with zero calls.

Five physical calls total: one timeout without complete reported usage and four completed calls.
Known reported input: 1,165,644 tokens, including 947,328 cached (218,316 uncached). The timeout
makes these a lower bound on total usage. Native conversation turns can cumulatively exceed the
initial rendered-envelope token estimate; the physical-call cap is not a reported-token cap.
Do not expand into a broad retry campaign based on these samples.

## Preserved data and remaining gates

Original `fyralis_alpen_20260920_run5` remains at 63 State-writing batches, 11 abstentions and one
retryable batch; 336 State effects, 566 State versions and zero Goal versions. Clone5 has 340 State
effects, 571 versions and zero Goals. Original routes, journals and receipts were not reset.

Frozen prefix inventory: 1,746 batches / 13,158 Evidence, including 63 State-only processed batches,
11 abstentions, one interrupted batch, one membership hole and 1,670 untouched batches. The
historical membership hole covers twelve published routes. Successful clone canaries do not repair
these original prefix outcomes or establish full company understanding.

Remaining implementation-plan gates: reliable live pursuit extraction; live required inquiry
lookup/repair and non-trigger Search; complete historical omission/malformed-State reassessment;
effective recovery coverage accounting and product inspection; safe continuation handoff. Broad
resumption and monitor activation remain gated. Proposal adoption is a separate unimplemented
product operation, not an inferred transition granted to the model.

## Lifecycle closeout for this increment

Removed now: inferred-standing admission/storage prohibition, publication-only completion inference,
and unrelated-ingestion inquiry expiry. Modified: company composition, provider accounting, Goal
wire/lifecycle/execution boundaries, original-route consumers, current docs and focused tests.
Added: linked reassessment migration/helper, provider adapter, clone receipts and this report.
Preserved: original databases, all historical migrations/contracts/receipts, failure clones, explicit
State-only component profile, historical expiry fields and the earlier repair round. No new worker,
queue, automatic retry framework or proposal store. Expiry fields remain historical compatibility;
any future removal requires migration and replay evidence, not immediate deletion. Current plan and
journey retain incomplete gates; this increment does not mark the whole recovery complete.


## Follow-up: independent pursuit review and identity lookup (2026-09-20)

The user authorized further extraction repair. v84/plain and v85/native require source-by-source
pursuit review before State staging; they explicitly separate an existing State target from an
existing Goal, retain uncertainty and prohibit guessed owners or manufactured Goals.

Two additional physical calls completed on preserved clones6/7. The prompt-only comparison still
created zero Goals, but exposed a concrete identity failure: broad Alpen lookup overflow also
invalidated checks for the two narrow person names, and application regrouped saved checks.
The model withdrew the attempted identities. Shared lookup/application now check each name
independently, union candidates under the existing 128-candidate budget and leave the broad name
unchecked. A real PostgreSQL regression with 65 broad matches proves narrow creation plus replay.

The second live comparison created Stefano Pepe and Tarek Elmougy successfully, without identity
withdrawals, but again returned an empty Goal group. Therefore the identity repair is proven and
Goal extraction remains unqualified; it would be incorrect to call the omission fully solved.
Exact final-batch replay used zero calls. `goal-extraction-followup-status-v1.json` preserves
receipt hashes, lookup scopes, withdrawal reasons and final outputs privately.

These two calls reported 843,226 input tokens, including 745,600 cached, and 7,820 output tokens.
The announced two-call cap was honored. Private capture of submitted State-review envelopes and
review results is implemented/tested in the existing qualification provider to expose future
Goal omission judgments. It does not record hidden reasoning or change general transport logging.
One additional diagnostic call has been requested; no invocation is authorized merely by waiting.

Focused provider/admission/prompt tests, company receipt checks, shared-identity and compact identity
regressions, Ruff, mypy, API snapshot and diff checks passed. No schema/migration or new model stage
was added in this follow-up. Original Alpen/monitor remain paused. Live false-positive calibration,
reliable Goal extraction, remaining recovery and product handoff are not claimed.


## Approved one-call diagnostic (2026-09-20)

User approved the additional diagnostic. Clone8 completed one sol/medium invocation under the
300-second limit and created zero Goals. Exact replay used zero calls. The first captured staged
submission already had `goal_updates: []`; subsequent amendments changed only State-review
acknowledgements. The model's source review recognized the testing objective but classified the
source as already covered by the existing State answer. No proposed Goal was rejected or lost by
normalization/admission/storage. The trace does not contain an independent explanation for the
empty Goal group; it cannot establish the model's unobserved reasoning.

This supports a review-contract gap, rather than another storage repair: the next executable
candidate is a required, separate source-level pursuit assessment (supported owner/outcome and
create/reuse/no-pursuit disposition with concise justification), independent of State novelty.
It should use the same conversation, retain negative examples and ordinary Goal admission, and
must not force any Goal count. That contract change has not been implemented or live qualified.
Do not spend more calls merely rewording optional guidance or retrying unchanged samples.

The call reported 223,352 input tokens, of which 178,432 were cached (44,920 uncached), and 2,906
output tokens. `goal-diagnostic-v1.json` preserves artifact hashes and the narrow verdict. The
approved extra-call allowance is exhausted. Original Alpen and monitor remain paused.

Cleanup: replaced the qualification-only review callback wrapper with CodexCliProvider's existing
opt-in `mcp_tool_result_sink`, which already records submitted State-review arguments and results.
No general raw-stream capture, hidden reasoning, new worker, schema or model stage. The v5 running
process retained its original wrapper trace format; that artifact is preserved. The replacement
hook and permissions passed focused tests, Ruff and mypy; API/diff checks remain clean. It records
future tool receipts only when the private artifact directory is configured.


## Required Goal assessment — implementation and bounded live result

Implemented under the authorized follow-up: Goal-enabled reconciliation now requires one
`goal_assessments` entry per trigger Evidence, separate from State changes. Each chooses update,
covered by an issued active Goal, or none, with a source-grounded reason. Parser checks exact source
coverage, active Goal references and consistency with operations. Missing/inconsistent reviews
produce a scoped Goal rejection; independent State survives, and a rejected Goal with no State is
not compiled as successful no-change. Existing canonical Goal admission remains authoritative.
Prompts advance to v86/v87; v84/v85 remain historical-readable. Direct typed Goal operations and
authenticated declarations are deliberately unchanged. No schema/migration, worker, new model
stage, public product API or permanent assessment projection was added. Existing private frozen
review receipts preserve the decision. Retired silent empty Goal lists on this source-review path.

Focused verification: 120 shared provider/application/Goal checks passed before the final dynamic
handle regression was added; final Goal reconciliation module passed 44 tests. Provider recording
and prompt-version checks also pass. The seven source-trial PostgreSQL tests pass after the live
reporting repair below. Ruff and provider-module mypy pass, and the contract snapshot matches.
The wider app-source mypy invocation encounters a separate existing/concurrent error in
`scientific_learning.py:3778` (string assigned where list[str] is expected); this increment does not
claim a clean whole-repository type gate or alter that unrelated Learning work.

Live v6 used fresh `fyralis_alpen_20260920_semantic_recovery9`, QA Evidence
`ev_2cbf35845212156a264b4dc86ce914de`, sol/medium, native v87, one physical call and a 300-second
timeout. Saved request contains the new contract. Initial review independently proposed a Goal:
Stefano's critical CLI bridge/deposit QA journey, preventing/detecting lost or stuck funds and
showing failures to users. It marked the pursuit declared, supported by the source's explicit
first-two-week focus and stated priority. This is observable pursuit selection, not inferred-pursuit
qualification. The proposal also linked the generic `product` Object
`h_f1d8a8c99e354c187a877070`, which appears in prior State but is not grounded by the Goal's basis
Evidence. Stefano's owner handle is grounded; the extra product link is not. Canonical admission
correctly returned `goal_object_not_grounded`; zero Goals and zero new State effects were saved.
An attempted creation for the unresolved source identity was separately rejected and withdrawn;
no incomplete identity lookup was waived.

The failed batch is `dcff8b838504f456dbbe1942e4f2b410`, disposition `unresolved_no_write`. The
controller then incorrectly demanded complete status while doing its explicitly failure-tolerant
receipt tally, masking the Goal rejection with a completion-membership error. Fixed only that
reporting branch: exact membership is still mandatory, failed batches remain failed, and ordinary
resume still stops on them. A regression exercises failed Goal -> written failure receipt -> blocked
ordinary resume. Original v6 log/database are preserved; no original controller receipt was produced.
`inferred-goal-observed-failure-v6.json` is explicitly a later summary reconstructed from durable
outcome and preserved transport events, not a replacement success receipt.

Actual replay of the failed batch passed with zero model calls and retained the failed outcome.
The invocation reported 261,603 input tokens, 215,680 cached, 3,450 output, 1,608 reasoning output,
and 108.185 provider seconds. The one-call increment is spent; no live retry was launched.
Artifacts remain private under `~/fyralis-company-trial-alpen/semantic-recovery-20260920/`,
including v6 preflight, request/review/events, observed-failure summary and replay.

Original run5 remains 74 complete, one retryable, 336 State effects and zero Goals; monitor is
PAUSED. Required review is implemented and live selection now observed, but saved live Goal
qualification, inferred-pursuit quality and full Alpen recovery remain open. The next evidenced
boundary is returning Goal-grounding rejection to the same review before finalization so the model
can remove or substantiate an unsupported extra link; do not weaken grounding or silently drop it.
No newly agreed deferral was made, so TODO is unchanged.


## Goal-grounding feedback and required native staging — authorized follow-up

Implemented a handle-level grounding precheck in the existing staging tool before the draft is
frozen. It reports operation indexes, unsupported Object handles, basis Evidence and supported
handles. No automatic semantic edit is made. The model can correct the proposal and resubmit the
complete envelope in the same conversation. Source bindings, exact personal authorship and inherited
Goal grounding are considered. Canonical admission remains the write authority and still checks
the full contract. The check is advisory, not a second authority. It does not promise repair of
every possible admission error or later context change. Once frozen, the original digest and State
amendment rules still apply.

A bounded live v7 check on fresh clone10 used native v89, sol/medium and one physical invocation
(maximum 300 seconds). It ran for 52.831 provider seconds, reported 97,438 input tokens, 64,000
cached, 1,751 output and 1,060 reasoning output. It never staged a proposal: the model classified
the source as a bounded two-week plan rather than a continuing pursuit and returned a direct
no-change envelope. The existing State-review guard rejected this as unsettled. No Goal or new
State was saved. `inferred-goal-result-v7.failure.json`, request/response/events and clone10 are
preserved. The batch `c438f93cb250e9dc1874dc4309ee3220` remains interrupted/running; this is not a
completed batch and zero-call completed replay is inapplicable. No retry/reset was performed.
Clone10 remains at 340 State effects and zero Goals inherited from the recovery lineage.

That failure evidenced a schema-level bypass. The final implementation closes it: Goal-enabled
native reconciliation must return only a reviewed-draft digest and host finalization rejects a
direct envelope. The complete staging submission schema is supplied in the prompt so narrowing
the terminal schema does not hide the tool's expected input. Ordinary native reconciliation and
both shared identity entry points use the same requirement. Goal-disabled native fast paths and
direct typed Goal operations remain unchanged. Native source review with no Goal updates must also
stage; the final response cannot bypass review by returning an empty Goal list. Final prompt
versions are v90/v91; v88/v89 remain historical-readable. No further physical call was made.

Final provider/native/identity-binding/reconciliation/prompt gate: 115 tests passed. The earlier
shared application and Goal-admission gate also passed. Tests cover unsupported-link feedback,
correction before freezing, retained independent State, valid author and inherited grounding,
rejection of regenerated frozen drafts, required staging even for no Goals, and identity exposing
existing Goals before review. Ruff, mypy on the three changed provider modules, contract snapshot
and targeted whitespace checks pass. This is deterministic qualification; the final mandatory-stage
version has not been live-qualified, and neither saved live Goal recovery nor inferred-pursuit
quality is claimed.

Lifecycle: added only advisory provider feedback; modified the three existing native composition
paths, prompt provenance and focused tests. Retired the direct-final bypass on Goal-enabled native
source review. No migration, persistent assessment schema, new public product API, worker or second
model stage. Preserved canonical admission, historical artifacts, original run and monitor. Updated
plan/current/journey/decision/lesson records; no newly agreed deferral, so TODO unchanged. Original
run5 remains 74 complete, one retryable, 336 State effects and zero Goals; Alpen stays paused.

## 2026-09-21 — v91 live Goal gates pass; affected-prefix recovery starts

The required native staging version now has a positive live source check. Fresh clone11 (from
preserved clone9, not the interrupted clone10) reassessed QA Evidence
`ev_2cbf35845212156a264b4dc86ce914de`. One sol/medium invocation staged and settled its review,
then saved Stefano Pepe's declared QA pursuit with grounded references. Goal
`goal:7b307cf329c43e8a2fccfff410a84768` cites that original source; it records an objective, not
achievement. The extra ungrounded product link from the previous failed attempt was absent. No
Goal correction feedback was needed in this invocation, so live correction after feedback itself
is not claimed. Existing State was unchanged (zero new State effects). Completed batch
`03054c5fb2c6256156ae6a0c28c6302d` replayed with zero physical calls and retained its Goal receipt.
Private artifacts: inferred-goal preflight/result/replay v8 and calls directory. One physical call,
115.448 provider seconds, 331,252 reported input, 279,680 cached, 3,288 output, 788 reasoning output.

A separate empty database `fyralis_goal_inference_20260921_v1` used a synthetic observational
work log, not the older CEO-declaration fixture. The source describes Nora Chen's repeated,
ongoing investigation of Beacon duplicate-payment failures without declaring a Goal. The model
saved an active `standing=inferred` pursuit to resolve the remaining failures and explicitly noted
that no formal declaration was established. It saved two State effects and one Goal, then replayed
with zero additional calls. The evaluator expectation was saved separately and not sent to the
model. One sol/medium invocation, 62.339 seconds, 134,561 reported input, 105,088 cached, 1,815
output. Artifacts: `inferred-pursuit-synthetic-v1/` with source, expectation, input configuration,
result, Goal versions, calls and replay. This proves a bounded synthetic inference case, not real
Alpen inferred-intent completeness. Both checks used zero non-trigger Search, so they are not full
source-to-search-to-answer qualification. Combined reported input: 465,813, cached: 384,768.

Recovery of the 13 identified affected prefix batches (11 abstained, one membership hole, one
interrupted; 96 records) is now attempted on new clones with explicitly linked reassessment routes.
Original route/outcome records remain untouched. The first preflight construction caught a copied
one-record binding-count field before any model call; it was corrected and actual binding coverage
for all 96 records verified. Clone affected_recovery1 then stopped before a call because the first
12-record request measured 238,456 characters against the 200,000 guard. A proposed 300,000 guard
was rejected by the control schema, also without a call. Preserved all logs/clones. The sole runtime
change raises the configurable maximum to 300,000 while retaining the 60,000 default; a focused
boundary test, Ruff and refreshed public contract snapshot accompany it. No content truncation,
batch-size/model reduction, migration or additional runtime path. Clone affected_recovery2 uses a
new frozen v2 preflight, an aggregate envelope ceiling correctly calculated over its 39 physical-call
maximum, and the same 13 source groups. Original Alpen run and monitor remain paused.

Recovery checkpoint: the first 12-record membership-hole batch completed after 278.044 provider
seconds, publishing six State effects. Nine triggers contributed and three were explicitly no-change;
no Goal rejection occurred. The next seven-record batch reached State amendment but exceeded the
300-second deadline. Its failure receipt and clone2 are preserved; no fabricated completion or
zero-call replay was recorded for it. Clone `fyralis_alpen_20260921_affected_recovery3` resumes the
same immutable v2 preflight from that checkpoint with a 600-second deadline, retaining the completed
batch and exact route membership. The remaining controller ceiling is 36 calls, so the two spent
calls plus this ceiling stay within 39 overall. Original run and monitor remain paused.

Both qualification Goals also passed scoped read-only HTTP checks: `/goals/{id}/focus` and
`/company/projection` return 200 and preserve declared/inferred standing, with zero model calls.
The first harness composition omitted read authorization and correctly returned 403; configuring
an exact tenant/principal/owner reader authorizer fixed the harness without changing product code or
granting write authority. Saved response artifact: `goal-product-reads-v1.json`. This is backend
product read proof, not an interactive frontend/browser test.

The timed-out original-ordinal21 batch recovered in clone3, with six more State effects and one
real Alpen inferred Goal. Its source asks whether the team can align on four day-one operators
(one internal), because five independent operators would be difficult within one to two months,
and proposes adding more after launch. The saved Goal is owned by the exact Slack author identity
`slack:user:U03EWKMTHR7`, remains `standing=inferred`, and explicitly does not establish approval
or authority to commit the company. Evidence: `ev_ddad58144297e8420631dd5e5596e0d9`.
Six of the seven triggers contributed; one was no-change. The batch performed two Searches.
This extends the positive inferred-pursuit evidence beyond the separate synthetic control. At this
checkpoint two recovery batches/19 records are complete, with 12 new recovery State effects and
one new inferred Goal (two total Goal versions including the earlier declared QA Goal).


Original-ordinal32 then stopped after two native attempts: an unfinished-identity terminal repair
repeatedly hit `identity candidate budget exhausted; retain uncertainty`. The failure was in host
replay of all historical lookup names, before canonical application of the current proposals; even
uncertainty could not be accepted. Preserved clone3, both calls and failure receipt. Restricting replay
to current creation names removes that dead end while preserving issued-match checks, per-name
novelty, source-support validation and the 128-candidate bound. All 36 joint identity/State tests and
Ruff pass, including a new >128 irrelevant-discovery regression with zero-call replay. Clone4 resumes
the same v2 preflight with 11 remaining batches and a 33-call ceiling: five prior recovery calls plus
33 remains within the overall 39-call limit. No original Alpen or monitor change.


Clone4 did publish original-ordinal32 (three recovered batches/25 records), but inspection found
two new same-name person Objects despite existing Stefano/Tarek definitions. Stopped the next live
call and preserved clone4; its recovery result is not promoted. Exact root cause: all three compact
identity previews defaulted to the trigger Evidence cutoff21, hiding definitions supported by
Evidence96, while canonical application used the frozen batch cutoff26351. The zero-call artifact
`identity-cutoff-diagnostic-v1.json` reproduces no candidates at21 and the two original person IDs
at26351. Thread the explicit frozen batch Evidence cutoff through initial cards, normal lookup and
shared-name candidate review. Preserve same-name entity distinction and permission checks; no
automatic merges. Clone5 starts from clone3, before duplicate creation. Seven physical recovery
calls have been spent, including the interrupted clone4 call. First run only original-ordinal32
as a three-call-bounded canary, then reassess remaining capacity under the overall39-call ceiling.


Cutoff canary passed on clone5: original-ordinal32 matched both original person IDs, retained
Geyser/Barak uncertainty, published four State effects, and performed two Searches. Receipt
`affected-recovery-result-v5.json` records one call, no abstention/failure and successful publication.
`affected-recovery-replay-first-three-v5.json` verifies exact membership and zero-call replay for all
three recovered groups/25 records. Total recovery State effects:16; one new inferred Goal and four
Searches. The cutoff fix passes37 joint identity/State tests plus Ruff, mypy and contract snapshot.
Eight calls spent overall. A new v6 receipt on the same successful clone5 now covers the remaining
10groups/71records, capped at30 additional calls (maximum38 overall, below39).


The next group (original ordinal34) accepted all identities but failed returning refreshed State:
mandatory context exceeded bootstrap21500. Repeated identity-edit rejections were secondary to that
host failure, not its root cause. The completed native call consumed 1,855,288 reported input tokens
(1,756,800 cached), 23,459 output; no batch State publication. Preserved clone5/v6 failure. Diagnostic
bootstrap fails at21500/22000/24000 and succeeds at30000/40000. The existing native abort callback now
also terminates on RetrievalBudgetExceeded during identity application or State review; six focused
client-termination tests plus Ruff/mypy pass. Repairable Search budget failures retain their behavior.

Clone6 preserves clone5. Newly linked routes and frozen `affected-recovery-preflight-v7.json` replace
only the 10 unfinished v2 groups/71 records, with bootstrap40000 and the same model, prompt, batch size
and300000 rendered guard. Historical v2 pending attempts remain evidence, not successful recovery.
The final recovery target is v2's first3 groups plus v7's10 groups; original13 groups/96records are
unchanged. Nine recovery calls spent; new plan allows at most30 (39 overall). First execute only its
first group as a bounded canary; no original Alpen/monitor change.


The larger-bootstrap canary (v7, original34) passed: six State effects, declared QA-coverage Goal
owned by the existing Tarek identity, and zero-call replay across the first four groups/34 records.
The subsequent v8 run completed original35 (five groups/42 records total) before original39 failed
on an invented `ih_...` reference for a lookup-only investigation ID. Its draft had settled, but
final activated-handle parsing correctly rejected it. No State from original39 was published.
Preserved clone6, both v8 calls and failure receipt. The new State staging precheck returns explicit
reuse-only correction guidance before freezing an unissued covered_existing reference; canonical
admission remains unchanged.69 focused provider tests, Ruff and mypy pass. Clone7 replays only that
failed group first (v9 receipt); twelve total recovery calls spent,39 overall limit unchanged.
