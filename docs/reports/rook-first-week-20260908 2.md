# Rook first-week checkpoint — 2026-09-08

The bounded36-record run stopped before second-batch model execution. It does not qualify State
evolution across the first week. Sources were stored, but only18 records were assimilated.

## Scope and evidence

User approved advancing directly while deferring supplied-binding and frozen-clock recovery repairs.
Existing July8 checkpoint:36 records in18+18 batches, Q001-Q004, supplied v2 identities, automatic
identity resolution disabled. Preflight `preflight-86a514af1e9f.json`; unchanged runtime digest
c22047d619e1aa552af9560bccafe27ff2a90b3612f778ef8e61e08dc0b4bd24.
Caps48 model/128 embedding; actual14 model/15 embedding. No timeout in this run.
Run `artifacts/evaluation/rook-downstream-v1/live-d3a4d1bbfe54`; database
`fyralis_rook_downstream_71823742f612`; receipt `receipt-3055c50ade82.json`; dump
`checkpoint-c9f96095a08f.dump`. Review and State snapshot saved beside receipts.

## Completed first checkpoint

Initial17 State additions became16 after one explicit withdrawal: Distributed coordination practice
lacked company-owner binding. Deletion, Tidal, acceptance thresholds and sponsorship persisted.
Tomas's proposed rollback role was absent from the initial proposal: this is a formation-selection
gap, not a silent repair omission. Q001-Q003 satisfy their required/forbidden semantic criteria on
manual review and all replay call-free; they used no Evidence Search. This repeats only the earlier
checkpoint. Learning completed before those questions. No changes after July3 have been applied.

## New blocker

Second batch60774fb534413a37f26357358aa8bc1e is retryable with
`object_state_context_changed`, attempt1. The runtime returns that code when ObjectLocalStateConflict
is raised during State loading, relationship expansion, history selection or semantic discovery
(src/fyralis/semantic_loop/runtime.py, around lines305-404). It catches the exception without
retaining its specific message, so the saved code does not identify the precise sub-check.
No model call was made for this batch. It is not a provider timeout or rejected model proposal.

Read-only reproduction using the failed retrieval snapshot and worker Principal successfully loaded
each of the52 Objects individually. Saved `readonly-load-diagnostics.json` contains no individual
load failures. This narrows investigation to the combined context path without proving its exact
cause; do not interpret the generic error as evidence that concurrent State changes occurred.
All18 second-batch outbox items remain processing. Frozen-clock recovery remains a separate known
limitation; no lease mutation, ordinary resume or fresh retry was attempted.

## Unqualified change cases

Loom's qualified41% result and non-equivalent timers; Tidal's old-environment test; collector gaps
versus engine lag; and Anchor's accepted handoff versus unaccepted recovery never reached the model.
Q004 is unrun. Later ownership transitions are outside this checkpoint entirely. No claim about
first-week evolution, full20-record batches, two-month quality or production readiness is justified.

## Lifecycle and next step

Added preflight/run/review artifacts and documentation only. Runtime, schemas, contracts, migrations,
source bytes and configuration code unchanged; fingerprint verified after completion. All previous
runs retained; no cleanup. Journey/TODO/plan updated, no architecture decision or new reusable
lesson beyond the observed diagnostic limitation requiring further investigation.
Next: provider-free reproduction of the combined State-context failure on an isolated clone, retain
the original exception detail, identify and fix the actual invariant violation, then bounded recovery.
Do not rerun the first18 repeatedly to investigate a deterministic second-batch failure.
