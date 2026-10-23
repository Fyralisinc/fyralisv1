# System soundness repair — 2026-09-21

## Result

Implemented the seven application-runtime repairs from the [structural audit](system-soundness-audit-20260921.md). The original audit and failed operational receipts are preserved. This is deterministic repair qualification on disposable PostgreSQL databases, not live semantic quality, throughput, deployment, or exhaustive proof of every possible state. Alpen remains paused; this work made no live model calls and applied no operational database migrations.

## Findings and repairs

| Finding | Implemented behavior | Focused evidence |
| --- | --- | --- |
| F1: inconsistent settlement and invalid retry transitions | Shared ingestion settles unfinished transport errors as retryable and host/preflight faults as failed. Continuing an unfinished frozen session archives the interrupted attempt and keeps its semantic run ID. A terminal semantic response requires explicit reassessment instead of relabelling old session bytes. | Transport interruption, saved-session continuation, bootstrap host overflow and existing checkpoint replay tests. |
| F2: effects escape a failed finalization | Application composition supplies one explicit outer PostgreSQL transaction for investigation, State, Goal and terminal journal publication. Store operations use savepoints. Intentional Goal rejection can commit independent valid State and its rejection receipt. | Injected Goal write, journal completion and State conflict failures; rollback and recovery from saved model response without another call. |
| F3: partial results reported as success | Company receipts and status expose partial batches. Goal-rejected batches are excluded from semantic successes; canaries and subsequent frozen-prefix selection stop on them. | Rejected Goal with and without sibling State, status, receipt and canary checks. |
| F4: ownership checked too far from writes | Application store operations hold a matching, unexpired tenant-owner row lock. Final publication retains the lock through commit. Native callback threads inherit ownership context. A stale owner cannot publish or release a replacement owner's lease. | Expired-owner refusal plus shared identity/State and callback integration tests. |
| F5: validation after proposal freezing | Native stage/amend compiles and uses canonical runtime admission before freezing. Rejection leaves staging open; invalid amendment preserves the previous proposal and acknowledgments. Commit-time authorization/concurrency checks remain. | Real canonical unissued-handle rejection; native stage correction in the same session; immutable amendment regression. |
| F6: call allowance resets on resume | Each company-v1 transport call reserves one durable unit by tenant and frozen preflight digest before dispatch. A new process/provider/receipt filename cannot reset that allowance. Interrupted calls remain charged. | Multiple provider instances exhaust the same persisted allowance; unknown transport usage remains charged. |
| F7: layer violations | Application imports the public provider export, providers receive typed semantic host defects, and Learning uses the semantic Search result contract. | Architecture checker passes. |

## Lifecycle and consumers

Added `app/database_scope.py`, canonical staging regressions, database fault/continuation/accounting regressions, migration `workflow_assimilation/007_recovery_accounting.sql`, and versioned repair artifacts. Migration007 creates interruption history and per-preflight physical-call reservations; both have demonstrated persistence requirements. It must be applied through the existing migration runner before using the updated runtime on an operational database.

Modified application composition, both batch ingestion paths, shared sessions, native provider/review callbacks, semantic finalization, company source receipts/status/CLI and related tests. Removed the redundant externally supplied session-store argument from `SharedIdentityBatchRunner`; all active source, script and test callers now use the runner's application-scoped store. No ignored session dependency remains.

Superseded invocation-only company accounting, application-level independent finalization commits, late-only native proposal validation, and success predicates that ignore rejected Goal groups. Removed direct architecture-violating imports. Learning's completed-batch scheduling cadence remains a scheduling measure, not a semantic-success metric. Historical artifact runtime snapshots, migrations, receipts and failed databases remain untouched.

No new feature flag, scheduler, deployment configuration, frontend contract, or automatic historical repair was introduced. Optional fields preserve readability of old receipts: absent partial/reservation counts mean unknown historical values. State/native prompt contracts are now v92/v93; old preflights cannot be used as if they described this contract. Any later live run requires a newly frozen preflight.

## Verification and limits

See [verification artifacts](../../artifacts/system-soundness-repair-20260921/results.json) for final commands/results and file hashes. The final gates pass **187 distinct tests** (144 core cases and 58 adjacent/native cases, with 15 overlapping cases). All pass without skips. The expanded gate covers the constructor cleanup, native staging and adjacent shared-source callers, including nine Goal-lookup transaction cases. Architecture, contract snapshot, focused typing and Ruff checks are recorded separately.

Atomic publication is wired by the authoritative `compose_runtime` application path. Bare `SemanticLoop` component constructions keep an injectable transaction boundary and must explicitly provide one for multi-store atomicity; historical component fixtures are not proof of operational composition. No store API claims standalone cross-store transactions.

The pre-existing direct joint-terminal protocol remains supported for non-validating component/custom providers and historical recovery tests. Those fixtures now explicitly declare that capability boundary; they do not qualify the current native path. Current native composition mandates canonical staging and requires identity acceptance before staging State, within one model session. Its prompt no longer advertises the incompatible joint-terminal shortcut. This is a retained component protocol, not a temporary production feature flag.

The durable allowance caps physical CLI invocations per frozen preflight, not individual internal provider turns or input tokens. It does not retroactively charge historical preflight spending. Ownership fencing adds a short separate lock connection per operation to preserve Retrieval's read-only isolation; overhead has not been benchmarked. No connection or lease lock is held across the entire model call.

Tests cannot establish live model quality or crash safety under every network/process failure. The next qualification is an isolated migrated clone, a fresh frozen preflight and a bounded live recovery check; the original Alpen run has not been resumed. No claim is made that the historical missing understanding has already been recovered.

## Failed approaches preserved

The first transaction wrapper lacked an explicit outer transaction, allowing a nested store transaction to commit; fault tests caught it. The corrected wrapper opens the outer transaction before lending the connection. Checking ownership on Retrieval's own connection also violated its requirement to select read-only isolation before any query; a separate short-lived lock connection now preserves that contract. One partial-Goal test fixture used a string where compilation expects an enum; correcting the fixture reproduced the intended partial result. The expanded adjacent gate also exposed stale scripted-review helpers and contradictory native prompt guidance about direct joint finalization. Current native guidance now requires identity application then canonical staging; legacy tests explicitly exercise their old protocol. The staging helper now returns a reviewed digest even for an already-settled draft. Intermediate failure logs are preserved alongside final proof and are not passing receipts.

## Records

Updated the repair plan, operational runbook, current context, journey, decisions and reusable learnings. No new work was agreed to be postponed, so `todo.md` is unchanged; already-open live recovery remains outside this deterministic repair. No memory files were edited.
