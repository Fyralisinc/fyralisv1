# Alpen recovery cycle audit

The user paused the run at V61 batch 153. This audit uses saved metadata and
provider-free tests; it does not restart the run or inspect semantic answer
quality. V61 completed batch 152 exactly (12/12). Batch 153 has 0 model calls,
0 repairs and all 12 routes pending.

## Measured critical path

Across V48–V61, 26 successful attempts consumed 2h58m09s, 14 unsuccessful
attempts consumed 1h37m25s, and the 13 failure-receipt-to-next-launch gaps
totaled 3h26m34s. These gaps include deliberate pauses and unattributed idle
time, not only engineering work. The approximately eight-hour window differs
from the side task's seven-hour sample. Receipt file mtimes provide historical
completion timestamps; copied/modified timestamps would invalidate this
measurement. Frozen membership agrees across all inspected manifests.

Batch 151 is the clearest example. V58's stop to V59's launch took 28m58s:
roughly five minutes until the next check, seven minutes diagnosing the scope
mismatch, four minutes to focused proof, seven minutes in gate/check work,
and six minutes recording/merging/preparing the clone. V59's stop to V60's
launch took another 18m26s. That included the newly exposed row-deletion
contract bug and about six minutes recovering from a disk-full clone failure.
These activity spans come from the saved task progress timestamps and are
approximate, not independently profiled CPU time. The localized review batch
itself took 33.2s, and the final replay batch took 22.7s.

## Changes

1. Preserve redacted embedding status through the State error boundary. Support
   explicit, bounded retries for recognized transient errors with every
   physical attempt observable and chargeable. V61's original status remains
   unknown; a successful same-input probe does not prove it was HTTP 429 or 5xx.
2. Run fast boundary regressions before typing/architecture/contracts and the
   remaining required assimilation tests. All stages stop at their first
   failure. Each test module appears once; no former gate module is removed.
   Embedding, configured-company State and metadata-report checks are added.
3. Fix a regression exposed by four tests: routing already loaded the configured
   company as a direct root, but did not create its structural selection signal,
   so its existing State vanished before the next decision. Reuse the existing
   direct-root selector for unassigned roots. A fifth test was stale: Search
   visibility alone must not grant write authority; explicit direct selection
   remains required. No authority check is weakened.
4. Add `scripts/alpen_recovery_timing.py` to produce the batch/gap report in one
   read-only command. It uses manifests and timing/failure metadata, checks
   frozen membership, never opens model responses, and does not touch databases.

The saved V59 review also passes the current local patcher against V58's saved
proposal in 0.04s: only the selected Object section is removed, and all sibling
Object, Goal and Investigation decisions remain equal. The DB was read-only;
full publication was not repeated. This is a cheap repair-boundary check, not a
replacement for the existing full validator or isolated continuation.

## Proof artifacts and activation

`/Users/rachinkalakheti/fyralis-company-trial-alpen/recovery-cycle-audit-20261001/`
contains `timeline.json`, `saved-review-replay.json` and gate logs. The first
ordered gate passed focused tests, then caught an invalid dependency import
before wider integration. Its failure is preserved; the redacted error now
lives in the permitted foundation boundary.

The transport's default remains one attempt. When the user resumes, configure
the next isolated worker for up to three embedding attempts and persist its
diagnostic events; charge every start event against the worker's existing
physical embedding budgets. Keep the one semantic-model call rule, exact
publication, paused/failed bundles and unchanged-data clone boundary. Check
free space before cloning. No new worker, database clone or live model call
was started by this audit. There is no measured live recovery speedup yet.

No schema, migration, cache model identity, semantic prompt or model changed.
Retired behavior: generic masking of safe provider errors, skipping configured
company roots during detail selection, and running static checks ahead of
focused gate regressions. No temporary compatibility path. TODO is unchanged
because no new work was explicitly deferred.

## Follow-through: exact worker, repeatable replay and recovery preparation

The repository now owns `scripts/alpen_worker.py` and
`scripts/alpen_recovery.py`. Future continuations use this tested worker rather
than another hand-edited copy. V61 and every historical worker remain unchanged.
The embedding transport is composed with three bounded attempts, counted and
charged individually before network I/O; its optional `qualification` dependency
now explicitly declares tiktoken. The first worker import test caught that missing
dependency before any live execution.

Worker tests exercise actual runtime composition, native response parsing,
identity acceptance and PostgreSQL route publication while substituting only
external inference. They also exercise provider timeout, constructor failure,
inexact publication, a rejected second call, replay input/hash mismatch, physical
embedding budget exhaustion and local-notification failure. The supervisor holds
a common worker lock, forwards stop signals, and reports an unexpected child exit.
Local macOS notification delivery is best effort; OS presentation is not live-tested.

The recovery CLI reports the failing host phase/tool, preserved error, exact repair
indices/paths when available, spent calls and saved responses. It never asserts a
saved response is valid merely because it exists. A blocked request is retained
before the call guard raises. `prepare` checks committed runtime/proof hashes,
active workers, disk space and exact contiguous frozen route status, then creates
an unchanged-data clone without launching it. A durable draft can use existing
runtime recovery; otherwise a saved raw response requires explicit replay
selection. The worker permits raw replay only for the identical stage, prompt and
schema and an unchanged response hash. Any changed context stops for investigation.
`launch` is separate and rechecks publication/runtime state. Failed preparation
preserves partial artifacts rather than deleting evidence. Disposable test clones
prove preparation without touching any Alpen database.

A reusable saved-repair suite checks hashes and applies local edits against an
independently recorded expected proposal. The real V58/V59 removal replay exactly
matches the saved V60 accepted proposal in approximately 0.00012 seconds, with
zero inference and no publication writes. The V59 short owner handle is decoded
only after matching its selected section in the saved review request. The suite
and provenance are in `recovery-cycle-audit-20261001/saved-repair-suite/`. This
proves the patch boundary; full admission remains covered separately by the
integration gate. Repeated interruption tests now recover after either one or
two failed terminal publications without more model calls; Goal support also
survives repeated JSON roundtrips before Evidence reads.

No live latency or semantic-quality improvement has been measured by this work.
Alpen and its automation remain paused. The next live qualification still requires
explicit resumption; batch 153 alone is the recommended first check.

The read-only V61 recovery preflight confirms batch 153 is next and all 24,121
remaining frozen routes are pending. There is no saved proposal for that batch.
No worker is active. A batch-limit setting permits batch 153 alone while retaining
the complete remaining plan for a later continuation. Process checks match Python
executable/arguments, so a shell command quoting a worker name is not mistaken for
an orphan. Pending-route checks also honor identity/readiness fences before clone.
The repository consumer scan found no other active readers of embedding-calls.jsonl;
its new attempt-event accounting is documented, while old bundles remain untouched.

## Final provider-free proof

The final unchanged-runtime gate passed **587 tests**: 184 focused checks in
49.92 seconds and 403 integration checks in 223.84 seconds. Total gate wall time
was 280.83 seconds including static checks. Typing (236 source files),
architecture, contracts, scoped Ruff and format checks passed. The accepted
hash-bound receipt is `worker-gate-accepted.json`; its log is alongside it. Earlier
failed/superseded gates remain saved and are not launch authority. All 44 original
gate test paths remain exactly once; six modules were added.

No live provider calls were made. The checks establish mechanical behavior and
recovery boundaries, not semantic answer quality or measured live recovery speedup.
Current-position, journey, decisions, learnings, plan, report and runbook records
were updated. TODO needed no change because this work introduces no agreed
deferment; the user's pause remains in force.
