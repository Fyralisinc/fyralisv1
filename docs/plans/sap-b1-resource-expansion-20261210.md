# SAP B1 bounded resource expansion — 2026-12-10

The requested requirement is end-to-end read-only ingestion of richer SAP B1
records and the collections, dispatch, purchasing, inventory, production, finance,
pricing, people/service and supporting-document families. The existing four-resource
registration and fixed V2 projection cannot satisfy that requirement.

## Lifecycle and affected paths

Add a reviewed resource/key catalog, explicit expanded fixed-projection V3 profiles,
bounded Service Layer linked-attachment reads, and independent offline witnesses.
Modify configuration admission, native acquisition/retained decoding, raw
normalization, Evidence authority/validation, gateway SourcePort registration,
coverage and method cutover composition. Reuse the existing sole canonical writer,
encrypted raw custody, generation/resource authority and authorized original reads.
Preserve historical Service Layer, database V1 and database/DI V2 formats, raw replay,
schema manifests and tests. No migrations, grants, scheduler, writebacks, source
activation, new persistence owner or dependency upgrade are planned. Nothing is
retired by adding the new explicit profiles; historical formats have durable replay
consumers and remain supported rather than becoming temporary dual writers.

Workers own disjoint Service Layer/catalog and expanded fixed-reader modules; the
integration owner owns shared wiring and records. Exact SAP names, composite keys
and service-only interfaces must be explicit. A family without a safe collection or
reviewed native projection must return a named unsupported condition, never be
advertised as equivalent. Metadata-only attachments do not satisfy content retrieval.

## Proof boundary

Use scoped provider-free tests for native keys, rich fields/children, fixed-query
bindings, raw decode/replay, canonical adaptation, fresh authority, bounded
attachments and gateway/composition/coverage consumers. Preserve meaningful existing
V1/V2 assertions. Run consolidation checks before any affected consolidation gate.
Record exact executed commands and per-method support in the closeout report.
No live SAP, actual SQL Server/HANA, Windows SDK/company, model/paid call, production
operation or resumption of a paused run is authorized by this offline implementation.

## Closeout

The named offline implementation and scoped gates are complete. Exact per-resource,
field/method and failure/correction evidence is in the
[implementation report](../reports/sap-b1-resource-expansion-20261210.md).
Historical formats remain supported; actual SAP/engine/SDK/company/production and
held work were not activated. No migrations or new persistence owners were needed.
