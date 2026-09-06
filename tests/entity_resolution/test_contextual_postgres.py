from collections.abc import Callable
from datetime import datetime

import pytest
from psycopg import Connection

from fyralis.entity_resolution import (
    DEFAULT_CONTEXTUAL_CALIBRATION,
    DEFAULT_CONTEXTUAL_POLICY,
    QUALIFIED_CONTEXTUAL_ACTIVATION,
    QUALIFIED_CONTEXTUAL_CALIBRATION,
    QUALIFIED_CONTEXTUAL_POLICY,
    BindMentionObservationRequest,
    CandidateGenerationService,
    CandidateSet,
    CommitContextualLinkRequest,
    ContextualActivationSet,
    ContextualCommitRejected,
    ContextualShadowService,
    EntityResolutionStore,
    ExactBindingService,
    ExtractEvidenceRequest,
    GenerateCandidatesRequest,
    MentionExtractionService,
    QualifiedContextualLinkService,
    ScoreCandidateSetRequest,
    ShadowResolutionDisposition,
    ShadowScoreCommandConflict,
)
from fyralis.evidence import Evidence, EvidenceLedger, RevisionCapability
from fyralis.foundation import FrozenClock, ObjectId, PrincipalContext, PrincipalId, TenantId
from fyralis.objects import (
    BindEvidenceRequest,
    BindingConflict,
    BindingDisposition,
    BindingResolutionBasis,
    Mention,
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
)
from tests.evidence.conftest import candidate, source_descriptor


class _InjectedFailure(RuntimeError):
    pass


class _FailAtShadowInsert:
    def hit(self, point: str) -> None:
        if point == "after_contextual_shadow_insert":
            raise _InjectedFailure(point)


def _principal(tenant: TenantId, *compartments: str) -> PrincipalContext:
    return PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("shadow-test"),
        compartments=frozenset(compartments),
        policy_version=1,
    )


@pytest.fixture
def ledger(
    connection_factory: Callable[[], Connection[tuple[object, ...]]], instant: datetime
) -> EvidenceLedger:
    return EvidenceLedger(connection_factory, clock=FrozenClock(instant))


@pytest.fixture
def registry(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    ledger: EvidenceLedger,
    instant: datetime,
) -> ObjectRegistry:
    return ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))


@pytest.fixture
def store(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    ledger: EvidenceLedger,
    instant: datetime,
) -> EntityResolutionStore:
    return EntityResolutionStore(
        connection_factory,
        ledger,
        ledger,
        clock=FrozenClock(instant),
    )


def _candidate_set(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    store: EntityResolutionStore,
    tenant: TenantId,
    principal: PrincipalContext,
    *,
    item: str,
    compartments: frozenset[str] = frozenset(),
    content: str = "M. Chen approved.",
    bind_exact_before_generation: bool = False,
) -> CandidateSet:
    ledger.register_source(
        source_descriptor(
            tenant,
            "docs-acme",
            RevisionCapability.IMMUTABLE_EVENT,
        ).model_copy(update={"source_type": "document"})
    )
    evidence: Evidence = ledger.append(
        candidate(
            tenant,
            "docs-acme",
            item,
            "1",
            content=content,
            compartments=compartments,
        ),
        f"append-{item}",
    ).evidence
    extraction = MentionExtractionService(ledger, store).extract(
        ExtractEvidenceRequest(
            tenant_id=tenant,
            evidence_id=evidence.evidence_id,
            source_profile_id="generic-document",
            source_profile_version=1,
            principal=principal,
        ),
        f"extract-{item}",
    )
    if bind_exact_before_generation:
        ExactBindingService(store, registry).bind(
            BindMentionObservationRequest(
                tenant_id=tenant,
                observation_id=str(extraction.observations[0].observation_id),
                resolver_version="exact-before-context-v1",
                resolver_configuration_digest="b" * 64,
                principal=principal,
            ),
            f"exact-before-context-{item}",
        )
    return CandidateGenerationService(store, registry, store).generate(
        GenerateCandidatesRequest(
            tenant_id=tenant,
            observation_id=str(extraction.observations[0].observation_id),
            principal=principal,
        ),
        f"candidates-{item}",
    )


def _append_bound_context(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    tenant: TenantId,
    principal: PrincipalContext,
    object_id: ObjectId,
    *,
    item: str,
    compartments: frozenset[str] = frozenset(),
) -> Evidence:
    evidence = ledger.append(
        candidate(
            tenant,
            "docs-acme",
            item,
            "1",
            content="Maya Chen approved the Atlas budget.",
            compartments=compartments,
        ),
        f"append-{item}",
    ).evidence
    result = registry.bind(
        BindEvidenceRequest(
            tenant_id=tenant,
            evidence_id=evidence.evidence_id,
            mention=Mention(text="Maya Chen", start=0, end=9),
            resolver_version="context-seed-exact-v1",
            principal=principal,
        ),
        f"bind-{item}",
    )
    assert result.binding.object_ids == (object_id,)
    return evidence


def _qualified_activation() -> ContextualActivationSet:
    return QUALIFIED_CONTEXTUAL_ACTIVATION
@pytest.mark.postgres
def test_shadow_service_persists_comparison_without_canonical_authority(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    store: EntityResolutionStore,
    tenant: TenantId,
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    principal = _principal(tenant)
    maya = registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PERSON,
            canonical_name="Maya Chen",
        ),
        "register-shadow-maya",
    )
    candidate_set = _candidate_set(
        ledger,
        registry,
        store,
        tenant,
        principal,
        item="shadow-maya",
    )
    service = ContextualShadowService(
        store,
        calibration=DEFAULT_CONTEXTUAL_CALIBRATION,
        policy=DEFAULT_CONTEXTUAL_POLICY,
    )
    request = ScoreCandidateSetRequest(
        tenant_id=tenant,
        candidate_set_id=candidate_set.candidate_set_id,
        principal=principal,
    )

    receipt = service.score(request, "score-shadow-maya")
    replay = service.score(request, "score-shadow-maya")

    assert receipt == replay
    assert receipt.candidate_set_digest == candidate_set.candidate_set_digest
    assert receipt.exact_decision.disposition == ShadowResolutionDisposition.UNRESOLVED
    assert receipt.candidate_decision.disposition == ShadowResolutionDisposition.REVIEW
    assert receipt.contextual_decision.disposition == (
        ShadowResolutionDisposition.CONTEXTUAL_LINK_RECOMMENDED
    )
    assert receipt.contextual_decision.selected_object_id == maya.object.object_id
    assert receipt.pair_scores[0].match_probability_ppm == 900_000
    assert store.get_contextual_shadow(tenant, receipt.shadow_receipt_id, principal) == receipt

    with connection_factory() as connection:
        counts = connection.execute(
            """
            SELECT
                (SELECT count(*) FROM entity_resolution.contextual_shadow_receipts),
                (SELECT count(*) FROM entity_resolution.review_cases),
                (SELECT count(*) FROM objects.evidence_binding_decisions),
                (SELECT count(*) FROM objects.current_evidence_bindings)
            """
        ).fetchone()
    assert counts == (1, 0, 0, 0)


@pytest.mark.postgres
def test_shadow_replay_rejects_policy_change_and_reads_reapply_access(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    store: EntityResolutionStore,
    tenant: TenantId,
) -> None:
    writer = _principal(tenant, "security")
    hidden = _principal(tenant)
    registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PERSON,
            canonical_name="Maya Chen",
        ),
        "register-hidden-shadow-maya",
    )
    candidate_set = _candidate_set(
        ledger,
        registry,
        store,
        tenant,
        writer,
        item="hidden-shadow",
        compartments=frozenset({"security"}),
    )
    request = ScoreCandidateSetRequest(
        tenant_id=tenant,
        candidate_set_id=candidate_set.candidate_set_id,
        principal=writer,
    )
    service = ContextualShadowService(
        store,
        calibration=DEFAULT_CONTEXTUAL_CALIBRATION,
        policy=DEFAULT_CONTEXTUAL_POLICY,
    )
    receipt = service.score(request, "score-hidden-shadow")

    changed_service = ContextualShadowService(
        store,
        calibration=DEFAULT_CONTEXTUAL_CALIBRATION,
        policy=DEFAULT_CONTEXTUAL_POLICY.model_copy(update={"policy_version": "2"}),
    )
    with pytest.raises(ShadowScoreCommandConflict, match="changed"):
        changed_service.score(request, "score-hidden-shadow")
    assert store.get_contextual_shadow(tenant, receipt.shadow_receipt_id, hidden) is None


@pytest.mark.postgres
def test_shadow_store_fault_rolls_back_without_touching_objects(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    store: EntityResolutionStore,
    tenant: TenantId,
    instant: datetime,
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    principal = _principal(tenant)
    registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PERSON,
            canonical_name="Maya Chen",
        ),
        "register-failed-shadow-maya",
    )
    candidate_set = _candidate_set(
        ledger,
        registry,
        store,
        tenant,
        principal,
        item="failed-shadow",
    )
    failing_store = EntityResolutionStore(
        connection_factory,
        ledger,
        ledger,
        clock=FrozenClock(instant),
        fault_injector=_FailAtShadowInsert(),
    )
    service = ContextualShadowService(
        failing_store,
        calibration=DEFAULT_CONTEXTUAL_CALIBRATION,
        policy=DEFAULT_CONTEXTUAL_POLICY,
    )

    with pytest.raises(_InjectedFailure, match="after_contextual_shadow_insert"):
        service.score(
            ScoreCandidateSetRequest(
                tenant_id=tenant,
                candidate_set_id=candidate_set.candidate_set_id,
                principal=principal,
            ),
            "score-failed-shadow",
        )

    with connection_factory() as connection:
        counts = connection.execute(
            """
            SELECT
                (SELECT count(*) FROM entity_resolution.contextual_shadow_receipts),
                (SELECT count(*) FROM objects.objects),
                (SELECT count(*) FROM objects.evidence_binding_decisions)
            """
        ).fetchone()
    assert counts == (0, 1, 0)


@pytest.mark.postgres
def test_v2_shadow_uses_visible_binding_context_and_commits_qualified_provenance(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    store: EntityResolutionStore,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    maya = registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PERSON,
            canonical_name="Maya Chen",
        ),
        "register-qualified-maya",
    )
    ledger.register_source(
        source_descriptor(
            tenant,
            "docs-acme",
            RevisionCapability.IMMUTABLE_EVENT,
        ).model_copy(update={"source_type": "document"})
    )
    first = _append_bound_context(
        ledger,
        registry,
        tenant,
        principal,
        maya.object.object_id,
        item="qualified-context-a",
    )
    second = _append_bound_context(
        ledger,
        registry,
        tenant,
        principal,
        maya.object.object_id,
        item="qualified-context-b",
    )
    candidate_set = _candidate_set(
        ledger,
        registry,
        store,
        tenant,
        principal,
        item="qualified-current",
        content="M. Chen approved the Atlas budget.",
        bind_exact_before_generation=True,
    )
    shadow = ContextualShadowService(
        store,
        calibration=QUALIFIED_CONTEXTUAL_CALIBRATION,
        policy=QUALIFIED_CONTEXTUAL_POLICY,
        context_reader=registry,
        evidence_reader=ledger,
        scorer_version="2",
    ).score(
        ScoreCandidateSetRequest(
            tenant_id=tenant,
            candidate_set_id=candidate_set.candidate_set_id,
            principal=principal,
        ),
        "score-qualified-maya",
    )

    assert shadow.contextual_decision.disposition == (
        ShadowResolutionDisposition.CONTEXTUAL_LINK_RECOMMENDED
    )
    assert shadow.pair_scores[0].supporting_evidence_ids == tuple(
        sorted((first.evidence_id, second.evidence_id), key=str)
    )
    service = QualifiedContextualLinkService(
        store,
        store,
        store,
        ledger,
        registry,
        _qualified_activation(),
    )
    observation = store.get_observation(
        tenant,
        str(candidate_set.observation_id),
        principal,
    )
    assert observation is not None
    predecessor = registry.current_binding_for_mention(
        tenant,
        candidate_set.evidence_id,
        observation.mention,
        principal,
    )
    assert predecessor is not None
    request = CommitContextualLinkRequest(
        tenant_id=tenant,
        shadow_receipt_id=shadow.shadow_receipt_id,
        expected_current_binding_id=predecessor.binding_id,
        principal=principal,
    )
    with pytest.raises(ContextualCommitRejected, match="not activated"):
        QualifiedContextualLinkService(
            store,
            store,
            store,
            ledger,
            registry,
            ContextualActivationSet(
                activation_id="exact-only-rollback",
                activation_version="1",
            ),
        ).commit(request, "commit-disabled-qualified-maya")
    with pytest.raises(ContextualCommitRejected, match="not exactly activated"):
        changed = _qualified_activation().model_copy(
            update={
                "rules": (
                    _qualified_activation().rules[0].model_copy(
                        update={"policy_digest": "0" * 64}
                    ),
                )
            }
        )
        QualifiedContextualLinkService(
            store,
            store,
            store,
            ledger,
            registry,
            changed,
        ).commit(request, "commit-mismatched-qualified-maya")
    result = service.commit(request, "commit-qualified-maya")
    replay = service.commit(request, "commit-qualified-maya")

    assert result == replay
    assert result.disposition == BindingDisposition.CORRECTED
    assert result.binding.object_ids == (maya.object.object_id,)
    assert result.binding.supersedes_binding_id == predecessor.binding_id
    assert result.binding.resolution_basis == BindingResolutionBasis.QUALIFIED_CONTEXTUAL
    assert result.binding.contextual_shadow_receipt_id == str(shadow.shadow_receipt_id)
    assert result.binding.contextual_scorer_configuration_digest == (
        shadow.scorer_configuration_digest
    )
    assert result.binding.contextual_calibration_digest == shadow.calibration_digest
    assert result.binding.contextual_policy_digest == shadow.policy_digest
    assert result.binding.contextual_qualification_digest == (
        QUALIFIED_CONTEXTUAL_ACTIVATION.rules[0].qualification_digest
    )


@pytest.mark.postgres
def test_v2_context_reapplies_support_access_and_disabled_activation_keeps_exact_only(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    store: EntityResolutionStore,
    tenant: TenantId,
) -> None:
    writer = _principal(tenant, "security")
    reader = _principal(tenant)
    maya = registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PERSON,
            canonical_name="Maya Chen",
        ),
        "register-access-context-maya",
    )
    ledger.register_source(
        source_descriptor(
            tenant,
            "docs-acme",
            RevisionCapability.IMMUTABLE_EVENT,
        ).model_copy(update={"source_type": "document"})
    )
    _append_bound_context(
        ledger,
        registry,
        tenant,
        writer,
        maya.object.object_id,
        item="visible-context",
    )
    _append_bound_context(
        ledger,
        registry,
        tenant,
        writer,
        maya.object.object_id,
        item="hidden-context",
        compartments=frozenset({"security"}),
    )
    candidate_set = _candidate_set(
        ledger,
        registry,
        store,
        tenant,
        reader,
        item="access-current",
        content="M. Chen approved the Atlas budget.",
    )
    shadow = ContextualShadowService(
        store,
        calibration=QUALIFIED_CONTEXTUAL_CALIBRATION,
        policy=QUALIFIED_CONTEXTUAL_POLICY,
        context_reader=registry,
        evidence_reader=ledger,
        scorer_version="2",
    ).score(
        ScoreCandidateSetRequest(
            tenant_id=tenant,
            candidate_set_id=candidate_set.candidate_set_id,
            principal=reader,
        ),
        "score-access-context",
    )

    assert len(shadow.pair_scores[0].supporting_evidence_ids) == 1
    assert shadow.contextual_decision.disposition == ShadowResolutionDisposition.REVIEW
    writer_shadow = ContextualShadowService(
        store,
        calibration=QUALIFIED_CONTEXTUAL_CALIBRATION,
        policy=QUALIFIED_CONTEXTUAL_POLICY,
        context_reader=registry,
        evidence_reader=ledger,
        scorer_version="2",
    ).score(
        ScoreCandidateSetRequest(
            tenant_id=tenant,
            candidate_set_id=candidate_set.candidate_set_id,
            principal=writer,
        ),
        "score-writer-access-context",
    )
    assert writer_shadow.contextual_decision.disposition == (
        ShadowResolutionDisposition.CONTEXTUAL_LINK_RECOMMENDED
    )
    with pytest.raises(ContextualCommitRejected, match="no longer visible"):
        QualifiedContextualLinkService(
            store,
            store,
            store,
            ledger,
            registry,
            _qualified_activation(),
        ).commit(
            CommitContextualLinkRequest(
                tenant_id=tenant,
                shadow_receipt_id=writer_shadow.shadow_receipt_id,
                principal=reader,
            ),
            "reader-cannot-commit-writer-context",
        )
    disabled = ContextualActivationSet(
        activation_id="exact-only-rollback",
        activation_version="1",
    )
    with pytest.raises(ContextualCommitRejected, match="not an eligible"):
        QualifiedContextualLinkService(
            store,
            store,
            store,
            ledger,
            registry,
            disabled,
        ).commit(
            CommitContextualLinkRequest(
                tenant_id=tenant,
                shadow_receipt_id=shadow.shadow_receipt_id,
                principal=reader,
            ),
            "disabled-contextual-commit",
        )

    exact = ExactBindingService(store, registry).bind(
        BindMentionObservationRequest(
            tenant_id=tenant,
            observation_id=str(candidate_set.observation_id),
            resolver_version="exact-rollback-v1",
            resolver_configuration_digest="e" * 64,
            principal=reader,
        ),
        "exact-after-contextual-rollback",
    )
    assert exact.binding.resolution_basis == BindingResolutionBasis.NO_EXACT_MATCH


@pytest.mark.postgres
def test_qualified_commit_rejects_a_changed_registry_cutoff(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    store: EntityResolutionStore,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    maya = registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PERSON,
            canonical_name="Maya Chen",
        ),
        "register-stale-context-maya",
    )
    ledger.register_source(
        source_descriptor(
            tenant,
            "docs-acme",
            RevisionCapability.IMMUTABLE_EVENT,
        ).model_copy(update={"source_type": "document"})
    )
    for suffix in ("a", "b"):
        _append_bound_context(
            ledger,
            registry,
            tenant,
            principal,
            maya.object.object_id,
            item=f"stale-context-{suffix}",
        )
    candidate_set = _candidate_set(
        ledger,
        registry,
        store,
        tenant,
        principal,
        item="stale-current",
        content="M. Chen approved the Atlas budget.",
    )
    shadow = ContextualShadowService(
        store,
        calibration=QUALIFIED_CONTEXTUAL_CALIBRATION,
        policy=QUALIFIED_CONTEXTUAL_POLICY,
        context_reader=registry,
        evidence_reader=ledger,
        scorer_version="2",
    ).score(
        ScoreCandidateSetRequest(
            tenant_id=tenant,
            candidate_set_id=candidate_set.candidate_set_id,
            principal=principal,
        ),
        "score-stale-context",
    )
    unrelated = ledger.append(
        candidate(
            tenant,
            "docs-acme",
            "unrelated-binding-after-score",
            "1",
            content="Maya Chen observed the release.",
        ),
        "append-unrelated-binding-after-score",
    ).evidence
    registry.bind(
        BindEvidenceRequest(
            tenant_id=tenant,
            evidence_id=unrelated.evidence_id,
            mention=Mention(text="Maya Chen", start=0, end=9),
            resolver_version="exact-after-context-score",
            principal=principal,
        ),
        "bind-unrelated-after-context-score",
    )

    service = QualifiedContextualLinkService(
        store,
        store,
        store,
        ledger,
        registry,
        _qualified_activation(),
    )
    with pytest.raises(BindingConflict, match="binding state changed"):
        service.commit(
            CommitContextualLinkRequest(
                tenant_id=tenant,
                shadow_receipt_id=shadow.shadow_receipt_id,
                principal=principal,
            ),
            "commit-stale-binding-context",
        )
    registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PROJECT,
            canonical_name="Unrelated Project",
        ),
        "register-after-context-score",
    )

    with pytest.raises(BindingConflict, match="Registry changed"):
        service.commit(
            CommitContextualLinkRequest(
                tenant_id=tenant,
                shadow_receipt_id=shadow.shadow_receipt_id,
                principal=principal,
            ),
            "commit-stale-context",
        )
