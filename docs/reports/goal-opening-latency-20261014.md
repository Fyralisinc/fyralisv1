# Goal opening: loading repair — 2026-10-14

## Requirement and observed failure

Opening a stored Goal must return its saved authorized status and next move without acquiring a
fresh model context. A stalled brief must leave loading and offer a successful explicit retry.

The ordinary Alpen brief spent 3.853 of 4.075 seconds building three discarded Retrieval contexts.
The audit Goal then exposed a larger saved-answer path: 31.505 seconds after removing those three
acquisitions, six complete authorization passes, 1,764 Evidence IDs, 181 Object IDs and 5,515 SQL
statements. These were saved reads, with no model call. A spinner and automatic retry obscured the
slow/failing request.

## Affected paths and lifecycle

- Product cards/personal/Focus, Goal Gap current-Goal selection, and Goal graph reads/commands now
  capture or validate a snapshot without acquiring company material. Existing cutoffs, principal,
  policy, entitlement and compiler-version checks remain.
- Saved Answering reauthorization uses the same snapshot validator. Exact Object visibility is
  batched with the existing identity predicate. Full Evidence closure access is still checked;
  only model-facing hydration is limited to exposed Evidence used by source descriptors.
- Evidence exact reads and Retrieval hydration expose the existing non-document branch to the
  query planner. Document sources still use existing entitlement functions. Identity/document
  revocation, current coverage, receipt digest, source descriptors and Goal history remain checked.
- The brief fetch has a 15-second deadline and no automatic retry. Its existing error/Try again
  interaction is reused. Correct the remaining “Read the full outcome” label to “Read the full goal.”
- Added one ObjectReader method and the snapshot method on Bootstrapper; updated affected tests
  and the existing support-hydration wrapper. No schema, migration, worker, data, inference,
  spending guard, paused-run, configuration or permission-cache changes. Next read logic and all
  six authorization passes remain. Actual question/inference acquisition remains.
- Removed redundant acquisition and individual Object metadata loading only from the affected
  saved-read paths. No dual path, feature flag or compatibility removal gate is introduced.

## Executed proof

Controlled PostgreSQL/component checks exercised:

- Snapshot capture without acquisition; supplied frozen cutoffs; rejected policy/access/version/
  future-cutoff inputs followed by a valid corrected request.
- Actual product HTTP cards, frozen pagination and brief reads while material acquisition is
  forbidden; existing held-lock read proof preserved.
- Maintained saved Gap/Next equality across personal/Focus, followed by source invalidation.
- Saved answer release/replay without new acquisition; answer/principal binding; changed source
  descriptor rejection; complete uncited private input revocation through Next.
- Bulk identity visibility for public/private/missing/duplicate/cross-tenant IDs and document
  revocation; document retrieval authorization and Evidence permission tightening.
- Existing support-hydration behavior through the updated wrapper.

These affected checks passed. Python typing, Ruff and public contract snapshot checks passed.
TypeScript and the production static preview bundle passed. The scoped Vitest attempt again
stalled after its RUN banner with no completed assertions; it was stopped after about 35 seconds
and remains **unverified**. No unrelated test-infrastructure repair or broad suite was attempted.

Read-only protected HTTP against `fyralis_goal_brief_live_20261013_02` measured:

| Path | Time | Saved result |
| --- | ---: | --- |
| Ordinary brief | 0.507 s | Unassessed, correctly retained |
| Audit brief | 9.325 s | Current Gap and current Next |
| Company page, 20 Goals | 4.527 s | Existing records |

The direct audit read measured 8.544 seconds. These are local observations, not production latency
guarantees. See [timing receipt](artifacts/founder-goal-understanding-20261014/goal-read-timings.json).

Browser verification uses the actual authenticated Alpen preview for the saved audit detail and
the actual frontend with an explicitly controlled existing Rook fixture for stalled-read recovery.
The controlled first read never resolves until the deadline; Try again issues a fresh request and
opens the Goal successfully. This demonstrates successful correction, not only timeout containment.

Screenshots: [loaded real audit](artifacts/founder-goal-understanding-20261014/goal-audit-loaded.png),
[controlled timeout](artifacts/founder-goal-understanding-20261014/goal-loading-timeout.png),
[successful explicit retry](artifacts/founder-goal-understanding-20261014/goal-loading-retry-success.png).

## Failed attempts and limits

The initial no-acquisition gate revealed an additional saved-answer bootstrap that marked an
otherwise current Gap unavailable. Removing only the three outer acquisitions did not resolve the
audit case. An intermediate batching change measured 36.341 seconds under concurrent checks;
it was not accepted as the latency fix. Profiling then isolated full-closure hydration and repeated
document membership functions. A source-descriptor test initially chose an empty bootstrap
context; selecting the actual source-bearing context corrected the fixture and the test passed.

The audit read still takes about nine seconds and catalog pages about four and a half seconds on
this host. The deadline makes a longer stall actionable; it does not make these paths instant.
No live model behavior, production reliability, complete semantic coverage, Simanta relationship
repair or new saved assessments are established. Existing company evidence and human pauses stay
unchanged. Full-context disclosure is outside the brief timeout change.

Current position and journey were updated; decisions and learnings record the saved-read boundary
and real-closure profiling lesson. TODO is unchanged because no new postponement was agreed.
