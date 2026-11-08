from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from psycopg import Connection

from fyralis.app.miro_runtime_checkpoint import (
    MiroCheckpointConflict,
    PostgresMiroCheckpointStore,
)
from fyralis.connectors.miro import (
    MiroCheckpointV1,
    MiroInstallationV1,
    authority_digest,
    miro_checkpoint_resource_id_v1,
)
from fyralis.connectors.runtime import RawCaptureMessageV3
from fyralis.foundation import SourceInstanceId, TenantId

NOW = datetime(2026, 11, 8, tzinfo=UTC)


def _authority(*, generation: int = 3) -> MiroInstallationV1:
    return MiroInstallationV1(
        tenant_id=TenantId("tenant-a"),
        source_instance_id=SourceInstanceId("miro:team-a"),
        connector_installation_id="miro-team-a",
        installation_generation=generation,
        team_id="team-a",
        user_id="admin-a",
        credential_reference="secret-ref:miro/token",
        selected_board_ids=("board-a",),
        required_compartments=frozenset({"company"}),
        enabled=True,
        maximum_pages=1000,
    )


@pytest.mark.postgres
def test_checkpoint_restart_and_capture_lookup_are_exact(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    authority = _authority()
    initial = MiroCheckpointV1(
        authority_digest=authority_digest(authority),
        run_id="live-20261108",
        captured_at=NOW,
    )
    successor = initial.model_copy(update={"kind": "discovery", "page_number": 1})
    store = PostgresMiroCheckpointStore(
        connection_factory, authority, now=lambda: NOW
    )

    assert store.initialize(initial) == initial
    store.advance(initial, successor)
    restarted = PostgresMiroCheckpointStore(
        connection_factory, authority, now=lambda: NOW
    )
    assert restarted.current(initial.run_id) == successor

    resource_id = miro_checkpoint_resource_id_v1(initial)
    message = RawCaptureMessageV3(
        schema_version="raw-capture-message-v3",
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        capture_id=resource_id[:32],
        captured_at=NOW,
        ingress_kind="native_poll",
        resource_kind="miro_context",
        resource_id=resource_id,
        stream_name="fyralis.v1.raw.miro",
        object_key="raw/v3/" + "a" * 64,
        object_content_digest="b" * 64,
        object_content_length=10,
    )
    assert restarted.checkpoint_for_message(message) == initial

    with pytest.raises(MiroCheckpointConflict, match="concurrently"):
        restarted.advance(initial, successor)
    with pytest.raises(MiroCheckpointConflict, match="authority digest"):
        PostgresMiroCheckpointStore(
            connection_factory, _authority(generation=4), now=lambda: NOW
        ).initialize(initial)

    done = successor.model_copy(update={"kind": "done", "page_number": 2})
    restarted.advance(successor, done)
    assert restarted.restart_if_due(
        initial.run_id, now=NOW + timedelta(minutes=4)
    ) == done
    next_run = restarted.restart_if_due(
        initial.run_id, now=NOW + timedelta(minutes=5)
    )
    assert next_run.kind == "context"
    assert next_run.captured_at == NOW + timedelta(minutes=5)
