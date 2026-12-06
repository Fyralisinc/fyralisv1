# SAP B1 G1–G3 independent QA — Tester1

Final executed update2026-12-06: all7Tester1/lead connector, actualTLS and operator-withdrawal nodes PASS in final14-node MAIN1540063c aggregate; no skips/setup/teardown errors.8,486 selected MAIN+QA source/SQL/harness/config files and installed Python/packages match before/after. Exact nodes/outputs and imports are in current compact `qa-final-g123-20261206.json` and persistent full JSON/JUnit. Earlier6+1runs are retained separately; final aggregate supersedes their need for current-source qualification. All18REAL rows remain pending.
Recovery note 2026-12-06: historical authored content recovered from the exact authorized session log. Temporary worktree and full receipts disappeared. Referenced compact red/TLS/audit JSON was recovered from original tool output; the corrected-green summary survives but its full manifest does not. Historical commands and pass claims below were not rerun during recovery. Current persistent branch is `test/sap-b1-g123-lab-20261206`; final source-frozen proof remains required.
Date: 2026-12-05. QA baseline `bb9a0d065b08cf39494ca5949952fbe16d1dc5a5`.
Branch `test/sap-b1-g123-lab`; worktree `/tmp/fyralis-sap-g123-qa-20261205`.

## scope

Independent connector/security review of CON-01..05 and AUTH-01..06 LAB behavior. Add only the
smallest uncovered native receipt-recovery regression. No feature implementation, schema,
migration, dependency, allowance reset/increase, live SAP, real credentials, models, CI or G4–G11.
The amended main plan authorizes this fabricated lab proof; REAL gates remain pending.

## inspected

Read repository instructions, git workflow, current learning/decision/TODO records, amended plan
and master G1–G3 execution report. Inspected protocol, executor, native acquisition/capture owners,
TLS simulator, acquisition/authority tests and source-isolation/native-app witnesses.

| ID | Existing meaningful witness and boundary | Remaining qualification limit |
| --- | --- | --- |
| CON-01 | Master reused `tests/e2e/test_sap_b1_app_flow.py` full encrypted native harness at baseline; independent Tester1 did not rerun it | Actual SAP/partner pending; master owns executed receipt |
| CON-02 | `test_continuation_denied_before_credentials`, `test_bounds_tls_scope_and_redaction`, strict config/transport cases and TLS simulator fault→correction | Tester1 executed four real loopback TLS negatives→corrected successes; HTML MIME caveat below; broader real endpoint support remains pending |
| CON-03 | `test_independent_tls_simulator_exact_pages_and_closed_sessions` v1/v2 checks exact bytes, 32 records/4 pages/12 contacts | No HANA/SQL engine or patch certification |
| CON-04 | `test_one_login_one_get_cookie_scope_and_explicit_expiry_correction`, real TLS session reuse/logout simulator tests | No actual load balancer or independently observed real company identity |
| CON-05 | `test_denied_native_state_precedes_secret_and_provider` stale/disabled/paused/resource disabled; durable slot correction; actual protocol per-contact authority | Existing controls reused, no widened allowance |
| AUTH-01 | `test_same_company_and_item_keys_at_two_opaque_sources_are_isolated_natively` checks source/config/custody/normalization/read separation | Its completed-primary fixture isolates release; master app-flow independently covers ordinary grounding; business joins outside this lab |
| AUTH-02 | Existing acquisition authorization failure→successor correction; partial/empty simulator semantics | Independent completeness controls belong to Tester2/data QA |
| AUTH-03 | `test_actual_protocol_rechecks_native_lease_before_every_contact_then_successor_corrects`, native read/claim/ACK reload tests; new persisted-receipt pause→unpause test | Audited collection operator action across aliases/lanes awaits security source and followup QA |
| AUTH-04 | `test_resource_withdrawal_preserves_unaffected_read_and_atomic_batch_ack` denies affected reads/ACK and preserves other collection, then corrects | Existing test changes enabled flags directly; it does not prove new audited action or automatic remote permission mirroring |
| AUTH-05 | Durable single-slot failure/successor correction plus stale-generation native denial | Mid-worker rotation/replay exact new-source gate remains implementer/aggregate responsibility |
| AUTH-06 | `test_native_reads_claims_and_ack_reload_before_python_reprojection` covers eight mutations, stale retained readiness, reads/locators/claims/ACK, explicit correction | Actual business calculation/publication not exercised here; cold source read remains master/aggregate witness |

The table records inspected assertions, not unexecuted passes or full-ID closure.

## changed

Added `tests/connectors/test_sap_b1_g123_qa_connector.py`, the separately requested narrow
`tests/connectors/test_sap_b1_g123_qa_tls.py`, this report and compact receipts. Test has two
cleanup-condition cases, literal independently specified raw input, exact SHA256 and length,
receipt-persisted/cursor-not-advanced interruption, durable slot accounting, fresh-state recovery,
and reader/credential/provider/object-write/broker-publish tripwires. It rejects paused authority,
explicitly restores it through `set_paused`, then requires the same capture/receipt to complete.
Session-cleanup condition must still pause after advance, reject followup, and permit idle success
after explicit cleanup correction. No implementation-generated fixture oracle supplies raw controls.

## decisions

Reuse existing meaningful witnesses rather than repeat the master app proof or copy acquisition
suite coverage. Preserve fresh fencing and single-slot limits. No direct resource flag mutation
stands in for the upcoming audited operator action. Root reported an independent receipt→advance
resource-enabled race; green qualification waits for the native security owner correction.

## commands

Scoped Ruff check/fix and formatting for the new test. Native pytest launched from the QA worktree
with the main checkout's existing virtualenv binary; imports use QA `src`/`.`. Private PG17 admin
DSN is loaded from a protected local file into the child environment and never printed.
Commands: `python -m pytest tests/connectors/test_sap_b1_g123_qa_connector.py -q` and
`python -m pytest tests/connectors/test_sap_b1_g123_qa_tls.py -q`.
Before/after SHA256 custody covers executor, runtime acquisition, shared ERP capture, protocol,
types, conftest and the new test. Exact receipts below record exit/output and matching pins.

## results

Baseline native run: **2 expected failures**, both at the raw-reader tripwire after confirmed
receipt, pause rejection and explicit unpause correction. Fixture teardown completed without
cleanup errors. Source hashes match before/after execution. Frozen corrected-source receipt-recovery green proof remains pending.

### Separately requested CON-02 TLS checks

**4 passed** on final test bytes: untrusted CA, hostname mismatch, wrong reverse prefix and
unexpected HTML bytes. Both TLS verification failures deliver zero HTTP requests to the server;
wrong prefix receives one404 Login response; HTML GET rejects and still logs out (3contacts).
Every explicit correction delivers exactly the separately specified one-record bytes/content in
3physical lifecycle contacts and leaves zero sessions. Production client/TLS/decoder all execute;
only HTML upstream encoding is injected in the independent test simulator. HTML bytes retain
application/json MIME; this does not claim a separately exercised text/html MIME response. No
support simulator or production code changed. Before/after protocol/dependency hashes match.

## failures

Confirmed original failure: `src/fyralis/connectors/sap_b1/acquisition.py:157` reads the raw
object after the native receipt is already durable, raising the explicit tripwire in both cases. An initial Ruff fixture-import warning was corrected by reusing the existing fixture via its
module binding; final scoped Ruff passes. An unqualified `python` was absent; all executed
pytest commands use the existing explicit virtualenv binary. Independently reported
resource-enabled race is not silently treated
as passing by a pause-only test.

## blockers

Corrected green source awaits connector and native security freeze/promotion. All-alias audited
resource-action followup remains unexecuted. REAL SAP and engine/patch/customer qualification are
outside authorization, not prerequisites for writing this LAB test.

## evidence

Full baseline receipt `/tmp/tester1-sap-g123-red-20261205.json`; checked-in compact receipt
`tester1-sap-g123-red-20261205.json` contains safe source pins and exact failure classification.
TLS receipt `tester1-sap-g123-tls-20261205.json` records4passed, exact final source pins and
MIME limitation. Existing master native receipt `/tmp/sap-b1-g1-g3-baseline-native-20261205.json` is reused by
reference; Tester1 did not independently execute it. Test fixtures create isolated synthetic DBs
through the existing exact OID/client/drop/catalog-absence cleanup owner; no company DB copied.

## status

BASELINE REGRESSION CONFIRMED — 2 expected failures; corrected freeze/green pending.
CON-02 TLS supplement:4passed on unchanged baseline protocol.
Tester1 is idle so the next progressive tester can audit. No test is skipped or allowance reset. No commit, push or PR by
Tester1. Shared records/aggregate remain owned by master and QA lead; no empty learning edits.

## Recovery and current rerun — 2026-12-06

QA lead safely recovered authored files from exact session records and original compact receipts
from tool output. Historical shell/test commands were inspected, never executed as recovery input.
Current isolated QA runtime (base883e37e8) executed both receipt-recovery parameters and all four
TLS corrections: **6passed**, zero skips/setup/teardown errors.4,241 selected source/harness/config
file hashes match before/after; current compact receipt is `qa-recovered-current-20261206.json`.
This replaces the need to rely on the lost full historical green manifest for these six checks.
Final integrated candidate proof and new operator-withdrawal custody race remain pending.

### Operator custody withdrawal check — 2026-12-06

QA lead authored and executed `test_sap_b1_g123_qa_withdrawal.py` against MAINaff16400 with
MAIN runtime/migration imports asserted and only the absolute QA file collected. **1passed**:
operator withdrawal after receipt persistence blocks cursor handoff, disabled cold retry rejects,
original receipt/raw digest and slot remain; explicit restoration completes the same capture with
zero credential/provider/object/broker I/O.8,481 MAIN+QA source/SQL/harness/config hashes and
Python/installed package metadata match before/after. Persistent full receipt/JUnit and compact
`qa-withdrawal-current-20261206.json` retain command/output. One anyio assertion-rewrite warning
comes from prior import-path validation; no skip/setup/teardown errors. Final integrated aggregate
remains pending coverage promotion. Together with restored6checks, Tester1 scope now has7current
focused passes, without implying full18-row closure or any REAL qualification.
