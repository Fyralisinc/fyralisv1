# `src/fyralis/app/goal_reasoning.py`

**Owner:** Goal orchestration adapter. **Scope:** learning_and_direct_collaborator.

Compose pending/completed Learning with Goal reasoning while keeping phase budgets, purpose and authorized handoff distinct.

Current source: [src/fyralis/app/goal_reasoning.py](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/goal_reasoning.py:1). SHA256 `13fb994acb8211bef9f51ba65ae93df2b91e0f2a77625b1fe0214b8762a6e64f`. Whole file 449 lines; 21 selected functions and 2 selected classes. Shared-file exclusions are intentional, not claimed reviewed.

**Applicable component findings:** [L03](../03-removal-register.md#L03); [L14](../03-removal-register.md#L14). These are component-level decisions; they do not classify each helper as deletable.

**Reconstruction custody:** The whole file matches the earlier source-semantic reconstruction.

## Functions

Declared contracts and direct syntax are extracted; semantic process descriptions are authored prior reconstruction or explicit current-delta review. Calls omit nested function bodies (those have separate entries). Raise lists omit exceptions propagated by callees. SQL names are literal-string candidates, not a complete query/transaction graph. Basename caller counts are navigation, not resolved reachability.

### `GoalReasoningSession.__init__`

[Current source L45–72](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/goal_reasoning.py:45). **Current function directly inspected for this audit.**

**Input contract:** `GoalReasoningSession.__init__(self, answering: QuestionAnsweringService, loop: SemanticLoop, steps: GoalSteps | Callable[[QuestionPreparer], GoalSteps], *, deferred: bool=False, principal: PrincipalContext | None=None)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Owns a single shared Goal reasoning session: answering/semantic services, cleanup stack, step generator, prepared question/request, conversation/turn, principal, Learning input references and completion/dispatch/deferral state. A callable workflow receives the synchronous prepare callback. Starts immediately unless explicitly deferred; it creates no independent publication authority.

**Direct call expressions:** `ExitStack`; `callable`; `self.start`; `steps`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 133 repository call-name candidates; roots `{'src': 40, 'scripts': 11, 'tests': 77, 'fyralis_evaluation': 4, 'demo': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `e685459904ad4901858cc85698ab7dc46dd6fe6b08417eaa956c20a10bb73ebe`. [Prior detailed dossier](../../../system-reconstruction/semantic/13-app-goals.md#goal-reasoning-goalreasoningsession-init-l45).

### `GoalReasoningSession.start`

[Current source L74–94](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/goal_reasoning.py:74). **Current function directly inspected for this audit.**

**Input contract:** `GoalReasoningSession.start(self)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Idempotently starts the session and records a monotonic start time. A before-start callback must seal a Learning input unless it explicitly deferred pending Learning; deferred sessions start no Goal question. Otherwise advances the workflow, recording native failure while preserving and rethrowing the original exception.

**Direct call expressions:** `ValueError`; `monotonic`; `self._advance`; `self.before_start`; `self.fail`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 97 repository call-name candidates; roots `{'src': 28, 'scripts': 9, 'tests': 52, 'fyralis_evaluation': 6, 'demo': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `d779800e6ca6bbd94d1ea0970520c05d3d62661a0f1de6ae16cb691a00aa0052`. [Prior detailed dossier](../../../system-reconstruction/semantic/13-app-goals.md#goal-reasoning-goalreasoningsession-start-l74).

### `GoalReasoningSession.defer_learning`

[Current source L96–115](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/goal_reasoning.py:96). **Source-matched prior reconstruction.**

**Input contract:** `GoalReasoningSession.defer_learning(self, *, status: str, learning_run_id: str, pending_seed_ids: tuple[str, ...])`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Leave native Goal work pending without importing unfinished model context.

**Direct call expressions:** `ValueError`; `list`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 3 repository call-name candidates; roots `{'src': 2, 'tests': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `ece2ff79f0ee6b35dd70cc78753e46e45152eece475d63263138b01a00a8f44d`. [Prior detailed dossier](../../../system-reconstruction/semantic/13-app-goals.md#goal-reasoning-goalreasoningsession-defer-learning-l96).

### `GoalReasoningSession._prepare_question`

[Current source L117–125](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/goal_reasoning.py:117). **Source-matched prior reconstruction.**

**Input contract:** `GoalReasoningSession._prepare_question(self, question: QuestionRequest)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Prepare one native question synchronously; never open its conversation here.

**Direct call expressions:** `PermissionError`; `RuntimeError`; `next`; `self._answering.answer_steps`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `PermissionError`, `RuntimeError`.

**Connections:** 9 repository call-name candidates; roots `{'src': 3, 'tests': 6}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `e90a3c6e5ad2dcca14bd11f30992e1c4efa2db99442f53cd9cc5575a4679aef7`. [Prior detailed dossier](../../../system-reconstruction/semantic/13-app-goals.md#goal-reasoning-goalreasoningsession-prepare-question-l117).

### `GoalReasoningSession._advance`

[Current source L127–151](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/goal_reasoning.py:127). **Current function directly inspected for this audit.**

**Input contract:** `GoalReasoningSession._advance(self, released: ReleasedQuestionAnswer | None=None)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Pulls or resumes the Goal workflow generator, enforces principal equality and exact prepared-question handoff, consumes preparation once, and enters the native semantic conversation. Returns when a model turn is needed; automatically releases already completed native results. Generator completion sets session result/completed only if no prepared question was left unconsumed.

**Direct call expressions:** `PermissionError`; `RuntimeError`; `next`; `self._loop.conversation`; `self._prepare_question`; `self._release`; `self._stack.enter_context`; `self._steps.send`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `PermissionError`, `RuntimeError`.

**Connections:** 5 repository call-name candidates; roots `{'src': 5}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `cde17fde4f26dd02765ef9565295108a9f2397fc59733154c4355e83966be1f3`. [Prior detailed dossier](../../../system-reconstruction/semantic/13-app-goals.md#goal-reasoning-goalreasoningsession-advance-l127).

### `GoalReasoningSession._release`

[Current source L153–162](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/goal_reasoning.py:153). **Current function directly inspected for this audit.**

**Input contract:** `GoalReasoningSession._release(self)`.

**Output contract:** `ReleasedQuestionAnswer`. Explicit return shapes: `released`.

**Process / meaning:** Feeds exactly one completed native conversation outcome back to the answering generator and requires it to terminate with ReleasedQuestionAnswer. Closes native conversation contexts; an unexpected additional semantic execution is a runtime error.

**Direct call expressions:** `RuntimeError`; `cast`; `self._answer_steps.send`; `self._stack.close`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `RuntimeError`.

**Connections:** 5 repository call-name candidates; roots `{'src': 5}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `9828b93999dc173c05b370b1625d0617f422448d73429151dd767fdf65ac7f37`. [Prior detailed dossier](../../../system-reconstruction/semantic/13-app-goals.md#goal-reasoning-goalreasoningsession-release-l153).

### `GoalReasoningSession.accept`

[Current source L164–175](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/goal_reasoning.py:164). **Current function directly inspected for this audit.**

**Input contract:** `GoalReasoningSession.accept(self, response: SemanticTurnResponse)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Requires a pending, incomplete native conversation. Accepts the typed response through that conversation; either exposes its next turn or releases the completed result and advances the Goal workflow. Failure is recorded through native ownership and the original exception is rethrown.

**Direct call expressions:** `ValueError`; `self._advance`; `self._conversation.accept`; `self._release`; `self.fail`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 85 repository call-name candidates; roots `{'src': 9, 'tests': 76}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `792f02c98bf96ca5538b6d16be9df72d8feccf40d3fe8b23839462cbdb42898c`. [Prior detailed dossier](../../../system-reconstruction/semantic/13-app-goals.md#goal-reasoning-goalreasoningsession-accept-l164).

### `GoalReasoningSession.authorize_original`

[Current source L177–185](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/goal_reasoning.py:177). **Current function directly inspected for this audit.**

**Input contract:** `GoalReasoningSession.authorize_original(self, item: ContextEvidence)`.

**Output contract:** `EvidenceId`. Explicit return shapes: `self._answering.reauthorize_original(self.principal, self.turn.request.context, item)`.

**Process / meaning:** Requires an active principal and Goal turn, then reauthorizes the exact original against that turn's canonical context via answering. Converts domain/question refusal into actionable ValueError without granting access or silently replacing the source.

**Direct call expressions:** `PermissionError`; `ValueError`; `self._answering.reauthorize_original`; `str`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `PermissionError`, `ValueError`.

**Connections:** 6 repository call-name candidates; roots `{'src': 5, 'tests': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `11e8002f4d63610bdfa82e84ef0d9507d57a32cc02b34fc7699e41055cb67934`. [Prior detailed dossier](../../../system-reconstruction/semantic/13-app-goals.md#goal-reasoning-goalreasoningsession-authorize-original-l177).

### `GoalReasoningSession.authorize_objects`

[Current source L187–195](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/goal_reasoning.py:187). **Current function directly inspected for this audit.**

**Input contract:** `GoalReasoningSession.authorize_objects(self, items: tuple[ContextObject, ...])`.

**Output contract:** `dict[str, ObjectId]`. Explicit return shapes: `self._answering.reauthorize_objects(self.principal, self.turn.request.context, items)`.

**Process / meaning:** Requires active principal/turn and asks the answering service to reauthorize the selected context Objects. Returns current canonical ID mapping; domain/question refusal becomes actionable ValueError, not permission to use an old identity mapping.

**Direct call expressions:** `PermissionError`; `ValueError`; `self._answering.reauthorize_objects`; `str`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `PermissionError`, `ValueError`.

**Connections:** 1 repository call-name candidates; roots `{'tests': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `98cf769f19acdc701386f850cf3f2ecafffa5fab26cfe19af2b54ae858466cea`. [Prior detailed dossier](../../../system-reconstruction/semantic/13-app-goals.md#goal-reasoning-goalreasoningsession-authorize-objects-l187).

### `GoalReasoningSession.object_reference`

[Current source L197–204](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/goal_reasoning.py:197). **Source-matched prior reconstruction.**

**Input contract:** `GoalReasoningSession.object_reference(self, object_id: ObjectId)`.

**Output contract:** `RunHandle`. Explicit return shapes: `make_run_handle(self.principal.tenant_id, self.turn.request.context.snapshot, HandleKind.OBJECT, str(object_id))`.

**Process / meaning:** Issue current-scope identity spelling, without granting eligibility or access.

**Direct call expressions:** `PermissionError`; `make_run_handle`; `str`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `PermissionError`.

**Connections:** 5 repository call-name candidates; roots `{'src': 4, 'tests': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `36256b32d4846cb0cec6e5bdaf6a71f72bb0f37884b37952c9eef0ae8be408e8`. [Prior detailed dossier](../../../system-reconstruction/semantic/13-app-goals.md#goal-reasoning-goalreasoningsession-object-reference-l197).

### `GoalReasoningSession.acquire_original`

[Current source L206–226](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/goal_reasoning.py:206). **Source-matched prior reconstruction.**

**Input contract:** `GoalReasoningSession.acquire_original(self, evidence_id: EvidenceId)`.

**Output contract:** `RunHandle`. Explicit return shapes: `handle`.

**Process / meaning:** Reissue a session-known original through this question's native exact reader.

The provider retains only canonical identities from its actually authorized reads.
This spelling grants nothing: the executor checks current source/document rights,
frozen cutoff and native budgets, then journals the newly acquired input normally.

**Direct call expressions:** `PermissionError`; `ValueError`; `make_run_handle`; `reader`; `str`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `PermissionError`, `ValueError`.

**Connections:** 3 repository call-name candidates; roots `{'src': 2, 'tests': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `bb957f16512f618ca1bbcfe9822c378f8e131cb19012a10d872e45596a16f0bb`. [Prior detailed dossier](../../../system-reconstruction/semantic/13-app-goals.md#goal-reasoning-goalreasoningsession-acquire-original-l206).

### `GoalReasoningSession.fail`

[Current source L228–248](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/goal_reasoning.py:228). **Current function directly inspected for this audit.**

**Input contract:** `GoalReasoningSession.fail(self, error: BaseException)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Clears unconsumed prepared inputs, records failure in an unfinished native conversation, throws the original error into the workflow, and closes remaining resources. Secondary receipt/cleanup failures are notes on the primary error rather than replacements or retry triggers.

**Direct call expressions:** `error.add_note`; `self._conversation.fail`; `self._steps.throw`; `self.close`; `type`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 107 repository call-name candidates; roots `{'src': 12, 'tests': 95}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `b736fa0dc0f31f32688766e014bdf437c6bd849cc63f93aacf80e2d4f38f5521`. [Prior detailed dossier](../../../system-reconstruction/semantic/13-app-goals.md#goal-reasoning-goalreasoningsession-fail-l228).

### `GoalReasoningSession.close`

[Current source L250–266](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/goal_reasoning.py:250). **Current function directly inspected for this audit.**

**Input contract:** `GoalReasoningSession.close(self, *, error: BaseException | None=None)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Closes the native context stack and both answering/workflow generators, clearing prepared state. Preserves a supplied primary failure while adding secondary cleanup notes; without a primary failure it raises the first cleanup error.

**Direct call expressions:** `action`; `actions.append`; `primary.add_note`; `type`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `primary`.

**Connections:** 168 repository call-name candidates; roots `{'src': 30, 'scripts': 20, 'tests': 117, 'demo': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `1b1bda1f1e95400052d36fbf2dbcf6d52d19a30fa1e7314fcfd4dd6ae159690c`. [Prior detailed dossier](../../../system-reconstruction/semantic/13-app-goals.md#goal-reasoning-goalreasoningsession-close-l250).

### `goal_update_steps`

[Current source L269–304](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/goal_reasoning.py:269). **Current function directly inspected for this audit.**

**Input contract:** `goal_update_steps(gaps: GoalGapService, next_service: GoalNextService, principal: PrincipalContext, refresh_ids: tuple[str, ...], *, learning_inputs: Callable[[], tuple[LearningRunInput, ...]]=lambda: (), prepare_question: QuestionPreparer | None=None)`.

**Output contract:** `Generator[QuestionRequest, ReleasedQuestionAnswer, list[dict[str, Any]]]`. Explicit return shapes: `results`.

**Process / meaning:** Runs requested Goal gap refreshes using the session's authorized Learning inputs. For a completed gap, reads current Goal standing and Next authorization; only a declared and authorized Goal gets a deterministic assessment-bound Next command through its native resolve workflow. Returns each gap and optional Next result.

**Direct call expressions:** `GoalNextResolveRequest`; `gap.model_dump`; `gaps._current_goal`; `gaps.refresh_steps`; `learning_inputs`; `next_service.authorized`; `next_service.resolve_steps`; `result.model_dump`; `results.append`; `str`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 20 repository call-name candidates; roots `{'src': 2, 'tests': 18}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `2a5e0f90f7fbac35b4d07f777401df9a15c740e516a596b78593acad3fcee5e3`. [Prior detailed dossier](../../../system-reconstruction/semantic/13-app-goals.md#goal-reasoning-goal-update-steps-l269).

### `GoalReasoningCoordinator.__init__`

[Current source L310–319](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/goal_reasoning.py:310). **Current function directly inspected for this audit.**

**Input contract:** `GoalReasoningCoordinator.__init__(self, model: Any, answering: QuestionAnsweringService, loop: SemanticLoop, gaps: GoalGapService, next_service: GoalNextService)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Stores the concrete model, answering/semantic services and Gap/Next services. It coordinates existing native writers and does not create a new provider or publication authority.

**Direct call expressions:** None in this body.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 133 repository call-name candidates; roots `{'src': 40, 'scripts': 11, 'tests': 77, 'fyralis_evaluation': 4, 'demo': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `fbaa420ffb66b3d36e5c24ce380f0f5e56107ab0e844f8ea5f1514d8b58abd43`. [Prior detailed dossier](../../../system-reconstruction/semantic/13-app-goals.md#goal-reasoning-goalreasoningcoordinator-init-l310).

### `GoalReasoningCoordinator.pending`

[Current source L321–364](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/goal_reasoning.py:321). **Current function directly inspected for this audit.**

**Input contract:** `GoalReasoningCoordinator.pending(self, principal: PrincipalContext, *, limit: int=1, goal_ids: tuple[str, ...]=())`.

**Output contract:** `GoalReasoningSession`. Explicit return shapes: `session`.

**Process / meaning:** Selects bounded pending gap refreshes, then fills remaining capacity with pending Next commands in the requested Goal scope. Builds a deferred session whose workflow reads that session's sealed Learning references when each question is prepared. Empty work completes without dispatch.

**Direct call expressions:** `GoalReasoningSession`; `bool`; `len`; `max`; `self._gaps.pending_refresh_ids`; `self._next.pending_commands`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 44 repository call-name candidates; roots `{'src': 5, 'scripts': 1, 'tests': 38}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `e09f80816d755b73a8f5fd3473e80e89ca8db3dcdd36fd8653c761d896ff1785`. [Prior detailed dossier](../../../system-reconstruction/semantic/13-app-goals.md#goal-reasoning-goalreasoningcoordinator-pending-l321).

### `GoalReasoningCoordinator.pending.steps`

[Current source L337–355](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/goal_reasoning.py:337). **Current function directly inspected for this audit.**

**Input contract:** `GoalReasoningCoordinator.pending.steps(prepare_question: QuestionPreparer)`.

**Output contract:** `GoalSteps`. Explicit return shapes: `results`.

**Process / meaning:** Runs the selected refresh/Next workflow in order, obtaining Learning references from the enclosing session and using its synchronous preparation callback. Returns collected native results; it does not infer publication from model prose.

**Direct call expressions:** `goal_update_steps`; `result.model_dump`; `results.append`; `self._next.resolve_steps`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 9 repository call-name candidates; roots `{'src': 1, 'tests': 8}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `b5c4dbe59f8125328900627c1ff45dab410ecd1b621b2747507d32d4dfd0cc69`. [Prior detailed dossier](../../../system-reconstruction/semantic/13-app-goals.md#goal-reasoning-goalreasoningcoordinator-pending-steps-l337).

### `GoalReasoningCoordinator.run_session`

[Current source L366–382](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/goal_reasoning.py:366). **Current function directly inspected for this audit.**

**Input contract:** `GoalReasoningCoordinator.run_session(self, session: GoalReasoningSession)`.

**Output contract:** `Any`. Explicit return shapes: `session.result`.

**Process / meaning:** Rejects a Learning-deferred session, dispatches the model only for incomplete eligible native Goal work and requires the session to finish its native publications. On failure preserves the primary exception, records native failure and always closes the session.

**Direct call expressions:** `ValueError`; `self._model.run_goal_reasoning_with_tools`; `session.close`; `session.fail`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 6 repository call-name candidates; roots `{'src': 3, 'tests': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `d8c84f42729cffb92774540ac0bb5593529b891abfeebffe3e13bf842a568f98`. [Prior detailed dossier](../../../system-reconstruction/semantic/13-app-goals.md#goal-reasoning-goalreasoningcoordinator-run-session-l366).

### `GoalReasoningCoordinator.run_cycle`

[Current source L384–420](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/goal_reasoning.py:384). **Current function directly inspected for this audit.**

**Input contract:** `GoalReasoningCoordinator.run_cycle(self, worker: Any, principal: PrincipalContext, *, limit: int=1, goal_ids: tuple[str, ...]=(), **options: Any)`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `cast(dict[str, Any], result)`.

**Process / meaning:** Creates pending Goal work and offers that same session to the worker's combined research cycle. It starts an independent Goal-only conversation only if no combined dispatch was attempted and no explicit Learning deferral exists; an attempted failed combined contact never triggers another call here. Returns worker and Goal disposition with cleanup/failure preservation.

**Direct call expressions:** `cast`; `self.pending`; `self.run_session`; `session.close`; `session.fail`; `worker.run_once`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 9 repository call-name candidates; roots `{'tests': 9}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `67b1c393327407e977c6786b3c053c192a03fde41d5d1c318d24679dd7ff9a77`. [Prior detailed dossier](../../../system-reconstruction/semantic/13-app-goals.md#goal-reasoning-goalreasoningcoordinator-run-cycle-l384).

### `GoalReasoningCoordinator.refresh`

[Current source L422–434](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/goal_reasoning.py:422). **Current function directly inspected for this audit.**

**Input contract:** `GoalReasoningCoordinator.refresh(self, principal: PrincipalContext, refresh_id: str)`.

**Output contract:** `GoalGapStatus`. Explicit return shapes: `GoalGapStatus.model_validate(self.run_session(session)[0]['gap'])`.

**Process / meaning:** Creates a native Goal session for one explicit gap refresh and optional eligible Next, runs it through the coordinator and validates the returned gap status type.

**Direct call expressions:** `GoalGapStatus.model_validate`; `GoalReasoningSession`; `self.run_session`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 72 repository call-name candidates; roots `{'src': 2, 'scripts': 5, 'tests': 62, 'fyralis_evaluation': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `cceebf455c2c264a28f3b1f9cae567600a53b3e8b8f6646cd16ed88a7ba482b4`. [Prior detailed dossier](../../../system-reconstruction/semantic/13-app-goals.md#goal-reasoning-goalreasoningcoordinator-refresh-l422).

### `GoalReasoningCoordinator.resolve`

[Current source L436–449](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/goal_reasoning.py:436). **Current function directly inspected for this audit.**

**Input contract:** `GoalReasoningCoordinator.resolve(self, principal: PrincipalContext, goal_id: str, command: GoalNextResolveRequest)`.

**Output contract:** `GoalNextRun`. Explicit return shapes: `cast(GoalNextRun, self.run_session(session))`.

**Process / meaning:** Creates a native session for one exact Goal Next resolve command with its prepared-question callback, runs it and returns the typed native Next outcome.

**Direct call expressions:** `GoalReasoningSession`; `cast`; `self.run_session`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 541 repository call-name candidates; roots `{'src': 48, 'scripts': 325, 'tests': 163, 'fyralis_evaluation': 2, 'demo': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `73e3c13e71725deccde27ae91c84f7719c983460075246aaab5fed881188e13b`. [Prior detailed dossier](../../../system-reconstruction/semantic/13-app-goals.md#goal-reasoning-goalreasoningcoordinator-resolve-l436).

## Declared classes and fields

The owner above owns the component contract; individual fields retain the declaring type below. Defaults and annotations do not prove every field is model-authored, persisted or applicable in every phase. See dynamic/generic schema distinction in the coverage report.

### `GoalReasoningSession`

[Source L44–266](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/goal_reasoning.py:44); bases: none.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

### `GoalReasoningCoordinator`

[Source L307–449](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/goal_reasoning.py:307); bases: none.

Same conversation for related understanding, Gap and Next; native writers stay separate.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

## Instance-state assignment sites

These are writes to `self.member` inside selected function spans. They expose state placement, not a complete mutation/alias analysis. A default expression is deliberately not copied.

| Member | Function | Line | Annotation | RHS kind |
| --- | --- | --- | --- | --- |
| `_answering` | `GoalReasoningSession.__init__` | 54 | unannotated here | Tuple |
| `_loop` | `GoalReasoningSession.__init__` | 54 | unannotated here | Tuple |
| `_stack` | `GoalReasoningSession.__init__` | 55 | unannotated here | Call |
| `_answer_steps` | `GoalReasoningSession.__init__` | 56 | Any | Constant |
| `_prepared_question` | `GoalReasoningSession.__init__` | 57 | QuestionRequest &#124; None | Constant |
| `_prepared_request` | `GoalReasoningSession.__init__` | 58 | SemanticRunRequest &#124; None | Constant |
| `_conversation` | `GoalReasoningSession.__init__` | 59 | SemanticConversation &#124; None | Constant |
| `turn` | `GoalReasoningSession.__init__` | 60 | SemanticConversationTurn &#124; None | Constant |
| `result` | `GoalReasoningSession.__init__` | 61 | Any | Constant |
| `principal` | `GoalReasoningSession.__init__` | 62 | unannotated here | Name |
| `started` | `GoalReasoningSession.__init__` | 63 | unannotated here | Constant |
| `started_at` | `GoalReasoningSession.__init__` | 64 | float &#124; None | Constant |
| `before_start` | `GoalReasoningSession.__init__` | 65 | Callable[[], LearningRunInput &#124; None] &#124; None | Constant |
| `learning_run_inputs` | `GoalReasoningSession.__init__` | 66 | tuple[LearningRunInput, ...] | Tuple |
| `completed` | `GoalReasoningSession.__init__` | 67 | unannotated here | Constant |
| `dispatched` | `GoalReasoningSession.__init__` | 68 | unannotated here | Constant |
| `deferred` | `GoalReasoningSession.__init__` | 69 | dict[str, Any] &#124; None | Constant |
| `_steps` | `GoalReasoningSession.__init__` | 70 | unannotated here | IfExp |
| `started` | `GoalReasoningSession.start` | 89 | unannotated here | Constant |
| `_prepared_question` | `GoalReasoningSession.defer_learning` | 108 | unannotated here | Tuple |
| `_prepared_request` | `GoalReasoningSession.defer_learning` | 108 | unannotated here | Tuple |
| `deferred` | `GoalReasoningSession.defer_learning` | 109 | unannotated here | Dict |
| `_answer_steps` | `GoalReasoningSession._prepare_question` | 123 | unannotated here | Call |
| `_prepared_question` | `GoalReasoningSession._prepare_question` | 125 | unannotated here | Tuple |
| `_prepared_request` | `GoalReasoningSession._prepare_question` | 125 | unannotated here | Tuple |
| `_prepared_question` | `GoalReasoningSession.fail` | 229 | unannotated here | Tuple |
| `_prepared_request` | `GoalReasoningSession.fail` | 229 | unannotated here | Tuple |
| `_prepared_question` | `GoalReasoningSession.close` | 251 | unannotated here | Tuple |
| `_prepared_request` | `GoalReasoningSession.close` | 251 | unannotated here | Tuple |
| `_model` | `GoalReasoningCoordinator.__init__` | 318 | unannotated here | Tuple |
| `_answering` | `GoalReasoningCoordinator.__init__` | 318 | unannotated here | Tuple |
| `_loop` | `GoalReasoningCoordinator.__init__` | 318 | unannotated here | Tuple |
| `_gaps` | `GoalReasoningCoordinator.__init__` | 319 | unannotated here | Tuple |
| `_next` | `GoalReasoningCoordinator.__init__` | 319 | unannotated here | Tuple |
| `started_at` | `GoalReasoningSession.start` | 78 | unannotated here | Call |
| `learning_run_inputs` | `GoalReasoningSession.start` | 88 | unannotated here | Tuple |
| `principal` | `GoalReasoningSession._advance` | 140 | unannotated here | Attribute |
| `_prepared_question` | `GoalReasoningSession._advance` | 146 | unannotated here | Tuple |
| `_prepared_request` | `GoalReasoningSession._advance` | 146 | unannotated here | Tuple |
| `_conversation` | `GoalReasoningSession._advance` | 147 | unannotated here | Call |
| `turn` | `GoalReasoningSession.fail` | 247 | unannotated here | Constant |
| `started` | `GoalReasoningSession.start` | 84 | unannotated here | Constant |
| `turn` | `GoalReasoningSession._advance` | 149 | unannotated here | Attribute |
| `turn` | `GoalReasoningSession.accept` | 172 | unannotated here | Attribute |
| `completed` | `GoalReasoningSession._advance` | 136 | unannotated here | Tuple |
| `result` | `GoalReasoningSession._advance` | 136 | unannotated here | Tuple |
| `turn` | `GoalReasoningSession._advance` | 136 | unannotated here | Tuple |

## Explicit mutable closure state

No explicit `nonlocal` declarations in selected bodies. Mutable objects captured without `nonlocal` are not excluded by this result.
