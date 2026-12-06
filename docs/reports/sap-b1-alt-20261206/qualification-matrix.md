# Qualification matrix

All entries refer to new database/DI methods. Existing Service Layer LAB evidence is preserved
separately and is not a pass for either adapter. Missing prerequisites mean no qualification.

| Method / resource | Engine or SDK | Profile / runtime | OFFLINE | ENGINE | SDK | REAL |
| --- | --- | --- | --- | --- | --- | --- |
| database / Items | SQL Server | Fabricated core projection v1; isolated fake driver + optional pinned ODBC18 | OFFLINE QUALIFIED — master native and independent reader; QA closeout pending | BLOCKED — no actual authorized engine | Not applicable | BLOCKED — no approved company/partner |
| database / Items | HANA | Fixed synthetic dialect/keyset + fake reader; actual HANA factory missing | Component proof only; no HANA native/engine claim | BLOCKED — no HANA/client | Not applicable | BLOCKED — no approved company/partner |
| di_api / Items | Fake backend then actual Windows COM | Compiled .NET 10.0.404 fake helper; actual SDK/B1 patch/Windows not supplied | IN PROGRESS — helper hardening/native proof pending | Not applicable | BLOCKED — no Windows/SDK/company | BLOCKED — no approved company/partner |
| database / BusinessPartners, Orders, Invoices | Per engine | Mapping after Items core | NOT STARTED | BLOCKED — exact schema/engine pending | Not applicable | BLOCKED |
| di_api / BusinessPartners, Orders, Invoices | Per SDK/engine | Mapping after Items core | NOT STARTED | Not applicable | BLOCKED — exact SDK pending | BLOCKED |

Each executed successor row must name method/resource, engine/SDK, version/patch, driver/runtime
pins, environment, exact workload/cases/results and limitations. SDK installation alone is not
company-login proof. Generic DB engine tests are not actual B1 schema or hoster acceptance.

SQL Items exact executed proof is recorded in [native receipt](sql-items-native-receipt.json).
The synthetic six-column projection is deliberately not a real OITM compatibility claim. Optional
ODBC factory pins native library, Python bridge and CA before execution; fake factory tests cannot
establish actual driver/TLS/grant behavior. No SDK/REAL row has passed.
