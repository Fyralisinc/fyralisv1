from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from psycopg import Connection

from fyralis.answering import PostgresGoalGapStore, QuestionAnsweringService
from fyralis.app.authority_bindings import AuthorityBindingAuthorizer, AuthorityBindingService
from fyralis.app.database_scope import RuntimeDatabaseScope
from fyralis.app.decisions import DecisionAuthorizer, DecisionService
from fyralis.app.delegations import DelegationAuthorizer, DelegationService
from fyralis.app.goal_clarifications import GoalClarificationService
from fyralis.app.goal_declarations import GoalDeclarationAuthorizer, GoalDeclarationService
from fyralis.app.goal_gap_worker import GoalGapWorker, GoalGapWorkerAuthorizer
from fyralis.app.goal_gaps import GoalGapAuthorizer, GoalGapService
from fyralis.app.goal_graph import GoalGraphAuthorizer, GoalGraphService
from fyralis.app.goal_next import GoalNextService
from fyralis.app.goal_outcomes import GoalOutcomeService
from fyralis.app.learning_worker import BackgroundLearningWorker
from fyralis.app.scenarios import ScenarioAuthorizer, ScenarioService
from fyralis.connectors import PostgresDocumentCheckpoints
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import Clock
from fyralis.memory import MemoryLedger
from fyralis.objects import IdentityModel, IdentityService, ObjectRegistry
from fyralis.retrieval import CandidateSearchBackend, EmbeddingTransport, PostgresRetrieval
from fyralis.semantic_loop import (
    INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    STATE_ONLY_PROMPT_VERSION,
    STATE_ONLY_PROTOCOL_VERSION,
    BeliefReconciliationModel,
    DeadlineModel,
    PostgresAuthorityBindingStore,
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
    goal_clarifications: GoalClarificationService
    goal_gaps: GoalGapService
    goal_outcomes: GoalOutcomeService
    goal_next: GoalNextService
    goal_gap_worker: GoalGapWorker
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
    identities: IdentityService | None = None


def compose_runtime(
    connect: ConnectionFactory,
    model: SemanticModel,
    *,
    clock: Clock | None = None,
    candidate_backend: CandidateSearchBackend | None = None,
    state_embedding_transport: EmbeddingTransport | None = None,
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
    goal_gap_worker_authorizer: GoalGapWorkerAuthorizer | None = None,
) -> RuntimeApplication:
    """Wire every implemented runtime component through its public contract.

    Provider and optional vector selection remain caller-owned. This function never chooses or
    contacts an external model and is the only non-test composition root for the current runtime.
    """

    write_capabilities = (
        frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE})
        if normal_write_capabilities is None
        else normal_write_capabilities
    )
    if RunCapability.MEMORY_EDIT in write_capabilities:
        raise ValueError("Proposition writes are retired; current execution writes Object State")
    state_only = RunCapability.OBJECT_STATE in write_capabilities
    config = semantic_config or SemanticExecutionConfig()
    if state_embedding_transport is not None:
        config = config.model_copy(
            update={
                "retrieval_version": (
                    f"{config.retrieval_version}:state-discovery-v4:state-ranking-embedding-v2:"
                    f"{state_embedding_transport.model_digest}"
                ),
            }
        )
    else:
        config = config.model_copy(
            update={"retrieval_version": f"{config.retrieval_version}:state-ranking-structural-v2"}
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
    minimum_semantic = timedelta(seconds=call_timeout * max_calls + 60)
    if semantic_lease_duration is None:
        semantic_lease_duration = max(timedelta(minutes=15), minimum_semantic)
    minimum_workflow = semantic_lease_duration + timedelta(minutes=1)
    if workflow_lease_duration is None:
        workflow_lease_duration = minimum_workflow
    if semantic_lease_duration < minimum_semantic or workflow_lease_duration < minimum_workflow:
        raise ValueError(
            "leases must cover all provider calls plus semantic/workflow processing margins"
        )
    database_scope = RuntimeDatabaseScope(connect, clock)
    connect = database_scope.connect
    evidence = EvidenceLedger(connect, clock=clock)
    objects = ObjectRegistry(connect, evidence, clock=clock)
    memory = MemoryLedger(connect, clock=clock)
    retrieval = PostgresRetrieval(
        connect,
        candidate_backend=candidate_backend,
        clock=clock,
        in_write_transaction=lambda: database_scope.in_publication,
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
        in_write_transaction=lambda: database_scope.in_publication,
    )
    learning = PostgresLearningStateWriter(connect, object_states, clock=clock)
    selected_model = (
        model
        if belief_reconciliation_model is None
        else ReconciliationSemanticModel(belief_reconciliation_model, model)
    )
    referenced_state_evidence_hydrator = (
        None
        if belief_reconciliation_model is None and state_embedding_transport is None
        else retrieval
    )
    goals = PostgresGoalStore(connect, clock=clock)
    graph = PostgresGoalGraphStore(connect)
    authority_bindings = PostgresAuthorityBindingStore(connect)
    decisions = PostgresDecisionStore(connect)
    delegations = PostgresDelegationStore(connect)
    scenarios = PostgresScenarioStore(connect)
    semantic_loop = SemanticLoop(
        selected_model,
        retrieval,
        retrieval,
        TrustedAdmission(evidence, objects),
        memory,
        journal,
        investigations,
        object_states,
        referenced_state_evidence_hydrator,
        search_replay_resolver=retrieval,
        goal_store=goals,
        publication_transaction=database_scope.publication,
        publication_token=lambda: database_scope.publication_token,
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
    )
    answering = QuestionAnsweringService(
        retrieval,
        semantic_loop,
        reconciliation_store,
        evidence,
        evidence,
        goal_store=goals,
        object_reader=objects,
    )
    scientific_learning_loop = (
        None
        if scientific_learning_model is None
        else PostgresScientificLearningLoop(
            connect,
            scientific_learning_model,
            object_states,
            learning,
            investigations,
            clock=clock,
        )
    )
    goal_gaps = GoalGapService(
        connect,
        answering=answering,
        retrieval=retrieval,
        goals=goals,
        store=PostgresGoalGapStore(connect, clock=clock),
        config=goal_gap_config
        or config.model_copy(
            update={
                "prompt_version": SemanticExecutionConfig().prompt_version,
                "protocol_version": SemanticExecutionConfig().protocol_version,
            }
        ),
        authorizer=goal_gap_authorizer,
        reader_authorizer=goal_gap_reader_authorizer,
        clock=clock,
    )
    declarations = GoalDeclarationService(
        connect, authorizer=goal_declaration_authorizer, clock=clock
    )
    return RuntimeApplication(
        connect=connect,
        database_scope=database_scope,
        goal_outcomes=GoalOutcomeService(
            connect,
            answering=answering,
            retrieval=retrieval,
            gaps=goal_gaps,
            config=goal_gap_config or config,
            authorizer=goal_outcome_authorizer,
            observation_authorizer=goal_outcome_observation_authorizer,
            clock=clock,
        ),
        goal_next=GoalNextService(
            connect,
            answering=answering,
            retrieval=retrieval,
            goals=goals,
            gaps=goal_gaps,
            gap_store=PostgresGoalGapStore(connect, clock=clock),
            config=goal_gap_config or config,
            authorizer=goal_next_authorizer,
            inquiry_authorizer=goal_next_inquiry_authorizer,
            declarations=declarations,
            clock=clock,
        ),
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
        decision_service=DecisionService(
            retrieval=retrieval,
            goals=goals,
            authorities=authority_bindings,
            decisions=decisions,
            delegations=delegations,
            authorizer=decision_authorizer,
            clock=clock,
        ),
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
            authorizer=goal_clarification_authorizer,
            clock=clock,
        ),
        goal_gap_worker=GoalGapWorker(
            connect,
            goal_gaps,
            authorizer=goal_gap_worker_authorizer,
            clock=clock,
        ),
        goals=goals,
        goal_declarations=declarations,
        normal_write_capabilities=write_capabilities,
        config=config,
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
            else BackgroundLearningWorker(connect, scientific_learning_loop, retrieval, clock=clock)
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
