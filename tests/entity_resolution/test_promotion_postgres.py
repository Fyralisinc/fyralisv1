from collections.abc import Callable
from datetime import datetime

import pytest
from psycopg import Connection

from fyralis.entity_resolution import (
    QUALIFIED_CONTEXTUAL_CALIBRATION,
    QUALIFIED_CONTEXTUAL_POLICY,
    QUALIFIED_ZERO_SEED_PROVISIONAL_FORMATION_POLICY,
    BindMentionObservationRequest,
    CandidateGenerationService,
    ConsolidateProvisionalIdentitiesRequest,
    ContextualShadowService,
    DecideReviewCaseRequest,
    EntityResolutionStore,
    EvaluateProvisionalPromotionRequest,
    EvidenceNotAccessible,
    ExactBindingService,
    ExtractEvidenceRequest,
    FormProvisionalIdentityRequest,
    GenerateCandidatesRequest,
    MentionExtractionService,
    ObserveProvisionalIdentityRequest,
    OpenReviewCaseRequest,
    PostgresProvisionalIdentityStore,
    PromoteProvisionalIdentityRequest,
    PromotionAuthorizationBasis,
    PromotionFaultInjector,
    ProvisionalIdentityService,
    ProvisionalIdentityStatus,
    ProvisionalPromotionRejected,
    ProvisionalPromotionService,
    ReviewDisposition,
    ReviewService,
    ScoreCandidateSetRequest,
)
from fyralis.evidence import EvidenceLedger, RevisionCapability
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId, TenantId
from fyralis.objects import (
    BindingDisposition,
    ObjectKind,
    ObjectMutationDisposition,
    ObjectRegistry,
    RegisterObjectRequest,
)
from tests.evidence.conftest import candidate, source_descriptor


class _InjectedFailure(RuntimeError):
    pass


class _FailAt(PromotionFaultInjector):
    def __init__(self, point: str) -> None:
        self._point = point

    def hit(self, point: str) -> None:
        if point == self._point:
            raise _InjectedFailure(point)


def _principal(tenant: TenantId) -> PrincipalContext:
    return PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("promotion-test"),
        compartments=frozenset(),
        policy_version=1,
    )


@pytest.fixture
def ledger(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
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
def er_store(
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


@pytest.fixture
def provisional_store(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    ledger: EvidenceLedger,
    instant: datetime,
) -> PostgresProvisionalIdentityStore:
    return PostgresProvisionalIdentityStore(
        connection_factory,
        ledger,
        clock=FrozenClock(instant),
    )


def _pipeline(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    er_store: EntityResolutionStore,
    tenant: TenantId,
    principal: PrincipalContext,
    *,
    source_instance: str,
    source_type: str,
    source_profile_id: str,
    item: str,
    content: str,
    mention_text: str,
    compartments: frozenset[str] = frozenset(),
):
    ledger.register_source(
        source_descriptor(
            tenant,
            source_instance,
            RevisionCapability.IMMUTABLE_EVENT,
        ).model_copy(update={"source_type": source_type})
    )
    evidence = ledger.append(
        candidate(
            tenant,
            source_instance,
            item,
            "1",
            content=content,
            compartments=compartments,
        ),
        f"append-{source_instance}-{item}",
    ).evidence
    extraction = MentionExtractionService(ledger, er_store).extract(
        ExtractEvidenceRequest(
            tenant_id=tenant,
            evidence_id=evidence.evidence_id,
            source_profile_id=source_profile_id,
            source_profile_version=1,
            principal=principal,
        ),
        f"extract-{source_instance}-{item}",
    )
    observation = next(
        item for item in extraction.observations if item.mention.text == mention_text
    )
    candidate_set = CandidateGenerationService(er_store, registry, er_store).generate(
        GenerateCandidatesRequest(
            tenant_id=tenant,
            observation_id=str(observation.observation_id),
            principal=principal,
        ),
        f"candidates-{source_instance}-{item}",
    )
    shadow = ContextualShadowService(
        er_store,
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
        f"shadow-{source_instance}-{item}",
    )
    return observation, candidate_set, shadow


def _form(
    er_store: EntityResolutionStore,
    ledger: EvidenceLedger,
    provisional_store: PostgresProvisionalIdentityStore,
    tenant: TenantId,
    principal: PrincipalContext,
    shadow,
    command_id: str,
):
    return ProvisionalIdentityService(
        er_store,
        er_store,
        er_store,
        ledger,
        provisional_store,
        policy=QUALIFIED_ZERO_SEED_PROVISIONAL_FORMATION_POLICY,
    ).form(
        FormProvisionalIdentityRequest(
            tenant_id=tenant,
            shadow_receipt_id=shadow.shadow_receipt_id,
            principal=principal,
        ),
        command_id,
    ).provisional_identity


def _promotion_service(
    provisional_store: PostgresProvisionalIdentityStore,
    er_store: EntityResolutionStore,
    registry: ObjectRegistry,
    *,
    fault_injector: PromotionFaultInjector | None = None,
) -> ProvisionalPromotionService:
    return ProvisionalPromotionService(
        provisional_store,
        er_store,
        er_store,
        registry,
        fault_injector=fault_injector,
    )


def _review(
    er_store: EntityResolutionStore,
    registry: ObjectRegistry,
    tenant: TenantId,
    principal: PrincipalContext,
    candidate_set_id,
    disposition: ReviewDisposition,
    *,
    selected_object_id=None,
    selected_provisional_identity_id=None,
    suffix: str,
):
    reviewer = ReviewService(er_store, registry)
    case = reviewer.open_case(
        OpenReviewCaseRequest(
            tenant_id=tenant,
            candidate_set_id=candidate_set_id,
            principal=principal,
        ),
        f"review-case-{suffix}",
    )
    return reviewer.decide(
        DecideReviewCaseRequest(
            tenant_id=tenant,
            review_case_id=case.review_case_id,
            disposition=disposition,
            selected_object_id=selected_object_id,
            selected_provisional_identity_id=selected_provisional_identity_id,
            principal=principal,
        ),
        f"review-decision-{suffix}",
    ).decision


@pytest.mark.postgres
def test_reviewed_promotion_creates_one_object_and_corrects_exact_predecessor(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    er_store: EntityResolutionStore,
    provisional_store: PostgresProvisionalIdentityStore,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    observation, candidate_set, shadow = _pipeline(
        ledger,
        registry,
        er_store,
        tenant,
        principal,
        source_instance="promotion-docs",
        source_type="document",
        source_profile_id="generic-document",
        item="quinn",
        content="Quinn Vale approved the release.",
        mention_text="Quinn Vale",
    )
    provisional = _form(
        er_store,
        ledger,
        provisional_store,
        tenant,
        principal,
        shadow,
        "form-quinn",
    )
    unresolved = ExactBindingService(er_store, registry).bind(
        BindMentionObservationRequest(
            tenant_id=tenant,
            observation_id=str(observation.observation_id),
            resolver_version="exact-before-promotion-v1",
            resolver_configuration_digest="1" * 64,
            principal=principal,
        ),
        "bind-quinn-unresolved",
    )
    decision = _review(
        er_store,
        registry,
        tenant,
        principal,
        candidate_set.candidate_set_id,
        ReviewDisposition.APPROVE_PROVISIONAL_PROMOTION,
        suffix="quinn",
    )
    request = PromoteProvisionalIdentityRequest(
        tenant_id=tenant,
        provisional_identity_id=provisional.provisional_identity_id,
        expected_current_decision_id=provisional.current_decision_id,
        review_decision_id=decision.review_decision_id,
        principal=principal,
    )

    result = _promotion_service(provisional_store, er_store, registry).promote(
        request,
        "promote-quinn",
    )
    replay = _promotion_service(provisional_store, er_store, registry).promote(
        request,
        "promote-quinn",
    )

    assert result == replay
    assert result.provisional_identity.status == ProvisionalIdentityStatus.PROMOTED
    assert result.provisional_identity.canonical_object_id is not None
    assert len(result.effects) == 2
    registration = next(
        item.object_result for item in result.effects if item.effect_key == "object"
    )
    assert registration.disposition == ObjectMutationDisposition.CREATED
    binding = next(
        item.object_result
        for item in result.effects
        if item.effect_key.startswith("binding:")
    )
    assert binding.disposition == BindingDisposition.CORRECTED
    assert binding.binding.supersedes_binding_id == unresolved.binding.binding_id
    assert binding.binding.object_ids == (
        result.provisional_identity.canonical_object_id,
    )


@pytest.mark.postgres
def test_native_identifier_qualifies_zero_seed_automatic_promotion(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    er_store: EntityResolutionStore,
    provisional_store: PostgresProvisionalIdentityStore,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    _observation, _candidate_set, shadow = _pipeline(
        ledger,
        registry,
        er_store,
        tenant,
        principal,
        source_instance="promotion-slack",
        source_type="slack",
        source_profile_id="slack-user",
        item="message-1",
        content="Please ask <@U999> to approve.",
        mention_text="<@U999>",
    )
    provisional = _form(
        er_store,
        ledger,
        provisional_store,
        tenant,
        principal,
        shadow,
        "form-u999",
    )
    supporting, _support_candidates, _support_shadow = _pipeline(
        ledger,
        registry,
        er_store,
        tenant,
        principal,
        source_instance="promotion-slack",
        source_type="slack",
        source_profile_id="slack-user",
        item="message-2",
        content="A second request mentions <@U999>.",
        mention_text="<@U999>",
    )
    ProvisionalIdentityService(
        er_store,
        er_store,
        er_store,
        ledger,
        provisional_store,
        policy=QUALIFIED_ZERO_SEED_PROVISIONAL_FORMATION_POLICY,
    ).observe(
        ObserveProvisionalIdentityRequest(
            tenant_id=tenant,
            provisional_identity_id=provisional.provisional_identity_id,
            observation_id=supporting.observation_id,
            principal=principal,
        ),
        "observe-u999-support",
    )
    service = _promotion_service(provisional_store, er_store, registry)
    summary = service.evaluate(
        EvaluateProvisionalPromotionRequest(
            tenant_id=tenant,
            provisional_identity_id=provisional.provisional_identity_id,
            principal=principal,
        )
    )

    assert summary.independent_source_item_count == 2
    assert summary.qualified_for_automatic_promotion
    assert len(summary.verified_source_references) == 1
    result = service.promote(
        PromoteProvisionalIdentityRequest(
            tenant_id=tenant,
            provisional_identity_id=provisional.provisional_identity_id,
            expected_current_decision_id=provisional.current_decision_id,
            principal=principal,
        ),
        "promote-u999",
    )
    assert result.provisional_identity.status == ProvisionalIdentityStatus.PROMOTED
    assert result.provisional_identity.canonical_object_id is not None
    assert len(result.effects) == 3


@pytest.mark.postgres
def test_native_registration_race_consolidates_without_a_second_object(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    er_store: EntityResolutionStore,
    provisional_store: PostgresProvisionalIdentityStore,
    tenant: TenantId,
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    principal = _principal(tenant)
    _observation, _candidate_set, shadow = _pipeline(
        ledger,
        registry,
        er_store,
        tenant,
        principal,
        source_instance="promotion-race-slack",
        source_type="slack",
        source_profile_id="slack-user",
        item="message-1",
        content="Please ask <@U999> to approve.",
        mention_text="<@U999>",
    )
    provisional = _form(
        er_store,
        ledger,
        provisional_store,
        tenant,
        principal,
        shadow,
        "form-race-u999",
    )
    service = _promotion_service(provisional_store, er_store, registry)
    summary = service.evaluate(
        EvaluateProvisionalPromotionRequest(
            tenant_id=tenant,
            provisional_identity_id=provisional.provisional_identity_id,
            principal=principal,
        )
    )
    target = registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PERSON,
            canonical_name="Known Slack user U999",
            source_reference=summary.verified_source_references[0],
        ),
        "concurrent-register-u999",
    ).object

    result = service.promote(
        PromoteProvisionalIdentityRequest(
            tenant_id=tenant,
            provisional_identity_id=provisional.provisional_identity_id,
            expected_current_decision_id=provisional.current_decision_id,
            principal=principal,
        ),
        "promote-race-u999",
    )

    assert result.provisional_identity.status == ProvisionalIdentityStatus.CONSOLIDATED
    assert result.provisional_identity.canonical_object_id == target.object_id
    registration = next(
        item.object_result for item in result.effects if item.effect_key == "object"
    )
    assert (
        registration.disposition
        == ObjectMutationDisposition.MATCHED_EXISTING_SOURCE_REFERENCE
    )
    with connection_factory() as connection:
        count = connection.execute(
            "SELECT count(*) FROM objects.objects WHERE tenant_id = %s",
            (str(tenant),),
        ).fetchone()
    assert count == (1,)


@pytest.mark.postgres
def test_plain_independent_evidence_requires_three_items_and_two_sources(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    er_store: EntityResolutionStore,
    provisional_store: PostgresProvisionalIdentityStore,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    _observation, _candidate_set, shadow = _pipeline(
        ledger,
        registry,
        er_store,
        tenant,
        principal,
        source_instance="promotion-docs",
        source_type="document",
        source_profile_id="generic-document",
        item="plain-name",
        content="Quinn Vale approved the release.",
        mention_text="Quinn Vale",
    )
    provisional = _form(
        er_store,
        ledger,
        provisional_store,
        tenant,
        principal,
        shadow,
        "form-plain-name",
    )
    supporting, _support_candidates, _support_shadow = _pipeline(
        ledger,
        registry,
        er_store,
        tenant,
        principal,
        source_instance="promotion-docs-two",
        source_type="document",
        source_profile_id="generic-document",
        item="plain-name-support",
        content="Quinn Vale joined the release call.",
        mention_text="Quinn Vale",
    )
    ProvisionalIdentityService(
        er_store,
        er_store,
        er_store,
        ledger,
        provisional_store,
        policy=QUALIFIED_ZERO_SEED_PROVISIONAL_FORMATION_POLICY,
    ).observe(
        ObserveProvisionalIdentityRequest(
            tenant_id=tenant,
            provisional_identity_id=provisional.provisional_identity_id,
            observation_id=supporting.observation_id,
            principal=principal,
        ),
        "observe-plain-name-support",
    )
    service = _promotion_service(provisional_store, er_store, registry)
    summary = service.evaluate(
        EvaluateProvisionalPromotionRequest(
            tenant_id=tenant,
            provisional_identity_id=provisional.provisional_identity_id,
            principal=principal,
        )
    )

    assert summary.independent_source_item_count == 2
    assert not summary.qualified_for_automatic_promotion
    with pytest.raises(ProvisionalPromotionRejected):
        service.promote(
            PromoteProvisionalIdentityRequest(
                tenant_id=tenant,
                provisional_identity_id=provisional.provisional_identity_id,
                expected_current_decision_id=provisional.current_decision_id,
                principal=principal,
            ),
            "reject-plain-auto-promotion",
        )

    third, _third_candidates, _third_shadow = _pipeline(
        ledger,
        registry,
        er_store,
        tenant,
        principal,
        source_instance="promotion-docs",
        source_type="document",
        source_profile_id="generic-document",
        item="plain-name-third",
        content="Quinn Vale joined another release call.",
        mention_text="Quinn Vale",
    )
    ProvisionalIdentityService(
        er_store,
        er_store,
        er_store,
        ledger,
        provisional_store,
        policy=QUALIFIED_ZERO_SEED_PROVISIONAL_FORMATION_POLICY,
    ).observe(
        ObserveProvisionalIdentityRequest(
            tenant_id=tenant,
            provisional_identity_id=provisional.provisional_identity_id,
            observation_id=third.observation_id,
            principal=principal,
        ),
        "observe-plain-name-third",
    )
    qualified = service.evaluate(
        EvaluateProvisionalPromotionRequest(
            tenant_id=tenant,
            provisional_identity_id=provisional.provisional_identity_id,
            principal=principal,
        )
    )

    assert qualified.independent_source_item_count == 3
    assert qualified.source_instance_count == 2
    assert qualified.authorization_basis == (
        PromotionAuthorizationBasis.QUALIFIED_INDEPENDENT_EVIDENCE
    )
    promoted = service.promote(
        PromoteProvisionalIdentityRequest(
            tenant_id=tenant,
            provisional_identity_id=provisional.provisional_identity_id,
            expected_current_decision_id=provisional.current_decision_id,
            principal=principal,
        ),
        "promote-plain-independent-evidence",
    )
    assert promoted.provisional_identity.status == ProvisionalIdentityStatus.PROMOTED


@pytest.mark.postgres
def test_reviewed_canonical_consolidation_creates_no_second_object(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    er_store: EntityResolutionStore,
    provisional_store: PostgresProvisionalIdentityStore,
    tenant: TenantId,
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    principal = _principal(tenant)
    _observation, candidate_set, shadow = _pipeline(
        ledger,
        registry,
        er_store,
        tenant,
        principal,
        source_instance="promotion-docs",
        source_type="document",
        source_profile_id="generic-document",
        item="canonical-target",
        content="Quinn Vale approved the release.",
        mention_text="Quinn Vale",
    )
    provisional = _form(
        er_store,
        ledger,
        provisional_store,
        tenant,
        principal,
        shadow,
        "form-canonical-target",
    )
    target = registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PERSON,
            canonical_name="Quinn A. Vale",
        ),
        "register-existing-quinn",
    ).object
    decision = _review(
        er_store,
        registry,
        tenant,
        principal,
        candidate_set.candidate_set_id,
        ReviewDisposition.APPROVE_PROVISIONAL_CONSOLIDATION,
        selected_object_id=target.object_id,
        suffix="canonical-target",
    )
    result = _promotion_service(provisional_store, er_store, registry).promote(
        PromoteProvisionalIdentityRequest(
            tenant_id=tenant,
            provisional_identity_id=provisional.provisional_identity_id,
            expected_current_decision_id=provisional.current_decision_id,
            review_decision_id=decision.review_decision_id,
            target_object_id=target.object_id,
            principal=principal,
        ),
        "consolidate-canonical-target",
    )

    assert result.provisional_identity.status == ProvisionalIdentityStatus.CONSOLIDATED
    assert result.provisional_identity.canonical_object_id == target.object_id
    assert all(item.effect_key != "object" for item in result.effects)
    with connection_factory() as connection:
        count = connection.execute(
            "SELECT count(*) FROM objects.objects WHERE tenant_id = %s",
            (str(tenant),),
        ).fetchone()
    assert count == (1,)


@pytest.mark.postgres
def test_reviewed_provisional_consolidation_is_deterministic_and_carries_family_forward(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    er_store: EntityResolutionStore,
    provisional_store: PostgresProvisionalIdentityStore,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    formed = []
    candidate_sets = {}
    for suffix in ("one", "two"):
        _observation, candidate_set, shadow = _pipeline(
            ledger,
            registry,
            er_store,
            tenant,
            principal,
            source_instance="promotion-docs",
            source_type="document",
            source_profile_id="generic-document",
            item=f"same-name-{suffix}",
            content="Quinn Vale approved the release.",
            mention_text="Quinn Vale",
        )
        provisional = _form(
            er_store,
            ledger,
            provisional_store,
            tenant,
            principal,
            shadow,
            f"form-same-name-{suffix}",
        )
        formed.append(provisional)
        candidate_sets[provisional.provisional_identity_id] = candidate_set
    target, source = sorted(formed, key=lambda item: str(item.provisional_identity_id))
    decision = _review(
        er_store,
        registry,
        tenant,
        principal,
        candidate_sets[source.provisional_identity_id].candidate_set_id,
        ReviewDisposition.APPROVE_PROVISIONAL_CONSOLIDATION,
        selected_provisional_identity_id=target.provisional_identity_id,
        suffix="provisional-pair",
    )
    service = _promotion_service(provisional_store, er_store, registry)
    result = service.consolidate(
        ConsolidateProvisionalIdentitiesRequest(
            tenant_id=tenant,
            provisional_identity_ids=(
                target.provisional_identity_id,
                source.provisional_identity_id,
            ),
            expected_current_decision_ids=(
                target.current_decision_id,
                source.current_decision_id,
            ),
            review_decision_id=decision.review_decision_id,
            principal=principal,
        ),
        "consolidate-provisional-pair",
    )

    assert result.provisional_identity.status == ProvisionalIdentityStatus.CONSOLIDATED
    assert result.provisional_identity.target_provisional_identity_id == (
        target.provisional_identity_id
    )
    family = provisional_store.provisional_resolution_members(
        tenant,
        target.provisional_identity_id,
        principal,
    )
    assert {item.provisional_identity_id for item in family} == {
        target.provisional_identity_id,
        source.provisional_identity_id,
    }
    promotion_decision = _review(
        er_store,
        registry,
        tenant,
        principal,
        candidate_sets[target.provisional_identity_id].candidate_set_id,
        ReviewDisposition.APPROVE_PROVISIONAL_PROMOTION,
        suffix="consolidated-family-promotion",
    )
    promoted = service.promote(
        PromoteProvisionalIdentityRequest(
            tenant_id=tenant,
            provisional_identity_id=target.provisional_identity_id,
            expected_current_decision_id=target.current_decision_id,
            review_decision_id=promotion_decision.review_decision_id,
            principal=principal,
        ),
        "promote-consolidated-family",
    )
    assert promoted.provisional_identity.status == ProvisionalIdentityStatus.PROMOTED
    assert len(
        [item for item in promoted.effects if item.effect_key.startswith("binding:")]
    ) == 2


@pytest.mark.postgres
@pytest.mark.parametrize(
    "fault_point",
    (
        "after_provisional_object_command",
        "after_provisional_binding_command",
    ),
)
def test_promotion_replays_across_object_and_binding_crash_gaps(
    fault_point: str,
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    er_store: EntityResolutionStore,
    provisional_store: PostgresProvisionalIdentityStore,
    tenant: TenantId,
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    principal = _principal(tenant)
    _observation, candidate_set, shadow = _pipeline(
        ledger,
        registry,
        er_store,
        tenant,
        principal,
        source_instance="promotion-docs",
        source_type="document",
        source_profile_id="generic-document",
        item=f"fault-{fault_point}",
        content="Quinn Vale approved the release.",
        mention_text="Quinn Vale",
    )
    provisional = _form(
        er_store,
        ledger,
        provisional_store,
        tenant,
        principal,
        shadow,
        f"form-{fault_point}",
    )
    decision = _review(
        er_store,
        registry,
        tenant,
        principal,
        candidate_set.candidate_set_id,
        ReviewDisposition.APPROVE_PROVISIONAL_PROMOTION,
        suffix=fault_point,
    )
    request = PromoteProvisionalIdentityRequest(
        tenant_id=tenant,
        provisional_identity_id=provisional.provisional_identity_id,
        expected_current_decision_id=provisional.current_decision_id,
        review_decision_id=decision.review_decision_id,
        principal=principal,
    )
    with pytest.raises(_InjectedFailure):
        _promotion_service(
            provisional_store,
            er_store,
            registry,
            fault_injector=_FailAt(fault_point),
        ).promote(request, f"promote-{fault_point}")

    recovered = _promotion_service(provisional_store, er_store, registry).promote(
        request,
        f"promote-{fault_point}",
    )

    assert recovered.provisional_identity.status == ProvisionalIdentityStatus.PROMOTED
    assert len(recovered.effects) == 2
    with connection_factory() as connection:
        objects = connection.execute(
            "SELECT count(*) FROM objects.objects WHERE tenant_id = %s",
            (str(tenant),),
        ).fetchone()
        decisions = connection.execute(
            """
            SELECT count(*) FROM entity_resolution.provisional_identity_decisions
            WHERE tenant_id = %s AND provisional_identity_id = %s
            """,
            (str(tenant), str(provisional.provisional_identity_id)),
        ).fetchone()
    assert objects == (1,)
    assert decisions == (2,)


@pytest.mark.postgres
@pytest.mark.parametrize(
    "fault_point",
    (
        "after_provisional_resolution_operation_insert",
        "after_provisional_resolution_effect_insert",
        "after_provisional_resolution_completion_insert",
    ),
)
def test_promotion_recovers_from_each_er_transaction_fault(
    fault_point: str,
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    er_store: EntityResolutionStore,
    provisional_store: PostgresProvisionalIdentityStore,
    tenant: TenantId,
    instant: datetime,
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    principal = _principal(tenant)
    _observation, candidate_set, shadow = _pipeline(
        ledger,
        registry,
        er_store,
        tenant,
        principal,
        source_instance="promotion-docs",
        source_type="document",
        source_profile_id="generic-document",
        item=f"store-fault-{fault_point}",
        content="Quinn Vale approved the release.",
        mention_text="Quinn Vale",
    )
    provisional = _form(
        er_store,
        ledger,
        provisional_store,
        tenant,
        principal,
        shadow,
        f"form-{fault_point}",
    )
    decision = _review(
        er_store,
        registry,
        tenant,
        principal,
        candidate_set.candidate_set_id,
        ReviewDisposition.APPROVE_PROVISIONAL_PROMOTION,
        suffix=f"store-{fault_point}",
    )
    request = PromoteProvisionalIdentityRequest(
        tenant_id=tenant,
        provisional_identity_id=provisional.provisional_identity_id,
        expected_current_decision_id=provisional.current_decision_id,
        review_decision_id=decision.review_decision_id,
        principal=principal,
    )
    failing_store = PostgresProvisionalIdentityStore(
        connection_factory,
        ledger,
        clock=FrozenClock(instant),
        fault_injector=_FailAt(fault_point),
    )
    with pytest.raises(_InjectedFailure):
        _promotion_service(failing_store, er_store, registry).promote(
            request,
            f"promote-{fault_point}",
        )

    recovered = _promotion_service(provisional_store, er_store, registry).promote(
        request,
        f"promote-{fault_point}",
    )

    assert recovered.provisional_identity.status == ProvisionalIdentityStatus.PROMOTED
    assert len(recovered.effects) == 2
    with connection_factory() as connection:
        objects = connection.execute(
            "SELECT count(*) FROM objects.objects WHERE tenant_id = %s",
            (str(tenant),),
        ).fetchone()
    assert objects == (1,)


@pytest.mark.postgres
def test_promotion_evaluation_rechecks_current_evidence_access(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    er_store: EntityResolutionStore,
    provisional_store: PostgresProvisionalIdentityStore,
    tenant: TenantId,
) -> None:
    full = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("promotion-access-test"),
        compartments=frozenset({"restricted"}),
        policy_version=1,
    )
    limited = full.model_copy(update={"compartments": frozenset()})
    _observation, _candidate_set, shadow = _pipeline(
        ledger,
        registry,
        er_store,
        tenant,
        full,
        source_instance="promotion-restricted-docs",
        source_type="document",
        source_profile_id="generic-document",
        item="restricted-quinn",
        content="Quinn Vale approved the release.",
        mention_text="Quinn Vale",
        compartments=frozenset({"restricted"}),
    )
    provisional = _form(
        er_store,
        ledger,
        provisional_store,
        tenant,
        full,
        shadow,
        "form-restricted-quinn",
    )

    with pytest.raises(EvidenceNotAccessible):
        _promotion_service(provisional_store, er_store, registry).evaluate(
            EvaluateProvisionalPromotionRequest(
                tenant_id=tenant,
                provisional_identity_id=provisional.provisional_identity_id,
                principal=limited,
            )
        )
