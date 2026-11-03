# Repository working instructions

These instructions apply to the entire repository.

## Before substantial work

Read `docs/learnings/current.md` for the current architecture, open defects and deferrals, then
read the relevant file under `docs/plans/`. Follow its links into `journey.md`, `decisions.md`,
`todo.md` and `learnings.md` when the change touches a recorded boundary. Historical records remain
mandatory evidence for the relevant decision, not a requirement to reread the entire archive.

Treat current code, migrations, tests and proof output as stronger evidence than planning prose.

## Fix requirements and verification

- Before a fix, state the violated requirement and inventory all existing affected producers,
  consumers and active wiring, including issuance, decoding, authorized reads, staging,
  publication and durable recovery where relevant. Do not assume the observed fixture covers
  every producer or that a guard rejecting an input completes the intended user interaction.
- When the same failure family recurs, consult earlier incidents and convert the shared lesson
  into executable gates before closing another isolated repair. Cover every known affected path
  with the smallest meaningful checks; do not repeat unrelated suites for test-count confidence.
- For intended correction paths, prove the original mistaken request can receive actionable
  feedback, undergo explicit correction and complete through the actual native boundary within
  authorized budgets. Preserve fault, authorization and publication rejection controls. A
  rejection-only assertion proves containment, not successful correction or live reliability.
- At closeout, report requirement -> affected paths -> executed proof -> remaining gaps. Identify
  unverified requirements and keep component, provider-free, live-model and production claims
  separate. Passing test counts or one recovered batch do not establish lower failure incidence.
- Keep the implementation minimal and verification broad enough for the evidenced impact. These
  proof requirements do not authorize paid calls, allowance increases, runtime policy changes or
  resumption of a human-paused run.

## Keep testing within the change's scope

- Only add or run tests for behavior affected by the requested change. Include a dependent path
  only when a concrete code, contract or data-flow dependency shows that the change affects it;
  general architectural proximity or possible future impact is not enough.
- Choose the smallest checks that prove the affected behavior. Before broadening verification,
  identify the specific changed boundary or observed regression that requires the additional
  checks. Do not run unrelated suites for reassurance or test-count confidence.
- Do not expand a backend task into frontend changes, browser checks or Vitest work unless the
  requested behavior requires a frontend change or an existing frontend contract is demonstrably
  affected. Adding an unsolicited UI enhancement does not justify that scope expansion.
- Do not investigate or repair unrelated test infrastructure, or make its failures a blocker for
  the requested work. Once the relevant checks pass, stop testing unless a new change or concrete
  unresolved failure justifies more verification.
- For documentation-only changes, review the edited text and run scoped diff/whitespace checks.
  Do not run application tests when no executable behavior or contract changed.

## Engineering simplicity

- Always choose the simplest engineering path that satisfies the current, evidenced requirement.
- Do not add abstractions, indirection, configurability or defensive guards for hypothetical future
  needs.
- Add complexity only when a concrete current requirement or observed failure justifies it, and use
  the smallest change that addresses it.
- Define and prove the smallest executable core before building persistence, projections,
  optimization, reporting or operational machinery around it. Keep later layers unimplemented
  until a named core gate demonstrates both their semantic value and their necessity.
- Do not let preparation for a possible later subsystem leak new schemas, background work, feature
  flags or compatibility paths into the current runtime before that subsystem is authorized.

## Significant-change lifecycle accounting

For every significant system change, make the replacement and cleanup lifecycle explicit before
implementation:

- List what will be added, modified, superseded, retired, deleted and deliberately preserved.
- Identify affected runtime paths, contracts, schemas, migrations, configuration, tests, proof
  artifacts and documentation. If a category has no change, say so instead of leaving it implicit.
- For any temporary compatibility path, feature flag, dual-read/dual-write behavior or deprecated
  contract, name its owner, the evidence required to remove it and the exact cleanup gate. Do not
  leave old and new paths active indefinitely.
- Preserve historical migrations, failed-run bundles and receipts that are evidence; replace them
  only with new versioned artifacts or migrations.
- Record intentionally postponed cleanup in `docs/learnings/todo.md`, and close implementation work
  with an explicit list of what was removed now versus what remains and why.
- Before closing the change, search for every producer and consumer of a superseded contract,
  including persistence readers/writers, composition roots, workflow classifiers, scripts,
  evaluation adapters, artifacts, tests, documentation and public snapshots. Current runtime paths
  must not continue using obsolete items silently.

## During work

- For every significant system change, scan its global consumers and keep an explicit inventory of
  what is added, changed, retired, preserved for compatibility and left for later cleanup. Update
  every active wiring path and remove obsolete use; do not leave two accidental architectures.
- Record a material ambiguity or design choice in `decisions.md` when it is resolved.
- Record an explicit agreement to postpone work in `todo.md` immediately.
- Preserve failed approaches, root causes and corrective guardrails for the closeout record.
- Keep proof claims narrow: component tests, provider-free integration, live-model quality and
  production operation are different states.

## Local independent database copies

The human's current physical-retention rule is lesson-first and based on actual recent working use;
old named keepers, copied `preexisting` catalogs and target-write denylists are not permanent keeps.
Use current working data by default. When a requested proof needs an isolated full copy, record its
source/target and why isolation is necessary, then include its retirement in that proof's closeout.
After preserving compact failure/model/tool/quality receipts, retire completed owned copies that
have no current consumer. Recheck exact local OID and active clients immediately before PostgreSQL
`DROP DATABASE`; do not force clients off or delete cluster files. Execute a final catalog check that
every retired target is absent, and record free space plus every retained owned copy's current use.
Do not make a full backup solely to delete a copy. Preserve original run evidence and human pauses.
This applies to independent repair, before/after, model, comparison and small synthetic databases;
continuation ancestry pruning alone does not cover them. Current examples/receipts are in
`docs/reports/database-cleanup-20261020.md`. No unattended scheduler is authorized by this rule.

## Local Alpen continuation databases

Each local PostgreSQL `CREATE DATABASE ... TEMPLATE` continuation is a full copy. After a new
continuation bundle and database have passed their preparation checks, run
`scripts/prune_alpen_continuation_databases.py` first as a dry run, then with `--apply` using the
trial directory as `--trial-root` and that bundle as `--head-bundle`. This is part of the
continuation handoff; do not accumulate every
superseded database as a checkpoint. The command keeps the head, one predecessor, paused or
unfinished runs, databases referenced by other run bundles, and any explicitly named extra
checkpoint. It checks the manifest/preparation lineage and active database connections before
dropping only superseded ancestors. Preserve all run bundles and receipts, and record the prune
receipt and resulting free space. Do not use file age or delete PostgreSQL data files directly for
this lineage cleanup. See `docs/plans/alpen-continuation-database-retention-20261006.md`.

## Before closing implementation work

- Update the current-position section and append a dated entry in `journey.md`.
- Update `learnings.md` only when the work produced a reusable lesson or invalidated an old one.
- Update `decisions.md` only for a material architectural or behavioral decision.
- Update `todo.md` only for explicitly deferred, resumed or completed work.
- Report which records changed, or state why a record did not need a meaningful update.

Do not make empty documentation edits merely to satisfy this checklist. Preserve history in dated
entries and decision/TODO status changes rather than deleting it.


## Consolidation and incoming-behavior preservation

Before merging, cherry-picking or consolidating a branch or saved working tree, inventory its
independent fixes, optimizations and substantive regression assertions against the actual incoming
revision. For each affected behavior, name the retained implementation, the proven current
replacement, or an explicit retirement reason and remaining gap. Include producers, consumers,
composition roots, transaction/recovery boundaries and declared test gates. Preserve dirty work
without treating one snapshot as a complete ordering of all independent changes.

Do not use blanket `--ours`, whole-directory restoration or a newer snapshot/prompt version as
proof that incoming behavior is superseded. Resolve independent behavior deliberately, including
cleanly merged changes that a directory restoration would overwrite. Commit ancestry, a successful
merge, equal selected snapshots and passing tests remaining after deleted coverage do not prove
behavior preservation.

Check that declared current test paths and selected pytest nodes exist and that meaningful prior
assertions survive in identified replacements. Run `make consolidation-check` before the affected
current/assimilation gate. Maintain `scripts/consolidation_guarantees.json` when replacing its
named implementation or assertion targets; a renamed test requires an explicit behavior mapping,
not removal of the tripwire. This focused inventory is not a claim to cover every future change.

When consolidation affects context preparation, reuse, graph discovery, batching or other
computational work, preserve exact fresh/reused results, fresh authority checks, invalidation,
failed-transaction behavior and bounded work-count assertions. Use an authorized existing-data
scale/performance comparison for the affected complete operation before claiming latency is
preserved; tiny fixtures and an output-size limit do not bound accumulated-history work. Record
unexecuted scale/live gates honestly. These requirements do not authorize company/model calls,
allowance increases, data copies, paused-run resumption or changing frozen runtimes.

If a checkout does not yet contain this gate, state that fact and perform the equivalent incoming
implementation, assertion and test-target checks; absence is not a passing result. Carry the
checker, manifest and gate wiring when consolidating their affected behavior. Updating instructions
alone does not promote runtime code into another checkout.
