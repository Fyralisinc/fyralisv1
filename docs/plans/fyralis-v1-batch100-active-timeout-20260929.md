# Batch 100: bounded deadline for an active native call

2026-09-29. V18 completed batches 89–99 with one model call each, zero repairs,
and exact route publication. Batch 100's first call reached the 600-second
absolute CLI deadline. The worker stopped, no proposal or usage report was
saved, and all 12 routes are retryable and unpublished. The last completed
Goal lookup was recorded at second 593, so the call was still making observable
progress seven seconds before the host killed it. The trace cannot establish
whether the remaining model time was inference, queueing, or transport delay.

The first-call prompt was 185,223 characters. Two Search calls took 48.2 and
47.3 seconds; the call completed eight model-visible tools in total. Nearby
successful batches took 227–448 provider seconds. This is a workload that can
outlast 600 seconds without showing a semantic or validator failure.

## Retry and gate

Clone V18's stopped database and frozen remaining membership into V19. Raise
only this qualification worker's absolute per-call deadline from 600 to 1,200
seconds. Keep the same model, high reasoning effort, native prompt and schema,
runtime code, Search limits, admission rules, and one-physical-call stop rule.
Do not reuse the partial CLI conversation or generate a repair call: no final
proposal was saved. A 1,200-second ceiling remains bounded and does not add
time to calls that complete earlier.

Verify the V18 worker is gone, the V18 database has no active sessions, and
batch 100 remains unpublished before cloning. Freeze V19's worker and runtime
hashes. Require one call and exact 12/12 publication for batch 100 before the
worker advances. If the retry reaches its deadline or asks for repair, stop and
investigate anew; do not silently extend it again.

## Lifecycle

- Add: isolated V19 worker, database and immutable run bundle; this plan and a
  mechanical closeout report.
- Modify: the V19 qualification deadline and current-position/journey records.
- Supersede: the 600-second deadline for future calls in this frozen
  qualification continuation only.
- Preserve: V04–V18 bundles, databases and receipts, frozen route membership,
  model quality settings, native request shape, all active runtime consumers,
  validator and publication behavior.
- No schema, migration, public API, persistence reader/writer, product
  configuration, feature flag or compatibility path changes. No cleanup is
  deferred. Existing production timeout settings are outside this run-scoped
  correction.

This gate establishes mechanical continuation, not semantic answer quality or
proof that every future batch fits the new ceiling. Do not inspect model
answers for this operational gate.

## Gate observation

V19's retry completed its first model call in 348 seconds, below the former
600-second deadline, so the longer ceiling was not exercised on this retry.
The host then rejected a source identity target that used a globally issued
Object handle for an already issued same-source candidate. The V19 worker
stopped before repair and published no routes. This is a separate reference
conversion defect; see the
[batch-100 identity plan](fyralis-v1-batch100-issued-object-identity-target-20260929.md).
After that correction, V20 replayed V19's saved proposal with zero provider
calls and exact 12/12 publication. The longer worker deadline was never
exercised by V19 or the provider-free replay; its benefit remains unproven.
