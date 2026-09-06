from collections.abc import Callable
from datetime import datetime

import pytest
from psycopg import Connection

from fyralis.entity_resolution import (
    CandidateGenerationService,
    CandidateGeneratorKind,
    CandidateSetCommandConflict,
    EntityResolutionStore,
    EvidenceNotAccessible,
    ExtractEvidenceRequest,
    GenerateCandidatesRequest,
    MentionExtractionService,
)
from fyralis.evidence import Evidence, EvidenceLedger, RevisionCapability
from fyralis.foundation import (
    FrozenClock,
    PrincipalContext,
    PrincipalId,
    SourceInstanceId,
    TenantId,
)
from fyralis.objects import (
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
    ResolutionKind,
    SourceReferenceInput,
)
from tests.evidence.conftest import candidate, source_descriptor


class _InjectedFailure(RuntimeError):
    pass


class _FailAt:
    def hit(self, point: str) -> None:
        if point == "after_candidate_set_insert":
            raise _InjectedFailure(point)


def _principal(tenant: TenantId, *compartments: str) -> PrincipalContext:
    return PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("candidate-test"),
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


def _commit(
    ledger: EvidenceLedger,
    tenant: TenantId,
    *,
    item: str,
    content: str,
    compartments: frozenset[str] = frozenset(),
) -> Evidence:
    ledger.register_source(
        source_descriptor(
            tenant,
            "docs-acme",
            RevisionCapability.IMMUTABLE_EVENT,
        ).model_copy(update={"source_type": "document"})
    )
    return ledger.append(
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


def _observation_id(
    ledger: EvidenceLedger,
    store: EntityResolutionStore,
    evidence: Evidence,
    principal: PrincipalContext,
) -> str:
    receipt = MentionExtractionService(ledger, store).extract(
        ExtractEvidenceRequest(
            tenant_id=evidence.candidate.tenant_id,
            evidence_id=evidence.evidence_id,
            source_profile_id="generic-document",
            source_profile_version=1,
            principal=principal,
        ),
        f"extract-{evidence.candidate.source_item_key}",
    )
    assert len(receipt.observations) == 1
    return str(receipt.observations[0].observation_id)


@pytest.mark.postgres
def test_object_identity_snapshot_is_version_fenced_bounded_and_exact_complete(
    registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PERSON,
            canonical_name="Aardvark Person",
        ),
        "register-aardvark",
    )
    zulu = registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PERSON,
            canonical_name="Zulu Person",
        ),
        "register-zulu",
    )

    snapshot = registry.identity_snapshot(
        tenant,
        "Zulu Person",
        None,
        (ObjectKind.PERSON,),
        1,
        principal,
    )

    assert snapshot.object_registry_version == 2
    assert snapshot.binding_cutoff == 0
    assert snapshot.object_scan_truncated is True
    assert zulu.object.object_id in {item.object_id for item in snapshot.objects}

    conflicting_reference = SourceReferenceInput(
        source_instance_id=SourceInstanceId("slack-acme"),
        namespace="user_id",
        value="U-PROJECT",
    )
    wrong_kind = registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PROJECT,
            canonical_name="Wrong Kind Project",
            source_reference=conflicting_reference,
        ),
        "register-wrong-kind-reference",
    )
    conflict_snapshot = registry.identity_snapshot(
        tenant,
        "<@U-PROJECT>",
        conflicting_reference,
        (ObjectKind.PERSON,),
        1,
        principal,
    )
    assert wrong_kind.object.object_id in {
        item.object_id for item in conflict_snapshot.objects
    }


@pytest.mark.postgres
def test_candidate_service_persists_replayable_snapshot_without_binding_authority(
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
        "register-maya-candidate",
    )
    registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.ORGANIZATION,
            canonical_name="Mosaic Cloud",
        ),
        "register-mosaic-candidate",
    )
    evidence = _commit(
        ledger,
        tenant,
        item="initial-candidate",
        content="M. Chen approved.",
    )
    observation_id = _observation_id(ledger, store, evidence, principal)
    service = CandidateGenerationService(store, registry, store)
    request = GenerateCandidatesRequest(
        tenant_id=tenant,
        observation_id=observation_id,
        principal=principal,
        top_k=5,
        object_scan_limit=10,
    )

    result = service.generate(request, "candidates-maya")
    registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PERSON,
            canonical_name="Margo Chen",
        ),
        "register-after-candidate-snapshot",
    )
    replay = service.generate(request, "candidates-maya")

    assert result == replay
    assert tuple(item.object_id for item in result.candidates) == (maya.object.object_id,)
    assert result.candidates[0].generator_evidence[0].generator_kind == (
        CandidateGeneratorKind.INITIAL_SURNAME
    )
    assert result.object_registry_version == 2
    assert registry.object_registry_version(tenant) == 3
    assert result.binding_cutoff == 0
    assert store.get_candidate_set(tenant, result.candidate_set_id, principal) == result
    with pytest.raises(CandidateSetCommandConflict, match="changed"):
        service.generate(
            request.model_copy(update={"top_k": 1}),
            "candidates-maya",
        )

    with connection_factory() as connection:
        counts = connection.execute(
            """
            SELECT
                (SELECT count(*) FROM entity_resolution.candidate_sets),
                (SELECT count(*) FROM objects.evidence_binding_decisions),
                (SELECT count(*) FROM objects.current_evidence_bindings)
            """
        ).fetchone()
    assert counts == (1, 0, 0)


@pytest.mark.postgres
def test_candidate_generation_and_reads_reapply_evidence_visibility(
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
        "register-hidden-maya",
    )
    evidence = _commit(
        ledger,
        tenant,
        item="restricted-candidate",
        content="M. Chen approved.",
        compartments=frozenset({"security"}),
    )
    observation_id = _observation_id(ledger, store, evidence, writer)
    service = CandidateGenerationService(store, registry, store)
    candidate_set = service.generate(
        GenerateCandidatesRequest(
            tenant_id=tenant,
            observation_id=observation_id,
            principal=writer,
        ),
        "restricted-candidates",
    )

    assert store.get_candidate_set(tenant, candidate_set.candidate_set_id, hidden) is None
    with pytest.raises(EvidenceNotAccessible):
        service.generate(
            GenerateCandidatesRequest(
                tenant_id=tenant,
                observation_id=observation_id,
                principal=hidden,
            ),
            "hidden-candidates",
        )


@pytest.mark.postgres
def test_candidate_store_fault_rolls_back_without_touching_canonical_bindings(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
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
        "register-fault-maya",
    )
    evidence = _commit(
        ledger,
        tenant,
        item="fault-candidate",
        content="M. Chen approved.",
    )
    store = EntityResolutionStore(
        connection_factory,
        ledger,
        ledger,
        clock=FrozenClock(instant),
        fault_injector=_FailAt(),
    )
    observation_id = _observation_id(ledger, store, evidence, principal)

    with pytest.raises(_InjectedFailure, match="after_candidate_set_insert"):
        CandidateGenerationService(store, registry, store).generate(
            GenerateCandidatesRequest(
                tenant_id=tenant,
                observation_id=observation_id,
                principal=principal,
            ),
            "fault-candidates",
        )

    with connection_factory() as connection:
        counts = connection.execute(
            """
            SELECT
                (SELECT count(*) FROM entity_resolution.candidate_sets),
                (SELECT count(*) FROM objects.evidence_binding_decisions)
            """
        ).fetchone()
    assert counts == (0, 0)
    exact = registry.resolve(tenant, "Maya Chen", principal)
    assert exact.kind == ResolutionKind.RESOLVED
