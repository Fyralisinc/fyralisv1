# Alpen batch 68: Investigation focus handle

V11 completed batch 67 in one call and published its exact 16 routes. Batch
68's first call finished, then the worker stopped before repair. Its 15 routes
remain pending in the preserved V11 database. The saved recovery feedback was
`joint_response_invalid`, with no target, because the Investigation lookup
received a focus handle one character shorter than the full issued Object
handle present in the request. This selected a whole-proposal rewrite for a
mechanical copy error.

The binder now restores only a one-character-short prefix that uniquely
matches an Object handle in the current issued catalog. Unmatched or ambiguous
focuses produce an exact opening-row diagnostic for local review; ordinary
canonical validation still follows. Seven binder tests and scoped Ruff pass.
The initial larger test selection also encountered unrelated stale joint-runner
test wiring; it was not used as proof for this change. No model answers were
reviewed or new model calls made during diagnosis.

V11 and prior bundles, databases and receipts are preserved. The isolated
saved-response replay and subsequent live continuation are separate gates.
