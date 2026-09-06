from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from threading import Barrier

import pytest
from psycopg import Connection

from fyralis.entity_resolution import (
    QUALIFIED_CONTEXTUAL_CALIBRATION,
    QUALIFIED_CONTEXTUAL_POLICY,
    CandidateGenerationService,
    ContextualShadowService,
    EntityResolutionStore,
    ExtractEvidenceRequest,
    FormProvisionalIdentityRequest,
    GenerateCandidatesRequest,
    MentionExtractionService,
    ObserveProvisionalIdentityRequest,
    PostgresProvisionalIdentityStore,
    ProvisionalCandidateBasis,
    ProvisionalFaultInjector,
    ProvisionalFormationRejected,
    ProvisionalIdentityService,
    ProvisionalIdentityStatus,
    ProvisionalMutationDisposition,
    ProvisionalObservationDisposition,
    ProvisionalObservationRole,
    ProvisionalTerminalStatus,
    ProvisionalTransitionConflict,
    ScoreCandidateSetRequest,
    SearchProvisionalIdentitiesRequest,
    ShadowResolutionDisposition,
    TransitionProvisionalIdentityRequest,
)
from fyralis.evidence import EvidenceLedger, RevisionCapability
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId, TenantId
from fyralis.objects import ObjectKind, ObjectRegistry, RegisterObjectRequest
from tests.evidence.conftest import candidate, source_descriptor


class _InjectedFailure(RuntimeError):
    pass


class _FailAt(ProvisionalFaultInjector):
    def __init__(self, point: str) -> None:
        self._point = point

    def hit(self, point: str) -> None:
        if point == self._point:
            raise _InjectedFailure(point)


def _principal(tenant: TenantId, *compartments: str) -> PrincipalContext:
    return PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("provisional-test"),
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
    item: str,
    content: str,
    mention_text: str,
    compartments: frozenset[str] = frozenset(),
):
    ledger.register_source(
        source_descriptor(
            tenant,
            "provisional-docs",
            RevisionCapability.IMMUTABLE_EVENT,
        ).model_copy(update={"source_type": "document"})
    )
    evidence = ledger.append(
        candidate(
            tenant,
            "provisional-docs",
            item,
            "1",
            content=content,
            compartments=compartments,
        ),
        f"append-{item}",
    ).evidence
    extraction = MentionExtractionService(ledger, er_store).extract(
        ExtractEvidenceRequest(
            tenant_id=tenant,
            evidence_id=evidence.evidence_id,
            source_profile_id="generic-document",
            source_profile_version=1,
            principal=principal,
        ),
        f"extract-{item}",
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
        f"candidates-{item}-{mention_text}",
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
        f"shadow-{item}-{mention_text}",
    )
    return observation, candidate_set, shadow


def _service(
    er_store: EntityResolutionStore,
    ledger: EvidenceLedger,
    provisional_store: PostgresProvisionalIdentityStore,
) -> ProvisionalIdentityService:
    return ProvisionalIdentityService(
        er_store,
        er_store,
        er_store,
        ledger,
        provisional_store,
    )


@pytest.mark.postgres
def test_empty_registry_forms_replayable_provisional_without_canonical_authority(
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
        item="quinn-origin",
        content="Quinn Vale approved the Quartz plan.",
        mention_text="Quinn Vale",
    )
    assert candidate_set.candidates == ()
    assert shadow.contextual_decision.disposition == ShadowResolutionDisposition.UNRESOLVED
    service = _service(er_store, ledger, provisional_store)
    request = FormProvisionalIdentityRequest(
        tenant_id=tenant,
        shadow_receipt_id=shadow.shadow_receipt_id,
        principal=principal,
    )

    result = service.form(request, "form-quinn")
    replay = service.form(request, "form-quinn")
    duplicate = service.form(request, "form-quinn-duplicate-command")
    duplicate_principal = service.form(
        request.model_copy(
            update={
                "principal": request.principal.model_copy(
                    update={"principal_id": PrincipalId("provisional-test-two")}
                )
            }
        ),
        "form-quinn-second-principal",
    )

    assert result == replay
    assert result.disposition == ProvisionalMutationDisposition.FORMED
    assert duplicate.disposition == ProvisionalMutationDisposition.EXISTING
    assert duplicate_principal.disposition == ProvisionalMutationDisposition.EXISTING
    assert duplicate.provisional_identity.provisional_identity_id == (
        result.provisional_identity.provisional_identity_id
    )
    provisional = result.provisional_identity
    assert provisional.status == ProvisionalIdentityStatus.OPEN
    assert str(provisional.provisional_identity_id).startswith("erp_")
    observations = provisional_store.provisional_observations(
        tenant,
        provisional.provisional_identity_id,
        principal,
    )
    assert len(observations) == 1
    assert observations[0].role == ProvisionalObservationRole.ORIGIN
    search = service.search(
        SearchProvisionalIdentitiesRequest(
            tenant_id=tenant,
            query="quinn vale",
            candidate_kinds=(ObjectKind.PERSON,),
            principal=principal,
        )
    )
    assert len(search.candidates) == 1
    assert search.candidates[0].basis == ProvisionalCandidateBasis.EXACT_PROPOSED_NAME
    assert search.candidates[0].provisional_identity_id == provisional.provisional_identity_id

    with connection_factory() as connection:
        canonical_counts = connection.execute(
            """
            SELECT
                (SELECT count(*) FROM objects.objects),
                (SELECT count(*) FROM objects.evidence_binding_decisions),
                (SELECT count(*) FROM objects.evidence_object_postings),
                (SELECT count(*) FROM memory.propositions),
                (SELECT count(*) FROM semantic_runs.object_local_state_effects),
                (SELECT count(*) FROM semantic_runs.investigations),
                (SELECT count(*) FROM semantic_runs.learning_seeds)
            """
        ).fetchone()
    assert canonical_counts == (0, 0, 0, 0, 0, 0, 0)


@pytest.mark.postgres
def test_concurrent_formation_suppresses_duplicate_identity(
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
        item="concurrent-quinn",
        content="Quinn Vale approved the Quartz plan.",
        mention_text="Quinn Vale",
    )
    service = _service(er_store, ledger, provisional_store)
    request = FormProvisionalIdentityRequest(
        tenant_id=tenant,
        shadow_receipt_id=shadow.shadow_receipt_id,
        principal=principal,
    )
    barrier = Barrier(2)

    def form(command_id: str):
        barrier.wait()
        return service.form(request, command_id)

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = tuple(
            executor.map(form, ("form-concurrent-a", "form-concurrent-b"))
        )

    assert {item.disposition for item in results} == {
        ProvisionalMutationDisposition.FORMED,
        ProvisionalMutationDisposition.EXISTING,
    }
    assert len(
        {item.provisional_identity.provisional_identity_id for item in results}
    ) == 1


@pytest.mark.postgres
def test_formation_eligibility_rejects_existing_ambiguous_and_free_form_mentions(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    er_store: EntityResolutionStore,
    provisional_store: PostgresProvisionalIdentityStore,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PERSON,
            canonical_name="Quinn Vale",
        ),
        "register-existing-quinn",
    )
    service = _service(er_store, ledger, provisional_store)

    _exact_observation, _exact_candidates, exact_shadow = _pipeline(
        ledger,
        registry,
        er_store,
        tenant,
        principal,
        item="known-quinn",
        content="Quinn Vale approved the Quartz plan.",
        mention_text="Quinn Vale",
    )
    with pytest.raises(ProvisionalFormationRejected, match="exact candidate"):
        service.form(
            FormProvisionalIdentityRequest(
                tenant_id=tenant,
                shadow_receipt_id=exact_shadow.shadow_receipt_id,
                principal=principal,
            ),
            "form-known-quinn",
        )

    _ambiguous_observation, _ambiguous_candidates, ambiguous_shadow = _pipeline(
        ledger,
        registry,
        er_store,
        tenant,
        principal,
        item="ambiguous-nova",
        content="Nova Bridge is delayed.",
        mention_text="Nova Bridge",
    )
    with pytest.raises(ProvisionalFormationRejected, match="one constrained Object kind"):
        service.form(
            FormProvisionalIdentityRequest(
                tenant_id=tenant,
                shadow_receipt_id=ambiguous_shadow.shadow_receipt_id,
                principal=principal,
            ),
            "form-ambiguous-nova",
        )

    _phrase_observation, _phrase_candidates, phrase_shadow = _pipeline(
        ledger,
        registry,
        er_store,
        tenant,
        principal,
        item="free-form-quartz",
        content="Quartz approved the report.",
        mention_text="Quartz",
    )
    with pytest.raises(ProvisionalFormationRejected, match="not a qualified provisional"):
        service.form(
            FormProvisionalIdentityRequest(
                tenant_id=tenant,
                shadow_receipt_id=phrase_shadow.shadow_receipt_id,
                principal=principal,
            ),
            "form-free-form-quartz",
        )


@pytest.mark.postgres
def test_support_is_deduplicated_same_name_stays_ambiguous_and_terminals_do_not_recreate(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    er_store: EntityResolutionStore,
    provisional_store: PostgresProvisionalIdentityStore,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    _first_observation, _first_candidates, first_shadow = _pipeline(
        ledger,
        registry,
        er_store,
        tenant,
        principal,
        item="quinn-first",
        content="Quinn Vale approved the Quartz plan.",
        mention_text="Quinn Vale",
    )
    service = _service(er_store, ledger, provisional_store)
    first = service.form(
        FormProvisionalIdentityRequest(
            tenant_id=tenant,
            shadow_receipt_id=first_shadow.shadow_receipt_id,
            principal=principal,
        ),
        "form-quinn-first",
    ).provisional_identity
    support_observation, _support_candidates, second_shadow = _pipeline(
        ledger,
        registry,
        er_store,
        tenant,
        principal,
        item="quinn-second",
        content="Quinn Vale joined the Quartz plan.",
        mention_text="Quinn Vale",
    )
    observe_request = ObserveProvisionalIdentityRequest(
        tenant_id=tenant,
        provisional_identity_id=first.provisional_identity_id,
        observation_id=support_observation.observation_id,
        principal=principal,
    )
    recorded = service.observe(observe_request, "observe-quinn-second")
    replay = service.observe(observe_request, "observe-quinn-second")
    duplicate = service.observe(observe_request, "observe-quinn-second-duplicate")
    assert recorded == replay
    assert recorded.disposition == ProvisionalObservationDisposition.RECORDED
    assert duplicate.disposition == ProvisionalObservationDisposition.EXISTING

    second = service.form(
        FormProvisionalIdentityRequest(
            tenant_id=tenant,
            shadow_receipt_id=second_shadow.shadow_receipt_id,
            principal=principal,
        ),
        "form-quinn-second",
    ).provisional_identity
    assert second.provisional_identity_id != first.provisional_identity_id
    ambiguous = service.search(
        SearchProvisionalIdentitiesRequest(
            tenant_id=tenant,
            query="Quinn Vale",
            candidate_kinds=(ObjectKind.PERSON,),
            principal=principal,
        )
    )
    assert tuple(item.provisional_identity_id for item in ambiguous.candidates) == tuple(
        sorted(
            (first.provisional_identity_id, second.provisional_identity_id),
            key=str,
        )
    )
    with pytest.raises(ProvisionalFormationRejected, match="unambiguous"):
        service.observe(observe_request, "observe-ambiguous-quinn")

    rejected = service.transition(
        TransitionProvisionalIdentityRequest(
            tenant_id=tenant,
            provisional_identity_id=first.provisional_identity_id,
            target_status=ProvisionalTerminalStatus.REJECTED,
            expected_current_decision_id=first.current_decision_id,
            reason="reviewed false extraction",
            principal=principal,
        ),
        "reject-quinn-first",
    )
    assert rejected.provisional_identity.status == ProvisionalIdentityStatus.REJECTED
    assert (
        service.observe(observe_request, "observe-quinn-second")
        == recorded
    )
    assert (
        service.transition(
            TransitionProvisionalIdentityRequest(
                tenant_id=tenant,
                provisional_identity_id=first.provisional_identity_id,
                target_status=ProvisionalTerminalStatus.REJECTED,
                expected_current_decision_id=first.current_decision_id,
                reason="reviewed false extraction",
                principal=principal,
            ),
            "reject-quinn-first",
        )
        == rejected
    )
    recreated = service.form(
        FormProvisionalIdentityRequest(
            tenant_id=tenant,
            shadow_receipt_id=first_shadow.shadow_receipt_id,
            principal=principal,
        ),
        "reform-rejected-quinn",
    )
    assert recreated.disposition == ProvisionalMutationDisposition.EXISTING
    assert recreated.provisional_identity.status == ProvisionalIdentityStatus.REJECTED
    with pytest.raises(ProvisionalTransitionConflict, match="exact current decision"):
        service.transition(
            TransitionProvisionalIdentityRequest(
                tenant_id=tenant,
                provisional_identity_id=first.provisional_identity_id,
                target_status=ProvisionalTerminalStatus.EXPIRED,
                expected_current_decision_id=first.current_decision_id,
                reason="stale second terminal",
                principal=principal,
            ),
            "expire-stale-quinn-first",
        )

    expired = service.transition(
        TransitionProvisionalIdentityRequest(
            tenant_id=tenant,
            provisional_identity_id=second.provisional_identity_id,
            target_status=ProvisionalTerminalStatus.EXPIRED,
            expected_current_decision_id=second.current_decision_id,
            reason="support window elapsed",
            principal=principal,
        ),
        "expire-quinn-second",
    )
    assert expired.provisional_identity.status == ProvisionalIdentityStatus.EXPIRED
    assert service.search(
        SearchProvisionalIdentitiesRequest(
            tenant_id=tenant,
            query="Quinn Vale",
            candidate_kinds=(ObjectKind.PERSON,),
            principal=principal,
        )
    ).candidates == ()


@pytest.mark.postgres
def test_provisional_access_and_source_kind_policy_fail_closed(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    er_store: EntityResolutionStore,
    provisional_store: PostgresProvisionalIdentityStore,
    tenant: TenantId,
) -> None:
    writer = _principal(tenant, "security")
    hidden = _principal(tenant)
    _observation, _candidate_set, shadow = _pipeline(
        ledger,
        registry,
        er_store,
        tenant,
        writer,
        item="restricted-quinn",
        content="Quinn Vale approved the Quartz plan.",
        mention_text="Quinn Vale",
        compartments=frozenset({"security"}),
    )
    service = _service(er_store, ledger, provisional_store)
    provisional = service.form(
        FormProvisionalIdentityRequest(
            tenant_id=tenant,
            shadow_receipt_id=shadow.shadow_receipt_id,
            principal=writer,
        ),
        "form-restricted-quinn",
    ).provisional_identity
    assert (
        provisional_store.get_provisional_identity(
            tenant,
            provisional.provisional_identity_id,
            hidden,
        )
        is None
    )
    assert service.search(
        SearchProvisionalIdentitiesRequest(
            tenant_id=tenant,
            query="Quinn Vale",
            candidate_kinds=(ObjectKind.PERSON,),
            principal=hidden,
        )
    ).candidates == ()

    _project, _project_candidates, project_shadow = _pipeline(
        ledger,
        registry,
        er_store,
        tenant,
        writer,
        item="unknown-project",
        content="Quinn Vale approved the Quartz plan.",
        mention_text="Quartz",
        compartments=frozenset({"security"}),
    )
    with pytest.raises(ProvisionalFormationRejected, match="not enabled"):
        service.form(
            FormProvisionalIdentityRequest(
                tenant_id=tenant,
                shadow_receipt_id=project_shadow.shadow_receipt_id,
                principal=writer,
            ),
            "form-unqualified-project",
        )


@pytest.mark.parametrize(
    "fault_point",
    (
        "after_provisional_identity_insert",
        "after_provisional_open_decision_insert",
        "after_provisional_origin_observation_insert",
        "after_provisional_formation_command_insert",
    ),
)
@pytest.mark.postgres
def test_provisional_creation_fault_rolls_back_every_noncanonical_row(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    er_store: EntityResolutionStore,
    tenant: TenantId,
    instant: datetime,
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    fault_point: str,
) -> None:
    principal = _principal(tenant)
    _observation, _candidate_set, shadow = _pipeline(
        ledger,
        registry,
        er_store,
        tenant,
        principal,
        item="failed-provisional",
        content="Quinn Vale approved the Quartz plan.",
        mention_text="Quinn Vale",
    )
    failing_store = PostgresProvisionalIdentityStore(
        connection_factory,
        ledger,
        clock=FrozenClock(instant),
        fault_injector=_FailAt(fault_point),
    )

    with pytest.raises(_InjectedFailure, match=fault_point):
        _service(er_store, ledger, failing_store).form(
            FormProvisionalIdentityRequest(
                tenant_id=tenant,
                shadow_receipt_id=shadow.shadow_receipt_id,
                principal=principal,
            ),
            "form-failed-provisional",
        )

    with connection_factory() as connection:
        counts = connection.execute(
            """
            SELECT
                (SELECT count(*) FROM entity_resolution.provisional_identities),
                (SELECT count(*) FROM entity_resolution.provisional_identity_decisions),
                (SELECT count(*) FROM entity_resolution.provisional_identity_observations),
                (SELECT count(*) FROM entity_resolution.provisional_formation_commands),
                (SELECT count(*) FROM objects.objects),
                (SELECT count(*) FROM objects.evidence_binding_decisions)
            """
        ).fetchone()
    assert counts == (0, 0, 0, 0, 0, 0)


@pytest.mark.parametrize(
    "fault_point",
    (
        "after_provisional_support_observation_insert",
        "after_provisional_observation_command_insert",
    ),
)
@pytest.mark.postgres
def test_provisional_observation_fault_rolls_back_and_replays_cleanly(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    er_store: EntityResolutionStore,
    provisional_store: PostgresProvisionalIdentityStore,
    tenant: TenantId,
    instant: datetime,
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    fault_point: str,
) -> None:
    principal = _principal(tenant)
    _origin, _origin_candidates, origin_shadow = _pipeline(
        ledger,
        registry,
        er_store,
        tenant,
        principal,
        item="observation-fault-origin",
        content="Quinn Vale approved the Quartz plan.",
        mention_text="Quinn Vale",
    )
    healthy = _service(er_store, ledger, provisional_store)
    provisional = healthy.form(
        FormProvisionalIdentityRequest(
            tenant_id=tenant,
            shadow_receipt_id=origin_shadow.shadow_receipt_id,
            principal=principal,
        ),
        "form-observation-fault-origin",
    ).provisional_identity
    support, _support_candidates, _support_shadow = _pipeline(
        ledger,
        registry,
        er_store,
        tenant,
        principal,
        item="observation-fault-support",
        content="Quinn Vale joined the Quartz plan.",
        mention_text="Quinn Vale",
    )
    request = ObserveProvisionalIdentityRequest(
        tenant_id=tenant,
        provisional_identity_id=provisional.provisional_identity_id,
        observation_id=support.observation_id,
        principal=principal,
    )
    failing = _service(
        er_store,
        ledger,
        PostgresProvisionalIdentityStore(
            connection_factory,
            ledger,
            clock=FrozenClock(instant),
            fault_injector=_FailAt(fault_point),
        ),
    )

    with pytest.raises(_InjectedFailure, match=fault_point):
        failing.observe(request, "observe-after-fault")
    assert len(
        provisional_store.provisional_observations(
            tenant,
            provisional.provisional_identity_id,
            principal,
        )
    ) == 1
    recovered = healthy.observe(request, "observe-after-fault")
    assert recovered.disposition == ProvisionalObservationDisposition.RECORDED


@pytest.mark.parametrize(
    "fault_point",
    (
        "after_provisional_terminal_decision_insert",
        "after_provisional_transition_command_insert",
    ),
)
@pytest.mark.postgres
def test_provisional_transition_fault_rolls_back_and_replays_cleanly(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    er_store: EntityResolutionStore,
    provisional_store: PostgresProvisionalIdentityStore,
    tenant: TenantId,
    instant: datetime,
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    fault_point: str,
) -> None:
    principal = _principal(tenant)
    _observation, _candidate_set, shadow = _pipeline(
        ledger,
        registry,
        er_store,
        tenant,
        principal,
        item="transition-fault",
        content="Quinn Vale approved the Quartz plan.",
        mention_text="Quinn Vale",
    )
    healthy = _service(er_store, ledger, provisional_store)
    provisional = healthy.form(
        FormProvisionalIdentityRequest(
            tenant_id=tenant,
            shadow_receipt_id=shadow.shadow_receipt_id,
            principal=principal,
        ),
        "form-transition-fault",
    ).provisional_identity
    request = TransitionProvisionalIdentityRequest(
        tenant_id=tenant,
        provisional_identity_id=provisional.provisional_identity_id,
        target_status=ProvisionalTerminalStatus.EXPIRED,
        expected_current_decision_id=provisional.current_decision_id,
        reason="qualified support window elapsed",
        principal=principal,
    )
    failing = _service(
        er_store,
        ledger,
        PostgresProvisionalIdentityStore(
            connection_factory,
            ledger,
            clock=FrozenClock(instant),
            fault_injector=_FailAt(fault_point),
        ),
    )

    with pytest.raises(_InjectedFailure, match=fault_point):
        failing.transition(request, "expire-after-fault")
    still_open = provisional_store.get_provisional_identity(
        tenant,
        provisional.provisional_identity_id,
        principal,
    )
    assert still_open is not None
    assert still_open.status == ProvisionalIdentityStatus.OPEN
    recovered = healthy.transition(request, "expire-after-fault")
    assert recovered.provisional_identity.status == ProvisionalIdentityStatus.EXPIRED
