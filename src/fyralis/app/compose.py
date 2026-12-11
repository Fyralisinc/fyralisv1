from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import timedelta
from typing import TYPE_CHECKING, Any, cast

from psycopg import Connection

from fyralis.answering import (
    PostgresGoalGapStore,
    PostgresProductRequests,
    QuestionAnsweringService,
    QuestionIndex,
)
from fyralis.app.authority_bindings import AuthorityBindingAuthorizer, AuthorityBindingService
from fyralis.app.capability_execution import CapabilityExecutionService
from fyralis.app.capability_inquiries import CapabilityInquiryService
from fyralis.app.capability_request_work import CapabilityRequestWorkService
from fyralis.app.capability_requests import CapabilityRequestService, OperationAuthorizer
from fyralis.app.database_scope import RuntimeDatabaseScope
from fyralis.app.decisions import DecisionAuthorizer, DecisionService
from fyralis.app.delegations import DelegationAuthorizer, DelegationService
from fyralis.app.demonstrations import DemonstrationService
from fyralis.app.goal_clarifications import GoalClarificationService
from fyralis.app.goal_declarations import GoalDeclarationAuthorizer, GoalDeclarationService
from fyralis.app.goal_gap_worker import GoalGapWorker, GoalGapWorkerAuthorizer
from fyralis.app.goal_gaps import GoalGapAuthorizer, GoalGapService
from fyralis.app.goal_graph import GoalGraphAuthorizer, GoalGraphService
from fyralis.app.goal_next import GoalNextService
from fyralis.app.goal_outcomes import GoalOutcomeService
from fyralis.app.goal_reasoning import GoalReasoningCoordinator
from fyralis.app.goal_review import GoalReviewAuthorizer, GoalReviewService
from fyralis.app.learning_goals import GoalLearningReader
from fyralis.app.learning_worker import BackgroundLearningWorker
from fyralis.app.person_goals import PersonGoalModel, PersonGoalService
from fyralis.app.runtime_settings import RuntimeSettingsService
from fyralis.app.scenarios import ScenarioAuthorizer, ScenarioService
from fyralis.connectors import PostgresDocumentCheckpoints
from fyralis.evidence import EvidenceLedger
from fyralis.execution import WorkService
from fyralis.foundation import Clock, ObjectId, PostgresSessionLocks, PrincipalContext
from fyralis.memory import MemoryLedger
from fyralis.objects import IdentityModel, IdentityReviewReader, IdentityService, ObjectRegistry
from fyralis.retrieval import CandidateSearchBackend, EmbeddingTransport, PostgresRetrieval
from fyralis.semantic_loop import (
    INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    STATE_ONLY_PROMPT_VERSION,
    STATE_ONLY_PROTOCOL_VERSION,
    BeliefReconciliationModel,
    DeadlineModel,
    GoalReviewModel,
    IdentityReviewModel,
    IdentityReviewTask,
    PostgresAuthorityBindingStore,
    PostgresCapabilityStore,
    PostgresDecisionStore,
    PostgresDelegationStore,
    PostgresGoalGraphStore,
    PostgresGoalStore,
    PostgresInvestigationStore,
    PostgresLearningStateWriter,
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    PostgresScenarioStore,
    PostgresScientificLearningLoop,
    ReconciliationSemanticModel,
    RunCapability,
    ScientificLearningModel,
    SemanticExecutionConfig,
    SemanticLoop,
    SemanticModel,
    TrustedAdmission,
)
from fyralis.workflows import (
    AssimilationBatchPolicy,
    AssimilationWorker,
    DocumentRouteCoordinator,
    FixedCountBatchPolicy,
    PostgresAssimilationBatches,
    PostgresAssimilationJobs,
    PostgresReconciliationStore,
    ReconciliationFaultInjector,
    ReconciliationImpactSelector,
    ReconciliationWorker,
    WorkflowFaultInjector,
)

ConnectionFactory = Callable[[], Connection[Any]]

if TYPE_CHECKING:
    from fyralis.app.company_work_installation import CompanyWorkInstallation
    from fyralis.app.human_inquiry_qualification import HumanInquiryDispatchGate
    from fyralis.app.human_inquiry_worker import HumanInquiryWorker
    from fyralis.app.shared_identity_batch import SharedBatchModel


@dataclass(frozen=True)
class RuntimeApplication:
    """One authoritative composition of the implemented PostgreSQL runtime."""

    config: SemanticExecutionConfig
    connect: ConnectionFactory
    database_scope: RuntimeDatabaseScope
    workflow_lease_duration: timedelta
    evidence: EvidenceLedger
    objects: ObjectRegistry
    memory: MemoryLedger
    retrieval: PostgresRetrieval
    journal: PostgresRunJournal
    investigations: PostgresInvestigationStore
    object_states: PostgresObjectLocalStateStore
    capabilities: PostgresCapabilityStore
    goals: PostgresGoalStore
    authority_bindings: PostgresAuthorityBindingStore
    authority_binding_service: AuthorityBindingService
    decisions: PostgresDecisionStore
    decision_service: DecisionService
    delegations: PostgresDelegationStore
    delegation_service: DelegationService
    scenarios: PostgresScenarioStore
    scenario_service: ScenarioService
    goal_graphs: GoalGraphService
    goal_declarations: GoalDeclarationService
    human_inquiries: CapabilityInquiryService
    capability_inquiries: CapabilityInquiryService
    capability_requests: CapabilityRequestService
    goal_clarifications: GoalClarificationService
    goal_gaps: GoalGapService
    goal_outcomes: GoalOutcomeService
    goal_next: GoalNextService
    goal_reasoning: GoalReasoningCoordinator | None
    goal_gap_worker: GoalGapWorker
    goal_reviews: GoalReviewService
    person_goals: PersonGoalService
    normal_write_capabilities: frozenset[RunCapability]
    learning: PostgresLearningStateWriter
    scientific_learning_loop: PostgresScientificLearningLoop | None
    learning_worker: BackgroundLearningWorker | None
    semantic_loop: SemanticLoop
    assimilation_jobs: PostgresAssimilationJobs
    assimilation_batches: PostgresAssimilationBatches
    assimilation: AssimilationWorker
    document_checkpoints: PostgresDocumentCheckpoints
    document_routes: DocumentRouteCoordinator
    reconciliation_store: PostgresReconciliationStore
    reconciliation: ReconciliationWorker
    answering: QuestionAnsweringService
    human_inquiry_worker: "HumanInquiryWorker | None" = None
    media: Any = None
    identities: IdentityService | None = None
    work: WorkService | None = None
    demonstrations: DemonstrationService | None = None
    capability_execution: CapabilityExecutionService | None = None
    capability_request_work: CapabilityRequestWorkService | None = None
    work_installation: "CompanyWorkInstallation | None" = None
    workflow_authoring: Any = None
    runtime_settings: RuntimeSettingsService | None = None


def compose_runtime(
    connect: ConnectionFactory,
    model: SemanticModel,
    *,
    clock: Clock | None = None,
    candidate_backend: CandidateSearchBackend | None = None,
    session_locks: PostgresSessionLocks | None = None,
    state_embedding_transport: EmbeddingTransport | None = None,
    question_embedding_transport: EmbeddingTransport | None = None,
    identity_model: IdentityModel | None = None,
    semantic_config: SemanticExecutionConfig | None = None,
    semantic_lease_duration: timedelta | None = None,
    workflow_lease_duration: timedelta | None = None,
    workflow_max_attempts: int = 2,
    assimilation_batch_size: int = 1,
    assimilation_batch_policy: AssimilationBatchPolicy | None = None,
    normal_write_capabilities: frozenset[RunCapability] | None = None,
    assimilation_fault_injector: WorkflowFaultInjector | None = None,
    reconciliation_fault_injector: ReconciliationFaultInjector | None = None,
    scientific_learning_model: ScientificLearningModel | None = None,
    identity_review_model: IdentityReviewModel | None = None,
    goal_review_model: GoalReviewModel | None = None,
    goal_review_authorizer: GoalReviewAuthorizer | None = None,
    person_goal_model: PersonGoalModel | None = None,
    person_goal_actor_object_id: ObjectId | None = None,
    person_goal_owner_object_ids: frozenset[ObjectId] = frozenset(),
    person_goal_authorizer: Callable[[PrincipalContext, ObjectId], bool] | None = None,
    goal_consolidation_authorizer: GoalReviewAuthorizer | None = None,
    belief_reconciliation_model: BeliefReconciliationModel | None = None,
    goal_declaration_authorizer: GoalDeclarationAuthorizer | None = None,
    goal_gap_authorizer: GoalGapAuthorizer | None = None,
    goal_gap_reader_authorizer: GoalGapAuthorizer | None = None,
    goal_graph_authorizer: GoalGraphAuthorizer | None = None,
    goal_graph_reader_authorizer: GoalGraphAuthorizer | None = None,
    authority_binding_authorizer: AuthorityBindingAuthorizer | None = None,
    decision_authorizer: DecisionAuthorizer | None = None,
    delegation_authorizer: DelegationAuthorizer | None = None,
    scenario_authorizer: ScenarioAuthorizer | None = None,
    goal_gap_config: SemanticExecutionConfig | None = None,
    goal_outcome_authorizer: GoalGapAuthorizer | None = None,
    goal_outcome_observation_authorizer: GoalDeclarationAuthorizer | None = None,
    goal_next_authorizer: GoalGapAuthorizer | None = None,
    goal_next_inquiry_authorizer: GoalGapAuthorizer | None = None,
    goal_clarification_authorizer: GoalDeclarationAuthorizer | None = None,
    capability_inquiry_authorizer: GoalDeclarationAuthorizer | None = None,
    media_objects: Any = None,
    media_reader_factory: Any = None,
    media_processing_authorized: bool = False,
    human_intake_model: "SharedBatchModel | None" = None,
    human_processing_authorized: bool = False,
    human_processing_owner_object_ids: frozenset[ObjectId] | None = None,
    human_processing_gate: "HumanInquiryDispatchGate | None" = None,
    capability_operation_authorizer: OperationAuthorizer | None = None,
    capability_operation_learning_principal: PrincipalContext | None = None,
    goal_gap_worker_authorizer: GoalGapWorkerAuthorizer | None = None,
    work: WorkService | None = None,
    demonstration_authorizer: GoalDeclarationAuthorizer | None = None,
    capability_execution: CapabilityExecutionService | None = None,
    work_factory: Callable[
        [EvidenceLedger, PostgresCapabilityStore],
        tuple[WorkService, CapabilityExecutionService | None],
    ]
    | None = None,
    company_work_installation: "CompanyWorkInstallation | None" = None,
    runtime_settings: RuntimeSettingsService | None = None,
    learning_semantic_config: SemanticExecutionConfig | None = None,
) -> RuntimeApplication:
    """Wire every implemented runtime component through its public contract.

    Provider and optional vector selection remain caller-owned. This function never chooses or
    contacts an external model and is the only non-test composition root for the current runtime.
    """

    if company_work_installation is not None:
        if work_factory is not None or work is not None or capability_execution is not None:
            raise ValueError("Install company work through one native composition path")
        work_factory = company_work_installation.work_factory
    if work_factory is not None and (work is not None or capability_execution is not None):
        raise ValueError("Choose one work installation path")
    if capability_execution is not None and (
        work is None
        or capability_execution.work is not work
        or capability_execution.tools is not work.runner.dispatcher
    ):
        raise ValueError(
            "Capability execution and product work must share one work service and dispatcher"
        )

    write_capabilities = (
        frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE})
        if normal_write_capabilities is None
        else normal_write_capabilities
    )
    if RunCapability.MEMORY_EDIT in write_capabilities:
        raise ValueError("Proposition writes are retired; current execution writes Object State")
    state_only = RunCapability.OBJECT_STATE in write_capabilities
    config = semantic_config or SemanticExecutionConfig()
    settings = None if runtime_settings is None else runtime_settings.active.settings
    if state_embedding_transport is not None:
        config = config.model_copy(
            update={
                "retrieval_version": (
                    f"{config.retrieval_version}:state-discovery-v4-identity-family:"
                    f"{state_embedding_transport.model_digest}"
                ),
            }
        )
    if state_only:
        inline_versions = (
            config.prompt_version == INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
            config.protocol_version == INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
        )
        if any(inline_versions) and not all(inline_versions):
            raise ValueError("native Search prompt and protocol must be selected together")
        if not all(inline_versions):
            config = config.model_copy(
                update={
                    "prompt_version": STATE_ONLY_PROMPT_VERSION,
                    "protocol_version": STATE_ONLY_PROTOCOL_VERSION,
                }
            )
    # Product Question is a read-only Search/Answer contract. A native source
    # author's inline State protocol cannot be inherited by that separate port.
    ask_config = (
        config.model_copy(
            update={
                "prompt_version": STATE_ONLY_PROMPT_VERSION,
                "protocol_version": STATE_ONLY_PROTOCOL_VERSION,
            }
        )
        if config.protocol_version == INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION
        else config
    )
    learning_config = learning_semantic_config or config
    if settings is not None:
        if company_work_installation is not None:
            company_work_installation.new_work_limits = (
                settings.work.max_model_calls,
                settings.work.max_tool_calls,
            )
        if assimilation_batch_policy is not None:
            raise ValueError(
                "Choose the configured batch size or an explicit batch policy, not both"
            )
        assimilation_batch_size = settings.assimilation.batch_size
        workflow_max_attempts = settings.assimilation.max_attempts
        config = settings.semantic_config("assimilation", config)
        ask_config = settings.semantic_config("ask", ask_config)
        learning_config = settings.semantic_config("learning", learning_config)
        goal_gap_config = settings.semantic_config("goals", goal_gap_config or config)
    max_calls = 1 + config.max_protocol_corrections + config.max_semantic_repairs
    if config.protocol_version != INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION:
        max_calls += config.max_search_rounds
    providers: tuple[object, ...] = (model, belief_reconciliation_model)
    call_timeout = max(
        (
            candidate.call_timeout_seconds
            for candidate in providers
            if isinstance(candidate, DeadlineModel)
        ),
        default=0,
    )
    shared_learning_timeout = (
        float(getattr(scientific_learning_model, "learning_goal_timeout_seconds", 0))
        if isinstance(scientific_learning_model, DeadlineModel)
        else 0
    )
    minimum_semantic = timedelta(
        seconds=max(call_timeout * max_calls, shared_learning_timeout) + 60
    )
    if semantic_lease_duration is None:
        semantic_lease_duration = max(timedelta(minutes=15), minimum_semantic)
    minimum_workflow = semantic_lease_duration + timedelta(minutes=1)
    if workflow_lease_duration is None:
        workflow_lease_duration = minimum_workflow
    if semantic_lease_duration < minimum_semantic or workflow_lease_duration < minimum_workflow:
        raise ValueError(
            "leases must cover all provider calls plus semantic/workflow processing margins"
        )
    session_locks = session_locks or PostgresSessionLocks(connect)
    database_scope = RuntimeDatabaseScope(connect, clock)
    connect = database_scope.connect
    evidence = EvidenceLedger(connect, clock=clock)
    objects = ObjectRegistry(connect, evidence, clock=clock)
    memory = MemoryLedger(connect, clock=clock)
    retrieval = PostgresRetrieval(
        database_scope.snapshot_connect,
        candidate_backend=candidate_backend,
        clock=clock,
        in_write_transaction=lambda: database_scope.manages_snapshot,
    )
    journal = PostgresRunJournal(
        connect,
        clock=clock,
        lease_duration=semantic_lease_duration,
    )
    investigations = PostgresInvestigationStore(connect, clock=clock)
    object_states = PostgresObjectLocalStateStore(
        connect,
        clock=clock,
        embedding_transport=state_embedding_transport,
        read_connect=database_scope.snapshot_connect,
        in_write_transaction=lambda: database_scope.manages_snapshot,
    )
    learning = PostgresLearningStateWriter(connect, object_states, clock=clock)
    selected_model = (
        model
        if belief_reconciliation_model is None
        else ReconciliationSemanticModel(belief_reconciliation_model, model)
    )
    goals = PostgresGoalStore(
        connect,
        clock=clock,
        read_connect=database_scope.snapshot_connect,
        manages_snapshot=lambda: database_scope.manages_snapshot,
    )
    graph = PostgresGoalGraphStore(connect)
    authority_bindings = PostgresAuthorityBindingStore(connect)
    decisions = PostgresDecisionStore(connect)
    delegations = PostgresDelegationStore(connect)
    scenarios = PostgresScenarioStore(connect)
    product_requests = PostgresProductRequests(connect, session_locks=session_locks)
    semantic_loop = SemanticLoop(
        selected_model,
        retrieval,
        retrieval,
        TrustedAdmission(evidence, objects),
        memory,
        journal,
        investigations,
        object_states,
        retrieval,
        search_replay_resolver=retrieval,
        goal_store=goals,
        publication_transaction=database_scope.publication,
        publication_token=lambda: database_scope.publication_token,
        question_cancelled=product_requests.cancelled,
    )
    if assimilation_batch_policy is not None and assimilation_batch_size != 1:
        raise ValueError("set assimilation_batch_size or assimilation_batch_policy, not both")
    batch_policy = assimilation_batch_policy or FixedCountBatchPolicy(assimilation_batch_size)
    assimilation_jobs = PostgresAssimilationJobs(connect, clock=clock)
    assimilation_batches = PostgresAssimilationBatches(connect, clock=clock)
    assimilation = AssimilationWorker(
        evidence,
        retrieval,
        semantic_loop,
        assimilation_jobs,
        batches=assimilation_batches,
        batch_policy=batch_policy,
        capabilities=write_capabilities,
        config=config,
        clock=clock,
        lease_duration=workflow_lease_duration,
        max_attempts=workflow_max_attempts,
        fault_injector=assimilation_fault_injector,
        ownership_scope=database_scope.owned,
    )
    document_checkpoints = PostgresDocumentCheckpoints(connect, clock=clock)
    document_routes = DocumentRouteCoordinator(
        evidence,
        clock=clock,
        lease_duration=workflow_lease_duration,
    )
    reconciliation_store = PostgresReconciliationStore(
        connect,
        evidence,
        memory,
        objects,
        clock=clock,
    )
    reconciliation = ReconciliationWorker(
        evidence,
        objects,
        evidence,
        objects,
        ReconciliationImpactSelector(memory),
        retrieval,
        semantic_loop,
        reconciliation_store,
        capabilities=write_capabilities,
        config=config,
        clock=clock,
        lease_duration=workflow_lease_duration,
        max_attempts=workflow_max_attempts,
        fault_injector=reconciliation_fault_injector,
        revision_scope=database_scope.reconciliation_revision,
    )
    answering = QuestionAnsweringService(
        retrieval,
        semantic_loop,
        reconciliation_store,
        evidence,
        evidence,
        goal_store=goals,
        object_reader=objects,
        state_reader=object_states,
        product_requests=product_requests,
        learning_input_authorizer=lambda principal, reference: (
            scientific_learning_reader.authorize_observed_input(principal, reference)
            if reference.purpose == "observed_context"
            else scientific_learning_reader.authorize_completed_input(principal, reference)
        ),
        product_config=ask_config,
        ask_turn_interpreter=getattr(model, "interpret_ask_turn", None),
        staff_subscription_proposer=getattr(model, "propose_staff_subscription", None),
        management_brief_interpreter=getattr(model, "draft_management_brief", None),
        question_index=(
            None
            if question_embedding_transport is None
            else QuestionIndex(connect, question_embedding_transport)
        ),
    )
    scientific_learning_reader = PostgresScientificLearningLoop(
        connect,
        cast(ScientificLearningModel, scientific_learning_model),
        object_states,
        learning,
        investigations,
        clock=clock,
        retrieval=retrieval,
        config=learning_config,
        borrow_frontier_connection=database_scope.borrow_publication,
        goal_reader=GoalLearningReader(
            connect,
            retrieval,
            goals,
            answering,
            clock=clock,
            gap_authorizer=goal_gap_reader_authorizer or goal_gap_authorizer,
            next_authorizer=goal_next_authorizer,
            outcome_authorizer=goal_outcome_authorizer,
        ),
    )
    scientific_learning_loop = (
        scientific_learning_reader if scientific_learning_model is not None else None
    )
    if work_factory is not None:
        work, capability_execution = work_factory(evidence, scientific_learning_reader.capabilities)
        if capability_execution is not None and (
            capability_execution.work is not work
            or capability_execution.tools is not work.runner.dispatcher
            or capability_execution.capabilities is not scientific_learning_reader.capabilities
        ):
            raise ValueError("Work installation must share native capability and tool services")
    answering.capability_reader = scientific_learning_reader.capabilities
    goal_reviews = GoalReviewService(
        connect,
        session_locks=session_locks,
        model=goal_review_model,
        authorizer=goal_review_authorizer,
        consolidation_authorizer=goal_consolidation_authorizer,
        clock=clock,
    )
    person_goals = PersonGoalService(
        connect,
        session_locks=session_locks,
        owner_object_ids=person_goal_owner_object_ids,
        reader_authorizer=goal_gap_reader_authorizer,
        model=person_goal_model,
        authorizer=person_goal_authorizer,
        person_object_id=person_goal_actor_object_id,
        clock=clock,
    )
    goal_question_config = goal_gap_config or config.model_copy(
        update={
            "prompt_version": SemanticExecutionConfig().prompt_version,
            "protocol_version": SemanticExecutionConfig().protocol_version,
        }
    )
    # Goal-specific model/prompt settings do not create a second tenant inquiry policy.
    goal_question_config = goal_question_config.model_copy(
        update={
            "max_open_investigations_per_tenant": config.max_open_investigations_per_tenant,
            "investigation_inactivity_window": config.investigation_inactivity_window,
        }
    )
    unified_goals = callable(
        getattr(scientific_learning_model, "run_goal_reasoning_with_tools", None)
    )
    paged_next_model: ScientificLearningModel | SemanticModel | None = (
        scientific_learning_model if unified_goals else None
    )
    if (
        not unified_goals
        and company_work_installation is not None
        and company_work_installation.goal_completion_scope is not None
        and callable(getattr(model, "run_goal_reasoning_with_tools", None))
    ):
        # The pursuit already owns the assessment-to-Next transition.
        paged_next_model = model
    goal_gaps = GoalGapService(
        connect,
        reasoner=(
            lambda principal, refresh_id: cast(GoalReasoningCoordinator, goal_reasoning).refresh(
                principal, refresh_id
            )
        )
        if unified_goals
        else None,
        answering=answering,
        retrieval=retrieval,
        goals=goals,
        store=PostgresGoalGapStore(connect, clock=clock),
        connection_reader=goal_reviews.connections,
        config=goal_question_config,
        authorizer=goal_gap_authorizer,
        reader_authorizer=goal_gap_reader_authorizer,
        clock=clock,
    )
    declarations = GoalDeclarationService(
        connect, authorizer=goal_declaration_authorizer, clock=clock
    )
    decision_service = DecisionService(
        retrieval=retrieval,
        goals=goals,
        authorities=authority_bindings,
        decisions=decisions,
        delegations=delegations,
        authorizer=decision_authorizer,
        clock=clock,
    )
    goal_next = GoalNextService(
        connect,
        execution_options=capability_execution.options
        if capability_execution is not None
        else None,
        reasoner=(
            lambda principal, goal_id, command: cast(
                GoalReasoningCoordinator, goal_reasoning
            ).resolve(principal, goal_id, command)
        )
        if paged_next_model is not None
        else None,
        answering=answering,
        retrieval=retrieval,
        goals=goals,
        gaps=goal_gaps,
        gap_store=PostgresGoalGapStore(connect, clock=clock),
        config=goal_question_config,
        authorizer=goal_next_authorizer,
        inquiry_authorizer=goal_next_inquiry_authorizer,
        declarations=declarations,
        decisions=decision_service,
        clock=clock,
    )
    goal_reasoning = (
        GoalReasoningCoordinator(paged_next_model, answering, semantic_loop, goal_gaps, goal_next)
        if paged_next_model is not None
        else None
    )
    goal_outcomes = GoalOutcomeService(
        connect,
        answering=answering,
        retrieval=retrieval,
        gaps=goal_gaps,
        config=goal_question_config,
        authorizer=goal_outcome_authorizer,
        observation_authorizer=goal_outcome_observation_authorizer,
        clock=clock,
    )
    capability_inquiries = CapabilityInquiryService(
        connect,
        loop=scientific_learning_reader,
        retrieval=retrieval,
        evidence=evidence,
        authorizer=capability_inquiry_authorizer or capability_operation_authorizer,
        clock=clock,
    )
    if capability_inquiry_authorizer is not None:
        scientific_learning_reader.work_assignment_authorizer = capability_inquiries.may_assign_work
    capability_requests = CapabilityRequestService(
        connect,
        inquiries=capability_inquiries,
        retrieval=retrieval,
        evidence=evidence,
        objects=objects,
        authorizer=capability_operation_authorizer,
        learning_principal=capability_operation_learning_principal,
        clock=clock,
    )
    if capability_execution is not None and capability_operation_learning_principal is not None:
        capability_execution.capability_reader = lambda p: capability_operation_learning_principal
        capability_execution.disclose_capability = (
            capability_inquiries.authorize_capability_disclosure
        )
    if capability_execution is not None and work is not None:
        existing_currentness = work.input_is_current
        work.input_is_current = lambda p, i: (
            existing_currentness(p, i)
            and (i.kind != "capability" or capability_execution.input_is_current(p, i))
        )
    request_work = (
        CapabilityRequestWorkService(capability_requests, work, capability_execution)
        if work
        else None
    )
    if request_work is not None:
        request_work.install()
    application = RuntimeApplication(
        work=work,
        capability_execution=capability_execution,
        capability_request_work=request_work,
        demonstrations=DemonstrationService(
            connect,
            retrieval=retrieval,
            evidence=evidence,
            authorize=demonstration_authorizer,
            clock=clock,
        )
        if demonstration_authorizer is not None
        else None,
        human_inquiries=capability_inquiries,
        capability_inquiries=capability_inquiries,
        capability_requests=capability_requests,
        capabilities=scientific_learning_reader.capabilities,
        connect=connect,
        database_scope=database_scope,
        goal_reasoning=goal_reasoning if unified_goals else None,
        goal_outcomes=goal_outcomes,
        goal_next=goal_next,
        goal_gaps=goal_gaps,
        goal_graphs=GoalGraphService(
            retrieval=retrieval,
            goals=goals,
            graph=graph,
            authorizer=goal_graph_authorizer,
            reader_authorizer=goal_graph_reader_authorizer,
        ),
        authority_bindings=authority_bindings,
        authority_binding_service=AuthorityBindingService(
            retrieval=retrieval,
            goals=goals,
            store=authority_bindings,
            authorizer=authority_binding_authorizer,
        ),
        decisions=decisions,
        decision_service=decision_service,
        delegations=delegations,
        delegation_service=DelegationService(
            retrieval=retrieval,
            goals=goals,
            authorities=authority_bindings,
            delegations=delegations,
            authorizer=delegation_authorizer,
            clock=clock,
        ),
        scenarios=scenarios,
        scenario_service=ScenarioService(
            retrieval=retrieval,
            goals=goals,
            gaps=goal_gaps,
            scenarios=scenarios,
            authorizer=scenario_authorizer,
            clock=clock,
        ),
        goal_clarifications=GoalClarificationService(
            connect,
            answering=answering,
            store=PostgresGoalGapStore(connect, clock=clock),
            gaps=goal_gaps,
            authorizer=goal_clarification_authorizer,
            clock=clock,
        ),
        goal_gap_worker=GoalGapWorker(
            connect,
            goal_gaps,
            capability_reader=scientific_learning_reader.capabilities,
            authorizer=goal_gap_worker_authorizer,
            review=goal_reviews.run_once if goal_reviews.configured else None,
            person_review=person_goals.run_once if person_goals.configured else None,
            next_service=goal_next,
            outcome_service=goal_outcomes,
            clock=clock,
        ),
        goal_reviews=goal_reviews,
        person_goals=person_goals,
        goals=goals,
        goal_declarations=declarations,
        normal_write_capabilities=write_capabilities,
        config=config,
        runtime_settings=runtime_settings,
        workflow_lease_duration=workflow_lease_duration,
        evidence=evidence,
        objects=objects,
        memory=memory,
        retrieval=retrieval,
        journal=journal,
        investigations=investigations,
        object_states=object_states,
        learning=learning,
        scientific_learning_loop=scientific_learning_loop,
        learning_worker=(
            None
            if scientific_learning_loop is None
            else BackgroundLearningWorker(
                connect,
                scientific_learning_loop,
                retrieval,
                session_locks=session_locks,
                clock=clock,
                on_pass_completed=capability_inquiries.capture_pass,
                goal_review=goal_reviews.run_once if goal_reviews.configured else None,
                **cast(
                    dict[str, Any],
                    {
                        "batches_per_learning": settings.automation.learning_every_batches,
                        "min_transitions": settings.learning.min_transitions,
                        "max_transitions": settings.learning.max_transitions,
                        "execution_profile": {
                            "config": learning_config.model_dump(mode="json"),
                            "provider": settings.provider.model_dump(mode="json"),
                            "frontier": settings.learning.model_dump(mode="json"),
                        },
                    }
                    if settings is not None
                    else {},
                ),
                identity_review=None
                if identity_review_model is None
                else IdentityReviewTask(
                    IdentityReviewReader(connect, evidence, objects),
                    identity_review_model,
                    evidence,
                    objects,
                ),
            )
        ),
        semantic_loop=semantic_loop,
        assimilation_jobs=assimilation_jobs,
        assimilation_batches=assimilation_batches,
        assimilation=assimilation,
        document_checkpoints=document_checkpoints,
        document_routes=document_routes,
        reconciliation_store=reconciliation_store,
        reconciliation=reconciliation,
        answering=answering,
        identities=None
        if identity_model is None
        else IdentityService(connect, evidence, objects, identity_model),
    )
    import os
    from pathlib import Path

    from fyralis.app.media_contributions import MediaContributionService
    from fyralis.connectors import LocalRawObjectStore

    media = MediaContributionService(
        application,
        media_objects
        if media_objects is not None
        else LocalRawObjectStore(
            Path(os.environ.get("FYRALIS_MEDIA_ROOT", "~/.local/share/fyralis/media"))
        ),
    )
    application = replace(application, media=media)
    media.runtime = application
    capability_inquiries.media = media

    if (
        human_intake_model is not None
        or human_processing_authorized
        or human_processing_gate is not None
    ):
        if (
            not human_processing_authorized
            or human_intake_model is None
            or human_processing_gate is None
        ):
            raise PermissionError(
                "Human processing requires its model, explicit authority and source proof"
            )
        if scientific_learning_loop is None or identity_model is None:
            raise PermissionError(
                "Human processing requires configured native Learning and identity models"
            )
        from fyralis.app.human_inquiry_worker import HumanInquiryWorker
        from fyralis.app.media_worker import MediaContributionWorker
        from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner

        media_worker = None
        if media_processing_authorized:
            if media_reader_factory is None:
                raise PermissionError(
                    "Install media reading through the shared finite processing allowance"
                )
            media_worker = MediaContributionWorker(
                media,
                session_locks=session_locks,
                native_proof=human_processing_gate.proof,
                installed_proof=human_processing_gate.installed,
                owner_object_ids=human_processing_owner_object_ids,
                authorized=True,
                **(
                    {"reader_factory": media_reader_factory}
                    if media_reader_factory is not None
                    else {}
                ),
            )
        runner = SharedIdentityBatchRunner(application, human_intake_model, config)
        application = replace(
            application,
            human_inquiry_worker=HumanInquiryWorker(
                capability_inquiries,
                runner,
                session_locks=session_locks,
                authorized=True,
                dispatch_gate=human_processing_gate,
                owner_object_ids=human_processing_owner_object_ids,
                media_worker=media_worker,
            ),
        )
        runner.app = application
        media.runtime = application
    if media_processing_authorized and application.human_inquiry_worker is None:
        raise PermissionError(
            "Media interpretation requires the existing authorized company processing owner"
        )
    return (
        company_work_installation.bind(application)
        if company_work_installation is not None
        else application
    )
