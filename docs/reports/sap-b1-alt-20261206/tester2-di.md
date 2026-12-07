# Tester2 independent DI API QA — 2026-12-06

1. Work package: independent DI-01..03 OFFLINE reader/helper and security qualification;
   DI-04 engineering/SDK gap assessment. Scoped reader/helper OFFLINE checks pass with
   original failure retained: 43passes/1failure on1a883c5d, then3affected cases pass on
   repaired `1886a37a2cb949e840ce564d4cffd41654735545`. Full DI/native acceptance is not claimed.
2. Inspected: AGENTS, git workflow, full December 6 plan, partner constraints, current learning
   entries, user execution directive, alternate contracts/extraction/native seam, frozen
   `di_api.py`, helper `Program.cs`, project/global SDK configuration and README.
   Implementer DI tests and data fixtures were not read to derive expectations.
3. Changed: only `tests/connectors/test_sap_b1_alt_qa_di_api.py` and this report.
   No runtime/shared owner, fixture, migration, dependency or historical proof edits.
4. Decisions: literal independent 32-Item JSON with exact Decimal38 token, nulls, Unicode,
   date/time and enum expectations; actual Python reader and compiled .NET fake helper;
   direct framed helper inputs for hostile commands, corrupt framing and stale permits.
   No fabricated actual COM/STA proof and no XML route qualification: XML is not implemented.
5. Tests added: 44 cases. Positive five-page/terminal scan expects exact 32 keys and
   `[12,12,12,12,4]` contacts; fault classification/corrected positives; authority denial
   before credentials and each source phase with cleanup allowed; four independent artifact
   pins; minimal child environment and shell disabled; Add/Update/Remove/arbitrary dispatch
   refusal; invalid framing, duplicate JSON keys, invalid UTF-8/nonfinite values; permit
   closure/sequence; company isolation; lost IPC owner-thread cleanup; standalone 28s watchdog.
   The failed absent-COM regression also proves corrected fake success and demands zero secret
   resolutions/child starts for the known unsupported backend.
6. Exact execution (working directory is assigned `qa-di` worktree):

   ```text
   DOTNET_CLI_HOME=/home/prajwal-adhikari/Desktop/saurya fyralis/.sap-b1-alt-runtime-20261206/qa-di-cli
   DOTNET_CLI_TELEMETRY_OPTOUT=1
   <isolated-runtime>/dotnet/dotnet build --nologo --configuration Release
   # build cwd: services/sap-b1-di-helper
   PYTHONPATH=src:. <main>/fyralisv1/.venv/bin/python -m pytest tests/connectors/test_sap_b1_alt_qa_di_api.py -q --tb=short
   PYTHONPATH=src:. <main>/fyralisv1/.venv/bin/python -m pytest tests/connectors/test_sap_b1_alt_qa_di_api.py -q --tb=short -k 'startup or exact_company or closed_permit'
   PYTHONPATH=src:. <main>/fyralisv1/.venv/bin/python -m pytest tests/connectors/test_sap_b1_alt_qa_di_api.py -o addopts= -vv --tb=short --basetemp=<receipts>/run2-fixtures
   PYTHONPATH=src:. <main>/fyralisv1/.venv/bin/python -m pytest tests/connectors/test_sap_b1_alt_qa_di_api.py -o addopts= -vv --tb=short -k unimplemented_com
   PYTHONPATH=src:. <main>/fyralisv1/.venv/bin/python -m pytest tests/connectors/test_sap_b1_alt_qa_di_api.py -o addopts= -vv --tb=short -k 'unimplemented_com or exact_company'
   <main>/fyralisv1/.venv/bin/ruff check tests/connectors/test_sap_b1_alt_qa_di_api.py
   <main>/fyralisv1/.venv/bin/ruff format --check tests/connectors/test_sap_b1_alt_qa_di_api.py
   ```

   Here `<main>` is `/home/prajwal-adhikari/Desktop/saurya fyralis`, `<isolated-runtime>` is
   `<main>/.sap-b1-alt-runtime-20261206`, and `<receipts>` is its `qa-di-receipts` directory.
   Paths were shell-quoted in executed commands. No PG/Docker/native/model/SDK/company calls.
7. Results: actual helper Release build succeeds, zero warnings/errors, SDK10.0.404.
   Initial37-case file passes; added startup/closure selection has6passes/1failure.
   Full44-case run: **43passed/1failed,44.01s**. Strengthened startup rerun:
   **1failed/43deselected,0.49s**. Repaired source focused run:
   **3passed/41deselected,0.70s**, including zero credentials/children and corrected fake success. Ruff check and format pass after local style corrections.
   Source and literal semantic bytes survive cleanup faults; children are reaped under parent
   timeout; helper exits124 after its own28s hung-owner watchdog. Single fake owner thread
   establishes serialized fake work only, not COM apartment/release correctness.
8. Failures: trusted pinned `--com` plus `owner_stable_extract` reaches credential resolution
   and child creation although no COM backend exists. Helper emits `di_profile_unsupported`
   before Ready; parent collapses it to `di_protocol_failed`. Strengthened regression observes
   `(di_protocol_failed,1 credential resolution,1 child)` instead of
   `(di_profile_unsupported,0,0)`. Reported promptly to master/QA Lead. Master assigned static
   refusal before secrets/process in1886a37a. Independently reviewed the four-line guard
   and verified affected cases; the repair is inherited, not authored in this QA commit.
   Setup failure retained: first pytest command used nonexistent `main/fyralisv1` interpreter;
   it never started. Corrected interpreter is the existing main-root `fyralisv1/.venv`.
   During full run, startup assertion was strengthened after collection; line-cache rendering
   therefore shows shifted source lines. Original source reconstructed from recorded edit and
   separate strengthened rerun retained; the44-case pass/failure outcomes are unchanged.
9. Blockers: COM backend is **NOT IMPLEMENTED — ENGINEERING**, not merely SDK-pending.
   Actual Windows/authorized SDK/licensed company infrastructure is unavailable; DI-04,
   true STA/object release/restart, licensing and numeric serialization are **NOT RUN**.
   SAP Double-to-exact-Decimal38/null fidelity and actual HANA/server endpoint profiles remain
   explicit engineering/qualification gaps. Native durable attempts/custody/cursor/replay,
   ordinary authorized app reads and budget persistence are not executed by this tester.
   In-memory phase counts/denials do not prove those durable guarantees. Master SQL native
   evidence is separate and was not relabeled as tester2 proof. ENGINE/SDK/REAL not qualified.
10. Source/runtime pins and receipts: actual rollout metadata session
    `01a24a27-269b-7b83-aa95-ebd0611129f8` confirms `gpt-6.1-sol`, effort `medium`.
    Clean assigned branch fast-forwarded from74051d49 to frozen1a883c5d before execution,
    then to1886a37a for only the affected startup/correction cases.
    Persistent private receipts at `<main>/.sap-b1-alt-runtime-20261206/qa-di-receipts` include
    build log, setup failure, initial/full/startup pytest logs, retained full-run fixture/trace
    directories, reconstructed original and strengthened QA sources, and `manifest.json`
    containing exact source/helper/runtime/interpreter SHA256/platform pins.
    Helper DLL SHA256 `346adef6ea779abda531c8212acecb646d5df581128a5bbec4c1392a334ea604`;
    successor reader SHA256 `e44f7a864dd359ef856ba06daf7b50e4bfeb6464c75d68f8218304ced97e5dbe`;
    dotnet executable SHA256 `99eb018192769d9964612afa04914e3c56187d87de1918426c0ade866db467a8`.

Git closeout: branch `test/sap-b1-alt-qa-di-20261206`, source base1886a37a;
QA-only commit authorized by master, original failing receipt retained and repaired node passing.
No push/PR. No learning record edits: integration owner owns shared closeout records.
No owned helper remains running; no databases/containers were created. Successor focused proof
and new pins are retained; unchanged43case behavior was not redundantly rerun. No shared learning
record edits are needed from tester2 beyond this scoped report.


Receipt metadata clarification, 2026-12-06: original `manifest.json` top-level
`python: 3.14.4` was the system Python receipt-generator version, incorrectly ambiguous as a
qualification runtime label. Actual pytest ran with the explicitly invoked main-root
`fyralisv1/.venv/bin/python`, CPython **3.12.13**, as recorded in both pytest session headers.
The original resolved-executable SHA256 correctly pins CPython3.12.13:
`339de109f072e52523066d97a2b3372e358a10cc00c6a9df62c28a6618061900`.
Preserved original manifest unchanged; private successor `manifest-corrected.json` separates
`original_receipt_generator_python`, `test_interpreter` and correction-generator metadata,
and pins the original manifest itself. Rechecked current1886a37a reader SHA256 against
`repaired-manifest.json`: exact match `e44f7a864dd359ef856ba06daf7b50e4bfeb6464c75d68f8218304ced97e5dbe`.
Only metadata and this report changed; no qualification tests rerun and no result changed.


QA harness portability follow-up: the runtime executable is now supplied explicitly through
`FYRALIS_DI_TEST_DOTNET`, resolved inside the `inputs` fixture; importing/collecting the module
requires no environment lookup. No nested-worktree location is assumed. Missing opt-in runtime
skips with an explicit prerequisite reason; qualification execution must set the variable.
The helper DLL build target remains explicitly `services/sap-b1-di-helper/bin/Release/net10.0/SapB1DiHelper.dll`;
run the documented `dotnet build --configuration Release` first. COM argv reuses the pinned
`command.argv[0]`. Scoped command adds
`FYRALIS_DI_TEST_DOTNET=<isolated-runtime>/dotnet/dotnet` and selects only
`-k unimplemented_com`; that single case also runs the corrected fake read. Receipt
`pytest-portable-startup.log` records the pass; `portable-manifest.json` pins the final QA source
and unchanged1886 reader. Ruff check/format and whitespace checks pass. No other behavior rerun.
