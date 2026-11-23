# Native Notion persistent live qualification

- Date: 2026-11-06
- Branch: `codex/native-ingestion-live-testing`
- Provider: Notion native API; no MCP source fallback
- Durable boundary: persistent PostgreSQL, Kafka and MinIO
- Model/Think calls: zero

## Requirement and affected paths

The required path was credential-visible native discovery through governed acquisition, exact V3
raw custody, durable replay and the existing sole canonical Evidence writer. The pre-live runtime
violated that requirement in several concrete places: discovery discarded data sources; official
HTTPS was rejected by provider-free configuration checks; one ambiguous provider 404 aborted the
source; provider-volatile response fields broke same-revision fences; empty/non-text provider
objects stopped replay; data-source schema custody rejected its own replay; and aggregate replay
could not isolate unqualified row-property semantics.

The affected producer/consumer inventory was:

| Boundary | Active path and correction |
| --- | --- |
| Discovery and authority | `notion/discovery.py` now retains pages and data sources from exhausted bounded Search; `types.py` carries both typed sets. Search remains selection evidence, not workspace completeness or deletion authority. |
| Governed reads | `notion/governed.py` admits only exact official HTTPS or existing literal loopback HTTP, raises a typed ambiguous-inaccessibility result, and lets the runner disable the exact scheduled resource without inferring deletion. |
| Staging and durable recovery | `app/notion_ingestion.py`, `notion/replay.py` and `notion_aggregate_worker.py` reconstruct exact V3 custody, include data-source schema facts, convert incomplete block windows to not-ready, and make empty or unqualified rows non-projecting instead of aborting qualified siblings. |
| Revision fences | `notion/inventory.py` and `notion/data_source_inventory.py` ignore only top-level provider `request_id` and hosted `cover`/`icon` URL-expiry volatility. Same-revision semantic changes remain rejected. |
| Canonical adaptation | `notion_documents.py` treats images and breadcrumbs as non-text, renders child databases, rejects unsupported content, and keeps relation/formula rows out of Evidence pending their stronger completeness proof. |
| Publication and reads | Existing aggregate composition, document projection and sole Evidence writer remain authoritative; no second writer, source MCP fallback, model route or UI path was added. |

## Replacement and lifecycle accounting

- Added: typed data-source discovery, typed ambiguous-inaccessibility and unsupported-property
  outcomes, two live qualification runners, focused regressions, and content-safe receipts/report.
- Modified: native discovery, governed client/worker, page and data-source inventory fences, V3
  replay, document adapters and aggregate ingestion wiring.
- Superseded: page-only Search projection, loopback-only governed origin validation, whole-source
  failure on one inaccessible resource, byte-equality fences over known provider volatility, and
  whole-data-source failure for one unqualified row.
- Retired/deleted: no schema, migration, raw receipt, failed-run bundle or historical evidence was
  removed. No compatibility flag or dual writer was introduced.
- Preserved: exact raw bytes and digests, authorization checks, semantic conflict rejection,
  incomplete-window rejection, publication rejection, historical migrations and both persistent
  databases.
- Schemas/configuration: no new application schema or runtime policy. The main database retained its
  historical migration drift; only repository migrations `objects/007_identity_discovery.sql`,
  `008_identity_alias_support.sql` and `009_identity_reference_support.sql` were applied with their
  repository checksums so the existing canonical writer could execute. Unrelated migrations were
  not replayed or replaced.
- Deferred cleanup: none newly authorized. The preserved interrupted database is evidence, not the
  canonical target; its later removal requires a separate explicit cleanup decision.

## Executed proof

Bounded native Search exhausted successfully and returned 119 pages plus 12 data sources. Its
content-safe workspace identity digest is
`34cd9a9bed0cd6ac41ef27e7f0f9af99c86423b9b5e30f8589304ef15060a666`; the canonical inventory
digest is `dc09b165dc499777ebe4cd7388589bff7a291ab4f1310a6b751c502ed9660a16`.

The completed main-database acquisition phases captured 378 page responses with six ambiguous
inaccessibility responses, 586 data-source responses, then 379 page and 586 data-source responses
on reconciliation with no additional inaccessible response. Across retained main-database runs,
2,601 complete V3 custody receipts remain durable. Twelve exact page resource schedules are disabled
and represented only by the digest in the receipt; no absence or deletion was inferred.

Replay from Kafka earliest completed over all retained target deliveries:

- 2,601 target deliveries processed;
- 124 projected document occurrences (including idempotent repeated triggers);
- 36 incomplete-window triggers held as not-ready;
- 2,101 non-terminal/non-route deliveries durably ignored; and
- 93 foreign-tenant deliveries skipped by the qualification consumer.

Canonical durable state in `fyralis` contains 49 active Notion document heads, 49 revisions, 75
sections and 75 Evidence items. The difference between 124 replay projections and 49 heads is
expected idempotent/repeated-trigger behavior, not 124 distinct documents. The interrupted
`fyralis_notion_live_20261106` database remains intact with 93 raw receipts, 236 scheduled resources
and zero Evidence items; it is not the canonical qualification database.

Scoped provider-free verification passed all 100 selected tests covering governed page/data-source
acquisition, discovery, inventories, V3 replay, document/data-source adapters and the aggregate
worker against persistent PostgreSQL. Scoped Ruff and mypy checks pass, and `git diff --check`
passes. The live aggregate receipt and database/topology receipts are in
`docs/reports/artifacts/native-ingestion-notion-live-20261106/`.

## Remaining gaps and claim boundary

This proves native current-response acquisition, persistent raw custody, deterministic replay and
canonical publication for the credential-visible bounded selection. It does not prove workspace
completeness, historical page versions, a Notion version-history API, deletion from absence,
webhook/event capture, live ACL changes, sustained polling, lower failure incidence or production
operation. Six observed ambiguous provider responses remain intentionally unresolved as access
versus existence.

Relation-backed paginated properties still require dependency enumeration plus current target
access before their rows may enter Evidence. Formula/rollup variants still require a qualified
completeness classifier. Those rows are explicitly non-projecting; qualified sibling rows continue.
No paid calls, allowance changes, runtime policy changes, model calls or production activation were
performed.

Shared `journey.md`, `decisions.md`, `todo.md` and `learnings.md` were deliberately not edited under
the parallel source-lane ownership contract. The integration owner must fold this source-local
closeout into the shared records.
