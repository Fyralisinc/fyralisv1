# Alpen reassessment and continuation

## What caused the avoidable work

The timed-out post-reply reassessment received a 144,487-byte request. At the
150-second transport limit it had emitted 13,042 answer characters and still
had no terminal response or usage receipt. An earlier high-reasoning call
received 143,484 bytes and finished in 80 seconds. A later medium-reasoning
reassessment consumed a comparable input and took about 93 seconds end to
end to produce another 13,150-character assessment. [Prior campaign
receipts](../../artifacts/goal-work-system-recovery-20261119/) ·
[Transport deadline](../../src/fyralis/providers/qualified_transport.py#L161).

The provider was being asked for a full advisory Goal page on every execution
cycle. The representative completed reassessment used about 3,400 JSON
characters for answer segments and 7,700 for Goal metadata. The metadata
repeated facts in conditions and included interventions, proposed inquiries,
review scheduling and answers to existing inquiries. The timeout tells us
where the contact stopped. The retained wire and output identify this
avoidable generation and repeated evidence gathering. They cannot isolate
provider queueing and reasoning time.

## What changed

An active pursuit reassessing observed Work now uses a versioned execution
check. The model returns the achievement verdict, short current conditions,
an evidence-backed position and any supported answer to a previously issued
inquiry. It can still state a genuine review date. The host renders those
facts into the existing typed answer with the same source handles. A single
assessment turn uses the already admitted original evidence. Next can
separately select an authorized read if a fact is missing.

This changes the Goal reassessment producer, both CLI wire surfaces, answer
construction, source delivery, and versioned semantic admission. The
ordinary advisory Goal path and historical frozen requests continue to use
their original wire. No database migration or budget policy change is
needed. Canonical closure still requires compatible current originals and
meets the existing measured contradiction and authorization checks.

Earlier controlled journeys gave the runtime typed scripted assessments.
They tested publication and closure without generating the full CLI report.
The new native test uses the emitted response schema and real decoder, then
reopens the same assignment after canonical closure.
[Native closure test](../../tests/product/test_goal_execution_check.py).

## Measured reassessment

| Same assignment | Effort | Request bytes | Answer characters | Elapsed |
| --- | --- | ---: | ---: | ---: |
| Earlier full response, timed out | High | 144,487 | 13,042 received | 150.1 s |
| Earlier full response, completed | Medium | 144,507 | 13,150 | 92.9 s |
| Compact response, initial recovery check | Medium | 119,019 | 5,458 | 36.6 s |
| Compact response, after publication inventory | Medium | 121,991 | 5,137 | 33.6 s |

Each compact check used one contact. The snapshots differed as Work moved
forward, so this comparison establishes the observed improvement on this
assignment. The measured intervals include the provider and host, with a
small timing-boundary difference between the earlier saved receipts and
the newly timed stages.
[Measured request and response sizes](../../artifacts/alpen-execution-check-20261119/reassessment-measurements.json).

The recovery also exposed a useful native handoff. The reviewer approved a
Jira draft, then dispatch found that a prior live observation had changed.
The provider received no write. The ordinary Replan path now carries the
recorded stale-source reason into Next. New stale-source feedback names the
exact tool and resource when known. The real model then selected the scoped
read and recorded the current CloudWatch alarm on the original assignment.
[Replan and hold proof](../../artifacts/alpen-execution-check-20261119/replan/native.xml) ·
[Retained pre-dispatch block](../../artifacts/alpen-execution-check-20261119/live/progress.json) ·
[Original assignment replan](../../artifacts/alpen-execution-check-20261119/replan/live/replan.json).

## Verified real-model result

The same Alpen assignment reopened from its original Work URL. GPT-6.2 Sol
used the recorded late reply and scoped history reads to check Jira and Slack.
The simulator raised the alarm during recovery. The first Jira approval was
retained in history after the live check blocked its stale basis. The native
Replan command preserved the scope and carried the change into planning.
The fresh plan read the alarm, then prepared both publications.

The approval endpoint rejected a reused command ID from the test runner.
The corrected runner submitted the pending decision with a decision-specific
ID and resumed the same Work item. The simulated approver committed both
exact decisions. One Jira comment and one Slack notice were saved, with the
Slack notice citing Jira comment 800. Separate tool operations verified both
records. A final execution check took 40.0 seconds. The canonical Goal
closed as achieved and an authenticated read of the original link showed
the verified result and two earlier runs.

The fresh window used 27 settled physical contacts and 19 tool reservations.
It did not create another unknown charge. The before and after checks match
all scoped prior ledgers, including the original timed-out request. The
preview retains the same isolated database and stays available at the
original URL. The proof covers real-model behavior with simulated tools.

[Original Work](http://127.0.0.1:54669/?view=work&work=goal-pursuit%3A9865cd714cdc916f9bf02112cccb5dbd0cc0c1a9ae0532b368dddb3a7386cee8) ·
[Authenticated readback](../../artifacts/alpen-execution-check-20261119/original-link-readback.json) ·
[Exact approvals](../../artifacts/alpen-execution-check-20261119/finish/live/approvals.json) ·
[Independent verification](../../artifacts/alpen-execution-check-20261119/finish/live/result.json)
