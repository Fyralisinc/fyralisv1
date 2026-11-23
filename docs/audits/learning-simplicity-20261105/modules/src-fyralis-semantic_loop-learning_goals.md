# `src/fyralis/semantic_loop/learning_goals.py`

**Owner:** Learning/Goal typed dependency. **Scope:** learning_and_direct_collaborator.

Distinguish orientation from observation and completed research from observed context; carry exact principal/snapshot/digest provenance.

Current source: [src/fyralis/semantic_loop/learning_goals.py](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_goals.py:1). SHA256 `7273558b3703d1db176268194f6c27a2c87f2e4883c805fbebc47a9939e38c21`. Whole file 90 lines; 5 selected functions and 4 selected classes. Shared-file exclusions are intentional, not claimed reviewed.

**Applicable component findings:** [L04](../03-removal-register.md#L04); [L14](../03-removal-register.md#L14). These are component-level decisions; they do not classify each helper as deletable.

**Reconstruction custody:** The whole file matches the earlier source-semantic reconstruction.

## Functions

Declared contracts and direct syntax are extracted; semantic process descriptions are authored prior reconstruction or explicit current-delta review. Calls omit nested function bodies (those have separate entries). Raise lists omit exceptions propagated by callees. SQL names are literal-string candidates, not a complete query/transaction graph. Basename caller counts are navigation, not resolved reachability.

### `LearningGoalContext.orientation`

[Current source L39–40](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_goals.py:39). **Source-matched prior reconstruction.**

**Input contract:** `LearningGoalContext.orientation(self)`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `self.model_dump(mode='json', exclude={'principal', 'authorization_inputs'})`.

**Process / meaning:** Dump JSON Goal orientation while withholding exact principal and host authorization_inputs; does not alter the stored context.

**Direct call expressions:** `self.model_dump`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 5 repository call-name candidates; roots `{'src': 2, 'tests': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `c7410250050abe8c97b199f210b27dff24f9365c31eb1adc141029e762cbbf15`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-goals-learninggoalcontext-orientation).

### `LearningGoalReader.load`

[Current source L44–46](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_goals.py:44). **Source-matched prior reconstruction.**

**Input contract:** `LearningGoalReader.load(self, principal: PrincipalContext, object_ids: tuple[ObjectId, ...])`.

**Output contract:** `LearningGoalContext | None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Protocol: acquire scoped Goal context for the exact principal and Object IDs, or None; no implementation in this module.

**Direct call expressions:** None in this body.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 425 repository call-name candidates; roots `{'src': 80, 'scripts': 52, 'tests': 290, 'fyralis_evaluation': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `5897b750d0045a4eba2dc170e6c357ca819836a594df8a7871fc0e43b1db00f1`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-goals-learninggoalreader-load).

### `LearningGoalReader.authorize`

[Current source L48–48](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_goals.py:48). **Source-matched prior reconstruction.**

**Input contract:** `LearningGoalReader.authorize(self, principal: PrincipalContext, context: LearningGoalContext)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Protocol: freshly authorize unfinished Goal-informed input; concrete reader owns permission/freshness behavior.

**Direct call expressions:** None in this body.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 69 repository call-name candidates; roots `{'src': 44, 'tests': 25}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `23264fa022d680ea3c15a8479b563e6eceaa11051702e6171618126984192a2c`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-goals-learninggoalreader-authorize).

### `LearningGoalReader.authorize_completed`

[Current source L50–52](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_goals.py:50). **Source-matched prior reconstruction.**

**Input contract:** `LearningGoalReader.authorize_completed(self, principal: PrincipalContext, context: LearningGoalContext)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Protocol: authorize historical/completed orientation without granting unfinished-work freshness; implementation is external.

**Direct call expressions:** None in this body.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 9 repository call-name candidates; roots `{'src': 2, 'tests': 7}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `ea11cf9d38174486b39a74fc71c3e80f5f3216d170c3d5e42dced63a2c07984d`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-goals-learninggoalreader-authorize-completed).

### `learning_model_payload`

[Current source L69–90](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_goals.py:69). **Source-matched prior reconstruction.**

**Input contract:** `learning_model_payload(payload: dict[str, Any])`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `payload`.

**Process / meaning:** Remove inquiry delivery and capability principal/snapshot/read receipts from a model packet; if Goal context exists, remove its principal/authorization inputs while preserving orientation fields.

**Direct call expressions:** `context.items`; `dict`; `payload.get`; `payload.items`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 4 repository call-name candidates; roots `{'src': 4}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `b7dc968132b3457672ed095f6c30b8deb89c3939854b6efb07419325e5825be1`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-goals-learning-model-payload).

## Declared classes and fields

The owner above owns the component contract; individual fields retain the declaring type below. Defaults and annotations do not prove every field is model-authored, persisted or applicable in every phase. See dynamic/generic schema distinction in the coverage report.

### `LearningRunInput`

[Source L10–18](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_goals.py:10); bases: `Contract`.

Exact Learning input dependency; observing context does not assert publication.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| learning_run_id | `str` | required / no declared default |
| seed_request_json | `str` | required / no declared default |
| context_digest | `str` | required / no declared default |
| purpose | `Literal['completed_research', 'observed_context']` | `Field(default='completed_research', exclude_if=lambda value: value == 'completed_research')` |

### `LearningGoalLead`

[Source L21–29](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_goals.py:21); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| goal_id | `str` | required / no declared default |
| goal_version_id | `str` | required / no declared default |
| owner_object_id | `ObjectId` | required / no declared default |
| desired_state | `str` | required / no declared default |
| gap_assessment_id | `str &#124; None` | `None` |
| gap | `str &#124; None` | `None` |
| next_proposal | `dict[str, Any] &#124; None` | `None` |
| outcomes | `tuple[dict[str, Any], ...]` | `()` |

### `LearningGoalContext`

[Source L32–40](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_goals.py:32); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| principal | `PrincipalContext` | required / no declared default |
| goals | `tuple[LearningGoalLead, ...]` | `()` |
| complete | `bool` | `False` |
| authorization_inputs | `tuple[dict[str, Any], ...]` | `()` |

### `LearningGoalReader`

[Source L43–52](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_goals.py:43); bases: `Protocol`.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

## Instance-state assignment sites

These are writes to `self.member` inside selected function spans. They expose state placement, not a complete mutation/alias analysis. A default expression is deliberately not copied.

| Member | Function | Line | Annotation | RHS kind |
| --- | --- | --- | --- | --- |
| none detected | — | — | — | — |

## Explicit mutable closure state

No explicit `nonlocal` declarations in selected bodies. Mutable objects captured without `nonlocal` are not excluded by this result.
