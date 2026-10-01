# Alpen batch 137: Goal lookup survived a replaced identity preview

V50 stopped during its first model call at batch 137. It made one physical call,
zero repair calls, and published 0/18 routes. The host rejected
`resolve_and_read` with `goal_lookup_page_access_changed`; no final proposal
was saved. V50 and its database remain unchanged.

The saved session held a Goal lookup receipt scoped to an Object created only
inside rollback-only identity preview. The next complete identity plan replaced
that preview with an empty plan. The Object did not exist in the frozen canonical
registry, but the old Goal receipt remained in session recovery. Reauthorization
could not reproduce its page, so the host rejected the tool call. Read-only
replay of the saved receipts isolated this one scope; the other receipts
reauthorized. This is stale speculative context, not evidence of a bad Goal
decision by the model.

On plan replacement, the session now checks the Object scopes of saved Goal
receipts against the canonical registry at the frozen Object cutoff. It drops
receipts depending on uncommitted preview Objects and keeps receipts for
committed Objects. Kept receipts still undergo the existing exact page and
access checks. Reapplying the same plan leaves its receipts intact. The model
can request Goals again under a new plan if needed.

The full batch regression failed with the saved rejection before the change
and passes after it. Focused Goal, identity, joint-validator, typing, lint,
architecture and contract gates pass. These are provider-free results; an
isolated batch-137 live retry is the next mechanical gate.

Lifecycle: modify shared session recovery and two focused test files; retire
reuse of preview-only Goal receipts after identity plan replacement. Preserve
canonical receipt reauthorization, search and retrieval behavior, frozen batch
membership, model setting, prior databases, failed bundles and receipts. No
schema, migration, configuration, compatibility path or deferred cleanup is
introduced.
