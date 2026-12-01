# Simplify repeated assimilation read work

The user authorizes the simplest first changes from the host-latency investigation, then asks
for parallel work. The requirement is to remove repeated calculations and reads, preserve exact
knowledge/authority/publication/replay behavior, and measure the actual affected operation.
Alpen stays paused, company APIs disabled, and existing data/frozen candidates/budgets unchanged.
No new model calls, allowance, worker, full Alpen copy or production setting is part of this step.

## Small executable core and lifecycle

- Add only operation-local pure scoring/packing helpers and focused primitive-work assertions.
  The existing routing function remains its public entry point. A prepared score value is passed
  within a call; it is not a cache or persistence layer and has no invalidation policy.
- Modify State context projection to score once for baseline and retained packing. Reuse an
  already projected view during retention bookkeeping only if exact fixed-point parity is proven.
  Keep the existing fixed-point behavior if that invariant does not hold.
- Remove discarded current-head entry hydration in `load_history` where the loaded values are
  not consumed. Keep current version/effect integrity, legacy source checks and the one existing
  bounded candidate-union authorization. No new history/batch API or cache is required.
- Strengthen the existing composed native correction/publication/replay gate with actual scoring,
  tokenization and packing work. Preserve every old meaningful assertion and consolidation ID.
- Preserve actual source/identity/State/Goal admission, fresh current rights, metadata changes,
  same-count mutation detection, retained entries/fair owner reads, rollback, canonical writer,
  immutable history, completed replay and finite author correction. No compatibility path retires.
- No schema, migration, public contract, dependency, frontend, feature flag, background service or
  runtime policy change. Existing global freshness/stamp behavior remains unless a smaller
  concrete change has independent proof; do not introduce another layer to manage the pipeline.

Affected producers/consumers: public State routing and selective owner reads, `_identity_turn`,
baseline/retained/required-entry packing, ordinary prepared advancement and created-identity
publication preparation; history reads, admission source/current-State checks, current Goal/native
tool delivery, fresh publication and durable cold replay. Root owns runtime integration and records;
parallel agents own the pure router, discarded read removal and existing full-flow gate respectively.
Dirty independent work is preserved. There is no branch merge or whole-directory restoration.

The later broad lexical ranking and per-dependency caching proposals are not implemented merely
because they appeared in the investigation. Start with fewer passes through existing machinery,
then use measurements to identify the remaining evidenced requirement. Do not claim45s from a
helper speedup or narrow synthetic result.

## Ordered proof

1. Exact pure routing parity for successful packing, provenance/correction/semantic paths, fair
   owner selection, invalid input ordering, required-entry overflow and displacement budgets.
   Count scoring/tokenization separately from cheap repeated packing.
2. Successful history/current-head reads retain exact contents, order/time cutoffs, immutable
   support and current-rights behavior, while the discarded authorization batch disappears.
3. Run `make consolidation-check`, updating changed named implementation/test fingerprints with
   an explicit same-behavior mapping, then the affected real native correction→late read→one
   publication→cold replay gate and its mutation/authority/fault controls. Do not run unrelated suites.
4. Once source is stable, run fresh-process provider-forbidden before/after read/stage trajectories
   on the stopped source under server-enforced read-only access. Freeze native `batch.members`
   source order and compare complete initial prompts and all normalized native results. Serialize
   performance measurements; keep instrumentation overhead and omitted writers explicit.
5. Preserve compact original failure/timing/context receipts and fresh source/frozen/accounting
   checks. If a synthetic fixture database is created, retain compact proof and retire it under
   exact identity/zero-client rules. No Alpen database copy is needed for the read-only comparison.

Close with requirement → changed paths → executed proof → remaining gaps, record removed work
versus retained paths, and update Current/Journey plus material Decision/Learning/TODO records.
No measured reduction establishes live-model quality, production reliability or a physical floor.
