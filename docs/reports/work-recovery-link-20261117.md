# Work recovery links

The original Work bookmark opens the latest run of its assignment. Work and the expanded Goal list one assignment, and **Work history** keeps the earlier runs and their saved steps. An existing link to a successor also opens the assignment. Controls use the current native run’s ID and version. A pending command remains tied to the run that issued it.

| Requirement | Affected path and executed evidence |
| --- | --- |
| Preserve the original bookmark | Reproduced the stopped-predecessor view in Chrome using the exact URL saved by Ask in the original real-model run. With the fix, the same URL opened the achieved result and kept the original ID in the address bar. Reload and successor-link access also passed. |
| Keep earlier runs visible | The browser opened the original investigation inside **Run 1 · Stopped** and read the model’s saved version 2 plan and fixed-cohort direction. The approved repair and verification remained in the same assignment history. |
| Show current progress and scope controls correctly | Native recovery through the original ID resolved to the active successor. A native test paused and resumed that run using the projected ID and version, then read its completed Work step. A frontend regression checks that a response lost on the predecessor cannot redirect its control command to the successor. |
| Keep one assignment in each entry point | Work and the expanded Goal each showed one row for the recovered Goal. The Goal row opened the original stable Work link. |
| Preserve results and accounting | The original link displayed **Goal achieved** and opened the independent measurement of 0 failures out of 100, down from 18. The test-company Goal, Work, Evidence, pursuit records, configuration, and unknown-usage accounting fingerprinted identically before and after the browser run. |

The Work read joins the exact admitted Goal version and validates the persisted predecessor chain under the existing principal checks. No migration or execution change was needed. Historical steps render as saved receipts. The browser test used the original test-company database and the persisted results of the completed real-model run. The preview rejected write requests, and the test made no new model calls. An initial verification setup blocked the existing Work list’s row locks. The final run used ordinary locks on the two completed rows while rejecting write requests and comparing durable records.

The frontend build, TypeScript check, 32 focused frontend tests, and two native lifecycle tests passed. The original test-company database remains available with zero active clients. [Proof summary](../../artifacts/work-recovery-link-20261117/result.json) · [Native tests](../../artifacts/work-recovery-link-20261117/native-tests.xml) · [Frontend tests](../../artifacts/work-recovery-link-20261117/frontend-tests.log)

[Before the fix](../../artifacts/work-recovery-link-20261117/before-original-bookmark.png) · [Verified result on the original link](../../artifacts/work-recovery-link-20261117/after-original-bookmark.png) · [Earlier run in history](../../artifacts/work-recovery-link-20261117/after-preserved-investigation.png) · [Browser receipt](../../artifacts/work-recovery-link-20261117/after.json) · [Original real-model recovery](work-assignment-real-model-recovery-20261117.md)
