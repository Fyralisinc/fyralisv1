# Goal Gap v3 and Goal Next v9 live qualification — 2026-09-19

## Result

A small live Goal → Gap → Next run passed on a fresh, migrated clone of the completed 238-record
Rook Systems database. The run used the current `goal-gap-v3` and `goal-next-v9` provider contracts,
searched original Evidence in both stages, released cited answers, and replayed the external Goal
declaration and completed Next with zero additional model calls.

Gap v3 produced five useful conditions: verified deletion lifecycle was unsatisfied; the written
answer was blocked on that verification; customer acknowledgment was unknown; preservation of the
accepted pilot scope and limitations was satisfied; and completion by September 15 remained unknown.
This correctly preserved the passed deadline without turning missing later Evidence into failure.
Every condition used original Evidence already cited by a factual released segment.

Next v9 selected the existing deletion-lifecycle Investigation as a factual Question. It correctly
declined to turn the unknown policy into executable work or a purge-time promise. Because the Next
was a Question, it produced no execution workstream; condition targeting remains required for Action
and child-Goal recommendations.

## Executed proof

- Source database `fyralis_rook238_d6f74275d6` remained unchanged. Isolated database
  `fyralis_rook_goal_v3_20260919` is preserved.
- Counts moved from 238 to 239 Evidence and zero to one Goal, Gap assessment and Next run. Objects
  remained 52 and State-entry versions remained 314.
- All four `gpt-5.6-sol` medium provider calls returned successfully. Requests 1–2 identify
  `goal-gap-v3`; requests 3–4 identify `goal-next-v9`.
- Usage was 140,794 reported input tokens, zero cached input, 4,930 output tokens and 2,414 reasoning
  output tokens. The four provider processes took 5.29, 60.03, 6.32 and 28.71 seconds.
- The hard four-call limit and 200,000 reported-input threshold held. Assimilation remained configured
  at the existing batch size of 20; no ingestion ran in this inherited-State qualification.
- A direct Product Focus read returned current Gap and Next, five assessment-scoped condition IDs and
  zero workstreams. This verifies the shape consumed by the frontend without another model call.

## Product projection repair

The first direct Product Focus read exposed a cross-scope temporal projection defect. Current State
was authorized through visible entry support, but its original access-scope history was not readable;
the trajectory attempted to load that private history and failed the whole Focus. Product projection
now preserves the authorized current State, uses it as the Start baseline when it predates the Goal,
and treats inaccessible older history as unavailable. Workstream evolution applies the same rule.
A focused regression covers this boundary.

## Proof boundary

This qualifies one live Rook Goal under the current Gap v3 and Next v9 contracts plus direct product
projection. It does not prove broad-corpus quality, Action/child-Goal condition targeting in a live
response, Next acceptance, Outcome feedback, correction, browser transport against this database,
deployment or production operation. Provider-free tests cover the typed Action/Goal targeting and
browser behavior separately; those claims are not promoted into this live receipt.

Receipts: `artifacts/rook-goal-v3-v9-live-20260919-01/`.

## Lifecycle

Added the isolated database, immutable receipt bundle, this report and one cross-scope projection
regression. Modified Product Focus only to degrade inaccessible history honestly while retaining
authorized current State. No schema, migration, provider contract, model budget, background worker,
command route or compatibility path was added. Historical receipts, source data and unrelated
working-tree changes remain preserved.
