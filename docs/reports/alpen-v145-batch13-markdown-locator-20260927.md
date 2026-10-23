# Alpen batch 13: rendered Markdown locator failure

## V146 live disposition

The fresh v146 retry completed batch 13 in two reported Sol/high calls and
published all 18 routes, 21 State versions and three Goals. The extra call came
from a preserved v145 S15 pending Strata match: the new proposal created a
separate Strata bridge but omitted the prior mention without an explicit
withdrawal. The identity service correctly requested that disposition, and the
repair retained both distinct bindings. This was not another locator defect.
Original-source review passed with an ASM design-intent Goal-standing watchpoint;
exact zero-call replay passed. The v146 frozen driver resumed at batch 14 over the
same 26,351-record/1,313-batch plan. See the batch-13 source-review,
repair-audit and replay receipts in the v146 bundle.

The full v145 worker stopped at batch 13. Twelve batches and 210 of the sealed
26,351 records were published; batch 13's 18 records were not. The failed bundle,
two completed GPT-6 Sol/high call receipts and retryable database row remain
unchanged. The calls reported 638,777 input tokens (489,088 cached), 28,358
output tokens and 9,605 reasoning output tokens. Older timed-out usage remains
unknown.

## Source and failure sequence

The first submission proposed identity locators for S3 that did not quote the
issued words: one changed the source wording around Privy and another quoted a
pronoun sentence without the name Tenor. Their rejection was correct. The model's
second submission corrected both. It also proposed a Strata match in S15 with
the quote `The Strata bridge is a glock-based protocol`. The issued Markdown says
`The Strata bridge is a [glock-based](https://www.alpenlabs.io/blog/glock-verification-on-bitcoin) protocol`.
The proposed wording is the visible rendering of one exact source sentence, but
the locator checked raw Markdown bytes. V145 rejected it after the one allowed
repair, before State or Goals could publish.

The captured-terminal diagnostic showed two raw-only guards. After the first guard was
changed, the captured second response passed locator validation but the canonical
identity service still rejected its model-written support quote as not raw source
text. The host now maps a unique inline-link rendering to the raw quote region,
uses the original raw mention offsets and supplies the canonical service with the
raw quote. It still rejects absent text, repeated rendered sentences, names
present only in link URLs and truly ambiguous mentions. Explicit raw occurrence
behavior and the earlier Jira smart-link handling remain unchanged.

On a cloned retryable database, the same two captured terminals then passed all
identity decisions, including S15. State/Goal admission independently returned
`goal_catalog_incomplete`: four proposed Goals included owners whose full catalog
had not been read. That is a justified owner-scoped check, not a Markdown locator
defect. The unchanged captured proposal therefore does not prove batch-13
publication. It needs a fresh live model attempt with the catalog available.
Diagnostics 01–03 also preserve replay-harness corrections (strict tuple decoding
and avoiding a duplicate Search already saved by the failed attempt); diagnostic
04 demonstrates the identity pass and separate Goal gate. These diagnostics used
zero new model calls.

## Versioned continuation and proof boundary

Thirty-one relevant native/identity tests and scoped Ruff pass. V146 is a new
frozen bundle with the identical preflight bytes, 1,313 batches, 26,351 records,
full-wire v141 prompt, GPT-6 Sol/high, 600-second deadline and original limits.
Only `src/fyralis/app/shared_identity_batch.py` differs from v145 among 536 runtime
files; all frozen hashes verified. Its database is a clone of stopped v145 with
12 complete batches, 210 published routes and the retryable batch-13 row, without
altering historical statuses. Four v145 physical calls are carried beyond the
12 earlier known calls; the batch-13 failed attempt itself had two completed
calls. A single v146 worker is scoped through batch 13, then source review and
zero-call replay must pass before the full sequential driver resumes.

Lifecycle: added a narrow inline-link rendering map, raw support canonicalization,
focused positive/negative locator regression, diagnostic proof and this report.
Modified only the active native identity conversion path. Superseded raw-only
rejection for one unique rendered inline link. Preserved canonical support checks,
raw offsets, explicit occurrences, all other runtime files, schemas, migrations,
configuration, old frozen bundles, databases and failed receipts. No temporary
dual writer, feature flag, model downgrade or budget change. Producer/consumer
scan covered native wire conversion, canonical identity support validation,
source-span helpers, tests and frozen reader paths. Broader identity, State, Goal
and downstream answer quality remain open.
