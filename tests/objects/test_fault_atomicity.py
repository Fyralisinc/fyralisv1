from collections.abc import Callable
from datetime import datetime

import psycopg
import pytest
from psycopg import Connection

from fyralis.evidence import EvidenceLedger, RevisionCapability
from fyralis.foundation import (
    FrozenClock,
    PrincipalContext,
    PrincipalId,
    SourceInstanceId,
    TenantId,
)
from fyralis.objects import (
    AddAliasRequest,
    BindEvidenceRequest,
    Mention,
    MergeObjectsRequest,
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
    SourceReferenceInput,
)
from tests.evidence.conftest import candidate, source_descriptor


class InjectedObjectFailure(RuntimeError):
    pass


class FailAt:
    def __init__(self, point: str) -> None:
        self.point = point

    def hit(self, point: str) -> None:
        if point == self.point:
            raise InjectedObjectFailure(point)


def _registry(
    factory: Callable[[], Connection[tuple[object, ...]]],
    evidence: EvidenceLedger,
    instant: datetime,
    fault: str | None = None,
) -> ObjectRegistry:
    return ObjectRegistry(
        factory,
        evidence,
        clock=FrozenClock(instant),
        fault_injector=None if fault is None else FailAt(fault),
    )


def _principal(tenant: TenantId) -> PrincipalContext:
    return PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("fault-test"),
        policy_version=1,
    )


@pytest.mark.parametrize(
    "fault_point",
    [
        "after_object_registry_version",
        "after_object_insert",
        "after_object_source_reference_insert",
        "after_object_outbox_insert",
        "after_object_receipt_insert",
    ],
)
def test_registration_rolls_back_every_multirow_write(
    fault_point: str,
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    evidence_ledger: EvidenceLedger,
    instant: datetime,
    tenant: TenantId,
    postgres_database_url: str,
) -> None:
    request = RegisterObjectRequest(
        tenant_id=tenant,
        kind=ObjectKind.PROJECT,
        canonical_name="Atlas",
        source_reference=SourceReferenceInput(
            source_instance_id=SourceInstanceId("jira"),
            namespace="project-id",
            value="A-1",
        ),
    )
    failing = _registry(connection_factory, evidence_ledger, instant, fault_point)
    with pytest.raises(InjectedObjectFailure, match=fault_point):
        failing.register(request, "register-fault")

    with psycopg.connect(postgres_database_url) as connection:
        for table in (
            "objects.registry_versions",
            "objects.objects",
            "objects.object_source_refs",
            "objects.object_outbox",
            "objects.object_command_receipts",
        ):
            assert _count(connection, table) == 0

    recovered = _registry(connection_factory, evidence_ledger, instant).register(
        request, "register-fault"
    )
    assert recovered.object_registry_version == 1


@pytest.mark.parametrize(
    "fault_point",
    [
        "after_object_registry_version",
        "after_object_alias_insert",
        "after_object_version_update",
        "after_object_outbox_insert",
        "after_object_receipt_insert",
    ],
)
def test_alias_mutation_rolls_back_version_alias_event_and_receipt(
    fault_point: str,
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    evidence_ledger: EvidenceLedger,
    instant: datetime,
    tenant: TenantId,
    postgres_database_url: str,
) -> None:
    clean = _registry(connection_factory, evidence_ledger, instant)
    created = clean.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PROJECT,
            canonical_name="Atlas Project",
        ),
        "alias-object",
    )
    request = AddAliasRequest(
        tenant_id=tenant,
        object_id=created.object.object_id,
        alias="Atlas",
    )
    failing = _registry(connection_factory, evidence_ledger, instant, fault_point)
    with pytest.raises(InjectedObjectFailure, match=fault_point):
        failing.add_alias(request, "alias-fault")

    with psycopg.connect(postgres_database_url) as connection:
        assert _count(connection, "objects.object_aliases") == 0
        assert _count(connection, "objects.object_outbox") == 1
        assert _count(connection, "objects.object_command_receipts") == 1
        version = connection.execute(
            "SELECT last_object_version FROM objects.registry_versions WHERE tenant_id = %s",
            (str(tenant),),
        ).fetchone()
        object_version = connection.execute(
            "SELECT object_version FROM objects.objects WHERE tenant_id = %s",
            (str(tenant),),
        ).fetchone()
        assert version == (1,)
        assert object_version == (1,)

    recovered = clean.add_alias(request, "alias-fault")
    assert recovered.object_registry_version == 2
    assert recovered.object.aliases == ("Atlas",)


@pytest.mark.parametrize(
    "fault_point",
    [
        "after_binding_sequence",
        "after_binding_decision_insert",
        "after_binding_objects_insert",
        "after_evidence_object_postings_close",
        "after_evidence_object_postings_insert",
        "after_current_binding_update",
        "after_object_outbox_insert",
        "after_object_receipt_insert",
    ],
)
def test_binding_rolls_back_sequence_decision_current_event_and_receipt(
    fault_point: str,
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    evidence_ledger: EvidenceLedger,
    instant: datetime,
    tenant: TenantId,
    postgres_database_url: str,
) -> None:
    clean = _registry(connection_factory, evidence_ledger, instant)
    clean.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PROJECT,
            canonical_name="Atlas",
        ),
        "binding-object",
    )
    evidence_ledger.register_source(
        source_descriptor(
            tenant,
            "binding-fault-source",
            RevisionCapability.IMMUTABLE_EVENT,
        )
    )
    evidence = evidence_ledger.append(
        candidate(
            tenant,
            "binding-fault-source",
            "item",
            "r1",
            content="Atlas is blocked.",
        ),
        "binding-fault-evidence",
    ).evidence
    request = BindEvidenceRequest(
        tenant_id=tenant,
        evidence_id=evidence.evidence_id,
        mention=Mention(text="Atlas", start=0, end=5),
        resolver_version="exact-v1",
        principal=_principal(tenant),
    )
    failing = _registry(connection_factory, evidence_ledger, instant, fault_point)
    with pytest.raises(InjectedObjectFailure, match=fault_point):
        failing.bind(request, "binding-fault")

    with psycopg.connect(postgres_database_url) as connection:
        assert _count(connection, "objects.binding_sequences") == 0
        assert _count(connection, "objects.evidence_binding_decisions") == 0
        assert _count(connection, "objects.evidence_binding_objects") == 0
        assert _count(connection, "objects.evidence_object_postings") == 0
        assert _count(connection, "objects.current_evidence_bindings") == 0
        assert _count(connection, "objects.object_outbox") == 1
        assert _count(connection, "objects.object_command_receipts") == 1

    recovered = clean.bind(request, "binding-fault")
    assert recovered.binding.binding_sequence == 1
    assert recovered.binding.object_ids


@pytest.mark.parametrize(
    "fault_point",
    [
        "after_object_registry_version",
        "after_object_merge_insert",
        "after_object_version_update",
        "after_object_outbox_insert",
        "after_object_receipt_insert",
    ],
)
def test_merge_rolls_back_lineage_versions_event_and_receipt(
    fault_point: str,
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    evidence_ledger: EvidenceLedger,
    instant: datetime,
    tenant: TenantId,
    postgres_database_url: str,
) -> None:
    clean = _registry(connection_factory, evidence_ledger, instant)
    source = clean.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PROJECT,
            canonical_name="Atlas Legacy",
        ),
        "merge-fault-source",
    ).object
    target = clean.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PROJECT,
            canonical_name="Atlas",
        ),
        "merge-fault-target",
    ).object
    request = MergeObjectsRequest(
        tenant_id=tenant,
        source_object_id=source.object_id,
        target_object_id=target.object_id,
        expected_object_registry_version=2,
    )
    failing = _registry(connection_factory, evidence_ledger, instant, fault_point)
    with pytest.raises(InjectedObjectFailure, match=fault_point):
        failing.merge(request, "merge-fault")

    with psycopg.connect(postgres_database_url) as connection:
        assert _count(connection, "objects.object_merges") == 0
        assert _count(connection, "objects.object_outbox") == 2
        assert _count(connection, "objects.object_command_receipts") == 2
        version = connection.execute(
            "SELECT last_object_version FROM objects.registry_versions WHERE tenant_id = %s",
            (str(tenant),),
        ).fetchone()
        object_versions = connection.execute(
            "SELECT object_version FROM objects.objects WHERE tenant_id = %s "
            "ORDER BY created_registry_version",
            (str(tenant),),
        ).fetchall()
        assert version == (2,)
        assert object_versions == [(1,), (2,)]

    recovered = clean.merge(request, "merge-fault")
    assert recovered.object_registry_version == 3


def _count(connection: Connection[tuple[object, ...]], table: str) -> int:
    row = connection.execute(f"SELECT count(*) FROM {table}").fetchone()
    assert row is not None
    return int(row[0])
