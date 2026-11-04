# Alpen v147: evidence read bound

V146 batch 14 published all 15 routes in one GPT-6 Sol/high call, with 13 State
versions and one Goal. The driver then stopped on an `evidence_read_rejected`
receipt. The model requested original offsets 0–8000 for an authorized Slack
record whose full stored length was 7,207 Unicode characters. The reader
rejected the overlong end; the model retried 0–1000 and received the first
paragraph through offset 1,217. The paragraph end was initially mistaken for
the source length. The stored source SHA-256 matches the navigation digest, so
this was a valid full source with a simple 793-character overrun, not a truncated
source projection. The model also had its total length in navigation context.

The narrow host fix caps an overlong **end** at the currently authorized record
length. It keeps handle authorization, exact source/revision checks, integer and
in-range **start**, positive span, paragraph boundaries, and requested versus
delivered offset reporting. No range can cross into another source. The original
0–8000 call against the exact 7,207-character saved record now delivers its
complete original text with zero model calls. The model's read error was avoidable
workflow friction; the final batch proposal and its grounded publication were
accepted without a model repair. Bounded source-first review and exact zero-call
batch replay passed, with ongoing Ledger/curator pursuit coverage as a watchpoint.

Scoped navigation and MCP tests pass (29 tests), including overlong end acceptance,
invalid-start rejection, authorization and revocation; Ruff passes. V147 clones
v146's 14 completed batches/243 published records and the same 26,351 Evidence/
1,313 batch preflight. Of 536 frozen runtime files, only
`evidence_navigation.py` and the MCP tool description in `codex_search_mcp.py`
differ. Model, high reasoning, prompt, 600-second deadline and budgets remain
unchanged. The 19 known completed historical provider calls are carried in the
continuation ledger; older timed-out usage remains unknown.

Lifecycle: modified the native read boundary and its tool guidance, superseding
only the rejection of an authorized end overshoot. Added focused tests, exact
source probe, versioned frozen bundle and this report. No schema, migration,
configuration, prompt or retrieval ranking change. Preserved v146 and all older
databases, failed receipts, source offsets, access checks and replay behavior.
The active reader, MCP contract, native prompt guidance and tests were scanned
for consumers. No temporary compatibility route or deferred cleanup was added.
Full semantic coverage, latency and downstream answer usefulness remain open.
