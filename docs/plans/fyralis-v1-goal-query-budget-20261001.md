# Goal query batching and visible tool allowance

## Core and lifecycle

V44 stopped on its ninth Goal query despite using only eight Goal tool calls. Change the
native shared path to allow 1–8 queries per call, including dependent later calls, under
its existing 32-call MCP conversation allowance. Encourage independent queries together;
a cursor or Goal history reference must first be returned before a dependent query.
Expose the shared allowance on native assimilation tool results and in its initial prompt.
Retain bounded page sizes, cumulative 64000 Goal-text characters, authority, snapshot,
receipt persistence, rollback, and prepared-context reuse. The old staged provider keeps
its separate eight model-round Goal allowance, explicitly named and enforced there.

Modify Goal preparation, wire parsing, native MCP guidance/feedback, request validation,
journal receipt sequencing and tests. Integration caught a literal eight-receipt journal
cap; the full consumer scan also found the matching request-validator cap. Retire both
while retaining capability, ordinal and snapshot checks. Supersede
and remove the shared eight-total-query guard and misleading remaining_lookups output.
No persistence schema, migration, configuration, model, background work or compatibility
flag changes. Historical receipts and all V35/V44 and earlier artifacts remain immutable.
No temporary dual path or deferred cleanup; staged provider is a separate existing protocol.

## Gates

Prove more than eight queries across calls, reject nine in one call before any read,
restore more than eight receipts, preserve prepared-context reuse and authority checks.
Exercise real MCP: a batched call spends one shared call, other tools share the counter,
remaining allowance is accurate, and the 33rd attempt cannot invoke a host handler.
Run focused unit/database integration and static gates, then one fresh isolated batch126
from V35 with unchanged gpt-6-sol/high, one provider invocation, stop before repair.
Keep broad run/automation paused, no batch127, no semantic answer review. Report tool,
provider-inclusive, host and final preparation timings separately.

## Closeout

Runtime81fde240.934distinct tests and relevant static gates pass. V45 made12Goal queries in2calls,
then stopped on a mismatched pagination scope with24tool calls remaining; no repair or publication.
See ../reports/goal-query-budget-20261001.md for mechanical timings and preserved diagnostic paths.
No broad continuation or second live attempt. Pagination scope behavior is unchanged.
