# Native read, identity and publication performance repair — 2026-10-28

The three evidenced causes are repaired in the existing native assimilation path. Historical
reads retain prepared State, read-only reviewers acquire original evidence without rebuilding
author State or forcing another writer preview, and genuinely new empty identities reuse old
State discovery while refreshing authority, metadata, history and routing. No persistent cache,
alternate reader, new ledger, model pass or production policy was introduced.

Checkout: `codex/alpen-harness-live-loop-20261024`, HEAD
`3bdd37ceb5c26fdd11249e066818440daf4e87d3`, with preexisting dirty work preserved.
The task's observed working-copy snapshot was captured after delegation began; it is not claimed
as an untouched before snapshot. The earlier frozen713 runtime and investigation receipts remain
the independent comparison. Plan: [requirements and lifecycle](../plans/native-latency-core-repair-20261028.md).

## Requirement → affected paths → executed proof

| Requirement | Existing paths changed | Executed proof |
| --- | --- | --- |
| Adding an older original must not rebuild unchanged State, and reused delivery must equal fresh delivery. | Native source acquisition → exact hydration → `advance_identity_context` → author/correction handoff and recovery. | Compare unchanged old records by handle instead of tuple prefix, preserve current hydration order, and retain real metadata/root invalidation. Actual MCP newer→older reads, repeat/recovery, same-count edit, revocation, transaction and fresh-parity controls pass. |
| Reviewer originals must remain usable without invalidating an unchanged writer preview. | Existing acquired-source ledger → reviewer reader/`review_turn` → current review validation → final atomic admission and cold replay. | Actual source-only review reads cause zero additional State preparation or previews. Publication still checks new State and current access. Reviewer Search, corrective acquisition and withdrawal controls remain; completed replay checks all acquired originals under current rights. |
| Fresh empty identities must not repeat broad discovery merely because identity watermarks advance. | Atomic admission's preidentity preparation → existing identity acceptance/registry → `prepare_turn` → existing State loader/history/turn projection. | Same transaction and actual registry creation are required. Fresh source, inquiry, Goals, identity metadata, support visibility, selected State and history are checked. New names rerender routing. Current creation, exact-fresh parity, stale-ID, rollback, changed old owner/State, legacy summary and withdrawal controls pass. |
| The whole successful interaction must have bounded work. | Existing native SDK staging fixture, full-flow tests, Makefile, consolidation manifest/checker. | Composed actual tool flow includes existing-owner lookup, fresh identity, multiple older author/reviewer reads, actionable wrong-owner correction, independent review, atomic publication and two cold provider-forbidden replays. Disabling advancement still completes publication/replay but fails the work budget. |

Two adjacent gaps found while following these paths were also closed. An exact State read of an
already loaded owner now reuses discovery; a genuinely new effective root still rebuilds. Completed
replay now freshly checks the full acquired-original membership, including originals not used in
the final write. Withdrawal denies replay; restoring exact current rights permits zero-provider
replay. These use the existing State selection and evidence authorization machinery.

## Bounded full-flow work gate

The composed witness originally required five cold State preparations. It now requires exactly
two: initial preparation and a genuinely changed lookup scope. Identity staging, amendment and
publication each perform one lighter fresh revalidation instead of rebuilding discovery. Older
author/reviewer reads add no cold preparation; reviewer reads add no identity revalidation or
writer preview. Two previews correspond to the two actual author stage attempts.

The removal control completes the same canonical flow but incurs24 cold preparations and fails
the budget. The original no-change/match/widen modes retain their prior meaningful assertions;
the new path does not replace them. Stored State, Goals, siblings, exact support, bindings and
replayed canonical rows are checked, rather than only rejection and elapsed time.

The existing consolidation gate now has36 non-removable obligations. All prior35 incoming-history
obligations remain. Reviewed mappings explicitly replace old rebuild expectations with stricter
reuse expectations and retain separate real-change invalidation assertions. The main witness,
fixtures, creation/authority controls and removal control are pinned in that gate and wired into
the existing assimilation integration targets. No second performance runner was added.

## Read-only Alpen measurement

The same captured real-data source acquisition sequence used
`fyralis_nine_live_20261026_01`, OID572062845, with server-enforced read-only access, forbidden
providers and recovery persistence disabled. Scope:19 selected owners,65 selected State entries,
30 Goals,56 direct roots and two prior Searches. Initial loading inspected3,031 entries across59
targets. No database copy or original-data writer was used.

| Complete captured operation/phase | Before | Repaired | Current shared runtime |
| --- | ---: | ---: | ---: |
| Entire captured acquisition sequence |43.282s|26.267s|31.964s|
| Initial cold context |20.950s|21.452s|26.156s|
| First original acquisition |2.126s|2.001s|2.638s|
| Older original acquisition |19.161s|1.815s|2.111s|
| Repeat acquisition |0.560s|0.431s|0.411s|
| Cold preparations in sequence |2|1|1|

Before the independent change described below, the repaired final context is byte-identical to
the previous full fresh result. The first-source
intermediate now follows fresh hydration order instead of the old incremental handle order;
an additional independent full fresh preparation matches the repaired intermediate exactly.
Its30.757s runtime is an output oracle under concurrent load, not a speed comparison.

During closeout, an independent edit added source-context originals to discovery/routing and
initial model evidence. It was preserved; its exact delta was recorded and its import order
normalized. Those semantics change output bytes, so old whole-file/hash claims were not reused.
The current shared runtime was measured again (last table column): one cold preparation remains,
and an additional full fresh two-source oracle matches the final reused turn exactly
(`85685976b63d525b291ff197b3c7c48c15fe5aa92dc3a09865544b308315b054`). Cold time varied under
concurrent load; the removed rebuild and exact fresh parity are the robust conclusions.

This measures the entire affected read sequence, not the full801-second real-model batch or its
writer. It does **not** establish a sub45-second complete non-LLM operation, current full-batch
latency, lower model repair incidence or production reliability. Cold lexical/State preparation
still has real cost; this repair removes repeated work under proved unchanged dependencies.

## Verification and retained failures

- Latest results across the combined affected-path receipts cover102 distinct nodes, all passing,
  including five complete-flow/mutation cases and11 creation/parity/fault controls. A45-node
  compatibility check passed after the independent source edit; a final16-node complete-flow and
  creation gate passed with all five named source/test files unchanged before/after execution. Provider/company/embedding calls are forbidden by the fixtures.
- The first fast-fail affected-path run stopped after42 passes on an old test requiring one cold
  rebuild for a fresh empty identity. It was updated to require zero rebuilds and exactly zero
  discovery work in both admissions; all canonical/replay assertions remain. The44-node remainder
  then passed, including that corrected node. The failed receipt remains.
- Earlier creation diagnostics are retained: five cold preparations before repair, then two with
  an outdated broad identity-read bound, then successful composed work with explicit lighter reads.
- `make consolidation-check` passes. Scoped mypy finds no issues in the two changed runtime
  modules. Ruff passes for the app changes, changed test files and checker. The large existing
  semantic runtime retains eight inherited Ruff findings; each offending line is identical in the
  observed earlier copy. No whole-repository lint/type cleanliness is claimed.
- The original composed proof recorded identical source/test hashes across execution. The later
  independent source delta has its own custody, fresh oracle and final stable-source16-node proof.
  Later assertion/fixture edits also have scoped proof/mapping; no stale whole-file claim is made.
  Test counts are supporting receipts, not a claim that every interaction is covered.

Compact receipts live under `artifacts/native-latency-core-repair-20261028/`:
`scale-comparison.json`, `preservation.json`, `catalog-closeout.json`, `affected-paths.xml`,
`affected-paths-remainder.xml`, `consolidation-final.log`, `types-qualified.log`, and
`lint-final-baseline-comparison.json`, `final-flow.xml`, `final-flow-source.json`,
`review-read-cost-final.json`, `final-fresh-oracle.json` and `closeout-summary.json`. Composed source hashes/work/mutation custody:
`artifacts/subject-run-latency-repair-20261028/composed-qualified-01-summary.json`.
Worker-specific cause1 and reviewer receipts remain in their versioned artifact directories.

## Preservation, lifecycle and remaining gaps

Read-only comparisons of25 table scopes in each of the source and two paused databases match
the preceding recorded closeout;8,755 frozen/runtime/control/receipt files also match. The exact
original database OIDs remain present; both preceding owned full proof copies remain absent.
No new full Alpen copy, paid/model/company/embedding call, writer replay against original data,
allowance increase, budget/pause edit, continuation or frozen-runtime promotion occurred.
Alpen remains stopped. Synthetic test databases use their existing fixture cleanup.

Added: focused creation/reviewer tests, composed work/removal witnesses, a36th consolidation
obligation, plan/report and compact receipts. Modified: two existing runtime modules, existing
tests, Make targets, checker/manifest and meaningful Current/Journey/Decisions/Learnings records.
Preserved independent edits: source-context discovery/routing and supporting evidence selection
in the runtime and State router; only its import order was normalized here.
Removed now: redundant reviewer-triggered preview, prefix-order dependency and the premature
exact-request gate preventing compatible reuse. Full preparation remains the authoritative
fallback for real changes; it is not a temporary compatibility architecture. No schema, migration,
public DTO/wire, provider binding, config, frontend or dependency changes. Historical failed-run
bundles, receipts, migrations, old dirty work and frozen runtimes are deliberately preserved.

Unverified: a new complete real-model Alpen operation and end-to-end45s host-work threshold;
standalone history-only support withdrawal is not separately isolated (fresh history refresh and
current-source withdrawal are covered). The preceding Alpen June17 learned-State omission is
also unchanged: no evidence backfill or semantic success is implied by a performance repair.
No feature deferral was agreed, so TODO has no new entry. No temporary path or cleanup flag was
introduced; no owned full-copy retirement is required for this task.
