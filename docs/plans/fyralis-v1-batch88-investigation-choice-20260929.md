# Require an explicit Investigation novelty or reuse choice

2026-09-29. V17 replayed batch 87 with zero model calls and exact 16/16
publication, then stopped before repair at batch 88. Its first prompt delivered
a complete 22-item open Investigation catalog. Two proposed openings supplied
neither a novelty explanation nor a reuse choice. The host filled their
deterministic review IDs from the visible catalog, but canonical admission
correctly rejected the missing semantic choice. The saved feedback selected
only those two opening rows; all 12 routes remain pending.

## Executable correction

Make the native opening schema require exactly one model-authored choice:
either a nonempty novelty explanation with no reuse ID, or a reuse ID with no
novelty explanation. The model may omit an opening entirely. Clarify the
first-call catalog instruction and localized repair instruction, including
the case where a complete catalog supplies the review IDs automatically.
Keep the host's candidate coverage, equivalence and novelty validation.

The saved batch-88 proposal needs a semantic choice, so resume on an isolated
V18 clone with one *localized* model call editing only the two rejected
openings. No full proposal regeneration. Future batches retain the one-call
stop rule.

## Lifecycle and gate

- Modify: native opening schema and instructions, focused schema/local-repair
  tests, current-position and closeout records.
- Supersede: the native output shape that permits both semantic choice fields
  to be null on a proposed opening.
- Preserve: canonical Investigation admission, evidence/identity/State/Goal
  decisions, the compact complete catalog, frozen membership and all V04–V17
  bundles, databases and receipts.
- Add no migration, public API, persistence writer, configuration, feature
  flag or compatibility path. Legacy non-native contracts remain unchanged.
  No cleanup is deferred.

Gate: focused tests and lint, merge to local main, then run exactly one local
opening review on V17's saved batch-88 proposal in V18. Require exact 12/12
publication before proceeding. This is mechanical proof only; do not inspect
or grade model answers.

## Gate result

The native wire, provider contract and atomic validator suites, scoped Ruff
and diff checks passed. Commit `b6401e8e` was merged to local main and frozen
into V18. Batch 88 used one localized opening review call (28.612 provider
seconds, 19,800 input and 1,362 output tokens) and completed in 77.939 seconds
with exact 12/12 route publication. The review request was 31,192 characters
and selected only the two affected opening rows. V18 then advanced to batch
89. V04–V17 evidence remains preserved. No answer quality was reviewed.
