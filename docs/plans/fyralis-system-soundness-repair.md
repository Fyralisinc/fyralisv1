# System soundness repair

Authorized 2026-09-21: fix F1–F7 in the system soundness audit. Keep operational Alpen paused;
preserve all databases, failed receipts and unrelated checkout changes. No live calls are required
for the deterministic repair gates.

## Lifecycle before implementation

- Add focused failure/publication/ownership/review/accounting regressions and a repair receipt.
- Modify existing runtime composition, shared coordinator, provider callback boundary, company
  receipt/status consumers and budget accounting. A scoped PostgreSQL connection boundary is
  justified only for atomic finalization and transactional ownership fencing, not a general ORM.
- Supersede separate finalization commits in the application composition and invocation-only
  accounting where a frozen company preflight declares a total call ceiling.
- Retire provider-to-retrieval imports and success predicates that ignore rejected Goal groups.
- Preserve intentional State success with a rejected Goal, exact historical replay, original
  migrations, old receipts, independent Evidence/identity checkpoints and existing product contracts.
- No feature flags, dual truth stores, new scheduler, model downgrade or deployment changes.
- Schema/migration changes only if a focused core gate demonstrates necessity. Contract snapshots
  change for actual public fields/signatures; configuration retains current defaults unless stated.
- Update current/journey at closeout; decisions record publication and ownership semantics;
  learnings record reusable guardrails; todo only records actual remaining qualification.

## Gates

1. Restore architecture boundaries and reproduce failures in disposable databases.
2. Make finalization atomic across canonical effects and its journal receipt, while preserving
   explicitly rejected independent Goal operations. Fault before/after each publication seam.
3. Fence shared execution and settle recoverable failures with explicit same-attempt continuation;
   never relabel an old frozen session as a new semantic attempt.
4. Run canonical deterministic admission before freezing native proposals; keep commit-time access
   and concurrency validation. Return actionable errors without publishing.
5. Expose partial Goal rejection and enforce durable preflight call reservations across resumes.
6. Run focused integration, provider, contract, typing and architecture checks; report any remaining
   live-quality boundary explicitly. Do not resume the original run as part of this repair.

## Implemented closeout — 2026-09-21

All seven repair paths implemented; see [report](../reports/system-soundness-repair-20260921.md) for consumer inventory, verification and limits. Migration007 is now required: tests demonstrated both preservation of interrupted attempt history and reservations surviving provider recreation. Removed redundant shared-runner session injection across active source/script/test callers; no compatibility path retained. Prompt contracts advance to v92/v93; preserved old receipts remain readable but need a new preflight for execution. Original Alpen remains paused and unmodified. No live quality or throughput claim.
