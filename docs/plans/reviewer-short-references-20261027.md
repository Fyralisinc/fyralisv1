# Restore short Goal references at independent review — 2026-10-27

Requirement: choosing an issued Goal must not require copying its 24-character digest. The
model-facing native reviewer uses stable conversation-local R# choices. Dynamic Search may add
choices; host callbacks, validation, accepted reviews and durable receipts remain canonical.

Reuse the October1 AssimilationHandles implementation from incoming18f3b0ec. Restore its existing
structured-reference/schema codec with a narrow Goal-only mode for this affected reader.
Wire that codec through the existing MCP interceptor and native review prompt/schema. Decode
before the existing current-context validators. Keep source prose/quotes/reasons exact.
Explicit goal:R# Search selectors resolve through the same issued map; arbitrary prose is not
rewritten. Unknown R# receives exact field feedback and cannot mint a reference. Existing canonical
callback inputs remain accepted and undergo the unchanged current-reference binding checks.

Affected paths: initial current_goals/Goal-row catalogs, prompt schema, actual registered MCP,
Search questions and returned current-context deltas, evidence reads, two-submit correction,
accepted canonical return, app targeted correction/current admission/publication and cold replay.
The terminal component fallback and non-reviewer surfaces retain their current contract.

Lifecycle: add restored codec, scoped tests, plan/report and one non-removable consolidation
obligation; modify only the reviewer and optional MCP codec seam plus gate/instructions/records.
Supersede long Goal digest delivery on this native review surface. Preserve sibling main-thread
fixes, current authority, canonical schemas/receipts, quote requirements, counters and all old
failed evidence. No DB schema/migration/configuration, paid call, company API, data copy, allowance,
pause or frozen runtime change. No new alias engine or persisted map.

Proof: pure append-only/roundtrip/prose invariants; actual native MCP prompt+registered contract+
dynamic Search+read+unknown-choice correction+canonical callback; existing app source-adjudicated
correction/publication/restart proof. Bind substantive assertions in consolidation-check, including
a negative mutation that bypasses the codec. Run only changed-boundary consumers. No claim of
repair-free models or universal reliability. Other native paths' historical short-reference
coverage is not silently represented as qualified by this narrow reviewer change.
