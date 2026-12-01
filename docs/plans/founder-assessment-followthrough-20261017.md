# Founder assessment follow-through — 2026-10-17

## Requirement and scope

Continue the existing full product/core integration work after the isolated Alpen qualification.
The eight-call allowance is closed. No model calls, original/isolated Alpen company-data writes,
paused-run recovery, canonical backfill or host replacement is admitted in this engineering pass.
Use current saved data and native controlled providers. See
[prior journey](founder-alpen-journey-20261017.md),
[current proof and limits](../reports/founder-alpen-journey-20261017.md), and the complete-wire,
feedback-scheduling and private-receipt decisions in `../learnings/decisions.md` and `learnings.md`.

Two evidenced requirements govern this pass:

1. A founder with read-only access can tell whether an assessment is queued, updating or failed,
   even when safety withdraws the older assessment. Existing saved-report acknowledgement and
   list/detail consumers must agree. Completion must appear through existing read invalidation.
2. Bounded feedback maintenance must not claim completion when completed native feedback still
   has eligible Goal refreshes waiting for scheduling. Existing Decision sources can affect several
   Goals, while completed-refresh discovery is bounded. Verify this exact boundary before fixing it.

## Affected paths and ownership

- Status agent: native `GoalGapRead.refresh_state` → frontend type → GoalBrief, savedGoalCondition,
  factual receipt. Inspect existing `useFocus` polling, product event token and invalidation; add no
  new background mechanism where the current paths already cover worker publication.
- Root: `GoalFeedbackMaintenance` completed-source discovery/automatic refresh receipts → pending
  result → existing `run_current.py` refresh/Learning/watch ordering. Native Decision/clarification
  source paths, bounded recovery, scope/closed-Goal and idle tests are directly affected.
- Contract audit agent: inspect the previously repaired provider/source/Person closure for remaining
  concrete mismatches across full packets, deltas, correction, persistence and authorized reads.
  No speculative framework or broader contract change follows from the audit alone.

## Lifecycle before implementation

- Modify only the existing operational-status consumers and an evidenced missing completion check.
  Reuse existing `refresh_state`, query invalidation, automatic command receipts and native services.
- Add the smallest positive queued→running→current, failure→explicit recovery, stale/private safety
  and bounded multi-Goal scheduling checks supported by the actual changed boundaries.
- Supersede misleading unavailable/waiting/completed wording or results at those consumers. No
  replacement subsystem, compatibility switch, schema, migration, public contract, spending guard,
  polling policy, Goal/State writer, permission or source-attribution policy is added.
- Preserve the dirty checkout, all frozen runtimes, failed and published assessments, closed ledgers,
  existing real/synthetic previews and the isolated inspection copy. No new full database copy.
- Controlled proof files are under `artifacts/founder-assessment-followthrough-20261017-01/`.
  Temporary native test databases use existing fixture lifecycle. No serving process is planned.

## Gates and limits

First reproduce the actual missing status/completion boundary, then prove intended successful
continuation through native output and actual frontend consumption. A rejection alone is not a
successful workflow. Use existing native publication/token/read proof for the exact dependency;
do not rerun unrelated suites or repair stalled Vitest infrastructure. Separate component rendering,
controlled native semantics, saved real-data inspection and live model/production claims.

At closeout update current/journey and meaningful decision/lesson or existing TODO status only;
report requirement → paths → proof → remaining gaps and actual retirement/preservation.

## Confirmed source variant before implementation

The audit reproduces a missing current State corroboration path. Native runtime already permits
corroborating original sources with the exact State pointer and retains their authorization in
saved inputs, but the provider compact entry, issued-handle/schema/decoder map and Gap admission
omit them. This is the same incomplete State-source closure family as the prior establishing-
support fix. Extend those existing producer/consumer paths to both typed source sets; preserve their
distinction, hidden raw content, exact State declaration and current access. Do not broaden Next/
outcome's consistently narrower native basis. Add the smallest positive corroboration native test
and rejection→explicit correction proof; no new schema, migration, retrieval or runtime policy.

## Confirmed bounded-completion repair before implementation

A real native two-Goal Decision source, successfully processed with `completed_no_change`, reproduces
`status=completed, pending=false` after scheduling only one Goal at limit1. Reuse the exact completed-
feedback candidate query for a one-row remaining-work probe at both completion exits. Return the
existing pending result while any eligible scheduling target remains; a later bounded call schedules
it without repeating source inference. Existing refresh/Learning operators already honor pending
before derived execution. No command identity, schema, scope, pause, dispatch or spending policy
changes. The native positive gate schedules both exact idempotent commands in two bounded passes,
publishes current assessments with the ordinary worker and proves idle/no source reprocessing.
