# Real-model Work pilot from Home

The [driver repair report](work-pilot-driver-20261120.md) records the two
stops below and the controlled rerun with the versioned driver.

GPT‑6.2 Sol took the OPS-100 handover from expanded Goal Ask to verified
closure. The operator began on Home and opened the Goal through Company goals.
The Home card was prepared from a synthetic company source. The model handled
Ask, assessment, workflow authoring, execution choices, and Goal closure.
Slack and Jira were loopback simulators. The assignment started without a saved
workflow. [Home](../../artifacts/work-assignment-real-20261120/live/home.json) ·
[Ask admission](../../artifacts/work-assignment-real-20261120/live/ask-admission.json)

| Requirement | Executed proof |
| --- | --- |
| Use the late reply | The model asked Mina on Slack and waited. The simulator returned an empty check first and a wrong sender next. Mina replied during the operator’s pause. The worker spent nothing while paused and accepted only Mina’s correlated reply after resume. [Reply and pause receipts](../../artifacts/work-assignment-real-20261120/live/late-reply.json) |
| Apply one exact approval | The operator and a stale reviewer version were denied. Casey’s simulated reviewer session opened the request from Home and approved “Mina confirmed: Use the internal north queue. Rollout remains pending.” Jira saved comment 800 once. [Exact review](../../artifacts/work-assignment-real-20261120/live/exact-review.json) · [Approval receipt](../../artifacts/work-assignment-real-20261120/live/approval.json) |
| Revoke and restore recovery access | The test interrupted verification after the saved post. Home linked to the original Work. Revoking Jira read access hid the resume control and denied a direct request with 403. Restoring the same grant restored the control. The operator resumed from Home through the original Work URL. Replaying the command returned the same successor. [Interrupted Home](../../artifacts/work-assignment-real-20261120/live/interrupted-home.json) · [Revoked Work](../../artifacts/work-assignment-real-20261120/live/revoked-work.json) · [Resume receipt](../../artifacts/work-assignment-real-20261120/live/recovery.json) |
| Verify and reopen the Goal | Recovery used one bound Jira verification and one final real-model assessment. It reused the exact approval with zero replans or reposts. The expanded Goal and saved Ask showed closure. Chrome opened the independent readback on the original Work, and a fresh signed session confirmed the achieved Goal, earlier run, and read-only availability. [Readback](../../artifacts/work-assignment-real-20261120/live/achieved-readback.json) · [Signed reopen](../../artifacts/work-assignment-real-20261120/live/signed-reopen.json) |

All 18 real-model calls settled inside the 24-call, 16-minute cap. An overly
strict URL comparison stopped the test driver after Ask admission. A second
stop followed the fixture’s initial attempt to change a grant as the operator.
The driver continued the same assignment and counted settled usage against the
original cap and deadline. The grant test used the authenticated test workspace
manager. The original assignment, approval, and tool history remained intact.
[Usage](../../artifacts/work-assignment-real-20261120/live/total-usage.json)

All nine existing usage holds, one human pause and six pinned Slack receipts
matched. The preflight databases were retired. One simulator database and its
local, read-only server remain for reviewing the result.
[Preservation](../../artifacts/work-assignment-real-20261120/live/preservation.json) ·
[Original Work](http://127.0.0.1:54696/?view=work&work=goal-pursuit%3A3abfa30b65ccc9690c0ecca8103ba277e19b188dbc713d67c412aa6b0cef1c42)
