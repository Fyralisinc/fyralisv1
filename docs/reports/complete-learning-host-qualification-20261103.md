# Complete Learning host acceptance — 2026-11-03

## Requirement

An improvement to a read/restore helper must not qualify the whole Learning operation. Require
the successful native operation through committed publication, result save and acknowledgment,
matched retained inputs/outcomes, complete host accounting and current authority/recovery proof.
The declared retained endpoint is the after1280fee/genesis target completed with its sibling
queued and its pass budget-paused, not the historical backlog completed.

## Affected paths and exact change

- `scripts/qualify_learning_saved_flow.py`: extend the existing frozen saved-model harness with
  complete native operation/commit/tool/ACK timing and independent provider-forbidden replay.
  Existing synthetic custody, failed-driver rejection and safe retirement remain. Its result
  explicitly says functional qualification, `performance_qualified:false`.
- `scripts/check_learning_host_qualification.py`: check pinned complete baseline/candidate/control
  evidence, exact workload/outcome parity, actual candidate runtime bytes, all six native stages,
  host attribution and runtime/workload-bound result/support, authorization, correction,
  fault/replay and work-bound proofs. Return nonzero for missing or failed evidence.
- `scripts/learning_host_qualification.json`:45s initial engineering host target and0.1s allowed
  unattributed overhead for this one retained operation. This does not change model deadlines,
  allowances or execution settings and is not a production SLO.
- `make test-learning-host-measurement` checks mechanics; `make qualify-learning-host` decides
  performance acceptance. The commands are deliberately separate. AGENTS.md names the latter
  as mandatory before a Learning runtime promotion can be described as performance-qualified.

There is no application algorithm, schema, migration, new runtime mode, cache or telemetry service.
Historical benchmarks, frozen images, failures and held ledgers remain. Existing functional
qualification is preserved; its use as whole-operation performance qualification is superseded.

## Executed proof and current result

The checker controls reject omitted publication/save/handoff, synthetic or rollback-only scope,
unattributed time, changed inputs/results, stale runtime or quality proof, modified receipts and
an over-budget complete operation despite faster helpers. The command's exit status is tested.
The fixed contract also pins the exact retained workload and expected effect: three matching
lightweight substitutes cannot qualify merely by carrying the Alpen scope label.19focused
checker cases pass. [Controls](../../artifacts/complete-learning-host-gate-20261103/checker-final-controls.log).

Both final frozen native cases pass through successful COMMITs and exact durable return/readback,
then an independently timed cold replay. Six existing controls preserve preflight, no-write replay,
failed-driver rejection after committed ACK and cold failure→explicit recovery. All16script and
26test assertions remain. These are tiny synthetic mechanics, not retained timing improvements.
[Native measurement and assertion proof](../../artifacts/learning-complete-operation-gate-20261103/instrumentation-preservation.json).
All six owned fixture databases are catalog-verified absent; no owned copy remains.
[Retirement and free space](../../artifacts/learning-complete-operation-gate-20261103/retirement-final.json).

The [retained010 import](../../artifacts/complete-learning-host-gate-20261103/retained-010-baseline.json)
pins51authorized source bodies/metadata, frozen profile/snapshot/catalog, nine logical actions,
actual implementation and native/review/replay receipts. Paging/retry work is recorded separately
so removing repeated delivery does not falsely change the logical workload. Import performs no
database/model call or effect replay.

The [acceptance input](../../artifacts/complete-learning-host-gate-20261103/qualification.json)
feeds the actual204.371s total/65.075s host run to the checker. It fails performance acceptance:
over45s, missing finer admission/handoff attribution and missing matched before/control and
candidate-bound comparison proofs. Existing bounded source/authorization/replay proofs are not
invalidated; they do not supply the missing complete performance comparison.

The actual mandatory Make command passed consolidation and then exited2 because the checker
returned1 with `performance_qualified:false`. Structural controls reject removal, renaming or
masking of that command.95preservation guarantees retain all94prior obligations/assertions.
[Actual command result](../../artifacts/complete-learning-host-gate-20261103/mandatory-performance-gate.log),
[preservation](../../artifacts/complete-learning-host-gate-20261103/preservation.json) and
[complete scoped closeout](../../artifacts/complete-learning-host-gate-20261103/proof.json).

## Remaining gaps

This change establishes the acceptance mechanism. It does not reduce latency or turn synthetic
fixture timing into retained-Alpen performance. Complete matched retained publication/save
measurements and an optimized candidate passing the gate remain outstanding. Committed or
ambiguous effects cannot be rerun to obtain them; the historical010run remains immutable.

Current source and any frozen/running runtime remain distinct. All five existing apps stay up;
the original/pilot company databases, model allowances, settings and later1255+pause are preserved.
No reviewer or new company copy. Full backlog→fresh Assimilation/Learning→Goal/Ask and sustained
production remain separate pilot gates.
