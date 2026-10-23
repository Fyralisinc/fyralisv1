# Alpen batch 17: mixed exact-source Search

## Observed failure and cause

Frozen v152 completed batch 17 in one Sol/high call and published all 14
routes. During that call, a three-question `search_memory` request failed. The
second question named a Slack thread timestamp as though it were the message
locator. No authorized Evidence has that exact URI; the message's actual URI
uses its message timestamp. The other Slack and Jira references were valid.
The model retried one valid query inside the same paid call. This was a genuine
model locator error, not an access or validator defect.

The retrieval service promoted each natural-language `read <URI> about ...`
question to an exact read. One unavailable shorthand raised
`RetrievalNotFound` for the entire multi-question request, discarding valid
sibling results. The native tool returned only a generic rejection. This
all-or-nothing behavior is the avoidable system failure; it can recur with any
mistyped, stale, or unauthorized shorthand reference.

## General behavior and boundaries

In a mixed multi-question request, an unavailable shorthand exact read now
produces zero candidates and a `source_read_unavailable` omission for that
information need. Its sibling needs still execute. It does not fall back to
topical matches that might look like the requested source. A lone unavailable
shorthand, an entirely unavailable request, and typed `source_reads` retain
their explicit failure. Authorization, snapshot and ambiguity checks remain.
No source content is inferred from an unavailable URI.

The v153 frozen runtime changes only `src/fyralis/retrieval/postgres.py` from
v152. The original preflight, 26,351 records/1,313 batches, Sol/high model,
600-second deadline and budgets are unchanged. V152 and earlier databases,
failed attempts and receipts remain preserved. The v153 database is a clone of
the completed 17-batch prefix; there is no dual writer or compatibility path.

## Evidence and lifecycle

- A focused PostgreSQL regression proves valid siblings survive while the bad
  need is empty and marked unavailable. Existing single-read access tests and
  a typed multi-source negative test pass. Scoped Ruff and MyPy pass.
- The captured batch-17 three-question request on the v153 frozen runtime
  returned one valid Slack and one valid Jira source, with an empty second
  need and explicit omission. A single missing read still raises
  `RetrievalNotFound`. See `batch17-mixed-search-proof.json` in the v153 bundle.
- The broader `test_learning_handoffs.py` run has one unrelated preexisting
  `test_family_budget_failure_is_explicit` failure. The same test also fails
  against the unchanged v152 runtime. Do not claim the full file passes.
- Batch 17 source-first review and exact zero-call replay passed under v152;
  they do not prove later batches or downstream answer quality.

The v153 worker resumed the original sequential driver at batch 18 after exact
completed-prefix row-hash parity. Batch18 stopped before any model call or
publication when prompt plus schema measured 312,578 characters against the
unchanged 300,000 cap. A separate clean-clone capture reproduced the size.
This is a new context-growth failure, independent of the mixed-Search fix;
there is no active writer. V153's failed bundle and database remain intact.

Added: per-need unavailable result in multi-question Search and one regression.
Modified: exact shorthand resolution and Search plan selection. Superseded:
the multi-question all-or-nothing shorthand failure. Retired now: that failure
path for an unavailable sibling. Preserved: strict typed/single-source reads,
frozen v152 bytes, historical receipts and databases. Schemas, migrations,
configuration, prompts, public snapshot and operational flags are unchanged.
Later full-corpus semantic, latency and answer quality remain unqualified.
