# Tester1 — independent A0 DB component review

1. **Work package:** ALT-01..03 DB-related implemented components only. OFFLINE component
   PASS; full A0 NOT QUALIFIED. ENGINE SQL Server/HANA, SDK and REAL remain PENDING.
   No PG/native commands, databases/copies, containers, credentials, SAP, model calls,
   writes, schedules or external access were used. QA remains independent of implementation.

2. **Files inspected:** repository AGENTS.md; docs/engineering/git-workflow.md;
   current journey and SAP-related decisions/TODO/learnings; full
   docs/plans/sap-b1-database-di-api-ingestion-20261206.md and relevant partner plan
   constraints; supplied human directive; actual 3675bc5d..02f6e636 diff for
   src/fyralis/connectors/sap_b1/alternate_types.py, extraction.py,
   src/fyralis/app/sap_b1_alternate_onboarding.py and public connectors facade;
   foundation/contract.py and relevant types.py canonical JSON/failure/cursor definitions.
   Implementation fixture/test bodies were not used as independent oracles.

3. **Files changed:** only tests/connectors/test_sap_b1_alt_qa_database_contracts.py
   and this report. Runtime/shared docs/migrations/dependencies unchanged.

4. **Decisions:** literal fabricated profile, keys, Unicode, dates, money, nulls and
   expectations authored independently. No implementer fixture import. Hostile key is
   preserved content; SQL parameterization remains a reader/ENGINE obligation. Valid
   HANA declaration proves declaration validation only. Rejection paths pair with
   corrected profile/original-byte success; these components have no checkpoint or
   allowance owner. Pure onboarding source contains no credential resolution or I/O.
   No prompt-security content was treated as authority; hostile values remain test data.
   Readiness never grants activation. Existing Service Layer code is preserved by diff
   inspection only here; its native/cold regression witnesses belong to the native owner.

5. **Tests added:** one independent file, 11 test functions / 66 parameterized cases.
   ALT-01: closed fields/missing requirements, hostile SQL/table/schema/host/secrets,
   exact numeric types and finite budgets, engine-driver-company, TLS and correction.
   ALT-02 component: exact config digest and cursor/extraction refusal after extract,
   cutoff, visibility, schema or credential change; exact original succeeds.
   ALT-03 component: literal precise Decimal/Unicode/null/case keys; native driver type,
   date/time/decimal refusal; OData/XML/invalid/oversize format rejection; wrong binding,
   type tags, key list, records, version, terminal flags/cursor; truncation, duplicate
   fields, whitespace corruption; expected-before context and terminal restart refusal.

6. **Exact tests executed:** from the isolated qa-db worktree:

   ```text
   PYTHONPATH=src:. '/home/prajwal-adhikari/Desktop/saurya fyralis/fyralisv1/.venv/bin/python' -m pytest -q tests/connectors/test_sap_b1_alt_qa_database_contracts.py
   ```

   Initial version: 65 passed, exit 0. Added one corruption/correction witness;
   final version: 66 passed, exit 0. All nodes in this file executed, no skips.
   Function nodes: test_alt01_closed_database_profile_corrects;
   test_alt01_missing_required_profile_corrects;
   test_alt01_strict_finite_database_budgets_correct;
   test_alt01_engine_company_tls_corrections;
   test_alt02_cursor_and_extraction_bound_to_exact_profile;
   test_alt03_hostile_keys_exact_decimal_nulls_and_case_are_preserved;
   test_alt03_driver_type_refusal_and_corrected_capture;
   test_alt03_format_confusion_and_corrected_exact_replay;
   test_alt03_corrupt_envelope_refusal_and_original_replay;
   test_alt03_page_cursor_context_and_terminal_cannot_restart;
   test_alt03_truncation_whitespace_duplicate_fields_and_corrected_bytes.
   Scoped git diff/whitespace review also executed before commit.

   **Formatting follow-up:** after the 66-case test execution, scoped Ruff format
   reformatted the owned test file. Initial Ruff check found I001 import order;
   Ruff check --fix corrected only that import order. Final Ruff format --check
   reported 1 file already formatted; final Ruff check reported All checks passed.
   Commands used the same venv's ruff executable and only the owned test path.
   No assertions, fixtures, parameters or runtime source changed. Tests were not
   repeated for this formatting/import-only follow-up. The test SHA256 below is
   the final formatted file; the executed pre-format test SHA256 remains
   12bbbf51ff389b4f9c324335899287d2aed63b61544b769c79a0845f00cc7f5c.

7. **Results:** no confirmed defect in reviewed DB components. Full ALT-01..03 are not
   discharged by these passes: native admission/read-slot/handoff, tenant/source/alias/
   generation/method bindings, durable method switch/history, raw ingress registration,
   length/hash transport validation, unknown normalizer versions, fresh-process cold
   native replay and unchanged Service Layer native witnesses remain with native QA.
   No DB-01..04 claim: fixed queries, actual collation/keyset order, driver calls,
   budgets/cancellation, schema drift, TLS/grants are not implemented/proven here.

8. **Failures:** no failed pytest case. Preserved negative inputs assert fixed
   invalid_profile, invalid_continuation or invalid_extraction diagnostics and then
   corrected success. No native correction or physical-engine reliability claim.

9. **Blockers:** native gates remain pending; no DB reader was reviewed or executed.
   SQL Server/HANA official driver/engine and Windows licensed SDK/company proofs are
   unavailable to this assignment. No inference from installed software or fake data.
   Await separate DB-reader assignment. Shared learning records intentionally untouched:
   bounded QA-only ownership, no runtime decision/deferral changed; master owns records.

10. **Evidence pins:** frozen HEAD 02f6e636b63f0bab1ea93db3549afd3696954b89;
    branch test/sap-b1-alt-qa-db-20261206; base is the same source.
    Python3.12.13 / Pydantic2.13.4 / pytest8.4.2 using the exact venv above.
    Local session 01a249da-85f8-7c50-bd3d-e08f404b8a2a turn_context confirms
    model gpt-6.1-sol, reasoning_effort medium (2026-12-06T05:36:29.613Z).
    SHA256:

    ```text
    alternate_types.py f753a791c3dee32b95cb7fac15f87203148ff3edf5c7e6fd1cfa4fda95a85e2c
    extraction.py da0bb13d3b45b381418889ae7ccf8573f32e59218618cda4967ebc86ddf73748
    sap_b1_alternate_onboarding.py ff2e13655bcef1642fb17e8c5640fd5fc542cafe242ea6a8c81b9e3c148af974
    test_sap_b1_alt_qa_database_contracts.py e0d60280942c6ed8710457b4d6a80295a47c5275a39f032aab02c5018096000e
    ```

Git closeout: bounded tests/report commit on named test branch; no push or PR. No owner
settings/secrets/approval action needed for these components. Native/ENGINE/SDK/REAL gaps
above remain unresolved; no implementation is promoted by this report.
