# Alpen batch 15: Goal catalog repair and clean continuation

## Completed batch-15 gate

V149 published all 23 batch-15 records in 455.52 seconds and two completed
Sol/high calls, reaching 15 batches/266 records, 315 State versions and 52 Goal
versions. Call one used two nonexact speaker quotes in original Fireflies
sources: S3 omitted a lead-in from Stefano's sentence, and S4 omitted Tarek's
opening “And.” Identity correctly rejected those locators. Call two corrected
them; canonical publication and exact zero-call replay passed. Original-source
review found the four new Goals grounded with Alpen Labs/Morpho ownership and
appropriate uncertainty. The Key Rock follow-up is a later coverage watchpoint.
Receipts are in v149/batch-0015/repair-audit.json, source-review.json and
zero-call-replay.json. The same frozen full driver resumed at batch 16.

The host pre-read complete Alpen Labs and Morpho Goal owner catalogs before the
repair even though the model had already read both in call one. Database
receipts show five owner lookups total: 31, 2 and 0 Goals in the model's three
first-call reads, then repeated 31 and 2 Goal reads. This was avoidable context
and lookup-budget work but did not cause the justified quote rejection or
prevent the accepted repair. It is a bounded optimization watchpoint; no runtime
contract was changed for this gate. The model did read catalogs on v149, so the
earlier v147 “never used it” finding applies only to v147.


V147 published 14 batches/243 records, then stopped on batch 15 after two
completed GPT-6 Sol/high calls. The first proposal used a shortened Morpho quote
that was absent from its original source, so identity correctly rejected it.
The second proposal corrected identity but added five Goals for existing Morpho
and Alpen Labs owners without reading their complete Goal catalogs. Canonical
admission correctly rejected `goal_catalog_incomplete`. The native tool was
available and the initial prompt requested that lookup, but neither call used
it; the short repair prompt focused on the quote correction. One repair was
already spent, so no third proposal could be accepted. V147's failed terminal,
responses, sources, DB and receipts remain preserved.

The native host now reads the complete, scoped Goal catalogs for issued owners
named in a rejected proposal's Goal ADDs before its one repair continuation.
It follows returned cursors within the existing lookup budget and sends the
results in the context delta. The model must still compare pursuits and the
unchanged canonical Goal admission still rejects blind or duplicate additions.
The repair prompt names this comparison explicitly. No automatic semantic
Goal decision, new model stage, larger budget or scope bypass was added.
Focused native repair, State review, MCP and Goal tests pass; Ruff and scoped
mypy pass. The live semantic result remains unqualified until batch 15 finishes.

V148 froze that one-file host change over v147's DB but failed before a model
call: v147's partial identity acceptance expanded retry State cards from 24,068
to 164,184 characters. Its rendered prompt reached 376,715 against the
unchanged 300,000 limit. V148's failed bundle and database are preserved. V149
freezes the same runtime over v146's clean 14-batch checkpoint. Exact row hashes
for all 302 State versions, 48 Goal versions, 243 published routes and 14
completed batches match v147's published prefix. The original preflight still
contains 26,351 Evidence and 1,313 batches. V147's two paid calls bring known
completed historical calls carried to 21; v148 added zero and older timed-out
usage remains unknown. A scoped v149 worker is assigned only batch 15 pending
repair audit, original-source review and zero-call replay before full extension.

Lifecycle: added one native repair catalog-read helper and two focused tests;
modified the repair feedback and one native provider file; superseded v147/v148
as active continuations while preserving both as failure evidence. The v149
bundle/database are versioned. No schema, migration, semantic prompt version,
configuration, scope, model or deadline changed. Current Goal lookup/admission,
shared identity, MCP, driver and native tests were scanned as consumers. No
temporary compatibility route or cleanup deferral was introduced. Full source
quality, answer usefulness, latency and membership gates remain open.
