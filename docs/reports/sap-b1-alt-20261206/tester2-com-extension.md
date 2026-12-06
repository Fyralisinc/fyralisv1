# Tester2 independent COM extension QA — 2026-12-06

1. **Work package:** independently review production COM algorithm/facade, shared kernel and
   compiled V2 IPC; retain legacy assertions and RED evidence. Scoped conclusion:
   **OFFLINE COM-kernel/IPC checks pass** on frozen `c902c44eb04036a90ed0649865f567ab019b6794`.
   This is not native custody, actual COM activation, CLIENT_IMPORT, ENGINE, SDK or REAL acceptance.
2. **Inspected:** current AGENTS/git workflow and relevant learning/plan constraints; production
   `ComSession`, `ComProjection`, `ComRows`, `ComMetadata`, `ComJson`, `ComAutomation`,
   `ComFixtureAutomation`, `ComSdkPreflight`, `ComWindows`, V2 protocol, Python V2 reader,
   real-profile contracts and embedded manifest; inventoried existing console/protocol bodies.
   Exact public facade APIs are helper command V2, reader V2 and nonexecuting artifact verifier.
   Static review confirms owner-thread Windows activation/revalidation, approved CLSID,
   seven explicit connection properties, no DB credential fallback, fixed internal SELECTs,
   four read-only GetByKey identities, cached ordinal RCWs and bounded release ledger.
   Windows registry/RCW mechanics were reviewed, not executed on Linux.
3. **Changed:** only new `tests/connectors/test_sap_b1_extension_qa_di_com.py` and this report.
   No production/shared owner, contracts, mappings, dependency/SQL/migration or existing test body
   changed. Prior QA tests/reports and all specialist binaries/RED receipts remain untouched.
   The 515-line new test unit includes literal independent ordinal metadata/data for all four
   resources and two engine profiles; its size avoids sharing implementer fixture/expected builders.
4. **Decisions:** author separate literal ordinal inputs, independent semantic expected dictionaries
   and exact contact counts. Expected record values do not come from production mapper output.
   Run actual compiled helper `--automation-v2`: only activation/provider facade is fake;
   production session, query renderer, metadata validator, row materializer, GetByKey checks and
   projector execute. No returned-page injection is represented as COM-kernel coverage.
   Cleanup corruption tests in the reused protocol suite inject transport faults after actual
   production capture; they do not replace production acquisition/materialization.
5. **Tests added:** 44 independent cases:

   - Eight four-resource × SQL/HANA literal projections, nine-header sentinel/two-page behavior,
     exact decimal19.6/null/date/integer/enum/cancellation/children/Unicode semantics and call totals.
   - Eleven independent provider defects: generated column, numeric Variant, null flag,
     exponent/overflow/date, duplicate key, invalid ninth sentinel, company, tenant and version.
     Each checks fixed classification, no object reads, one cleanup and corrected source success.
   - Six SDK observation deviations before secrets/provider reads; exact registration bytes are
     independently hashed, and corrected observations succeed.
   - Ten fresh authority denial points through cleanup, no returned candidate and corrected success.
   - Four artifact pins before child creation; nonexecuting readiness with missing public/provider
     files; four actual compiled IPC write/phase/sequence/unknown-field attempts and correction.
6. **Exact execution:** shell-quoted absolute paths were used. Let `MAIN` be
   `/home/prajwal-adhikari/Desktop/saurya fyralis`, `QA` its `.sap-b1-ext-worktrees/qa-di`,
   `R` its `.sap-b1-ext-runtime-20261206/qa-di-com`, and `DOTNET` its
   `.sap-b1-alt-runtime-20261206/dotnet/dotnet`. All commands ran in `QA`:

   ```text
   DOTNET_CLI_HOME=MAIN/.sap-b1-ext-runtime-20261206/qa-di-cli DOTNET_CLI_TELEMETRY_OPTOUT=1
     DOTNET build services/sap-b1-di-helper/SapB1DiHelper.csproj --configuration Release --output R/build --nologo
   FYRALIS_DI_TEST_DOTNET=DOTNET FYRALIS_QA_DI_COM_DLL=R/build/SapB1DiHelper.dll PYTHONPATH=src:.
     MAIN/fyralisv1/.venv/bin/python -m pytest tests/connectors/test_sap_b1_extension_qa_di_com.py
     -o addopts= -vv --tb=short --basetemp=R/receipts/independent-inputs --junitxml=R/receipts/independent.xml
   DOTNET_CLI_HOME=MAIN/.sap-b1-ext-runtime-20261206/qa-di-cli DOTNET_CLI_TELEMETRY_OPTOUT=1
     DOTNET run --project tests/di_helper_v2/DiHelperV2.Tests.csproj --configuration Release
   FYRALIS_DI_TEST_DOTNET=DOTNET FYRALIS_DI_TEST_OUTPUT=R/protocol-build
     DOTNET_CLI_HOME=MAIN/.sap-b1-ext-runtime-20261206/qa-di-cli PYTHONPATH=src:.
     MAIN/fyralisv1/.venv/bin/python -m pytest tests/connectors/test_sap_b1_di_v2_protocol.py
     -o addopts= -vv --tb=short --basetemp=R/receipts/existing-inputs --junitxml=R/receipts/existing-protocol.xml
   MAIN/fyralisv1/.venv/bin/ruff check tests/connectors/test_sap_b1_extension_qa_di_com.py
   MAIN/fyralisv1/.venv/bin/ruff format --check tests/connectors/test_sap_b1_extension_qa_di_com.py
   git diff --check
   ```

7. **Results:** independently built Release helper succeeds with zero warnings/errors.
   Independent **44passed/27.02s**; reused existing V2 protocol **31passed/31.50s**;
   reused console production-kernel **26passed**. These are separate receipts, not a combined
   qualification count. Existing console includes stale identity after GetByKey(False), exact
   Variant rejection, strict UTF16, release failure/primary preservation, aggregate row/RCW caps,
   128 lines and true page overflow. Existing protocol includes pre-secret Linux refusal,
   dense Unicode, cleanup EOF/unsent preservation, cleanup revocation denial, local work accounting
   and malformed JSON/truncation/unexpected/trailing/stderr refusal. Ruff/format/whitespace pass.
8. **Failures:** no new production defect or failing behavioral assertion was demonstrated.
   Initial new-file Ruff check reported compact-statement style findings; format fixed them
   before execution, final check passes. An exploratory receipt read used the initially supplied
   ext-runtime location; actual historical receipt is in alt-runtime, located without modifying it.
   Original six-case cleanup-transport RED, old64/26 and corrected28+4 specialist receipts remain
   separate historical evidence. This new proof does not overwrite or relabel any of them.
9. **Blockers/limits:** actual Windows registration, DLL loading/marshaling, STA/RCW release,
   SAP SDK/client import, SQL/HANA execution, login/account/license and exact company permissions
   are NOT RUN. Automation fixtures prove current app containment and shared-kernel behavior,
   not actual vendor registration or permission enforcement. No actual HANA or SQL engine queried.
   Bounded SDK-to-text numeric projection is exercised from fake ordinal strings; actual SDK SQL
   result Variant types/casts remain SDK qualification. Source row/field visibility depends on
   separately approved installation controls. Native attempts/custody/cursor/budget persistence,
   canonical Evidence/app reads and receipt recovery are root/tester3 proofs, not these tests.
   No PG/Docker/model/credentials/real-SAP access, scheduler, DB copy or business write occurred.
10. **Source/runtime pins:** actual latest rollout metadata session
    `01a24a27-269b-7b83-aa95-ebd0611129f8` verifies `gpt-6.1-sol`, effort `medium`.
    Private source/runtime manifest `R/receipts/source-runtime-manifest.json` records all production
    helper/reader/mapping/config SHA256 values and compares them with exact frozen git bytes after
    execution. Python pytest and receipt generator both use explicit main virtualenv CPython3.12.13;
    resolved executable hash is recorded, avoiding the previous receipt-generator ambiguity.
    Official isolated SDK10.0.404 executable SHA256 is
    `99eb018192769d9964612afa04914e3c56187d87de1918426c0ade866db467a8`.
    Independently executed Release DLL `R/build/SapB1DiHelper.dll` SHA256 is
    `322a0ba9d3775f4ca4e6550ac54d11862e48c15fce1f0d4b6d78c12ddd116a90`.
    Existing-protocol build DLL SHA256 is
    `2de3dfcf6056e7c5cac3b2d459fe3f13eb49e1240967f2fc39101a830015e042`.
    Exact managed command six fields, both support-file hashes, original source/test snapshots,
    all executed node IDs/XML/logs and retained literal inputs/traces are under `R/receipts`.
    Specialist immutable DLL33a627ca and its runtimeconfig/deps/executable pins were independently
    verified unchanged; they are not falsely named as this tester's newly executed builds.

Git closeout: branch `test/sap-b1-extension-qa-di-20261206`, source basec902c44e; clean after
QA-only commit, no push/PR. Shared learning records remain integration-owner work. No production
or previous test bodies were superseded; no cleanup bridge added. Completed subprocesses reaped;
no database/container or persistent helper worker created. Retain compact private receipts/builds
for source-pinned audit. No additional owner permission is required for these OFFLINE checks;
actual SDK/ENGINE/REAL qualification still needs its authorized infrastructure and access.
