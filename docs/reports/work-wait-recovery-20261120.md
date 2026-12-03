# Recover saved results and advance the reply inbox

Both previous failures reproduced on native Work with PostgreSQL. A terminal
export was already saved on the approved-release Work when its worker failed.
At restart, provider polling requirements prevented local settlement. An
external expectation repeatedly examined the same first eight inbox receipts,
and broader replay stopped at the first denied receipt. [Before](../../artifacts/work-wait-recovery-20261120/reproduced.xml)

| Requirement | Runtime paths | Executed proof |
| --- | --- | --- |
| Settle an authorized saved export without reserving another tool call | The installed deferred-job worker reauthorizes the Work and its saved results, then settles a terminal result for the exact wait before applying new-poll capacity, pacing or verification-reserve requirements. | The interrupted export settled on `/work/deferred-job-work` without a provider call, tool charge or model turn. The same exact decision was subsequently approved, published once and independently verified with the original seven-slot allowance. |
| Revoked inbox rows cannot prevent eligible replies from resuming the original Work | Expectation registration and explicit pending replay share a bounded, least-recently-scanned inbox selection. Scan position persists with each inbox row. Current source access and exact request correlation still control consumption. Hosted reply intake checks saved evidence before enforcing its physical polling cap. | In both recovery paths, the seventeenth receipt attached once even when a new service was constructed between bounded pages. The first sixteen stayed pending and inaccessible. Both original `/work/reply-behind-revoked-items-*` routes went from waiting to queued to verified completion. Recovery itself used zero tool calls. |

[Native HTTP and PostgreSQL evidence](../../artifacts/work-wait-recovery-20261120/recovery.xml) · [Installed Goal/Slack/Jira journey](../../artifacts/work-wait-recovery-20261120/goal-reply.xml) · [Migration and replay check](../../artifacts/work-wait-recovery-20261120/migration.xml)

The forward migration adds one nullable scan timestamp and a partial index.
Provider payloads, original intake times, delivery state and explicitly issued
wait and action identities retain their custody. The former process-local retry
cursor and repeated first-page scan were replaced. The reply registration race,
duplicate delivery and rollback checks passed against the same native paths.
Deployment requires applying the migration to the target database. Qualification
used owned synthetic fixtures and native provider simulations.

All 42 scoped native checks passed. The read-only before/after comparison matched
74 pursuits, including nine unknown-usage holds and one paused pursuit, plus
34 retained receipt files. All 55 original database identities matched. Owned
test databases were retired, and the final catalog contained only the original
databases. No real-model contacts were made.
[Source-bound test receipts](../../artifacts/work-wait-recovery-20261120/proof.json) · [Preservation](../../artifacts/work-wait-recovery-20261120/after.json)
