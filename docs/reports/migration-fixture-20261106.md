# Preview migration fixture repaired — 2026-11-06

The previously failing preview upgrade fixture now passes. Models stay disabled; no deployment,
existing company data, host, allowance or human-pause change occurred.

**Requirement → paths.** `test_preview_rejects_old_schema_then_accepts_the_actual_forward_upgrade`
must reject a genuinely older schema, accept the native forward upgrade, and retain strict history
validation. Its old setup removed four interior history rows from the current database while leaving
later migrations applied. The migration engine correctly rejected that non-prefix history.

**Smallest repair.** Only this test and its imports change. It constructs the pre-091 schema from
the existing baseline manifest and unchanged SQL in a fresh empty owned database. Every selected
component is asserted to be a prefix of the current manifest. No historical SQL/checksum, migration
engine, preview guard, runtime, schema, configuration, dependency or release artifact changes.
The fabricated downgrade drops/ledger deletion are superseded by a genuine baseline build.
All12 other test functions, including preexisting font assertions, are AST-identical to the captured
incoming file. No test node is renamed or removed.

**Executed proof.** The [original failure](artifacts/migration-fixture-20261106/regression-before.log)
is retained. [Both focused checks pass](artifacts/migration-fixture-20261106/checks-final.xml):

1. Repaired preview fixture:139-migration pre-091 schema has no product request table/input columns;
   preview rejects it; the actual migration wrapper commits the156-migration upgrade; required
   columns are readable; replay leaves exact history/timestamps unchanged; a deliberately introduced
   middle hole is still rejected and rolled back; a fresh connection accepts the final schema.
2. Existing populated143-baseline gate: injected migration failure rolls back DDL/history; explicit
   corrected forward migration and replay preserve saved native requests and original history.

Rerun from the repository with the existing local environment:

```sh
PYTHONPATH=src:. .venv/bin/pytest \
  tests/product/test_company_preview.py::test_preview_rejects_old_schema_then_accepts_the_actual_forward_upgrade \
  tests/tools/test_migration.py::test_selected_baseline_upgrade_rollback_and_replay_preserve_saved_native_requests \
  -q -ra
```

Changed-line Ruff and scoped diff/whitespace checks pass. Existing lint findings in untouched test
functions remain outside this repair. The final formatting-only SQL line wrap is AST-identical to
the tested source; both source hashes are recorded. No unrelated application/frontend/model checks
or full test suite ran.

**Cleanup and limits.** Each owned DB is retired through exact OID, zero-client and post-drop absence
checks; the final catalog has no new remaining test DB in the relevant prefixes. No company DB was
copied or migrated. The original four preview PIDs remain34072/50471/50556/57568; free space is25.74GiB
at closeout. No proof DB or new runtime process is retained. Compact source, failure, JUnit and
[source/cleanup proof](artifacts/migration-fixture-20261106/proof.json) remain.
This closes the migration-fixture gap in the [release report](unified-release-individual-access-20261106.md).
Original release06 and its historical receipts remain untouched; real-data migration, hosted
operation and live-model qualification retain their existing unverified status. Decisions need no
new architectural entry; current/journey/TODO and the reusable fixture lesson are updated.
