# Goal-to-Work publication and consumption repair

2026-11-16. Implements the fixed [lifecycle plan](../plans/goal-work-publication-consumption-lifecycle-20261116.md).
Synthetic native execution only; company accounts disconnected, frontend deferred, no real model
contacts or reopened allowances. The user paused final source-bound qualification before completion; this report is not
a passing-gate claim.

## Requirement and implementation

A committed answer must remain readable and consumable after its own admitted effects. Saved
custody, current applicability and exact committed effects are separate checks. External changes
must still stop stale actions. A Goal closes from current business evidence, independently of
whether causal credit for an intervention is settled.

| Boundary | Change |
| --- | --- |
| Answering and semantic inquiry reads | Explicit `reauthorize_saved` preserves receipt integrity and today's complete original-input access. Current authorization retains freshness checks. Mutable-input failures enter the typed Question error family; native denial still denies. |
| Gap publication | Final validation now occurs inside the existing publication transaction under the inquiry writer fence, before assessment/admission mutation. |
| Gap consumption | One `reauthorize_assessment` validates the native publication. Current use checks the current Goal/view, canonical required source identities/roles, source heads and bounded authorized changes since the frozen snapshot. |
| Own settlement | Derive deterministic effects from the stored answer and admitted publication; require exact native run, ordinal, disposition, reason, digest and support. Another run, altered effect or missing/rejected admission gets no exception. Original answers remain immutable. |
| History, Next, Work source custody and Ask replay | Migrate literal and computed coverage-switch consumers to explicit saved/current operations. Ordinary answer caches remain current; frozen conversation receipts retain their separate current action/finalization checks. |
| Closure | Reuse the existing publisher fence and bounded Next change query inside the serializable Goal/pursuit transition. Required-source changes and undelivered relevant revisions stop closure and expose explicit replan. |
| Questions and replies | Current lists resolve known native inquiry identities and omit closed/inaccessible needs. History keeps original issuance. Replies authorize saved assessment custody, then fence the current Goal, latest assessment, actor and open inquiry. Exact replay returns the original Evidence; it cannot reopen a question. |
| Lost acknowledgement | Explicit resume checks exact committed Gap/Next identities before incrementing a retry identity. A committed Next is distinguished from a rejected proposal. Existing failed/unknown usage, pause, capacity and Outcome controls remain. |

The successful interaction is tested, including explicit correction. Guards alone are not treated
as proof that the workflow can complete.

## Executed focused evidence

- The captured assessment `gga_50d7b4d9d867801544a1e095d111296f51baaa39` is current, appears in
  history and retains its exact stored receipt. Its older adopted Next reads as historical rather
  than leaking a semantic exception. The probe uses PostgreSQL read-only connections, a forbidden
  model and the native pursuit-context reader; it neither resumes nor repairs the held database.
  [Rerunnable probe](../../artifacts/goal-work-publication-implementation-20261116/replay_captured.py),
  [result](../../artifacts/goal-work-publication-implementation-20261116/captured-replay.json).
- The synthetic same-Goal unsuccessful-attempt flow passes inquiry settlement, lost-publication
  response/replay, Next/authoring/Work, two exact approvals, independent **18 → 18 → 0** measurement,
  canonical closure and cold read. The committed assessment is consumed without another semantic
  request. The final fixed gate repeats this named case on the frozen source.
- Native reply tests pass current open replies, exact replay, permission controls, reused inquiry
  replies and interleaved closure. An external closure during a fresh reply rolls back that reply;
  its earlier exact reply remains readable. [Focused reply log](../../artifacts/goal-work-publication-implementation-20261116/replies-v17.log).
- Achievement with inconclusive/open causal attribution and a settlement in the achieving Gap
  passes. [Focused history/attribution log](../../artifacts/goal-work-publication-implementation-20261116/history-attribution-v16.log).
- Scoped new/core-path Ruff checks pass; strict Mypy passes the ten affected implementation modules.
  Broader touched-file lint also reports existing findings outside the changed behavior; no
  unrelated runtime/lint repair was added.

## Exact acceptance coverage

The final fixed selector contains **354 collected cases**. The count describes the receipt, not a
reliability claim. Every added selector is tied to a changed boundary.

| Gate | Native test / retained proof path |
| --- | --- |
| G1 | Extended `test_answered_native_inquiry_settles_once_from_cited_original`: settlement → current/history → Next. The new full-loop and attribution cases continue through Work and achieving closure. |
| G2 | `test_saved_goal_receipts_survive_legitimate_inquiry_changes`: external progress, resolution, rejection, supersession and a legacy expired stored row. Complete source/document/object access controls come from the selected `test_large_input_closure_admits_and_survives_native_access_correction` variants. Current activation deliberately preserves unresolved inquiries; legacy expiry is a fixture restoration, not a newly enabled runtime producer. |
| G3 | `test_current_question_projection_and_reply_use_canonical_state`, `test_reply_close_race_rolls_back_and_saved_reply_replays`, existing clarification and backend HTTP cases. |
| G4 | `test_gap_publication_fences_interleaved_inquiry_changes` rejects the racing publication without settling the externally changed inquiry, then explicitly refreshes and consumes the correction. `test_exact_native_settlement_proof_is_required` checks altered ordinal/reason and rejected admission. |
| G5 | `test_new_required_original_blocks_old_achievement_closure` blocks an already-stored mandatory-source change, explicitly reassesses and then closes from a valid current verdict. |
| G6 | `test_closure_checks_undelivered_relevant_changes` covers a revision before closure and injected at its native fence. Neither permits partial Goal closure; explicit reassessment follows the current source head. Existing scoped Next privacy/authority controls remain selected or focused. |
| G7 | Existing saved Action, oneoff Action, operational read, factual-new/reused, owner choice, managed-child and no_next cases now begin with real inquiry publication/settlement. They reach actual Work, Decision/dependency wait or bounded no_next wait as appropriate; factual read Work completes without a write. Component composition retains typed transfer and current authorization. |
| G8 | New Gap-publication and Next-publication lost-acknowledgement cases, plus retained selected tests for authoring/binding, issuance, exact approvals, confirmed effects, observation, Outcome and atomic closure recovery. Existing Learning/component publication and activation recovery assertions remain in the selected core. |
| G9 | `test_goal_loop_settles_inquiry_and_completes_after_unsuccessful_work` and the achieving/open-attribution case traverse native consumers and cold readback. |
| G10 | Typed stale input → saved history or explicit replan; exact original-access denial remains denial. Corrected source, publication and reply paths complete natively. Backend response and Ask saved-answer/finalization replay consumers are selected. |
| G11 | Existing missing/failed/stale/foreign proof, reservation settlement, finite allowance, unknown usage/effect and human-pause gates remain selected. The newly selected lifecycle cases participate in source hashing and collection, invalidating older incomplete proof. |

## Failures and corrections retained

Before repair, focused regressions reproduced self-invalidating settlement, stale mandatory-source
closure, closed-question projection and an interleaved inquiry update being silently overwritten.
The lost-acknowledgement test additionally demonstrated an already committed assessment being
requested again on explicit resume. These failures remain in versioned logs.

Fixture corrections did not relax runtime gates: revisions use a mutable source with ordered
versions; scripted assessment selects mandatory original handles; settlement removes the same
inquiry from reopen proposals; seed publication uses the coordinator's native dispatch scope;
lookup candidates and legacy expiry follow their actual current/retired APIs. A temporary overly
strict reply check was removed: a factual reply needs current question identity and authority, not
an unchanged old Gap. That rule would otherwise prevent legitimate replies after inquiry reuse.

An early final-gate start overlapped a focused fixture, so its database inventory could not pass.
It was interrupted rather than run to completion. The failed partial proof/logs are retained;
three abandoned owned fixtures were dropped after fresh OID/client checks and one retired itself.
The full original 42-database inventory was re-established before starting the final gate.
[Cleanup receipt](../../artifacts/goal-work-publication-implementation-20261116/interrupted-test-cleanup.json).

## Replacement and cleanup

- Added: saved-result authorization, typed stale-input errors, publication-aware assessment
  authorization, bounded canonical-question lookup and native lifecycle/race tests.
- Modified: existing publication/closure fences and current/historical consumers, composition
  wiring and the fixed native qualifier. No new runner, store, engine or retry policy.
- Removed: all `require_current_coverage` switches; duplicated Gap pre-publication authorization;
  the own-reply coverage exception and duplicate replay prequery; string matching for Next's
  mutable-input failure. Existing tool-specific stale-input recovery is preserved.
- SQL schema, migrations, dependencies, configuration and frontend: unchanged by this work.
  There is no temporary compatibility flag or dual read/write path to retire.
- Preserved: every tracked prior continuation file, original receipts, journals, Goal/Work IDs,
  exact approvals, human pauses and closed allowances. The original unfinished database remains
  `fyralis_goal_trial_53ca9e0af862`, OID `664242543`, with **22 same-Goal / 127 recent known charges**.
  It remains held at 18/100; readback repair does not resume it or assert business achievement.
- Remaining: final source-bound proof and postflight below; then separately authorized real-model
  semantic qualification. Frontend and company/production operation remain deferred/unverified.
  No new runtime cleanup is intentionally postponed.

## Final source-bound proof and preservation

Paused by the user before final qualification. The interrupted
`artifacts/goal-work-publication-implementation-20261116/core-final/proof.json` is failed/unfinished
and cannot authorize dispatch. Retain the focused successes separately. The next authorized work
is the fresh fixed gate plus the remaining shared Ask finalization/Learning publication checks;
no new model requests or continuation are authorized.
[Pause and preservation receipt](../../artifacts/goal-work-publication-implementation-20261116/paused.json).

## Resumed qualification — 2026-11-16

The user subsequently resumed the core completion objective with model authority. This supersedes
the pause above for new bounded cases; every old allowance and the original individually held Goal
remain unchanged. Eight omitted shared consumers pass. The first resumed broad gate caught a
regression introduced by the stricter current-input contract: replay of an already committed Outcome
incorrectly demanded that its consumed Gap remain current. One native receipt predicate now serves
both explicit resume and committed-phase consumption. Historical custody applies only to that exact
completed, not-achieved phase; fresh decisions still need a current Gap. Revoked input access blocks
replay without calls/effects, restoration permits continuation, and the combined case reaches closure
and cold readback. It is now part of the critical first screen. The replacement frozen-source gate
is running; no current full proof or actual-model success is claimed yet.
[Resumed gameplan](../plans/goal-work-system-completion-20261116.md),
[captured cause and prevention](../../artifacts/goal-work-system-completion-20261116/committed-phase-failure.json),
[focused proof](../../artifacts/goal-work-system-completion-20261116/outcome-replay-authorization.xml).
