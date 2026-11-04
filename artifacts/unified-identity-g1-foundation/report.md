# Shared identity conversation: durable foundation checkpoint

This is a partial G1 implementation on `codex/unified-identity-assimilation`, following G0 commit
`3b5d2a6c`. It is not a completed shared ingestion coordinator, live-model qualification or adoption.

## Implemented

- `IdentityService.prepare` freezes and reauthorizes the existing durable identity envelope without
  calling the identity model. Ordinary `resolve` now shares this preparation path.
- `apply_prepared` reloads the authoritative envelope, validates the proposal, and atomically commits
  the accepted output, canonical Objects, bindings and identity result. Invalid proposals leave the
  envelope usable. Replaying the same accepted output is idempotent; replacing it requires correction.
- `extend_prepared_context` accepts additional retrieved source IDs through the existing access,
  Evidence-cutoff, context-budget and registry-fence checks. It cannot extend an accepted decision.
  The future coordinator must pass only IDs actually exposed by its Search receipts.
- Identity acceptance records before/after Object and binding cutoffs in the existing identity
  receipt, under the existing registry lock. Reading this checkpoint checks the stored principal and
  support access. Historical receipts without that metadata cannot masquerade as resumable checkpoints.
- `SemanticLoop.conversation` exposes the actual journaled provider boundary. The caller can use its
  Search executor and refreshed turn, then submit a response into existing admission, repair and State
  persistence. Ordinary `run` drives that same execution path; there is no alternative State writer.
- Closing an unfinished conversation releases the lease while preserving the indeterminate attempt.
  Completed replay retains the existing call-free, lease-free behavior.

## Evidence

The new PostgreSQL controls exercise rejected proposal repair, atomic acceptance rollback, duplicate
acceptance, context extension/access, unrelated registry changes, held source routing, real State
commit/replay, interrupted continuation and protocol correction. One joint test creates Lantern through
actual identity storage, advances only the recorded Object/binding cutoffs, and writes Lantern State
through the actual runtime with zero provider launches. Evidence and semantic-history cutoffs stay fixed.

`core-complete.log` records nine passing final focused controls. The 260-test regression suite passes. `regressions-final.log` covers existing identity,
application composition/ingestion, semantic runtime, native Search and G0 provider controls. Type, lint,
architecture and public-contract results are adjacent. This is provider-free proof, not a live shared
session or complete production source-to-recovery proof.

The earlier `regressions.log` and `new-identity-initial.log` preserve a fixture failure: the initial joint
test source omitted its signal type, so the real runtime correctly requested semantic repair instead of
committing. The corrected fixture supplies a real catalog signal type. No validator was loosened.

## Still required before the live pilot

The ingestion coordinator must own the source route through final workflow acknowledgement; link its
identity receipt, Search receipts and semantic attempt generations; restore preidentity Search without
reranking; and build the postidentity State context before opening the semantic continuation. It must
verify checkpoint cutoffs against its frozen input, preserve accepted identity across retries, carry the
actual shared prompt/model provenance, and retain directory, revision and reconsideration behavior.

The runtime continuation removes the need to mutate an already-journaled request or introduce a fake
provider to feed the writer. It does not itself implement that outer coordinator. No live pilot, G2
comparison, batch integration, source-worker selection, main merge or default switch happened here.

## Lifecycle inventory

Added: preparation/checkpoint contracts and public continuation boundary, PostgreSQL controls and proof.
Changed: ordinary identity preparation and semantic provider invocation now share these boundaries;
identity receipt JSON gains commit-cutoff metadata; public exports and API snapshot are updated.
Preserved: existing model prompts, semantic/identity validators, Object kinds, standalone identity output
recovery, Search replay schema, trusted State writer, workflow defaults, historical migrations/receipts.
Removed: the separate inline provider invocation inside `_run_claimed`; `run` now drives its yielded
provider boundary. No historical data, runtime capability or compatibility protocol was deleted.
No migration/configuration/composition-selector change. Pending coordinator ownership remains with the
application integration; G1 recovery plus G2 and the Rook pilot are still the adoption/cleanup gates.
