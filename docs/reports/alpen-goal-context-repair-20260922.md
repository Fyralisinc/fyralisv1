# Alpen Goal context repair — 2026-09-22

## Observed failure and boundary

The paused Alpen v108 database has 36 complete batches and 317 published trigger routes. A batch-26 Search read an August 25 Slack no-go before that record's own planned route (ordinal 1999), then saved a Goal revision whose forward-looking wording did not qualify that setback. Native Search was real, but the prior status view did not count it; 38 calls live in the shared identity journal. Eight current State entries cite not-yet-processed Evidence, three outside the frozen 50% prefix. One current Goal also cites unprocessed Evidence. These are context-supported outputs, not proof that the cited records have completed their own assimilation routes.

## Change

The Goal prompt now asks the model to compare a changed pursuit with newer visible State Evidence on the same grounded Object. During staging, a Goal add/revision that omits such newer Evidence from its basis returns a repair error; it can be resubmitted with that Evidence or without the update. The host only checks issued handles, Object match and source chronology. It does not interpret whether the revised wording is semantically correct, and does not auto-close a Goal on a setback.

Company-source status now separates the frozen trigger prefix from retrieved but unprocessed context, and counts native shared-identity Searches. Goal product responses show the latest supporting source date separately from the Goal version update date; the inspector explains that an open Goal is not a confirmation of current pursuit.

The live prompt contract is versioned from v102/v108 to v109/v110. Historical v102/v108 contracts remain readable for preserved receipts. The paused v108 run is not resumed by this change; a future continuation on the changed contract needs a newly frozen compatible preflight and a bounded live semantic canary.

## Lifecycle and proof

Added: a staging check, source-status diagnostics and a derived Goal source date. Modified: prompt, product projection, UI, CLI status and focused tests. Superseded: the prior active prompt versions and status interpretation that conflated a published trigger route with retrieved context. Retired from active writing: old prompt versions. Deleted: no schema, Evidence, Goal version, receipt or migration. Preserved: all historical rows, failed-run bundles, receipts and the paused database. No new table, migration, background worker, compatibility dual-write or automatic reassessment was added.

Focused provider, prompt, product, source-flow and preflight checks pass (69 tests); web tests (35), typecheck, Ruff and formatting pass. A read-only status query of the actual Alpen database returned 13,158 target Evidence, 317 published and 12,841 pending routes, eight current State entries with unprocessed support (three outside the prefix), one Goal with unprocessed support, and 38 native shared-identity Searches. No live model call, source-route mutation, or bulk resume occurred. Live semantic quality and broad-corpus completion remain unproved.
