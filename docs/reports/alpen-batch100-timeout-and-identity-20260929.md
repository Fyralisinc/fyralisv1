# Alpen batch 100: timeout, issued identity handle, and saved replay

2026-09-29. V18 completed batches 89–99 in one physical model call each, with
zero repairs and exact route publication. Its first batch-100 call reached the
600-second absolute CLI deadline. The last recorded Goal lookup completed at
second 593. No final proposal or usage report was saved, and all 12 routes
remained unpublished in the preserved V18 database. This trace shows the
deadline cut off observable work; it does not isolate the model's remaining
inference, queueing or transport time.

V19 cloned the stopped V18 checkpoint and changed only the qualification
worker's bounded per-call deadline from 600 to 1,200 seconds. The same model,
high reasoning effort, prompt, schema, runtime and one-call stop rule remained
in force. V19's first call completed in 348.151 provider seconds with 800,743
reported input tokens and 10,510 output tokens. Since that is below 600
seconds, this retry did not test the increased ceiling. The identity wire
converter then rejected one `match` target that used a globally issued Object
handle for a candidate already issued on the same source. Its generic feedback
selected no row. V19 stopped before a second call; its 12 routes stayed pending.

The shared identity wire boundary now translates a global Object handle only
when the handle is present in the current model-visible catalog and resolves
to a candidate already offered for the same source. Hidden, invented and
other-source handles still reject. A true invalid target now returns the exact
proposal path for the existing local repair mechanism. Focused atomic
validator and provider suites passed (49 tests), along with Ruff and diff
checks. Commit `9d7b1217` was merged to local main.

V20 cloned V19's stopped database and revalidated its saved first proposal.
Provider calls were explicitly forbidden for batch 100. It completed with
**zero new model calls** in 90.400 seconds and published **exactly 12/12
routes**, then advanced to batch 101. This proves mechanical admission and
publication of the saved proposal under the corrected reference boundary.
No model answers were inspected or scored. V04–V19 bundles, databases and
receipts remain preserved. No schema, migration, public API, persistent
reader/writer, product configuration, feature flag or compatibility path
changed. The 600-second limit is superseded only for this isolated
qualification continuation; no cleanup is deferred.
