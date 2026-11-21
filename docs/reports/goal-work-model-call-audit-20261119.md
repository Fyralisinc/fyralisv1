# What slowed down Goal-to-Work

I found **at least 100 preventable model contacts** among **876 readable
assignment contacts** in 75 capture groups. The flagged calls account for
about 3.13 million reported input tokens. Request and response timestamps
were available for 97 of them and sum to about 40 minutes and 35 seconds
across the saved runs. That sum measures time between recorded request and
response files, including transport. User wait and production reliability
require their own measurements.

The recurring cause was a weak handoff between stages. The system already knew
some facts, such as which job had run, what approval existed, or which steps and
arguments were permitted. It made the next model rediscover those facts or
regenerate a decision it could have constrained before inference. A larger cap
lets that loop run longer.

| Preventable contact | Count | What the call history shows |
| --- | ---: | --- |
| Reassess the same outcome after an information-only job | **58** | After a read or patch preparation, Gap assessed the current result. Outcome then evaluated a company effect that had never occurred and caused a second Gap. In the earlier Alpen Jira recovery, calls 20–24 did this after a comments read. The onboarding canary spent calls 13–17 revisiting the same 18/100 result after read-only policy and cohort checks. |
| Generate or repair mechanically invalid output | **18** | Five Alpen plans added the same unissued step. Their version and completion keys were correct, but the error message blamed those fields. Other runs retried undeclared values, undisclosed Jira or Slack reference kinds, a reused command ID, an inexact quote, and an inquiry answer with no issued reference. |
| Plan work that cannot run with the advertised prerequisites | **16** | PR #19 selected checksum verification before the brief existed. PR #20 referred to a nonexistent draft and then discovered it could not satisfy preparation before steering and approval. Alpen authoring stopped when a complete Jira page was the only available check for exact saved text. |
| Rediscover native identity or proof | **8** | Gap and Next separately searched for the mapping from Jira ID `100` to STR-4366. The late-reply run searched for a wait and wake event the worker had already recorded. A closure retry omitted the exact approval and independent local check. An onboarding final check searched older policy and failed cases when it already held the verified full-cohort retest. |

Each counted row is tied to an observed response and an incident. A later
corrected response that advanced the assignment stays outside the lower bound.
Changes to instructions, genuinely new or conflicting evidence, exact human
approval, and independent retests also stay outside it. For example, a newer
release-owner decision legitimately invalidated the first customer draft and
required fresh approval. Seven contacts had unknown provider usage and one
delivery interruption had known usage. Their receipts are visible separately.
[Call-by-call review](../../artifacts/goal-work-model-call-audit-20261119/reviewed-calls.tsv).

## Where to cut the rework

| Priority | System change | Proof of improvement |
| --- | --- | --- |
| **1. Reuse the current assessment** | Publish the typed read result, update the relevant condition, and choose the next useful action. Run an additional assessment only when a current original, a requirement, or a real intervention changes the conclusion. Keep causal analysis of a completed read off the critical path. | Replay the Jira, onboarding, and patch-preparation traces. The saved unmet result reaches Next once. When the independent retest already meets the Goal, the final check uses that exact cohort and closes once. A stale or wrong cohort still blocks closure. [Current read-only regression](../../tests/product/test_goal_work_achievement_attribution.py#L38). |
| **2. Check prerequisites before offering Next** | Give Next a concrete offer that can be compiled on the current scope. For a write, identify the producer of the future draft, the exact approval route, the authorized target, and the independent verifier. Where a prerequisite is genuinely missing, ask for that specific fact or route the work to the scoped read that can supply it. | PR #19 starts with the absent brief and reaches draft, review, publication, and checksum verification on the first viable plan. PR #20 distinguishes writing the first draft from reusing an existing one. The Jira exact verifier refuses changed text and binds the saved ID and confirmed text. [Current planner offers](../../src/fyralis/app/goal_pursuit.py#L700), [exact Jira regression](../../tests/product/test_goal_work_recovery_journey.py#L639). |
| **3. Stop making the model reconstruct mechanics** | Emit fixed plan IDs, argument slots, typed reference kinds, and completion predicates from the native agreement. Let the model supply business content and resolve real choices. Reject a materially identical failed proposal before another paid attempt, and expose the actual constraint in feedback. | Replay the five invented-step plans, duplicate invocation, undeclared input, and incorrect reference captures. The initial issue is either prevented or corrected once with precise feedback. An invalid attempt issues zero external writes. |
| **4. Carry signed evidence between stages** | Carry the installed resource alias, exact actor and approval, worker resume event, and independent observation together when they support the declared outcome. Refresh or invalidate precisely when the source or grant changes. | The original Alpen Jira assignment handles a legacy numeric-only read by taking one scoped refresh, then resumes on the same assignment without an evidence upload. The captured late-reply case closes when the native wake audit and exact approval arrive together. A revoked grant or changed approved draft still stops execution. |

Several protections already exist. The current coordinator skips the separate
causal pass for a settled read-only job in the tested unmet case. The supported
Jira reader now returns a verified issue key and offers exact body comparison
by comment ID. The authoring boundary checks named inputs before adoption.
The remaining gap is composition across these protections. Next currently
uses the presence of a usable verification profile as part of its one-off
offer. That does not establish that the offered verifier covers the exact
intended effect or that every prerequisite is reachable. The observation
wake digest also tracks evidence generations and due times. The repaired
STR-4366 run still needed two operator handoffs before it could use the new
read and verifier. Its successful 17-call window is evidence for recovery with
assistance. [Current offer and wake logic](../../src/fyralis/app/goal_pursuit.py#L700),
[wake digest](../../src/fyralis/app/goal_pursuit.py#L3056),
[STR-4366 receipts](../../artifacts/alpen-str4366-fresh-window-20261119/verified-window/result.json).

## How to measure progress

Use first-pass contract acceptance, paid repeats on an unchanged rejected
decision, evidence rediscovery, and median and p90 time from delegation to the
first useful step. Also measure time to verified outcome separately from time
spent awaiting an owner or approval. Keep completion and independent verified
readback in the acceptance gate. A faster closure based on weaker evidence
would fail it.

The first release gate should require **zero paid repeats on the same rejected
decision** and **zero duplicate reassessments on the same authoritative basis**
in the captured regressions. Then evaluate first-pass acceptance and elapsed
time on held-out Goal types. The 100 calls above are a historical floor. A
current same-input comparison is needed to attribute savings to any release.

## Coverage and reproducibility

The inventory scanned saved Goal-to-Work and qualifying Work traces for the
November 12–19 campaigns, including the repo captures, the saved onboarding
archives, and retained PR #19, PR #20, Alpen planner, and overlapping-effect
pilots. The initial scan joined requests and responses by call ordinal within
a capture and deduplicated 60 mirrored assignment receipts. Nine other
readable contacts were preflight or control traffic outside the assignment
denominator. The retained ledger has decoded output or a recorded action for
866 contacts. The decoder distinguishes search, assessment, selection,
authoring, execution, and outcome. The incident review joins confirmed examples
back to each physical contact and leaves the other rows unclassified as rework.

Temporary pilot directories disappeared after the initial scan. The ledger
retains the 200 decoded contacts from those directories and marks them as
retained observations. The other 676 contacts remain reproducible directly
from their raw receipts. [Retained temporary records](../../artifacts/goal-work-model-call-audit-20261119/retained-temporary-calls.tsv).

**195 historical response paths across 17 capture groups were cloud
placeholders.** Some groups also had readable responses. The 195 count
represents file paths, which can include mirrors of the same call.
I checked available historical reports as corroboration. Those reports
document further failures, including the early Action-as-inquiry correction
and the missing requester-decision continuation, without providing a body
for each contact. These cases remain outside the numbered findings.
[Early Next correction report](goal-work-model-feedback-20261112.md),
[requester-decision report](goal-work-repaired-model-20261113.md).

Run the inventory decoder, then the reviewed join, to regenerate the ledger
and confirmed rework counts using raw receipts and retained temporary records.
[Decoder](../../artifacts/goal-work-model-call-audit-20261119/audit.py),
[incident join](../../artifacts/goal-work-model-call-audit-20261119/review.py),
[coverage and missing paths](../../artifacts/goal-work-model-call-audit-20261119/inventory.json),
[totals](../../artifacts/goal-work-model-call-audit-20261119/summary.json).
