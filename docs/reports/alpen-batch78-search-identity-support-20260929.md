# Alpen batch 78: issued Search handle in identity support

2026-09-29. V14 completed batches 72–77 in one physical call each with exact
route publication. Its batch-78 first call took 333.432 seconds and stopped
before a second call; all 20 routes stayed pending in the preserved V14
database. The identity rejection reported a support value not issued as a
canonical Evidence ID and supplied no editable row target, so the runner
selected a full proposal repair.

The rejected reference appeared at one identity support field in the saved
proposal. It was an Evidence handle returned by Search, and that Search result
also supplied its canonical Evidence ID. The handle matched an ID in the
session's recorded Search replay under the frozen snapshot. Shared identity
admission nevertheless compared the raw handle against canonical IDs. This
was a contract conversion failure, not a missing Search result.

At shared identity application, the host now maps only handles derived from
Evidence IDs actually issued in the batch, initial source context or recorded
Search. It applies the same conversion to identity corrections. All unknown
handles remain subject to the existing rejection, and source authorization,
quote checks and full joint admission still run. A provider-free regression
covers wire, canonical and correction envelopes plus an unissued handle. The
current atomic validator suite, scoped Ruff and diff checks passed. Ten older
tests in the legacy identity module still fail on an obsolete runner
constructor; those failures predate this change and were not counted as a
passing gate.

Commit `f9aa547d` was merged to local main. V15 cloned V14's stopped
database and revalidated the saved first proposal, with provider calls
forbidden on batch 78. The batch completed in 54.808 seconds with **zero**
new model calls and exact **20/20** route publication, then advanced to batch
79 under the one-call stop rule. V04–V14 bundles, databases and receipts remain
preserved. No model answer content was reviewed, so this is mechanical proof,
not semantic answer-quality proof.

The raw-handle rejection was retired only for exactly issued handles. No
schema, migration, configuration, public API, persistence writer, feature flag
or temporary compatibility path changed. No cleanup was deferred.
