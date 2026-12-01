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

Final pre-live gate: 523 tests passed (450 composed integration plus 73 runtime/access),
zero failures or skips. Mypy, architecture, contract snapshot and changed-file lint/format
passed. Repository-wide formatting reports three untouched preexisting files.
An initial contract-check invocation lacked PYTHONPATH and imported the installed
checkout; rerunning with this tested source root passes without snapshot changes.

Consumer inventory: app composition wires the transaction token; the native batch
session retains the prepared context and passes it through lookup/validation/conversation.
The existing prepare_identity_turn API delegates to the same preparation implementation
for Goal helpers and other callers; it is not a second selection algorithm. Generic
validate_identity_proposal and ordinary conversation initialization remain for callers
without an atomic prepared context and for recovery. Tests of staged/shared lookup
fixtures now spy on the actual preparation API. No persistence reader, migration,
provider adapter, public JSON snapshot, or prompt producer consumes a new wire format.
No TODO entry changed: there was no agreed deferral or temporary compatibility switch.

## Isolated live batch 125

Frozen runtime `c26c51e621a163d9704b8cf3172d3d3af6a42320`, unchanged
`gpt-6-sol` / high reasoning, cloned completed V34 with no canonical data edits.
Bundle: `/Users/rachinkalakheti/fyralis-company-trial-alpen/prepared-publication-qualification-20261001-35`.
Database: `fyralis_alpen_prepared_publication_20261001_35`.

- Complete; exact 13/13 planned routes; no unexpected publication; previous routes preserved.
- One physical provider call; zero repair requests and zero tool rejections.
- Worker exited after 125. No broad continuation or automatic repair ran.
- Runner 276.598 s; startup 2.682 s; host before provider 25.991 s.
- Provider including tools 237.051 s; measured tool operations summed to 63.184 s
  (CLI event spans give 63.201 s). Four tools: two Search, one Goal lookup, one Object lookup.
- Host after provider **13.555 s**, including publication **13.256 s**.
- Publication includes identity admission **0.767 s**, one context refresh **10.816 s**,
  and admission validation **0.229 s**. Remaining publication/bookkeeping approximately
  1.45 s includes normalization, Investigation lookup, journal and canonical writes.
- Reported aggregate usage: 429,788 input tokens (350,208 cached), 8,855 output tokens,
  including 3,457 reported reasoning tokens. No provider price/billing receipt was available.
- Runtime hashes and original V34 counts verified unchanged; V34's 13 planned routes
  remain pending. Earlier databases/bundles/receipts are preserved. No model answer review.

Prior live batch 124 had a 42.869 s post-provider tail and 6.699 s validation phase.
These different-batch observations support a smaller measured tail, not a controlled
whole-batch speedup or semantic-quality claim. Saved-proposal replay separately proves
canonical parity and removal of repeated preparation/admission on the same proposal.

### Remaining limit

The one-second whole-tail target is **not achieved**. Admission itself is now 0.23 s;
most remaining work is identity-dependent selection and authorization of context.
Equal Object roots alone do not justify skipping that refresh: accepted bindings can
change source attribution, graph reachability, ranking and which State/Goals need review.
Further reduction requires a proven dependency-aware incremental refresh, with matched
context/effect parity and access-revocation gates. This change keeps that correctness
boundary and has no speculative bypass or persistent cache.
