# SAP B1 database and DI API implementation tracking

Date: 2026-12-06. Integration owner: master. Branch `codex/fyralis-saurya`.
Execution base `1d257239`, containing required planning ancestor `116e7bde`.
Authority: the owner's December 6 execution directive and
[complete implementation plan](../../plans/sap-b1-database-di-api-ingestion-20261206.md).

## Current position

A0 raw/native binding and cold replay passed earlier independent review; later canonical profile
findings reopen final ALT-02/03 acceptance until A3 repair. SQL Server-shaped Items
has passed OFFLINE/native acceptance at `74051d49`: 32 fabricated records, five source pages,
ordinary authorized app reads, independent coverage correction and credential-free cold/broker replay.
The DI helper/native Items path also passed at `0c0beeea`; shared A3 security/recovery remains the
blocking final gate. All six specialists have been spawned progressively with verified actual configurations. Tester 1 has
independently passed 32 reader cases. Tester 2 and Lead reviewed DI security history and corrected
startup subsets; Tester 3 has reproduced the canonical defects and begun independent native QA.
The nested fake-helper trace undercount was corrected before the A2 freeze.

Preserve Service Layer V1, historical SQL, native guards, CI skip, held 3.507275s/2s ERP performance
work and all live/production/model/scheduling restrictions. The initial engineering exit is the
OFFLINE Items core through ordinary authorized application reads for both methods, with independent
QA and preserved Service Layer behavior. Wider packages remain explicitly tracked.

## Architecture and ownership

All methods feed existing native lease/attempt → raw V3 → encrypted object/confirmed broker →
normalizer → sole canonical Evidence → ordinary grounding/current authorization → issued app read.
Existing cursor handoff and durable receipts own recovery. Source type remains `sap_b1`.

| Boundary | Existing owner | Assigned change / file lock |
| --- | --- | --- |
| Method config/admission/extraction format | SAP types, partner onboarding | Specialist 1: new `alternate_types.py`, `extraction.py`, alternate onboarding and tests only; preserve V1 |
| SQL acquisition | No DB reader yet | Specialist 2: new `database.py` and focused tests; official optional drivers, fixed templates |
| DI acquisition | No DI reader/helper yet | Specialist 3: new `di_api.py`, bounded .NET helper and tests |
| Native custody/wiring | SAP acquisition/normalization/replay/coverage, ERP capture, ingestion adapter/capability, authority/sync | Specialist 4: existing shared owners only after reviewed A0 contract; no duplicate writers or storage |
| Field/child mapping | Current SAP record snapshots | Specialist 5: mapping/semantic fixtures after Items core passes; coordinates shared edits sequentially |
| Role/package selection | Existing SAP runtime and release bundle | Specialist 6: runtime/optional dependencies/installed artifact checks after proven core; no scheduler/VPN |
| Architecture, integration, exports, shared records | Master | Master reviews every shared boundary/diff; no concurrent ownership; commits/cherry-picks only after review |
| Independent test strategy/oracles | QA Lead and three testers | QA-only files/reports, separate worktree; acceptance independent of implementers |

Existing proof owners: acquisition PostgreSQL faults, authority/resource withdrawal, coverage and
independent controls; Service Layer protocol/normalization; `tests/e2e/test_sap_b1_backbone.py`
native topology plus `test_sap_b1_lab_verified_cycle.py` ordinary app consumer. The one-row
in-memory `canonical_fixture` alone cannot satisfy CORE-01. Preserve all meaningful old assertions.
New raw formats require explicit decoder, ingress, producer and replay registration: the current
normalizer/verifier are Service Layer-specific. Extend the exact owner, not a permissive bypass.

## Dependencies and package register

A0 → A1 SQL Items OFFLINE/native → A2 DI Items OFFLINE/native → A3 shared guarantees → available
ENGINE/SDK → A5 mapping → A6 packaging → A7 REAL. Native specialist may support the A0/A1 seam;
later A3 acceptance still requires both complete paths. A8/outbound-only mode remain conditional.

| Package | Status | Owner | Tests / acceptance | Blocker or next gate |
| --- | --- | --- | --- | --- |
| A0 | IN PROGRESS | Specialist 1 + native owner + master | ALT-01..03 | Earlier raw/native binding accepted; later canonical findings reopen final ALT-02/03 until A3 correction |
| A1 | OFFLINE QUALIFIED | Specialist 2 + native owner | DB-01..03, SQL CORE-01 | Master native run passed; independent reader QA passed, lead consolidation pending |
| A2 | OFFLINE QUALIFIED | Specialist 3 + native owner | DI-01..03, CORE-01 | Functional helper/native Items pass; shared canonical security and native fault QA remain blocking |
| A3 | IN PROGRESS | Specialist 4 + master + independent Tester 3 | CORE-02..05 | Canonical resource/typed-profile defects require repair; native fault/correction and preserved SL gate pending |
| A4 ENGINE | BLOCKED | Specialists 2/3 | DB-04 | No supplied authorized SQL Server/HANA instance/driver |
| A4 SDK | BLOCKED | Specialist 3 | DI-04 | Linux; no Windows/DI SDK/licensed B1 test company |
| A5 | NOT STARTED | Specialist 5 | MAP-01..03 | Items core and explicit projection/cutover review |
| A6 | NOT STARTED | Specialist 6 | OPS-01/03; OPS-02 conditional | Design inspected; proven two-method core before runtime changes |
| A7 | BLOCKED | Master + actual SAP/data owner | REAL-01..03 | No partner/company access or authorization |
| A8 | NOT STARTED | No assignment | Conditional separate requirement | No justified expansion |

## Infrastructure and initial risks

Host is Linux with Docker and PostgreSQL tooling. Default interpreter inspection found no pyodbc
or hdbcli; dotnet/sqlcmd/isql are absent. Actual engine/SDK/company access is not supplied. Public
official tooling can be installed locally with pinned provenance when needed for OFFLINE helper
builds; installing .NET does not create Windows/COM/SAP qualification. No real credentials are used.

| Risk | Control / owner |
| --- | --- |
| DB scope exceeds application visibility | Explicit row/field/company policy; approved fixed projections/views; native withdrawal; security + QA |
| New bytes accepted as OData | Closed method/authority-bound typed envelope and exact dispatcher; contracts + native owner |
| Different call budgets or hidden retries | Finite per-method trace/deadline bounds inside existing durable single slot; no restart reset |
| Mutable scans falsely called complete | Independently stable extract identity and controls; pending/unknown is never verified |
| Driver/COM precision or thread loss | Native type tags, Decimal, serialized owning COM thread and bounded helper termination |
| Richer current record truncated or source duplicated | Explicit successor generation and field/scope parity; no silent fallback/cutover |
| Unavailable infrastructure mislabeled | Separate OFFLINE/ENGINE/SDK/REAL receipts and qualification matrix |
| Temporary work lost or native fixtures contaminate | Persistent worktrees/proofs; exact source pins; isolated native broker topology and owned cleanup |

Phase completion updates, failures, executed commands and final acceptance will be appended here
and in the independent QA report. Current matrices are obligations, not passing test receipts.

## A0 component checkpoint

Integrated contracts `e4eaaad5`, exact cursor/typing correction `10cb0312`, public-owner binding
`02f6e636`. Specialist proof: final 38 new component cases pass. Earlier 33-new plus 51 unchanged
Service Layer cases passed before the final additional strict/cursor/HANA cases; these overlapping
counts are not one final aggregate. Master executed five public-readiness/contract snapshot cases,
strict mypy on three source files, scoped architecture/lint and four-file formatting: pass. Facade
retains the same 93 Ruff diagnostics, with exact rule/message/source-line multiplicities.
Native binding, registered cold normalization and independent QA remain the A0 exit; no reader
implementation is accepted yet. Original failures and corrective guardrails are retained.

An isolated official .NET SDK 10.0.404 archive (2026-11-10) was downloaded from Microsoft's release
metadata and verified against its published SHA512 before extraction outside Git. Private runtime
receipt: `.sap-b1-alt-runtime-20261206/dotnet-source.json` outside the repository. This enables
OFFLINE helper builds only. A separately owned empty PG17 cluster is running on loopback for scoped
native tests, with credentials in a mode0600 state file outside Git; no company data/copy is used.
Master owns final client/catalog checks and smart server stop. No ENGINE/SDK/REAL level has passed.

## A1 native checkpoint

Integrated fixed synthetic SQL Server/HANA dialect reader, optional pinned Linux ODBC18 factory,
pre-spawn credential validation and pre-import bridge pinning. SQL Server and HANA order keys by
explicit engine byte expressions, not Python lexical order. HANA actual client factory remains an
engineering gap; both actual engines remain unavailable. Six-column fabricated OITM is not a claim
about real B1 schema/patch compatibility or database grants.

Master executed `test_sqlserver_items_native_custody_coverage_app_and_credential_free_replay` at
`74051d49`: 1 passed, 0 skipped, 72.656s; all 4257 tracked runtime/test/deploy/migration source inputs
unchanged before/after. Independent literal canonical expectations include Unicode key ordering,
null/date/time and exact Decimal. Five reader pages produced 32 Evidence/source items and 32 ordinary
issued app reads, 0 Think/model consumption. An incorrect independent content control was rejected;
corrected controls completed with no new source/Evidence. Cold CLI replay (33 hashes) and broker
replay retained 32 stable Evidence with 64 delivery receipts. Existing TLS/KMS infrastructure
reported child exit 0 and owned resources retired. [Compact receipt](sql-items-native-receipt.json).

Native helper changes are narrow: exact allowed ingress set defaults to the original singleton;
alternate record-count decoder is injected explicitly; old Service Layer decoder remains default.
A fresh legacy Service Layer native regression and independent native/security QA remain required
before final acceptance. Original failures remain in private proof receipts, not relabeled passes.

## DI independent QA checkpoint

Reviewed/integrated DI reader and actual .NET fake helper with bounded framed IPC, exact managed
artifact/support pins, minimal child environment, fresh permits, owner-thread lost-IPC cleanup and
independent process watchdog. Original 36 implementation cases passed; later startup repair used
four affected checks. Master strict types/changed-file architecture/lint/format passed.
[Component receipt](di-helper-review-receipt.json) is historical component scope, not native acceptance.

Independent Tester 2's 44-case history was 43 pass / 1 meaningful startup failure. The known absent
COM backend had resolved credentials/launched before refusal. `1886a37a` statically returns
`di_profile_unsupported` before either side effect. The strengthened negative and corrected startup/
company subsets are separately retained; no final aggregate 44-pass run is claimed. Lead verified
unchanged AST bodies/parameters for the 43 historical passes, corrected the generator-versus-test
Python metadata ambiguity and reviewed explicit runtime-path portability. See
[Tester 2](tester2-di.md) and [Lead](qa-di-review.md).

Master subsequently found selected-key counts mislabeled as actual nested iterations. Native owner
retained a failing independent trace assertion against the old helper; 52 top-level operations stay
valid, while nested-work qualification is held for truthful candidate/lookup/property counters.
The explicit projection introduced for tracing must preserve prior extra/missing/duplicate-field
rejection. Actual COM remains unimplemented engineering, independently from absent Windows SDK.

## A2 native functional checkpoint

Master executed `test_di_api_items_native_helper_custody_coverage_app_and_credential_free_replay`
on `0c0beeea`: 1 passed / 0 skipped, 46.739s. All 4298 tracked source inputs and five binary/support
artifacts were unchanged before/after. Actual compiled .NET helper and `read_di_api_page` produced
five pages, 32 exact records, 52 top-level operations and the corrected nested-work trace. Native
TLS/KMS custody, canonical Evidence, grounding, 32 issued app originals, wrong-control rejection/
correction and credential-free cold/broker replay passed. Stable Evidence/source items remained32;
replay delivery receipts64; Think/outbox consumption0. Infrastructure child0 and owned retirementtrue.
[Compact receipt](di-items-native-receipt.json). This is OFFLINE, not actual COM or SDK qualification.

A3 begins now. Read-only probes found canonical resource and typed-profile gaps despite raw codec
containment. Final ALT-02/03/shared security acceptance is reopened until exact canonical guards,
zero-effect denials and explicit corrected Items successes pass independently. No production data
was involved. Preserve the actual historical A0 acceptance scope rather than relabeling its old proof.
One unaccepted early DI sanity artifact-pin file was overwritten; its script/log/traces and later
red proof survive, but complete original artifact-pin custody is not claimed. Final GREEN native
source/artifact pins above are complete and separate.
