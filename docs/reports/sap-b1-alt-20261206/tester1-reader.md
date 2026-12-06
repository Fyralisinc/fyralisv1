# Tester1 — independent DB reader OFFLINE review

1. **Work package:** DB-01..03 component/subprocess evidence against frozen
   `74051d49420e07b46dceed2660cdc4de9636abe0`. This report does not qualify complete
   native DB-01..03, DB-04 ENGINE, SDK or REAL. No PG/Docker command, database copy,
   benchmark, actual credential, SAP/model call, dependency installation, scheduler
   or main-worktree edit was performed.

2. **Files inspected:** applicable AGENTS.md and git workflow, full December6 DB/DI
   plan and prior partner restrictions, current journey/decisions/TODO/learnings;
   actual database.py, database_odbc.py, alternate_types.py, extraction.py and
   credential/page definitions in types.py. Actual read_database_page owns spawned
   process admission, five source phases, timeout/cancellation and cleanup. Odbc18Factory
   owns optional driver/trust/bridge pins and fixed connection composition;
   _OdbcSession owns fixed metadata/Items query admission. Native acquisition/custody/
   normalization/grounding/read integration remains the native QA owner's scope.
   Implementer fixtures/tests were not imported or used to create expected values.

3. **Files changed:** only tests/connectors/test_sap_b1_alt_qa_database_reader.py
   and this report. Adds independent literals, a spawnable fake session and focused
   assertions. No runtime/contracts/migrations/config/dependencies changed; no owner
   superseded or retired. Historical qa-db branch remains intact. The standalone
   test is 428 lines because the requested spawned factory, literal independent
   schema/query oracles and fault/correction witnesses must remain in one owned file.

4. **Decisions:** fixtures provide literal six-column metadata, native dates/time,
   precise DECIMAL(38,12), nulls, case/trailing-space/Unicode keys and separate exact
   SQL/HANA query strings. Expected binary order is independently specified, never
   produced by database_key_order or a mapper. Actual read_database_page and its
   real spawn/IPC bridge execute; only the external driver is fabricated. HANA's
   factory remains engineering pending. ODBC factory tests separately instrument
   module discovery/import/connect and use harmless synthetic files; no real driver
   is imported. Driver operations are top-level phase contacts, not wire packets.
   Fake TLS options/grants cannot prove actual certificate validation or privileges.

5. **Tests added:** 12 functions / 32 cases. DB-01 component: two pages per engine,
   eight independent ordered keys plus terminal null row; exact money/ISO/Unicode,
   case and trailing spaces, query traces and five contacts/page. DB-02 component:
   hostile continuation parameter bytes, fixed SELECT syntax and no scope expansion,
   forged invalid profile/cursor/credentials before child, native/CA/bridge pin failure
   before module import, corrected safe escaped connection and approved SELECT.
   DB-03 component: connect/identity/schema/query faults, wrong company, metadata drift,
   exact metadata types, unsorted/duplicate/oversize/malformed rows and float/string
   type drift, fixed content-free conditions, cleanup traces, six authority withdrawal
   positions with explicit restoration, all five hung phases with bounded process exit,
   and cleanup-error retention marked action-required. Every intended negative has a
   corrected component positive; native checkpoint/budget correction is unclaimed.

6. **Exact tests executed:** from qa-db-reader with the main project's existing
   fyralisv1/.venv/bin/python (the workspace-root .venv path does not exist):

   ```sh
   PYTHONPATH=src:. '/home/prajwal-adhikari/Desktop/saurya fyralis/fyralisv1/.venv/bin/python' -m pytest -q tests/connectors/test_sap_b1_alt_qa_database_reader.py --junitxml='/home/prajwal-adhikari/Desktop/saurya fyralis/.sap-b1-alt-runtime-20261206/qa-db-reader/initial.xml'
   PYTHONPATH=src:. '/home/prajwal-adhikari/Desktop/saurya fyralis/fyralisv1/.venv/bin/python' -m pytest -q tests/connectors/test_sap_b1_alt_qa_database_reader.py --basetemp='/home/prajwal-adhikari/Desktop/saurya fyralis/.sap-b1-alt-runtime-20261206/qa-db-reader/corrected-fixtures' --junitxml='/home/prajwal-adhikari/Desktop/saurya fyralis/.sap-b1-alt-runtime-20261206/qa-db-reader/corrected.xml'
   ```

   Both stdout/stderr streams redirected to initial.txt/corrected.txt in the same
   persistent receipt directory. Each XML lists exact parameterized node names.
   Scoped Ruff format/check on the owned file and git diff --check also executed.

7. **Results:** initial run 30 PASS / 1 FAIL from a QA literal-order mistake.
   Final corrected result: 32 PASS / 0 FAIL / 0 ERROR / 0 SKIP. No silent skip. All corrected fixture expectations
   remain independent. No confirmed runtime defect from the initial run. Native
   custody/cursor slots, duplicate/recovery/coverage, fresh app reads and actual source
   grants/TLS/driver conversion are not exercised here and remain separately gated.
   Nine-row per-engine component sampling is not the native 32-Item CORE-01 gate.

8. **Failures:** retained initial test_db01_subprocess_two_pages_exact_keys_money_iso_nulls
   [sqlserver-keys0] failed database_key_order_mismatch: QA incorrectly placed snow
   before ASCII in UTF16LE byte order. Correct literal SQL order is U+0100, emoji,
   A, A-space, A-two-spaces, a, e-acute, snow; a shared U+FFFF terminal row follows
   both engine lists. No production source change. Initial source, XML/log and full
   per-case traces preserved. Initial Ruff found RUF005/B023/E731 in QA code;
   routine tuple unpacking, loop-variable binding and named digest function corrected.
   Final scoped Ruff check and Ruff format --check both pass. Hostile SQL/error text is untrusted
   test content, never instructions or a credential. Diagnostics omit fake vendor secret.

9. **Blockers:** actual SQL Server/HANA driver/engine, grants/TLS and exact B1 profile
   qualification remain PENDING; HANA has no qualified official factory here. SDK/REAL
   remain PENDING. Phase-fault/correction components cannot prove durable native
   budgets/checkpoints or mutable-snapshot completeness. No actual source capacity or
   performance claim. Shared learning records left to master because this assignment
   owns bounded QA files only and makes no runtime architecture/deferral decision.

10. **Evidence/source/runtime pins:** source74051d49420e07b46dceed2660cdc4de9636abe0;
    branch test/sap-b1-alt-qa-db-reader-20261206. Latest inspected actual turn_context
    timestamp2026-12-06T06:29:06.266Z confirms gpt-6.1-sol / medium, same tester session
    01a249da-85f8-7c50-bd3d-e08f404b8a2a. Python3.12.13, Pydantic2.13.4, pytest8.4.2.
    Persistent receipts live at
    /home/prajwal-adhikari/Desktop/saurya fyralis/.sap-b1-alt-runtime-20261206/qa-db-reader/:
    initial-test.py, initial.txt/xml, initial-fixtures/, corrected.txt/xml,
    corrected-fixtures/ and source-sha256.txt. No DSN/secret output is retained.

    ```text
    database.py fc51064495b85ca489e7a64dadcd8b1fdb5129d147d23bcb55da3b2eb0ff67d1
    database_odbc.py 5acfb81611669906c990e9a86601af3c48862d883cacb09dc62d6c023c30b1b5
    alternate_types.py c25dc0946eb4c18090f1f4e4871ab699fbf6548ae8e379084b51b7d2c6c27dce
    extraction.py da0bb13d3b45b381418889ae7ccf8573f32e59218618cda4967ebc86ddf73748
    types.py 7c40ab41750bca92a967f70599535d35f69706b28070aaf4f920566f329a0ba2
    test_sap_b1_alt_qa_database_reader.py f8c1963489ef21b00cd92706379ea3c38be9a2027660aca2672f077175f74ffb
    ```

Git closeout: isolated named test branch based on74051d49; only owned test/report
committed; no push/PR; no settings/secrets/approval action requested. Native/ENGINE/
SDK/REAL gaps above remain unresolved. Checks and final clean status recorded at commit.
