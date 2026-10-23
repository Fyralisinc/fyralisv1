# Structured Learning source reads and consequence review — 2026-09-21

Authorized: investigate both demonstrated failures and implement the simplest effective repair.

Add optional source_reads (exact locators or issue keys) to existing SearchRequest and native Search
arguments. Resolve them with the existing authorized resolver; include Jira root comments. The first
question supplies the purpose of these reads; remaining questions retain ordinary discovery. Modify
native and single-question callbacks, journal replay identity, MCP schema, shared guidance and tests.
Remove the unsuccessful natural-prefix expansion; preserve the pre-existing bare Read/Open/Fetch/Show
command shorthand because current non-Learning callers use it. This is a maintained interface, not
a temporary fallback; structured reads are the documented native path. No separate reader/service,
new model pass, persistence schema, migration, batch setting or feature flag.

Version Retrieval compiler and Learning prompt; update public snapshot. Preserve all old receipts,
failed runs and canonical Evidence/derived State boundaries. Reasoning change: follow consequential
exceptions and question the original framing before publication; retain evidence-backed working
explanations from raw sources without falsely admitting them as State. No factual answer injected.

Validate real PostgreSQL access/snapshot/ambiguity, native MCP parameter transport and journal replay,
then one bounded known-case live session using unchanged original selection and no answer hints.
Record result honestly; no repeated live attempts. Update current/journey/decisions/learnings and
report. No postponed cleanup; remove obsolete natural-prefix tests in favor of wording-independent
structured requests. Explicit standalone text-output APIs remain without a new wire output schema.
