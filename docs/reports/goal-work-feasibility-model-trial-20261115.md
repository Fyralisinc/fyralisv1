# Real-model Goal loop: unmanaged child Goal stop — 2026-11-15

Closeout of the approved 2026-11-14 synthetic trial. **The full loop did not complete.**
The original Goal remains active at 18/100 failures. One read-only Work completed; there were no
configuration writes, Bob approvals or child Goal creations. Company accounts stayed disconnected;
frontend remained deferred. No runtime fix, retry, replan or new model request followed the stop.

## Exact spending and closure

| Bound | Approved | Used | Unused and CLOSED |
| --- | --- | --- | --- |
| Physical requests | 40 | 22 known, zero unknown | 18 |
| Execution | 25 minutes | 12m17s, rounded up to hold | 12m43s |
| Native tools | 32 | 10 | 22 |

All 22 HTTP contacts settled as known; native reservations also equal 22, with no unsettled request
or reserved input units. Known usage: 558,128 input tokens, 17,729 output tokens. Prior 83 known
charges remain unchanged; recent known total 105. Earlier closed 12/895s/22 and5/550s/21 are untouched.
[Closed allowance](../../artifacts/goal-work-feasibility-trial-20261114/closed-allowance.json)
retains all accounting. Re-entry is denied before model/database construction; the unused portion
is not continuation authority.

## Observed native route

1. The model assesses the original Goal as not achieved, then selects correction to blue through
   Bob's exact approval route with independent 100-case verification.
2. Authoring returns unsupported: it cannot enforce the conditional suppression of an already
   completed write. The coordinator durably returns that feedback to Next within its native bound.
3. Next chooses a **read-only Action**, not a factual Question. Its first draft cites an unissued
   source with a mistyped identifier. Native feedback names allowed references; an explicit
   corrected draft compiles without discarding the read-only scope or full-cohort checks.
4. Actual native Work completes policy read and verification. Both results report legacy routing,
   handover_ready=false and 18/100, with native observation timestamps. No write is attempted.
5. Reassessment first says not achieved, an Outcome assessment runs, and a later Gap becomes
   undetermined, saying a fresh independent cohort result is not established. The new explicit
   uncertainty policy lets the trial continue.
6. Next proposes a new Goal: “Establish the current independent O001–O100 failure result and tested
   configuration.” It has no existing independently admitted child. Native handoff rejects the
   unmanaged child and explains the supported alternatives: factual Question, Action or independently
   admitted Goal. The one automatic Next correction had already been used for step 2, so this becomes
   needs_attention. The shared fail-fast runner stops before any additional action or spending.

[Observed native route](../../artifacts/goal-work-feasibility-trial-20261114/observed-route.json),
[checkpoint](../../artifacts/goal-work-feasibility-trial-20261114/live/checkpoint.json), model request/
response receipts and the native export are preserved. A read-only database re-read matches the
held pursuit exactly; the original Goal is active and only one native Goal exists.

## Requirement → paths → executed proof → remaining gap

| Requirement | Actual-model evidence | Qualification boundary |
| --- | --- | --- |
| Unsupported method feedback reaches Next | Unsupported proposal → durable feedback → different completed read Work | Exercised |
| Bounded source correction can finish Work | Mistyped source rejected → explicit corrected draft → completed native reads | Exercised |
| Factual Questions have read-only authority | No factual Question was selected; the completed read originated from an Action | Still native-only qualification |
| Valid uncertainty may derive new work | Undetermined assessment advances to Next | Exercised; not Goal achievement |
| New Next is executable and the Goal ultimately closes | Unmanaged child Goal rejected with no further automatic correction | Failed; no 0/100, approved write or unsuccessful-write loop |

The immediate stop is the planner/consumer mismatch at the unmanaged-child boundary in the
[existing coordinator](../../src/fyralis/app/goal_pursuit.py). Its automatic correction condition
requires revision 0; current Next attempt is 1. These facts explain this stop. This trial does not
establish why the model preferred a child Goal or why it later discounted the timestamped 18/100
verification. Those semantic questions remain open; no system-wide root-cause or repair claim is made.

The unchanged [261-check native proof](../../artifacts/goal-work-feasibility-20261114/core-v2/proof.json)
is still source-current. It proves controlled paths; it does not qualify this actual-model sequence.

## Preservation and cleanup

[Closeout](../../artifacts/goal-work-feasibility-trial-20261114/closeout.json) verifies all 40 original
name/OID database identities, 3,367 protected historical files and frozen preparation files unchanged.
One owned unfinished checkpoint is intentionally retained: `fyralis_goal_trial_7b155f5e7781`,
OID 663451429, zero clients, for exact investigation. No extra temporary copies remain.

Original credentials are unchanged. One cache-only private directory remained after shutdown;
it contained only three SQLite shared-memory files, with no credential/configuration copies and
no open-file owners. It was removed after scoped ownership checks; no private model home remains.
[Cleanup receipt](../../artifacts/goal-work-feasibility-trial-20261114/private-cache-cleanup.json).
An initial closeout assertion and a dependent read failed before this cleanup; closure records were
then completed. Neither caused spending, changed runtime behavior or altered the held checkpoint.

Current/journey/TODO/learnings and linked preparation/plan histories record the observed outcome.
No architectural or runtime decision changed, so decisions.md is unchanged. No application tests
were run after the stop; only current-proof, accounting, preservation, re-entry and text checks.
Actual Goal completion, arbitrary concurrency, frontend and company operation remain unverified.
