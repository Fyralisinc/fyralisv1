# Alpen batch 160 Goal Object scope stop

V65 batch159 completed in one semantic model call, zero repairs, exact 13/13
route publication in 296.099 seconds. Batch160 stopped inside its first model
call after 65.142 seconds. `lookup_goals` supplied 11 already bound Object
handles in the first query of a batch; `GoalLookupCall.objects` rejected more
than eight. No final model response or reusable proposal was saved, no repair
ran, and all 16 routes remain pending in preserved V65.

## Cause

The earlier nine-query incident retired a per-tool Goal query count but left
a separate eight-Object limit within each query. The native Goal schema copied
that same cap. This is a host contract mismatch: the store already bounds each
result page to 1–32 Goals, checks issued scope and access, and uses the existing
lookup text allowance. The eight input Objects did not define a page or
authority boundary. An 11-Object request was consequently rejected before
any Goal page or receipt was produced.

## Correction and lifecycle

Remove the eight-Object input cap from `GoalLookupCall` and the native/staged
Goal wire variants; update the seven derived public API snapshot projections. Keep uniqueness, issued-handle binding, access, snapshot,
page size, text allowance, ordered receipts and the shared 32 tool-call limit.
No schema, migration, config, model, prompt, compatibility path or dual runtime
is introduced. Historical V65 and earlier databases and receipts are preserved.
A new clone will use the corrected frozen runtime and reprocess batch160 with
one physical semantic call and stop before repair. The original V65 attempt
cannot be replayed because no proposal was saved.

## Proof boundary

The exact 11-handle shape fails against the old schema. Focused provider-free
tests check wire binding, actual MCP delivery in one tool call, a bounded host
Goal page, and rejection of unissued or duplicate handles. The three new
regressions pass, as do 87 relevant Goal/provider tests. The full required gate
and live continuation are separate checks; passing tests cannot establish
semantic answer quality or batch160 publication.

The first full gate's 187 focused tests, typing and architecture checks passed,
then the contract snapshot gate identified exactly seven `maxItems: 8` projections
of this same GoalLookupCall field. Regenerating the snapshot removed only those
seven properties. The full gate is rerun against the updated snapshot.

The corrected full provider-free gate passed 187 focused tests, typing,
architecture and contracts, then 405 integration tests: **592 tests total**
in 368.417 seconds, zero live provider calls. Scoped Ruff
lint/format and diff checks passed. Proof receipt:
`/Users/rachinkalakheti/fyralis-company-trial-alpen/recovery-cycle-audit-20261001/goal-object-scope-gate-v2.json`.
