from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Barrier

import psycopg
import pytest
from psycopg import Connection
from pydantic import ValidationError

from fyralis.evidence import Evidence, EvidenceLedger, RevisionCapability
from fyralis.foundation import (
    FrozenClock,
    HandleKind,
    PrincipalContext,
    PrincipalId,
    RunHandle,
    SourceInstanceId,
    TenantId,
)
from fyralis.objects import (
    AddAliasRequest,
    AddSourceReferenceRequest,
    BindEvidenceRequest,
    BindingConflict,
    BindingDisposition,
    EvidenceMentionMismatch,
    EvidenceNotAccessible,
    Mention,
    MergeObjectsRequest,
    ObjectAccessDenied,
    ObjectCommandConflict,
    ObjectEventKind,
    ObjectKind,
    ObjectMutationDisposition,
    ObjectRegistry,
    ObjectSourceIdentityConflict,
    RegisterObjectRequest,
    ResolutionKind,
    SourceReferenceInput,
)
from tests.evidence.conftest import candidate, source_descriptor


def _principal(tenant: TenantId, *compartments: str) -> PrincipalContext:
    return PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("object-test"),
        compartments=frozenset(compartments),
        policy_version=1,
    )


def _register(
    registry: ObjectRegistry,
    tenant: TenantId,
    name: str,
    command: str,
    *,
    kind: ObjectKind = ObjectKind.PROJECT,
    reference: SourceReferenceInput | None = None,
):  # type: ignore[no-untyped-def]
    return registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=kind,
            canonical_name=name,
            source_reference=reference,
        ),
        command,
    )


def _commit_evidence(
    ledger: EvidenceLedger,
    tenant: TenantId,
    content: str,
    command: str,
    *,
    compartments: frozenset[str] = frozenset(),
) -> Evidence:
    source = "object-test-source"
    ledger.register_source(
        source_descriptor(
            tenant,
            source,
            RevisionCapability.IMMUTABLE_EVENT,
        )
    )
    result = ledger.append(
        candidate(
            tenant,
            source,
            command,
            "r1",
            content=content,
            compartments=compartments,
        ),
        f"evidence-{command}",
    )
    return result.evidence


def _binding_request(
    evidence: Evidence,
    text: str,
    principal: PrincipalContext,
    *,
    source_reference: SourceReferenceInput | None = None,
    expected: str | None = None,
    resolver_version: str = "exact-v1",
) -> BindEvidenceRequest:
    start = evidence.candidate.content.index(text)
    return BindEvidenceRequest(
        tenant_id=evidence.candidate.tenant_id,
        evidence_id=evidence.evidence_id,
        mention=Mention(text=text, start=start, end=start + len(text)),
        resolver_version=resolver_version,
        principal=principal,
        source_reference=source_reference,
        expected_current_binding_id=expected,
    )


def test_registration_replay_receipt_and_cross_tenant_read(
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    request = RegisterObjectRequest(
        tenant_id=tenant,
        kind=ObjectKind.PROJECT,
        canonical_name="Atlas",
    )
    created = object_registry.register(request, "register-atlas")
    replay = object_registry.register(request, "register-atlas")
    assert created == replay
    assert created.disposition == ObjectMutationDisposition.CREATED
    assert created.object_registry_version == 1
    assert created.object.object_version == 1

    changed = request.model_copy(update={"canonical_name": "Changed"})
    with pytest.raises(ObjectCommandConflict, match="changed"):
        object_registry.register(changed, "register-atlas")
    assert (
        object_registry.get(tenant, created.object.object_id, _principal(tenant)) == created.object
    )
    assert (
        object_registry.get(
            tenant,
            created.object.object_id,
            _principal(TenantId("other")),
        )
        is None
    )


def test_object_merge_chain_preserves_history_and_resolves_to_representative(
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    reference = SourceReferenceInput(
        source_instance_id=SourceInstanceId("crm"),
        namespace="project-id",
        value="ATLAS-LEGACY",
    )
    legacy = _register(
        object_registry,
        tenant,
        "Atlas Legacy",
        "merge-legacy",
        reference=reference,
    ).object
    canonical = _register(object_registry, tenant, "Atlas", "merge-canonical").object
    portfolio = _register(object_registry, tenant, "Northstar", "merge-portfolio").object

    first = object_registry.merge(
        MergeObjectsRequest(
            tenant_id=tenant,
            source_object_id=legacy.object_id,
            target_object_id=canonical.object_id,
            expected_object_registry_version=3,
        ),
        "merge-legacy-into-atlas",
    )
    second = object_registry.merge(
        MergeObjectsRequest(
            tenant_id=tenant,
            source_object_id=canonical.object_id,
            target_object_id=portfolio.object_id,
            expected_object_registry_version=4,
        ),
        "merge-atlas-into-northstar",
    )

    assert first.object_registry_version == 4
    assert second.object_registry_version == 5
    historical = object_registry.get(tenant, legacy.object_id, principal)
    assert historical is not None
    assert historical.object_id == legacy.object_id
    assert historical.canonical_name == legacy.canonical_name
    assert object_registry.get_merge(tenant, first.merge.merge_id, principal) == first.merge
    representative = object_registry.representative(tenant, legacy.object_id, principal)
    assert representative is not None
    assert representative.object_id == portfolio.object_id
    resolved = object_registry.resolve(tenant, "Atlas Legacy", principal)
    assert resolved.kind == ResolutionKind.RESOLVED
    assert resolved.object_handles[0].token == str(portfolio.object_id)
    matched = _register(
        object_registry,
        tenant,
        "A duplicate connector label",
        "merge-source-reference-replay",
        reference=reference,
    )
    assert matched.disposition == ObjectMutationDisposition.MATCHED_EXISTING_SOURCE_REFERENCE
    assert matched.object.object_id == portfolio.object_id

    merge_events = object_registry.claim_outbox(
        tenant,
        "merge-event-worker",
        10,
        first.merge.created_at + timedelta(days=1),
        event_kinds=frozenset({ObjectEventKind.OBJECT_MERGED}),
    )
    assert {event.merge_id for event in merge_events} == {
        first.merge.merge_id,
        second.merge.merge_id,
    }


def test_aliases_are_exact_normalized_and_not_globally_unique(
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    first = _register(object_registry, tenant, "Atlas Project", "atlas-one")
    second = _register(object_registry, tenant, "Atlas System", "atlas-two")
    for index, item in enumerate((first, second), start=1):
        result = object_registry.add_alias(
            AddAliasRequest(
                tenant_id=tenant,
                object_id=item.object.object_id,
                alias="  ATLAS ",
            ),
            f"alias-{index}",
        )
        assert result.disposition == ObjectMutationDisposition.ALIAS_ADDED

    resolution = object_registry.resolve(tenant, "atlas", _principal(tenant))
    assert resolution.kind == ResolutionKind.AMBIGUOUS
    assert {handle.token for handle in resolution.object_handles} == {
        str(first.object.object_id),
        str(second.object.object_id),
    }
    unknown = object_registry.resolve(tenant, "Unknown", _principal(tenant))
    assert unknown.kind == ResolutionKind.UNRESOLVED
    with pytest.raises(ObjectAccessDenied):
        object_registry.resolve(tenant, "Atlas", _principal(TenantId("other")))


def test_exact_source_reference_wins_and_is_case_sensitive(
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    reference = SourceReferenceInput(
        source_instance_id=SourceInstanceId("jira"),
        namespace="project-id",
        value="ATLAS-1",
    )
    first = _register(
        object_registry,
        tenant,
        "Atlas",
        "source-register-1",
        reference=reference,
    )
    matched = _register(
        object_registry,
        tenant,
        "Renamed Atlas",
        "source-register-2",
        reference=reference,
    )
    assert matched.disposition == ObjectMutationDisposition.MATCHED_EXISTING_SOURCE_REFERENCE
    assert matched.object.object_id == first.object.object_id
    assert object_registry.object_registry_version(tenant) == 1
    assert (
        object_registry.resolve_source_reference(tenant, reference, _principal(tenant)).object_id  # type: ignore[union-attr]
        == first.object.object_id
    )
    different_case = reference.model_copy(update={"value": "atlas-1"})
    assert (
        object_registry.resolve_source_reference(tenant, different_case, _principal(tenant)) is None
    )

    other = _register(object_registry, tenant, "Other", "source-register-3")
    with pytest.raises(ObjectSourceIdentityConflict, match="another Object"):
        object_registry.add_source_reference(
            AddSourceReferenceRequest(
                tenant_id=tenant,
                object_id=other.object.object_id,
                source_reference=reference,
            ),
            "source-ref-conflict",
        )


def test_concurrent_registration_with_same_source_reference_creates_one_object(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    evidence_ledger: EvidenceLedger,
    instant: datetime,
    tenant: TenantId,
    postgres_database_url: str,
) -> None:
    registry = ObjectRegistry(connection_factory, evidence_ledger, clock=FrozenClock(instant))
    reference = SourceReferenceInput(
        source_instance_id=SourceInstanceId("jira"), namespace="project-id", value="P-1"
    )
    barrier = Barrier(2)

    def register(index: int):  # type: ignore[no-untyped-def]
        barrier.wait()
        return _register(
            registry,
            tenant,
            f"Atlas name {index}",
            f"concurrent-source-{index}",
            reference=reference,
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = tuple(executor.map(register, (1, 2)))
    assert results[0].object.object_id == results[1].object.object_id
    assert {item.disposition for item in results} == {
        ObjectMutationDisposition.CREATED,
        ObjectMutationDisposition.MATCHED_EXISTING_SOURCE_REFERENCE,
    }
    with psycopg.connect(postgres_database_url) as connection:
        assert _count(connection, "objects.objects") == 1
        assert _count(connection, "objects.object_source_refs") == 1
        assert _count(connection, "objects.object_outbox") == 1
        assert _count(connection, "objects.object_command_receipts") == 2


def test_ambiguous_binding_is_durable_and_correction_is_append_only(
    object_registry: ObjectRegistry,
    evidence_ledger: EvidenceLedger,
    tenant: TenantId,
    postgres_database_url: str,
) -> None:
    first = _register(object_registry, tenant, "Atlas One", "bind-object-1")
    second = _register(object_registry, tenant, "Atlas Two", "bind-object-2")
    reference = SourceReferenceInput(
        source_instance_id=SourceInstanceId("jira"), namespace="project-id", value="A-1"
    )
    object_registry.add_source_reference(
        AddSourceReferenceRequest(
            tenant_id=tenant,
            object_id=first.object.object_id,
            source_reference=reference,
        ),
        "bind-source-ref",
    )
    for index, item in enumerate((first, second), start=1):
        object_registry.add_alias(
            AddAliasRequest(tenant_id=tenant, object_id=item.object.object_id, alias="Atlas"),
            f"bind-alias-{index}",
        )
    evidence = _commit_evidence(evidence_ledger, tenant, "Atlas is blocked.", "binding")
    principal = _principal(tenant)
    request = _binding_request(evidence, "Atlas", principal)
    ambiguous = object_registry.bind(request, "binding-ambiguous")
    assert ambiguous.disposition == BindingDisposition.CREATED
    assert ambiguous.binding.resolution_kind == ResolutionKind.AMBIGUOUS
    assert len(ambiguous.binding.object_ids) == 2

    unchanged = object_registry.bind(request, "binding-same-result")
    assert unchanged.disposition == BindingDisposition.UNCHANGED
    assert unchanged.binding.binding_id == ambiguous.binding.binding_id
    assert unchanged.binding_watermark == 1

    correction_request = _binding_request(
        evidence,
        "Atlas",
        principal,
        source_reference=reference,
        expected=ambiguous.binding.binding_id,
        resolver_version="source-ref-v1",
    )
    before_binding_version = object_registry.object_registry_version(tenant)
    corrected = object_registry.bind(correction_request, "binding-corrected")
    assert corrected.disposition == BindingDisposition.CORRECTED
    assert corrected.binding.resolution_kind == ResolutionKind.RESOLVED
    assert corrected.binding.object_ids == (first.object.object_id,)
    assert corrected.binding.supersedes_binding_id == ambiguous.binding.binding_id
    assert object_registry.object_registry_version(tenant) == before_binding_version
    assert object_registry.binding_watermark(tenant) == 2
    assert object_registry.current_binding(correction_request) == corrected.binding

    with psycopg.connect(postgres_database_url) as connection:
        assert _count(connection, "objects.evidence_binding_decisions") == 2
        assert _count(connection, "objects.current_evidence_bindings") == 1
        assert _count(connection, "objects.objects") == 2
        old = connection.execute(
            """
            SELECT binding_id FROM objects.evidence_binding_decisions
            WHERE supersedes_binding_id = %s
            """,
            (ambiguous.binding.binding_id,),
        ).fetchone()
        assert old == (corrected.binding.binding_id,)


def test_changed_binding_requires_expected_current_id(
    object_registry: ObjectRegistry,
    evidence_ledger: EvidenceLedger,
    tenant: TenantId,
) -> None:
    atlas = _register(object_registry, tenant, "Atlas", "expected-atlas")
    reference = SourceReferenceInput(
        source_instance_id=SourceInstanceId("jira"), namespace="project-id", value="A"
    )
    object_registry.add_source_reference(
        AddSourceReferenceRequest(
            tenant_id=tenant,
            object_id=atlas.object.object_id,
            source_reference=reference,
        ),
        "expected-ref",
    )
    evidence = _commit_evidence(evidence_ledger, tenant, "Unknown is blocked.", "expected")
    principal = _principal(tenant)
    first = object_registry.bind(
        _binding_request(evidence, "Unknown", principal), "expected-unresolved"
    )
    with pytest.raises(BindingConflict, match="must name"):
        object_registry.bind(
            _binding_request(
                evidence,
                "Unknown",
                principal,
                source_reference=reference,
                resolver_version="source-ref-v1",
            ),
            "expected-correction",
        )
    assert object_registry.binding_watermark(tenant) == first.binding.binding_sequence


def test_temporal_object_postings_follow_resolved_unresolved_and_replay(
    object_registry: ObjectRegistry,
    evidence_ledger: EvidenceLedger,
    tenant: TenantId,
    postgres_database_url: str,
) -> None:
    atlas = _register(object_registry, tenant, "Atlas", "posting-atlas")
    valid_reference = SourceReferenceInput(
        source_instance_id=SourceInstanceId("jira"), namespace="project-id", value="ATLAS"
    )
    object_registry.add_source_reference(
        AddSourceReferenceRequest(
            tenant_id=tenant,
            object_id=atlas.object.object_id,
            source_reference=valid_reference,
        ),
        "posting-atlas-reference",
    )
    evidence = _commit_evidence(evidence_ledger, tenant, "Atlas is blocked.", "posting")
    principal = _principal(tenant)
    initial_request = _binding_request(evidence, "Atlas", principal)
    initial = object_registry.bind(initial_request, "posting-resolved")

    missing_reference = SourceReferenceInput(
        source_instance_id=SourceInstanceId("jira"), namespace="project-id", value="MISSING"
    )
    unresolved_request = _binding_request(
        evidence,
        "Atlas",
        principal,
        source_reference=missing_reference,
        expected=initial.binding.binding_id,
        resolver_version="source-ref-missing-v1",
    )
    unresolved = object_registry.bind(unresolved_request, "posting-unresolved")
    assert unresolved.binding.resolution_kind == ResolutionKind.UNRESOLVED

    restored_request = _binding_request(
        evidence,
        "Atlas",
        principal,
        source_reference=valid_reference,
        expected=unresolved.binding.binding_id,
        resolver_version="source-ref-v1",
    )
    restored = object_registry.bind(restored_request, "posting-restored")
    replay = object_registry.bind(restored_request, "posting-restored")
    assert replay == restored

    with psycopg.connect(postgres_database_url) as connection:
        postings = connection.execute(
            """
            SELECT binding_id, object_id, valid_from_binding_sequence,
                   valid_until_binding_sequence
            FROM objects.evidence_object_postings
            WHERE tenant_id = %s AND evidence_id = %s
            ORDER BY valid_from_binding_sequence
            """,
            (str(tenant), str(evidence.evidence_id)),
        ).fetchall()
    assert postings == [
        (initial.binding.binding_id, str(atlas.object.object_id), 1, 2),
        (restored.binding.binding_id, str(atlas.object.object_id), 3, None),
    ]


def test_binding_requires_visible_evidence_and_exact_span(
    object_registry: ObjectRegistry,
    evidence_ledger: EvidenceLedger,
    tenant: TenantId,
) -> None:
    evidence = _commit_evidence(
        evidence_ledger,
        tenant,
        "Atlas is restricted.",
        "restricted",
        compartments=frozenset({"legal"}),
    )
    without_access = _principal(tenant)
    with pytest.raises(EvidenceNotAccessible):
        object_registry.bind(_binding_request(evidence, "Atlas", without_access), "restricted-bind")

    legal = _principal(tenant, "legal")
    bad = BindEvidenceRequest(
        tenant_id=tenant,
        evidence_id=evidence.evidence_id,
        mention=Mention(text="Atlas", start=1, end=6),
        resolver_version="exact-v1",
        principal=legal,
    )
    with pytest.raises(EvidenceMentionMismatch):
        object_registry.bind(bad, "bad-span")
    with pytest.raises(ValidationError, match="must match"):
        BindEvidenceRequest(
            tenant_id=tenant,
            evidence_id=evidence.evidence_id,
            mention=Mention(text="Atlas", start=0, end=5),
            resolver_version="exact-v1",
            principal=_principal(TenantId("other")),
        )


def test_generated_meaning_grounding_does_not_inherit_unmentioned_objects(
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    maya = _register(object_registry, tenant, "Maya", "ground-maya", kind=ObjectKind.PERSON)
    ravi = _register(object_registry, tenant, "Ravi", "ground-ravi", kind=ObjectKind.PERSON)
    atlas = _register(object_registry, tenant, "Atlas", "ground-atlas")
    handles = tuple(
        RunHandle(kind=HandleKind.OBJECT, token=str(item.object.object_id))
        for item in (maya, ravi, atlas)
    )
    grounded = object_registry.ground(tenant, "Ravi owns Atlas.", handles)
    grounded_ids = {
        handle.token for resolution in grounded.resolutions for handle in resolution.object_handles
    }
    assert str(ravi.object.object_id) in grounded_ids
    assert str(atlas.object.object_id) in grounded_ids
    assert str(maya.object.object_id) not in grounded_ids
    assert grounded.is_complete

    pronoun = object_registry.ground(tenant, "She is blocked.", handles)
    assert len(pronoun.resolutions) == 1
    assert pronoun.resolutions[0].kind == ResolutionKind.UNRESOLVED
    assert not pronoun.is_complete


def test_concurrent_identical_binding_creates_one_current_decision(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    evidence_ledger: EvidenceLedger,
    instant: datetime,
    tenant: TenantId,
    postgres_database_url: str,
) -> None:
    registry = ObjectRegistry(connection_factory, evidence_ledger, clock=FrozenClock(instant))
    _register(registry, tenant, "Atlas", "concurrent-binding-object")
    evidence = _commit_evidence(evidence_ledger, tenant, "Atlas changed.", "concurrent-bind")
    request = _binding_request(evidence, "Atlas", _principal(tenant))
    barrier = Barrier(2)

    def bind(index: int):  # type: ignore[no-untyped-def]
        barrier.wait()
        return registry.bind(request, f"concurrent-binding-{index}")

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = tuple(executor.map(bind, (1, 2)))
    assert {item.disposition for item in results} == {
        BindingDisposition.CREATED,
        BindingDisposition.UNCHANGED,
    }
    assert results[0].binding.binding_id == results[1].binding.binding_id
    with psycopg.connect(postgres_database_url) as connection:
        assert _count(connection, "objects.evidence_binding_decisions") == 1
        assert _count(connection, "objects.current_evidence_bindings") == 1


def test_object_outbox_lease_recovery(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    evidence_ledger: EvidenceLedger,
    instant: datetime,
    tenant: TenantId,
) -> None:
    first = ObjectRegistry(connection_factory, evidence_ledger, clock=FrozenClock(instant))
    _register(first, tenant, "Atlas", "outbox-object")
    claimed = first.claim_outbox(tenant, "worker-1", 10, instant + timedelta(minutes=1))
    assert len(claimed) == 1 and claimed[0].attempts == 1
    assert first.claim_outbox(tenant, "worker-2", 10, instant + timedelta(minutes=1)) == ()

    later = instant + timedelta(minutes=2)
    recovered_registry = ObjectRegistry(
        connection_factory, evidence_ledger, clock=FrozenClock(later)
    )
    recovered = recovered_registry.claim_outbox(
        tenant, "worker-2", 10, later + timedelta(minutes=1)
    )
    assert len(recovered) == 1 and recovered[0].attempts == 2
    recovered_registry.acknowledge_outbox(tenant, recovered[0].event_id, "worker-2")


def _count(connection: Connection[tuple[object, ...]], table: str) -> int:
    row = connection.execute(f"SELECT count(*) FROM {table}").fetchone()
    assert row is not None
    return int(row[0])
