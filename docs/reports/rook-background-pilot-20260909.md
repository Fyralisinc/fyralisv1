# Independent Learning merge and Rook pilot — 2026-09-09

Merged `codex/background-learning-five-batches` (`1eaf0d1b`) into
`codex/rook-demo-known-identities` at `501871c6`. Preserved the prior dirty demo source in
`3193b2d9` and a premerge archive. Main and historical databases/receipts remain unchanged.

## Live result

The fresh fixed-identity pilot completed all 18 records through July 3 and all three scheduled
questions. One completed Assimilation batch produced 23 observed State entries and one open
Investigation. Five model calls: initial Assimilation, one semantic repair, and three QA calls.
Four embedding requests. All three QA replays were call-free. No provider timeout or runtime
failure occurred; the frozen runtime digest remained unchanged.

Receipt directory: `artifacts/evaluation/rook-downstream-v1/live-1e153c987846/`.
Database: `fyralis_rook_downstream_d924f566cd5c`; a checkpoint dump is retained in the directory.

A separate process called the actual independent worker with the same tenant, principal and
compartments and a guard that rejects any Learning execution. Result: `not_due`, one completed
batch, zero Learning jobs and zero model calls. This is the expected five-batch behavior, not a
completed Learning synthesis. This small pilot does not prove live concurrent synthesis or
stale-publication handling; those paths have database-backed component/concurrency tests.

## Semantic review against the 18 source records

| Area | Finding |
| --- | --- |
| Q001: Juniper delivery and responsibility | Main answer is correct: isolated shadow pilot, conditional July 24, distinct engineering/product/customer/architecture roles, and Tomas only proposed for rollback. It omits supporting dependency responsibilities and the explicit captured-workload qualifier beside p99; State retains that qualifier. |
| Q002: the two Alexes | Correctly distinguishes Chen from Morgan and assigns Harbor engineering versus Relay SDK/Tidal work. Fixed bindings mean this is QA proof, not automatic identity-resolution proof. |
| Q003: deletion answer | Correctly says no complete answer exists; no duration invented. Separates preventing future replay selection from unresolved cache/backup deletion. |
| Deletion State | Retained under Harbor, with Grace's unanswered customer question, Mei's limited capability and the missing backup policy. An open Investigation preserves the outstanding need. |
| Tidal State | Retained under Relay: empty-page cursor reuse when has_more=true, In Progress, Alex Morgan, SDK-only scope, preserved example and Bea's review. |
| Numbers and uncertainty | State retains p99 below 250 ms on the agreed captured workload, freshness below 2 seconds, zero duplicates in the agreed restart sequence, conditional July 24, Alex Chen's planned August 10–21 leave, and Cedar's two protected research days. |

The three main QA conclusions are correct on manual source review. This is not a statistical
quality score or exhaustive coverage proof. All QA used available bootstrap context and made zero
Search calls; this is a fixed-identity downstream pilot, not full source-to-recovery qualification.

## Remaining semantic gaps, not hidden by runtime completion

1. **A company policy was explicitly withdrawn.** N003 says helping another team's ticket does
   not change its delivery owner and staffing changes should be written. The first response
   proposed this under Rook Systems. Validation reported
   `object_state_entry_basis_not_bound_to_target[add_1]`; repair withdrew the ADD because N003's
   issued Evidence was not bound to Rook Systems. The company Object existed, but its presence
   alone did not authorize this Assimilation basis. Preserving company fallback in the independent
   Learning worker does not repair this separate Assimilation admission boundary. The source is
   still stored; the policy has no active State entry in this pilot.
2. **Independent-question decomposition remains uneven.** Harbor's engineering, scope, customer,
   sponsor and rollback roles have separate questions. Anchor still combines delivery and storage
   review, Relay combines SDK/examples/customer checks, and Loom combines research/experiments/
   integration/evaluation. Those are independently changing variables. This first batch proves
   neither safe future revision nor resolution of the deferred legacy scope/modality failure.
3. **Some useful source meaning is absent from State.** Examples include the standup-not-attendance
   guidance and the distinction between source-read and published-checkpoint offsets. Evidence
   remains available. Absence from compact State is not equivalent to Evidence loss, but it limits
   claims of a fully rich representation.

The built-in repair retained Harbor, Anchor and Relay entries after making the target explicit in
statements. It did not require a code patch or run restart. The company-policy withdrawal is a
separate material coverage loss and is preserved in the original physical responses.

## Merge integration and validation

Removed the demo's inline Learning preparation/drain and its per-ingestion Learning cap. Retained
the explicit historical synchronous assay as `run_learning_checkpoint`; production ingestion no
longer calls it. The separate worker uses five committed batches, no short-tail flush. Added the
worker CLI company fallback option and durable fallback on newly claimed jobs; restart reuses the
stored value. Both historical 034 migrations remain unchanged; 035 adds the fallback field.
No source fixtures or failed historical receipts were rewritten. No new identity-resolution work.

Integration checks: 43 initial focused tests passed; 44 final focused tests passed (overlapping,
not 87 distinct tests). Migration apply/replay covers 63 migrations. Architecture, changed-file
lint/format, public API snapshot and mypy over 139 source files pass. No broad suite rerun or claim
that all historical test failures are resolved. Logs and backups are under
`artifacts/evaluation/rook-background-merge-v1/`.

The user explicitly deferred legacy broad-State scope/modality repair. No further prompt tuning,
new admission rule or automatic reorganization was introduced during the pilot. The next demo
stage remains the 78-record checkpoint; the full 238-record/two-month run has not been started.
