# First-week State-context failure: root cause

Read-only, provider-free diagnosis of live-d3a4d1bbfe54. No runtime or database changes.

## Causal chain

1. Supplied binding ingestion adds a distinct source reference for each record/Object/span in
   scripts/rook_demo_inputs.py. Existing Object IDs remain stable.
2. PostgresObjectRegistry.add_source_reference updates objects.objects.object_version for a new
   reference (src/fyralis/objects/postgres.py:350-361). This happens during ordinary later ingestion.
3. Saved State effects retain the Object version at formation. They are not rewritten when references
   are added. The main State load succeeds and exposes both current target and saved State versions.
4. load_history compares the current registry version with the saved State's formation-time version
   (src/fyralis/semantic_loop/object_states.py:1686-1692). It incorrectly treats the difference as
   absence/merge/snapshot invalidity, even though the Object is present and within the snapshot.
5. The semantic runtime catches ObjectLocalStateConflict during context construction and replaces
   its specific message with object_state_context_changed (runtime.py:389-401). No model call occurs.
6. Retryable work then encounters the previously diagnosed frozen-clock lease limitation.

## Reproduction and controls

Connected using default_transaction_read_only=on, using the failed batch RetrievalSnapshot and
original worker Principal. All52 individual State loads pass. History loads fail for all seven
project owners with newer registry versions; the unchanged People / who to ask owner passes.

| Object | State formation Object version | Current registry version |
|---|---:|---:|
| Anchor |240|296|
| Harbor |238|252|
| Lens |193|289|
| Loom |187|248|
| Quarry |185|281|
| Relay |218|278|
| Cedar |237|255|
| People / who to ask |28|28|

As a diagnostic counterfactual only, replacing current_state.object_version with the loaded target
version in memory makes each failing history read succeed. No database row or runtime source was
edited. There are zero prior history candidates in these first-version cases; the unnecessary
mismatch rejects them before even reaching that result. This is not a validated production fix or
proof that all downstream paths succeed after repair.

Evidence: history-version-diagnosis.json, history-version-reproduction.py and
history-version-trace.txt in the retained run directory. Original receipts/dump unchanged.

## Why the earlier pilot missed it

The first18 run starts without State history to load during assimilation. The next batch combines
previously formed State with new source references, creating the version difference. Individually
loading current State does not exercise load_history, explaining why the earlier read-only checks
passed. This is a shared reader invariant problem exposed by ordinary supplied-identity ingestion,
not an automatic identity resolution error, provider timeout, or semantic contradiction.

## Smallest repair direction

Validate history reads against the current snapshot-visible Object and actual State head, separately
from the Object version recorded when that State was formed. Preserve absence, merge, visibility,
State-head consistency and write-concurrency checks; do not simply rewrite stored history versions.
Retain the specific underlying conflict in diagnostics. Prove a two-stage State formation/source-
reference addition/history read regression and negative controls before bounded continuation.
Frozen-clock retry recovery remains separate. No repair or live retry performed in this diagnosis.
