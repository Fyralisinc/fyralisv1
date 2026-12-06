# SAP B1 G1–G3 LAB QA Tester3 reliability

Final executed update2026-12-06: QA lead ran these2independently authored nodes in the source-frozen14-node aggregate against MAIN1540063c; all2PASS, no skips/setup/teardown errors.8,486 MAIN+QA source/SQL/harness/config pins and Python/installed distribution metadata match before/after. Actual runtime imports and scripts.migrate asserted MAIN; harness provenance retained. Full persistent JSON/JUnit: `.sap-b1-lab-runtime-20261206/qa-final-g123-20261206.*`; compact exact node/case output: `qa-final-g123-20261206.json`. The authoring-only statements below remain historical; final native execution is now complete. All18REAL rows remain pending.
Date: 2026-12-06. Independent bounded authoring/audit handoff; execution pending.

## scope

DATA-07 source-successor/control continuity and native page observation clock regression, with
adjacent AUTH-05 generation fencing. Two native tests only, using fabricated literal records and
the existing PostgreSQL acquisition fixture. All18 REAL rows remain pending. CON-03 engine/patch
and CON-04 actual load-balancer qualification require the real partner. AUTH-06 native fences do
not establish G5 business calculation. No G4+, live SAP, real credentials, CI, inference, held ERP
performance or allowance changes. No feature, schema, migration, model or shared-record edits.

## inspected

Read AGENTS, git workflow, relevant SAP journey/decisions/learnings/TODO entries, MAIN amended
partner plan and lab acceptance report, QA lead and Tester1/2 reports. Inspected data-worktree
coverage API and native history/status implementation, SAP executor/normalizer, acquisition and
coverage tests, historical literal Tester2 controls and existing sync integration assertions.
Data engineer final pin communicated by lead: `0dbefdb5`; its reported19checks are engineer evidence,
not Tester3 execution. Final frozen promoted MAIN acceptance belongs to the parent.

## changed

Added `tests/connectors/test_sap_b1_g123_qa_reliability.py` and this report only. New tests:

- `test_approved_config_and_credential_successor_requires_new_literal_controls`: literal REL-A/B
  original scan verifies; same-generation endpoint/company/credential change refuses; explicitly
  approved successor generation fences old worker and control; no controls remains incomplete;
  changed REL-B content refuses old membership even when rebound; independently declared successor
  members succeed. Exact scoped read-only SELECT compares the original durable capture row before
  and after, including original command/observation timestamp/receipt. Raw object bytes and broker
  message survive; successor receives a distinct capture and starts its own cursor at0.
- `test_multi_page_clock_regression_needs_explicit_corrected_scan`: original two-page literal scan
  completes transport with observation times NOW+2 then NOW+1 and remains unreconciled. Clock
  regresses after ordinary next-page lease acquisition; no lease/service/object reset is introduced.
  Idle processing cannot repair it. Explicit new live scan at NOW+4/+5 remains incomplete until
  terminal custody, rejects old scan control, then verifies under declared start2/end4 controls.
  Both original durable capture rows and raw page bytes remain unchanged.

## decisions

Reuse native generation registration, lease/capture/status/history, immutable raw custody and
coverage controls. No history bridge or automatic control rebinding grants continuity. Literal
expected record hashes were calculated from separately specified canonical JSON byte literals
using Python hashlib, without production serializers, observed output, fixtures or engineer helpers.
The read-only exact-capture SQL snapshot was expressly allowed by QA lead; it writes no SQL state.
Capture observation-time retention is proved at its durable command owner; canonical successor
history and business publication are outside these two tests and remain mapped to root witnesses.

Existing meaningful witnesses are reused without duplicate tests or new pass claims:

| Requirement | Inspected exact witness and assertion |
| --- | --- |
| DATA-05 native exact replay | `tests/e2e/test_sap_b1_sync.py::test_continuous_sap_mutation_unchanged_restart_pause_and_app`: exact `advance_cursor` replay preserves receipt and cursor; raw attempt count unchanged; original Evidence IDs and canonical/raw receipt lineage retained |
| DATA-06 absence | Same native sync witness: after empty snapshot `read_current()["originals"] == final_app["originals"]`, existing source/Evidence counts unchanged, one CONTROL_COMPLETE outcome; absence is not deletion |
| DATA-05/06 exact content/cancellation | `tests/connectors/test_sap_b1_normalization.py::test_exact_credential_free_replay_udf_cancellation_honest_authority`: repeated outputs identical, original record content/lineage intact, cancellation remains content with no lifecycle assertion |
| Pending refresh | `test_sap_b1_coverage_postgres.py::test_reserved_refresh_slot_never_falls_back_to_old_terminal`: reserved slot makes prior terminal scan incomplete |
| Raw integrity/current permission | Same module `test_raw_integrity_and_current_permission_are_fresh`: changed raw bytes refuse; pause during raw read refuses |
| Final all-resource freshness | Same module `test_all_resources_need_compatible_controls_and_final_fresh_status`: missing/late resource and mixed cutoff cannot verify; first resource progress during second raw read invalidates the final report |
| Recovery | Same module `test_partial_cycle_recovers_native_receipt_then_reconciles_without_provider_retry`: existing custody recovery boundary; lead owns final executed proof |

## commands

Executed read-only `rg`, `sed`, `cat`, git status/branch/revision queries and independent hashlib
literal digest calculation. Main `.venv/bin/ruff format` reformatted the owned test; scoped
`.venv/bin/ruff check` passed. Owned-path git diff whitespace checks passed. No pytest, DB command,
service change, commit, push or PR was executed by Tester3.

Required final execution is parent-owned: cwd MAIN, explicit MAIN `.venv/bin/python`,
`PYTHONPATH=MAIN/src:MAIN`, `pytest -o pythonpath= <absolute-QA-reliability-file> -q`, with private
PG admin DSN injected without printing. Assert MAIN-owned scripts.migrate/runtime import paths,
source/dependency freeze and durable JUnit/output receipts. Only the absolute QA file is collected.
Existing fixture owns synthetic DB create/OID/client/DROP/absence lifecycle; no company DB touched.

## results

Two focused tests authored and statically linted. Ruff: PASS. Native behavior: NOT EXECUTED by
Tester3, pending frozen promoted MAIN aggregate. No test count, cleanup result, or LAB acceptance
is inferred from authoring or the engineer's reported results.

## failures

No runtime failures observed because runtime tests were not executed. Initial exploratory lookup
used non-existent `runtime/postgres.py` and `runtime/state.py`; corrected to the actual native
`runtime/acquisition.py`. This supplied no failed application evidence. No failing assertion was
removed, skipped or weakened to obtain a pass.

## blockers

Parent greenlight and final promoted-source freeze/execution are pending. Actual partner inputs
block all REAL gates. These tests prove no restoration of a real older SAP backup, remote permission
mirroring, canonical successor migration, business calculation or production reliability.

## evidence

The owned test contains literal byte/hash controls, capture-row equality, raw-byte retention and
finite credential/provider/object/broker counts. Scope is provider-free protocol injection with
real native PostgreSQL custody state; in-memory object/broker adapters do not independently certify
encrypted remote custody. Root owns actual native TLS/S3/Kafka/canonical/grounding/app witnesses.
No compact JSON pass receipt is invented before execution. No credentials are read or printed.

## status

AUTHORING/AUDIT COMPLETE; TWO RUNTIME TESTS PENDING. Parent may execute after promoted MAIN is
frozen and update actual results. No commit until executed proof, per dispatch; parent owns commit
and integration. Branch `test/sap-b1-g123-lab-20261206`, inherited base883e37e8, observed shared QA
HEAD3f2fefe1; owned two files uncommitted. Other Tester2 changes were preserved. No push/PR.
Learning records remain master-owned; no empty/shared learning edits. All18 REAL rows pending.
