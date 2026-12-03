# `src/fyralis/app/compose.py`

**Owner:** Current composition root. **Scope:** shared_boundary.

Choose current concrete providers/stores/adapters and dependency authorizers; configuration or proof must not silently dispatch another architecture.

Current source: [src/fyralis/app/compose.py](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/compose.py:1). SHA256 `c25224a62798bc8d1f6251f6181fd0c64514b0962127ddbd4fce06b51fc1bd51`. Whole file 751 lines; 1 selected functions and 0 selected classes. Shared-file exclusions are intentional, not claimed reviewed.

**Applicable component findings:** [L02](../03-removal-register.md#L02); [L03](../03-removal-register.md#L03); [L15](../03-removal-register.md#L15); [L18](../03-removal-register.md#L18). These are component-level decisions; they do not classify each helper as deletable.

**Reconstruction custody:** The whole file matches the earlier source-semantic reconstruction.

## Functions

Declared contracts and direct syntax are extracted; semantic process descriptions are authored prior reconstruction or explicit current-delta review. Calls omit nested function bodies (those have separate entries). Raise lists omit exceptions propagated by callees. SQL names are literal-string candidates, not a complete query/transaction graph. Basename caller counts are navigation, not resolved reachability.

### `compose_runtime`

[Current source L154–751](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/compose.py:154). **Source-matched prior reconstruction.**

**Input contract:** `compose_runtime(connect: ConnectionFactory, model: SemanticModel, *, clock: Clock | None=None, candidate_backend: CandidateSearchBackend | None=None, state_embedding_transport: EmbeddingTransport | None=None, question_embedding_transport: EmbeddingTransport | None=None, identity_model: IdentityModel | None=None, semantic_config: SemanticExecutionConfig | None=None, semantic_lease_duration: timedelta | None=None, workflow_lease_duration: timedelta | None=None, workflow_max_attempts: int=2, assimilation_batch_size: int=1, assimilation_batch_policy: AssimilationBatchPolicy | None=None, normal_write_capabilities: frozenset[RunCapability] | None=None, assimilation_fault_injector: WorkflowFaultInjector | None=None, reconciliation_fault_injector: ReconciliationFaultInjector | None=None, scientific_learning_model: ScientificLearningModel | None=None, identity_review_model: IdentityReviewModel | None=None, goal_review_model: GoalReviewModel | None=None, goal_review_authorizer: GoalReviewAuthorizer | None=None, person_goal_model: PersonGoalModel | None=None, person_goal_actor_object_id: ObjectId | None=None, person_goal_owner_object_ids: frozenset[ObjectId]=frozenset(), person_goal_authorizer: Callable[[PrincipalContext, ObjectId], bool] | None=None, goal_consolidation_authorizer: GoalReviewAuthorizer | None=None, belief_reconciliation_model: BeliefReconciliationModel | None=None, goal_declaration_authorizer: GoalDeclarationAuthorizer | None=None, goal_gap_authorizer: GoalGapAuthorizer | None=None, goal_gap_reader_authorizer: GoalGapAuthorizer | None=None, goal_graph_authorizer: GoalGraphAuthorizer | None=None, goal_graph_reader_authorizer: GoalGraphAuthorizer | None=None, authority_binding_authorizer: AuthorityBindingAuthorizer | None=None, decision_authorizer: DecisionAuthorizer | None=None, delegation_authorizer: DelegationAuthorizer | None=None, scenario_authorizer: ScenarioAuthorizer | None=None, goal_gap_config: SemanticExecutionConfig | None=None, goal_outcome_authorizer: GoalGapAuthorizer | None=None, goal_outcome_observation_authorizer: GoalDeclarationAuthorizer | None=None, goal_next_authorizer: GoalGapAuthorizer | None=None, goal_next_inquiry_authorizer: GoalGapAuthorizer | None=None, goal_clarification_authorizer: GoalDeclarationAuthorizer | None=None, capability_inquiry_authorizer: GoalDeclarationAuthorizer | None=None, capability_operation_authorizer: OperationAuthorizer | None=None, capability_operation_learning_principal: PrincipalContext | None=None, goal_gap_worker_authorizer: GoalGapWorkerAuthorizer | None=None, work: WorkService | None=None, demonstration_authorizer: GoalDeclarationAuthorizer | None=None, capability_execution: CapabilityExecutionService | None=None, work_factory: Callable[[EvidenceLedger, PostgresCapabilityStore], tuple[WorkService, CapabilityExecutionService | None]] | None=None, company_work_installation: 'CompanyWorkInstallation | None'=None, runtime_settings: RuntimeSettingsService | None=None, learning_semantic_config: SemanticExecutionConfig | None=None)`.

**Output contract:** `RuntimeApplication`. Explicit return shapes: `company_work_installation.bind(application) if company_work_installation is not None else application`.

**Process / meaning:** `compose_runtime` requires a connection factory and SemanticModel; all provider selection, operation authorizers, optional embedding transports, installed Work and clocks are caller supplied. It rejects competing Work installation paths and mismatched Work/dispatcher/capability-store identities. Default ordinary write capabilities are Search and Object State; MEMORY_EDIT is rejected as retired. Object State selects the State-only prompt/protocol, with the native-inline pair required together. Ask gets its separate non-inline question protocol. State embedding digest is appended to retrieval version; candidate backend, State embeddings and question index embeddings are individually optional.

**Direct call expressions:** `AssimilationWorker`; `AuthorityBindingService`; `BackgroundLearningWorker`; `CapabilityInquiryService`; `CapabilityRequestService`; `CapabilityRequestWorkService`; `DecisionService`; `DelegationService`; `DemonstrationService`; `DocumentRouteCoordinator`; `EvidenceLedger`; `FixedCountBatchPolicy`; `GoalClarificationService`; `GoalDeclarationService`; `GoalGapService`; `GoalGapWorker`; `GoalGraphService`; `GoalLearningReader`; `GoalNextService`; `GoalOutcomeService`; `GoalReasoningCoordinator`; `GoalReviewService`; `IdentityReviewReader`; `IdentityReviewTask`; `IdentityService`; `MemoryLedger`; `ObjectRegistry`; `PersonGoalService`; `PostgresAssimilationBatches`; `PostgresAssimilationJobs`; `PostgresAuthorityBindingStore`; `PostgresDecisionStore`; `PostgresDelegationStore`; `PostgresDocumentCheckpoints`; `PostgresGoalGapStore`; `PostgresGoalGraphStore`; `PostgresGoalStore`; `PostgresInvestigationStore`; `PostgresLearningStateWriter`; `PostgresObjectLocalStateStore`; `PostgresProductRequests`; `PostgresReconciliationStore`; `PostgresRetrieval`; `PostgresRunJournal`; `PostgresScenarioStore`; `PostgresScientificLearningLoop`; `QuestionAnsweringService`; `QuestionIndex`; `ReconciliationImpactSelector`; `ReconciliationSemanticModel`; `ReconciliationWorker`; `RuntimeApplication`; `RuntimeDatabaseScope`; `ScenarioService`; `SemanticExecutionConfig`; `SemanticLoop`; `TrustedAdmission`; `ValueError`; `all`; `any`; `callable`; `cast`; `company_work_installation.bind`; `config.model_copy`; `float`; `frozenset`; `getattr`; `goal_question_config.model_copy`; `isinstance`; `learning_config.model_dump`; `max`; `request_work.install`; `settings.learning.model_dump`; `settings.provider.model_dump`; `settings.semantic_config`; `timedelta`; `work_factory`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 246 repository call-name candidates; roots `{'src': 2, 'scripts': 35, 'tests': 205, 'fyralis_evaluation': 3, 'demo': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `a701df50ff049fae1e768da4c27470b1ae5e550f4d64d5592400d130ff3ef6de`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#compose-compose-runtime-154).

## Declared classes and fields

The owner above owns the component contract; individual fields retain the declaring type below. Defaults and annotations do not prove every field is model-authored, persisted or applicable in every phase. See dynamic/generic schema distinction in the coverage report.

## Instance-state assignment sites

These are writes to `self.member` inside selected function spans. They expose state placement, not a complete mutation/alias analysis. A default expression is deliberately not copied.

| Member | Function | Line | Annotation | RHS kind |
| --- | --- | --- | --- | --- |
| none detected | — | — | — | — |

## Explicit mutable closure state

No explicit `nonlocal` declarations in selected bodies. Mutable objects captured without `nonlocal` are not excluded by this result.
