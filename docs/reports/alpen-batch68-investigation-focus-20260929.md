# Alpen batch 68: Investigation focus handle

V11 completed batch 67 in one call and published its exact 16 routes. Batch
68's first call finished, then the worker stopped before repair. Its 15 routes
remain pending in the preserved V11 database. The saved recovery feedback was
`joint_response_invalid`, with no target, because the Investigation lookup
received a focus handle one character shorter than the full issued Object
handle present in the request. This selected a whole-proposal rewrite for a
mechanical copy error. A V12 isolated replay fixed that focus with zero new
calls, then stopped on the same shortened token in a State contextual link.
No batch-68 route published in V12.

The binder now restores only a one-character-short prefix that uniquely
matches an Object handle in the current issued catalog, across Investigation
focus, State contextual and Goal Object fields. Unmatched or ambiguous
references produce an exact row diagnostic for local review; ordinary
canonical validation still follows. Seven focused tests and scoped Ruff pass.
The initial larger test selection also encountered unrelated stale joint-runner
test wiring; it was not used as proof for this change. No model answers were
reviewed or new model calls made during diagnosis.

V13 revalidated the saved first proposal with zero model calls and published
the exact 15/15 batch-68 routes, then advanced to batch 69 under the one-call
stop rule. V11, V12, the diagnostic clone and prior bundles, databases and
receipts are preserved. This proves mechanical recovery, not answer quality.
