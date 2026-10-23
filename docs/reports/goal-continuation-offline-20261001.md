# Goal continuation: offline verification

## Result

An issued continuation now restores its original query. Models send `{cursor: returned_token}`;
the host keeps the original filters, page size and frozen publication view. Redundant known
filters cannot broaden or substitute the scope. Unknown tokens still reject, and access is checked
again. Native/staged model schemas distinguish catalog, history and continuation operations.
The durable receipt holds the complete bound query, allowing recovery without a new lookup plan.

## Evidence

Artifact folder: `/Users/rachinkalakheti/fyralis-company-trial-alpen/goal-continuation-offline-20261001`.
`gate-resumed.xml`:246passing tests. `continuation-final.xml`:15passing tests,14overlapping;
247distinct cases total. `gate-acceptance.json` records scope and gates. Static checks pass:
mypy, architecture, public contract snapshot, lint and changed-file formatting.

The saved V45 tool arguments (five catalog queries, seven histories, then three queries including
the bad continuation) are preserved in `tests/goals/fixtures/v45_goal_pagination.json`, with a
SHA256 of their source receipt file. The test remaps short references into an isolated fixture
and executes the sequence through real MCP and PostgreSQL. The previously rejected continuation
returns exactly the original scope's three remaining Goals.15lookup receipts survive request
serialization, a terminal-publication interruption and journal replay; the scripted semantic
response is requested only once. No semantic model answer content is reviewed.

Additional gates cover deterministic generated interleavings, repeated tokens, changed redundant
filters/page size, empty/final pages, over eight queries, shared allowance exhaustion, coherent
schemas, cursor-only staged replay, invalid batches, unknown tokens before context preparation,
revoked Evidence access, and a new Goal published between pages without entering the old view.
These tests are included in the existing assimilation gate. They replace the expectation that a
routine redundant-filter mistake should reject with a successful original-scope continuation.

## Limits and preserved state

No paid model calls, Alpen workers, production writes, migrations, new flags or automatic
continuations. Tests use isolated databases. All V45 and prior company databases and receipts
remain preserved. This proves the tested Goal interface and recovery paths; it does not prove
all possible system states, live semantic quality, or a new end-to-end latency figure.
The initial stopped/failed offline logs are retained, including the staged-schema fixture that
still supplied obsolete null fields; the fixture now follows the new advertised query shape.

## Lifecycle and records

Added the continuation binder, model-facing schema variants, saved trace fixture and sequence
gate. Modified parsing, preparation, staged replay matching, native guidance and cursor feedback.
Removed the repeated-filter equality requirement. Preserved canonical IDs, receipt fields,
authorization, watermark and resource limits, historical artifacts and separate staged allowance.
No temporary compatibility switch or deferred cleanup. Current/journey, decisions, learnings and
the plan are updated; TODO needs no change because no work was explicitly deferred.
