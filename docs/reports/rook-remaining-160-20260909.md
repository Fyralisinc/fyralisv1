# Rook two-month continuation — 2026-09-09

Status: live continuation started; completion and semantic quality are not yet established.

Continue the completed 78-record checkpoint with the remaining 160 source records and 53 scheduled
questions. Parent: `artifacts/evaluation/rook-downstream-v1/live-0dbec93b9e9c`, database
`fyralis_rook_downstream_7b686c20eb63`. New artifacts: `artifacts/evaluation/rook-remaining-160-v1/`;
new database: `fyralis_rook_remaining_80003289fb6a`. The full operation schedule's first 20 operations
exactly match the parent schedule. The cloned database had 78 Evidence items before continuation.
Original database, cursor, receipts and model outputs are preserved unchanged.

This is an explicit continuation across runtime versions, using dc6226aa contextual ownership for
new work. It does not rerun or retroactively repair the first 78 records. Parent tenant, execution
identity, existing State, Investigations, Learning receipts and counters remain in the clone.
The new cursor updates total records and current runtime/configuration/database digests; its original
parent cursor and provenance are separately retained. Source inputs and scheduled questions are
unchanged. Automatic identity resolution remains bypassed through fixed source bindings.

The evaluation-only launch adapter partitions each ingestion operation into contiguous groups by
required compartments. Public sources retain the parent's public worker principal and Learning
cadence. S080, N013 and S094 use their security compartment in source order; their State and batch
receipts remain scope-specific. No historical receipts or State scopes are relabeled. The independent
Learning worker follows the existing public scope and five-batch cadence; there is no forced tail
flush or separate security Learning worker. Question principals retain their fixture access scopes.

Limits: 200 new mandatory model calls and 600 mandatory embedding requests; independent Learning
has 120 model calls and 240 embedding requests. The provider remains gpt-5.6-sol, medium reasoning,
300-second timeout. These are caps, not predicted consumption. Checkpoints and mandatory receipts
are emitted by the existing runner. Learning has separate outputs and exits after the mandatory
run settles and its current pass returns. Harness hashes are recorded before review.

Lifecycle: added evaluation preparation/launch/worker artifacts and this report; modified only
learning records to document the started stage. No application runtime, contracts, schemas,
migrations, configuration defaults or source fixtures changed. No compatibility path is introduced.
The evaluation harness is retained as run provenance, not production infrastructure. No original
artifacts are superseded or deleted. Completion, access-boundary answers, actual QA Search,
Learning results and semantic quality require review of the new receipts.

First attempt: one model call returned a deliberate abstention. Its explanation says the required
review set contains two `visible_support_only` entries with no independent corroboration, so it
cannot issue any permitted complete disposition. The application completed the batch with no State
write; the evaluation harness stopped because it treats any abstention as fatal. Preserve this as a
semantic/contract failure, not a success. The failed receipt and checkpoint remain in the run folder.

Continuation v2 follows the user's prior instruction not to stop the run for semantic mismatches.
Only the artifact harness changes: record abstentions in `semantic-quality-failures.json` and continue
through the remaining operations. Runtime exceptions/incomplete batches still stop. Resume replays
already-appended Evidence idempotently; it does not request a replacement answer for the abstention.
Worker v2 ignores already-existing attempt receipts and stops on a newly emitted completion/failure
receipt. Original harness files remain; v2 files are separate. No system contract was relaxed.
