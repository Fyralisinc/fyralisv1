# Live identity selection qualification — 2026-09-21

One fresh synthetic run completed and replayed without another model call. Actual saved request
placed the intended Morgan person third in the initial64 cards. The model immediately bound
Morgan and Project Flux, then saved the supported September30 migration commitment on Morgan.
No lookup, Search, repair or duplicate Object was needed. Registry count remained152, and both
persisted bindings match the expected existing IDs. Frozen runtime hashes verify unchanged.

| Measure | Earlier identity case | New case |
| --- | ---: | ---: |
| Native tool calls | 7 | 2 |
| Candidate lookup calls | 3 | 0 |
| Search calls | 2 | 0 |
| Reported input tokens | 236,382 | 94,020 |
| Cached input tokens | 205,312 | 68,864 |
| Uncached input tokens | 31,070 | 25,156 |
| Model session seconds | 101.8 | 56.5 |

Total input fell60.2%, uncached input19.0%, and observed session time44.5%. These are observations
from two runs, not guaranteed savings or a controlled benchmark. Same model (GPT-5.6-sol medium),
source text and namesake fixture; fresh database/current frozen runtime. Initial prompt size is
essentially unchanged (63,040 versus63,063 characters), so this is not a prompt-size reduction.
The fixture has a sole person among150 namesake projects; same-kind ambiguity is not qualified.
Zero Search makes this a bounded identity-to-State test, not full source-discovery/Search proof.

Budget: one physical session,300-second timeout, no automatic retry. One saved State and successful
receipt replay; no new live calls after verification. Original Alpen was not resumed or modified.
A read-only preflight helper omitted the required as_of_sequence argument; it failed before doing
work. The already-started live call's actual saved request supplied the stronger initial-view
verification. No additional model call was used to compensate.

Private immutable fixture, runtime, requests, receipts and verification:
`~/fyralis-company-trial-alpen/identity-selection-live-20260921-01`.
Public summary: `artifacts/identity-selection-live-20260921/verification.json`.

Added qualification artifacts/report and updated plan/current/journey. Runtime, schemas, prompts,
migrations, configuration and prior receipts unchanged by this qualification. Decisions/learnings
and TODO unchanged: no new architecture choice, reusable failure or agreed deferral beyond the
previous selection repair. No separate production-readiness or broad semantic-quality claim.
