# SAP B1 database and DI API implementation tracking

Date: 2026-12-06. Integration owner: master. Branch `codex/fyralis-saurya`.
Execution base `1d257239`, containing required planning ancestor `116e7bde`.
Authority: the owner's December 6 execution directive and
[complete implementation plan](../../plans/sap-b1-database-di-api-ingestion-20261206.md).

## Current position

Phase 0 reconnaissance complete; A0 contract engineering begins after independent QA strategy
agreement and actual model verification. No adapter implementation or qualification is yet accepted.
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
| A0 | IN PROGRESS | Specialist 1 + native owner + master | ALT-01..03 | Closed interfaces, finite budgets, native binding and cold replay review |
| A1 | NOT STARTED | Specialist 2 + native owner | DB-01..03, CORE-01 | A0 accepted before reader implementation |
| A2 | NOT STARTED | Specialist 3 + native owner | DI-01..03, CORE-01 | Proven SQL Items path, bounded helper/fake backend |
| A3 | NOT STARTED | Specialist 4 | CORE-02..05 | Both paths and independent QA |
| A4 ENGINE | BLOCKED | Specialists 2/3 | DB-04 | No supplied authorized SQL Server/HANA instance/driver |
| A4 SDK | BLOCKED | Specialist 3 | DI-04 | Linux; no Windows/DI SDK/licensed B1 test company |
| A5 | NOT STARTED | Specialist 5 | MAP-01..03 | Items core and explicit projection/cutover review |
| A6 | NOT STARTED | Specialist 6 | OPS-01/03; OPS-02 conditional | Proven runtime; .NET SDK absent initially but installable engineering dependency |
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
