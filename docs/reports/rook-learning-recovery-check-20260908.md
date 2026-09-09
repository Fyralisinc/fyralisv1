# Rook Learning recovery check — 2026-09-08

Read-only inspection of fyralis_rook_downstream_151112a1038d establishes that the current runtime
cannot resume the timed-out Learning seed. No provider call, database mutation or retry performed.

The first assimilation batch is complete with17 State entries. Learning frontier has four seeds:
seed1 completed, seed2 failed, seeds3/4 queued. Seed2 attempt1 completed (Search); attempt2 failed
with provider_call_failed:CodexCliTimeout and no response. Seven physical model attempts and seven
embedding attempts remain charged; any continuation under the48/128 cap has41/121 remaining.

ScientificLearningLoop._call_hypothesis_model catches the timeout and calls
_fail_hypothesis_attempts. That marks the attempt failed, marks the learning run completed with a
failed_terminal outcome, increments its semantic-call accounting, and marks the seed failed.
_claim_seed explicitly raises SemanticRunConflict for a failed seed. Thus ordinary resume replays
completed work and then stops at the same failed seed without retrying its model call. Clearing only
the seed status would be insufficient: run_next_seed also assumes non-inflight recorded attempts
have response JSON, which is absent for this failed attempt. No attempt/seed records were cleared.

This is not the earlier frozen-clock assimilation lease issue: assimilation here is complete.
It is a missing explicit Learning retry lifecycle for known caught transport failures. A retry must
preserve the failed attempt, reuse the frozen second-turn input/search results and completed first
seed, count a new physical attempt, and avoid treating an unknown inflight crash as a known timeout.

Smallest next implementation gate: explicit bounded retry for a settled transport timeout, with
append-only retry evidence and provider-free controls for unchanged input, completed-work replay,
call accounting, and rejection of terminal semantic/indeterminate failures. Verify on a disposable
clone before using live calls. Do not rebuild initial State or silently skip the failed hypothesis.

Original live receipt041fa2058728 and checkpointfa8d321126f8 remain untouched. This check changes
only documentation; no live recovery success or subsequent first-week qualification is claimed.
