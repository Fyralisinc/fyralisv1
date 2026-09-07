# Scope and varied-change validation — 2026-09-07

Five answers are semantically correct, but two of three new world models are incoherent. The first
Assimilation proposals for both failing changes were correct; trusted admission rejected them and
constrained repair forced the old State to remain. This is a reproduced runtime defect, not evidence
that the model could not infer the changes. No production repair was made in this validation turn.

## Checkpoint questions

Restored only the post-correction checkpoint, preserving source manifest
c5f663e4290e06d02994c41c892532cbb85d5a21e4e7acaf65630991ad4099ce.
Run: artifacts/evaluation/answer-scope-validation-v1/live-20260907T040238Z.
DB: fyralis_answer_b7a5d583da1e. Five of eight calls used. State/Learning/source unchanged; exact
answer replays call-free. Unchanged question passes with all six projects and thirteen citations.
Separate source-audit variant passes with ten citations, using two Searches and one citation repair.
Inspected first segment citations: A's entry-register ownership plus corrected outcome, and B/C's
same-episode audit records support both ownership and durations. D/E/F audits and outcomes support
the assigned cohort. Final wording retains association and denies causal proof.

Search alone remains incomplete. First Search returned four records, two newly shown: E's ownership
register and an irrelevant routine receipt. Second returned four newly shown duration outcomes for
C/D/E/F. Full cohort support also came from bootstrap/State. The first audit answer was rejected with
answer_evidence_detail_not_visible; repaired answer used available original/audit records without
losing either cohort. The successful answer does not qualify independent Search completeness or
ranking diversity. Normal QA now works here; repeat-avoidance/result-budget concerns remain.

## Three distinct changes

Fresh synthetic tenants, real Evidence ledger, explicit Object bindings, bootstrap, SemanticLoop,
admission and persistent State. Two signals per case, original September1 and update September2.
Only relevant changed Objects were bound to the update; related State was runtime-discovered.
No hand-edited State, reviewer, connector, 20-signal batch or Scientific Learning proof.

| Case | Saved State after change | Answer | Verdict |
| --- | --- | --- | --- |
| Reassignment | South owns implementation/checklist; North explicitly owns neither; active preserved | Correct | State and answer pass |
| Cancellation | Cancellation and withdrawn signoff saved, audit retained; old October10 launch schedule ALSO remains active | Correctly says cancelled, no signoff, retain audit | State coherence fails |
| Deadline | Cedar moves to October20; related Readiness Review still says October8 before October10 | Correctly derives October18 | State coherence fails |

Formation/update run: artifacts/evaluation/varied-change-validation-v1/live-20260907T040433Z.
DB: fyralis_varied_2f3175d15a4e. Eight calls (reassignment2, cancellation3, deadline3).
Original raw receipts include a harness-only QA construction error: QUESTION mode requires SEARCH
and ANSWER capability flags even when configured with zero Search rounds. Initial preflight covered
formation only and missed this. All six State writes completed and were saved; failed receipts stay
unaltered. Current assay corrects the flag. Formation runner bytes retained outside immutable run in
formation-runner-frozen.py.

Recovered only questions on a final-dump clone, with all three request contracts validated before
calls. Run: question-recovery-20260907T040710Z under the same varied-change root.
DB: fyralis_varied_qa_057b3e209f07. Three new calls, eleven of twelve total. All answered; exact replay
call-free, source and State unchanged. These use SemanticLoop answer/citation validation, not the
QuestionAnsweringService release wrapper. Total experiment: sixteen of twenty calls. No restart or
additional repair attempt. Original/clone dumps and manifests retained, temporary preflight DBs removed.

## Proven failure mechanism

Cancellation call4 proposed replacing the scheduled launch with cancellation and replacing the
checklist obligation with withdrawal. Admission rejected the Project entry. Call5 retained the old
schedule and added a cancellation dimension; valid checklist sibling remained frozen and committed.
Deadline call7 proposed October20 launch AND October18 review. Admission rejected the review.
Call8 kept October8; valid launch sibling committed.

`admission.py:validate_revision_basis_addresses_dimension` requires word overlap between the dimension
label (after generic-token removal) and new Evidence. Cancellation dimension tokens are launch,
schedule; Evidence says rollout/cancelled/scheduled, so exact-token intersection is empty. Deadline
dimension tokens are due,date; Evidence states the unchanged two-days-before-launch rule without
those words, so intersection is also empty. The guard does not test the meaning of the proposed
update, the previous statement or its dependency.

`prompts.py` turns this lexical miss into the categorical claim that the Evidence does not answer the
entry's exact question and commands KEEP. `runtime.py:_validate_constrained_state_dimension_repair`
then disallows REVISE/CLOSE and requires KEEP of the rejected entry (optionally one ADD). The model
cannot repair the false rejection by preserving its originally correct update. Correct answers later
reason over new Evidence but do not rewrite stale State. Operational success therefore masks failure.

Next repair boundary: this dimension-admission/constrained-repair contract, with both saved proposals
as regressions and unrelated-evidence controls. Do not patch words into these cases or restore a
reviewer. Independent Search ranking/completeness remains a separate boundary.

## Lifecycle and verification

Added evaluation runners, plan and report; corrected the new runner's QA capability flag and added
checkpoint-only recovery. No production source, schema, migration, prompt, registry, embedding or
budget change. Original failures and source receipts preserved. Zero-call preflights, typed request
checks before recovered QA, Ruff, immutable-manifest verification, saved State/answer inspections and
call-free replay provide this run's proof. No full test suite rerun for evaluation-only changes.
Journey/learnings/TODO updated; no new architecture decision because runtime policy is unchanged.
