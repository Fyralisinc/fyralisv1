# Extension Tester1 — independent V2 DB/HANA review

1. **Work package:** DB-01..03, V2 four-resource mapping/metadata and optional DB
   factory boundaries on frozen candidate `15598fd142c93038326fd599d4a2bee3cbec862d`.
   OFFLINE component results only. Acceptance belongs to QA Lead/root. Actual HANA
   CLIENT_IMPORT is held for license review; both ENGINEs, SDK and REAL are NOT RUN.

2. **Files inspected:** AGENTS.md, git workflow, current journey/decisions/TODO/
   learnings, December6 DB/DI plan and remaining-engineering.md; database.py,
   database_v2.py, database_metadata_v2.py, database_hana.py, database_odbc.py,
   real_types.py, mapping.py, extraction_v2.py and real_schema_v2.json. Source contract
   inspection established the selected boundary; no implementation fixture/test import
   or runtime manifest/mapper-generated expected data appears in independent tests.
   Existing four-file gate was executed as requested, not adopted as an independent oracle.

3. **Files changed:** only tests/connectors/test_sap_b1_extension_qa_database.py and
   this report. New explicit literal metadata, row values, separate semantic objects,
   independent query renderer, spawned fake vendor and instrumented factory boundaries.
   The larger single test file keeps all requested schema/query/value/fault witnesses
   in the only assigned test owner. No production/support/schema/migration/manifest/
   dependency/facade/shared report changed. Prior QA branches and failed receipts retained.

4. **Decisions:** no automatic schema/expected-data generation from the manifest.
   Independently authored 9-tuple metadata permits nonkey storage nullability while
   requiring selected types, unique exact keys and non-null key columns. Separate
   expected record dictionaries preserve Decimal19.6, nulls, Unicode, native enums,
   dates and integer DocEntry. Literal binary-order lists distinguish UTF16LE/BE,
   case and trailing spaces. Actual read_database_page_v2 spawn/IPC/worker executes;
   external drivers remain fabricated. Both factories use inert files and mocked
   discovery/import/connect only. Local readiness never resolves credentials or imports
   SAP client code. Top-level phase counters do not establish physical wire-call counts.

5. **Tests added / requirement → paths → proof:** 36 parameterized cases in one new file:

   - DB-01/MAP-01 components → V2 reader/mapping/codec → all four resources on both
     dialects, ninth-header sentinel with eight captures, exact expected values and
     continuation bytes/int parameters; final ninth record captured once. Successful
     16-line documents and 128-line page, precise maximum Decimal19.6 and null fields.
   - DB-02 components → fixed SQL/RealDatabaseSessionV2 → hostile string cursor bound
     as binary value; explicit query text/fields/table/order/limits; arbitrary SQL,
     DML suffix and wrong resource table refused before cursor creation.
   - DB-03 components → selected metadata and worker → wrong key type/length/null/
     uniqueness/generated flags refuse; corrected metadata and nonkey nullable storage
     succeed. Separate wide-table fake catalog witnesses ensure SQL/HANA selected
     column predicates exclude an unrelated U_Unselected column.
   - DB-03/MAP-01 components → child materialization/codec → orphan, duplicate,
     out-of-order, 17-line document, 129-line page, >64KiB bytes and malformed ninth
     header reject; explicit corrected successful capture. Invalid sentinel prevents
     child access. Decimal overflow, scale7, float and string coercion reject then correct.
   - CORE-02 component → worker phase authorization → fresh authority rejects the
     child permit after header read, no child source operation, teardown only; restoration
     succeeds. Native lease/generation enforcement remains another owner's proof.
   - DB-03/CORE-03 components → shared supervisor → hung child read refuses without a
     page; hung cleanup, cleanup EOF and broken cleanup-permit send retain acknowledged
     exact bytes with cleanup-required flag. Credential-free decoder replays retained
     bytes; explicit corrected read succeeds. Each tested call stays under16seconds.
   - OPS-01/DB-02 components → ODBC/HANA factories → local readiness, native/wrapper/
     trust/key pins before mocked import, origin/version refusal before mocked connect,
     corrected V2 session selection, verified TLS/hostname options, no reconnect and
     preserved trailing blanks; HANA cancel failure and corrected success.

6. **Exact tests executed:** from the owned qa-db worktree with `PYTHONPATH=src:.` and
   `/home/prajwal-adhikari/Desktop/saurya fyralis/fyralisv1/.venv/bin/python` (Python3.12).
   Persistent receipt root `R` below is shorthand for
   `/home/prajwal-adhikari/Desktop/saurya fyralis/.sap-b1-ext-runtime-20261206/qa-db-15598fd1`.

   ```text
   python -m pytest tests/connectors/test_sap_b1_database.py tests/connectors/test_sap_b1_database_v2.py tests/connectors/test_sap_b1_database_v2_admission.py tests/connectors/test_sap_b1_database_cleanup_transport.py --junitxml=R/gate.xml --basetemp=R/gate-fixtures
   python -m pytest tests/connectors/test_sap_b1_extension_qa_database.py --junitxml=R/independent.xml --basetemp=R/independent-fixtures
   python -m pytest tests/connectors/test_sap_b1_extension_qa_database.py --junitxml=R/corrected.xml --basetemp=R/corrected-fixtures
   python -m pytest tests/connectors/test_sap_b1_extension_qa_database.py::test_db03_wide_table_catalog_selects_only_approved_metadata --junitxml=R/wide.xml
   ```

   Actual commands use the absolute interpreter and expanded absolute R paths. Stdout/
   stderr and actual pytest exit status retained as gate/independent/corrected/wide.log
   and .exit; XML contains every exact parameterized node and result. Scoped Ruff
   format/check and git diff --check pass. No repeated unchanged baseline gate.

7. **Results:** exact current four-file gate **55 passed** (248.12s console, exit0),
   distinct from historical full53 and affected6. Initial independent run20PASS/14FAIL
   (exit1); corrected independent run34PASS/0FAIL/0SKIP (123.74s console, exit0).
   Added wide-table cases2PASS/0FAIL/0SKIP (exit0). There was no single final36-case
   execution; all34 previous setup/class/test AST bodies remain identical after adding
   the two cases. These counts are not aggregate coverage or engine qualification.
   No confirmed runtime defect in this reviewed scope.

8. **Failures and correction:** QA wrongly used invoice-only CANCELED=C for Orders,
   whose contract accepts N/Y. All14 initial failures were invalid_real_projection
   from that fixture; it also prevented intended later-phase probes. Preserved the
   full initial source/log/XML/traces and exact before/after freeze, then changed only
   the independently authored Orders vendor row and semantic expectation to Y.
   Invoices retains C. Corrected run actually reaches child/authority/cleanup faults.
   Initial Ruff found an unused import, then missing hashlib after adding factory
   tests; routine QA import repair completed before execution. No source fix or hidden skip.

9. **Blockers / gaps / cleanup:** no actual DB driver/client import/install, engine,
   PG/Docker, SAP company/credential, provider/model, CI, benchmark, write, scheduler,
   push or PR. Mock TLS/grants/catalog filtering cannot prove actual enforcement.
   Native custody/cursor/allowance, grounding/app reads, complete four-resource method
   cutover and durable recovery are not executed here. Component corrected source reads
   are not native receipt-first recovery. Source-thread/process teardown is supervised
   by the real worker; only inert files/traces were created, retained persistently as
   proof, with no engine/cluster/container resources to retire. Shared learning records
   remain master's responsibility; this bounded QA change introduces no new runtime
   architecture or human-agreed deferral.

10. **Evidence pins:** latest actual session turn_context2026-12-06T09:58:23.211Z
    confirms gpt-6.1-sol/medium for tester session01a249da-85f8-7c50-bd3d-e08f404b8a2a.
    All8255 preexisting tracked files hashed before/after every proof: no changed path.
    Baseline after-manifest additionally includes newly authored, unexecuted independent
    QA source; it was created while baseline ran and never imported by that gate.
    Initial independent, corrected and wide proofs each have exact8256-file equality,
    including their QA source. No file changed during those proof runs. R contains
    *-before.json/*-after.json, immutable independent-source.py/corrected-source.py/
    final-source.py, all logs/XML/exits and per-case fixture trace trees. Main code,
    old QA/support, query manifest and all existing test hashes remain source15598fd1.

    ```text
    database.py 4f4a6e4cb277beb0685c889a695d9c14d907ff1be65038f11cd0852ad5639a3a
    database_v2.py 9d11f775af968eea3cb2a3162017b30f03a832879f50a259225cf2ba549a4422
    database_metadata_v2.py 41b8e5442f02afe8a830f8050a52cfea87bcf6c37bb685e29d7f9ec9535e3b01
    database_hana.py 36e134fb3dc742cc26a2a17e9d5600b5604b0be099a5a4ddfd1626588acf9417
    database_odbc.py 6a0e9425717830e9d8f43e151d559146f2e03cbbee6e68766e57e1b38b7d86f9
    mapping.py 8ff6781bdf036242a0402349f18efb31d3d0dc2627a6b87fd24d3c90a639d48a
    extraction_v2.py efe77eae4d4ddee39c6a7f80a2ef22f40fc5ff0b2dc9e43167a389647294c70a
    real_schema_v2.json 01ed44ddeb78cbb2925a02f4ec1f592a4d517e2ad8578d10bc3c4f1460b980d4
    final QA 045454466583747022fa1498f545e0224b7447d16b7d7220d60fcb88501848a7
    ```

Git closeout: branch test/sap-b1-extension-qa-database-20261206, base15598fd1;
only the two owned files committed, clean at close, no push/PR. No owner settings/
secrets action requested. Remaining ENGINE/CLIENT_IMPORT/SDK/REAL and native gaps
above remain unresolved; QA Lead/root retain acceptance authority.
