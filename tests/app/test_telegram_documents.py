from __future__ import annotations

from collections.abc import Callable

import psycopg
from psycopg import Connection

from fyralis.app.telegram_documents import TelegramMessageProjectionService
from fyralis.connectors import adapt_telegram_message_v1
from fyralis.connectors.telegram import normalize_telegram_raw_page_v1
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId
from fyralis.objects import ObjectKind, ObjectRegistry
from tests.connectors.test_telegram_normalization import _bundle, _configuration


def test_projection_persists_and_grounds_dialog_and_topic_without_routes(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant,
) -> None:  # type: ignore[no-untyped-def]
    configuration = _configuration()
    adapted = adapt_telegram_message_v1(
        normalize_telegram_raw_page_v1(_bundle(), configuration),
        7002,
        configuration,
        revision_order=1,
    )
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    evidence.register_source(
        SourceDescriptor(
            tenant_id="tenant-synthetic",
            source_instance_id="telegram:synthetic",
            descriptor_version=1,
            source_type="telegram",
            semantic_role="source-grounded Telegram message occurrence",
            authority_notes="provider-free exact Telegram custody",
            freshness_notes="normalized message pending current access",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    objects = ObjectRegistry(connection_factory, evidence, clock=FrozenClock(instant))
    service = TelegramMessageProjectionService(evidence, objects)
    principal = PrincipalContext(
        tenant_id="tenant-synthetic",
        principal_id=PrincipalId(adapted.grounding_principal_id),
        policy_version=1,
    )

    first = service.project(adapted, principal=principal, command_id="telegram-message-r1")
    assert service.project(adapted, principal=principal, command_id="telegram-message-r1") == first
    assert first.dialog_object_kind is ObjectKind.OTHER
    assert first.topic_object_kind is ObjectKind.OTHER
    assert len(first.dialog_binding_ids) == first.document.section_count
    assert len(first.topic_binding_ids) == first.document.section_count

    with psycopg.connect(postgres_database_url) as connection:
        objects_rows = connection.execute(
            "SELECT canonical_name FROM objects.objects WHERE tenant_id=%s ORDER BY canonical_name",
            ("tenant-synthetic",),
        ).fetchall()
        routes = connection.execute(
            "SELECT count(*) FROM evidence.route_outbox WHERE tenant_id=%s",
            ("tenant-synthetic",),
        ).fetchone()
        readiness = connection.execute(
            "SELECT count(*) FROM evidence.route_readiness WHERE tenant_id=%s",
            ("tenant-synthetic",),
        ).fetchone()
    assert objects_rows == [("Telegram dialog -100103",), ("Telegram topic -100103/6900",)]
    assert routes == (0,)
    assert readiness == (0,)
