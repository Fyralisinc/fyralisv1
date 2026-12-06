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
