# Alpen partner-launch stress audit

The run verified one exact Jira comment after a draft revision, a stale
approval rejection and an independent readback. Two controlled replays found
that the same Work path can also verify a comment containing an outdated
operational claim. The approved action and its transport receipt are durable.
The decision still needs a current business basis, and the Work page needs a
reliable way to present that conclusion. [Original Work](http://127.0.0.1:54637/?view=work&work=alpen-partner-launch-stress) ·
[Original receipts](../../artifacts/alpen-tools-stress-20261119/browser/work-proof.json).

## Priority findings

### P1. Exact approval can authorize an outdated business claim

In two isolated replays, the simulated CloudWatch alarm returned to `OK`.
One change happened before the final approval and the other happened after
approval but before Jira dispatch. Both runs published one comment saying
`Production alarm ALARM` and closed as completed. Neither run reread the
alarm before posting. [Before approval](../../artifacts/alpen-tools-stress-audit-20261119/before_approval/finding.json) ·
[After approval](../../artifacts/alpen-tools-stress-audit-20261119/after_approval/finding.json).

The decision digest binds saved results and exact arguments. Work rechecks
authority and calls `result_is_current`. That method returns true after the
authority check whenever a binding supplies no currentness callback. The
Alpen bindings register account-generation checks and omit those callbacks.
The approval basis also gathered **both** the old `OK` and the newer
`ALARM` receipts from the health step. The live decision requires a named,
current observation for the fact that controls the write. A saved result and
a fresh authorization are distinct facts. [Approval basis](../../src/fyralis/execution/decisions.py#L82) ·
[Currentness fallback](../../src/fyralis/tools/dispatch.py#L315) ·
[Alpen binding](../../src/fyralis/connectors/operations/alpen_reads.py#L413).

The original fixture changed the alarm before steering, then kept it fixed
through approval, dispatch and closure. Its stale-approval case changed the
proposed text. That is why the exact-hash gate passed while freshness remained
untested.

Require current evidence for the facts that control a consequential decision.
A historical observation can remain readable and retain its timestamp. A
newer observation supersedes it as a current decision input. Revalidate the
specific live facts before approval and before dispatch under a bounded
freshness policy. On drift, reopen the affected decision on the same
assignment. Require a fresh approval when the effect changes. Run both
replays as regressions and prove the valid replacement publishes once and
closes. The eventual receipt can state when the source was checked.
Interaction rule `rule/name-object-scope-consequence`.

### P1. Verification can grade the wrong record

A focused replay of the actual presentation function used two events from
the same Calendar tool and account. One event was confirmed and the other
cancelled, satisfying their separate admitted checks. The UI kept only the
later event and applied both checks to it. It displayed a false failure for
the first event.
[Reproduced output](../../artifacts/alpen-tools-stress-audit-20261119/presentation.json).

The native completion reducer matches the tool version **and** the check's
resource scope. The frontend recomputes the checks, groups results by
tool/version and drops the resource condition. The original run had one
resource per tool and selected only the newer CloudWatch result for
completion. It could not expose this failure.
[Native check matcher](../../src/fyralis/execution/runner.py#L66) ·
[Frontend verification](../../web/src/app/workPresentation.ts#L156).

Have the completion path issue the evaluated check, record reference and
result receipt together. Use that one projection everywhere Work presents a
verdict. The smallest acceptance case is two differently valued resources
served by one tool and account. Both checks must stay individually correct
when read on the original Work link. Interaction rule
`rule/cover-reachable-states`.

### P1. The completed page hides what the requester got

The browser showed 22 copies of “Recorded checks passed.” Opening the plan
showed Plan 4 and named the requested revision. The final Jira text was
accessible through Activity → `jira.comments.read` → View confirmed result,
where it appeared inside the raw JSON. The generic result also treats a
successful read of an active alarm as a passing check. Passing means the
record met the declared predicate. The business decision was a launch hold.
[Work result rendering](../../web/src/app/WorkReceipt.tsx#L471) ·
[Activity rendering](../../web/src/app/WorkReceipt.tsx#L676).

Ordinary Work completion stores selected command IDs and sets the status.
It has no required outcome projection, and the saved frame in this run had
`outcome=null`. The Jira write was outside the selected completion receipts
because the independent read established the check. The renderer excludes
that write from its top result and filters input-only operations. The
Goal-backed screen already has an observation to render as a finding. The
two entry paths expose different information for the same user need.
[Native completion](../../src/fyralis/execution/runner.py#L510) ·
[Goal-backed result](../../web/src/app/WorkAssignment.tsx#L984).

The product should surface the verified effect, the target and the decision
in the first result. For this run that is “Launch hold notice posted and
verified in Jira OPS-100 because the production alarm was active at the
time of the check.” A named verification disclosure can retain all 22
checks, and activity can retain every tool receipt. Plan history should
retain why the new alarm changed the decision and why the reviewer revised
the text. Today the detailed view shows only the latest plan and the last
three messages. Verify that someone can identify the effect, consequence,
and last meaningful revision without opening the raw receipt.
Interaction rules `rule/name-object-scope-consequence` and
`rule/reads-without-seeing`.

### P2. Waiting can strand ready work

The original run did all independent reads before declaring the export
wait. A controlled replay declared the same wait immediately after export
launch while the Calendar step was already ready. The worker polled the
pending export and scheduled zero independent reads. The single Work
status changed to waiting, and the worker selects a waiting item for
execution only when its wait or Work deadline expires. The deferred
intake can wake the whole Work item on terminal status. This implementation
supports overlap while an external job runs and stops general execution
once the wait is recorded. [Early-wait replay](../../artifacts/alpen-tools-stress-audit-20261119/early_wait/finding.json) ·
[Wait transition](../../src/fyralis/execution/runner.py#L494) ·
[Worker selection](../../src/fyralis/execution/worker.py#L25).

Represent an outstanding provider job against its dependent step and keep
eligible independent steps runnable. Enter a whole-assignment wait when
there is nothing else ready. An acceptance case should wait early, finish an
independent result, respect the polling interval, and resume the dependent
step when the same job settles. Interaction rule
`rule/cover-reachable-states`.

### P2. The runner loses the information it needs to recover from provider errors

The scripted Ramp retry worked because the fixture switched the server
response to success and then supplied the next decision. The saved result
only said `operation_failed` and “Inspect the connection or correct the
unconfirmed request.” A new loopback probe sent a rate limit with
`Retry-After: 17`, a service outage, an access error and a missing record.
All four yielded the same Work feedback. The read transport can parse the
retry hint. Its last-attempt exception and the dispatcher catch-all discard
that information before Work receives it. [Feedback replay](../../artifacts/alpen-tools-stress-audit-20261119/read-failure-feedback.json) ·
[HTTP handling](../../src/fyralis/connectors/http.py#L198) ·
[Dispatcher feedback](../../src/fyralis/tools/dispatch.py#L529).

Carry a safe failure classification and any provider-approved retry time
through the tool result. Preserve a combined “access or existence unknown”
state where the provider intentionally conceals which is true. Retry only
eligible reads and leave successful siblings intact. Test that the
rate-limited operation calls the provider after the indicated interval and
the access case offers a scoped recovery. Interaction rule
`rule/error-states-recovery`.

## What the stress result measures

The positive gates remain useful. Four requests overlapped. The early
write was blocked. The successful siblings of Ramp survived the retry.
The revised draft rejected the prior approval. The deferred export woke
Work and the saved Jira comment matched the finally approved exact text.
The original native Work link read back as completed after host
recomposition.

The test preinstalled tools, scoped accounts, the outcome “publish one
approved internal hold,” ten bound steps, five typed transfers, and the
checks. It expected the alarm to be `ALARM`. The simulated requester
explicitly told Work to refresh that alarm and publish a hold. Four
versions of the plan kept the same prerequisite graph and changed its
intent and wording. The experiment establishes that the runner can enforce
and carry that plan. Autonomous tool selection, graph revision, and
judgment under conflicting evidence remain open.
[Test admission and checks](../../tests/product/test_alpen_tool_stress.py#L204) ·
[Steering](../../tests/product/test_alpen_tool_stress.py#L502).

Nineteen provider checks were `/complete == true`. Five of the 20 new
operations supplied values used in the final text, counting Drive through
the packet dependency. The other 15 were participation gates. A passed
read says that an authorized result arrived. It supplies no business
predicate for launch readiness. One example is visible in the browser
receipt. Jira said “Review 2026-11-19T17:00:00Z” and the final approval
occurred at 02:38 UTC on November 20, **9 hours 38 minutes later**. The
test checked that the calendar time appeared and the Jira readback matched
it. It had no check that the time represented a future review or was
clearly labeled as a past record. A business test should use an outcome
whose correctness changes when a critical source changes and should
measure whether its final effect still makes sense. [Exact approval and time](../../artifacts/alpen-tools-stress-20261119/browser/work-proof.json).

The run recorded 31 scripted decisions, 28 tool reservations, and 27
settled tool results. The extra reservation is the first Jira draft that
the requester revised before dispatch. The provider received one write.
The provider receipts show two legitimate repeat reads, one Ramp retry
and one CloudWatch refresh. The fixed scenario and clock give no
real-model latency or scheduling-efficiency measurement. Budgets should
continue to distinguish preparation reservations, actual dispatch, and
verification.

The 20 operation tests qualify controlled provider contracts, and the
stress host installed the adapters explicitly. The run did not start at
Ask or an expanded Goal. A raw submission of the roughly 20 KB native
request hit the shared 16 KB HTTP body cap, so the fixture admitted it
through the trusted host and then used Work's HTTP read and control routes.
The short product entry route and large-plan native compilation therefore
still need a joint proof. Live account authorization, full provider
schemas and real-model behavior remain unqualified at this scale.
[Submit limit](../../src/fyralis/product/ask.py#L23) ·
[Host admission](../../tests/product/test_alpen_tool_stress.py#L379) ·
[Original 413](../../artifacts/alpen-tools-stress-20261119/large-direct-post.log).

## Smallest root-level repair order

1. Establish the evidence that must be current for the final decision and
   fence it both at approval and before dispatch. Prove both stale windows
   plus a successful corrected write.
2. Issue one native completion record carrying the actual effect, business
   conclusion and exact check-to-receipt mapping. Render it through both
   ordinary and Goal-backed Work. Prove multi-record verification and
   prominent outcome rendering.
3. Preserve retry and asynchronous readiness information through the
   executor. Prove that an early wait leaves independent steps runnable and
   that the retry observes the provider's bound.
4. Qualify the combined journey from a short expanded-Goal delegation. Use
   meaningful source changes, a decision that is open until evidence
   arrives, and an independent oracle for the final effect.

The audit read the saved work, exercised the original browser page, and
ran the controlled probes in three separate empty migrated test databases.
The three audit databases were retired after exact OID and active-client
checks. The original preview database remains available for the Work link.
The local volume had 96 GiB free after cleanup. Paid model contacts were zero
and prior usage holds matched.
[Usage hold comparison](../../artifacts/alpen-tools-stress-audit-20261119/hold-proof.json).
