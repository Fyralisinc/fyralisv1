# Prepared publication — 2026-10-01

## Implementation and evidence

The native joint batch path retains the exact delivered model view, prepares the
post-identity execution state once inside the publication transaction, and passes
that state and its rendered turn through validation and the journaled conversation.
Successful admission retains one write plan for that exact response. Finalization
consumes it once; canonical stores retain their support/access/version checks.
Investigation novelty lookup receives the existing turn and retains fresh lookup
authorization. Recovered journals reconstruct their recorded context normally.

The handoff is internal and requires the identical active publication connection
and equal SemanticRunRequest. It cannot cross transaction or request boundaries.
No prompt, provider, wire contract, schema, migration, persistent cache or feature
flag changed. The ordinary conversation and recovery paths remain active by design.

## Provider-free saved batch 124 replay

Artifact directory: `/Users/rachinkalakheti/fyralis-company-trial-alpen/prepared-publication-replay-20261001`.
A new clone uses V33 canonical pre-state, V34's saved workflow proposal, and cached
embedding vectors. Original databases and receipts remain untouched. All model and
embedding provider entry points are forbidden. No model answers were reviewed.

- Exact 12/12 route publication.
- Eight new State rows and three new Goal rows match V34 exactly except timestamps.
- One State preparation, one turn projection, one admission.
- Admission: 0.197 seconds; finalization including journal and writes: 0.840 seconds.
- Full instrumented replay entry: 18.105 seconds; publication: 17.450 seconds.
- Remaining post-identity context preparation: 14.613 seconds, including bootstrap,
  11.697-second execution-state preparation and 1.232-second projection.
- 3,202 instrumented SQL calls and 11 connections, versus the earlier replay's
  7,462 and 211. Timing is descriptive: prior profiling had different cache/load
  conditions, and both include profiler overhead.

This establishes subsecond admission and finalization independently. It does NOT
establish a one-second complete post-model tail. Identity acceptance changes binding
and registry snapshots; the remaining refresh still discovers newly relevant State
and Goals. Skipping it based only on equal Object roots would change behavior.

## Removed and preserved

Removed repeated before-identity preparation, lookup-triggered preparation, validator
preparation, fresh-conversation preparation, redundant first-turn rendering, and
second admission on this native publication path. Preserved fresh post-identity
selection, localized new-context review, canonical write checks, leases, journal,
rollback/recovery and exact route publication. No compatibility retirement is pending.

## Test findings

A simulated model-view filter initially exposed stale delivery bookkeeping: the cached
view could differ from the actual initial turn passed to the provider. Recording that
actual turn at the provider boundary fixes the new-context comparison. The existing
localized-review tests now pass. A new request-scope test initially used a nonexistent
request field; corrected it to the actual semantic_run_id field before gate execution.
New tests cover single admission, rejection of a different request or later transaction,
and access revocation while the provider is running. Existing injected publication
fault tests cover rollback and saved-proposal replay. Gate and live results follow.

The extra ordinary-runtime gate exposed a preexisting failing fixture, reproduced
against the unchanged `a35455a7` source: it assumed prior Evidence was automatically
hydrated and selected an arbitrary first Search result. Updated the fixture to the
current State-first context policy and its explicitly intended comparison record.
The original failing logs and baseline reproduction are preserved. No runtime
behavior changed to accommodate that test.
