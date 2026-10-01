# Context computation latency

## Authorized scope and lifecycle

Fix the measured repeated context/discovery costs, test cheaply and fail fast, then
qualify one live isolated Alpen batch. Preserve V32/V33 databases, frozen workers,
receipts, model and reasoning level; do not resume the broad continuation.

Add one operation-scoped discovery corpus, shared by the source and Search questions
within a single context preparation. Modify preparation wiring and candidate loading;
retire repeated candidate/vector loading within that operation. Preserve per-question
ranking, budgets, output, frozen result cache, fresh access checks, historical pointers
and all later-call authorization. No cross-call authority cache or persistent schema.
After identity acceptance, prepare against the new snapshot using the same bounded
single-load mechanism; do not skip newly relevant State or invent host semantic decisions.

Inspect Object lookup refresh and replace full reconstruction only when unchanged
context can be established safely. Compact initial native metadata losslessly, with
independent reconstruction and current delta consumers preserved. Any new wire shape
must update its prompt/readers together. No migrations, configuration flags, background
workers or durable compatibility paths are planned. Keep old receipts and snapshots.

## Fast gates

1. Focused State corpus parity, context isolation, revocation, cutoff and failure cleanup.
2. Read-only frozen Alpen cold/warm replay: count candidate scans, SQL, vector loads,
   compare exact context; stop and investigate failures before more expensive testing.
3. Focused lookup/packet contract and composed assimilation/recovery tests, static gates.
4. One isolated live batch with one-provider-invocation cap and rejection stop; exact
   route publication, measured phases/startup, payloads and usage. No answer review.

Performance gate: cold preparation must eliminate per-question candidate scans and
show a material measured reduction on the same saved context before live spending.
Reprofile remaining costs after the first core improvement before adding complexity.

## Closeout

Implemented at `b163c4b6`; 521 final provider-free tests and static checks pass.
Same-context cold replay: 65.15 to 15.37 seconds, identical turn hash, one candidate
load for 26 questions. Isolated live batch 124: exact 12/12, one invocation, no
rejections/repairs, 290.56 seconds runner. Worker stopped. See
[report](../reports/context-compute-latency-20260930.md) for timings, limits,
remaining bottlenecks and lifecycle accounting. No broad continuation resumed.
