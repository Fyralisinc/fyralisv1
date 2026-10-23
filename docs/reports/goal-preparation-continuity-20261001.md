# Prepared context continuity after Goal reads — 2026-10-01

## Implementation

Runtime commit `c703d50d58a1a27dd721f4c1b740c74963329623` preserves resolved identity/State
preparation while fresh Goal pages are merged into copied execution state. The same identity plan
is reapplied inside a short repeatable-read transaction, guarded by unchanged inputs, canonical
row versions, identity result and snapshot. All tentative writes roll back. Durable receipt saves
precede cache replacement; real changes trigger fresh preparation under the provisional identities.
Final publication retains authority and admission checks. A crash-recovery regression exposed and
fixed verification of Goal scopes before reconstructing their provisional Objects.

Removed: unconditional loss of resolved preparation after Goal lookup; duplicate fresh State reads
for unchanged prepared Goal sessions. Preserved: ordinary and staged lookup API, cold/recovery
preparation, canonical-change refresh, revocation rejection, identity/publication validation, all
previous receipts and databases. No schema, migration, provider-wire, model/configuration or feature
flag changes; no temporary compatibility path or postponed cleanup.

## Verification

136 focused tests passed: 78 application/Goal/database tests and 58 provider/shared-runner tests.
Coverage includes repeated and batched Goal queries, nonempty pagination parity with ordinary
lookups, immutable cached state, failed receipt saves, invalid requests, same-value canonical row
updates before and after lookups, entitlement revocation, and rollback/restart with one saved model
proposal. Mypy (236 files), repository Ruff, architecture and contract snapshot gates passed.
Consumer scan covered shared application sessions, ordinary and staged SemanticLoop lookups, native
MCP registration, all Codex provider callbacks and their regression tests. Public contracts unchanged.

## Live qualification V43: stopped, latency target unmeasured

An unchanged clone of the V35 checkpoint ran batch126 only, using the frozen runtime above and
unchanged gpt-6-sol/high. The first Search and document-navigation calls completed. The next document
request used `h_afd0d5e859fab221f202b5ca`, which appears in neither the initial input nor any prior
successful tool result. The host rejected it and the qualification guard stopped the worker.
It never reached identity resolution, Goal lookup or final publication, so this run neither validates
nor disproves the final-refresh latency improvement. Do not compare its incomplete runtime against
V42's successful 371.126s batch as a speedup. The generic document_read_unavailable diagnostic does
not explain the unissued handle by itself; saved request/delivery receipts establish this cause.

- One physical model call, zero repairs, one tool rejection.
- 115.047s runner wall; 87.289s provider wall including tools.
- 25.465s observed tool-window union; 61.824s provider outside those windows.
- 27.758s host outside provider. These are measured categories, not pure inference estimates.
- Three tool requests: Search and document navigation completed, second navigation rejected.
- Zero of17 planned routes published;125 previously complete batches and prior publications preserved.
- No usage/cost returned for the aborted provider call. No model-answer quality review.

V42 baseline final context refresh was12.093s; its final validation was0.244s. Integration tests prove
zero extra broad preparations across Goal reads and final publication with stable data; **live savings
remain unmeasured** because V43 stopped earlier. No additional live attempt or repair was launched.
Broad Alpen and heartbeat remain paused; batch127 was not started. Source DB counts and17pending
source routes are unchanged; frozen runtime file hashes match the manifest.

## Receipts and records

Artifacts: `/Users/rachinkalakheti/fyralis-company-trial-alpen/goal-preparation-continuity-qualification-20261001-43`.
See tests.xml, consumer-tests.xml, gate-acceptance.json, timing-breakdown.json, failure-analysis.json,
final-verification.json, preservation.json and original private batch receipts.
Current-position and journey records updated; decision records explain preparation continuity;
learnings record the recovery ordering failure. TODO unchanged: no agreed deferral or cleanup item.
