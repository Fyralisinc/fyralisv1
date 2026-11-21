# Goal-to-Work handoff coverage

November 20, 2026

The product requirement is to delegate once and return through the same Work
link to a verified Goal result or a precise reason the work cannot continue.
Map a transition by the durable input it consumes, the fact the runtime
checks, and the next state it can safely publish. A single successful run
exercises one path through the map. Failure tests must also show successful
continuation when the original permission and budget permit it.

## Supported handoffs and failure cases

| Handoff | Required fact | Failure and recovery to exercise | Native evidence |
| --- | --- | --- | --- |
| Ask and expanded Goal → admission | Exact user instruction, declared Goal version, stable root assignment, scoped allowance | Quoted instructions, new user intent, duplicate submit, changed Goal, explicit steering | `test_quoted_goal_instruction_cannot_be_admitted_by_mistaken_interpretation`, `test_changed_ask_instruction_needs_explicit_steering_on_original_link`, `test_goal_ask_recovers_and_verifies_on_original_assignment` |
| Admission → assessment | Authorized originals under the current Goal version and a finite dispatch lease | Missing or newer original, unauthorized original, exhausted packet, stopped/expired lease, late source for a waiting run | `test_oversized_required_history_is_capacity_not_replanning`, `test_expired_or_replaced_claim_cannot_dispatch_or_revive`, `test_no_next_wait_wakes_or_expires_without_idle_spend` |
| Assessment → Next | Frozen current assessment, typed outstanding condition, exact currently available handoffs | Stale assessment, no feasible handoff, capability arrives without evidence changing, unchanged polls | `test_each_empty_next_waits_without_spend_then_new_original_can_close`, `test_next_repairs_are_independent_across_completed_assessments` |
| Next → choice or dependency | One issued factual inquiry, owner authority, exact saved execution binding, or eligible already-admitted child | Wrong actor, unmanaged child, dependency race/cycle, related source unrestricted while execution grant is narrower | `test_factual_inquiry_reuse_keeps_inquiry_identity_and_completes_distinct_read_work`, `test_native_child_adoption_cannot_create_a_dependency_cycle`, `test_next_question_decision_and_child_use_native_handoffs` |
| Next → authoring or saved method | Each named tool output exists in the offered schema and can be produced by the chosen method | Calendar lacks a per-window field. A second failure exists when a different offered, valid result is dropped by the authored draft. Require native bounded correction before side effects. | `test_missing_tool_result_corrects_before_authoring_and_completes_on_same_assignment`, side-conversation native reproduction below |
| Authoring → compilation → binding | Exact outcome, tool and account, closed typed transfers, trusted verifier, exact case input, current composed leaves | Unknown slot, wrong verifier destination, rejected binding, resume of settled correction, lost reply, foreign binding, widened scope | `test_known_binder_rejection_corrects_same_adopted_work`, `test_saved_invalid_binding_result_corrects_after_response_loss`, `test_saved_step_keeps_frozen_scope_after_same_policy_expansion_and_completes`, `test_goal_composes_two_current_methods_with_typed_transfer_and_revalidates` |
| Adoption → durable Work | Committed Goal/Next receipt pins this preparation and one execution identity | Crash before issuance, lost launch response, duplicate launch, correct missing input on the same Work | `test_atomic_handoff_lost_launch_response_reuses_same_work`, `test_fresh_capacity_restart_after_adoption_before_work_issuance`, `test_goal_preparation_answer_uses_frozen_question_and_completes_same_work` |
| Work plan → action | Ready predecessor receipts, value provenance, permitted tool/account/resource and current authority | Stale or unavailable inputs, dependent action proposed too early, parallel sibling failure, throttled read | `test_stale_approval_automatically_replans_and_verifies_on_original_assignment`, `test_provider_backoff_blocks_early_retry_and_reopens_work_after_cold_read` |
| Pending change → exact approval → dispatch | Exact action, current basis, expected version, approver authority and current permission | Wrong actor or scope, simultaneous pause or revocation, stale approved capacity, changed source destination, expiry | `test_goal_step_keeps_exact_native_approval_guard`, `test_stale_approval_automatically_replans_and_verifies_on_original_assignment`, `test_partial_migration_revocation_restart_and_concurrent_moves` |
| Dispatch → response or reconciliation | Stable operation identity, explicit known failure versus uncertain effect, provider evidence | Lost response after commit, concurrent equivalent publication, unavailable readback, partial delivery | `test_negative_readback_restart_correction_and_checked_completion`, `test_separate_approvals_share_one_verified_delivery`, `test_partial_confirmed_work_replans_to_distinct_completion_and_cold_closure` |
| Independent provider job, retry or reply → wake | Exact job/actor/thread or retry time, current grant and available allowance | Empty reply, expired or foreign job, arrival during pause/revocation, both wait arrival orders, duplicated event | `test_native_worker_polls_exact_job_and_reopens_original_work`, `test_pause_winning_race_preserves_wait_then_source_closes_original_link`, `test_goal_ask_recovers_and_verifies_on_original_assignment` |
| Model request → settlement → recovery | Physical receipt, current lease, reserved budget and explicit retained hold | Live request during interruption, orphaned response, unknown usage, incorrect or duplicate settlement, manual pause | `test_fresh_authorized_restart_executes_while_old_unknown_charge_stays_held`, `test_retention_does_not_authorize_an_inflight_contact`, `test_retention_cannot_reopen_a_human_pause` |
| Effect → verification → Goal reassessment | Independent exact readback with the saved result identity and values, plus current business evidence | Wrong account, stale or contradictory result, incomplete publication, open attribution with remaining actionable Work | `test_stale_approval_automatically_replans_and_verifies_on_original_assignment`, `test_verified_write_releases_next_with_open_outcome`, `test_current_goal_achievement_closes_with_inconclusive_attribution` |
| Reassessment → canonical closure → original Work link | Current achieved condition and authority, committed native closure and complete assignment lineage | Contrary evidence, newer published/undelivered observation, lost closure response, restart redirect, historical permission changes | `test_closure_checks_undelivered_relevant_changes`, `test_new_required_original_blocks_old_achievement_closure`, `test_committed_pursuit_close_recovers_lost_response` |

The named tests are coverage references. The run table below records what
was executed for this review. The source of truth for individual transition
and authority rules is the persisted coordinator, Work store, and public
assignment projection.

## Interruption and race checks

| Last durable record | Next safe action | Positive recovery proof |
| --- | --- | --- |
| Ask intent, with no assignment | Look up the original command receipt or finish that same admission. | Repeated receipt lookup resolves one root assignment. |
| Next adoption, with no Work issued | Resolve or release the same reserved Work identity. | Lose the response to launch, read by original assignment, then execute once. |
| Exact approval, with no dispatch | Recheck authority and live inputs. | Revoke or change the source before egress, restore or replan, approve the current invocation, then verify one effect. |
| Tool reservation, with provider outcome unknown | Reconcile the original effect identity. | Lose the acknowledgement after commit. A readback confirms the one saved effect. Empty or foreign readback keeps the hold. |
| Model reservation, with usage unknown | Retain the original contact while preventing implicit retry. | A separately authorized admission links to the same assignment and keeps the predecessor allowance unchanged. |
| Pending asynchronous job or reply | Poll the exact available obligations under the current lease and scope. | Use both arrival orders, confirm the resolved job or thread, and continue independent work. |
| Verified Work, with Goal still open | Reassess the Goal from current originals and choose the next intervention. | Inconclusive causal credit still permits the next authorized write. |
| Committed closure, with read response lost | Reopen the canonical closure and original assignment. | Fresh session sees the same Goal version, previous receipts and no duplicate publication. |

## Confirmed new failure

A synthetic Goal Next selected an authorized read and named its real
`/done` result. The authored method omitted the read and only included the
write and its independent verification. The native coordinator compiled,
adopted, and executed that method. Its Work results showed one write and its
verification, with no required read. The output schema gate validates global
availability. The next consumer still needed to compare the selected
outputs with the compiled leaf tools of the particular method.

The correction checks the compiled leaves before one-off adoption
and again when reconstructing that recipe. It checks the selected saved
method's exact leaf tools before adoption. The controlled test supplies the
missing read in response to native feedback and verifies the ordered
read, write, and independent readback on the original assignment. This is a
method-coverage check. A second native test kept the producer in the method but skipped it during
execution. Work accepted completion using the other check. The runtime now
pins the required output in the admitted step and retains a matching,
eligible result that actually contains the field. Independent exact
readback still governs approval-bound effects. Use a typed Work dependency
or check when a particular result must precede an effect. Schema shape and
field presence establish neither business truth nor semantic adequacy.

## Execution

The real-model pilot used the parent runtime's existing source-bound
schema fix. This audit used isolated test databases and an isolated source
copy while that runtime was pinned. After the model window settled, the
two additional guards were applied to the shared checkout. No further
model dispatch occurred. The patch updates the affected published schemas
without taking on unrelated pre-existing schema drift.

The changed-path test failed in the shared runtime and passed against the isolated
candidate through native correction, ordered read and write, independent readback
and canonical Goal closure. A sibling native control rejected a saved method
that lacked the required producer and completed the corrected path. Nineteen
dispatch/accounting checks and four assignment steering, pause and recovery
checks passed on the shared runtime. The separately executed closure suite covered thirty-five checks, including
late reply recovery and rejection of outdated closure evidence. The
planning suite's one failure was a stale coverage assertion expecting
an in-process exception. The current test uses actual HTTP 403 for the
wrong approver and HTTP 200 for the exact approver. The inventory now
checks both outcomes and successful checked Work completion.

- [Patch](../../artifacts/goal-to-work-handoff-coverage-20261120/required-result-tools.patch)
- [Observed failure](../../artifacts/goal-to-work-handoff-coverage-20261120/before.xml)
- [Independent correction and closure](../../artifacts/goal-to-work-handoff-coverage-20261120/isolated-pass.xml)
- [Saved-method correction](../../artifacts/goal-to-work-handoff-coverage-20261120/saved-method.xml)
- [Dispatch and accounting](../../artifacts/goal-to-work-handoff-coverage-20261120/dispatch-accounting.xml)
- [Steering, pause and recovery](../../artifacts/goal-to-work-handoff-coverage-20261120/assignment-recovery.xml)

- [Work completion omission reproduced](../../artifacts/goal-to-work-handoff-coverage-20261120/missing-at-completion-before.xml)
- [Work required-result recovery](../../artifacts/goal-to-work-handoff-coverage-20261120/missing-at-completion-after.xml)
- [Closure and resume](../../artifacts/goal-to-work-handoff-coverage-20261120/closure-and-resume.xml)
- [Execution, retry and usage holds](../../artifacts/goal-to-work-handoff-coverage-20261120/execution-and-holds.xml)

## Bounded Aster continuation

The new Aster run reopened on the original cold assignment and retained
its previous run. The real model selected Calendar's confirmed total
hours and revision, joined Mercury and Ramp by transaction reference,
and reached a feasible Jira plan. When capacity went from ten to eight
hours after approval, the old approved write was withheld. The corrected
plan was separately approved and published once. Jira, Calendar and
Boreal each have an exact approval and a matching native verification
receipt visible on a fresh signed Work read.

Aster's notice was exactly approved, saved once and independently read
back. The cap was reached before Work could record that intervention as
complete. Cedar still needs its exact approval, delivery and readback.
The signed Work read shows needs attention and the canonical Goal active.
The run consumed 66 settled contacts and 31 tool reservations in 38 minutes
25 seconds. The comparison matched all pinned earlier receipts, native
allowances and usage holds. There were no new unknown calls.

[Signed Work evidence](../../artifacts/goal-to-work-handoff-coverage-20261120/aster-signed-link.json) ·
[Native stop](../../artifacts/alpen-aster-output-contract-20261120/window/native-stop.json) ·
[Historical preservation](../../artifacts/alpen-aster-output-contract-20261120/window/preservation.json)

These results cover the declared handoffs and the tested interruptions.
They leave model budget efficiency, production connectors, and untested
provider and concurrency combinations open.

## Expanded Aster window

The same Work assignment retained both earlier runs and finished the five
simulated publications with independent readback. Its final assessment kept
the Goal active pending recipient delivery evidence. The run used 28 of 42
additional real-model calls and preserved earlier usage holds.
[Expanded-window evidence](../../artifacts/alpen-aster-final-window-20261120/closeout.md).
