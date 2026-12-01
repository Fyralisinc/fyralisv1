# `src/fyralis/app/pilot_worker.py`

**Owner:** Configured automation cycle. **Scope:** learning_and_direct_collaborator.

Use actual configured intake/Learning workers and explicit cycle limits; do not implement semantic research or independent cursor ownership.

Current source: [src/fyralis/app/pilot_worker.py](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/pilot_worker.py:1). SHA256 `dc9b92f0e4ebbaaa471cb121d8afe1d75ba8d54cf1a116d922047cac28879a73`. Whole file 120 lines; 6 selected functions and 1 selected classes. Shared-file exclusions are intentional, not claimed reviewed.

**Applicable component findings:** [L03](../03-removal-register.md#L03); [L15](../03-removal-register.md#L15). These are component-level decisions; they do not classify each helper as deletable.

**Reconstruction custody:** The whole file matches the earlier source-semantic reconstruction.

## Functions

Declared contracts and direct syntax are extracted; semantic process descriptions are authored prior reconstruction or explicit current-delta review. Calls omit nested function bodies (those have separate entries). Raise lists omit exceptions propagated by callees. SQL names are literal-string candidates, not a complete query/transaction graph. Basename caller counts are navigation, not resolved reachability.

### `PilotAutomationLoop.__init__`

[Current source L15–53](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/pilot_worker.py:15). **Source-matched prior reconstruction.**

**Input contract:** `PilotAutomationLoop.__init__(self, runtime: Any, principal: PrincipalContext, settings: AutomationSettings, *, authorized: bool, record: Callable[[dict[str, Any]], None])`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `PilotAutomationLoop.__init__`: requires explicit host authorization, enabled startup settings, configured native Learning worker without separate Goal reviewer if requested, and explicit Work installation if Work requested. It creates stop event, state and daemon Thread but does not start it. Its principal lambda resolves only the exact installed tenant/actor; foreign identities yield None. Optional WorkWorker is constructed through installation.

**Direct call expressions:** `Event`; `PermissionError`; `Thread`; `ValueError`; `getattr`; `runtime.work_installation.worker`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `PermissionError`, `ValueError`.

**Connections:** 133 repository call-name candidates; roots `{'src': 40, 'scripts': 11, 'tests': 77, 'fyralis_evaluation': 4, 'demo': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `e438afb912d7f1fd971b06fcd301305ccd97504cd8a50521428c7000b717a0ab`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#pilot-worker-PilotAutomationLoop---init-15).

### `PilotAutomationLoop._save`

[Current source L55–63](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/pilot_worker.py:55). **Source-matched prior reconstruction.**

**Input contract:** `PilotAutomationLoop._save(self, result: dict[str, Any])`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `result`.

**Process / meaning:** `_save`: publishes `last` then invokes host record; record failure sets stop and failed/status_record_failed and propagates.

**Direct call expressions:** `self.record`; `self.stopping.set`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 60 repository call-name candidates; roots `{'src': 48, 'scripts': 12}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `c70209311b743102ce8c1780fdb11754c5c8246d5e7e199d913aa677dff837f2`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#pilot-worker-PilotAutomationLoop--save-55).

### `PilotAutomationLoop.run_once`

[Current source L65–101](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/pilot_worker.py:65). **Source-matched prior reconstruction.**

**Input contract:** `PilotAutomationLoop.run_once(self)`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `{'status': 'stopped'}`; `self._save(result)`; `self._save(result)`; `self._save({'status': 'failed', 'error': type(error).__name__})`.

**Process / meaning:** `run_once`: stops early if event set; polls at most one Work and stops on failed/needs_attention. Checks monotonic deadline before Learning. Calls Learning with configured bounded passes and hold_on_failure. question_yield/time_budget checkpoints are ordinary; other non-whitelisted statuses stop with needs_attention. Exceptions become saved failed/error-class results and stop future dispatch. It never performs intake.

**Direct call expressions:** `any`; `learning.get`; `self._save`; `self.runtime.learning_worker.run_once`; `self.stopping.is_set`; `self.stopping.set`; `self.work.run_once`; `time.monotonic`; `type`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 370 repository call-name candidates; roots `{'src': 6, 'scripts': 28, 'tests': 334, 'fyralis_evaluation': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `43bba374535bbf4fa3f0021f183addf09a862d71ec177cc19bc78204a3307c40`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#pilot-worker-PilotAutomationLoop-run-once-65).

### `PilotAutomationLoop._run`

[Current source L103–110](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/pilot_worker.py:103). **Source-matched prior reconstruction.**

**Input contract:** `PilotAutomationLoop._run(self)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `_run`: owns finite monotonic lifetime, repeatedly calls run_once and Event.wait up to poll period/remaining lifetime; final stopped status is saved unless already failed/needs_attention. An admitted contact may settle beyond dispatch deadline.

**Direct call expressions:** `max`; `min`; `self._save`; `self.last.get`; `self.run_once`; `self.stopping.is_set`; `self.stopping.wait`; `time.monotonic`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 71 repository call-name candidates; roots `{'src': 2, 'tests': 69}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `a5a245223bd640d436db67916ef0474effc726f1c9d3c90d1c332fd567204542`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#pilot-worker-PilotAutomationLoop--run-103).

### `PilotAutomationLoop.start`

[Current source L112–113](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/pilot_worker.py:112). **Source-matched prior reconstruction.**

**Input contract:** `PilotAutomationLoop.start(self)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `start`: starts the preconstructed thread once. <a id="pilot-worker-PilotAutomationLoop-close-115"></a>`close`: sets stop, joins if started and raises if a contact still settles after timeout; it does not force cancellation or erase receipts.

**Direct call expressions:** `self.thread.start`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 97 repository call-name candidates; roots `{'src': 28, 'scripts': 9, 'tests': 52, 'fyralis_evaluation': 6, 'demo': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `db49ab03c3141e2789ed3cceb1f145ff6f8bc61df08c6d7fceb7eaa651eee199`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#pilot-worker-PilotAutomationLoop-start-112).

### `PilotAutomationLoop.close`

[Current source L115–120](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/pilot_worker.py:115). **Source-matched prior reconstruction.**

**Input contract:** `PilotAutomationLoop.close(self, timeout: float=270)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `start`: starts the preconstructed thread once. <a id="pilot-worker-PilotAutomationLoop-close-115"></a>`close`: sets stop, joins if started and raises if a contact still settles after timeout; it does not force cancellation or erase receipts.

**Direct call expressions:** `TimeoutError`; `self.stopping.set`; `self.thread.is_alive`; `self.thread.join`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `TimeoutError`.

**Connections:** 168 repository call-name candidates; roots `{'src': 30, 'scripts': 20, 'tests': 117, 'demo': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `6d04a66ef3daca6a4ffda46cde9065c46a5f96fdd77bd8314e12860e3339ff17`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#pilot-worker-PilotAutomationLoop-close-115).

## Declared classes and fields

The owner above owns the component contract; individual fields retain the declaring type below. Defaults and annotations do not prove every field is model-authored, persisted or applicable in every phase. See dynamic/generic schema distinction in the coverage report.

### `PilotAutomationLoop`

[Source L14–120](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/pilot_worker.py:14); bases: none.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

## Instance-state assignment sites

These are writes to `self.member` inside selected function spans. They expose state placement, not a complete mutation/alias analysis. A default expression is deliberately not copied.

| Member | Function | Line | Annotation | RHS kind |
| --- | --- | --- | --- | --- |
| `runtime` | `PilotAutomationLoop.__init__` | 37 | unannotated here | Tuple |
| `principal` | `PilotAutomationLoop.__init__` | 37 | unannotated here | Tuple |
| `settings` | `PilotAutomationLoop.__init__` | 37 | unannotated here | Tuple |
| `record` | `PilotAutomationLoop.__init__` | 38 | unannotated here | Name |
| `stopping` | `PilotAutomationLoop.__init__` | 39 | unannotated here | Call |
| `work` | `PilotAutomationLoop.__init__` | 40 | unannotated here | IfExp |
| `last` | `PilotAutomationLoop.__init__` | 51 | dict[str, Any] | Dict |
| `deadline` | `PilotAutomationLoop.__init__` | 52 | float &#124; None | Constant |
| `thread` | `PilotAutomationLoop.__init__` | 53 | unannotated here | Call |
| `last` | `PilotAutomationLoop._save` | 56 | unannotated here | Name |
| `deadline` | `PilotAutomationLoop._run` | 105 | unannotated here | Name |
| `last` | `PilotAutomationLoop._save` | 61 | unannotated here | Dict |

## Explicit mutable closure state

No explicit `nonlocal` declarations in selected bodies. Mutable objects captured without `nonlocal` are not excluded by this result.
