# Requirement and test traceability

## Resumed obligations — 2026-12-06

The same ALT/DB/DI/CORE/MAP/OPS acceptance IDs now require explicit V2 source/runtime evidence.
Current component witnesses: `test_sap_b1_real_contracts.py` (closed V2 scope/budgets),
`test_sap_b1_database_hana.py` (optional-client API/pins/TLS mocks), `tests/di_helper_v2`
(shared production row materializer), and `test_sap_b1_mapping.py` (four-resource native/SL
semantics, child bounds, exact loss and correction). `test_public_seam_parity.py` and the contract
snapshot preserve all1024 old model schemas while adding eight new V2 models.

Current independent DB/schema/COM/native and installed-package evidence is accepted in the
[extension QA assessment](extension-qa-assessment.md). Actual reader/supervisor/COM production
kernel executes; full native cutover/rollback and QA3 application acceptance pass for the defined lab profile.
Root's frozen29-case authority/CAS and full legacyDI54-case transport gates pass separately.
No ENGINE, SDK or REAL obligation is discharged by mock results. [Current review](remaining-engineering.md).

| Resumed obligation | Current executable evidence | Accepted boundary / open gate |
| --- | --- | --- |
| ALT-01..03, DB-01..03 | Independent `test_sap_b1_extension_qa_database.py`, current55 reader gate; strict V2 contracts/mapping/codec and native lineage | OFFLINE four-resource/two-dialect components; ENGINE/REAL remain |
| DI-01..03 | Independent `test_sap_b1_extension_qa_di_com.py`44, existing protocol31 and console26 separately; current V1 DI54 | OFFLINE production kernel/IPC; actual Windows SDK/company remains |
| CORE-01..05 | `test_sap_b1_extension_qa_native.py`: actual encrypted native72-record flow, receipt-only recovery; existing29 authority/CAS controls retained | OFFLINE custody/canonical/grounding/issued app; actual hoster conditions remain |
| MAP-01..03 | Same independent four-generation native workflow; `test_sap_b1_cutover_postgres.py` operator/topic/atomic/pending/history correction gates | OFFLINE semantic/loss, generation fencing, stable keys and richer SL rollback; declared corpus/scope only |
| OPS-01/03 | Final current installed wheel,576 actual installed module origins, four-resource compiled reader; exact15-source asset inventory,49 deployment checks | Declared Linux file-role/source package; Windows file-role/outbound/large-history limits explicit |
| DB-04, DI-04, REAL-01..03 | No actual vendor environment execution | NOT RUN; client/license/engine/SDK/company/partner/Finance prerequisites remain |

Counts overlap and are never aggregated. Exact commands/pins and original failed proofs are linked
from the independent reports; CI, held performance and conditional OPS-02 remain unchanged.

## Historical initial Items traceability — source9b61331b

The following rows preserve the initial checkpoint. Their then-unimplemented wider gaps are
being closed by the resumed scope above; historical OFFLINE acceptance is not a new-profile pass.


Date: 2026-12-06. Obligations from the [authoritative plan](../../plans/sap-b1-database-di-api-ingestion-20261206.md); independent oracles and existing witness inventory are in the [QA strategy](qa-strategy.md). Partial results below are bounded by their named proof; unexecuted rows remain obligations.

| ID | Engineering / independent QA | Required level | Status | Executed proof and gap |
| --- | --- | --- | --- | --- |
| ALT-01 | Contracts + native / QA Lead + T1/T2 | OFFLINE | OFFLINE QUALIFIED — initial Items scope | Closed admission/bounds/secret refusal; independent A0 + DI startup correction; declarations only |
| ALT-02 | Contracts + native / QA Lead + T1/T2/T3 | OFFLINE | OFFLINE QUALIFIED — initial Items scope | Exact source/config/resource/generation/bytes and canonical profile/key; native36 + supplemental4; wider cutover remains MAP-03 |
| ALT-03 | Contracts + native / QA Lead + T1/T2/T3 | OFFLINE | OFFLINE QUALIFIED — initial Items scope | Strict codec/numeric conditions, registered tuples and credential-free replay; final native SQL/DI + retained SL |
| DB-01 | Database / T1 | OFFLINE | OFFLINE QUALIFIED — initial Items scope | [Reader32](tester1-reader.md), independent literal order/types; [final SQL native32](final-native-receipts.json) |
| DB-02 | Database / T1 | OFFLINE | OFFLINE QUALIFIED — initial Items scope | Fixed parameterized query/driver/CA/bridge admission; fake containment only; ENGINE grants/TLS unexecuted |
| DB-03 | Database / T1 | OFFLINE | OFFLINE QUALIFIED — initial Items scope | Reader phase/cleanup/schema faults and corrected positives; native slot/recovery controls; live driver/snapshot unqualified |
| DB-04 | Database / T1 | ENGINE | BLOCKED | Actual engines unavailable; official HANA factory and real B1 schema/profile engineering remain |
| DI-01 | DI / T2 | OFFLINE | OFFLINE QUALIFIED — initial Items scope | Actual compiled fake helper/explicit reads/native32; actual COM not implemented |
| DI-02 | DI / T2 | OFFLINE | OFFLINE QUALIFIED — initial Items scope | Independent helper framing/company/pin/secret errors + corrected startup; SDK/licensing/serialization unexecuted |
| DI-03 | DI / T2 | OFFLINE | OFFLINE QUALIFIED — initial Items scope | Bounded process/IPC/watchdog/cleanup plus native receipt recovery; actual COM lifecycle unexecuted |
| DI-04 | DI / T2 | SDK | BLOCKED | Actual COM unimplemented, exact mapping engineering and authorized Windows/SDK/company unavailable |
| CORE-01 | Native / T3 | OFFLINE | OFFLINE QUALIFIED — initial Items scope | [Final SQL/DI native32 each](final-native-receipts.json): exact custody/lineage/canonical/grounding/issued app reads, no Think |
| CORE-02 | Native / T3 | OFFLINE | OFFLINE QUALIFIED — initial Items scope | [Native36 + four interleavings](tester3-native.md): zero malformed effects, fresh withdrawal/restoration through workers and app |
| CORE-03 | Native / T3 | OFFLINE | OFFLINE QUALIFIED — initial Items scope | Seven crash stages, exhausted slots, original-byte/receipt-only recovery, canonical replay; shared-owner handoff4 separately |
| CORE-04 | Native / T3 | OFFLINE | OFFLINE QUALIFIED — initial Items scope | Independent exact membership/content/window/alias/pending/final-freshness controls and explicit correction; declared fixtures only |
| CORE-05 | Native / T3 | OFFLINE | OFFLINE QUALIFIED — initial Items scope | Final full SL TLS/KMS native128 + current retained SL4 and unchanged old test bodies; no all-history inference |
| MAP-01 | Mapping / T3 | OFFLINE | NOT STARTED | A5 four-resource parity/children/cutover not implemented; initial six-field Items only |
| MAP-02 | Mapping / T3 | OFFLINE | NOT STARTED | A5 four-resource parity/children/cutover not implemented; initial six-field Items only |
| MAP-03 | Mapping / T3 | OFFLINE | NOT STARTED | A5 four-resource parity/children/cutover not implemented; initial six-field Items only |
| OPS-01 | Runtime / T3 | OFFLINE | NOT STARTED | A6 installed distribution/configured alternate CLI/platform/foreground qualification not complete |
| OPS-02 | Runtime / T3 | OFFLINE | NOT STARTED — conditional topology not selected | Outbound topology not selected; no agent/VPN/scheduler introduced |
| OPS-03 | Runtime / T3 | OFFLINE | NOT STARTED | A6 installed distribution/configured alternate CLI/platform/foreground qualification not complete |
| REAL-01 | Master + SAP owner / QA Lead | REAL | BLOCKED — infrastructure/authorization | No executed proof yet |
| REAL-02 | Master + SAP owner / QA Lead | REAL | BLOCKED — infrastructure/authorization | No executed proof yet |
| REAL-03 | Master + SAP owner / QA Lead | REAL | BLOCKED — infrastructure/authorization | No executed proof yet |

A shared ID needs both database and DI paths where applicable. Partial component proof does not close native app, actual engine, SDK or REAL obligations. Every successor records exact test nodes, source/runtime/environment pins, fault/correction results and remaining gaps.

Final acceptance is [initial OFFLINE core only](qa-consolidated-assessment.md). Mixed-level obligations
in DB-02/03 and DI-02/03 retain actual engine/SDK conditions as NOT RUN; the row label qualifies only
the declared fabricated initial profile. No whole-resource/Finance/production completeness follows.
Exact commands, failed/corrected receipts, source/runtime pins and cleanup are in the linked reports.
