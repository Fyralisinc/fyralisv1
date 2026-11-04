# Repository working instructions

These instructions apply to the entire repository.

## Before substantial work

Read:

1. `docs/learnings/journey.md` for current implementation state;
2. `docs/learnings/decisions.md` for accepted design choices;
3. `docs/learnings/todo.md` for explicit deferrals;
4. `docs/learnings/learnings.md` for known engineering lessons; and
5. the relevant file under `docs/plans/`.

Treat current code, migrations, tests and proof output as stronger evidence than planning prose.

## MCP history/near-live change investigation

Before reviewing, debugging, extending or making completeness claims about the MCP historical and
near-live runtime change, read
`docs/plans/fyralis-v1-mcp-history-near-live-runtime-investigation.md` first. It defines the exact
difference between provider-free runtime completeness, bounded MCP source coverage, historical
coverage and live production qualification for that change.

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

## Before closing implementation work

- Update the current-position section and append a dated entry in `journey.md`.
- Update `learnings.md` only when the work produced a reusable lesson or invalidated an old one.
- Update `decisions.md` only for a material architectural or behavioral decision.
- Update `todo.md` only for explicitly deferred, resumed or completed work.
- Report which records changed, or state why a record did not need a meaningful update.

Do not make empty documentation edits merely to satisfy this checklist. Preserve history in dated
entries and decision/TODO status changes rather than deleting it.
