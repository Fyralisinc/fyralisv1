# Merged identity and embedding runtime refresh

Date: 2026-09-30. Frozen product commit: `7ae28898a94802c9a546d2f47b8e8b7f90d628f3`.

The source-scoped identity side change is merged. Prepared version03 combines it
with embedding State ranking and the latency changes. Alpen remains paused.

## Preparation and verification

- Bundle: `/Users/rachinkalakheti/fyralis-company-trial-alpen/embedding-preparation-20260930-03`.
- Ready DB: `fyralis_alpen_embedding_ready_20260930_03`; separate diagnostic probe uses `_probe_20260930_03`.
- Cloned the prior ready database, preserving all earlier failed and prepared bundles.
- Applied the existing identity migration to the new clones. Historical canonical
  row values match after excluding the new nullable key/subject columns.
- Actual SharedIdentityBatchRunner/native serialization reached a hard generation
  guard. All five identity action shapes use decision_key and subject, without
  mention, passage or occurrence fields.
- Zero assimilation calls and zero embedding calls; all required vectors were cached.
- Ready clone unchanged after migration, 118 completed prior batches, all 80 selected
  routes pending, 2,269 cached vectors. No worker launch or monitor resumption.
- Diagnostic probe changes only route claims and derived Goal-gap notices. It is
  not the database for the next live qualification.

The guarded preparation/serialization took **44.27 seconds**, with 171,792 prompt
characters and 51,958 local cl100k tokens. These are not provider-billed tokens or
complete batch latency. Earlier 58.89/6.89-second cold/warm context measurements
were from the embedding-only runtime and measure a different boundary.

[Refresh receipt](../../artifacts/merged-runtime-preparation-20260930/refresh-summary.json)
and [wire receipt](../../artifacts/merged-runtime-preparation-20260930/wire-preparation.json).

## Interactive explanation

Expanded the existing private “Inside the batch” Site: eight-stage example,
context-path map, interactive implementation-formula ranking demonstration,
source-key identity/citation contract, localized repair/recovery cases, memory/tools,
and separate mechanical/live proof boundaries. Example company facts and similarities
are illustrative; no saved model answers were reviewed. The Site remains a fixed
implementation explanation rather than a live monitor.

## Lifecycle and scope

Added version03 clones, frozen runtime and metadata-only receipts. Superseded the
version02 operational preparation as the next ready environment; preserved version02
and all historical bundles. Applied an existing schema migration only to new clones.
No product code, schema definition, worker, test contract, feature flag or temporary
compatibility path changed. No historical artifact was deleted. Current-position and
journey records were updated; decisions, learnings and TODO needed no new entry
because this is authorized preparation/documentation with no new behavioral decision
or newly agreed deferral. Live quality and sustained latency remain untested.
