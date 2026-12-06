# Qualification matrix

## Resumed scope — 2026-12-06

| Profile | Current executed status | Unexecuted qualification |
| --- | --- | --- |
| V2 declaration/strict four-resource mapping | Focused OFFLINE components pass; independent QA pending | ENGINE/SDK/REAL |
| Optional HANA factory, V1 synthetic projection | API construction, pins, TLS and lifecycle mocks pass | CLIENT_IMPORT held for license review; ENGINE/REAL |
| Shared production COM row materializer | Linked-source offline console proof passes | Actual activation/SDK/company/REAL |
| V2 complete DB/COM/native/runtime/package path | IN PROGRESS; no complete path acceptance yet | ENGINE/SDK/REAL |

No resumed profile is accepted by historical initial-core results below. See [current review](remaining-engineering.md).


All entries refer to new database/DI methods. Existing Service Layer LAB evidence is preserved
separately and is not a pass for either adapter. Missing prerequisites mean no qualification.

| Method / resource | Engine or SDK | Profile / runtime | OFFLINE | ENGINE | SDK | REAL |
| --- | --- | --- | --- | --- | --- | --- |
| database / Items | SQL Server | Fabricated core projection v1; isolated fake driver + optional pinned ODBC18 | OFFLINE QUALIFIED — final native32 and independent reader/security/recovery accepted | BLOCKED — real B1 profile + actual engine/grants/TLS unqualified | Not applicable | BLOCKED — no approved company/partner |
| database / Items | HANA | Fixed synthetic dialect/keyset + fake reader; actual HANA factory missing | Component proof only; no HANA native/engine claim | BLOCKED — official HANA factory/profile engineering + engine/client unavailable | Not applicable | BLOCKED — no approved company/partner |
| di_api / Items | Fake backend then actual Windows COM | Compiled .NET 10.0.404 fake helper; actual SDK/B1 patch/Windows not supplied | OFFLINE QUALIFIED — actual compiled fake helper/native32, independent QA accepted | Not applicable | BLOCKED — actual COM unimplemented; Windows/SDK/company unavailable | BLOCKED — no approved company/partner |
| database / BusinessPartners, Orders, Invoices | Per engine | Mapping after Items core | NOT STARTED | BLOCKED — exact schema/engine pending | Not applicable | BLOCKED |
| di_api / BusinessPartners, Orders, Invoices | Per SDK/engine | Mapping after Items core | NOT STARTED | Not applicable | BLOCKED — exact SDK pending | BLOCKED |

Each executed successor row must name method/resource, engine/SDK, version/patch, driver/runtime
pins, environment, exact workload/cases/results and limitations. SDK installation alone is not
company-login proof. Generic DB engine tests are not actual B1 schema or hoster acceptance.

SQL Items exact executed proof is recorded in [native receipt](sql-items-native-receipt.json).
The synthetic six-column projection is deliberately not a real OITM compatibility claim. Optional
ODBC factory pins native library, Python bridge and CA before execution; fake factory tests cannot
establish actual driver/TLS/grant behavior. No SDK/REAL row has passed.

Final current-consumer results: [serial native receipts](final-native-receipts.json) and
[independent consolidated acceptance](qa-consolidated-assessment.md). Source9b61331b, Python3.12.13,
.NET SDK10.0.404 on Linux; 32 SQL-shaped/32 fake-DI Items and preserved128 Service Layer originals.
Six-field fabricated OITM has deliberately different field widths/precision/names from actual B1.
Actual SQL/HANA schema/query profiles, SAP user visibility/grants, SDK endpoints, licensing and
Decimal/null mapping still require engineering and exact qualification. No ENGINE/SDK/REAL row passes.
