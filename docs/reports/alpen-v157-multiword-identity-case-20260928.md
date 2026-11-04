# Alpen v157 multiword identity case audit — 2026-09-28

## Observed failure

Frozen v156 batch 30 published all 12 routes after two Sol/high calls and stopped
for repair audit. The first response matched `Morpho Midnight` using the exact,
unique transcript quote `with this morpho midnight you can create a specific
setup`. The host rejected its locator. The second response changed the mention
text to lowercase and kept the quote and target. The first response also
proposed a new Grafana Goal; during repair the model read the existing owner
catalog and instead revised an already related Goal. The Goal change is a
separate semantic novelty watchpoint, not evidence that the identity rejection
was necessary. Both responses and tool receipts remain in v156 batch 30.

The source has one copy of the quoted sentence. The old native locator allowed
only the first letter of the entire mention to vary in case. It could map
`Turnkey` to `turnkey`, but could not map both initials of `Morpho Midnight` to
`morpho midnight`. The original quote was otherwise valid, so this was a
restrictive host rule and an avoidable second model call.

## Corrective boundary

The new locator accepts a multiword title-case name in a unique exact quote
when the raw source differs only in the initial case of its words. It returns
raw source offsets and raw spelling to canonical identity admission. Exact
matches and the existing first-letter rule retain precedence. Changed words,
longer-token substrings, all-cap acronyms, URLs, repeated mentions and explicit
occurrence semantics remain strict. No Goal, State, source, budget, model or
deadline policy changes.

The captured source maps `Morpho Midnight` to raw `morpho midnight` at offsets
585–600. Twenty focused shared-identity tests, including ambiguity and altered
word controls, pass; Ruff passes. Scoped MyPy reports only three inherited
errors in unchanged `state_change_review.py`. The v156 completed batch replays
with zero model calls. V157 changes only
`src/fyralis/app/shared_identity_batch.py` among 536 frozen runtime files and
keeps the preflight digest unchanged. A database clone has exact full-row hash
parity with v156 for all 26,351 Evidence, 490 published routes, 30 complete
batches, 524 State versions, 90 Goal versions and 3,030 Objects.

## Quality and lifecycle

Original-source review of batch 30 found a material Goal omission: the NYDIG
transcript describes a possible Bitcoin CLO built from curated loan vaults and
an Alpen push into that market. State captured the mechanism; no published
Goal explicitly captures developing the CLO instrument or market. Batch 28's
stable-swap omission is also open. Publication and zero-call replay do not
resolve either quality gap. The first batch 30 proposal's related Grafana Goal
ADD, corrected to REVISE after catalog lookup, requires a separate general
Goal novelty assessment. No named-source prompt patch or new catalog rule is
promoted in this locator change.

Added: one conservative locator helper and regression tests. Modified: the
native identity quote mapping, v157 frozen runtime, provenance, accounting and
qualification records. Superseded: v156 as the live continuation. Preserved:
v156 database, both paid-call receipts, failed locator feedback, all earlier
bundles and unknown older timeout usage. Retired/deleted now: nothing.
Runtime consumer scan found the locator in the shared identity batch path;
ordinary canonical anchoring still receives the actual raw spelling and
offsets. No schema, migration, config flag, dual writer or public contract was
added. Later cleanup is limited to the already recorded Goal coverage/novelty
and full-run quality gates; the historical v156 artifacts remain evidence.
