# Native Goal batching qualification

Runtime commit: `81fde2403a4ec6aeca7ed73dd4d11d3c9283b371`.

## Change and cheap proof

Eight now bounds queries in one Goal call. Later calls are allowed under the existing shared
32-call native MCP allowance. The initial prompt and tool description encourage batching
independent queries and waiting for returned references before dependent reads. Native tool
results carry calls used/remaining. Size/page/access limits and preparation reuse remain.
Removed the total-eight guard in preparation, request deserialization and journal persistence,
and removed `remaining_lookups`. The existing staged provider retains its separately named
eight model-round allowance. No migration, configuration, data or model changes.

933 provider/Goal/application tests plus one additional staged/capability boundary test passed
(934 distinct tests). Focused regression includes ten queries through real MCP/database
publication and injected recovery, ninth-query acceptance, nine-in-one-call rejection before
reads, shared allowance across tools, one call per batch and denial before the 33rd host call.
Mypy, architecture, contract snapshot, full source/test lint and changed-file formatting pass.
Full-tree formatting found five unchanged files with preexisting formatting differences; no
unrelated edits were made. The contract snapshot is unchanged; an initial invocation without
checkout PYTHONPATH was rerun correctly. Initial failed tests remain saved: persistence's
literal eight cap was found and removed, and one new test corrected its JSON validation call.

## Isolated live scope

V45: `/Users/rachinkalakheti/fyralis-company-trial-alpen/goal-query-budget-qualification-20261001-45`.
Database: `fyralis_alpen_goal_query_budget_20261001_45`.
Unchanged V35 source checkpoint cloned; all 17 frozen batch126 routes verified pending.
Same `gpt-6-sol/high`, one physical invocation maximum, stop before repair, no batch127.
All earlier bundles/databases/receipts preserved. Broad run and heartbeat remain paused.
No semantic answer review. V42 is the same-batch prior successful timing reference;
V44 stopped early and is unsuitable for whole-batch speedup comparison.

## Records and cleanup

Current, journey, decisions and learnings record the behavior and persistence-boundary lesson.
TODO unchanged: no postponed work was agreed. No temporary compatibility path or dual runtime
introduced. Historical receipts and the separate staged protocol remain intentionally preserved.

## Live result and cause

V45 completed 12 Goal queries in **two** tool calls (five scoped queries, then seven histories).
Results reported shared calls remaining correctly: 29 and 25. This proves the native path accepts
more than eight queries and the live model used batching. A third Goal call requested three queries
but its first reused cursor R477 from objects=[R36], limit32 with owner=R53, limit32. The exact-scope
check rejected it as goal_lookup_cursor_not_issued_for_scope. There were 24 shared calls remaining;
this was not budget exhaustion. No receipts from the rejected Goal batch were accepted.

One model invocation, zero repairs, one rejection, zero of17 routes published. All125 prior completed
batches/publications intact. Worker stopped as configured; no batch127 or second worker. Source
counts and17pending routes verified unchanged, and frozen runtime hashes verified unchanged.

| Measurement | Seconds |
|---|---:|
| Runner total | 183.145 |
| Provider, including tools | 156.453 |
| Observed server tool windows, union | 79.971 |
| Provider outside observed tools | 76.481 |
| Host outside provider | 26.692 |

Eight tool attempts:2document,2Search,1Evidence,3Goal (one rejected). The two successful Goal calls
used fallback preparation (7.120s and9.330s inclusive) because this model trajectory had not called
resolve_and_read. Final publication/preparation reuse was not reached. No token usage/cost returned
for the aborted call. Provider remainder includes inference/transport/scheduling, not pure reasoning.
The failed attempt cannot establish a complete-batch latency improvement over successful V42.

Remaining observed issue: pagination permits a caller to pair a valid cursor with different filters.
The current check correctly prevents reading the wrong scope, but the request shape remains
error-prone and its rejection does not return the original expected scope. No pagination behavior
was changed in this bounded qualification. All diagnostics and failed attempts remain preserved.
