# Repeated local database growth — 2026-10-20

The user again requests fixing storage pressure under the existing aggressive lesson-first rule:
retain actual current working data and necessary current sources; retire obsolete copies after
saving compact failure evidence. [October 16](database-failure-lessons-20261016.md) already recorded
that continuation ancestry cleanup alone does not select independent repair/comparison copies.

## Current incident and reusable lessons

PostgreSQL has 47 Fyralis databases and occupies about49GiB. Data-volume free space initially is
4.7GiB and falls to3.95GiB during current-use inventory. Forty-one completed/superseded independent
copies account for37.84GiB. Existing dated keep lists are not permanent retention authority.

Six datasets have actual current consumers: the human-paused canonical Alpen312 on remaining/main,
the running5176 Ask preview, the running5190 consolidated demo, the prepared refined130-goal demo,
the candidate40 Learning trial authorized in the active retrieval chat, and the latest real-data
Learning working source used October18. The old customer-main1008 checkpoint and old briefing
Learning campaign were current at earlier cleanups; they are outside actual current working use now.
A `preexisting` database list copied into a historical preparation record is inventory, not a read
or a preservation requirement. Static OID target-denylists have the same limitation.

The independent October16 before/after, context-reader, Learning-company and model audit copies
were completed without subsequent retirement. Small synthetic/comparison databases also accumulate;
include them in the inventory instead of imposing a database-size threshold. Actual current fixtures
must remain even if small: candidate40's23MB database is currently being used.

Terminal failures, completed attempts carrying an error and abandoned inflight rows need distinct
interpretations. Before deletion, capture24 selected rows across the candidates:8 failed,9 completed,
7 inflight. Error fields include provider failures, unread evidence detail, uncited Goal Next basis,
invalid response shape and unissued answer citations. These counts are duplicated/cumulative dataset
selections, not a failure rate. Original model/tool/semantic-review/recovery receipts remain in place;
retain explicit correction and publication proof, not just rejection or a final database status.

The fresh Ask flow is independently reported successful through real cited-answer/source opening;
that does not rewrite the earlier failed and charged attempts. The active candidate40 Learning run
has separate explicit session authority. Cleanup spends no model/embedding allowance, changes no
runtime or ledger and resumes no paused run.

## Saved evidence and executable gates

`/Users/rachinkalakheti/fyralis-company-trial-alpen/database-cleanup-20261020-01/` contains the exact
catalog/OIDs/sizes,41-candidate plan, six current-use reasons, process snapshot, keeper read-only roots,
2,132 compact run/failure/semantic/progress record hashes/references, selected attempt/repair fields
and per-deletion receipts. Older indices/lessons remain linked and original files remain in place.

`apply_cleanup.py` requires saved lessons/evidence, exact local cluster, original keeper OIDs,
final target OID, no active target client/process and unchanged candidate-referencing evidence before
each `DROP DATABASE`; it checks catalog absence and fsyncs receipts. No FORCE or data-file deletion.
Current datasets and unplanned new databases are excluded. Final reads verify keeper identities and
Evidence/State identifier roots; concurrent writes to the active candidate are recorded separately.
No new full backup is created. Storage/read availability proof is separate from application, live
model, semantic completeness, performance or production qualification.
