# Ranked and expandable identity candidates — 2026-09-21

Initial compact identity orientation remains64 cards per source. SQL now orders exact canonical
label matches first, longer exact labels next, then canonical lexical rank and stable Object ID.
This happens before card truncation. Alias matches remain discoverable through the existing label
indexes and source-authorized alias filtering; no semantic embedding rank is introduced.

Repeated scoped lookups now exclude already returned cards and return subsequent candidates.
Prepared source contexts retain cumulative cards in existing request JSON. Shared batch sessions
retain source-specific delivered IDs in existing recovery JSON and explicitly report whether more
candidates are available. Existing issued IDs still govern match authority. Removed aggregate128
candidate rejection from lookup and trusted issuance. Existing name, tool/session and provider
budgets still apply; this is expandable discovery, not unlimited autonomous execution.

Only source-authorized matches consume a delivery slot. Reader obtains ranked matching IDs and
hydrates until65 eligible cards (64 plus an overflow witness); it does not hydrate the entire
registry. The SQL matching-ID result is currently materialized, so extremely broad name matches
still have database sort/ID-list cost. No company-scale latency claim is made. Exact trusted ID
rehydration is not silently cut to64. Excluded candidates are supplied only by trusted coordinator
or persisted prepared context, not by model arguments. Incomplete pages never issue complete
name-collision coverage. A completed scoped lookup remains distinct from global identity coverage.

## Verification

The focused44-test selection covers compact identity, shared batch integration and native tool
wiring. New database cases prove an exact canonical match survives150 lower-ID distractors;
prepared context expands64 ->128 ->151 with a service restart; shared lookup returns disjoint
64/64/23 pages, persists all151 issued IDs, and completed assimilation replays without another
model call. Existing private-identity, registry-fence, source-boundary and creation-check tests
remain included. Prompt-topology tests also passed in the preceding focused run. Ruff, focused
mypy and contract snapshot pass. No full-suite or new live-model quality/latency claim.

The first test run caught an old expectation that66 namesakes must stay incomplete after lookup.
Under paging the remaining two are delivered, so the test now requires all66 and a complete
scoped receipt; global coverage remains false. Failed test output was inspected before updating
that expected behavior. Historical live receipts and databases are unchanged.

## Lifecycle

Modified identity reader/service, shared batch lookup/recovery, existing tool descriptions and
focused tests. New prompt contracts v100/v101 freeze this behavior; v98/v99 remain readable as
historical preflights, not executable under the new runtime. No migration, new model tool, schema,
flag, provider or alternate architecture. Removed pre-ranking arbitrary ID cutoff and aggregate128
candidate rejection; retained initial64 delivery, authorization, registry fencing, incomplete
coverage and other session limits. Existing default noncompact256 orientation is unchanged.
Added report and updated plan/current/journey/decisions. No newly agreed postponement, so TODO
unchanged; reusable boundary recorded in decisions rather than duplicated in learnings. Concurrent
Learning edits preserved. Alpen remains paused. Missing-information recognition evaluation from
the prior audit remains separate and was not run here.
