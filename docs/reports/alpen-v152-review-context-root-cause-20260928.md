# Alpen batch 17: review-context drift

## Observed failure

Frozen v151 made one completed GPT-6 Sol/high call for batch 17 (228.74 seconds;
348,502 input tokens, 264,064 cached; 9,306 output, including 4,766 reasoning).
The host accepted and durably checkpointed the model's identity and State/Goal
draft, then rejected its own `reviewed_draft` digest during immediate finalization.
No batch-17 route, State, or Goal was published. The v151 failed bundle and
database are preserved.

The traceback identifies `StateReviewSession.finalize -> StateChangeReview.refresh
-> finish` as the failing path. `StateChangeReview.stage` hashes both the proposal
and its issued review request. `finalize` rebuilds that request before checking
the digest, so this error proves that the two request serializations differed.
The failure receipt does not store both serializations; the exact differing
field in this paid call cannot be recovered from the receipt alone.

## General cause and replacement

The active batch context builder, `_BatchSession.turn`, added newly visible State
handles to durable retention *after* constructing and returning a turn. The
review validator independently called `current_turn()` while checking a staged
proposal, even though it had already received the staging request. Thus
validation could mutate the request between the point where staging captured
it and the point where finalization refreshed it. A provider-free regression
reproduces this class of failure with a context-changing validator.

The replacement makes `turn()` rebuild until its returned context includes the
handles it durably retained. The validator compiles against the request passed
into that validation, eliminating its second live context read. Staging checks
for context changes during validation: one newly issued stable view is
revalidated before it receives a digest; a view that keeps changing is rejected
without issuing one. Finalization still refreshes and rejects a genuinely stale
digest. This addresses the request-snapshot contract for every source, not a
batch-specific quote, Object, or Goal.

## Lifecycle and proof boundary

Modified: shared batch turn construction, Codex proposal validation, State
review staging, and focused regression tests. Superseded: returning a turn
whose retained-handle context differs from the durable request, and the
validator's redundant live-context read. Removed now: that redundant read.
Preserved: exact digest checking, canonical identity/State/Goal admission,
source authorization, frozen v149-v151 runtimes, databases, failures, receipts,
and original model and budget settings. Added: a v152 compatible continuation
from a clean 16-batch prefix and this report. No schema, migration, feature
flag, dual write, or compatibility path was added. No later cleanup is required
for the removed validator read.

The changed-file consumer scan covered `current_turn`, `turn()`, staging,
refresh/finalize, native terminal handoff, direct State review and recovery
tests. Focused provider tests, joint identity tests, retained-State test and
Ruff pass. Mypy reports three pre-existing errors in unchanged
`state_change_review.py`; they do not concern this patch. V152's live batch-17
source quality, publication and zero-call replay remain the qualification gate;
provider-free proof alone does not establish them.
