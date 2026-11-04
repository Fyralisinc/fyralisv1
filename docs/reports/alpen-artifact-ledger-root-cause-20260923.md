# Why the artifact ledger did not accelerate Alpen — 2026-09-23

This is a read-only follow-up to the [qualification report](alpen-artifact-ledger-qualification-20260923.md).
It compares the saved v114 native batch-four CLI event/review/request records with isolated
v116–v118 calls on the same 22 frozen trigger Evidence records. No production run, model call,
database row or historical receipt was changed for this analysis. The v114 control and ledger
variants ran at different times with different identity delivery and Search choices, so this
comparison proves the integrated variants missed the gate; it does not identify a causal
milliseconds-per-token effect of the ledger alone.

## The mistaken speed premise

The v114 initial request was 197,815 rendered characters; v116 was 144,186, a 53,629-character
drop. A line-level comparison attributes **55,769 characters saved** to replacing the old
`identity_sources` candidate-card payload (82,718 to 26,949 characters) with the separately
implemented on-demand identity delivery. Ledger staging guidance instead **added 2,132
characters** (625 to 2,757); the small remaining changes add eight. Thus the ledger did not
produce the advertised initial-prompt reduction. We incorrectly credited one optimization to
another.

Nor did the ledger greatly reduce the work emitted at State staging. The control's first
proposal was 31,103 characters with 22 source reviews and 23 State candidates. v116's first
ledger was 27,036 characters with 22 singleton reviews, 12 State changes, eight Evidence-only
decisions and 13 Goal reviews. v117's first ledger was 30,650 characters with 22 singleton
reviews, 14 State changes, eight Evidence-only decisions and 22 Goal reviews. The intended
same-document grouping did not appear in either live proposal. The same source-by-source and
Goal judgments remained; the ledger mainly changed their syntax and translation path.

| Batch-four call | CLI seconds | Measured MCP seconds | CLI less MCP seconds | Tool calls | Input tokens | Output tokens | First stage at |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| v114 native | 485.9 | 52.2 | 433.7 | 13 | 1,469,683 | 12,383 | 354.8s |
| v116 ledger | 874.0 | 40.1 | 833.9 | 15 | 1,403,336 | 24,983 | 363.7s |
| v117 ledger | 587.4 | 57.1 | 530.3 | 18 | 1,355,304 | 15,684 | 366.6s |
| v118 ledger | 400s timeout | 53.1 before timeout | unknown | 6 | unavailable | unavailable | none |

The initial request fell about 27%, but cumulative conversation input fell only 4.5% in v116
and 7.8% in v117. Output rose 102% and 27% respectively. These are cumulative CLI usage
figures across tool continuations; cached input still has processing/latency implications, and
the event stream does not separate provider queueing, inference, streaming and CLI handling
inside tool-free intervals. v116's measured MCP time was **12 seconds lower** than control;
the slowdown was outside local tools. Reported reasoning-output tokens were 4,594 in v114,
4,694 in v116 and 5,652 in v117, while total output grew far more. This points toward
repeated visible proposal/tool content and conversation continuations as the measured token
increase; it does not prove the provider's internal inference time.

## Where the extra time went

The control finished 131 seconds after its first State staging attempt. v116 took 510 seconds
after its first attempt, an additional 379 seconds; v117 took 221 seconds, an additional 90.
This accounts for almost all of each completed variant's excess elapsed time. The first stage
occurred only 9–12 seconds later than control, because earlier identity/Search work varied.
The first Investigation lookup to first State stage tool-free interval, however, was 196.4s in
v114, 254.5s in v116 and 221.4s in v117. The ledger did not simplify this long proposal
composition interval.

v116's first stage was rejected because a required source review lacked both a candidate and
a no-change reason. A subsequent stage reached canonical validation but contained ambiguous
`bridge` language and an Investigation novelty error. One candidate amendment lacked required
canonical fields. Four more attempts used replacement kinds unknown to the State repair API.
The model finally restaged a complete proposal at 867.5s. Two tool-free gaps of roughly 171s
and 165s followed rejected work; they are consistent with expensive full-proposal rewrites, but
the trace cannot prove which part of each gap was model inference rather than provider-side wait.
The focused compiler tests had established how a *valid* ledger expands, but had not shown
that the live model would stay within its repair dialect after canonical rejection. The new
dialect itself created several of these extra turns; the validators were correctly refusing
unissued or ambiguous semantics.

v117 added repair shapes, removing those particular v116 interface errors, but still had five
State stages, three amendments and **six full draft reads**. Those reads returned 202,716
characters of saved proposal/feedback to the conversation. It repeatedly restaged essentially
the same 22-source, ~33K-character canonical proposal while the admission validator still
reported `ambiguous_object[bridge]`. The `object` owner fields in the proposals were issued
opaque handles: this error arose from lexical grounding of the proposed language, not merely
from an unissued owner field. Restricting owner fields to issued handles, the v118 change, was
therefore an incomplete response to the observed failure.

v118 had two Object lookups (one tool-schema error), an accepted identity call that exposed 25
bindings rather than the zero bindings in v114/v116/v117, one Search, and two Investigation
lookups (one rejected for an unissued focus). It timed out at the deliberately shortened
400-second deadline without staging State. That is a failed integrated canary, **not** proof
that the owner-schema change itself would fail or succeed on a truly matched context. The
prior report's count of four v118 tool calls was incorrect; the saved CLI stream shows six.

## Why repair work alone cannot deliver the promised twofold gain

Across the five paused v114 continuation batches (88 Evidence), the first State-stage times
sum to **2,656.3 seconds**. The full database elapsed time was 3,359.5s; the promised strict
twofold target is below 1,679.8s. Even eliminating *every second after the first State stage*
would leave about 2,724s including the measured non-CLI time, only a 1.23× improvement. Even
eliminating all 293.6s of measured MCP execution would leave more than 3,065s. At least 976s
must be removed **before** first staging (36.8% of that phase) even in the impossible case of
zero work afterward.
The original ledger plan focused on output representation and repair, without a demonstrated
way to cut this earlier serial work. The twofold estimate was therefore not supported by the
existing timing budget. I should not have presented it as an expected outcome.

## Repair direction and gates

1. **Keep one canonical proposal language.** The ledger translator and its separate repair
   dialect are retired. Preserve the current issued-handle, source-grounding, Goal and atomic
   publication validators. On captured rejections, return precise source/candidate paths,
   offending mention spans and issued alternatives; permit an exact single-candidate patch
   using the existing repair digest. Do not fetch or resend a whole draft within the same
   session unless the model specifically needs a missing row. This attacks avoidable tails,
   but the budget above shows it cannot by itself provide 2×.
2. **Reduce the pre-stage decision load, not only field names.** Test a minimal direct-canonical
   output where the model names every considered trigger handle, emits only material State/Goal
   changes and explicit unresolved cases, and the host expands no-op bookkeeping. Require exact
   set equality with frozen triggers and retain source-grounded citations/admission. Compare
   omitted State, false Goals, uncertainty and later correction, not only route publication.
   This is a hypothesis, not a qualified replacement for per-source review.
3. **Repack by semantic workload.** The current 40K-character packing budget does not cap the
   22-source identity/State/Goal decision burden. On a new isolated preflight, partition the
   same 88 records into smaller document-affine batches without changing Evidence order or
   membership. Compare total time, physical calls, cumulative tokens, State/Goal quality and
   exact published routes against the saved five-batch v114 series. A smaller batch may add
   context/setup cost or lose cross-source interpretation; only a frozen live comparison can
   establish a benefit.
4. **Predeclare the gate before another live promotion.** First run provider-free replay and
   captured-rejection tests. Obtain a v115 on-demand-identity **without-ledger** control on a
   matched clone before attributing effects to a new semantic proposal format. Then run a
   single matched live batch with the same model, medium reasoning, CLI transport, database
   checkpoint and 1,200-second timeout; v118's 400-second deadline was below the 497.5-second
   native batch-four baseline and cannot resolve the intended schema question. To justify a
   five-batch continuation, require the same 88 Evidence to finish in under 1,680 database
   seconds, exact route accounting, no material State/Goal regression and acceptable token/call
   cost. Capture first-stage time and every repair result; stop after a failure instead of
   layering another prompt patch onto it. Keep production and monitor paused until that gate
   passes and continuation is separately decided.

The plausible path to more than 2× is a combined reduction in **pre-stage semantic work** and
repair tails, with preserved grounding. The saved traces do not yet show that any proposed
design achieves it. Further changes should be judged against this budget, not a character-count
projection.
