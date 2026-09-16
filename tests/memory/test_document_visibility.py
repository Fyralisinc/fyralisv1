from collections.abc import Callable
from datetime import UTC, datetime

from psycopg import Connection

from fyralis.connectors import normalize_document
from fyralis.foundation import FrozenClock, SourceInstanceId, TenantId
from fyralis.memory import MemoryLedger
from fyralis.objects import ObjectRegistry
from tests.retrieval.conftest import bind_objects, register_object, remember
from tests.support.retrieval_document_retrieval import _entitlement as document_entitlement
from tests.support.retrieval_document_retrieval import _ledger as document_ledger
from tests.support.retrieval_document_retrieval import _occurrence as document_occurrence
from tests.support.retrieval_document_retrieval import _principal as document_principal


def test_proposition_disappears_when_current_document_basis_is_revoked(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    evidence = document_ledger(connection_factory, tenant)
    receipt = evidence.append_document_revision(
        normalize_document(document_occurrence(tenant, document_entitlement("reader"))),
        "memory-document-r1",
    )
    viewer = document_principal(tenant, "reader")
    objects = ObjectRegistry(connection_factory, evidence, clock=FrozenClock(instant))
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    quasar = register_object(objects, tenant, "Quasar", "memory-document-quasar")
    section = receipt.inserted_evidence[0]
    bind_objects(objects, section, (quasar,), viewer)
    remembered = remember(
        memory,
        objects,
        tenant,
        viewer,
        meaning="The Quasar operating budget is forty two million dollars.",
        objects=(quasar,),
        evidence=(section,),
        run="remember-document-quasar",
    )
    proposition_id = remembered.created_proposition_ids[0]
    assert memory.get(tenant, proposition_id, viewer) is not None

    evidence.append_document_entitlement(
        tenant,
        SourceInstanceId("knowledge-docs"),
        "annual-plan",
        document_entitlement(
            "other-reader",
            observed_at=datetime(2026, 8, 13, tzinfo=UTC),
        ),
        "memory-document-acl-2",
    )

    assert memory.get(tenant, proposition_id, viewer) is None
    assert memory.current(tenant, viewer) == ()
