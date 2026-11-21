# Investigative root cause: requester gate after unsuccessful Work

2026-11-13. Investigation only. No runtime/prompt changes, model requests, company connections,
frontend execution or resumption of the retained paid case.

## Conclusion

The immediate stop is a trial-driver protocol omission. The deeper problem is that the planner
can produce an admitted human-decision requirement that the orchestration and conversational
reply paths do not consistently support. The native executor correctly enforces that requirement.
Our native qualification did not cover this permitted program variant.

The trace also exposes a semantic strengthening: “reconcile any already completed copper work”
became “the requester must confirm reconciliation before writing.” That human requirement did
not come explicitly from the Goal or the source policy. Its necessity has not been established;
the record proves where it was introduced, not the model's internal reasoning or that humans
could never be needed. Merely adding an automatic “approve” response would conceal this question.

A separate, reproduced host accounting defect retains input reservations after known settlement.
It did not cause this stop, but it can falsely exhaust the allowance on a later continuation.

## What happened at each level

| Boundary | Actual behavior | Assessment |
| --- | --- | --- |
| Abstract Goal | Below2% failures on fixed O001–O100 | Target remained unchanged. |
| Initial assessment/Next | Recognized18% and selected approved blue correction | Goal understanding was sufficient for this step. |
| First Work | Four trusted predicates, exact Bob approval, configuration effect and100-case verification | Completed operationally. Independent failures stayed18%. |
| Reassessment/Outcome | Goal not achieved; observed parent benefit not supported | Correctly distinguished Work completion from Goal achievement. |
| Second Next | Copper intervention; read current state and reconcile any completed copper work | Added an operational nonduplication condition; existing-work reference was null. |
| Workflow authoring | Introduced required requester role and human_decision rule reconcile_before_write | Turned that condition into a result-dependent human gate. |
| Compilation/admission | Accepted the rule, its basis step and guarded configure action | Checked enforceability and custody; did not establish that human judgment was necessary. |
| Work model | Returned invoke for the exact copper write, with wait=null | It attempted the operation; it did not spontaneously refuse or issue a manual wait. |
| Native executor | Obtained Bob's exact approval, then issued the distinct requester DecisionPrompt | Correctly enforced both independent requirements before the effect. |
| Trial driver | Only handles wait.native_decision_id; rejects wait.decision | Raised the observed unsupported-approval exception before copper dispatch. |
| Conversational reply | Sends text without a structured approve/revise choice | Cannot satisfy this result-dependent requester wait, even with an explicit approval message. |

The copper write never ran. No0% measurement or achieved Goal closure was produced by the real
model. All22 physical requests settled known; this stop was neither an uncertain effect nor
request/time/tool/input exhaustion.

## Confirmed causes and limits

### 1. The runner does not consume every human-wait form the native program may emit

WorkWait uses reason=human_decision for three distinct cases:

| Form | Native reply contract | Trial runner | Core conversational reply |
| --- | --- | --- | --- |
| native_decision_id | Authorized company Decision commit, e.g. Bob | Implemented | Must use the company Decision route. |
| decision | Exact requester DecisionReply: choice plus current basis digest | Missing | Missing structured choice. |
| Neither field | Requester free-text clarification | Missing | Supported by existing tests. |

These are deliberately different authorities/answers. Bob's approval cannot substitute for a
requester's result-dependent acceptance. A model cannot approve either for itself.

[Driver](../../scripts/goal_work_trial.py), lines193–221, tests only native_decision_id, then
queued/running/completed states. A legitimate waiting frame with a requester decision reaches
the final exception. The current native WorkWait contract explicitly permits that form.
[Decision types and binding](../../src/fyralis/execution/decisions.py),
[guard ordering](../../src/fyralis/execution/runner.py), lines460–490.

This repeats the earlier approval-resume failure family. The November12 repair correctly handled
an already-approved queued action and unified the driving code. It did not make the consumer
complete over the other admitted wait forms. Sharing one runner removed duplicate implementations;
it did not supply missing branches. [Earlier incident](goal-work-root-cause-audit-20261112.md).

### 2. The extra gate was introduced during semantic compilation, not during tool execution

The saved second authoring prompt contains the exact Next constraint, the current three synthetic
tools, five original examples, all repaired profiles and the causal-bob approval binding. Its
actual guidance already says to let Work obtain host-owned exact-action approval and not add a
requester rule for that approval. The model did not simply lack that instruction: it declared a
*different* reconciliation decision, explicitly separate from Bob.

The resulting program adds “Requester for reconciliation…” to required_roles and declares
reconcile_before_write as human_decision, basis=read_current, guarded step=configure. Its
explanation describes the guard and when to stop; it does not demonstrate why an automated
state check is insufficient or why the requester has a discretionary choice.

The authoring instructions require every material obligation to have an argument, handoff,
trusted check or human decision. The compiler accepts a well-formed human_decision as covered.
Neither contract requires a source-backed justification that a factual reconciliation must
be human. Next's constraints are free text, so the fact-check versus permission distinction is
reinterpreted at this boundary.
[Authoring guidance](../../src/fyralis/providers/workflow_authoring.py), lines204–233;
[compiler](../../src/fyralis/execution/workflow_authoring.py), lines735–759.

A contributing capability limit is observable: the authorer gets policy/configuration/cohort
tools, not a complete cross-Work history reader. Work inspection is limited to the current Work.
Next guidance warns that incomplete discovery does not establish absence. This makes escalation
to a human an available fallback. It is an inference about the pressure on the choice, not proof
of the model's internal reason. The observed, certain transformation is conditional reconciliation
→ mandatory requester acceptance.

Once admitted, that requirement is real. The Work model cannot legitimately erase it in its plan
or ignore it after Bob approves. Fixing only the final worker's wording would target the wrong
producer. Automatically dropping the rule would also bypass an admitted guard.

### 3. Chat has a real producer/consumer gap beyond this synthetic runner

ProductConversation passes work controls to WorkService.control_intent_response with kind and
message. That path binds the current version/wait key, but never creates DecisionReply. The
native requester-decision consumer requires a structured choice and the exact basis digest;
free text is rejected.

This is why “reply: I approve this exact change” can be correctly interpreted and still fail.
The current chat message contract cannot express the needed choice. The direct native control
API already supports it. Static source inspection shows the Work receipt's approve/revise buttons
send the proper payload; browser behavior was not tested.
[Conversation producer](../../src/fyralis/product/conversation.py), line120;
[control-intent producer](../../src/fyralis/execution/service.py), lines651–693;
[typed consumer](../../src/fyralis/execution/service.py), lines529–580;
[Work HTTP contract](../../src/fyralis/product/work.py), line25;
[receipt source](../../web/src/app/WorkReceipt.tsx), lines133–140 and288–310.

A trial-only responder fix would therefore not finish the original Ask-inside-a-Goal product
requirement. The actual conversational reply contract also needs closure.

### 4. Our proof exercised a narrower program language than the real authorer

The repaired native controller loads the first captured blue draft and substitutes blue/copper.
That first draft contains no requester decision. Changing the queue and adding strong verification
profiles could never exercise the additional rule emitted by the second real-model authoring turn.
The shared-driver test similarly uses a scripted method containing only Bob's approval path.

Requester-decision compilation and native replies already had component coverage. They were not
composed through the Goal trial driver or conversational approval producer. The missing branch
was finite and visible in the existing types; this was not an unknowable future model behavior.
My prior qualification was too narrow at that integration boundary.
[Fixture template reuse](../../artifacts/goal-work-trusted-checks-20261113/fixture.py), line75;
[shared-driver test](../../tests/execution/test_goal_work_trial_driver.py);
[existing requester component proof](../../tests/execution/test_workflow_authoring_native.py), line836.

### 5. Independent budget defect: known HTTP settlement never releases its reservation

AskCalls.reserve_http reserves len(raw)+1024 input units. finish_http records known usage but
omits reserved_input_tokens in its completion event. ConversationBudget.observe defaults the
release to zero. The sibling response path supplies the release field correctly.

All22 paid calls settled known, yet2,527,792 units remain recorded as reserved—exactly the sum of
raw request bytes plus22×1024. Only547,673 input tokens were reported for those calls. Prior five
S3 calls also retain567,053 reservation units. Thus the current238,747 remaining-unit guard is
artificially tight; physical request charges and known input usage must remain fully counted.

A local probe using the actual reserve_http/finish_http methods reproduces the stranded reserve.
A small budget then rejects the next local reservation although the known usage fits. Supplying
the already-supported settlement field releases the reserve and admits that same local reservation.
No provider was contacted. This did not trigger the observed requester stop.
[HTTP producer](../../scripts/serve_company_preview.py), lines160–180;
[working sibling](../../scripts/serve_company_preview.py), lines276–315;
[budget consumer](../../src/fyralis/providers/conversation_usage.py), lines66–88.

Any repair must preserve unknown/in-flight holds, physical counts, prior receipts and explicit
spending authority. Accounting correction is not permission to reopen the closed remainder.

## Executed causal probes

[Source-hashed findings](../../artifacts/goal-work-requester-root-cause-20261113/forensics.json),
[probe/preservation proof](../../artifacts/goal-work-requester-root-cause-20261113/proof.json).

1. On the paid frame in memory only, the exact requester prompt recomputes from its read result,
   plan, action and inputs. Bob's committed approval does not satisfy that guard. An exact typed
   requester receipt satisfies that particular guard. This was an offline historical counterfactual,
   not an approval or continuation of the retained job.
2. A fresh native component trial rejects conversational approval, accepts the typed reply and
   completes its original Work. No permission or completion check was weakened.
3. A fresh synthetic Goal replay retains the captured copper method including its requester rule.
   The unchanged driver reproduces the exact stop. An explicit typed requester reply to the exact
   basis then lets the same pending action, Work and Goal finish18→18→0, with two Bob approvals,
   four checks intact, wrong-basis rejection, canonical closure and fresh-process readback.
4. Local budget probes reproduce false exhaustion from unreleased known reserves and the effect
   of the existing correct settlement event. Fake HTTP bytes were local test data only.

Two focused native probes pass in parallel (16.61s and223.38s). No application source, prompt,
fixture or paid runner was changed. The unmodified core proof remains source-current. Both fresh
owned DBs were retired through the existing OID/client/final-absence checks; all39 baseline DB
identities and1,336 historical files remain unchanged. Free space at proof close:20,458,635,264 bytes.

No model/company contacts. Recent known charges remain63;5 requests/550s/21 tools remain CLOSED.
The actual paid case is still held with blue configured and18% failures. Native controlled
continuation proves mechanics, not the real model's future behavior, the necessity of this extra
human gate, browser qualification or production reliability.

## Minimal closure direction

1. Define the semantic boundary: operational checks remain evidence-driven; require an actual
   unresolved choice or policy need before turning them into human acceptance. Preserve legitimate
   human decisions and uncertainty instead of blanket-approving or deleting them.
2. Complete the existing reply protocol in the trial participant adapter and conversational
   producer. Reuse native control, exact basis/version/expiry and current-principal validation.
   Keep requester acceptance distinct from the named company authority's action approval.
3. Gate the admitted human-wait variants through the real Goal caller, including both gates on
   one pending action, clarification, correction/revision and safe replay. Add a paired case where
   the current facts resolve reconciliation without an unnecessary human pause.
4. Repair known HTTP reservation settlement and carried accounting with explicit receipts before
   another budget proposal. Preserve every request charge and all unknown holds. Check the actual
   remaining capacity; do not assume five remaining requests prove the rest of the loop.

These are changes to existing contracts and callers. This investigation supplies evidence and
closure criteria; it does not implement those changes or authorize another model continuation.
