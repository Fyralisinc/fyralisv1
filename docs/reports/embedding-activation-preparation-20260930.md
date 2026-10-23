# Alpen embedding activation preparation

## Scope and result

The user authorized steps 1 and 2: merge ranking to local main and prepare an
isolated embedding-enabled continuation. Batch 119 citation/repair work belongs
to the side task. No assimilation call, repair, answer review or worker launch.

Local main fast-forwarded to `99ccc5af`. Runtime source was copied and hash-checked
into `/Users/rachinkalakheti/fyralis-company-trial-alpen/embedding-preparation-20260930-02/runtime`.
The idle ready database is `fyralis_alpen_embedding_ready_20260930_02`, at completed
batch 118 with all 80 frozen routes for 119–123 pending. `prepare.make_application`
in that bundle injects the real State embedding adapter; its default assimilation
provider has a hard no-call guard.

## Measured checks

| Check | Result |
| --- | --- |
| Pending source texts scanned | 24,633 |
| Largest source | 20,337 characters / 4,849 cl100k tokens |
| Inputs above conservative 8,000-token ceiling | 0 |
| Cold initial State/context preparation | 58.89 seconds |
| Embedding calls during cold preparation | 38 requests, 2,269 texts, 24.24 seconds |
| Locally counted embedding input tokens | 318,120 |
| Warm identical preparation | 6.89 seconds; zero new embedding calls |
| Cold/warm context digest | Identical |
| Prepared State detail | 8 Objects, 13 selected entries |
| Actual native request rendering | Completed; generation blocked |
| Rendered prompt size | 174,629 characters; 52,906 local cl100k tokens |
| Complete cached wire-preparation path | 16.71 seconds |
| Assimilation calls / executed repairs | 0 / 0 |
| Ready-clone reusable vectors | 2,269, exact comparison with probe |

The previous V31 prompt was 555,155 characters. This is a descriptive comparison
across changed ranking/snapshots, not controlled quality or speedup proof. The warm
measurement includes discovery-result reuse for the same frozen snapshot; a new
snapshot may repeat discovery SQL despite warm vectors. No complete batch latency
or model-quality conclusion follows. The adapter does not expose billed usage/cost.

## Frozen-attempt boundary

The first no-call probe correctly rejected replaying an old batch under a different
retrieval fingerprint (`AssimilationEventConflict`). It made zero embedding calls
and remains preserved with its source/ready/probe databases.

In the second clone only, archived all 18 workflow rows for unpublished retryable
batch 119: one batch, one attempt, 14 members, one shared session and one interruption.
Verified no semantic run/commit exists for that attempt, then retired only these
cloned workflow rows so fresh configuration can be prepared. No original receipt,
proposal, database or frozen runtime was edited. The exact archive remains in the
bundle; all original V31 receipts remain available to the side repair task.

The actual shared-runner probe stopped after preparation, and a second cache-only
probe stopped at provider serialization. Their expected bookkeeping changed route
claims and appended 14 derived `goal_gap_changes` notices. The conservative all-table
probe comparison remains false in its original receipt; a separate difference
receipt identifies those two tables. Entity, State and Goal data stayed unchanged.
The idle ready clone received only the verified vector cache and retains exact
source canonical data and pending route statuses.

## Preservation and next boundary

Preserved V31, both preparation bundles and databases, all failed/saved proposals,
and the current side-task work. No product code change beyond the already-tested
ranking branch; no schema, migration, prompt, provider model, monitor or worker change.
The preflight environment alone gained tiktoken 0.14.0 for local size measurement.

Integrate the side task's fix into a new versioned runtime before a later authorized
qualification. The runtime prepared here intentionally remains pinned to `99ccc5af`.
There is no runnable background worker started by this change.

Receipts: [ready summary](../../artifacts/embedding-activation-20260930/ready-summary.json),
[preparation](../../artifacts/embedding-activation-20260930/preparation-summary.json),
[wire guard](../../artifacts/embedding-activation-20260930/wire-preparation.json),
[table differences](../../artifacts/embedding-activation-20260930/probe-table-differences.json).
