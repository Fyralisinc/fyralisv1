# Goal-to-Work path coverage

This map follows the supported transitions from an active declared Goal and the
request to pursue it through the original Work link. It includes the Work commands
and effect journal used by that pursuit. Native evidence comes from exercising the
actual service, storage, or HTTP path under controlled decisions. A real-model run
adds evidence about model choices in that particular scenario.

```mermaid
flowchart TD
    Entry["Home, expanded Goal, or Ask"] --> Assess["Assess current evidence"]
    Assess -->|Goal met| Close["Verify basis and close"]
    Assess -->|More needed| Next["Choose the next action, question, or child Goal"]
    Next -->|No supported next step| Evidence["Wait for current evidence"]
    Next -->|Owner choice| Owner["Wait for the named decision"]
    Next -->|Managed child| Child["Wait for the child's verified outcome"]
    Next -->|Action or factual question| Handoff["Adopt Next and issue Work"]
    Handoff --> Execute["Plan and execute Work"]
    Execute -->|Needs review or reply| Wait["Wait for the exact approval or reply"]
    Wait --> Execute
    Execute -->|Uncertain write| Reconcile["Hold the write and reconcile it by readback"]
    Reconcile -->|Current readback| Execute
    Execute -->|Verified result or partial effect| Observe["Observe business outcome"]
    Owner --> Assess
    Child --> Observe
    Evidence --> Assess
    Observe --> Assess
    Close --> Reopen["Verified result on the original Work link"]
```

The two state machines are listed in the [Goal pursuit contract](../../src/fyralis/execution/goal_pursuit.py)
and the [Work contract](../../src/fyralis/execution/contracts.py). The map below
accounts for all seven pursuit phases, all three Next kinds, both Work wait reasons,
and each declared model decision and Work control. Multiple rows can exercise the
same phase with different outcomes.

- The pursuit is active, waiting, paused, needs attention, achieved or cancelled.
  Its waiting destinations are evidence, a supported next step, a named owner
  choice, an admitted child Goal, or a Work job. Capacity and authority checks
  also apply when a saved phase or wait is reopened.
- [Pursuit commands](../../src/fyralis/product/goal_work.py) cover pause, resume,
  cancel, source delivery, proposal correction, preparation correction, replan
  and restart. Scoped chat handles replies to an exact pending question.
  [Work commands](../../src/fyralis/execution/contracts.py) cover cancel, resume,
  reply, steering and reconciliation.

## Pursuit and Work routes

| Path | What must happen | Existing evidence |
| --- | --- | --- |
| Home suggestion or expanded Goal → Ask → assignment | Authorize the active Goal version. Issue one durable assignment. Repeat intent reopens it, changed intent reports that it was not applied, and quoted instructions cannot launch work. | [Home and original Work readback](../../artifacts/alpen-goal-clarity-20261118/founder-observation.json), [intent and scope controls](../../tests/product/test_goal_work_assumption_closure.py), [same assignment and changed Ask](../../tests/product/test_goal_work_boundary_recovery.py), [concurrent admission](../../tests/execution/test_goal_pursuit.py) |
| Admission or reassessment → assessment | Read current authorized originals. Already achieved goes directly to closure. Unmet or undetermined proceeds through Next with an action or information request. Missing or stale originals, false support, denied read, and exhaustion stop or wait as appropriate. | [Actual-model already-achieved and unsuccessful cases](./goal-work-multicase-completion-20261116.md), [false closure and evidence-only continuation](../../tests/product/test_goal_work_boundary_recovery.py), [read-only and insufficient evidence](../../tests/product/test_goal_work_achievement_attribution.py) |
| Select → no Next or insufficient context | Wait for relevant evidence. With no change, consume no model calls. Reassess when evidence changes or stop at the deadline. | [Wake and expiry controls](../../tests/product/test_goal_work_loop_journey.py), [unsupported and feasible branches](../../tests/product/test_goal_work_feasibility.py) |
| Select → action with a saved method | Recheck exact method, inputs, resources and grants at handoff. Current approved methods reach Work. Stale or ineligible choices require correction. | [Saved and one-off handoffs](../../tests/product/test_goal_work_loop_journey.py), [factual and write scope controls](../../tests/product/test_goal_work_feasibility.py) |
| Select → action with a new method | Author the method with current tool and source references. Apply bounded correction for a bad proposal, verifier scope or binding. Clarify missing human input on the same assignment. | [Compiler, undeclared inputs and proposal feedback](../../tests/product/test_goal_work_authoring_handoffs.py), [binding correction, clarification and hold](../../tests/product/test_goal_work_binding_correction.py), [real authoring on original link](../../artifacts/alpen-product-acceptance-20261118/live/result.json) |
| Select → factual question | Use a reader or bounded external question. Wait on the correlated result, ignore mismatched answers and reassess on acceptable evidence. A failed answer cannot be used as proof. | [Native question and wrong-sender control](../../tests/product/test_goal_work_recovery_journey.py), [late real-model Slack reply](../../artifacts/alpen-product-acceptance-20261118/live/result.json) |
| Select → owner decision | Publish exact owner choice when supported, wait while open, and reassess after the current authorized choice. The decision alone cannot close the business Goal. | [Decision handoff and resume](../../tests/product/test_goal_work_loop_journey.py), [closure fence](../../tests/product/test_goal_work_boundary_recovery.py) |
| Select → already-admitted child Goal | Reject unattended child launch and cycles. Parent waits on an independently admitted child, observes its result and reassesses. An unavailable or stopped child is visible as a dependency. | [Child handoff and cyclic-dependency controls](../../tests/product/test_goal_work_loop_journey.py). Current autonomous model proof for parent and child both closing on their own original links still needs a dedicated run. |
| Handoff → Work issue | Atomically adopt current Next and reserve the stable Work ID. Lost response or repeat reuses it. A reserved ID is not available as issued Work until submission succeeds. | [Atomic adoption and lost launch reply](../../tests/product/test_goal_work_loop_journey.py), [native and browser publication race](./work-detail-publication-20261117.md) |
| Execute → plan, inspect, invoke, wait, or complete | Validate plan and issued references, reauthorize reads, reserve actions before dispatch, handle typed result or feedback and accept only checked completion. | [Work execution and limit cases](../../tests/product/test_goal_work_loop_journey.py), [provider round-trip and verifier protocol](../../tests/product/test_goal_work_runner_protocol.py), [Work authority](../../tests/execution/test_work_authority.py) |
| Execute → human approval or revision | Bind the reviewer and choice to the exact current action and evidence. Rejected, stale, foreign or revised decisions cannot release that action. An authorized committed choice is consumed once. | [Exact approval and revocation controls](../../tests/product/test_goal_work_loop_journey.py), [changed Alpen wording and new approval](../../artifacts/alpen-adaptive-work-20261118/test_alpen_handoff_conflict_and_reapproval-live/result.json) |
| Execute → wait for external evidence | Persist the wait and poll only the original source when authorized. Duplicate and foreign events cannot resume the task. Resume the same job on a correlated result. | [Event replay, expiry and revoked source](../../tests/execution/test_events.py), [worker resumes from an empty Slack poll](../../artifacts/alpen-product-acceptance-20261118/live/result.json) |
| Execute → write confirmation, failure, or uncertainty | A rejected write cannot be verified as performed. An uncertain write can only be reconciled through current scoped readback. No-effect evidence permits linked correction. Overlapping assignments with a supported shared publication identity must deliver once. | [Action journal](../../tests/tools/test_actions.py), [real-model lost response and shared publication](../../artifacts/shared-effect-recovery-20261118/summary.json). First new gap test combines revocation, approval replay and a reconciliation retry. |
| Observe and reassess → intervention helped, fell short, is inconclusive, or was read-only | Publish authenticated observations and keep execution and business achievement distinct. Continue without duplicating verified effects. Direct evidence can close an achieved Goal while causal attribution remains open. | [Unsuccessful intervention and different next intervention](../../tests/product/test_goal_work_publication_lifecycle.py), [effect attribution](../../tests/product/test_goal_work_achievement_attribution.py), [changed current evidence](../../artifacts/alpen-evidence-change-20261118/live/reopen-proof.json) |
| Close → achieved and cold reopen | Require independent evidence for the current Goal version. Block stale or undelivered relevant changes. Replay lost acknowledgments without duplicate closure. Original link shows verified result and history. | [Closure race](../../tests/product/test_goal_work_publication_lifecycle.py), [lost closure response](../../tests/product/test_goal_work_loop_journey.py), [Alpen browser and verification](../../artifacts/alpen-goal-clarity-20261118/fresh-window/result.json) |
| Cross-phase pause, resume, cancel, reply, steer, correction, or replan | Pause restores its prior wait on resume. Sources arriving during pause cannot dispatch work. Cancel stops work. Explicit correction or replan preserves the assignment, approved scope, and history. Reconcile in-flight writes before replacing their intent. | [Pause, deadline and legacy controls](../../tests/execution/test_goal_pursuit_execution_contract.py), [browser-route steering and pause race](../../tests/product/test_goal_work_boundary_recovery.py), [observed partial intervention before replanning](../../tests/product/test_goal_work_loop_journey.py) |
| Cross-phase budget, provider failure or authority loss | Stop within limits, preserve known and unknown charges and paused jobs, and deny new dispatch without current proof or authority. An explicitly authorized fresh run preserves lineage; uncertain tool effects remain held. | [Physical and duplicate accounting](../../tests/product/test_goal_work_http_accounting.py), [retained usage and restart](../../tests/execution/test_goal_retained_usage.py), [original link after real provider failure](../../artifacts/alpen-goal-clarity-20261118/fresh-window/lineage-after.json) |
| Original Work links and concurrent users | Reopen through the original assignment ID and Goal-filtered list. Read current authorized records, preserve earlier runs and refuse a foreign operator or approver. | [Stable lineage and scoped read](../../tests/execution/test_goal_retained_usage.py), [operator separation and concurrent delivery](../../tests/product/test_hard_work_cases.py), [experienced by simulated and named reviewers](../learnings/current.md) |

## Combined scenarios exercised in this campaign

1. Simulated Jira stores a write and drops the result. While reconciliation is
   waiting to check permission, revoke Jira write access and replay the same exact
   review request. No additional Jira request may be sent while revoked. The
   result remains uncertain and the Goal remains open. Restoring the exact grant
   permits readback on the original command, a separate check and closure on the
   original Work link. Both controlled runs passed. The focused GPT-6.2 Sol run
   with the reply already recorded finished in ten settled contacts. One Jira
   POST produced comment 800. An independent comments read matched the exact
   approved body. Safari reopened the original link as Goal achieved and
   Verified result through a read-only host using the same database and URL.
   [Live race](../../artifacts/goal-work-path-coverage-20261118/jira-only/live/race.json),
   [verified closure](../../artifacts/goal-work-path-coverage-20261118/jira-only/live/result.json),
   [original Work link](http://127.0.0.1:56551/?view=work&work=goal-pursuit%3Adba39e9288c6261fd377d346399446875b5a47a7889a665f4a6d4032b84dfd89).
2. Rotate the reviewer’s authority while an approval displayed in another browser
   is in flight. The rejected old authority must not release a write, and a
   review by the current authorized maintainer must be able to finish the same
   assignment. In the controlled run, the former review received HTTP 409 and
   only the new reviewer could approve. One effect matched an independent
   check before closure on the original route.
   [Controlled receipt](../../artifacts/goal-work-path-coverage-20261118/inflight-review-result.json).
3. Follow an independently admitted child across a stop and explicit recovery.
   Confirm the parent waits and checks the child’s verified result against its own
   outcome, with both original Work links still usable. The controlled test
   preserved the child usage hold and the parent’s human pause. The parent
   closed only after its own measurement arrived.
   [Controlled receipt](../../artifacts/goal-work-path-coverage-20261118/child-recovery-result.json).

## Newly captured gaps

The subsequent repair covers the assessment, budget-stop, and compatibility
gaps below. [Repair and controlled evidence](goal-work-deep-repair-20261118.md).

- The first real-model run supplied `workspace` and `mina_recipient` to a
  compiled workflow which only declared `mina_recipient`. The verifier preview
  fell back to normal preparation, after the one-off had already been adopted.
  No job, approval or Jira write had been created when it stopped. The focused
  correction validates names against the compiled slots before adoption and uses
  the existing bounded proposal feedback path. Captured bad inputs continue to
  be rejected by normal Work preparation.
  [Red regression](../../artifacts/goal-work-path-coverage-20261118/binding-red.xml).
- On the original assignment, exact versioned preparation correction removed
  the undeclared value and kept its reserved Work ID and all accounted usage.
  The live model repeated the mistake in the later Jira draft and corrected it
  on the bounded authoring feedback path. The broader run then exhausted its
  30-contact aggregate ceiling after a separate Jira read and reassessment.
  It made no Jira write and reached no approval. The host prevented additional
  inference. Work displayed a generic stop message for the exhausted host cap.
  [Original broader Work link](http://127.0.0.1:54600/?view=work&work=goal-pursuit%3A93760ec9b984777a96cadab9df3e220a9299c1ec9ea3525535c238e2bbddf88f)
  and [settled continuation](../../artifacts/goal-work-path-coverage-20261118/same-assignment-recovery/usage.json).
- A comparative recheck of the retained whole-Goal compatibility journey timed
  out at its worker-tick limit during an injected assessment update at completion.
  Its controlled runner repeatedly proposed an already-used command ID. The
  Work guard refused each attempt. The current Goal pursuit tests exercise a
  different coordinator. This baseline stopped before compatibility recovery.
  [Terminal frame](../../artifacts/goal-work-path-coverage-20261118/legacy-terminal-frame.json).

Real-model evidence for every branch and every cross-boundary ordering remains
open. Simulation can prove these interleavings deterministically. Normal company
operations with real permissions, connector failures, and multiple concurrent
operators require their own evidence.
