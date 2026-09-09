# Rook retry from 167 with four semantic repairs

User explicitly requested retrying the earlier terminal 16-record batch after checkpoint167,
not continuing from the later183 checkpoint. The retry is running; completion is not yet proven.

Parent: artifacts/evaluation/rook-remaining-160-v1/run, database
fyralis_rook_remaining_80003289fb6a. New clone: fyralis_rook_retry167_5c20204e32.
Run: artifacts/evaluation/rook-retry167-repair4-v1/run. Exact cursor50, next ordinal168.
The clone already contains183 Evidence. Only batch98be8e241dbc336009e261ab8710afde and
its16 published outbox deliveries were reopened. Its original failed attempt/journal remain;
normal workflow recovery created attempt2, assimilation-batch:aec11d66245315f9ef25000d4e409fc4:2.
No completed batch was reopened. Parent and later continuation databases remain unchanged.

Lifecycle: add versioned evaluation prepare/launch/worker scripts and a run-local Corpus config
subclass exposing max_semantic_repairs=4. Modify only the clone's failed batch configuration digest,
status/outcome and corresponding outbox delivery status under explicit retry authorization.
Preserve exact membership/principal digests and all prior attempt journals. No src, schema,
migration, prompt, automatic identity, evaluator gold or production default changes. No deletions.
The config subclass is confined to this run; it is not a production compatibility path.
Harness hashes and explicit reauthorization details are stored alongside frozen configuration.
Independent Learning uses the previously repaired snapshot-alignment checkout.
Remaining mandatory caps152 model/450 embedding account for both prior continuation phases;
Learning caps114/235. Timeout retries remain bounded to two additional attempts per call.

Prelaunch checks verified original workflow config digest including composed embedding retrieval
version, exact16 membership,183 Evidence and cursor167. Live observation confirms attempt2 started
and reached its first provider call. This establishes restart wiring, not semantic success.

Failure explanation: the prior model repair received only call_2:invalid_object_state_update.
SemanticLoop catches ValueError at State admission and discards the exception detail. The repair
prompt was220245 characters with45 mandatory State review handles. One invalid Harbor call held
up atomic batch finalization. Four repairs increase opportunity; they do not repair missing
error specificity. The later object_state_basis_unavailable failure is a different pre-model
failure and must not be described as another timeout or the same semantic rejection.

## Stopped and investigated

User requested stop after repeated rejection. Stopped main5653, Learning5654, and matching detached
provider process group18831. Verified their exit. Saved run/stopped-checkpoint.dump. No provider
calls or State mutations were made for this investigation. The fourth physical request was interrupted;
its journal remains inflight, faithfully retaining the interrupted state for any separately authorized
recovery. This is not a normal terminal receipt and not repair-budget exhaustion.

Checkpoint remains167, with183 Evidence stored and zero State effects from retry attempt2.
Three model responses completed with the same rejection; fourth request was interrupted. There were
16 embedding requests in this retry phase. Learning remained not_due. No timeout caused these repairs.

### Concrete capacity failure

Recomputed the admission formula directly over the frozen model-visible Harbor entries and rejected
operations: sum of resulting statement lengths plus one separator per adjacent entry. Results:

| Proposal | Current characters | Proposed characters | Limit |
|---|---:|---:|---:|
| Original failed run, first response | 7614 | 8671 | 8000 |
| Retry, initial response | 7614 | 8445 | 8000 |
| Retry, first repair | 7614 | 8422 | 8000 |
| Retry, second repair | 7614 | 8328 | 8000 |

Each proposal results in16 entries. Current State leaves386 characters of headroom. The last complete
repair still exceeds the cap by328. Exact calculations are saved in capacity-investigation.json.
This deterministically demonstrates violation of the admission size condition, without a paid replay.
The historical generic receipt does not preserve the caught exception or its stack, so it cannot by
itself prove that no earlier ValueError was also possible. The repeated capacity violation is directly
established and is sufficient to reject each proposal.

### Root causes at different levels

1. Data growth: Harbor is a long-running project with accumulated independent questions. Its State
   was already95.2 percent of a fixed per-Object character allowance before this batch.
2. Contract mismatch: question decomposition permits independently maintained answers, but storage
   admission applies one aggregate8000-character limit across all of them. A modest update can fail
   because of unrelated retained entries. This is not the registry's Object-count limit.
3. Missing actionable feedback: admission.py1119-1125 raises ValueError with an explicit size message.
   runtime.py1361-1363 erases that reason and returns only invalid_object_state_update. The observed
   repair scopes contain neither budget nor actual size. The State-update instructions do not state
   the aggregate8000-character budget. Per-entry limits cannot communicate this aggregate constraint.
4. Atomic finalization: one invalid Harbor call prevents the candidate batch's State effects from
   being committed. Repair freezes other proposed operations, but no partial success is persisted.
5. Inefficient recovery: more attempts repeat large requests without knowing the failing constraint.
   The initial retry call took231.045 seconds. Raising repairs from1 to4 increased opportunity but
   did not address this deterministic constraint or its hidden diagnostic.

### Recommended repair, not implemented

First preserve a specific capacity error containing Object, current/proposed characters and limit;
expose the same aggregate budget with State context. Test an actual overflowing multi-entry update
and its repair feedback. Then make an explicit product decision on the per-Object storage cap:
compact presentation/context should not silently require discarding independently useful knowledge.
A larger cap alone postpones this boundary; dropping useful entries just to pass is not a quality fix.
Any cap change must audit admission, State/context types and persistence together. No validator,
prompt or cap was changed during this investigation, and no restart is authorized by this report.

The later183-record continuation's object_state_basis_unavailable remains a separate failure; this
investigation does not claim to resolve it. Decisions/TODO records need no new design decision or
agreed deferral because this turn stops and investigates; this report and journey record the result.
