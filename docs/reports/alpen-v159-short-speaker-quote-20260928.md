# Alpen v159 short speaker quote audit — 2026-09-28

## Observed repair and cause

V158 batch 35 published all 10 routes after two GPT-6 Sol/high calls and
stopped for repair audit. The first response matched `Stefano Pepe` with
`Stefano Pepe: I will add you also to product.` The source says `Stefano Pepe:
So I will add you also to product.` The second response changed only this quote
and published. The first quote retained the exact speaker and a unique,
contiguous seven-word, 31-character body, omitting the three-character `So `
lead-in. The host already maps unique speaker turns when the quote omits a
lead-in, but its 48-character minimum rejected this shorter passage. This was
an avoidable locator restriction, rather than an identity or State change.

## General correction and proof

The speaker-turn locator now also admits a shorter unique passage only when
it has at least 24 characters and five words and omits at most 16 leading
characters. It returns raw speaker and support spans. Wrong speaker, repeated
or altered passage, partial-word match and explicit occurrence remain strict.
The prior longer-passage rule remains available. Captured-source positive and
negative tests and the focused native locator suite pass; Ruff passes. The
accepted batch 35 result replays with zero model calls.

Bounded original-source review found the Tarek assignment term and unsigned
contract kept uncertain, the CLI PRD commitment and aspirational QA goal kept
separate with Stefano ownership, and STR-3966's per-account artifact buckets
kept as passive fallback pending separate retirement approval. This sample is
not full semantic certification.

V159 changes only `src/fyralis/app/shared_identity_batch.py` among 536 frozen
runtime files. The original preflight digest, 26,351 Evidence membership,
GPT-6 Sol/high, 600-second deadline and budgets remain unchanged. The clean
v158 35-batch database checkpoint was cloned with full-row hash parity across
Evidence, 560 published routes, 35 completed batches, 589 State versions, 97
Goal versions and 3,034 Objects. Known completed prior provider calls are 53;
older timeout usage remains unknown. The two batch 35 calls reported 833,750
input tokens (684,160 cached), 19,614 output tokens and 8,091 reasoning output
tokens in 378.08 seconds wall time.

## Lifecycle and remaining work

Added: short-passage regression cases and this audit. Modified: the shared
speaker-turn locator, v159 frozen runtime, provenance and qualification
records. Superseded: v158 as the active continuation. Retired/deleted now:
nothing. Preserved: v158 database and both paid-call receipts, every older
bundle and unknown timeout usage. The runtime producer/consumer scan found
the shared identity batch locator and its raw support mapping; no schema,
migration, configuration flag or public output contract changed.

Batch 28's stable-swap/Fluid dependency and batch 30's CLO-development Goal
remain failed semantic samples. Representative matched one-call coverage and
Goal novelty proof, exact full membership and downstream Search/answer
usefulness are still required before qualification can pass.
