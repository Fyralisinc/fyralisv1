# Host-owned Goal continuation and offline sequence gate

## Core and lifecycle before implementation

V45 paired an issued next-page token with different filters. Existing tests counted rejection
as success. The intended behavior is that a continuation identifies its saved query; the model
supplies only the token. Known redundant filter/page-size fields cannot reinterpret that token.
The host restores the saved scope, page size and watermark, freshly checks access and reports
the effective continuation scope. Unknown/unissued tokens remain precise errors.

Add a shared Goal continuation binder and generated sequence/real MCP/database regression tests.
Modify wire schemas/parsing, Goal lookup preparation, staged replay matching, native tool guidance
and structured diagnostics. Supersede scope repetition for paging across active Goal providers.
Delete the caller-filter equality requirement; preserve capability, snapshot, access, receipt
ordering, batch width, result size and shared tool budgets. Canonical receipts retain full bound
queries; historical receipts/failed bundles stay immutable. No persistence schema, migrations,
model settings, configuration flags or background work. Model-facing input schema changes to
separate fresh lookup and cursor-only continuation. Canonical Pydantic fields stay unchanged.
No temporary compatibility flag: cursor authority is the permanent semantic rule, including
redundant known fields. Unknown fields are still malformed input.

## Offline gates

Exercise the V45 request pattern through real MCP and PostgreSQL with no provider: batched
initial scopes, intervening histories, then a mismatched redundant filter plus its valid cursor.
Assert success, exact original page membership/scope and no wider access. Generate interleaved
continuations and repeat-token sequences. Check changed context, invalid/cross-session tokens,
revocation, atomic batch failure, budget boundaries and durable request/receipt restart. Retain
rejection tests for real authority failures; ordinary redundant scope must succeed. Verify all
active schema/parser consumers and replay matching, then focused integration/static gates.
Keep the Alpen worker and automation stopped. No paid model call in this work.

## Closeout

247distinct tests pass across the resumed246-case gate and final15-case continuation suite
(14overlap, one added watermark test). Lint, changed-file formatting, mypy, architecture and
contract snapshot pass. The new test file is in Makefile's assimilation gate. Removed caller-scope
comparison during continuation; canonical receipt structure and historical files are unchanged.
V45's saved request sequence is replayed with references mapped into an isolated fixture database,
not against semantic Alpen answers. Zero live calls; no run/automation resumed. Current/journey,
decisions and learnings updated. TODO unchanged: no deferred implementation or temporary dual path.
See ../reports/goal-continuation-offline-20261001.md.
