# `scripts/run_current.py`

**Owner:** Alternate executable composition root. **Scope:** alternate_root.

Retain current runtime entry/config behavior in any adapter retirement inventory; a second entry root is not by itself dead code.

Current source: [scripts/run_current.py](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/scripts/run_current.py:1). SHA256 `ac6f7077ae949b2eee71ba1453ad5470fc8396d14202bdc95f11e233b1e4e761`. Whole file 814 lines; 12 selected functions and 0 selected classes. Shared-file exclusions are intentional, not claimed reviewed.

**Applicable component findings:** [L02](../03-removal-register.md#L02); [L15](../03-removal-register.md#L15); [L18](../03-removal-register.md#L18). These are component-level decisions; they do not classify each helper as deletable.

**Reconstruction custody:** The whole file matches the earlier source-semantic reconstruction.

## Functions

Declared contracts and direct syntax are extracted; semantic process descriptions are authored prior reconstruction or explicit current-delta review. Calls omit nested function bodies (those have separate entries). Raise lists omit exceptions propagated by callees. SQL names are literal-string candidates, not a complete query/transaction graph. Basename caller counts are navigation, not resolved reachability.

### `main`

[Current source L39–810](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/scripts/run_current.py:39). **Source-matched prior reconstruction.**

**Input contract:** `main(argv: list[str] | None=None)`.

**Output contract:** `int`. Explicit return shapes: `0`; `0`; `0`; `0 if result.acknowledged and result.batch.status == 'complete' else 1`; `0`; `1`; `0`; `0`; `1 if failed else 0`; `0 if reviewed['status'] in {'completed', 'idle'} else 1`; `0 if reviewed['status'] in {'completed', 'consolidated', 'not_due'} else 1`; `0 if reviewed['status'] in {'reviewed', 'no_pairs'} else 1`; `0 if resumed['status'] in {'completed', 'running'} else 1`; `1`; `0`; `1`; `0`; `0`.

**Process / meaning:** `main` is the supported inspection/execution CLI. It validates action-specific scopes before composition: identity cursors only for identity review; Goal/correction flags only inspect/assimilate; refresh/feedback/personal/review/consolidation/Next/outcome owners must satisfy their explicit owner subsets; human declarations/clarifications need an actor and serve-goals; exact routes only assimilation; refresh/pass counts 1..16; host token ≥32 bytes and valid port. Saved runtime settings require tenant and override startup timeout/byte/token/pass defaults. Noninspection needs tenant/principal/DSN; execution needs explicit --authorize-live and new private receipts. Assimilation has distinct source/route membership bounds (eight ordinary versus one hundred exact prepared routes). Learning-status requires job ID but writes no receipts. Inspect composes selection without provider dispatch or database connection by this script's own nested connect.

**Direct call expressions:** `(gap_outcome.goal_review or {}).get`; `(gap_outcome.person_goal_review or {}).get`; `(maintenance.get(key) or {}).get`; `CodexCliConfig`; `CodexCliProvider`; `ConversationBudget`; `EvidenceId`; `GoalApiHttpApp`; `GoalFeedbackMaintenance`; `GoalHostPolicy`; `ObjectId`; `PrincipalContext`; `PrincipalId`; `RLock`; `RuntimeSettingsService`; `SecretStr`; `SemanticExecutionConfig`; `SharedIdentityBatchRunner`; `SharedIdentityBatchRunner(app, provider, app.config).run`; `TenantId`; `all`; `any`; `app.config.model_dump`; `app.goal_gap_worker.run_once`; `app.goal_gap_worker.run_once(principal, max_refreshes=args.max_gap_refreshes, goal_ids=tuple(args.goal_id), maintain_outcomes=bool(args.outcome_owner_object_id), defer_reasoning=app.goal_reasoning is not None).model_dump`; `app.goal_reviews.consolidate`; `app.goal_reviews.review`; `app.goal_reviews.run_once`; `app.learning_worker.inspect_job`; `app.learning_worker.resume_failed`; `app.learning_worker.review_identities`; `app.person_goals.prepare`; `app.person_goals.run_once`; `app.workflow_lease_duration.total_seconds`; `argparse.ArgumentParser`; `args.receipts.mkdir`; `asdict`; `atomic_contact_minimum`; `bool`; `cast`; `compose_runtime`; `count`; `feedback.run_once`; `feedback.run_once(principal, limit=args.max_gap_refreshes, goal_ids=tuple(args.goal_id)).model_dump`; `frozenset`; `gap_outcome.model_dump`; `goal_policy.model_dump`; `host_secret.encode`; `json.dumps`; `len`; `maintenance.get`; `os.environ.get`; `outcome.get`; `parser.add_argument`; `parser.error`; `parser.parse_args`; `partial`; `pause_goal_poll`; `principal.model_dump`; `print`; `result.model_dump`; `result.model_dump_json`; `run_learning`; `runtime_settings.active.model_dump`; `save`; `save_budget`; `set`; `sorted`; `time.monotonic`; `time.sleep`; `tuple`; `uvicorn.run`; `watch_stopped`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 349 repository call-name candidates; roots `{'scripts': 193, 'tests': 155, 'demo': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `4ce5ebd050792892c2e94d9ac592bf114899a15d564911e1b6815c3072360a44`. [Prior detailed dossier](../../../system-reconstruction/semantic/39-scripts.md#call-run-current-main-39).

### `main.connect`

[Current source L254–256](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/scripts/run_current.py:254). **Source-matched prior reconstruction.**

**Input contract:** `main.connect()`.

**Output contract:** `psycopg.Connection[Any]`. Explicit return shapes: `psycopg.connect(database_url)`.

**Process / meaning:** Nested `connect` opens the explicit FYRALIS_DATABASE_URL. `save` performs locked mode-0600 fsync/atomic replace only when receipts are enabled. `save_budget` persists usage and admission status. `hold` saves budget-paused reason/stage/charge state and explicitly requires accounted continuation without reset. `event` observes accounting and appends/persists custody. `run_process` reserves the exact prompt/schema before contact; nested `call_event` binds every diagnostic to that ordinal; nested `check_abort` combines host abort and actual observed byte/token check. Child overrides blank FYRALIS_GOAL_API_TOKEN. It saves request before dispatch, failure and charged holds on exceptions, always finishes that ordinal, copies final output and preserves unknown-usage hold; receipt errors attach to the primary exception. `stage_preflight` checks stage/correction contact feasibility without charge and records refusal.

**Direct call expressions:** `psycopg.connect`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 824 repository call-name candidates; roots `{'src': 104, 'scripts': 401, 'tests': 309, 'fyralis_evaluation': 7, 'demo': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `1c4db5b6b6b8f4f9979ac11cafe2959eedb2b7d00ad166f68d5362d5a775c980`. [Prior detailed dossier](../../../system-reconstruction/semantic/39-scripts.md#call-run-current-main-connect-254).

### `main.save`

[Current source L260–271](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/scripts/run_current.py:260). **Source-matched prior reconstruction.**

**Input contract:** `main.save(name: str, value: object)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Nested `connect` opens the explicit FYRALIS_DATABASE_URL. `save` performs locked mode-0600 fsync/atomic replace only when receipts are enabled. `save_budget` persists usage and admission status. `hold` saves budget-paused reason/stage/charge state and explicitly requires accounted continuation without reset. `event` observes accounting and appends/persists custody. `run_process` reserves the exact prompt/schema before contact; nested `call_event` binds every diagnostic to that ordinal; nested `check_abort` combines host abort and actual observed byte/token check. Child overrides blank FYRALIS_GOAL_API_TOKEN. It saves request before dispatch, failure and charged holds on exceptions, always finishes that ordinal, copies final output and preserves unknown-usage hold; receipt errors attach to the primary exception. `stage_preflight` checks stage/correction contact feasibility without charge and records refusal.

**Direct call expressions:** `json.dump`; `os.fdopen`; `os.fsync`; `os.open`; `os.replace`; `path.with_suffix`; `stream.fileno`; `stream.flush`; `stream.write`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 485 repository call-name candidates; roots `{'src': 7, 'scripts': 416, 'tests': 31, 'fyralis_evaluation': 26, 'demo': 5}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `c6829425a75be86478c54b93c24fa9c4666527d0a31e00f01990c363c4deaeba`. [Prior detailed dossier](../../../system-reconstruction/semantic/39-scripts.md#call-run-current-main-save-260).

### `main.save_budget`

[Current source L273–276](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/scripts/run_current.py:273). **Source-matched prior reconstruction.**

**Input contract:** `main.save_budget()`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Nested `connect` opens the explicit FYRALIS_DATABASE_URL. `save` performs locked mode-0600 fsync/atomic replace only when receipts are enabled. `save_budget` persists usage and admission status. `hold` saves budget-paused reason/stage/charge state and explicitly requires accounted continuation without reset. `event` observes accounting and appends/persists custody. `run_process` reserves the exact prompt/schema before contact; nested `call_event` binds every diagnostic to that ordinal; nested `check_abort` combines host abort and actual observed byte/token check. Child overrides blank FYRALIS_GOAL_API_TOKEN. It saves request before dispatch, failure and charged holds on exceptions, always finishes that ordinal, copies final output and preserves unknown-usage hold; receipt errors attach to the primary exception. `stage_preflight` checks stage/correction contact feasibility without charge and records refusal.

**Direct call expressions:** `budget.admission_status`; `budget.snapshot`; `save`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 21 repository call-name candidates; roots `{'scripts': 21}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `0f27aa638124790ca2103f6eab0070c11e5d0689ae7fbf31d90183b3c63610d4`. [Prior detailed dossier](../../../system-reconstruction/semantic/39-scripts.md#call-run-current-main-save-budget-273).

### `main.hold`

[Current source L278–287](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/scripts/run_current.py:278). **Source-matched prior reconstruction.**

**Input contract:** `main.hold(error: ConversationAllowanceExceeded, stage: str, *, charged: bool)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Nested `connect` opens the explicit FYRALIS_DATABASE_URL. `save` performs locked mode-0600 fsync/atomic replace only when receipts are enabled. `save_budget` persists usage and admission status. `hold` saves budget-paused reason/stage/charge state and explicitly requires accounted continuation without reset. `event` observes accounting and appends/persists custody. `run_process` reserves the exact prompt/schema before contact; nested `call_event` binds every diagnostic to that ordinal; nested `check_abort` combines host abort and actual observed byte/token check. Child overrides blank FYRALIS_GOAL_API_TOKEN. It saves request before dispatch, failure and charged holds on exceptions, always finishes that ordinal, copies final output and preserves unknown-usage hold; receipt errors attach to the primary exception. `stage_preflight` checks stage/correction contact feasibility without charge and records refusal.

**Direct call expressions:** `save`; `save_budget`; `str`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 4 repository call-name candidates; roots `{'scripts': 4}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `08dda0b17d00802ce438bcb3bd824e99568e2b6b1630b79461e4126f6ffa6f92`. [Prior detailed dossier](../../../system-reconstruction/semantic/39-scripts.md#call-run-current-main-hold-278).

### `main.event`

[Current source L289–294](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/scripts/run_current.py:289). **Source-matched prior reconstruction.**

**Input contract:** `main.event(value: dict[str, object])`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Nested `connect` opens the explicit FYRALIS_DATABASE_URL. `save` performs locked mode-0600 fsync/atomic replace only when receipts are enabled. `save_budget` persists usage and admission status. `hold` saves budget-paused reason/stage/charge state and explicitly requires accounted continuation without reset. `event` observes accounting and appends/persists custody. `run_process` reserves the exact prompt/schema before contact; nested `call_event` binds every diagnostic to that ordinal; nested `check_abort` combines host abort and actual observed byte/token check. Child overrides blank FYRALIS_GOAL_API_TOKEN. It saves request before dispatch, failure and charged holds on exceptions, always finishes that ordinal, copies final output and preserves unknown-usage hold; receipt errors attach to the primary exception. `stage_preflight` checks stage/correction contact feasibility without charge and records refusal.

**Direct call expressions:** `(args.receipts / 'events.jsonl').open`; `budget.observe`; `json.dumps`; `save_budget`; `stream.write`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 8 repository call-name candidates; roots `{'scripts': 4, 'tests': 4}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `f20168014d572102cd1312061a09c5f597ad7b31f9f0d985e838cbebde7068e7`. [Prior detailed dossier](../../../system-reconstruction/semantic/39-scripts.md#call-run-current-main-event-289).

### `main.run_process`

[Current source L296–372](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/scripts/run_current.py:296). **Source-matched prior reconstruction.**

**Input contract:** `main.run_process(command: tuple[str, ...], prompt: str, workspace: Path, timeout: float, environment: dict[str, str] | None=None, abort: Callable[[], None] | None=None)`.

**Output contract:** `subprocess.CompletedProcess[str]`. Explicit return shapes: `_run_process(command, prompt, workspace, timeout, child_environment=provider_environment, abort=check_abort, diagnostic_sink=call_event)`.

**Process / meaning:** Nested `connect` opens the explicit FYRALIS_DATABASE_URL. `save` performs locked mode-0600 fsync/atomic replace only when receipts are enabled. `save_budget` persists usage and admission status. `hold` saves budget-paused reason/stage/charge state and explicitly requires accounted continuation without reset. `event` observes accounting and appends/persists custody. `run_process` reserves the exact prompt/schema before contact; nested `call_event` binds every diagnostic to that ordinal; nested `check_abort` combines host abort and actual observed byte/token check. Child overrides blank FYRALIS_GOAL_API_TOKEN. It saves request before dispatch, failure and charged holds on exceptions, always finishes that ordinal, copies final output and preserves unknown-usage hold; receipt errors attach to the primary exception. `stage_preflight` checks stage/correction contact feasibility without charge and records refusal.

**Direct call expressions:** `(args.receipts / f'call-{ordinal:04d}-response.json').write_bytes`; `ConversationAllowanceExceeded`; `Path`; `_run_process`; `budget.admission_status`; `budget.begin_call`; `budget.finish_call`; `budget.record_output`; `command.index`; `dict`; `error.add_note`; `hold`; `isinstance`; `json.loads`; `primary_error.add_note`; `response.exists`; `response.read_bytes`; `save`; `save_budget`; `schema.read_bytes`; `schema.read_text`; `str`; `type`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `5a4b4e191535641b1992e282b81f6d3596a333be9fab92c852dbae81887e7a06`. [Prior detailed dossier](../../../system-reconstruction/semantic/39-scripts.md#call-run-current-main-run-process-296).

### `main.run_process.call_event`

[Current source L318–319](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/scripts/run_current.py:318). **Source-matched prior reconstruction.**

**Input contract:** `main.run_process.call_event(value: dict[str, object])`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Nested `connect` opens the explicit FYRALIS_DATABASE_URL. `save` performs locked mode-0600 fsync/atomic replace only when receipts are enabled. `save_budget` persists usage and admission status. `hold` saves budget-paused reason/stage/charge state and explicitly requires accounted continuation without reset. `event` observes accounting and appends/persists custody. `run_process` reserves the exact prompt/schema before contact; nested `call_event` binds every diagnostic to that ordinal; nested `check_abort` combines host abort and actual observed byte/token check. Child overrides blank FYRALIS_GOAL_API_TOKEN. It saves request before dispatch, failure and charged holds on exceptions, always finishes that ordinal, copies final output and preserves unknown-usage hold; receipt errors attach to the primary exception. `stage_preflight` checks stage/correction contact feasibility without charge and records refusal.

**Direct call expressions:** `event`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `6bad74a424bb2de92029d35af57be3faa40d4a5441cc384e3c9d24a5bb4fd524`. [Prior detailed dossier](../../../system-reconstruction/semantic/39-scripts.md#call-run-current-main-run-process-call-event-318).

### `main.run_process.check_abort`

[Current source L321–324](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/scripts/run_current.py:321). **Source-matched prior reconstruction.**

**Input contract:** `main.run_process.check_abort()`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Nested `connect` opens the explicit FYRALIS_DATABASE_URL. `save` performs locked mode-0600 fsync/atomic replace only when receipts are enabled. `save_budget` persists usage and admission status. `hold` saves budget-paused reason/stage/charge state and explicitly requires accounted continuation without reset. `event` observes accounting and appends/persists custody. `run_process` reserves the exact prompt/schema before contact; nested `call_event` binds every diagnostic to that ordinal; nested `check_abort` combines host abort and actual observed byte/token check. Child overrides blank FYRALIS_GOAL_API_TOKEN. It saves request before dispatch, failure and charged holds on exceptions, always finishes that ordinal, copies final output and preserves unknown-usage hold; receipt errors attach to the primary exception. `stage_preflight` checks stage/correction contact feasibility without charge and records refusal.

**Direct call expressions:** `abort`; `budget.check_observed_input_bytes`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `e093b472aef35bdf5499f319d4c9423f31f34ce37bc71de88f5127bc926edb5d`. [Prior detailed dossier](../../../system-reconstruction/semantic/39-scripts.md#call-run-current-main-run-process-check-abort-321).

### `main.stage_preflight`

[Current source L374–384](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/scripts/run_current.py:374). **Source-matched prior reconstruction.**

**Input contract:** `main.stage_preflight(stage: str)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Nested `connect` opens the explicit FYRALIS_DATABASE_URL. `save` performs locked mode-0600 fsync/atomic replace only when receipts are enabled. `save_budget` persists usage and admission status. `hold` saves budget-paused reason/stage/charge state and explicitly requires accounted continuation without reset. `event` observes accounting and appends/persists custody. `run_process` reserves the exact prompt/schema before contact; nested `call_event` binds every diagnostic to that ordinal; nested `check_abort` combines host abort and actual observed byte/token check. Child overrides blank FYRALIS_GOAL_API_TOKEN. It saves request before dispatch, failure and charged holds on exceptions, always finishes that ordinal, copies final output and preserves unknown-usage hold; receipt errors attach to the primary exception. `stage_preflight` checks stage/correction contact feasibility without charge and records refusal.

**Direct call expressions:** `bool`; `budget.require_calls`; `error.add_note`; `hold`; `stage_contact_minimum`; `type`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 4 repository call-name candidates; roots `{'tests': 4}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `8c80c1585116da7ca5172e5f83f6519e705fb5ed6768e90fc1dd7b6c011ed1d8`. [Prior detailed dossier](../../../system-reconstruction/semantic/39-scripts.md#call-run-current-main-stage-preflight-374).

### `main.pause_goal_poll`

[Current source L626–627](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/scripts/run_current.py:626). **Source-matched prior reconstruction.**

**Input contract:** `main.pause_goal_poll()`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Actions cross actual native owners: serve-goals starts loopback-only authenticated Uvicorn with proxy/access/server headers disabled; assimilate runs SharedIdentityBatchRunner and returns success only for acknowledged complete batch; review-person-goals/review-goals/consolidate/review-identities use their durable services; resume-learning invokes scoped failed-job recovery. refresh-gaps optionally processes attributed feedback first, then bounded maintenance with stop_on_failure. Nested `pause_goal_poll` sleeps only to the finite watch deadline; `watch_stopped` records that deadline stop. Feedback pending/failure blocks downstream work. The Learning loop optionally defers Goal reasoning into the same native cycle, runs configured passes, preserves fallback owner, writes poll/budget results and stops on failed/needs-attention/budget-paused; --watch polls every five seconds. There is no automatic grant or budget enlargement in these branches. Code describes possible execution, not permission to resume a human-paused run.

**Direct call expressions:** `max`; `min`; `time.monotonic`; `time.sleep`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 2 repository call-name candidates; roots `{'scripts': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `db3f076f71f912acaeccbbd8630b96532df9fe3a6c0aa9545a8d549b67c2880b`. [Prior detailed dossier](../../../system-reconstruction/semantic/39-scripts.md#call-run-current-main-pause-goal-poll-626).

### `main.watch_stopped`

[Current source L629–635](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/scripts/run_current.py:629). **Source-matched prior reconstruction.**

**Input contract:** `main.watch_stopped()`.

**Output contract:** `bool`. Explicit return shapes: `False`; `True`.

**Process / meaning:** Actions cross actual native owners: serve-goals starts loopback-only authenticated Uvicorn with proxy/access/server headers disabled; assimilate runs SharedIdentityBatchRunner and returns success only for acknowledged complete batch; review-person-goals/review-goals/consolidate/review-identities use their durable services; resume-learning invokes scoped failed-job recovery. refresh-gaps optionally processes attributed feedback first, then bounded maintenance with stop_on_failure. Nested `pause_goal_poll` sleeps only to the finite watch deadline; `watch_stopped` records that deadline stop. Feedback pending/failure blocks downstream work. The Learning loop optionally defers Goal reasoning into the same native cycle, runs configured passes, preserves fallback owner, writes poll/budget results and stops on failed/needs-attention/budget-paused; --watch polls every five seconds. There is no automatic grant or budget enlargement in these branches. Code describes possible execution, not permission to resume a human-paused run.

**Direct call expressions:** `json.dumps`; `print`; `save`; `time.monotonic`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 2 repository call-name candidates; roots `{'scripts': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `ffd0071b45a5969dfc1493cdb846ef4da2a0136632446e099df58ef5d4bc16c1`. [Prior detailed dossier](../../../system-reconstruction/semantic/39-scripts.md#call-run-current-main-watch-stopped-629).

## Declared classes and fields

The owner above owns the component contract; individual fields retain the declaring type below. Defaults and annotations do not prove every field is model-authored, persisted or applicable in every phase. See dynamic/generic schema distinction in the coverage report.

## Instance-state assignment sites

These are writes to `self.member` inside selected function spans. They expose state placement, not a complete mutation/alias analysis. A default expression is deliberately not copied.

| Member | Function | Line | Annotation | RHS kind |
| --- | --- | --- | --- | --- |
| none detected | — | — | — | — |

## Explicit mutable closure state

No explicit `nonlocal` declarations in selected bodies. Mutable objects captured without `nonlocal` are not excluded by this result.
