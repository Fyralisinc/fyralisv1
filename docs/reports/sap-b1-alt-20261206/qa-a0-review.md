# Independent A0 contract review — component checkpoint

2026-12-06. Acceptance owner: QA Lead, actual verified `gpt-6.1-sol` / `medium`.
Upstream runtime source: `02f6e636` (`e4eaaad5` + `10cb0312` + public-facade fix).
QA worktree runtime-equivalent cherry-picks: `48fc6de4`, `159a2c12`, `3ef9fe97`.
Phase-0 strategy retained. This checkpoint does not close ALT-02/03 native obligations or permit
database driver implementation. No critical contract defect found in this review; future native
security/custody claims require actual executed witnesses.

## Independent component results

Executed exactly:

```text
PYTHONPATH=src:. /home/prajwal-adhikari/Desktop/saurya\ fyralis/fyralisv1/.venv/bin/python -m pytest -q tests/connectors/test_sap_b1_alt_qa_lead_contracts.py
```

Result: nine cases passed, exit 0, 8.20s wall time; no skips. These tests use no PG fixture, driver,
SDK, helper or provider. Scoped Ruff format/check passed; formatting only followed execution.
No production bytes changed after the test invocation.

| Obligation | Independent evidence | Decision |
| --- | --- | --- |
| ALT-01 declaration subset | DB and DI unknown method, embedded/invalid credential, missing visibility, excessive budget → fixed safe diagnostic; explicit corrected readiness; file/network-I/O traps; activation remains false | Component subset passes; not native/production authority |
| ALT-02 exact binding subset | Changes to credential, visibility, independent control, extract, cutoff, endpoint/schema/Windows identity alter digest and refuse prior bytes; exact native cursor-before mismatch refuses and corrected page succeeds | Component subset passes; tenant/source/generation/lease/handoff pending native proof |
| ALT-03 typed format subset | Literal 38-digit decimal with scale -18 remains an exact numeric token; Unicode/leap date/enum retained; SL/DB/DI confusion, unknown format, truncation, duplicate/nonfinite JSON, trailing bytes, driver float refuse; corrected original bytes succeed | Component subset passes; registered producer/normalizer/cold native replay pending |

Independence: this file imports no implementer test fixture. QA authored its own fabricated company,
profiles, field values, decimal numeric token and security-field mutations. Expected decimal and
semantic values are literal assertions, not values generated from actual captured output.

## Native design review and required evidence

Master supplied the approved native design directly; `architecture-decisions.md` supplies the
original core constraints. Direction is acceptable with the following executable stopping gates:

1. Existing `SapB1CloudExecutorV1` config union and injected alternate page reader retain the old SL
   path. Missing alternate reader fails before lease or source I/O. Exact config digest, credential,
   resource alias and fresh native authority fence access and handoff.
2. Alternate callback wrappers cannot supply authoritative records/hash/cursor. Re-decode original
   extraction bytes with the exact native `expected_cursor_before`, and derive successful handoff
   from that decoded page. Prepared custody/receipt/one-slot/cursor-last recovery remains sole owner.
3. A new trusted alternate authority is constructed only after current existing native authority
   and exact approved-config digest/credential checks; old V1 trusted authority semantics stay intact.
   Match source/method/resource/ingress/producer/parser/normalizer as a closed tuple at adapter ingress.
4. Optional accepted-normalizer versions preserve exact singleton defaults for all unrelated
   capabilities. A SAP set of SL/DB/DI versions is not sufficient by itself: exact method-specific
   binding must still be checked by the SAP adapter before publication.
5. Coverage selects exact config/format, requires matching stable extract controls and keeps all
   raw/receipt/final freshness checks. Old replay remains explicit and unchanged. No SQL change is
   justified by this design alone.

Required before DB-driver GO: native wrong tenant/source/company/method/generation/query/alias
denials before I/O and at handoff, valid completion, exact original cursor-before enforcement,
registered format/version rejection and corrected cold replay under current authority. This review
has not run those witnesses. Design agreement is conditional on their execution and actual diff.

## Source and environment pins

| File | SHA-256 |
| --- | --- |
| `src/fyralis/connectors/sap_b1/alternate_types.py` | `f753a791c3dee32b95cb7fac15f87203148ff3edf5c7e6fd1cfa4fda95a85e2c` |
| `src/fyralis/connectors/sap_b1/extraction.py` | `da0bb13d3b45b381418889ae7ccf8573f32e59218618cda4967ebc86ddf73748` |
| `src/fyralis/app/sap_b1_alternate_onboarding.py` | `ff2e13655bcef1642fb17e8c5640fd5fc542cafe242ea6a8c81b9e3c148af974` |
| Final formatted independent test | `7181fd05d66b5ef78702dc1f31cae198c9d2f5defd8b583cdd3d78fb1ad2e504` |

Method/resource: database + di_api, Items. Engine/SDK/version/patch: none executed, not applicable to
this component checkpoint. Python: main checkout virtual environment on Linux. Workload: nine
independent component cases, fabricated profiles and single-item/empty-page envelopes. ENGINE,
SDK and REAL remain PENDING. Native PG ownership remains with the implementation agent; QA issued
no PG commands. Parent reports isolated .NET 10.0.404 installed; this is not helper or SDK proof.

## Ten-field handoff

1. Work package: independent A0 actual-diff/design review and component probes.
2. Files inspected: `alternate_types.py`, `extraction.py`, alternate onboarding, connector facade,
   inherited foundation Contract and SL digest/executor boundary, implementer contract-test bodies,
   master core decision record and supplied native design.
3. Files changed: independent test file and this report only. Runtime commits were copied without
   alteration for source-pinned testing; no QA production edits.
4. Decisions: component subsets pass; ALT native acceptance/DB-driver GO remain withheld.
5. Tests added: five independently authored test functions, nine parametrized cases.
6. Exact tests executed: the single new QA file above; no implementer test rerun or native command.
7. Results: 9 passed, no skips, Ruff scoped check passes; no critical issue observed in reviewed code.
8. Failures: no failing probe in this checkpoint. An inspection guessed nonexistent
   `foundation/contracts.py`; corrected owner is `foundation/contract.py`, with strict frozen
   extra-forbid configuration. No failure evidence was discarded or relabeled.
9. Remaining blockers: actual native ALT-02/03 witnesses/diff and Tester 1 independent DB review;
   later ENGINE/SDK/REAL infrastructure and authorization. No tester 2 or 3 spawned yet.
10. Evidence/pins: exact commits, file hashes, test command and result above. Tester 1 was spawned
    explicitly `gpt-6.1-sol` / `medium`, fork-none at `/root/alt_qa_lead/tester1`, isolated branch
    `test/sap-b1-alt-qa-db-20261206`; actual metadata verification is required in its own report.

No credentials, model/SAP calls, writes, database copies, containers, schedules or CI were used.
Held ERP `3.507275s/2s` performance prerequisite remains unchanged. Shared learning/plan/status
records remain master-owned. This checkpoint creates no proof resource requiring retirement.

## Successor checkpoint — native review and required DI profile correction

The preceding nine-case receipt and Tester 1's separate 66-case receipt are historical executed
checkpoints against `02f6e636`. They are not a new full-suite result after profile expansion.
Tester 1's database-only profile and production DB contracts are unchanged; its 66 cases were not
repeated. Native candidate reviewed: `4890c68fee9d2f15210e63040711bd76c27af06a`, integrated by
master as `0c5e77df`. QA read that actual diff and retained proof, without executing native/PG work.

Independent review found that acquisition re-decodes original bytes against native cursor-before,
ignores forged callback records/digest/cursor, validates prepared V3 command headers even for
receipt-only handoff, retains the native one-slot/cursor-last owner and checks bounded reported
contact counters. Alternate trusted authority obtains existing current native authority after exact
config digest/credential checks. Raw normalization selects resource plus explicit ingress; alternate
ingestion requires the complete registered ingress/connector/parser/normalizer tuple. Optional
normalizer-version sets preserve singleton defaults for unrelated source capabilities. Existing
V1 Service Layer trusted authority/config/schema and historical SQL are unchanged.

Native witnesses reviewed include `test_alt02_exact_binding_denies_before_reader_then_corrected_native_capture`,
`test_alt02_exact_bytes_own_native_progress_not_callback_metadata`,
`test_alt02_handoff_fences_withdrawal_and_receipt_first_recovery`,
`test_alt02_receipt_handoff_rejects_stored_other_method_before_any_reads`,
`test_alt02_invalid_physical_accounting_never_reaches_custody`,
`test_alt03_native_registration_rejects_unknown_then_exact_bytes_reach_canonical`, and
`test_alt03_registered_exact_format_cold_replay_and_strict_adapter` with their actual fixtures.
Their positive/correction assertions, zero-effect denial state and retained exhausted slots are
meaningful; the original accounting test's missing paired correction is being repaired separately.

Reviewed XML under `.sap-b1-alt-runtime-20261206`: `native-a0-first.xml` preserves two cold-replay
failures; `native-a0-corrected.xml` records 24 passes; `native-a0-final.xml` records 84 executed
passes and five fixture setup errors, not 89 passes; `native-a0-coverage.xml` records the five
corrected explicit-fixture cases passing; `native-a0-import-replay.xml` records two passes after
the public-import correction. No skip is relabeled as qualification. Every SHA-256 in
`native-a0-final-import-pins.json` matches the actual frozen `4890c68f` file. Earlier
`native-a0-final-pins.json` differs only in `ingestion/sap_b1.py`'s later public-import change,
which has the separate import/cold-replay receipt. These are reviewed implementation receipts,
distinct from QA's independently authored component tests.

DI expert identified missing explicit database server type and SLD port. Contract successor
`d025cde670794691a382c7cbe6357cc9a8bee295` now requires `db_server_type` in
`dst_MSSQL2019 | dst_HANADB` and strict integer `sld_port` in 1..65535. QA copied it as `3e80a9a3`
without modification and updated only its DI literal declaration to `dst_MSSQL2019` / `40000`.
Independent new probes reject each missing field, unknown type, boolean/string/float/out-of-range
port, then prove corrected readiness; changing either valid field changes the authority digest
and refuses original extraction bytes while exact approved bytes replay successfully.

Executed the affected subset only:

```text
PYTHONPATH=src:. '/home/prajwal-adhikari/Desktop/saurya fyralis/fyralisv1/.venv/bin/python' -m pytest -q tests/connectors/test_sap_b1_alt_qa_lead_contracts.py -k 'di_api or cross_method or di_profile'
```

Result: 15 passed, exit 0, 6.08s tool wall time; no skips (four unchanged DB-only cases deliberately
deselected). Five existing affected cases plus ten new cases. Scoped Ruff format/check pass before
execution. Runtime remains Python 3.12.13 on Linux; no engine, helper or SDK was executed.
Successor hashes: `alternate_types.py` =
`c25dc0946eb4c18090f1f4e4871ab699fbf6548ae8e379084b51b7d2c6c27dce`;
QA test = `2b0802d0d18605e3d6c60fa5f82ea153c39a442241fdad543d215f074b73f3ca`.
Extraction/onboarding hashes above remain unchanged.

Acceptance decision: reviewed A0 native seams conform to approved architecture; final driver GO
requires the separately running DI native-fixture/accounting corrected-success receipt on this
expanded contract. This is no CORE-01 actual encrypted S3/Kafka/application-read proof and no DB,
ENGINE, SDK or REAL qualification. Actual SDK HANA endpoint syntax and exact Double/Decimal
serialization remain explicit engineering qualification gaps, in addition to infrastructure gaps.
No tester 2 is started before the new fake-helper architecture and SQL gate pass.

Ten-field successor handoff: (1) work package: narrow A0 native review + DI contract correction;
(2) inspected: actual 489 diff, named witness bodies/XML/pins, d025 contract diff;
(3) changed: QA DI declaration, ten independent probes, this report only;
(4) decision: conditional native-seam agreement, pending corrected native followup;
(5) added: ten cases; (6) executed: exact 15-case affected command above plus scoped Ruff;
(7) results: 15 passes, no skip, actual source-pin match reviewed;
(8) failures: historical cold/fixture errors preserved; no new QA failure;
(9) blockers: native DI/accounting followup, later SQL/fake-helper/SDK engineering and qualification;
(10) evidence: exact source commits/hashes and receipts above. No PG access, credentials, proof
resource creation, shared learning edit or runtime implementation change by QA.

## Final A0 binding/cold checkpoint

Independent QA accepts A0 at the **OFFLINE native binding and registered cold-replay level**,
subject to master's coherent integration of the reviewed contract/native/QA commits. This permits
bounded DB reader engineering; it does not qualify that reader, CORE-01, engine/SDK behavior or
production use. The wider ALT method-switch/history and A3 authorization/recovery obligations
remain in their later native packages; the initial A0 seam is not a claim that every later ID is done.

Reviewed followup `ed012107adb3f13f8752390cf78269137bedde34`: exactly 20 added test lines pair
every invalid-counter denial with an approved successor, exact retained digest, one custody effect,
one cursor advancement and SQL assertion that the old generation's exhausted slot remains 1.
`native-a0-di-profile-followup.xml` contains 20 passes, zero errors/failures/skips, with 60 unrelated
cases deliberately deselected. Every SHA-256 in `native-a0-di-profile-followup-pins.json` matches
the actual ed012107 source, including the explicit DI server type/SLD port profile. No runtime
algorithm changed in that followup. The original accounting negative witnesses remain intact.

The first pin-file inspection guessed a dot-delimited `.pins.json` name and failed with file-not-found;
the actual retained name uses `-pins.json`. Corrected read and hash comparison succeeded. This was
an inspection error, not a test or source failure. QA issued no PG command or duplicate native run.
Independent DI fixture/probe change is commit `ea44d241`; runtime-copy `3e80a9a3` is not a QA
implementation change and must not be reintegrated as a duplicate of d025.
