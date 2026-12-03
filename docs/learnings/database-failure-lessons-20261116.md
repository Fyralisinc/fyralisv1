# Failure lessons retained before physical cleanup — 2026-11-16

The human explicitly requested keeping actively used data, saving failure lessons, and deleting
obsolete databases and backups aggressively. Physical retirement does not resume a run, settle
unknown usage, or grant another call. Old full checkpoint restoration is deliberately retired;
original separate failure/model/tool/quality/cost/proof files and canonical cores remain.

| Observed failure | Reusable correction or guard | Original evidence retained |
| --- | --- | --- |
| Template copying failed while a read-only exporter still held the source. | Wait for the owned exporter/readers to finish; never force unrelated clients off. Recheck exact OID and clients immediately before copy retirement. | [Helper corrections](/Users/rachinkalakheti/fyralis-company-trial-alpen/goal-object-reference-recovery-20261007-01/helper-corrections.json) |
| An issued Goal version handle was treated as canonical Goal ID; a guessed storage column did not exist. | Use the actual GoalVersion record and issued-handle mapping, including both versions; inspect the real contract before a run. | [Same original corrections](/Users/rachinkalakheti/fyralis-company-trial-alpen/goal-object-reference-recovery-20261007-01/helper-corrections.json) |
| Resolved source-history references duplicated the same reference and failed InlineSearchQuestions validation. | Ordered exact deduplication after native issued-reference resolution; do not broaden identifiers or authority. | [History diagnosis](/Users/rachinkalakheti/fyralis-company-trial-alpen/issued-history-search-recovery-20261007-01/diagnosis.json) |
| Worker finalization rejected an obsolete accepted atomic draft digest. | Finalize only against the current native accepted digest; preserve the failed proposal/feedback and use the permitted correction path. | [Batch474 diagnosis](/Users/rachinkalakheti/fyralis-company-trial-alpen/mechanical-batch474-stop-20261010-01/failure-diagnosis.json) |
| Decoded storage bypassed strict JSON validation, and proof fixtures guessed capability/schema/import APIs. | Restore validation after decoding; use actual run capabilities, foreign-key schema, apply_migrations and native tool_request_id. Reuse completed execution rather than repeat a worker to repair a recorder. | [Storage corrections](/Users/rachinkalakheti/fyralis-company-trial-alpen/alpen-storage-core-qualification-20261010-01/failure-resolution-inventory.json) |
| Exited or failed full-copy runs carried retirement_required but remained physical datasets. | Save compact diagnosis/usage/repair receipts, inventory actual consumers, DROP through PostgreSQL with OID/client/process guards, then prove absence and retained reads. Copied original catalogs are not permanent keeps. | [Executed cleanup gate](/Users/rachinkalakheti/fyralis-company-trial-alpen/database-cleanup-20261116-03/aggressive_cleanup.py) |

Additional retained observations cover reference roles, stale context/review, terminal envelopes,
bounded correction, timeout/reboot/pauses and receipt-path errors. They are **not** failure-rate
statistics or a claim of live semantic reliability. The archive index covers48 owner groups,
4,773 selected original files and3,921 extracted observation records. The selected database
capture has77 failure/repair records; historical budgets/leases/pursuits and prior October13
failure/repair indexes are retained. Some original logs contain several incidents or copied
ancestry, so these counts are not independent failures or run denominators.

[Compact lessons and original-path hash index](/Users/rachinkalakheti/fyralis-company-trial-alpen/database-cleanup-20261116-03/)
contain the exact plan and per-deletion receipts. One legacy20MB body lacked its original checksum
receipt: a fresh checksum is explicitly identified as new custody, not proof of historical
restoration. A preparation rerun initially hit an existing output file; preparation is now
repeatable, deletion logs remain exclusive, and apply still rehashes each body before unlinking.
