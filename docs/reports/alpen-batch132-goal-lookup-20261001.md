# Alpen batch 132: overlapping Goal pages exhaust a false budget

V48 completed batches 127–131 with one model call each and exact route publication.
Batch 132 stopped during its first model call at a native `lookup_goals` request;
no second call or repair ran and no batch-132 routes published. The preserved tool
receipt says `goal_lookup_character_budget_exhausted`. The top-level stop had
reported only `lookup_goals_rejected`.

The model first batched four catalog queries with the same owner and different
Objects, each requesting 32 Goals. The canonical Goal store combines the owner
and Object predicates with OR. Those pages held 128 row appearances but only
35 distinct immutable Goal versions. Their raw desired-state text totaled
36,048 characters; the distinct text totaled 10,131. Four returned cursors led
to another four-query request. A read-only replay at the frozen snapshot found
that the third continuation would raise the old cumulative count to 64,071,
above the 64,000 cap; distinct text at that point was only 19,635. The batch
rolled back this second query group before saving any of its receipts.

This is two linked contract errors: the cap charged repeated versions, and the
native schema permitted a combined owner/Object scope that silently broadened
the result. The full owner-or-Object scopes had 244–258 Goals each. Filtering
those same frozen versions by both owner and requested Object would have left
3, 11, 54 and 2 respectively. The latter comparison diagnoses breadth; it does
not alter historical query semantics.

The repair charges each immutable `version_id` once across the session's Goal
lookup receipts. The 64,000-character cap still rejects genuinely new text
above that limit. The native schema and guidance now require either owner or
objects for a fresh catalog query; an Object-focused lookup uses `objects`
alone. Historical canonical calls and receipts that contain both fields remain
parseable and replay under the old OR semantics. Goal rejection results now
include their exact code so the stop receipt does not erase the specific cause.

Lifecycle: modify one Goal-budget calculation, the native Goal wire and tool
description, and focused tests. No persistent schema, migration, configuration,
model setting, frozen input, existing receipt or canonical Goal-store query is
changed. Superseded behavior is the double charge for the same version and the
model-facing combined scope; no temporary dual writer or feature flag exists.
The saved V45 mixed-scope fixture remains as historical compatibility evidence.

Provider-free proof uses an overlapping-page database regression that passes at
the exact unique-text cap and still rejects a new page over it. The Goal
runtime, native Goal wire, and saved V45 MCP/database continuation suites pass.
Read-only V48 snapshot replay confirms the observed counts above. V49 was the
isolated live gate. It cloned V48 with no canonical edits and completed batch
132 in one physical call, zero repair requests and
exact 12/12 route publication. Runner time was 274.695 seconds, including
259.669 seconds in the provider call. Batch 133 then started. This establishes
mechanical recovery of this batch, not answer quality or broad-run stability.
V48 and all preceding bundles and databases remain preserved.
