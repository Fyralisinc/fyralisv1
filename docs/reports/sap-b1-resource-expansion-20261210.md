# SAP B1 resource expansion — 2026-12-10

This is bounded offline engineering, not an SAP deployment or production qualification.
The implementation branch is `feat/sap-b1-resource-expansion`, based on
`codex/fyralisv1-consolidated` at `6bc41f7a`, in
`/home/prajwal-adhikari/.codex/worktrees/sap-b1-expansion/fyralis`.

## Requirement, implementation and proof inventory

Service Layer retains each returned record, including custom fields and nested
collections, within the existing eight-record/64KiB page bound. It now admits all
33 collection-capable requested entities with exact API key names. SpecialPrices
uses ordered `(CardCode, ItemCode)` identity encoded as an injective canonical JSON
array; old scalar identities are unchanged. InternalReconciliations has no SAP
collection GET, so that route rejects before credentials or source contact. It is
actually acquired via fixed native OITR/ITR1 database/DI snapshots instead.

Expanded database and DI API use explicit V3 config, query, projection, extraction,
normalizer and cursor registrations. The fixed standard subset selects 4,638 fields
across 116 tables, with every unselected standard column and UDF policy declared.
Native column spelling is retained; native key values align with API identities even
where key property names differ. Historical V1/V2 configurations, projections,
envelopes, helper modes and raw replay retain their original meanings. V2 admission
is explicitly pinned to the original four resources rather than silently widening
when the Service Layer catalog grows.

The database reader executes fixed parameter-bound SQL Server/HANA templates through
the actual supervised optional-driver path. The DI helper uses an explicit new
Recordset SELECT-only V3 protocol on the existing owning COM thread, with exact
company/SDK/manifest pins, bounded materialization, individual permits for each child
query and deterministic cleanup. It supports service-backed SAP families without
inventing unavailable GetBusinessObject enumeration support. V2 retains its original
object-read protocol. Production COM dispatch is implemented; Linux fake COM does not
qualify Windows, SAP SDK activation, login, licensing or actual engine behavior.

| Requested area | Concrete retained fields/children | Executed proof owner |
| --- | --- | --- |
| Items | OITM stock/commitment/on-order, buying/selling/inventory units and UoM entries, group and default supplier; OITW warehouse quantities; ITM1 selling prices/currencies; ITM2 preferred vendors | Service Layer fixture, independent required-field oracle, DB/DI transport, native canonical/original |
| BusinessPartners | OCRD balances/credit/payment terms/salesperson/territory; CRD1 addresses, OCPR contacts, OCRB bank accounts | Same transport and native paths |
| Orders/Invoices and other documents | Due dates, paid amounts, document/line status, discounts, tax and freight totals, warehouses, delivery dates, base/target links and document references | Required-field oracle, exact decimal/native transport, canonical/original |
| Document lines | Open/remaining quantities, BaseType/BaseEntry/BaseLine, tax codes, discounts, warehouse/delivery dates, serial/batch and bin native references | Independent key oracle preserves distinct expense/reference/serial/bin rows |
| Collections | Incoming/Vendor payment allocations, unapplied/open local/foreign/system balances, credits and internal reconciliation rows | Actual fixed child queries and all-family native pipeline |
| Dispatch/purchasing/inventory/production/finance/pricing/people/service | Exact resources and children below | Per-resource authenticated SL or fixed DB/DI transport plus raw-to-authorized-original pipeline |
| Supporting documents | Attachments2 manifests plus actual same-root binary `$value` reads from exact linked metadata | Native app authority, ordinary Evidence visibility, manifest/parent linkage, resource withdrawal/restoration and installation pause |

## Actual resource/method matrix

Every native row below is implemented in both database V3 and DI V3. Both native
methods retain metadata for attachments; binary content retrieval uses the separately
authorized Service Layer attachment reader. There is no local filesystem or arbitrary
URL fallback and no claim of native binary-content parity.

| Resource | Service Layer | Native header | Native child collections/tables |
| --- | --- | --- | --- |
| Items | Ordered collection | `OITM` | ItemWarehouseInfoCollection (`OITW`), ItemPrices (`ITM1`), ItemPreferredVendors (`ITM2`) |
| BusinessPartners | Ordered collection | `OCRD` | BPAddresses (`CRD1`), ContactEmployees (`OCPR`), BPBankAccounts (`OCRB`) |
| InternalReconciliations | Keyed only; collection rejected | `OITR` | InternalReconciliationRows (`ITR1`) |
| Warehouses | Ordered collection | `OWHS` | — |
| ProductionOrders | Ordered collection | `OWOR` | ProductionOrderLines (`WOR1`) |
| ProductTrees | Ordered collection | `OITT` | ProductTreeLines (`ITT1`) |
| Resources | Ordered collection | `ORSC` | ResourceWarehouseInfoCollection (`RSC1`) |
| JournalEntries | Ordered collection | `OJDT` | JournalEntryLines (`JDT1`) |
| ChartOfAccounts | Ordered collection | `OACT` | — |
| BankStatements | Ordered collection | `OBNH` | BankStatementRows (`OBNK`), BankStatementRowsDetails (`BNK1`) |
| PriceLists | Ordered collection | `OPLN` | — |
| SpecialPrices | Ordered collection | `OSPP` | SpecialPricesDataAreas (`SPP1`), SpecialPricesQuantityAreas (`SPP2`) |
| EmployeesInfo | Ordered collection | `OHEM` | — |
| SalesPersons | Ordered collection | `OSLP` | — |
| Activities | Ordered collection | `OCLG` | — |
| ServiceCalls | Ordered collection | `OSCL` | ServiceCallActivities (`SCL5`) |
| Attachments2 | Ordered collection | `OATC` | Attachments2_Lines (`ATC1`) |
| InventoryCountings | Ordered collection | `OINC` | InventoryCountingLines (`INC1`) |
| PickLists | Ordered collection | `OPKL` | PickListsLines (`PKL1`) |
| SalesOpportunities | Ordered collection | `OOPR` | SalesOpportunitiesLines (`OPR1`) |
| Orders | Ordered collection | `ORDR` | DocumentLines (`RDR1`), DocumentAdditionalExpenses (`RDR3`), DocumentReferences (`RDR21`) |
| Invoices | Ordered collection | `OINV` | DocumentLines (`INV1`), DocumentAdditionalExpenses (`INV3`), DocumentReferences (`INV21`), SerialBatchAllocations (`INV16`), BinAllocations (`INV19`) |
| CreditNotes | Ordered collection | `ORIN` | DocumentLines (`RIN1`), DocumentAdditionalExpenses (`RIN3`), DocumentReferences (`RIN21`), SerialBatchAllocations (`RIN16`), BinAllocations (`RIN19`) |
| DeliveryNotes | Ordered collection | `ODLN` | DocumentLines (`DLN1`), DocumentAdditionalExpenses (`DLN3`), DocumentReferences (`DLN21`), SerialBatchAllocations (`DLN16`), BinAllocations (`DLN19`) |
| Returns | Ordered collection | `ORDN` | DocumentLines (`RDN1`), DocumentAdditionalExpenses (`RDN3`), DocumentReferences (`RDN21`), SerialBatchAllocations (`RDN16`), BinAllocations (`RDN19`) |
| PurchaseOrders | Ordered collection | `OPOR` | DocumentLines (`POR1`), DocumentAdditionalExpenses (`POR3`), DocumentReferences (`POR21`) |
| PurchaseDeliveryNotes | Ordered collection | `OPDN` | DocumentLines (`PDN1`), DocumentAdditionalExpenses (`PDN3`), DocumentReferences (`PDN21`), SerialBatchAllocations (`PDN16`), BinAllocations (`PDN19`) |
| PurchaseInvoices | Ordered collection | `OPCH` | DocumentLines (`PCH1`), DocumentAdditionalExpenses (`PCH3`), DocumentReferences (`PCH21`), SerialBatchAllocations (`PCH16`), BinAllocations (`PCH19`) |
| StockTransfers | Ordered collection | `OWTR` | DocumentLines (`WTR1`), DocumentAdditionalExpenses (`WTR3`), DocumentReferences (`WTR21`), SerialBatchAllocations (`WTR16`), BinAllocations (`WTR19`) |
| InventoryGenEntries | Ordered collection | `OIGN` | DocumentLines (`IGN1`), DocumentAdditionalExpenses (`IGN3`), DocumentReferences (`IGN21`), SerialBatchAllocations (`IGN16`), BinAllocations (`IGN19`) |
| InventoryGenExits | Ordered collection | `OIGE` | DocumentLines (`IGE1`), DocumentAdditionalExpenses (`IGE3`), DocumentReferences (`IGE21`), SerialBatchAllocations (`IGE16`), BinAllocations (`IGE19`) |
| Quotations | Ordered collection | `OQUT` | DocumentLines (`QUT1`), DocumentAdditionalExpenses (`QUT3`), DocumentReferences (`QUT21`) |
| IncomingPayments | Ordered collection | `ORCT` | PaymentInvoices (`RCT2`), PaymentChecks (`RCT1`), PaymentCreditCards (`RCT3`), PaymentAccounts (`RCT4`) |
| VendorPayments | Ordered collection | `OVPM` | PaymentInvoices (`VPM2`), PaymentChecks (`VPM1`), PaymentCreditCards (`VPM3`), PaymentAccounts (`VPM4`) |

## Active wiring and authority

The existing acquisition owner still reserves each durable read slot and retains
raw bytes/receipts. V3 decoding is selected explicitly in acquisition, normalization,
credential-free replay and canonical validation. Gateway SourcePort profiles,
configured local runtime, trusted resource authority, Evidence registrations,
grounding and authorized originals all accept the reviewed resource set. Catalog-size
bounds replace the former four-resource and twelve-alias assumptions; the aggregate
256-page scan and 256-capture/16MiB cutover audit bounds remain finite.

The V3 page bound is eight headers and at most sixteen child rows per parent,
128 per child collection, with one lookahead; captured bytes are bounded to 1MiB.
Database and DI V3 each have at most ten physical contacts including identity,
metadata and cleanup. Every child query has fresh authority and its own contact.
No retries, writeback path, scheduler, new grant, migration or second canonical
writer is added. Public configuration files are bounded by the reviewed catalog.

Native V2-to-V3 upgrades compare every previously promised field and child with
exact membership while allowing newly captured fields. Native V3 method changes
require exact rich-record semantics. Full Service Layer/native V3 semantic cutover
is explicitly unsupported because API/native aliases and money semantics have not
been independently specified; it never fills absent native fields or claims parity.
Existing V2 cutover/loss-review and historical recovery remain supported.

## Failures retained and corrections

An independent SAP SDK primary-index audit found 45 wrong initial child-key
declarations, including expense LineNum, reference RefType, serial SnBIndex, bin
BinAllocSe, CRD1/OCRB and OBNK keys. They were corrected before acceptance; a durable
independent source-URL/page-hash oracle now covers all 116 header/child table keys.
Selected names, SAP source types/sizes and parent-table relationships were checked
against the official reference. The explicit requested-field audit additionally
caught omitted BP territory, freight, payment open balances and preferred vendors;
these were added with an independent regression gate. Field counts alone had missed
those requirements.

A native all-family witness exposed a hidden twelve-alias coverage bound; the code
now derives it from the catalog while keeping the page bound. Initial integration
fixture failures were invalid overlength keys and mismatched control declarations;
they were corrected to the actual contract without weakening controls. A database
supervisor run spanning a concurrent manifest edit correctly rejected the stale
parent/fresh-child binding; final runs use frozen source. An installed helper build
also caught temporary SDK10.0.405 versus pinned10.0.404; the repository SDK pin is
preserved and the exact SDK is used for the final installed build. Installed imports
then caught force-inclusion moving the expanded manifest away from its canonical
connector package path. The package now retains that canonical resource and the
helper resolves the installed sibling package explicitly; imports and installed-cwd
builds pass. Independent integration review also found asymmetric V3-to-Service Layer
cutover could accept native-shaped generic JSON; the public boundary now refuses
both unsupported format directions before persistence, with direct regressions and
a successful supported native upgrade witness.

## Verification

All fixtures are invented and all source/provider paths in these tests are offline.
The shared consolidation static gate passes (41 provider entries, 45 MCP registrations,
43 composition roots plus retained implementation/assertion targets). This establishes
source inventory preservation, not production or performance qualification.

The final installed wheel matches 1,018 candidate core Python/JSON files byte-for-byte.
The isolated installed runtime admits 136 explicit native profiles, with 597 imported
runtime module origins outside the checkout and no optional vendor-client imports.
The installed helper builds from its own working directory with the pinned official
.NET SDK10.0.404, zero warnings/errors; all 68 compiled offline resource/engine reads
pass using the installed artifact. [Compact installed-artifact receipt](sap-b1-resource-expansion-20261210/final-package-receipt.json).

Frozen-source checks all passed. The Python runner was
`/home/prajwal-adhikari/Desktop/saurya fyralis/fyralisv1/.venv/bin/python`
(Python3.12), with candidate `PYTHONPATH=src:.:plugins/sap_b1/python/src`.
The following are the actual scoped pytest file sets, using `-x -q` unless noted:

| File set / command | Result and concrete boundary |
| --- | --- |
| `test_sap_b1_expanded_service_layer.py`, `test_sap_b1_service_layer.py`, `test_sap_b1_normalization.py`, `test_sap_b1_expanded_mapping_review.py`, `tests/app/test_sap_b1_attachments.py`, `test_sap_b1_expanded_composition.py`, `test_sap_b1_projection_upgrade.py` | 266 pass: authenticated 33-collection reads, exact rich children/replay/canonical adaptation, legacy transport controls, 91 independent field/key checks, authorized binary bounds and version/config/upgrade admission |
| `test_sap_b1_expanded_native.py`, `test_sap_b1_real_native_postgres.py`, `test_sap_b1_cutover_postgres.py`, `tests/gateway/test_source_sap.py` | 41 pass: 33 SL +34 DB +34 DI resource native pipeline, receipt-first no-refetch recovery, historical V2 native path, existing cutover/rollback and source port controls |
| `test_sap_b1_expanded_cutover.py` | 3 pass: actual reviewed V2→V3 upgrade, changed-value refusal, generation fencing; both unsupported V3/SL directions refused before persistence |
| `tests/app/test_sap_b1_attachments_postgres.py` | 1 pass: actual raw/canonical/grounding/ordinary Evidence visibility to linked binary reader, resource withdrawal/restoration and installation pause |
| `test_sap_b1_database_v2.py`, `test_sap_b1_database_metadata_v2.py`, `test_sap_b1_database_v2_admission.py`, `test_sap_b1_database_hana.py`, `test_sap_b1_database_odbc.py`, `test_sap_b1_database_artifact_readiness.py` | Pass: preserved historical fixed schema/admission, actual existing supervisor, optional-driver factories and artifact readiness |
| `test_sap_b1_expanded_database.py`, `test_sap_b1_expanded_di.py`, `test_sap_b1_expanded_replay.py` | 177 pass: all 34 native families x both dialects through actual spawned DB supervisor and compiled DI helper; cold all-family replay in fresh processes; exact decimals, children, cursor binding and salesperson sentinel |
| `test_sap_b1_expanded_page_bounds.py` plus compiled historical V2 helper suite | 33 pass: actual DB/DI frames above64KiB cross raw custody/normalization, >1MiB refusal; 31 preserved historical compiled-helper assertions |
| `test_sap_b1_expanded_metadata.py` | 68 pass: checked-in/embedded metadata SQL agrees with every selected native column and independently checked unique key |
| `test_sap_b1_expanded_database_faults.py` | 27 pass in scoped batches: wrong company/schema/type/unique key, duplicate/cross-parent/oversized children, fresh authority before all five invoice child queries, composite paging, timeout/cleanup and successful corrected reads |
| Shared source mypy and fixed-reader mypy | 13 integration and 9 transport modules pass using isolated caches; attachment module scoped mypy also passes |
| Changed-file Ruff, `git diff --check`, `make consolidation-check` | Pass. The static gate preserves original named witnesses and active paths; no fingerprint refresh or witness deletion was used |

[Transport commands, SDK provenance and cleanup](sap-b1-resource-expansion-20261210/fixed-reader-proof.json)
and [native integration receipt](sap-b1-resource-expansion-20261210/native-integration-proof.json)
retain the exact scope and qualification level. Initial interrupted/mutating-source
runs are preserved as failures, separately from these frozen-source passing runs.
The native fixtures use an isolated empty PG17 cluster with vector, with transient
per-test databases and no current company data. No PostgreSQL endpoint secret is
included in repository proof artifacts.

## Limits and lifecycle closeout

Native batch/serial fields retain numeric SAP references and quantities; they do not
resolve human DistNumber labels from OBTN/OSRN. SpecialPrices native SPP2 rows retain
their SPP1LNum link as a flat child collection. The V3 subset excludes UDFs and the
manifest-listed unselected columns; Service Layer retains its entire returned
payload within the older page bound. Oversized children or pages fail explicitly.
No CDC, deletion inference, consistent live-source snapshot or accounting reconciliation
is inferred from transport completion.

Actual SQL Server/HANA, Windows SDK/company, partner SAP, live-model, production,
capacity and held CI/performance qualification remain unexecuted. Existing paused
runs and current pilot data/services were not resumed or altered. No source activation,
paid/model call or writeback was made. Temporary test databases, build artifacts and
SDK assets are retired after their last consumer; compact source-pinned results remain.
Both initially attempted PG18 and selected PG17 catalogs contain only their three
system databases and have zero other clients; both exact owned clusters are smart-
stopped. Their initialized system-only skeletons remain at
`/tmp/fyralis-sap-expansion-pg-fhe3xtwe` (132,002,539 bytes), respecting the repository
rule against direct cluster-file deletion. No company/test database remains.
[PG retirement](sap-b1-resource-expansion-20261210/temporary-postgres-retirement.json)
and [package cleanup](sap-b1-resource-expansion-20261210/temporary-package-cleanup.json)
record actual catalog/absence checks and free space.
The repository adds explicit profiles and preserves historical readers; nothing is
retired or superseded silently and no temporary dual-write path is introduced.
