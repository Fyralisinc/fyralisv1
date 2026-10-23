# Learning host bookkeeping and completed-result authorization

User authorized implementation on 2026-10-10. The final-runtime Alpen pair exposed two
mechanical requirements: delivered novelty candidates should not need manual ID copying;
a completed result remains readable after a legitimate Goal revision while its original
dependencies remain authorized today. Delivery does not establish semantic review or equivalence.

Status: implemented and provider-free qualified, including original saved Alpen early/later
result replay in both targets with zero provider attempts and exact118-table roots. See the
[executed proof and remaining gaps](../reports/learning-host-bookkeeping-replay-20261010.md).

## Smallest change and lifecycle

- Add a shared ID-union helper and durable, question-specific lookup delivery receipts in the
  existing Learning conversation JSON. Attach only delivered candidates for the submitted
  question/resolution; preserve explicit invalid IDs so canonical admission still rejects them.
- Modify native lookup/submission, standalone inquiry-review correction, and the existing
  Assimilation complete-catalog helper. Keep novelty explanations and explicit reuse decisions
  model-owned. Canonical preflight and transactional publication rerun authorized lookup.
- Add exact-version authorized reads to the existing Goal store and completed-context
  authorization to its composed Learning reader. Modify completed frontier, seed and whole-pass
  reads; ongoing research, paused resumption, pending publication and correction keep freshness.
- Preserve all current Evidence/Object/feedback grants, request digests, authority checks,
  budgets, pauses, inquiry capacity and semantic State-admission policy. Preserve historical
  migrations, failures, frozen runtimes and receipts.
- Retire manual coverage copying as a requirement for candidates delivered through these
  host-owned paths. Keep the existing optional reviewed-ID wire field for explicit references;
  it remains checked, and is not a temporary dual-write or compatibility subsystem.
- No database schema, migration, configuration, dependency, worker or budget change. Empty new
  receipt fields are omitted so old saved requests retain their digests. No new framework or flag.
- Add focused shared/native/Goal tests and a versioned provider-free report. Update current,
  journey, decisions and reusable learnings. TODO changes only for an explicitly changed status.

## Affected paths and proof

Issuance: native per-question scoped lookup and standalone exact repair candidates; Assimilation
complete initial catalog. Decoding: existing native provider handles and Learning response schema.
Storage/recovery: issued conversation context/digest, checkpoint and acknowledged raw response.
Publication: `_new_inquiry_effect`, canonical `validate_opening` and `apply_effects`.
Goal reads: `PostgresGoalStore`, `GoalLearningReader`, composed scientific loop; native worker
continues using that loop. Completed reads use exact frozen Goal versions and today's support
permissions; freshness remains on every path that can do new work.

Execute provider-free original-error correction through native tools and canonical publication,
including missing pages, wrong lookup/question, invalid explicit IDs, distinct/reuse semantics,
and durable resumption. Execute actual Goal revision followed by fresh completed replay with zero
model calls/writes, plus source/feedback/principal revocation and stale ongoing-work controls.
Run affected existing native MCP, inquiry repair, pending-publication and worker scopes. These
prove mechanical interaction, not improved live-model quality or production operation. No new
paid calls, original Alpen writes or paused-run continuation are authorized by this plan.
