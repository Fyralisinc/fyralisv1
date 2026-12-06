# Independent QA Lead review of DI/security proof

2026-12-06. Reviewed donor `c6eba0ffd472583a9477ed37783836a55010dc8f` at repaired runtime
base `1886a37a2cb949e840ce564d4cffd41654735545`. Actual two-file diff was reviewed: independent
439-line test and 89-line ten-field report. Its literal Items values, protocol frames, denied
operations, permit sequence, secret sentinels and expected phase/contact counts do not import
implementation fixtures. Actual Python reader and compiled .NET fake helper execute; no COM,
durable native custody, ordinary app read, ENGINE, SDK or REAL claim follows from these tests.

The independent defect is meaningful: known absent COM backend initially resolved credentials
and launched a child, then lost `di_profile_unsupported` behind `di_protocol_failed`. Runtime
1886a37a's four-line static guard precedes credential resolution and process creation. The
strengthened corrected witness observes `(di_profile_unsupported, 0 credentials, 0 children)`
and completes the fake backend positive path afterward. No runtime repair was authored by QA.

## Evidence attribution

Retained logs in `.sap-b1-alt-runtime-20261206/qa-di-receipts` show initial full 44-case run
**43 passed / 1 failed**, strengthened failing startup **1 failed / 43 deselected**, then repaired
subset **3 passed / 41 deselected**. This is not a frozen final-source 44-case pass. Startup QA
source was strengthened while the original run was active, causing traceback line-cache drift.

Lead compared ASTs (including all function/class bodies, fixtures, decorators and parameter
inputs): reconstructed run2 versus committed c6 donor differs only in
`test_unimplemented_com_startup_preserves_safe_actionable_classification`. All other bodies and
top-level inputs are identical. Strengthened retained source versus c6 donor is completely
AST-equal. Thus the 43 passing cases retain their original oracle; the changed startup oracle
has its own failing and corrected executions. No unchanged 43-case rerun is requested.

Original manifest's `python: 3.14.4` describes its receipt-generation interpreter, whereas test
logs and executable hash identify actual main-venv CPython 3.12.13. Tester 2 confirmed this
metadata error. Original manifest remains preserved; a successor explicitly distinguishes test
interpreter from receipt generator. Repaired reader hash is
`e44f7a864dd359ef856ba06daf7b50e4bfeb6464c75d68f8218304ced97e5dbe`.

Master identified one QA portability correction before integration: dotnet path must be explicit
`FYRALIS_DI_TEST_DOTNET` inside the fixture, not computed from nested worktree depth; COM command
must use the fixture's executable. Release helper build target remains explicit. A narrow affected
startup/positive run and updated proof pins are required for that QA followup; it is not a runtime
defect and does not erase original evidence. Donor suitability is conditional on that small fix.

## Acceptance and remaining gaps

The independent DI helper/security evidence is suitable at its declared OFFLINE boundary after
the portability/metadata followup. Actual COM is **NOT IMPLEMENTED — ENGINEERING** independently
of unavailable licensed Windows/SDK/company infrastructure. STA/release, XML route, HANA server
endpoint profile and Double-to-exact-Decimal fidelity remain unqualified. Native A2/CORE custody,
recovery, authority and ordinary application use require their own frozen-source proof.

Ten-field Lead handoff: (1) DI donor/evidence review; (2) actual donor, runtime repair, retained
full/strengthened/repaired logs, original manifest and AST source snapshots inspected;
(3) changed this review only; (4) accept bounded evidence subject to QA portability correction;
(5) no tests added by Lead; (6) AST/log/source checks only, no repeated helper/native execution;
(7) 43 historical passing cases unchanged, repaired startup subset independently attributed;
(8) original failure, line-cache drift and metadata ambiguity retained;
(9) small QA followup and native/engineering/SDK gaps above; (10) exact commits/receipts above.

No PG/Docker/model/SAP/credential access or shared source changes by Lead. CI skip and held ERP
performance prerequisite remain unchanged. Tester 3 preparation awaits source freeze and slot.

Followup review completed: `242d791a` preserves the original manifest and records explicit test
versus generator interpreter fields; `50791b39` resolves `FYRALIS_DI_TEST_DOTNET` inside the
fixture, uses the pinned fixture executable for COM, and retains explicit Release-build input.
Actual followup diff is limited to this QA portability/metadata change. Retained
`pytest-portable-startup.log` records **1 passed / 43 deselected**, 0.32s, including corrected fake
success. `portable-manifest.json` records final QA source and unchanged reader pins. Donor chain
`c6eba0ff → 242d791a → 50791b39` is suitable for master integration at its declared OFFLINE scope.
No aggregate final 44-case pass is claimed; explicit missing-runtime skip is a prerequisite signal,
never a qualifying execution. No unchanged case rerun was requested.

Tester 3 spawned explicitly gpt-6.1-sol / medium, fork-none, isolated `qa-native` worktree at
1886a37a, branch `test/sap-b1-alt-qa-native-20261206`. Lead independently verified actual session
`01a24a32-ef34-7131-963a-7ef04e9e13c5`, agent path `/root/alt_qa_lead/tester3`, turn
`01a24a32-ef3f-74e1-a7a7-cc66ae38fc82`: model gpt-6.1-sol, effort/reasoning medium. Its initial
assignment is read-only stage-hook/oracle preparation; substantive native tests wait for a named
frozen A2/coverage-order seam and coordinated PG ownership. No competing Docker is authorized.
