# Goal changes, explicit restore and native replay — 2026-10-30

Latest disposition: reinstate the tested change after user clarification; the following rollback note records an interim misunderstanding, not the current API.

Subsequent disposition: the user requested reverting this interface experiment after live04
missed2M. The working Goal API is restored to its previous refresh flag; all proof/frozen evidence
below remains historical and unchanged. [Rollback](goal-read-deltas-revert-20261030.md).

Implemented on `codex/fyralis-consolidated-20261030`, base
`2a57424d419c621af18f6718ecc48e0a26f8a725`, preserving pre-existing dirty documentation/artifacts.
The [authorized scope](../plans/goal-read-deltas-20261030.md) is the read contract and native proof.
No paid runs, company APIs, Alpen continuation, frozen-runtime, budget or original-data changes.

## Requirement → affected paths → implementation

Ordinary Goal reads already used `ReconciliationDelta`; the saved live pass explicitly chose
`refresh=true` six times. Replace that ambiguous current tool argument with
`view: changes|restore`, default `changes`. Change native MCP schema/dispatch and the one shared
`CodexCliProvider._goal_reasoning_tools` callback used by Goal-only and combined Learning roots.
Guidance distinguishes status/time/Search/submission updates from lost-view recovery. Invalid
view values fail before delivery. Do not change delta fitting, canonical support/authority,
version admission, writers, correction allowances or recovery.

Ordinary reads omit unchanged context/catalog/schema/guidance. First delivery still contains the
initial view, and real Gap → Next transition still supplies its new schema. Explicit restore
reissues the entire bounded authorized working view even if the server previously delivered it;
it preserves source-read progress. Readiness, clock and source-status metadata still appear as
needed. No inference is made that an earlier message has vanished from the backend token history.

Retire the current refresh spelling; migrate23 explicit restore calls across five active test
files. All current script callers using `{}` retain ordinary changes. Searches of current source,
tests, scripts and public snapshot find no remaining old Goal-refresh call. Historical artifacts,
saved counterfactual probes and frozen code retain their original spelling intentionally.

## Executed proof

[Machine-readable proof](../../artifacts/goal-read-deltas-20261030/executed-proof.json),
[review mapping](../../artifacts/goal-read-deltas-20261030/consolidation-review.json) and native
JUnit/log files are in `artifacts/goal-read-deltas-20261030/`.

- `make consolidation-check` passes. Review retains every prior assertion/rejection in11 changed
  witnesses, adds the new contract assertions, and updates only reviewed fixture/body fingerprints
  and the two changed runtime-file fingerprints. No guarantee/test target was removed.
- Core gate:3 passes. Actual MCP schema defaults to changes, restricts views and has no refresh
  flag; an invalid value leaves first delivery intact. Unchanged default/explicit changes omit
  context, catalogs, schema and guidance. Search deltas reconstruct exactly the fresh view.
- Actual native SDK actor reads originals, preserves known275MB cost and Maya's attributed
  coordination role plus unknown delivery timing, receives a bad-citation rejection, explicitly
  corrects it and publishes Gap and Next. In both phases, ordinary reads remain deltas; erasing
  the receiver view and explicitly restoring yields exactly the retained view and read progress.
  A separate Next-delivery-fault case preserves the published Gap and failed Next state.
- Fresh-process cold proof for both successful completion and the injected failure passes:
  zero providers, zero SQL write attempts,143 unchanged canonical scopes each;831/424 read/control
  statements respectively. Provider and SQL write boundaries reject accidental work.
- Affected gate:22 passes, covering canonical-ID/body/revision changes, partial reads, revoked
  authority then successful correction, failed packet rollback, continuation scope/retry, bounded
 40K/100K envelopes, and six native Goal correction variants.
- The current one-question combined Learning → Gap → Next → restart gate separately passes.
  Total26 passing cases; these are controlled native authors, not live model behavior.

One additional two-question pending-research fixture fails at
`outcome["capability_writes"]` with `KeyError`. Repeat it with both complete baseline HEAD Goal
reader/registration methods restored **in memory** and obtain the identical failure. No working
source is reset. Its preceding Goal completion assertions pass in both variants. This is an
existing outcome/fixture discrepancy; its deeper cause remains undiagnosed here. Do not remove
the test, weaken its checks, label it obsolete or claim an all-green Learning suite.

## Preservation and lifecycle

All1,786 protected saved frozen-runtime/accounting/canonical/cold files match their initial hashes.
No original company database connection or worker/app restart; native tests use only empty
synthetic databases and local MCP transport. Existing fixture teardown checks exact OID and no
active clients before DROP; final catalog checks confirm all11 recorded owned test databases are
absent, with no retained owned copy. Free space is recorded in the retirement receipt.

Removed now: ambiguous current refresh argument and its23 active test uses. Added: explicit view
intent, native assertions and proof/report artifacts. Preserved: existing one-conversation model,
delta owner, full restore, source permissions, required dependencies, necessary comparisons,
publication/rollback/recovery, old evidence and all budgets/pauses. No new cache, registry,
reviewer, service, migration, persisted contract, configuration or frontend change.

Update current position and journey, record the small contract decision and reusable lesson,
and explicitly defer the earlier two-conversation design in TODO/its plan. No dual current
compatibility spelling or temporary runtime subsystem remains.

## Remaining gaps

No paid run or complete Alpen qualification is executed. This does not prove a real model will
avoid unnecessary explicit restores, a lower repair incidence,2M total input, comprehensive
semantic completeness or production reliability. The earlier two-contact handoff remains
unimplemented. The baseline two-question outcome discrepancy is reported, not repaired within
this read-contract change. Tiny/native timings are not complete Alpen latency measurements.
