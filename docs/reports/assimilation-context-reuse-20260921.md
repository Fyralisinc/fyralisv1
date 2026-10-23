# Assimilation context reuse — 2026-09-21

Repeated shared-conversation calls no longer rerun bootstrap candidate retrieval/ranking for an
unchanged frozen snapshot. The session reuses its initial ContextBundle; accepting identity changes
invalidates it through snapshot equality. The next request rebuilds the selection once.

Every reuse calls the existing Retrieval.expose path, revalidating the principal, snapshot/document
entitlements and exact Evidence/Object/Proposition members. Authorization is not cached. State
previews, Goal lookups, Search execution and prior Search hydration remain on their existing paths;
Search additions are included when constructing each request. Restart builds a new in-memory cache.
Atomic publication and its validation remain unchanged.

## Evidence

26 focused PostgreSQL batch/readiness tests pass. New coverage proves one initial selection across
repeated reads, a second selection after accepted identities, stable repeated turn content, and
actual document entitlement revocation blocking a cached read. Existing tests exercise Search both
before and after identity, recovery, publication and zero-call replay. Architecture, contracts, Ruff
and focused mypy pass. Receipts: `artifacts/assimilation-context-reuse-20260921/`.

This proves elimination of repeated ranking on the tested application path, not a measured live
model latency gain. No model calls, original Alpen changes or operational migrations were made.
Exact-member reauthorization and State preview still perform database reads intentionally.

## Lifecycle

Added one private process-local ContextBundle field and two focused tests. Modified only shared
batch initialization/request construction and documentation. Retired repeated bootstrap selection
for unchanged snapshots and the duplicate initial selection. No new API, abstraction, schema,
migration, configuration, persistence, compatibility branch or background worker. Preserve prior
failed databases/receipts and all current authorization/publication paths. No superseded public
contract remains. Current/journey/decisions/learnings updated; TODO unchanged because no new
explicit deferral was agreed. Broader model-context and transport optimization is not claimed.
