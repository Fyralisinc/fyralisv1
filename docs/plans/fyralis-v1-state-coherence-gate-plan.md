# Precommit State coherence gate

User authorized repair of stale retained State after cross-Object updates. Add a bounded read-only
coherence review over structurally admitted proposed State calls before any finalization write.
Trigger on retained observed entries that reference another Object receiving State mutations.
Use frozen State/Evidence and proposed deltas, not a second retrieval or a new authority source.
Require exactly one compatible/stale/uncertain verdict with issued Evidence for every candidate.
Only a complete compatible review of the exact proposal permits commit. Stale/uncertain results
enter existing bounded repair; a changed proposal must be reviewed again. No partial writes on
failure, timeout or exhausted review/repair budget. This is semantic model assessment, not a
claim that arbitrary natural-language truth is deterministically decidable.

Add request/review tool contracts, provider schema/compaction/parsing, runtime state transitions
and focused fixtures. Journal existing attempts to reconstruct pending/approved review on replay;
no table/migration/feature flag or alternate persistence path. Bump current State prompt/protocol
identity; preserve prior runs/schemas/receipts and original main. Inventory all callers, test
providers, public snapshots, prompts and export/parsers. Remove opening-review-only admission for
these risky proposals; preserve cheap existing admission for independent changes and KEEP-only
turns. No automatic closure of history or enduring dependencies. Historical facts may stay only
with explicit scope and a coherent current use. No registry change or live rerun in this repair.

Prove stale rejection, repaired re-review, legitimate historical/enduring preservation, no writes
before approval, malformed/foreign/omitted assessments, timeout/budget boundaries and replay.
Exercise the saved B6 proposal without modifying its DB, plus the actual compact provider contract.
Close with focused checks, lifecycle/docs and explicit remaining live-quality boundary.
