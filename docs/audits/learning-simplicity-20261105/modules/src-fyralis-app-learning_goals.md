# `src/fyralis/app/learning_goals.py`

**Owner:** Authorized Goal-facing Learning reader. **Scope:** learning_and_direct_collaborator.

Read the correct completed or observed Learning dependency and authorize its required input before giving Goal reasoning a bounded representation.

Current source: [src/fyralis/app/learning_goals.py](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/learning_goals.py:1). SHA256 `6181dabc4b4c831b61dae0add82ebe9a0e807076ecaec7b594f1b231c1f0956e`. Whole file 343 lines; 8 selected functions and 1 selected classes. Shared-file exclusions are intentional, not claimed reviewed.

**Applicable component findings:** [L04](../03-removal-register.md#L04); [L14](../03-removal-register.md#L14). These are component-level decisions; they do not classify each helper as deletable.

**Reconstruction custody:** The whole file matches the earlier source-semantic reconstruction.

## Functions

Declared contracts and direct syntax are extracted; semantic process descriptions are authored prior reconstruction or explicit current-delta review. Calls omit nested function bodies (those have separate entries). Raise lists omit exceptions propagated by callees. SQL names are literal-string candidates, not a complete query/transaction graph. Basename caller counts are navigation, not resolved reachability.

### `GoalLearningReader.__init__`

[Current source L39–60](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/learning_goals.py:39). **Source-matched prior reconstruction.**

**Input contract:** `GoalLearningReader.__init__(self, connect: ConnectionFactory, retrieval: PostgresRetrieval, goals: PostgresGoalStore, answering: QuestionAnsweringService, *, clock: Clock | None=None, gap_authorizer: GoalGapAuthorizer | None=None, next_authorizer: GoalGapAuthorizer | None=None, outcome_authorizer: GoalGapAuthorizer | None=None)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `GoalLearningReader.__init__`: joins Retrieval/Goal/answering and native Gap/Next stores with separate authorizers/clock. <a id="learning-goals-GoalLearningReader--snapshot-62"></a>`_snapshot`: fresh read snapshot for learning-goal-orientation.

**Direct call expressions:** `PostgresGoalGapStore`; `PostgresGoalNextStore`; `SystemClock`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 133 repository call-name candidates; roots `{'src': 40, 'scripts': 11, 'tests': 77, 'fyralis_evaluation': 4, 'demo': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `3a35c5732ef1c54394ee2a98eede4daa5b2382cbcf8090acf3eb74587625bbf5`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#learning-goals-GoalLearningReader---init-39).

### `GoalLearningReader._snapshot`

[Current source L62–65](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/learning_goals.py:62). **Source-matched prior reconstruction.**

**Input contract:** `GoalLearningReader._snapshot(self, principal: PrincipalContext)`.

**Output contract:** `RetrievalSnapshot`. Explicit return shapes: `self._retrieval.freeze_snapshot(principal.tenant_id, principal, RunId('learning-goal-orientation'))`.

**Process / meaning:** `GoalLearningReader.__init__`: joins Retrieval/Goal/answering and native Gap/Next stores with separate authorizers/clock. <a id="learning-goals-GoalLearningReader--snapshot-62"></a>`_snapshot`: fresh read snapshot for learning-goal-orientation.

**Direct call expressions:** `RunId`; `self._retrieval.freeze_snapshot`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 54 repository call-name candidates; roots `{'src': 23, 'scripts': 5, 'tests': 25, 'fyralis_evaluation': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `5882d754eec9e3c03d73decaaf2194765e8e44de8ad4cf79d85214232ac206b8`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#learning-goals-GoalLearningReader--snapshot-62).

### `GoalLearningReader.load`

[Current source L67–148](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/learning_goals.py:67). **Source-matched prior reconstruction.**

**Input contract:** `GoalLearningReader.load(self, principal: PrincipalContext, object_ids: tuple[ObjectId, ...])`.

**Output contract:** `LearningGoalContext | None`. Explicit return shapes: `None`; `None`; `context`.

**Process / meaning:** `load`: within answering authorization boundary loads up to16 active Goals for supplied Objects; empty/no leads→None. Every Goal supplies intent lead. Gap text is included only granted, complete generation, nonexpired and fully input-authorized. A denied derived Gap does not hide authorized Goal. Next requires included Gap and Next grant; outcomes require separate grant and native load_feedback. Dependencies are deduplicated, complete=False is explicit, and final context passes authorize before return. No model call or refresh.

**Direct call expressions:** `LearningGoalContext`; `LearningGoalLead`; `authorize_inputs`; `dependencies.extend`; `e.model_dump`; `item.model_dump`; `lead.model_copy`; `leads.append`; `load_feedback`; `release_inputs`; `self._answering.authorization_boundary`; `self._clock.now`; `self._gap_authorizer`; `self._gaps.get_assessment`; `self._gaps.get_view`; `self._goals.load`; `self._next_authorizer`; `self._outcome_authorizer`; `self._proposal`; `self._snapshot`; `self.authorize`; `tuple`; `unique_inputs`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 425 repository call-name candidates; roots `{'src': 80, 'scripts': 52, 'tests': 290, 'fyralis_evaluation': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `486b322a01e06c2e1969c7a59b31371c097fd7b87dbcf4fbc7bd26eba488e9f7`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#learning-goals-GoalLearningReader-load-67).

### `GoalLearningReader._proposal`

[Current source L150–224](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/learning_goals.py:150). **Source-matched prior reconstruction.**

**Input contract:** `GoalLearningReader._proposal(self, principal: PrincipalContext, lead: LearningGoalLead)`.

**Output contract:** `tuple[dict[str, Any] | None, tuple[GoalFeedbackInput, ...]]`. Explicit return shapes: `({**canonical, 'run_id': row[0], 'accepted': stored.get('acceptance') is not None, 'recommendation': next_answer.recommendation.model_dump(mode='json', exclude={*({'resolution_need'} if current is not None else set()), 'basis_evidence', 'owner_handle', 'subject_handles', 'focus_objects'}), 'meaning': 'Proposal/expectation only; acceptance does not establish execution.'}, inputs)`; `(None, ())`.

**Process / meaning:** `_proposal`: examines latest four completed Next runs for this principal/Goal; requires exact Goal version and Gap assessment, release input permission and recommendation. Reconciles canonical current inquiry using stored acceptance/admission and strips basis/owner/subject/focus opaque handles (and obsolete resolution need when canonical inquiry exists). Returns proposal with accepted flag and explicit expectation-only meaning plus inputs; no qualifying run→None/empty.

**Direct call expressions:** `acceptance.get`; `authorize_inputs`; `connection.execute`; `connection.execute("SELECT run_id FROM semantic_runs.goal_next_runs WHERE tenant_id=%s AND principal_id=%s AND goal_id=%s AND status='completed' ORDER BY created_at DESC,run_id DESC LIMIT 4", (str(principal.tenant_id), str(principal.principal_id), lead.goal_id)).fetchall`; `current.model_dump`; `current_next_inquiry`; `next_answer.recommendation.model_dump`; `next_inputs`; `read_inquiry_admission`; `self._connect`; `self._next.get`; `self._next.released`; `set`; `sorted`; `stored.get`; `str`.

**Persistent relation candidates:** `semantic_runs.goal_next_runs`. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 26 repository call-name candidates; roots `{'src': 1, 'scripts': 8, 'tests': 17}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `2aa535291c34e87ce9939a240eac1602839a22215c153d6fae64ad7a1f9ac18c`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#learning-goals-GoalLearningReader--proposal-150).

### `GoalLearningReader.authorize`

[Current source L226–240](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/learning_goals.py:226). **Source-matched prior reconstruction.**

**Input contract:** `GoalLearningReader.authorize(self, principal: PrincipalContext, context: LearningGoalContext)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `authorize`: exact context principal, fresh current active Goal versions and <a id="learning-goals-GoalLearningReader--authorize-feedback-294"></a>`_authorize_feedback`; changed Goal cannot authorize new work. <a id="learning-goals-GoalLearningReader-authorize-completed-242"></a>`authorize_completed`: same-principal historical exact Goal versions, memoized only inside current answering boundary by <a id="learning-goals-GoalLearningReader--lead-key-272"></a>`_lead_key`; checks Goal ID/version and feedback, then adds verified keys. Historical saved result does not gain freshness. - `_lead_key`: hash of exact principal/Goal/version/owner/desired state and feedback purpose-presence, not feedback content; complete derived inputs are still checked separately. `_authorize_feedback`: verifies present Gap/Next/outcome role grants for each uncached lead, parses flat native feedback inputs, ensures all canonical Next inquiries are currently readable and reauthorizes exact sources. Expected QuestionNotAnswered is mapped to PermissionError; unrelated failures propagate.

**Direct call expressions:** `PermissionError`; `any`; `self._answering.authorization_boundary`; `self._authorize_feedback`; `self._goals.load`; `self._snapshot`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `PermissionError`.

**Connections:** 69 repository call-name candidates; roots `{'src': 44, 'tests': 25}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `2b2d316e99f14cad5d3e547039493b5dbc584ada9eedcad98fed7790f29c1bd4`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#learning-goals-GoalLearningReader-authorize-226).

### `GoalLearningReader.authorize_completed`

[Current source L242–269](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/learning_goals.py:242). **Source-matched prior reconstruction.**

**Input contract:** `GoalLearningReader.authorize_completed(self, principal: PrincipalContext, context: LearningGoalContext)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `authorize`: exact context principal, fresh current active Goal versions and <a id="learning-goals-GoalLearningReader--authorize-feedback-294"></a>`_authorize_feedback`; changed Goal cannot authorize new work. <a id="learning-goals-GoalLearningReader-authorize-completed-242"></a>`authorize_completed`: same-principal historical exact Goal versions, memoized only inside current answering boundary by <a id="learning-goals-GoalLearningReader--lead-key-272"></a>`_lead_key`; checks Goal ID/version and feedback, then adds verified keys. Historical saved result does not gain freshness. - `_lead_key`: hash of exact principal/Goal/version/owner/desired state and feedback purpose-presence, not feedback content; complete derived inputs are still checked separately. `_authorize_feedback`: verifies present Gap/Next/outcome role grants for each uncached lead, parses flat native feedback inputs, ensures all canonical Next inquiries are currently readable and reauthorizes exact sources. Expected QuestionNotAnswered is mapped to PermissionError; unrelated failures propagate.

**Direct call expressions:** `PermissionError`; `any`; `checked.update`; `dict.fromkeys`; `isinstance`; `self._answering.authorization_boundary`; `self._authorize_feedback`; `self._goals.load_versions`; `self._lead_key`; `self._snapshot`; `set`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `PermissionError`.

**Connections:** 9 repository call-name candidates; roots `{'src': 2, 'tests': 7}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `af9c893f0e422372360f184698c307c5528e3f919389732c4a6e8ed7a81b501d`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#learning-goals-GoalLearningReader-authorize-completed-242).

### `GoalLearningReader._lead_key`

[Current source L272–292](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/learning_goals.py:272). **Source-matched prior reconstruction.**

**Input contract:** `GoalLearningReader._lead_key(principal: PrincipalContext, lead: LearningGoalLead)`.

**Output contract:** `str`. Explicit return shapes: `'learning-goal-lead:' + hashlib.sha256(json.dumps([principal.model_dump(mode='json'), lead.goal_id, lead.goal_version_id, str(lead.owner_object_id), lead.desired_state, lead.gap is not None, lead.next_proposal is not None, bool(lead.outcomes)], sort_keys=True).encode()).hexdigest()`.

**Process / meaning:** `authorize`: exact context principal, fresh current active Goal versions and <a id="learning-goals-GoalLearningReader--authorize-feedback-294"></a>`_authorize_feedback`; changed Goal cannot authorize new work. <a id="learning-goals-GoalLearningReader-authorize-completed-242"></a>`authorize_completed`: same-principal historical exact Goal versions, memoized only inside current answering boundary by <a id="learning-goals-GoalLearningReader--lead-key-272"></a>`_lead_key`; checks Goal ID/version and feedback, then adds verified keys. Historical saved result does not gain freshness. - `_lead_key`: hash of exact principal/Goal/version/owner/desired state and feedback purpose-presence, not feedback content; complete derived inputs are still checked separately. `_authorize_feedback`: verifies present Gap/Next/outcome role grants for each uncached lead, parses flat native feedback inputs, ensures all canonical Next inquiries are currently readable and reauthorizes exact sources. Expected QuestionNotAnswered is mapped to PermissionError; unrelated failures propagate.

**Direct call expressions:** `bool`; `hashlib.sha256`; `hashlib.sha256(json.dumps([principal.model_dump(mode='json'), lead.goal_id, lead.goal_version_id, str(lead.owner_object_id), lead.desired_state, lead.gap is not None, lead.next_proposal is not None, bool(lead.outcomes)], sort_keys=True).encode()).hexdigest`; `json.dumps`; `json.dumps([principal.model_dump(mode='json'), lead.goal_id, lead.goal_version_id, str(lead.owner_object_id), lead.desired_state, lead.gap is not None, lead.next_proposal is not None, bool(lead.outcomes)], sort_keys=True).encode`; `principal.model_dump`; `str`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 3 repository call-name candidates; roots `{'src': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `298ba5e811000277dda3442407c44b1beb47efe1d35d28812c34d24d2d2d8de3`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#learning-goals-GoalLearningReader--lead-key-272).

### `GoalLearningReader._authorize_feedback`

[Current source L294–343](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/learning_goals.py:294). **Source-matched prior reconstruction.**

**Input contract:** `GoalLearningReader._authorize_feedback(self, principal: PrincipalContext, context: LearningGoalContext, versions: tuple[GoalVersion, ...], *, checked: set[str] | None=None)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `authorize`: exact context principal, fresh current active Goal versions and <a id="learning-goals-GoalLearningReader--authorize-feedback-294"></a>`_authorize_feedback`; changed Goal cannot authorize new work. <a id="learning-goals-GoalLearningReader-authorize-completed-242"></a>`authorize_completed`: same-principal historical exact Goal versions, memoized only inside current answering boundary by <a id="learning-goals-GoalLearningReader--lead-key-272"></a>`_lead_key`; checks Goal ID/version and feedback, then adds verified keys. Historical saved result does not gain freshness. - `_lead_key`: hash of exact principal/Goal/version/owner/desired state and feedback purpose-presence, not feedback content; complete derived inputs are still checked separately. `_authorize_feedback`: verifies present Gap/Next/outcome role grants for each uncached lead, parses flat native feedback inputs, ensures all canonical Next inquiries are currently readable and reauthorizes exact sources. Expected QuestionNotAnswered is mapped to PermissionError; unrelated failures propagate.

**Direct call expressions:** `GoalFeedbackInput.model_validate_json`; `PermissionError`; `PostgresInvestigationStore`; `PostgresInvestigationStore(self._connect).read_current`; `any`; `authorize_inputs`; `bool`; `grant`; `json.dumps`; `lead.next_proposal.get`; `self._lead_key`; `sorted`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `PermissionError`.

**Connections:** 3 repository call-name candidates; roots `{'src': 2, 'tests': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `b29726b804f50d881d97910f0efd9d9db9eed69a40f9d8fcce45cd48aa1cab66`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#learning-goals-GoalLearningReader--authorize-feedback-294).

## Declared classes and fields

The owner above owns the component contract; individual fields retain the declaring type below. Defaults and annotations do not prove every field is model-authored, persisted or applicable in every phase. See dynamic/generic schema distinction in the coverage report.

### `GoalLearningReader`

[Source L38–343](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/learning_goals.py:38); bases: none.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

## Instance-state assignment sites

These are writes to `self.member` inside selected function spans. They expose state placement, not a complete mutation/alias analysis. A default expression is deliberately not copied.

| Member | Function | Line | Annotation | RHS kind |
| --- | --- | --- | --- | --- |
| `_connect` | `GoalLearningReader.__init__` | 51 | unannotated here | Name |
| `_clock` | `GoalLearningReader.__init__` | 52 | unannotated here | BoolOp |
| `_retrieval` | `GoalLearningReader.__init__` | 53 | unannotated here | Name |
| `_goals` | `GoalLearningReader.__init__` | 54 | unannotated here | Name |
| `_answering` | `GoalLearningReader.__init__` | 55 | unannotated here | Name |
| `_gap_authorizer` | `GoalLearningReader.__init__` | 56 | unannotated here | Name |
| `_next_authorizer` | `GoalLearningReader.__init__` | 57 | unannotated here | Name |
| `_outcome_authorizer` | `GoalLearningReader.__init__` | 58 | unannotated here | Name |
| `_gaps` | `GoalLearningReader.__init__` | 59 | unannotated here | Call |
| `_next` | `GoalLearningReader.__init__` | 60 | unannotated here | Call |

## Explicit mutable closure state

No explicit `nonlocal` declarations in selected bodies. Mutable objects captured without `nonlocal` are not excluded by this result.
