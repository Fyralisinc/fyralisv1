# Alpen batch 87: Investigation catalog threshold

2026-09-29. V16 completed batches 81–86 with one call each and exact route
publication. Batch 87's first call took 584.185 seconds. The one-call guard
stopped before repair, leaving its 16 routes pending. Canonical admission
rejected one proposed Investigation because it had no reviewed candidate IDs;
the scoped lookup found 18 possible matches. The model had not called the
Investigation lookup tool.

The first-call global catalog reported 21 open items but delivered none: the
20-item cap made it incomplete. The prompt instructed the model to use scoped
lookup in that case. The model instead returned the opening, so admission's
rejection was correct. The catalog now uses the existing 50-item lookup page
size. At this observed backlog, all 21 items are delivered; the established
host step can attach only matching review IDs from candidates already visible
to the model, while canonical novelty/reuse admission still runs. Above 50,
scoped lookup remains required.

The focused catalog, atomic validator, inquiry lookup and provider contract
suites, scoped Ruff and diff checks passed. Commit `0991076a` was merged to
local main. V17 cloned V16's stopped database and revalidated batch 87's saved
first proposal with provider calls forbidden for that batch. It completed in
62.224 seconds with zero new model calls and exact 16/16 route publication,
then advanced to batch 88. V16 and earlier bundles, databases and receipts are
preserved. This is mechanical proof only; no model answers were reviewed. No
schema, migration, configuration, public API, persistence writer or
compatibility path changed. No cleanup was deferred.
