# Qualification matrix

All entries refer to new database/DI methods. Existing Service Layer LAB evidence is preserved
separately and is not a pass for either adapter. Missing prerequisites mean no qualification.

| Method / resource | Engine or SDK | Profile / runtime | OFFLINE | ENGINE | SDK | REAL |
| --- | --- | --- | --- | --- | --- | --- |
| database / Items | SQL Server | Fabricated core projection v1; driver not yet selected | NOT STARTED | BLOCKED — no actual authorized engine | Not applicable | BLOCKED — no approved company/partner |
| database / Items | HANA | Dialect architecture only | NOT STARTED | BLOCKED — no HANA/client | Not applicable | BLOCKED — no approved company/partner |
| di_api / Items | Fake backend then actual Windows COM | SDK/B1 patch/Windows/bitness not supplied | NOT STARTED | Not applicable | BLOCKED — no Windows/SDK/company | BLOCKED — no approved company/partner |
| database / BusinessPartners, Orders, Invoices | Per engine | Mapping after Items core | NOT STARTED | BLOCKED — exact schema/engine pending | Not applicable | BLOCKED |
| di_api / BusinessPartners, Orders, Invoices | Per SDK/engine | Mapping after Items core | NOT STARTED | Not applicable | BLOCKED — exact SDK pending | BLOCKED |

Each executed successor row must name method/resource, engine/SDK, version/patch, driver/runtime
pins, environment, exact workload/cases/results and limitations. SDK installation alone is not
company-login proof. Generic DB engine tests are not actual B1 schema or hoster acceptance.
