# Native Goal batch cardinality after Alpen batch 138

## Observed core

V52's second Goal call submitted nine already-issued Goal histories in one
batch. The host rejected it before any new receipt because the native per-call
limit was eight. One physical model call ended, zero repairs ran and 0/19
routes published. The first Goal call in that batch had six independent scopes
and succeeded. The eight-query cap did not express a page, text or access limit.

## Lifecycle

Modify native Goal schema, short-reference parsing, host validation, MCP
guidance and focused tests. Retire the exported per-call constant and its
error code. Preserve atomic all-member binding, ordered results and receipts,
one context refresh, page and 64,000-character cumulative text limits,
authorization, snapshot checks and the shared 32-call tool allowance. Preserve
the separate staged eight model-round allowance. No migration, persistence
schema, configuration, feature flag, compatibility path or deferred cleanup.
Historical V52 and earlier artifacts stay unchanged. The prior Goal budget
plan remains historical evidence; this plan supersedes its native item cap.

## Gates

First reproduce rejection of nine independent queries in the wire and host.
Then prove nine pass with one provider callback and ordered Goal results,
contiguous receipts, one host preparation and one MCP tool call. Verify empty,
invalid-scope and over-text cases still reject before publication. Run focused
provider-free integration, typing, lint, architecture and contract checks.
Only then clone V52 unchanged and retry frozen batch 138 with one physical
model call allowed and no repair call. Do not review answer contents.

## Closeout

Runtime `099dea03` passed 166 focused provider-free tests, typing, lint,
architecture and contracts. V53 cloned V52 without canonical edits and
completed batch 138 in one model call, zero repairs and exact 19/19 routes.
The model chose four Goal queries in the live retry; nine-query delivery is
covered by provider-free wire, provider, MCP and host tests. Batch 139 is
active under the one-call stop rule. Historical V52 and earlier artifacts
remain preserved. No postponed cleanup.

## Batch 160: Object scope cardinality follow-through

V65 completed batch 159 with exact 13/13 publication. Its first batch-160
model call then stopped after 65 seconds on an 11-Object Goal catalog request:
`GoalLookupCall.objects` still had an eight-item maximum, mirrored by the
model-facing Goal lookup schema. All 16 batch-160 routes remain pending and
no proposal or repair call exists. This is distinct from the per-tool query count
retired above, but has the same invalid cardinality premise: Goal output is
already bounded by page size, access controls and text budget.

Modify the shared Goal lookup contract, its seven exported public snapshot
projections and both native/staged wire schema variants to accept all unique
issued Object handles. Retire only the eight-Object
input cap and its `maxItems` schema property. Preserve issued-handle binding,
uniqueness, exact scope, pagination, page limits, access and snapshot checks,
existing receipts, model setting and the one-call stop rule. Add a regression
through real wire/MCP parsing and bounded host Goal page selection with 11
handles; prove unissued and duplicate handles still reject. No migration,
configuration, feature flag, compatibility path, persistence schema or deferred
cleanup. Preserve V65 and all prior bundles/DBs/receipts; resume from a fresh
isolated unchanged-data clone only after the provider-free gate passes.

### Batch160 provider-free closeout

Three new cross-boundary regressions and 87 relevant Goal/provider tests pass.
The full gate passes 592 tests, typing, architecture and contracts, with zero
live provider calls. The public snapshot removed only seven instances of the
same derived `maxItems: 8` property. The failed first full gate identified
that required snapshot update; the rerun passed. No cleanup was postponed.
