# Assimilation latency repair — 2026-09-21

## Implementation

Shared batch creation now performs a missing proposed-name lookup mechanically and returns
collisions for explicit identity judgment. It never equates a name match with identity. Existing
source scoping, candidate completeness and registry freshness checks remain authoritative.

Native State staging saves the latest unpublished submission and exact feedback in the existing
fenced batch recovery record. Rejected proposals receive a repair digest distinct from publication
approval. A model can retrieve selected source rows and replace affected candidates. Corrections
undergo full validation; invalid edits preserve an earlier valid draft. Restored proposals have no
publication authority and must pass current-context validation. No new database schema, agent,
provider, flag or automatic bulk resume. Ordinary component sessions remain ephemeral.

142 distinct focused tests pass, including native MCP and actual CLI tool-allowlist coverage. Architecture/contracts/Ruff/focused mypy pass.
Artifacts: `artifacts/assimilation-latency-20260921/`.

## Frozen live qualification

Private directory: `~/fyralis-company-trial-alpen/assimilation-latency-live-20260921-01`.
Fresh clone `fyralis_alpen_latency_20260921_01`; original run5 remains paused and unchanged.
Original ordinals21/34/39,23 records, native prompt v97, gpt-5.6-sol medium,9 calls maximum,
600 seconds per call. Preflight SHA-256:
`94e06a882d5e8b669fedac04f166119e1d3a1f25b7b0c0ba519be4fc8ca4fba4`.

The frozen runtime also includes concurrent Learning retrieval changes relative to the prior
v95 baseline, inventoried in `baseline-runtime-differences.json`. This is a current-runtime
qualification and descriptive comparison, not a one-variable causal experiment.

Status: live qualification stopped early after user feedback about elapsed time; no latency win is established. Broader context selection, provider transport replacement
and automatic history pruning have not been introduced before this executable gate establishes
whether they are necessary. Existing Evidence, State semantics and semantic quality criteria remain.

The first live attempt preserved a 600-second timeout followed by MCP cleanup failure. The latter
masked the timeout at the application boundary; a focused change now retains the primary exception
and records cleanup failure separately. Original clone01 and runtime are preserved. Continuation
clone02 uses runtime-v2, whose only change is enabling the registered draft-read tool in the CLI
allowlist. That integration omission was found during live wiring review and now has a direct test.
Neither runtime snapshot is overwritten.

## Bounded stop and diagnosis

Only two physical calls started: the first timed out at600.041 seconds and the continuation was
interrupted after its last recorded315.449-second heartbeat. Both model processes are confirmed
stopped, with no active query in the continuation database. There are still566 State versions and
zero Goal versions; neither attempt reached a State staging checkpoint. No batch-completion or
live draft-recovery claim is supported. The remaining two groups were not launched. Accepted
identity decisions, both databases, frozen runtimes, event traces and stack samples are preserved.
The cleanup-error fix is covered by provider tests but was not substituted into the live snapshots.

Observed continuation tool spans include59.086 seconds for identity/context refresh and56.080
seconds for the first inquiry lookup. `_BatchSession.request()` calls Retrieval bootstrap afresh;
turn preparation, inquiry lookup and proposal validation all consume that path. This is evidenced
repeat work, although exact removable time requires a controlled no-model comparison. The first
attempt also returned an inquiry result in the server receipt without a matching CLI completion
before timeout; its transport cause is not established. The continuation stack sample showed an
idle MCP event loop, not a proven application deadlock.

Next executable gate is eliminating repeated retrieval work for the same frozen context while
preserving fresh access checks and identity/Search invalidation. No additional live trials should
be needed to prove that mechanical improvement. Selective model context and direct provider
transport remain unimplemented; these recovery changes alone are not a complete latency solution.

Lifecycle: added recoverable draft reads/edits, tests, versioned report and frozen proof artifacts;
modified native tool wiring, shared novelty lookup, prompt contracts and timeout error propagation.
Removed lost-draft behavior for completed staging responses and mandatory missing-novelty model
round trips where lookup coverage is complete. No schemas, migrations, provider replacement,
configuration flags, automatic production resume or new abstraction. Historical contracts and
failed receipts remain intentionally readable. Current, journey, decision and learning records
updated; no explicit agreed deferral required a TODO edit.
