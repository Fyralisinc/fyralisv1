# Alpen v155: word-preserving identity quote anchoring

## Observed failure and cause

Frozen v154 published batches 18–20 in one call each. Batch 21's first Sol/high
proposal was rejected only at the identity locator for `circle` in a July 31
transcript. The model quoted `for example just circle like when we go live on
mainnet`; the original source reads `for example, just circle like when we go
live on mainnet`. The exact quote matcher found zero spans because of the
comma. A second paid call corrected the quote and all 15 records published.
The worker stopped for repair audit as designed. The rejected quote was a
faithful word sequence and identified one mention; this was an avoidable host
rejection, not a changed identity decision or unsupported source claim.

The repair call took 99.29 provider seconds and reported 760,230 input tokens
(670,208 cached) and 12,496 output tokens. The full batch took 392.96 seconds
and two physical calls. Avoiding this locator rejection would remove its
reason for a repair call; exact one-call publication of the original proposal
has not been separately proved because later admission was not reached.

## General correction and proof

The native batch locator still prefers exact source quotes. When an implicit
quote has no exact raw match, it may match a raw span with the **same ordered,
case-sensitive words**, separated by different punctuation or whitespace.
The match must be unique and contain one whole-token mention. The accepted
support is the actual raw source span, including its punctuation. A changed
word, repeated phrase, wrong mention or explicit raw occurrence remains
rejected. The same alignment is used in locator admission and support
canonicalization, so they cannot disagree on the span.

The captured batch-21 quote now resolves to the raw `circle` mention and the
raw support `for example, just circle like when we go live on mainnet`.
Captured altered-word, repeated-source and explicit-occurrence controls reject.
Eleven focused locator tests and Ruff pass. The v154 batch-21 accepted result
has 15 exact routes, 13 State versions and no new Goal; bounded source-first
review and zero-call replay pass. Existing Goals cover the conditional
AMM/Fluid/Bebop/Flashbots pursuit, controlled mainnet and distribution; the
Circle payment trigger remains an unanswered question in State. This review
does not establish full-corpus Goal quality.

Frozen v155 copies v154's exact 21-complete-batch database. Counts and full-row
hashes match across 26,351 Evidence, 357 published routes, 21 complete batches,
399 State versions, 65 Goal versions and 3,010 Objects. Its 536-file runtime
differs from v154 only in `src/fyralis/app/shared_identity_batch.py`. The
original preflight, 1,313 batch memberships, GPT-6 Sol/high, prompt v142/wire
v56, 600-second provider deadline and budgets are unchanged. V155's batch-21
zero-call replay passes. V154 and all prior failures, receipts and databases
remain preserved. Known completed provider calls carried through v154: 32;
older timeout usage remains unknown.

## Lifecycle

- Added: one focused regression and this report; a new frozen v155 bundle,
  database, parity and replay receipts.
- Modified: the native batch quote matcher and raw-support canonicalizer in one
  existing module, plus current/journey/decision/TODO/learning records.
- Superseded: punctuation-sensitive rejection of a unique unchanged word
  sequence in the native batch path.
- Preserved: exact matching first, whole-token and uniqueness checks, explicit
  occurrence semantics, source offsets, authorization, canonical identity and
  State/Goal admission, all frozen historical artifacts and budgets.
- Retired/deleted: no runtime path or artifact. No schema, migration, config,
  flag, dual read/write or compatibility path was added. The older standalone
  identity path was not changed; native batch admission is the qualified path.
- Remaining: continue the frozen 1,313-batch qualification, investigate each
  later repair, sample original-source semantic quality and test downstream
  Search/answer usefulness. Exact full membership and quality are open.
