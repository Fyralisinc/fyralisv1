# Use the complete Investigation catalog for host review

2026-09-29. V21 completed batch 103, then stopped at batch 104 after one
model call. Its first-call Investigation catalog was complete, but the host's
scoped lookup for a proposed opening used the 20-item default page. The
authorized open backlog was 27 entries, so the scoped result had a next page
and `_complete_investigation_review_ids` raised
`investigation_catalog_changed` before admission. All 12 routes remain
pending. This is a host pagination mismatch, not a semantic repair request.

## Smallest correction

When a complete first-call catalog permits deterministic review coverage,
request the existing 50-item maximum for the host's scoped lookup. A complete
catalog contains at most 50 items. Keep rejecting a next page or any ID that
was not in the first-call catalog. The model still chooses reuse or explains
novelty, and canonical admission reruns its checks.

## Lifecycle and gate

- Modify: host completion lookup payload and focused regression test.
- Supersede: the implicit 20-item default for this host completion lookup.
- Preserve: the model-facing lookup default, complete catalog cap, semantic
  choice, canonical checks, frozen batch membership, one-call stop rule,
  and V04–V21 bundles, databases and receipts.
- No schema, migration, public contract, configuration, persistence writer,
  compatibility path or deferred cleanup.

Gate: focused provider-free tests and lint, merge to local main, then replay
V21's saved first batch-104 proposal on an isolated V22 clone with provider
calls forbidden for that batch. Require exact 12/12 route publication before
advancing. Do not review answer quality.

## Superseding user direction

The user subsequently paused the run and requested systematic verification.
The batch-104 replay is now a provider-free qualification clone only. It does
not create V22 or advance live batches. Alpen and its heartbeat remain paused;
see the broader [verification plan](fyralis-v1-assimilation-state-verification-20260929.md).
