# Identity namesake selection — 2026-09-21

The saved Morgan assay exposed a selection problem: many equally named projects sorted before
one person solely because of opaque Object IDs. Initial candidate delivery was therefore missing
a useful alternative even though it already existed in the registry.

The existing SQL reader now interleaves kinds within a normalized-name group after exact-name
and lexical ranking. The final source-context rank preserves this ordering for ties rather than
sorting them back by ID. This is deterministic candidate diversity, not semantic identification:
no person preference, prose classification, auto-match or hard kind filter was added. Source
continuity and lexical relevance remain ranking signals; the model still judges the source.

The regression first failed on the old implementation. It places150 same-kind Morgan identities
before a different-kind Morgan and requires that alternative in the first two cards. Both
person-among-projects and project-among-people are covered. It then expands the complete151-member
set, verifying incomplete initial coverage and complete scoped lookup. Existing shared-batch
source isolation, paging, novelty checks and replay tests are included in the focused gate.

Only the shared identity reader and focused regression change. Both prepared identity and shared
assimilation use this reader; existing native tools, durable candidate issuance and recovery are
preserved. Removed opaque-ID-only compact tie-breaking; no new API, schema, migration, prompt,
configuration, provider, compatibility branch or background process. Historical receipts remain
unchanged. Current/plan/journey/decisions/learnings updated; TODO unchanged because no new deferral
was agreed.

The initial card limit remains64; this does not reduce initial prompt size. It makes a useful
alternative available without pagination in the tested case. Same-kind ambiguity may still
require expansion or Search. No live model was called, no live token/latency saving is claimed,
and Alpen remains paused. This is not a general semantic candidate-ranker qualification.

Validation:35 focused PostgreSQL tests passed in60.93 seconds; Ruff lint and format checks passed.
