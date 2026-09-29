# Alpen native batch: localized semantic repair

2026-09-29. The live Alpen continuation remains paused after batch 43.

## Changed behavior

The atomic runner retains the model's first joint proposal. When canonical
preflight or the journaled runtime identifies invalid call ordinals, the host
maps them back to the proposed Object State section, Goal row, Investigation
opening or Investigation decision. The repair request contains those rows,
relevant current context, lookup candidates for an opening and cited Evidence.
The model returns bounded replacement rows. The merger preserves every other
row; a State section replacement may change exactly one existing row. The host
then recompiles and reruns full canonical validation before atomic publication.

The earlier mention-only reviewer now also handles a missing identity passage
with an indexed issue. If a call has no unambiguous proposal row, an opening's
lookup is incomplete, or the model requests a broader change, the existing
counted full repair remains available. Every model review is counted; no
unvalidated patch is published.

## Mechanical proof

The focused provider, atomic-validator and Investigation suites passed 48
tests. Scoped Ruff passed. Scoped MyPy reported no new errors; the copied
checkout still has unrelated Learning and dynamic-import errors.

An isolated clone of the completed 42-batch Alpen prefix replayed the saved
batch-43 first response and its original model-visible Search content with a
deliberately invalid Investigation reuse ID. Canonical preflight rejected only
that opening. A scripted local review changed its reuse field, kept the saved
sibling decisions and published the exact batch routes. It used one saved
provider response and one scripted local review, with **zero live model calls**.
The original databases and receipts were untouched.

This proves routing, rollback, row preservation and canonical revalidation for
that failure shape. It does not measure real model repair accuracy, tokens,
latency or answer quality. No Alpen batch was resumed.

## Replacement and cleanup

Modified the native atomic runner, existing bounded review contract and native
provider prompt; added focused tests and this report. Superseded whole-proposal
regeneration for canonical errors with an unambiguous call-to-row map, and the
generic missing-passage feedback. Preserved full repair for broader semantic
changes, scripted paths, source and Evidence authority, journaled validation,
one atomic publication, historical migrations, failed bundles and paused runs.
No runtime path retains an obsolete localized-review contract. No schema,
migration, configuration, public API, feature flag, dual writer or background
job was added; no cleanup is deferred.
