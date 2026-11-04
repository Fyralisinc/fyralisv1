# Checkpoint 183 failure investigation

Read-only database reproduction, 2026-09-09. Runtime code and stopped run unchanged; no provider calls or restart.

Failed batch: 35ee51ee073744ff898781196b8f8959; semantic run assimilation-batch:706516ccacc9463e819f936f4145654e:1. Records 184–188 (T034, S078, J033, S079, T035). Zero model calls and repairs for this batch.

The exact persisted Object-State context reproduces ObjectLocalStateConflict: referenced State basis exceeds the configured Evidence recall limit. The mandatory affected-State recall set contains 130 distinct Evidence IDs, exceeding MAX_REFERENCED_STATE_RECALL_EVIDENCE=100. Nine affected Objects contain 38 entries. Harbor contributes 85 IDs and Anchor 46, with overlap across owners.

All preceding discovered-history hydration calls succeeded when replayed read-only under the original frozen snapshot and worker principal. That stage selected 23 hits, omitted 107 under existing budgets, and accounted for 99,834 characters. The next mandatory recall helper raises on the 130-ID set before retrieval. A separate exact read-only hydration verified all 130 IDs remain authorized and readable, totaling 42,679 characters. This rules out missing Evidence, access denial and the separate 100,000-character recall bound as the immediate failure.

Underlying expansion: runtime.py's non-question State preparation repeatedly calls load_referenced_active through reached owner Objects until its frontier is empty. Direct people/project references can therefore reach cross-project State transitively. The recall helper collects every full-support Evidence ID of the resulting affected entries. This combines transitive relevance selection and exhaustive support recall with a hard count limit. Optional KEEP on direct entries does not bound this affected-State path.

The broad exception handler converts ObjectLocalStateConflict and RetrievalError to object_state_basis_unavailable and marks the outcome retryable, losing the deterministic budget diagnosis. Increasing model timeout or repair count cannot affect this pre-model failure; retrying unchanged selection repeats it.

Candidate repair, not implemented: keep relationship discovery, separate it from mandatory exhaustive basis loading, and select/hydrate context within an explicit budget. Do not silently omit Evidence while leaving corresponding entries mandatory to review. At minimum preserve the original limit/count diagnosis and avoid treating deterministic budget overflow as a transient retrieval failure. Merely raising the count would unblock this particular set but would retain the growth mechanism.

Evidence: probe.py and probe.txt in this directory; immutable failed batch and semantic journal in fyralis_rook_main167_d8308960d8. Previous records 168–183 completed on workflow attempt 2 with one semantic call and zero repairs, followed by two completed QA operations. Checkpoint remains 183/238.
