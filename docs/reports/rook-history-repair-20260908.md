# Rook State-history repair — 2026-09-08

Fixed the reproduced history-read failure after new source references advance registry Object
version. load_history no longer compares that version with the saved State formation version.
Snapshot-visible existence and merge checks, access checks, current State version/digest validation,
evidence visibility and write-time concurrency checks remain unchanged. Stored provenance is untouched.
Context failures retain the underlying exception text after the existing object_state_context_changed
prefix in the existing error field. No schema, migration, new configuration or parallel runtime path.
Consumer search found no exact-string classifiers for this error in src/scripts/tests.

Provider-free verification:
- The new later-source-reference regression failed on the original code with the observed conflict.
- State/runtime suite passed (79 tests). Controls cover stale snapshot, stale State head, modified
  effect digest and access mismatch; persisted State remains identical after reference addition.
- Full scripted history selection, mutation lineage and call-free replay pass after a source
  reference is added following State formation (focused final regression).
- All eight existing State owners load history using the original failed Rook snapshot read-only;
  the seven previously failing projects now pass without in-memory version substitution.
- Targeted mypy and lint pass. Artifacts: artifacts/evaluation/rook-history-repair-v1.

One initial test-authoring mistake referenced Evidence.source_instance_id rather than its candidate;
it was corrected before recording the meaningful pre-fix failure. No live model or embedding calls.
No database writes to the retained Rook run; test databases were disposable fixtures.

Lifecycle: changed history validation and error diagnostics; expanded two existing regression tests.
Removed only the invalid formation/current-version equality check. Preserved existing snapshots,
State history, failed receipts and database. Updated journey, decisions, TODO and plan. Existing
learnings already describe this exact invariant and need no duplicate entry. No cleanup remains for
this change; frozen-clock recovery, supplied bindings and live first-week qualification remain open.
The corrected source changes the runtime fingerprint, so old frozen run configuration must not be
silently resumed against it. Live continuation needs a new matching preflight and preserved evidence.
