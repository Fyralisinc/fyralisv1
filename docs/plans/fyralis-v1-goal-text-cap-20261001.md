# Native Goal catalog text cap after Alpen batch 141

## Observed core

V53 completed batches 139 and 140 with exact publication, then stopped before
repair at batch 141. Six successful Goal lookups delivered successive 32-item
pages; the next cursor crossed the fixed 64,000-character session allowance.
This was distinct Goal text, not the overlapping-page charging fixed at batch
132. The model had not exhausted the shared 32-call allowance or per-page size.
No batch-141 routes published.

## Replacement and cleanup

Retire the cumulative Goal text cap and its unreachable MCP feedback branch.
Keep per-page size, issued-scope and cursor checks, frozen snapshot and access
checks, atomic batched preparation, and the shared tool-call allowance. Correct
the native prompt's obsolete eight-query wording. Modify the Goal lookup,
provider/MCP code, focused tests and learning records. No persistence schema,
migration, public API, configuration, feature flag, compatibility path or
background work changes. Preserve V53 and all earlier failed bundles, database
clones and receipts. Historical reports remain evidence; current guidance
records that the prior decision to retain the text cap is superseded. No
deferred cleanup.

## Gates

Prove multiple authorized Goal pages with more than 64,000 distinct text
characters succeed and retain page/cursor checks. Run focused Goal and MCP
integration, typing, lint, architecture and contract gates. Then clone V53's
completed batch-140 database without canonical edits, verify the frozen
remaining routes, and retry batch 141 with one physical model call and no
repair call. Do not inspect answer quality.

## Closeout

Runtime `7077e0c7` passed 131 focused provider-free tests, three-source
mypy, changed-file lint/format, architecture and contract checks. V54 cloned
V53 without canonical edits, verified 24,301 pending routes and completed
batch 141 in one model call with zero repairs and exact 21/21 publication.
That live call used two Goal lookups, so the over-cap case remains proven by
the provider-free pagination regression. V53 and all prior evidence remain
preserved. No postponed cleanup.
