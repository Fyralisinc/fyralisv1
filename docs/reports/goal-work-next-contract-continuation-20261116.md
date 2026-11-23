# Same-Goal continuation — stopped during assessment consumption

**The Goal remains unfinished at 18/100 failures.** The powered continuation used **3 new known
model requests and 2 tools**, then stopped at its first unresolved native failure. The original
19 requests/9 tools remain unchanged: **22 same-Goal requests and 11 tools cumulatively**. All
new usage is settled. Company accounts stayed disconnected; frontend stayed deferred.

## Requirement → affected paths → proof

A durable Goal adoption can reserve a Work identity before Work is issued. Fresh authorized
capacity must recover the same settled Goal while preserving old charges, confirmed effects,
current authority, uncertainty holds and human pauses.

`GoalPursuitCoordinator.restart_pursuit` previously read that absent Work unconditionally. A native
regression reproduced `WorkNotFound` after adoption and before issuance. The minimal repair accepts
absence only in handoff with the matching durable command receipt. Existing missing-issued-Work,
fresh-authorization, unknown-usage/effect and human-pause checks remain. No contract, schema,
migration, runtime configuration or compatibility path was added.

Two focused native tests passed, including native successor admission, subsequent authored Work,
one effect, replay and unchanged predecessor usage. The refreshed source-bound **323-case gate
passed with zero failures/errors/skips**; its actual consumer accepts the current source. It took
46m52s. [Focused failure/proof](../../artifacts/goal-work-next-contract-continuation-20261116/native-reproduction.json),
[exact source delta](../../artifacts/goal-work-next-contract-continuation-20261116/scoped-source-change.json),
[current core proof](../../artifacts/goal-work-next-contract-continuation-20261116/core/proof.json).

Read-only restoration and cold read passed with the native database unchanged. Installed-CLI
plain/MCP loopback controls passed with zero real-model contacts. The first zero-contact preparation
found the original three synthetic grants had expired during hibernation; its failed bundle and
unchanged native export were retained. Live preparation renewed only those three grants' expiry
through native compare-and-swap issuance, preserving principal, tools, effects, resource, connection
and exact Bob approvals. No database copy or direct SQL state/counter/deadline edit was used.

## Actual continuation and exact failure

The user explicitly authorized finishing the same trial with model authority. The host selected
32 additional physical requests/25 minutes/32 tools, gpt-6.1-sol/medium, 120s/contact, 20MB input and
4M conservative input units. The old allowance stayed closed. Native expiry and a fresh host-issued
restart authorization admitted a successor for the original Goal/version and world. AC power at
100% and a temporary sleep assertion were verified; power and proof were checked before contacts.

1. The same Goal retained its below-1% target, fixed O001–O100 cohort, handover_ready=false and
   Bob approval for each configuration write. The existing confirmed blue effect remained intact.
2. Fresh independently executed local facts reported blue and 18/100 failures, with the current
   copper instruction. They received a distinct immutable observation identity.
3. Real-model requests1–2 searched for any later copper approval/execution or complete-cohort result.
   Request3 correctly answered **not_achieved**, preserving the distinction between completed blue
   Work and unchanged business failures.
4. That answer also settled a previously open inquiry about a later independent acceptance run.
   Goal Gap published assessment `gga_50d7b4d9d867801544a1e095d111296f51baaa39` and resolved inquiry
   `inv_aa80cc54f9f805521556059401f691be` in its publication transaction.
5. The pursuit immediately reauthorized the published answer's frozen input receipt as current.
   The inquiry had now changed because of this same assessment's own settlement. Strict receipt
   comparison raised **“question inquiry input changed or became inaccessible”**. The pursuit held
   in assess before Next, new Work, any new approval or any new configuration effect.

This is a post-publication input-lifecycle failure. The saved inquiry's `closed_by_run` equals the
new assessment's `question_run_id`. A read-only native reproduction rejects the current-input
check, while historical visibility authorization succeeds for the same receipt. Sources remain
accessible. That historical check was diagnostic only; no runtime authorization was bypassed.
[Captured cause](../../artifacts/goal-work-next-contract-continuation-20261116/failure-cause.json),
[rerunnable native diagnostic](../../artifacts/goal-work-next-contract-continuation-20261116/diagnose_inquiry.py),
[held checkpoint](../../artifacts/goal-work-next-contract-continuation-20261116/live/checkpoint.json),
[native records](../../artifacts/goal-work-next-contract-continuation-20261116/live/native-records.json.gz).

The passing gate covered the repaired restart and existing journeys; it did not cover immediate
consumption of a Gap that resolves an inquiry included in its own input receipt. Test counts do
not establish that transition. No further runtime fix or model retry was attempted after this stop.

## Remaining requirement

Recognize the published assessment's own committed inquiry changes during subsequent consumption,
using their native publication/settlement provenance. Preserve current visibility/revocation and
rejection of genuine external changes. The smallest next native gate must prove open inquiry →
Gap publication/settlement → immediate current consumption/Next, plus cold replay and external
change/revocation controls. A blanket historical-input waiver is not established as a valid repair.

The second approved intervention, 0/100 measurement, canonical Goal closure and terminal cold
readback remain unverified. Initial Ask/reply interpretation, frontend and company operation remain
outside this core trial. The model's valid assessment was persisted; successful runner consumption
was not achieved.

## Spending, preservation and cleanup

The three new requests settled in about2m11s; zero unknown usage, outstanding reservations or held
input units remain. **Unused29 requests/22m48.683s/30 tools are CLOSED**, with no transfer, refund or
silent continuation. All earlier closed allowances and105 known prior charges remain intact;
the recent known total is127. [Exact proposal/authority](../../artifacts/goal-work-next-contract-continuation-20261116/authorization.json),
[closed allowance](../../artifacts/goal-work-next-contract-continuation-20261116/closed-allowance.json),
[disposition](../../artifacts/goal-work-next-contract-continuation-20261116/live-disposition.json).

All280 original trial files, including the original19 request/response pairs, checkpoint, world
and effect journal, remain byte-identical. All3,877 older protected files and41 original database
identities remain intact. The same owned database `fyralis_goal_trial_53ca9e0af862`/OID664242543 is
retained for the unfinished native checkpoint, with zero active clients. Temporary core fixture
DBs were retired; no independent continuation copy was created. Authentication is unchanged,
private model homes are absent, and the temporary sleep assertion is released at closeout.

Added: one regression, versioned continuation/diagnostic receipts and this report. Modified: the
existing restart read, current/journey records and a reusable learning. Superseded/retired runtime
paths, schemas and compatibility flags: none. Historical failures, grants/events, receipts, pauses
and budgets are preserved. No new architectural decision or explicitly agreed deferral requires
a decisions/TODO edit. [Final preservation and cleanup](../../artifacts/goal-work-next-contract-continuation-20261116/closeout.json).
