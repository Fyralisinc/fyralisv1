# Native Learning depth and resumable tool budgets — 2026-10-08

The default background Learning worker now allows useful investigation beyond three Search
rounds. Four discovery slots remain a scheduling boundary; their native session shares the
existing 128-tool allowance and provider deadline. Tool exhaustion checkpoints unfinished
research as `budget_paused`, rather than forcing a semantic judgment. Explicit `resume-learning`
continues the same selected questions and frozen snapshot after reauthorizing saved material.

This is a provider-free implementation qualification. It does not establish deeper live-model
discoveries, complete explanations, founder value or production operation.

## Changed behavior

- Current native whole-pass questions receive `search_round_limit: null` and material delivery
  reports `remaining_search_rounds: null`. Search ordinals, saved rounds and outcome counts can
  exceed three. Each read's breadth stops growing at the former third-round envelope.
- The existing aggregate MCP guard acknowledges one checkpoint before refusing the next tool
  and terminating the provider through its abort callback. The receipt names the unexecuted
  tool/arguments and the exact issued-context digests. Conversations already durably contain
  Search rationales, source results and any working explanation. Every checkpoint remains in
  the pass history; no final assessment is manufactured.
- A paused job remains paused under ordinary polling. An explicit continuation opens a fresh
  provider session, reissues the saved research, and works only on unfinished selected seeds.
  Discovery and accepted siblings are preserved. Prior hidden reasoning is unavailable.
- Saved State histories, including Search-added histories, original evidence, Goals and inquiry
  access are checked before exposure. Changed checkpoint digests cannot restart research.
  Acknowledged publication still recovers without another model call. Uncheckpointed timeout,
  transport failure and ambiguous publication boundaries retain their existing refusal behavior.
- Working explanations must still be refreshed after Search before publication. Existing
  grounding, quotes, falsification, ownership and admission requirements are unchanged.

## Lifecycle and consumers

| Category | Final change and preservation |
| --- | --- |
| Runtime | Modified `PostgresScientificLearningLoop`, `BackgroundLearningWorker`, native Codex pass and scripted provider. The default worker uses this path; no second worker, queue or fallback was added. |
| Contracts | Modified Search/count/material contracts and exported native pass outcome/question plus the budget-pause exception through the public package. Added explicit paused outcome IDs and resumed-context metadata. |
| Persistence | Added migration `semantic_runs/076_learning_depth_budget.sql` to the manifest: v36 admission, pause states and checkpoint history on existing pass/job tables. Conversations and attempts retain the same journals. No new table or writer. |
| Configuration | Preserved four questions, 128 aggregate tools, provider settings/deadlines, correction allowances and per-read envelopes. No new flag or tuning abstraction. |
| Tests | Added deep continuation, repeated checkpoints, access/digest refusal, worker polling and MCP budget tests; updated provider continuation wiring, helpers, CLI selection description and migration-count expectation. |
| Public snapshot | Regenerated against current checkout. Added the native pass outcome and updated four Learning model surfaces. Also refreshed 43 pre-existing non-Learning schema drifts; their source implementations were not changed here. No contract was removed. |
| Documentation/proof | Added the plan, this report and core test log; updated current, journey, decision, reusable lesson and current-system runbook. |
| Removed/superseded now | Removed the current native per-question three-Search ceiling and the finite remaining-Search presentation. Replaced stale runbook/CLI descriptions claiming default standalone selection. Corrected one pre-existing duplicate type annotation in the touched provider without changing behavior. |
| Deliberately retained | Explicit standalone/component APIs retain finite budgets, and frozen historical requests retain their original allowances. These are supported evaluation entry points, not temporary fallback paths. Historical migrations, failed runs and receipts remain evidence. |
| Deferred cleanup | None introduced. `todo.md` was not changed: no new postponement was agreed and existing live semantic gates remain open. |

The consumer scan covered runtime publication/recovery, provider material/wire/handle delivery,
aggregate guard and usage-budget adapters, worker/CLI wiring, tests, migration registration,
public contracts and current runbook claims. `source_search_enabled` applies the new native
allowance only to the current contract; historical requests are not silently upgraded.

## Validation

The saved core log is
[`artifacts/learning-depth-budget-20261008/core-tests.txt`](../../artifacts/learning-depth-budget-20261008/core-tests.txt).

- **59 core tests passed in 51.68 seconds.** They exercise native questions through six Searches
  and repeated checkpoints through eight, retained learned siblings, no-call replay, explicit
  worker continuation, revoked access and changed-digest refusal, the real local MCP guard at
  tools 129/130, resumed Codex material/prompt wiring, all 120 migrations/replay and contract
  snapshots. All model responses are scripted; no paid/live model calls ran.
- **41 adjacent provider/recovery tests passed**, covering exploration, read boundaries,
  submission repair, unified Learning, timeout refusal and temporal recovery.
- **87 of 88 broader adjacent tests passed.** The named Jira-family source-budget test still
  expects first-read expansion above 8,000 characters and receives 8,000. Re-executing that exact
  test with the saved pre-task Learning module produces the same failure in 1.34 seconds.
  This is an existing source-family coverage limitation, outside the depth-only change.
- Scoped Ruff format/check and **mypy over all six changed runtime files pass**. Contract
  snapshot checking passes. The repository-wide architecture check still reports 17 existing
  cross-component imports in `semantic_workspace.py`, `shared_identity_batch.py` and
  `state_review_session.py`; touched files introduce no remaining violation. This is not a
  clean full-repository check claim.

The initial cold test run encountered slow dependency-file imports; one pre-existing MCP
startup test missed readiness and then shutdown. Its unchanged readiness/shutdown limits pass
after the local import cache is warm. Earlier attempts stopped during imports, before test
collection, and are not counted as passing baselines. No runtime timeout was loosened.

Pre-task dirty bytes were preserved in the task backup named by `validation.json`. The current
manifest had 119 registered migrations before this task and has 120 after it; the affected test's
older hard-coded expectation of 99 was brought up to date. Existing dirty work was preserved.
No company database migration, deployment, Alpen continuation or live worker resumption ran.

## Core gate command

```sh
PYTHONPYCACHEPREFIX=/tmp/fyralis-learning-depth-importtrace PYTHONPATH=src:. \
uv run --no-sync pytest \
  -o 'addopts=--strict-markers --strict-config --import-mode=importlib' -q \
  tests/semantic_loop/test_learning_depth_budget.py \
  tests/providers/test_learning_native_budget.py \
  tests/semantic_loop/test_native_learning_pass.py \
  tests/app/test_native_learning_worker_pilot.py \
  tests/semantic_loop/test_learning_expandable_context.py \
  tests/providers/test_learning_selection_preparation.py \
  tests/db/test_migrations.py tests/architecture/test_contract_snapshot.py
```
