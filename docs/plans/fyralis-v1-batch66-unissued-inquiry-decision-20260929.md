# Batch 66: unissued Investigation decision

2026-09-29. V09 stopped before a second model call at batch 66. The saved
proposal contains an Investigation `keep_open` decision whose handle was never
issued. At final admission there were zero activated inquiries, so that row
has no writable target. The parser returned only a generic unissued-handle
error, losing the decision's path and selecting a whole-batch repair.

The smallest executable correction is to ignore an unissued `keep_open` row
only when the final request has no activated inquiry. It cannot change any
canonical inquiry. Preserve the independently proposed opening and every
State, Goal, identity and Evidence decision. For other unissued Investigation
decisions, report the exact row and allow a local reviewer to replace it with
an issued target or delete the invalid row. Revalidate the assembled proposal
normally. Do not infer inquiry identity from similar words or accept an
invented handle.

Lifecycle: modify the native reconciliation parser, exact-path repair schema,
packet and merger; add focused tests and an isolated saved-proposal replay.
Supersede the generic unissued-handle feedback for Investigation decisions.
Retire no runtime component. Preserve all previous Alpen databases, failed
bundles, model responses and receipts. No migration, persistent contract,
configuration, public API, source routing or semantic admission rule changes.
If the replay passes, merge the code into local main and continue frozen
batches from a new isolated clone with one physical call per batch.
