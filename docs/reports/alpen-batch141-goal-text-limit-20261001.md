# Alpen batch 141: native Goal text cap

V53 completed batch 139 in one model call with exact 19/19 route publication
and batch 140 in one call with exact 16/16. Batch 141 stopped after one call,
zero repairs and 0/21 routes published on
`goal_lookup_character_budget_exhausted`. The worker exited before any repair
call. V53 and all prior bundles and database clones remain preserved.

The saved MCP trace has six successful Goal lookups and a seventh rejected
cursor. The first call requested three issued scopes; later calls followed an
issued cursor through 32-item pages. Those responses introduced 176 distinct
Goal definitions with 48,565 characters of desired-state text; some returned
Goal handles were already defined before the first lookup. The next page
crossed the cumulative 64,000-character cap. This was not the
duplicate-version charging corrected at batch 132. The model had not exhausted
the shared tool-call allowance or per-page limit.

The fixed cap is retired; ordinary page, authority, cursor, snapshot and
shared tool-call limits remain. The native prompt's stale eight-query
instruction is removed. This report records mechanical behavior only; no
model answer was reviewed.

Focused provider-free Goal/MCP/shared-batch suites, three-source mypy, changed
file Ruff lint and format, architecture and contract checks pass. The failed
V53 database remains retryable; the isolated live continuation is a separate
gate.
