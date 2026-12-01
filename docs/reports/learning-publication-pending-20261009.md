# Learning retains research when the inquiry pool is full — 2026-10-09

Roadmap step 2 is implemented. At the unchanged 100-open tenant cap, a valid new-inquiry result
now reports `publication_pending`. Its exact acknowledged result, sources, Search and explanation
remain in the existing journals; its seed stays unfinished. Other selected questions can finish.
After supported closure frees space, normal recovery retries the saved publication without a
model call or repeated Search. Existing exact-question reuse still precedes capacity enforcement.

The [Alpen335 failure](learning-alpen335-20261009.md) occurred after the model had submitted its
research: the Investigation store raised `InvestigationCapacityExceeded`, interrupting publication
and pass completion. The new regression reproduces that exception on the original code with a
real 100-row pool created through normal store admission. This repair changes handling of that
known resource condition, not the research judgment or inquiry-selection policy.

## Requirement -> affected paths -> executed proof -> remaining gaps

Requirement: retain acknowledged research at capacity, distinguish it from published work and
indeterminate reasoning, preserve independent siblings, and recover the same result under current
authority without another invocation.

| Boundary | Change and executed proof |
| --- | --- |
| Shared publication | `_apply_final_output` catches only `InvestigationCapacityExceeded` from new-inquiry admission. It returns an explicit pending host receipt. `_complete_seed` leaves that seed testing, with no terminal outcome; its completed attempt remains the durable publication journal. Other errors retain their existing behavior. Standalone publication and fresh-loop recovery pass. Batched outputs use this same `submit_question` boundary. |
| Native conversation and MCP | The receipt says pending, supplies the exact seed and explains that research is saved. Provider tools freeze that final output and return a stable receipt for an identical submission; they do not treat it as published or permit new exploration. Actual local MCP material reads, Search, explanation checkpoint, normal wrong-quote correction, pending submission and a successful sibling all pass. |
| Whole-pass aggregation | `pending_publication_seed_ids` names the pending outcomes. A pass with only waiting publication reports `publication_pending`. A real research checkpoint still reports `budget_paused`, with separate unfinished research IDs. Explicit budget continuation retries acknowledged publication first and invokes the provider only for unfinished research. Mixed pending/budget and accepted-sibling cases pass. |
| Restart and interruption | Repeated retries while full return pending without new model or Search work. A supported store closure frees one fixture slot; a fresh loop publishes the original result and replays it. Interruptions after inquiry commit and after seed completion recover without duplicate openings or another invocation. |
| Worker | Existing job classification, inspection and explicit recovery accept `publication_pending`. The current job stops; ordinary polling is not due, rather than retrying it. Explicit retry while full remains pending. Fresh worker recovery after supported closure completes with no model call and preserves prior receipts in recovery history. No dispatcher, cadence or adoption change. |
| Authority and capacity | Original Evidence revoked before retry denies publication with no model invocation. Existing inquiry/access/novelty/deduplication and native recovery tests pass. Ordinary intake still raises at capacity; no question is automatically closed, expired or discarded to make room. |
| Persistence/contracts | Forward migration078 extends existing pass/job status constraints only. No column or table is added. Clean application and replay of all122 current migrations pass. Two generated host receipt surfaces change; model request/output protocol v37 and prompt49 stay unchanged. Historical budget/accepted receipts remain readable. |

129 distinct scoped cases pass in the composed final receipt, plus scoped lint/format, strict
typing of four runtime files and generated public contract verification. The broad invocation had
128 passes and one stale migration-count failure. Its earlier reauthorization test was then
strengthened to hydrate the exact saved JSON and assert expected authority errors/no invocation;
the final two cases replace those original memberships once each. Separate core/MCP receipts are
preserved but not counted again.

These are provider-free mechanics with controlled observations and scripted judgments. They do
not establish live failure incidence, question value, deep mechanism discovery, founder usefulness
or production operation. No historical Alpen paid session was replayed or continued, no canonical
database was written and no worker process was started, stopped or modified by this step.

## Preserved failed approaches and corrections

- Baseline: normal admission filled the pool; Search and research were acknowledged; publication
  failed with the real capacity exception. Preserve `baseline.xml`.
- An intermediate attempt used `learning_seeds.error_code` as a pending marker. Its existing
  constraint permits an error only for a failed seed; all eight expanded cases caught the mistake.
  Removed that marker instead of weakening the constraint. Pending state lives in the existing
  pass/job receipt; standalone inspection recognizes the completed inquiry attempt directly.
- The pre-task manifest already had121 migrations while its count test expected120. After adding
  migration078, the correct count is122. A follow-up mistakenly treated the imported `MIGRATIONS`
  directory Path as a collection; corrected the assertion to the verified count.
- A stronger test initially hydrated strict saved JSON with `model_validate`, which rejects lists
  for tuple fields. Corrected it to the same `model_validate_json` path used by runtime recovery.
  Both test mistakes remain in `final-corrections.xml`; final cases pass.
- A read-only direct contract-module comparison stalled; terminated only that owned diagnostic
  process. Direct snapshot generation/verification succeeded. The before/after artifact confirms
  only `ScientificLearningSeedOutcome` and `NativeLearningPassOutcome` change.

## Lifecycle and adoption

Added one forward migration, one focused workflow test module, the scoped plan/report and versioned
proofs. Modified four runtime files: scientific publication/aggregation/inspection, worker
classification/recovery, provider final-result handling and compact host receipts. Extended the
actual MCP test with a capacity case, corrected the existing migration-count assertion, and updated
the two generated public host receipt surfaces. Superseded exception-only handling of this known
capacity condition. Removed the attempted error marker now; retained no temporary path.

Deliberately preserve the Investigation store/writer, strict100 cap, original questions and
statuses, source and admission authority, model protocol/prompts, historical migrations/receipts,
configuration, dependencies, worker cadence and explicit recovery/budget controls. No second
queue, background process, backfill, flag or cleanup deferral. Disposable test databases were
ordinary creations, not continuation TEMPLATE copies.

Migration078 is required before adopting the new pass/job states on an existing database; it was
executed only on disposable qualification targets here. Updated current/journey/decision/lesson
and the current runtime runbook. TODO has no meaningful change: no separately recorded item is
closed and no implementation cleanup or new deferral was agreed.

Next is independent worker wiring/adoption in normal source processing. Live semantic quality,
longitudinal company understanding, initially unknown-payoff clue rediscovery, direct-agent value
comparison and production operation remain separate roadmap gates. A pending result is preserved
research awaiting publication, not an answered question.

Proof: [verification](../../artifacts/learning-publication-pending-20261009/verification.json),
[composed final cases](../../artifacts/learning-publication-pending-20261009/qualified-composed.xml),
[baseline](../../artifacts/learning-publication-pending-20261009/baseline.xml),
[task change](../../artifacts/learning-publication-pending-20261009/task-change.diff),
[contract changes](../../artifacts/learning-publication-pending-20261009/public-contract-change.json),
[plan](../plans/fyralis-v1-learning-publication-pending-20261009.md).
