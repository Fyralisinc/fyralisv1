# Claim-fidelity v49: 500 requested, partial run stopped by related-State capacity

## Verdict

The requested 500-signal run did **not** complete. It ingested 300 signals and completed fourteen
width-20 batches: ordinals 1–260 and 281–300. The batch for 261–280 failed twice before calling
the model, and its built-in retry allowance was exhausted. Do not describe this as a successful
300-signal run, a contiguous successful 280-signal prefix, or a completed 500-signal qualification.

All fourteen physical LLM calls succeeded. Learning, Search, model repairs and provider failures
were zero. The stopping cause was a deterministic related-State loading limit, not timeout,
provider capacity, the 50-call ceiling or the 100,000-character prompt guard.

Runtime commit: `3bab7f9f83dd70c5a690af09f3ba7be77fc0e429` on `codex/recorded-run-demo`.
Run: `.demo-runs/claim-fidelity-500/live-20260903T011959Z`.
Preserved database: `fyralis_assimilation_500_c3bcb634791b`.
Started 2026-09-03 01:19:59 UTC; finished 01:31:44 UTC; wall time 704.876 seconds (11m45s).

## Confirmed stopping cause

`PostgresObjectLocalStateStore.load_referenced_active` in
`src/fyralis/semantic_loop/object_states.py:909` selects active State on other Objects when those
entries explicitly reference directly touched Objects. It accumulates entry count globally across
those related Objects and raises at more than sixteen entries (`:993`):

> referenced active State exceeds the sixteen-operation bound

The affected snapshot has 63 direct target Objects. Direct loading succeeds. Related lookup matches
25 entries across nine other Objects: three entries each on the eight cohort projects, plus one on
Vendor 3B4E36. Every such Object has at most three matched entries; this is a global context-count
failure, not a single Object exceeding its mutation-operation limit.

The new project statements repeatedly include Vendor BF83C1 as the review operator. That makes the
project conditions, historical ownership and approval durations reachable through the vendor in a
later batch, in addition to the separately retained operator relationships. More connected State
therefore exposed an existing capacity assumption in the related-entry loader.

`SemanticLoop.run` catches all `ObjectLocalStateConflict` during this loading phase and translates
the failure into `object_state_context_changed` (`src/fyralis/semantic_loop/runtime.py:368`). The
workflow treats that as retryable. Both attempts failed with zero semantic calls; the second becomes
`semantic_retry_limit_exhausted` at the workflow boundary. Waiting cannot fix this deterministic
capacity failure. It should not be diagnosed as evidence of concurrent writes or stale State merely
from the generic error name.

This was reproduced using the failed second attempt's saved retrieval snapshot and principal,
calling only `load` and `load_referenced_active` over a read-only PostgreSQL connection. No semantic
run, model call, transaction write, replay or retry was executed by the investigation. The separate
`inspect_run.py` and immutable `review-data-v1.json` in the run directory preserve the reconstruction.

## Why 300 were ingested when the failing batch covers 261–280

1. Batches 1–13 complete through signal 260 with thirteen successful calls.
2. Batch 14 (261–280) encounters the capacity error before its model call and becomes retryable.
3. The executor continues ingestion; batch 15 (281–300) completes with the fourteenth model call.
4. Batch 14's built-in second attempt encounters the same limit. The retry allowance is exhausted,
   and the executor stops at its next worker drain.

The cursor is 301, but a cursor describes ingestion progress, not proof every preceding batch
completed. Likewise, a `runtime_batch_trace` event with status `completed` records trace export,
not necessarily successful assimilation. The authoritative batch rows show fourteen complete and
one failed. Signals 301–500 were not ingested, and the 461–474 pollution boundary was not reached.

## Semantic results visible before the stop

The current snapshot contains 35 active entries across eleven Objects, from 35 ADD and eight REVISE
operations. Model outputs contain 215 KEEP decisions, no CLOSE and no SUPPORT. Every State version
is supported by the sixteen cohort records or ordinal 242; no other ingested record contributed
State. This does not prove appropriate no-change behavior for the unassimilated 261–280 batch.

Compared read-only with the earlier saved 500 run:

- **Operator coverage improved on these records.** All eight Vendor BF83C1 review-operation
  relationships are now retained under that vendor, with explicit source attribution. They remain
  active at the stopped snapshot. The previous run omitted all eight.
- **The specific flag-source overclaim is corrected in this sample.** Both E6D1BF approval status
  and immediate approval duration are now reports attributed to the LaunchDarkly description,
  rather than governing facts. No source rewriting or injected case-specific prompt instruction
  was used to get this result.
- **The eight cohort trajectories remain represented.** All eight approved/awaiting-deployment
  outcomes, exact wait durations and owner-at-entry conditions survive. New dimension labels
  explicitly distinguish entry-time ownership from current assignment.
- **Materiality remains imperfect.** Signal 242 still creates the vague coordination-boundary
  entry in addition to the two useful dependency predicates. Attribution makes its wording honest,
  but does not establish its usefulness.
- **Temporal and scope quality are not fully qualified.** Some entry-time statements still say
  "active release-readiness review", despite their explicitly historical question labels. Two
  monitoring-based owner answers remain unqualified and also embed the vendor-operation context.
  The corrected flag example alone does not prove claim-specific authority across every source or
  embedded qualifier. No independent historical correction, user question or retrieval recovery
  was exercised by this retained input.

These are observed sample-level improvements, not a complete semantic pass or a causal/statistical
proof of broad improvement. The input remains repetitive, known regression material. The separately
frozen v2 contrastive assay remains unrun; its questions are not satisfied by this scale attempt.

## Performance and preservation

| Measurement | Result |
| --- | ---: |
| Physical model calls | 14, all successful |
| Model latency total | 523.779 seconds |
| Median model latency | 35.491 seconds |
| Minimum / maximum model latency | 13.392 / 80.447 seconds |
| Rendered prompt minimum / maximum | 58,518 / 77,577 characters |
| Total wall time, including setup/export | 704.876 seconds |

No speedup claim: the earlier completed run had a different workload and a 21.784-second median.
The newer early calls write and review more relationships. This observation does not isolate all
causes of latency, and no timing or timeout setting was changed during the run.

The original retained input and its run-local copy match every recorded source digest. No runtime,
prompt or fixture changed during execution or diagnosis. Failed receipt self-digest, export and dump
digests were verified independently. The previous 500-run receipt remains byte-identical.

- Failed receipt file SHA-256:
  `df5043005c1998d9f8a80a9cb6544dedea0f3eb8a61622894d54bf6aa6862354`
- Read-only review SHA-256:
  `c442c74c4d2083b3613e1734644a40048f01ca24c054de9fefc0d3112f8ea3fa`
- Export SHA-256: `a0b9abc4c039249922ee997e97e018158f652a1099934dcc3f70e33f419ddd65`
- Database dump SHA-256: `511c4a84d959166394fbbc32f846919c8278bab67d73f7030c2d871acfb2d209`

## Next boundary

Repair related-State capacity handling and its error classification before another run. The
capacity decision must respect complete useful context and the actual request/operation budgets;
do not silently truncate entries, remove relationships to pass, or disguise a larger limit as a
semantic fix. This report does not implement that repair or authorize another attempt.

Only the already-tested implementation checkpoint and run/report artifacts were added. No database
or failed receipt was deleted, no UI was restarted, and no heavy tests or preliminary live assay
were run. The execution authorization was used for this one attempt; the stopped result is preserved.
Journey, learnings and TODO records were updated. Decisions did not need an update: no new
runtime design or capacity-repair choice was implemented or accepted during this run.
