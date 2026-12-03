# Recovery runtime pin and native backup blocker — December 3

## Requirement and affected boundaries

An exact local recovery receipt must represent the database runtime actually used, reject a
mismatched restore target before loading it, preserve historical receipts and eventually prove
successful native backup/restore. This is a prerequisite, not a substitute for consistent
PostgreSQL/Kafka/object/credential recovery or the provisional zero-loss/one-hour targets.

The active original-ID/mount-bound GitHub PostgreSQL host and database report PostgreSQL 16.15
and pgvector 0.8.7. The existing disposable rehearsal accepts only 0.8.6. Its current producer is
`run_snapshot_backup` / `capture_database_snapshot`; its consumers are `run_restore`,
`RecoveryReceipt`, the receipt builder/parser and the two upgrade-recovery test modules.
Repository search finds no deployed composition invoking these functions. The separate historical
GitHub backup/transport-restore scripts are not promoted or executed. No source read/activation,
staging/publication or worker recovery path is changed by this patch.

## Minimal change and lifecycle

Add the observed exact 0.8.7 image digest to the rehearsal's two-entry version/image map. Preserve
the original 0.8.6 image, receipt wire shape and default restore expectation. Require the receipt's
source version to match its image; existing exact source/target comparison remains. A caller using
0.8.7 must explicitly supply the captured version to the fresh-target check. Unknown versions,
cross-version receipts, unpinned images, archive tampering and nonempty targets remain rejected.
This is an explicit supported pin, not automatic admission of future versions.

Modify only recovery tooling and its scoped tests. Replace the two stale 276-migration count
assertions with exact component/path/checksum inventories from the current bundle (279 entries).
Retain wheel-byte capture/swap and tamper assertions. Replace forced synthetic database cleanup
with immediate exact OID/client checks, ordinary DROP and final absence checks. No runtime,
configuration, schema/migration, permission policy, credential, data or provider change; no new
background process or compatibility architecture. Historical 0.8.6 support is deliberately retained
for its receipts/callers, not silently retired. No source database is copied.

## Executed proof and preserved failure

- Initial contract run: 12 pass, two stale migration-count failures. Preserve these as the reason
  for exact inventory assertions, not a runtime/artifact-loader defect.
- Final `pytest -q tests/deployment/test_upgrade_recovery_contract.py`: 16 pass, zero skips.
  Both pinned versions round-trip canonical receipts; wrong image/source/target versions and
  unsupported versions reject. Existing exact dump/tool/TOC, private exclusive file and artifact
  controls pass. This is component proof.
- Actual PostgreSQL 16.15/pgvector 0.8.7 synthetic test:
  `tests/deployment/test_upgrade_recovery_postgres.py::test_snapshot_backup_fresh_restore_and_exact_state_receipt`
  **fails** at native `pg_dump`, before target correction/restore. SELECT grants and access-policy
  inspection pass, but RLS rejects COPY of `connector_runtime.current_gmail_mailbox_state`.
  Backup uses a non-owner, NOINHERIT, NOBYPASSRLS role; it is not a credential/provider failure.
  The active database catalog has 222 RLS-enabled tables and zero FORCE-RLS tables. Do not
  describe this as FORCE RLS, disable RLS or grant BYPASSRLS to manufacture a passing proof.
- Both empty owned databases and their generated roles retire; the runner's final database/role
  catalogs exactly match before. Fixture checks exact OIDs and active clients without force.
  No original database/copy is retired. The partial mode-0600 dump and failure log remain private.
  Free space after the failed rehearsal: 8,214,405,120 bytes.
- Scoped Ruff lint/format and whitespace checks pass. No unrelated application suite or historical
  unpublished-artifact test is run; the latter requires its unavailable exact release bundle.

Private custody root:
`/home/sarthak/fyralis-live-qualification/production-foundation-20261201/recovery-core-20261203`.
It retains `native-result.json`, `native-output.log`, `active-rls-inventory.json` and the partial
synthetic archive. The runner's first attempt failed before any database work because its imported
read-only helper lacked `__file__`; that invocation was corrected before the actual native test.
No model/provider calls, runtime changes, original-source backup, offset edits or grant changes.

## Operational observation and remaining gates

At 11:55:52 UTC the current default target has 35,494/85,181 cached canonical inputs, 49,687
missing and zero published vectors. Global cache 82,258 is not target coverage. At 11:55:42 the
single managed candidate is Ready, zero restarts/OOM observed, exact 2 CPU/2 GiB, unchanged source
flags and all 56 explicit Think/release flags false. No owned fixture databases remain. Complete
publication/input-vector/current-read/cold restart and sustained operation remain unqualified.

Fresh at 11:55:44 is 9/9 Ready. Native Jira version 13 matches both mounted credentials without
role restarts; only its attributed credential field changes. Other Secret data, ConfigMaps,
source flags and prepromotion row hashes remain exact. Two Jira controls complete after refresh;
Slack has 19 complete controls and the same 10 quarantines. This observation does not rerun the
full broker/object lineage proof or establish sustained freshness.

The version admission component is repaired; **native recovery is still failing**. Next work must
inventory backup issuance, all RLS table/policy producers, all principal bindings and digest/restore
consumers before designing narrowly authorized full-state backup access. Preserve runtime tenant
fences and prove multiple-tenant full backup plus ordinary-role denial, explicit target correction,
exact restore and cleanup. Do not infer permission to resume restored grants or source polling.
Historical Kafka reconciliation, representative workload/history/retention, measured RPO/RTO,
exact release and external qualification remain open. Think/release stay disabled.
