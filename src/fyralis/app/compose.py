from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any

from psycopg import Connection

from fyralis.answering import QuestionAnsweringService
from fyralis.connectors import PostgresDocumentCheckpoints, SyntheticConnector
from fyralis.entity_resolution import (
    DEFAULT_SOURCE_IDENTITY_PROFILES,
    QUALIFIED_CONTEXTUAL_ACTIVATION,
    QUALIFIED_CONTEXTUAL_CALIBRATION,
    QUALIFIED_CONTEXTUAL_POLICY,
    QUALIFIED_ZERO_SEED_PROVISIONAL_FORMATION_POLICY,
    AmbiguityDispatchPolicy,
    AmbiguityEffectRouter,
    AmbiguityResolutionService,
    CandidateGenerationService,
    ContextualShadowService,
    EntityEmbeddingTransport,
    EntityResolutionAdjudicator,
    EntityResolutionRuntimeConfig,
    EntityResolutionRuntimeFaultInjector,
    EntityResolutionRuntimeService,
    EntityResolutionStore,
    ExactBindingService,
    GenericMentionExtractor,
    HashingEntityEmbeddingTransport,
    IdentityLifecycleService,
    MentionExtractionService,
    PostgresAmbiguityStore,
    PostgresEntityResolutionRuntimeStore,
    PostgresIdentityLifecycleStore,
    PostgresPromotionAssessmentStore,
    PostgresProvisionalIdentityStore,
    ProvisionalIdentityService,
    ProvisionalPromotionService,
    QualifiedContextualLinkService,
    ResilientGenericMentionExtractor,
    SourceIdentityProfileCatalog,
)
from fyralis.entity_resolution.promotion_calibration import load_promotion_calibration
from fyralis.entity_resolution.promotion_lineage import DEFAULT_SOURCE_EVIDENCE_PROFILES
from fyralis.entity_resolution.promotion_runtime import CsepPromotionAssessor
from fyralis.evaluation import CanonicalReaderFake, ReferenceMemory
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import Clock
from fyralis.memory import MemoryLedger
from fyralis.objects import ObjectRegistry
from fyralis.providers import ScriptedProvider
from fyralis.retrieval import CandidateSearchBackend, PostgresRetrieval
from fyralis.semantic_loop import (
    STATE_ONLY_PROMPT_VERSION,
    STATE_ONLY_PROTOCOL_VERSION,
    BeliefReconciliationModel,
    LearningModel,
    NoChangeCall,
    PostgresInvestigationStore,
    PostgresLearningLoop,
    PostgresLearningStateWriter,
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    PostgresScientificLearningLoop,
    ReconciliationSemanticModel,
    RunCapability,
    ScientificLearningModel,
    SemanticExecutionConfig,
    SemanticLoop,
    SemanticModel,
    SemanticTurnResponse,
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
class Phase0Application:
    connector: SyntheticConnector
    provider: ScriptedProvider
    canonical_reader: CanonicalReaderFake
    reference_memory: ReferenceMemory


@dataclass(frozen=True)
class EntityResolutionApplication:
    store: EntityResolutionStore
    runtime_store: PostgresEntityResolutionRuntimeStore
    runtime: EntityResolutionRuntimeService
    ambiguity_store: PostgresAmbiguityStore
    ambiguity_dispatcher: AmbiguityResolutionService | None
    ambiguity_effects: AmbiguityEffectRouter
    lifecycle: IdentityLifecycleService
    provisionals: ProvisionalIdentityService
    promotions: ProvisionalPromotionService
    promotion_assessments: PostgresPromotionAssessmentStore


@dataclass(frozen=True)
class RuntimeApplication:
    """One authoritative composition of the implemented PostgreSQL runtime."""

    evidence: EvidenceLedger
    objects: ObjectRegistry
    memory: MemoryLedger
    retrieval: PostgresRetrieval
    journal: PostgresRunJournal
    investigations: PostgresInvestigationStore
    object_states: PostgresObjectLocalStateStore
    learning: PostgresLearningStateWriter
    learning_loop: PostgresLearningLoop | None
    scientific_learning_loop: PostgresScientificLearningLoop | None
    semantic_loop: SemanticLoop
    entity_resolution: EntityResolutionApplication | None
    assimilation_jobs: PostgresAssimilationJobs
    assimilation_batches: PostgresAssimilationBatches
    assimilation: AssimilationWorker
    document_checkpoints: PostgresDocumentCheckpoints
    document_routes: DocumentRouteCoordinator
    reconciliation_store: PostgresReconciliationStore
    reconciliation: ReconciliationWorker
    answering: QuestionAnsweringService


def compose_phase0() -> Phase0Application:
    """Compose contract-complete fakes only; no runtime component is implied."""

    return Phase0Application(
        connector=SyntheticConnector(pages=()),
        provider=ScriptedProvider(
            responses=(
                SemanticTurnResponse(
                    calls=(NoChangeCall(reason="Phase 0 no-op composition"),),
                ),
            )
        ),
        canonical_reader=CanonicalReaderFake(),
        reference_memory=ReferenceMemory(),
    )


def compose_runtime(
    connect: ConnectionFactory,
    model: SemanticModel,
    *,
    clock: Clock | None = None,
    candidate_backend: CandidateSearchBackend | None = None,
    semantic_config: SemanticExecutionConfig | None = None,
    semantic_lease_duration: timedelta = timedelta(minutes=15),
    workflow_lease_duration: timedelta = timedelta(minutes=5),
    workflow_max_attempts: int = 2,
    assimilation_batch_size: int = 1,
    assimilation_batch_policy: AssimilationBatchPolicy | None = None,
    normal_write_capabilities: frozenset[RunCapability] | None = None,
    assimilation_fault_injector: WorkflowFaultInjector | None = None,
    reconciliation_fault_injector: ReconciliationFaultInjector | None = None,
    learning_model: LearningModel | None = None,
    scientific_learning_model: ScientificLearningModel | None = None,
    belief_reconciliation_model: BeliefReconciliationModel | None = None,
    entity_resolution_config: EntityResolutionRuntimeConfig | None = None,
    entity_resolution_embedding_transport: EntityEmbeddingTransport | None = None,
    entity_resolution_generic_extractor: GenericMentionExtractor | None = None,
    entity_resolution_adjudicator: EntityResolutionAdjudicator | None = None,
    entity_resolution_ambiguity_policy: AmbiguityDispatchPolicy | None = None,
    entity_resolution_fault_injector: EntityResolutionRuntimeFaultInjector | None = None,
) -> RuntimeApplication:
    """Wire every implemented runtime component through its public contract.

    Provider and optional vector selection remain caller-owned. This function never chooses or
    contacts an external model and is the only non-test composition root for the current runtime.
    """

    write_capabilities = normal_write_capabilities or frozenset(
        {RunCapability.SEARCH, RunCapability.OBJECT_STATE}
    )
    state_only = (
        RunCapability.OBJECT_STATE in write_capabilities
        and RunCapability.MEMORY_EDIT not in write_capabilities
    )
    config = semantic_config or SemanticExecutionConfig()
    if state_only:
        config = config.model_copy(
            update={
                "prompt_version": STATE_ONLY_PROMPT_VERSION,
                "protocol_version": STATE_ONLY_PROTOCOL_VERSION,
            }
        )
    evidence = EvidenceLedger(connect, clock=clock)
    objects = ObjectRegistry(
        connect,
        evidence,
        clock=clock,
        require_binding_explanations=entity_resolution_config is not None,
    )
    entity_resolution: EntityResolutionApplication | None = None
    entity_resolution_preprocessor: EntityResolutionRuntimeService | None = None
    if entity_resolution_config is not None:
        profiles = SourceIdentityProfileCatalog(
            DEFAULT_SOURCE_IDENTITY_PROFILES.profiles,
            allow_generic_source_types=True,
        )
        er_store = EntityResolutionStore(
            connect,
            evidence,
            evidence,
            profiles=profiles,
            clock=clock,
        )
        lifecycle_store = PostgresIdentityLifecycleStore(connect, evidence, clock=clock)
        extractor = MentionExtractionService(
            evidence,
            er_store,
            profiles=profiles,
            generic_extractor=(
                entity_resolution_generic_extractor or ResilientGenericMentionExtractor(None)
            ),
        )
        exact_binder = ExactBindingService(er_store, objects)
        candidates = CandidateGenerationService(
            er_store,
            objects,
            er_store,
            generator_version=entity_resolution_config.candidate_generator_version,
            constraint_reader=lifecycle_store,
            dependency_writer=lifecycle_store,
            evidence_reader=evidence,
            context_reader=objects,
            embedding_transport=(
                entity_resolution_embedding_transport or HashingEntityEmbeddingTransport()
            ),
        )
        shadows = ContextualShadowService(
            er_store,
            calibration=QUALIFIED_CONTEXTUAL_CALIBRATION,
            policy=QUALIFIED_CONTEXTUAL_POLICY,
            context_reader=objects,
            evidence_reader=evidence,
            scorer_version="2",
        )
        contextual = QualifiedContextualLinkService(
            er_store,
            er_store,
            er_store,
            evidence,
            objects,
            QUALIFIED_CONTEXTUAL_ACTIVATION,
        )
        ambiguity_store = PostgresAmbiguityStore(connect, evidence, clock=clock)
        ambiguity_dispatcher = (
            None
            if entity_resolution_adjudicator is None
            else AmbiguityResolutionService(
                ambiguity_store,
                entity_resolution_adjudicator,
                entity_resolution_ambiguity_policy
                or AmbiguityDispatchPolicy(
                    policy_id="bounded-isolated-ambiguity",
                    policy_version="1",
                    minimum_pending_count=8,
                    maximum_oldest_age_seconds=300,
                    maximum_batch_size=32,
                ),
                clock=clock,
            )
        )
        provisional_store = PostgresProvisionalIdentityStore(
            connect,
            evidence,
            clock=clock,
        )
        provisionals = ProvisionalIdentityService(
            er_store,
            er_store,
            er_store,
            evidence,
            provisional_store,
            policy=QUALIFIED_ZERO_SEED_PROVISIONAL_FORMATION_POLICY,
        )
        promotion_assessments = PostgresPromotionAssessmentStore(connect, clock=clock)
        promotion_assessor = (
            None
            if entity_resolution_config.promotion_assessment_mode.value == "legacy_v3"
            else CsepPromotionAssessor(
                provisional_store,
                er_store,
                evidence,
                objects,
                promotion_assessments,
                profiles,
                DEFAULT_SOURCE_EVIDENCE_PROFILES,
                load_promotion_calibration(
                    Path(__file__).resolve().parents[3]
                    / "artifacts/entity_resolution/promotion-calibration-v1.json"
                ),
                mode=entity_resolution_config.promotion_assessment_mode,
            )
        )
        promotions = ProvisionalPromotionService(
            provisional_store,
            er_store,
            None,
            objects,
            evidence_reader=evidence,
            profiles=profiles,
            assessment_store=(
                None
                if entity_resolution_config.promotion_assessment_mode.value == "legacy_v3"
                else promotion_assessments
            ),
            assessment_mode=entity_resolution_config.promotion_assessment_mode,
        )
        ambiguity_effects = AmbiguityEffectRouter(
            ambiguity_store,
            er_store,
            objects,
            provisionals,
            promotions,
        )
        runtime_store = PostgresEntityResolutionRuntimeStore(
            connect,
            evidence,
            clock=clock,
        )
        entity_resolution_preprocessor = EntityResolutionRuntimeService(
            evidence,
            evidence,
            profiles,
            extractor,
            exact_binder,
            objects,
            candidates,
            shadows,
            contextual,
            ambiguity_store,
            ambiguity_dispatcher,
            ambiguity_effects,
            provisionals,
            promotions,
            runtime_store,
            entity_resolution_config,
            promotion_assessor=promotion_assessor,
            fault_injector=entity_resolution_fault_injector,
        )
        lifecycle = IdentityLifecycleService(
            lifecycle_store,
            er_store,
            objects,
            candidate_generator=candidates,
            exact_binder=exact_binder,
        )
        entity_resolution = EntityResolutionApplication(
            store=er_store,
            runtime_store=runtime_store,
            runtime=entity_resolution_preprocessor,
            ambiguity_store=ambiguity_store,
            ambiguity_dispatcher=ambiguity_dispatcher,
            ambiguity_effects=ambiguity_effects,
            lifecycle=lifecycle,
            provisionals=provisionals,
            promotions=promotions,
            promotion_assessments=promotion_assessments,
        )
    memory = MemoryLedger(connect, clock=clock)
    retrieval = PostgresRetrieval(connect, candidate_backend=candidate_backend, clock=clock)
    journal = PostgresRunJournal(
        connect,
        clock=clock,
        lease_duration=semantic_lease_duration,
    )
    investigations = PostgresInvestigationStore(connect, clock=clock)
    object_states = PostgresObjectLocalStateStore(connect, clock=clock)
    learning = PostgresLearningStateWriter(connect, object_states, clock=clock)
    learning_loop = (
        None
        if learning_model is None
        else PostgresLearningLoop(connect, learning_model, learning, clock=clock)
    )
    scientific_learning_loop = (
        None
        if scientific_learning_model is None
        else PostgresScientificLearningLoop(
            connect,
            scientific_learning_model,
            retrieval,
            object_states,
            learning,
            investigations,
            clock=clock,
        )
    )
    selected_model = (
        model
        if belief_reconciliation_model is None
        else ReconciliationSemanticModel(belief_reconciliation_model, model)
    )
    referenced_state_evidence_hydrator = None if belief_reconciliation_model is None else retrieval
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
        evidence_preprocessor=entity_resolution_preprocessor,
        fault_injector=assimilation_fault_injector,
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
        evidence_preprocessor=entity_resolution_preprocessor,
        fault_injector=reconciliation_fault_injector,
    )
    answering = QuestionAnsweringService(
        retrieval,
        semantic_loop,
        reconciliation_store,
        evidence,
        evidence,
    )
    return RuntimeApplication(
        evidence=evidence,
        objects=objects,
        memory=memory,
        retrieval=retrieval,
        journal=journal,
        investigations=investigations,
        object_states=object_states,
        learning=learning,
        learning_loop=learning_loop,
        scientific_learning_loop=scientific_learning_loop,
        semantic_loop=semantic_loop,
        entity_resolution=entity_resolution,
        assimilation_jobs=assimilation_jobs,
        assimilation_batches=assimilation_batches,
        assimilation=assimilation,
        document_checkpoints=document_checkpoints,
        document_routes=document_routes,
        reconciliation_store=reconciliation_store,
        reconciliation=reconciliation,
        answering=answering,
    )
