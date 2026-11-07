# `src/fyralis/app/learning_worker.py`

**Owner:** Cohort and worker control. **Scope:** learning_and_direct_collaborator.

Claim uncredited completed intake, freeze scope/profile/snapshot, run native passes, preserve exact coverage and safely distinguish ordinary checkpoint continuation from explicit failed-job recovery.

Current source: [src/fyralis/app/learning_worker.py](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/learning_worker.py:1). SHA256 `ddbac1ac0ffb735f0255432b1c90f8b8b1253c279c9cf780f8dbbf5eed2dbea7`. Whole file 748 lines; 18 selected functions and 1 selected classes. Shared-file exclusions are intentional, not claimed reviewed.

**Applicable component findings:** [L01](../03-removal-register.md#L01); [L03](../03-removal-register.md#L03); [L04](../03-removal-register.md#L04); [L15](../03-removal-register.md#L15); [L17](../03-removal-register.md#L17). These are component-level decisions; they do not classify each helper as deletable.

**Reconstruction custody:** The file differs from the earlier reconstruction. Changed function bodies are explicitly described below; unchanged descriptions are reused with that limitation.

## Functions

Declared contracts and direct syntax are extracted; semantic process descriptions are authored prior reconstruction or explicit current-delta review. Calls omit nested function bodies (those have separate entries). Raise lists omit exceptions propagated by callees. SQL names are literal-string candidates, not a complete query/transaction graph. Basename caller counts are navigation, not resolved reachability.

### `BackgroundLearningWorker.__init__`

[Current source L41–67](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/learning_worker.py:41). **Unchanged function body in a changed module; prior reconstruction reused.**

**Input contract:** `BackgroundLearningWorker.__init__(self, connect: Callable[[], Connection[Any]], loop: PostgresScientificLearningLoop, retrieval: PostgresRetrieval, *, clock: Clock | None=None, identity_review: IdentityReviewTask | None=None, goal_review: Callable[[PrincipalContext], dict[str, Any]] | None=None, batches_per_learning: int=BATCHES_PER_LEARNING, min_transitions: int | None=None, max_transitions: int | None=None, execution_profile: dict[str, Any] | None=None)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `BackgroundLearningWorker.__init__`: retains loop/Retrieval/factory/clock and optional identity/Goal maintenance callbacks; validates positive integer cadence and ordered transition bounds1..64 with maximum>=3; execution_profile is pinned for recovery.

**Direct call expressions:** `SystemClock`; `ValueError`; `type`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 133 repository call-name candidates; roots `{'src': 40, 'scripts': 11, 'tests': 77, 'fyralis_evaluation': 4, 'demo': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `69335005ac6227dc3badbaefa9c161323177ebf14b378d405cfab11600c4f0f3`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#learning-worker-BackgroundLearningWorker---init-35).

### `BackgroundLearningWorker._profile_matches`

[Current source L69–70](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/learning_worker.py:69). **Unchanged function body in a changed module; prior reconstruction reused.**

**Input contract:** `BackgroundLearningWorker._profile_matches(self, job: dict[str, Any])`.

**Output contract:** `bool`. Explicit return shapes: `job.get('execution_profile') == self.execution_profile`.

**Process / meaning:** `_profile_matches`: exact saved profile equality. <a id="learning-worker-BackgroundLearningWorker-review-goals-66"></a>`review_goals`: not_configured or installed callback. <a id="learning-worker-BackgroundLearningWorker-review-identities-72"></a>`review_identities`: requires installed model, takes worker single-flight lock and returns busy/canonical_writes=False or explicit read-only identity review with caller cursor.

**Direct call expressions:** `job.get`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 2 repository call-name candidates; roots `{'src': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `6a48154be4059d89880b83f19091bd12f42ef54f02ec191044d9fb0ae4882388`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#learning-worker-BackgroundLearningWorker--profile-matches-63).

### `BackgroundLearningWorker.review_goals`

[Current source L72–76](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/learning_worker.py:72). **Unchanged function body in a changed module; prior reconstruction reused.**

**Input contract:** `BackgroundLearningWorker.review_goals(self, principal: PrincipalContext)`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `{'status': 'not_configured'}`; `self._goal_review(principal)`.

**Process / meaning:** `_profile_matches`: exact saved profile equality. <a id="learning-worker-BackgroundLearningWorker-review-goals-66"></a>`review_goals`: not_configured or installed callback. <a id="learning-worker-BackgroundLearningWorker-review-identities-72"></a>`review_identities`: requires installed model, takes worker single-flight lock and returns busy/canonical_writes=False or explicit read-only identity review with caller cursor.

**Direct call expressions:** `self._goal_review`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 7 repository call-name candidates; roots `{'src': 2, 'tests': 5}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `79688ed58272678591370164f8a2e84191286c83d3d0993d7222485cf53c3a9b`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#learning-worker-BackgroundLearningWorker-review-goals-66).

### `BackgroundLearningWorker.review_identities`

[Current source L78–95](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/learning_worker.py:78). **Unchanged function body in a changed module; prior reconstruction reused.**

**Input contract:** `BackgroundLearningWorker.review_identities(self, principal: PrincipalContext, *, changed_after_version: int=0, after_object_id: str='')`.

**Output contract:** `dict[str, object]`. Explicit return shapes: `{'status': 'busy', 'canonical_writes': False}`; `self._identity_review.run_once(principal, changed_after_version=changed_after_version, after_object_id=after_object_id)`.

**Process / meaning:** `_profile_matches`: exact saved profile equality. <a id="learning-worker-BackgroundLearningWorker-review-goals-66"></a>`review_goals`: not_configured or installed callback. <a id="learning-worker-BackgroundLearningWorker-review-identities-72"></a>`review_identities`: requires installed model, takes worker single-flight lock and returns busy/canonical_writes=False or explicit read-only identity review with caller cursor.

**Direct call expressions:** `ValueError`; `self._identity_review.run_once`; `self._worker_lock`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 10 repository call-name candidates; roots `{'src': 1, 'scripts': 4, 'tests': 5}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `f1a086ba288df2c6c7a4b308c9e3e6258d751ca4938de94dcae1c2a635bc5b80`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#learning-worker-BackgroundLearningWorker-review-identities-72).

### `BackgroundLearningWorker.run_once`

[Current source L97–151](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/learning_worker.py:97). **Current delta reviewed.**

**Input contract:** `BackgroundLearningWorker.run_once(self, principal: PrincipalContext, *, fallback_owner_object_id: ObjectId | None=None, max_passes: int | None=None, goal_reasoning: Any=None, hold_on_failure: bool=False)`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `{'status': 'busy'}`; `{'status': 'settings_mismatch', 'job_id': job['job_id'], 'message': "Restart with this job's original execution settings to recover it"}`; `resumed`; `{'status': job['status'], 'job_id': job['job_id'], 'message': 'Explicit native recovery is required before automatic Learning'}`; `result`.

**Process / meaning:** Acquires the scope worker lock and claims/reuses the job. Only eligible native time_budget/question_yield checkpoints automatically resume after scope/profile/admission checks; other failed/held shapes need explicit recovery. Current source uses compact control projection.

**Direct call expressions:** `(native[1] or {}).get`; `ValueError`; `self._claim`; `self._execute`; `self._inspect_job`; `self._last_pass_state`; `self._profile_matches`; `self._resume_locked`; `self._worker_lock`; `self.review_goals`; `state_access_scope_digest`; `type`; `workflow_digest`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 370 repository call-name candidates; roots `{'src': 6, 'scripts': 28, 'tests': 334, 'fyralis_evaluation': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `d9b689abdaf09a5bc59af06f815ad87489a11640f28699200c4a4c40be4fc4a8`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#learning-worker-BackgroundLearningWorker-run-once-91).

### `BackgroundLearningWorker._worker_lock`

[Current source L154–168](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/learning_worker.py:154). **Unchanged function body in a changed module; prior reconstruction reused.**

**Input contract:** `BackgroundLearningWorker._worker_lock(self, principal: PrincipalContext)`.

**Output contract:** `Iterator[bool]`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `_worker_lock`: raw connection autocommit and session pg_try_advisory_lock hashed by tenant/access-scope; yields bool and unlocks in finally. It holds single-flight over external contact without holding a SQL transaction.

**Direct call expressions:** `bool`; `lock.execute`; `lock.execute('SELECT pg_try_advisory_lock(hashtextextended(%s,0))', (lock_key,)).fetchone`; `self._connect`; `state_access_scope_digest`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 3 repository call-name candidates; roots `{'src': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `9bb58c7081de317a0c0e7bcf864e951e05fbe1ff3a507bda84f13cbecfbaa676`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#learning-worker-BackgroundLearningWorker--worker-lock-148).

### `BackgroundLearningWorker._scoped_job`

[Current source L170–188](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/learning_worker.py:170). **Current delta reviewed.**

**Input contract:** `BackgroundLearningWorker._scoped_job(self, principal: PrincipalContext, job_id: str, *, include_history: bool=True)`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `dict(row)`.

**Process / meaning:** Loads the exact tenant/job/access/principal-scoped row. Full result/history selection is explicit; control reads omit recovery history. Wrong scope or changed execution profile still fails.

**Direct call expressions:** `ValueError`; `connection.cursor`; `cursor.execute`; `cursor.fetchone`; `dict`; `self._connect`; `state_access_scope_digest`; `str`; `workflow_digest`.

**Persistent relation candidates:** `semantic_runs.background_learning_jobs`. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 11 repository call-name candidates; roots `{'src': 3, 'tests': 8}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `bca5cee4296720a070a300ffcccb6d28dfec4560d4c4eba014cb0615c0c99220`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#learning-worker-BackgroundLearningWorker--scoped-job-164).

### `BackgroundLearningWorker.inspect_job`

[Current source L190–192](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/learning_worker.py:190). **Current delta reviewed.**

**Input contract:** `BackgroundLearningWorker.inspect_job(self, principal: PrincipalContext, job_id: str)`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `{**self._inspect_job(principal, job), 'previous_failures': job['recovery_history']}`.

**Process / meaning:** Public full-history operator inspection delegates to the private inspector; it remains compatible with exact historical failure evidence. It is not the cheap routine control interface.

**Direct call expressions:** `self._inspect_job`; `self._scoped_job`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 22 repository call-name candidates; roots `{'scripts': 1, 'tests': 21}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `75473404543b1629ff9f0725cb3308471ca85a2766317a9c57e2e3e93e96688d`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#learning-worker-BackgroundLearningWorker-inspect-job-181).

### `BackgroundLearningWorker._inspect_job`

[Current source L194–214](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/learning_worker.py:194). **Current delta reviewed.**

**Input contract:** `BackgroundLearningWorker._inspect_job(self, principal: PrincipalContext, job: dict[str, Any])`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `{'job_id': job_id, 'status': job['status'], 'resumable': not blockers, 'blockers': blockers, 'result': job['result']}`.

**Process / meaning:** Private inspection takes an explicit history-loading choice, evaluates the current native pass and blockers, and returns the scoped job/recovery view. Routine internal control need not load historical payloads; explicit public inspection still can.

**Direct call expressions:** `(job['result'] or {}).get`; `RunId`; `dict.fromkeys`; `self._loop.recovery_blockers`; `self._profile_matches`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 3 repository call-name candidates; roots `{'src': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `85b344531c27419f7881c5aaf0ee97ba68b5bda133acd7d63acd94aa0148ac93`.

### `BackgroundLearningWorker.resume_failed`

[Current source L216–224](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/learning_worker.py:216). **Unchanged function body in a changed module; prior reconstruction reused.**

**Input contract:** `BackgroundLearningWorker.resume_failed(self, principal: PrincipalContext, job_id: str, *, max_passes: int | None=None)`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `{'status': 'busy'}`; `self._resume_failed_locked(principal, job_id, max_passes=max_passes)`.

**Process / meaning:** `resume_failed`: explicit public lock+bounded-pass entry. <a id="learning-worker-BackgroundLearningWorker--last-pass-state-214"></a>`_last_pass_state`: exact final pass native status/checkpoint or None. <a id="learning-worker-BackgroundLearningWorker--resume-failed-locked-225"></a>`_resume_failed_locked`: re-inspects and refuses blockers, preflights provider admission before mutating history unless native pass already completed/publication_pending. For publication recovery chooses earliest pending seed pass, keeps acknowledged prefix and exact later pass IDs; atomically appends previous result to recovery_history, sets running/progress and clears completion only from recovery statuses. Changed row count fails. Calls `_execute` with proper native resume flags, never replenishing provider allowance.

**Direct call expressions:** `ValueError`; `self._resume_failed_locked`; `self._worker_lock`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 19 repository call-name candidates; roots `{'scripts': 1, 'tests': 18}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `7c156bac94281e2d552ad08015c97f467fc6b1037f29f22352ea40fab9acff0a`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#learning-worker-BackgroundLearningWorker-resume-failed-204).

### `BackgroundLearningWorker._last_pass_state`

[Current source L226–235](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/learning_worker.py:226). **Unchanged function body in a changed module; prior reconstruction reused.**

**Input contract:** `BackgroundLearningWorker._last_pass_state(self, job: dict[str, Any])`.

**Output contract:** `Any`. Explicit return shapes: `None`; `connection.execute('SELECT status,budget_checkpoint FROM semantic_runs.learning_passes WHERE tenant_id=%s AND learning_run_id=%s', (job['tenant_id'], passes[-1]['learning_run_id'])).fetchone()`.

**Process / meaning:** `resume_failed`: explicit public lock+bounded-pass entry. <a id="learning-worker-BackgroundLearningWorker--last-pass-state-214"></a>`_last_pass_state`: exact final pass native status/checkpoint or None. <a id="learning-worker-BackgroundLearningWorker--resume-failed-locked-225"></a>`_resume_failed_locked`: re-inspects and refuses blockers, preflights provider admission before mutating history unless native pass already completed/publication_pending. For publication recovery chooses earliest pending seed pass, keeps acknowledged prefix and exact later pass IDs; atomically appends previous result to recovery_history, sets running/progress and clears completion only from recovery statuses. Changed row count fails. Calls `_execute` with proper native resume flags, never replenishing provider allowance.

**Direct call expressions:** `(job.get('result') or {}).get`; `connection.execute`; `connection.execute('SELECT status,budget_checkpoint FROM semantic_runs.learning_passes WHERE tenant_id=%s AND learning_run_id=%s', (job['tenant_id'], passes[-1]['learning_run_id'])).fetchone`; `job.get`; `self._connect`.

**Persistent relation candidates:** `semantic_runs.learning_passes`. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 3 repository call-name candidates; roots `{'src': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `af56a02abbc20224280a36f68aa9e17cbbe6885f7999a35a16944c2f60a8f18c`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#learning-worker-BackgroundLearningWorker--last-pass-state-214).

### `BackgroundLearningWorker._resume_failed_locked`

[Current source L237–245](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/learning_worker.py:237). **Current delta reviewed.**

**Input contract:** `BackgroundLearningWorker._resume_failed_locked(self, principal: PrincipalContext, job_id: str, *, max_passes: int | None, goal_reasoning: Any=None)`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `self._resume_locked(principal, job, self._inspect_job(principal, job), max_passes=max_passes, goal_reasoning=goal_reasoning, record_failure=True)`.

**Process / meaning:** Delegates explicit failed-job recovery to the shared resume implementation with failure recording enabled, preserving the original failed result rather than treating an ordinary checkpoint as a failure.

**Direct call expressions:** `self._inspect_job`; `self._resume_locked`; `self._scoped_job`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 1 repository call-name candidates; roots `{'src': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `89423f7be359fd2bb1659e8ee1ce6f1ef6662c926c07b3da5ba040bf6b7853c6`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#learning-worker-BackgroundLearningWorker--resume-failed-locked-225).

### `BackgroundLearningWorker._resume_locked`

[Current source L247–310](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/learning_worker.py:247). **Current delta reviewed.**

**Input contract:** `BackgroundLearningWorker._resume_locked(self, principal: PrincipalContext, job: dict[str, Any], inspection: dict[str, Any], *, max_passes: int | None, goal_reasoning: Any, record_failure: bool)`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `self._execute(principal, self._scoped_job(principal, job_id, include_history=False), resume_budget_paused=inspection['status'] == 'budget_paused', resume_publication_review=inspection['status'] == 'publication_pending', max_passes=max_passes, goal_reasoning=goal_reasoning)`.

**Process / meaning:** Checks scope/profile and native blockers before the allowed resume transition. The record_failure choice separates original explicit failure history from healthy checkpoint continuation; no ledger reconciliation or new effect is inferred.

**Direct call expressions:** `'; '.join`; `(inspection['result'] or {}).get`; `Jsonb`; `RuntimeError`; `ValueError`; `connection.execute`; `dict.fromkeys`; `enumerate`; `item.get`; `item.get('learning_pass', {}).get`; `len`; `list`; `next`; `self._connect`; `self._execute`; `self._last_pass_state`; `self._loop.preflight_pass`; `self._scoped_job`; `str`.

**Persistent relation candidates:** `semantic_runs.background_learning_jobs`. SQL mutation syntax is present.

**Local explicit raises:** `RuntimeError`, `ValueError`.

**Connections:** 2 repository call-name candidates; roots `{'src': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `d61670a1f2eab4f47481a3580538cad641a6b228f0685f8b868fbd283af4e085`.

### `BackgroundLearningWorker._claim`

[Current source L312–451](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/learning_worker.py:312). **Current delta reviewed.**

**Input contract:** `BackgroundLearningWorker._claim(self, principal: PrincipalContext, scope: str, digest: str, fallback_owner_object_id: ObjectId | None=None, *, hold_on_failure: bool=False)`.

**Output contract:** `dict[str, Any] | None`. Explicit return shapes: `dict(previous)`; `dict(previous)`; `dict(previous)`; `None`; `dict(claimed)`.

**Process / meaning:** Claims only eligible scoped work using compact current control state; freezes cohort/snapshot/profile and retains exact already issued progress. Current source omits recovery-history payloads from routine reads. See L01 for the unpromoted/runtime distinction.

**Direct call expressions:** `(previous['result'] or {}).get`; `EvidenceId`; `EvidenceLedger`; `EvidenceLedger(self._connect).visible_ids`; `Jsonb`; `RetrievalNotFound`; `RunId`; `RuntimeError`; `connection.cursor`; `cursor.execute`; `cursor.fetchall`; `cursor.fetchone`; `dict`; `hashlib.sha256`; `hashlib.sha256(json.dumps([str(principal.tenant_id), scope, digest, batch_ids, watermark]).encode()).hexdigest`; `int`; `json.dumps`; `json.dumps([str(principal.tenant_id), scope, digest, batch_ids, watermark]).encode`; `len`; `self._clock.now`; `self._connect`; `self._has_pending_state`; `self._retrieval.freeze_snapshot`; `snapshot.model_copy`; `snapshot.model_dump`; `sorted`; `str`.

**Persistent relation candidates:** `evidence.items`, `semantic_runs.background_learning_jobs`, `semantic_runs.learning_batches`, `semantic_runs.object_local_state_effects`, `semantic_runs.object_local_state_entry_versions`, `workflow_assimilation.batch_members`, `workflow_assimilation.batches`, `workflow_assimilation.jobs`. SQL mutation syntax is present.

**Local explicit raises:** `RetrievalNotFound`, `RuntimeError`.

**Connections:** 7 repository call-name candidates; roots `{'src': 1, 'tests': 6}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `50217cfe1ab82252e240bc71e375881243277c5aff6acb1b209f6e8bc3ad4c85`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#learning-worker-BackgroundLearningWorker--claim-287).

### `BackgroundLearningWorker._execute`

[Current source L453–629](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/learning_worker.py:453). **Unchanged function body in a changed module; prior reconstruction reused.**

**Input contract:** `BackgroundLearningWorker._execute(self, principal: PrincipalContext, job: dict[str, Any], *, resume_budget_paused: bool=False, resume_publication_review: bool=False, max_passes: int | None=None, goal_reasoning: Any=None)`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `result`.

**Process / meaning:** `run_once`: validates1..16 optional pass cap, locks tenant/access scope, optionally runs separate Goal review with captured failure. Claims/reuses job, blocks changed profile, and only automatically resumes budget_paused whose native reason is time_budget/question_yield after inspect_job says resumable. Other nonrunning/noncompleted statuses demand explicit native recovery. No job→not_due; otherwise <a id="learning-worker-BackgroundLearningWorker--execute-428"></a>`_execute`; optional Goal maintenance result is attached.

**Direct call expressions:** `(native[1] or {}).get`; `Jsonb`; `ObjectId`; `RetrievalSnapshot.model_validate_json`; `RunId`; `RuntimeError`; `ScientificLearningFrontierRequest`; `ScientificLearningSeedRequest`; `connection.execute`; `connection.execute('SELECT from_learning_sequence,through_learning_sequence FROM semantic_runs.learning_batches WHERE tenant_id=%s AND learning_run_id=%s', (str(principal.tenant_id), pass_id)).fetchone`; `connection.execute('SELECT status FROM semantic_runs.learning_passes WHERE tenant_id=%s AND learning_run_id=%s', (str(principal.tenant_id), pass_id)).fetchone`; `item.get`; `item.get('learning_pass', {}).get`; `job.get`; `json.dumps`; `list`; `pass_result.get`; `pass_result.get('learning_pass', {}).get`; `previous.get`; `recovery_pass_ids.pop`; `result.setdefault`; `result.update`; `result['passes'].append`; `self._clock.now`; `self._connect`; `self._has_pending_state`; `self._last_pass_state`; `self._loop.preflight_pass`; `self._pending_work_count`; `self._run_learning_pass`; `str`; `type`.

**Persistent relation candidates:** `semantic_runs.background_learning_jobs`, `semantic_runs.learning_batches`, `semantic_runs.learning_passes`. SQL mutation syntax is present.

**Local explicit raises:** `RuntimeError`.

**Connections:** 6 repository call-name candidates; roots `{'src': 2, 'scripts': 4}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `662d0ad85dee36a1ea9b4159239c52085dc8cc045a6ffa0c993c608d4c9c7a0a`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#learning-worker-BackgroundLearningWorker--execute-428).

### `BackgroundLearningWorker._run_learning_pass`

[Current source L631–713](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/learning_worker.py:631). **Unchanged function body in a changed module; prior reconstruction reused.**

**Input contract:** `BackgroundLearningWorker._run_learning_pass(self, frontier_request: ScientificLearningFrontierRequest, seed_request: ScientificLearningSeedRequest, result: dict[str, Any], *, resume_budget_paused: bool=False, resume_publication_review: bool=False, goal_reasoning: Any=None)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `_run_learning_pass`. In finally aggregates native frontier/pass/sibling receipts. Budget pause records checkpoint reason and stops. Otherwise requires durable learning_batches interval, advances only its returned through sequence, checks observed and unclaimed pending work, rejects no-progress loop, chooses retained recovery ID or deterministic after/pending ID. Reaching max_passes yields running with next ID rather than dropping backlog. Pending publication IDs make final publication_pending; otherwise completed. Ordinary Exception becomes failed with class/text. Updates durable job result/status/completed_at only running/completed rows; BaseException still propagates rather than being normalized. - `_run_learning_pass`: one continuous native pass, catches BaseException temporarily to collect durable terminal pass/batch/completed sibling outcomes even after interruption. Receipt-read failure is either propagated or attached as original-failure note. Only LearningBudgetPaused or failure_category transport_timeout with already committed completed native outcome and completed optional Goal can cold-replay the same pass. It retains physical contact_failure and requires normal native replay status completed before acknowledging without inference. All other failures rethrow; no standalone fallback or unacknowledged reasoning restart.

**Direct call expressions:** `connection.execute`; `connection.execute('SELECT terminal_outcome FROM semantic_runs.learning_batches WHERE tenant_id=%s AND learning_run_id=%s', (str(frontier_request.tenant_id), str(frontier_request.learning_run_id))).fetchone`; `connection.execute('SELECT terminal_outcome FROM semantic_runs.learning_passes WHERE tenant_id=%s AND learning_run_id=%s', (str(frontier_request.tenant_id), str(frontier_request.learning_run_id))).fetchone`; `failure.add_note`; `getattr`; `isinstance`; `outcome.model_dump`; `replay.model_dump`; `result.get`; `result.get('learning_pass', {}).get`; `self._connect`; `self._loop.run_pass_with_tools`; `str`; `type`.

**Persistent relation candidates:** `semantic_runs.learning_batches`, `semantic_runs.learning_passes`, `semantic_runs.learning_seeds`. No literal SQL mutation detected in this body.

**Local explicit raises:** `failure`.

**Connections:** 5 repository call-name candidates; roots `{'src': 1, 'tests': 4}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `e321fb7aa0eb968c4bb3a8a96bd8734ba2216e8664d4e058ca3475d64a020183`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#learning-worker-BackgroundLearningWorker--run-learning-pass-606).

### `BackgroundLearningWorker._pending_work_count`

[Current source L715–730](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/learning_worker.py:715). **Unchanged function body in a changed module; prior reconstruction reused.**

**Input contract:** `BackgroundLearningWorker._pending_work_count(self, principal: PrincipalContext, frozen_through: int)`.

**Output contract:** `int`. Explicit return shapes: `int(row[0])`.

**Process / meaning:** `_pending_work_count`: scoped sum of source-entry cardinalities in unclaimed pending work with first_sequence<=frozen bound. <a id="learning-worker-BackgroundLearningWorker--has-pending-state-707"></a>`_has_pending_state`: EXISTS observed dimension-bearing versions in `(processed,frozen]` OR pending count>0. These separate cursor advance from completed question consumption.

**Direct call expressions:** `connection.execute`; `connection.execute('SELECT coalesce(sum(cardinality(source_entry_version_ids)),0)\n                   FROM semantic_runs.learning_pending_work\n                   WHERE tenant_id=%s AND access_scope_digest=%s AND learning_scope=%s\n                     AND first_sequence<=%s AND claimed_by_run IS NULL', (str(principal.tenant_id), state_access_scope_digest(principal), LEARNING_SCOPE, frozen_through)).fetchone`; `int`; `self._connect`; `state_access_scope_digest`; `str`.

**Persistent relation candidates:** `semantic_runs.learning_pending_work`. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 3 repository call-name candidates; roots `{'src': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `fa7814a79fee4979662b0a5dfef94024985b56d82b948338b9b44ddef3277f5c`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#learning-worker-BackgroundLearningWorker--pending-work-count-690).

### `BackgroundLearningWorker._has_pending_state`

[Current source L732–748](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/learning_worker.py:732). **Unchanged function body in a changed module; prior reconstruction reused.**

**Input contract:** `BackgroundLearningWorker._has_pending_state(self, principal: PrincipalContext, processed: int, frozen_through: int)`.

**Output contract:** `bool`. Explicit return shapes: `bool(row[0]) or self._pending_work_count(principal, frozen_through) > 0`.

**Process / meaning:** `_pending_work_count`: scoped sum of source-entry cardinalities in unclaimed pending work with first_sequence<=frozen bound. <a id="learning-worker-BackgroundLearningWorker--has-pending-state-707"></a>`_has_pending_state`: EXISTS observed dimension-bearing versions in `(processed,frozen]` OR pending count>0. These separate cursor advance from completed question consumption.

**Direct call expressions:** `bool`; `connection.execute`; `connection.execute("SELECT EXISTS (SELECT 1 FROM semantic_runs.object_local_state_entry_versions WHERE tenant_id=%s AND access_scope_digest=%s AND formation_mode='observed' AND dimension IS NOT NULL AND learning_sequence>%s AND learning_sequence<=%s)", (str(principal.tenant_id), state_access_scope_digest(principal), processed, frozen_through)).fetchone`; `self._connect`; `self._pending_work_count`; `state_access_scope_digest`; `str`.

**Persistent relation candidates:** `semantic_runs.object_local_state_entry_versions`. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 2 repository call-name candidates; roots `{'src': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `1d7317bb7c3b0dd50585edbede60d1f5b6fae9070502280e2cfdfb7c178b4ba3`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#learning-worker-BackgroundLearningWorker--has-pending-state-707).

## Declared classes and fields

The owner above owns the component contract; individual fields retain the declaring type below. Defaults and annotations do not prove every field is model-authored, persisted or applicable in every phase. See dynamic/generic schema distinction in the coverage report.

### `BackgroundLearningWorker`

[Source L38–748](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/learning_worker.py:38); bases: none.

Call run_once from a separate process. A failed pass never interrupts ingestion.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

## Instance-state assignment sites

These are writes to `self.member` inside selected function spans. They expose state placement, not a complete mutation/alias analysis. A default expression is deliberately not copied.

| Member | Function | Line | Annotation | RHS kind |
| --- | --- | --- | --- | --- |
| `_connect` | `BackgroundLearningWorker.__init__` | 55 | unannotated here | Tuple |
| `_loop` | `BackgroundLearningWorker.__init__` | 55 | unannotated here | Tuple |
| `_retrieval` | `BackgroundLearningWorker.__init__` | 55 | unannotated here | Tuple |
| `_clock` | `BackgroundLearningWorker.__init__` | 56 | unannotated here | BoolOp |
| `_identity_review` | `BackgroundLearningWorker.__init__` | 57 | unannotated here | Name |
| `_goal_review` | `BackgroundLearningWorker.__init__` | 58 | unannotated here | Name |
| `batches_per_learning` | `BackgroundLearningWorker.__init__` | 65 | unannotated here | Name |
| `min_transitions` | `BackgroundLearningWorker.__init__` | 66 | unannotated here | Tuple |
| `max_transitions` | `BackgroundLearningWorker.__init__` | 66 | unannotated here | Tuple |
| `execution_profile` | `BackgroundLearningWorker.__init__` | 67 | unannotated here | Name |

## Explicit mutable closure state

No explicit `nonlocal` declarations in selected bodies. Mutable objects captured without `nonlocal` are not excluded by this result.
