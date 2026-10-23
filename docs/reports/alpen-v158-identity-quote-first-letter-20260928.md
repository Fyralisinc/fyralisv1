# Alpen v158 identity quote case audit — 2026-09-28

## Evidence and cause

V157 batch 32 published all 19 routes, then stopped for repair review. Its first
Sol/high response matched `fluid` with the quote `If we are integrating this
PBOP AMM as a Dex type on fluid Dex`. The original transcript says `So if we
are integrating this PBOP AMM as a Dex type on fluid Dex`. The proposed quote
has one otherwise exact raw occurrence; only its initial `I` differs from the
source's `i`. The host rejected it. The second paid call changed only the quote
to `on fluid Dex, then we can basically show these stats` and published. The
first rejection was a restrictive host locator rule, not a missing mention or
semantic change. See v157 `batch-0032/repair-audit.json` and both responses.

## General correction and proof

The shared identity locator now maps an otherwise exact quote whose first
letter alone changes case to a unique raw source span. It also returns the raw
quote to canonical support admission. Explicit occurrence selectors stay
strict; ambiguity, altered words, acronyms and URLs still reject. Exact and
same-word punctuation matches keep their existing precedence. Focused native
locator tests and Ruff pass, including the saved `fluid` source, raw support
quote and negative controls. Batch 32's accepted result replays with zero
model calls. Bounded original-source review found Fluid's DEX plan and Alpen's
later partner change separated, with liquidity and integration conditions
intact; this is a sample, not complete semantic certification.

V158 changes only `src/fyralis/app/shared_identity_batch.py` among 536 frozen
runtime files. Its preflight digest, GPT-6 Sol/high, 600-second deadline,
budgets and all 26,351 members are unchanged. The clean v157 32-batch database
checkpoint was cloned with full-row hash parity across Evidence, 527 published
routes, 32 completed batches, 554 State versions, 93 Goal versions and 3,034
Objects. Known completed prior provider calls are 49; older timeout usage is
unknown. Both batch 32 calls reported together 1,079,018 input tokens
(880,000 cached), 28,827 output tokens and 12,728 reasoning output tokens;
wall time was 480.27 seconds. These are actual reported usage, not estimates.

## Lifecycle and remaining quality work

Added: one locator helper and focused regression coverage. Modified: the native
quote and support mapping, v158 frozen runtime, provenance and qualification
records. Superseded: v157 as the active continuation. Retired/deleted now:
nothing. Preserved: v157 database and both paid-call receipts, all older
bundles and unknown timeout usage. The active producer and consumer scan found
the shared identity batch locator and raw support mapping; no schema,
migration, configuration flag or public output contract changed.

Batch 28's stable-swap/Fluid dependency and batch 30's CLO-development Goal
remain failed semantic samples despite publication. A representative matched
one-call coverage and Goal novelty test, full membership, and downstream
Search/answer usefulness are still required before qualification can pass.
