from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import cast

import pytest
from psycopg import Connection
from pydantic import SecretStr

from fyralis.app.miro_ingestion_capability import PersistedMiroRawNormalizerV2
from fyralis.app.miro_runtime_checkpoint import PostgresMiroCheckpointStore
from fyralis.app.source_activation_miro import (
    MiroActivationBindingProviderV1,
    MiroNativeAcquisitionRunnerV1,
)
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.miro import (
    MiroCheckpointV1,
    MiroInstallationV1,
    MiroReadOnlyClientV1,
    MiroRejected,
    authority_digest,
)
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    RawCaptureMessageV3,
    RawDeliveryV1,
)
from fyralis.foundation import SourceInstanceId, TenantId

NOW = datetime(2026, 11, 8, tzinfo=UTC)
CONTEXT = (
    b'{"type":"token","team":{"id":"team-a"},"user":{"id":"admin-a"},'
    b'"scopes":["boards:read"]}'
)
BOARD = {
    "id": "board-a", "name": "Planning", "team": {"id": "team-a"},
    "modifiedAt": NOW.isoformat(),
}


def _raw(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def _artifact(*, enabled: bool = True) -> MiroInstallationV1:
    return MiroInstallationV1(
        tenant_id=TenantId("tenant-a"),
        source_instance_id=SourceInstanceId("miro:team-a"),
        connector_installation_id="miro-team-a",
        installation_generation=3,
        team_id="team-a",
        user_id="admin-a",
        credential_reference="secret-ref:miro/token",
        selected_board_ids=("board-a",),
        required_compartments=frozenset({"company"}),
        enabled=enabled,
        maximum_pages=1000 if enabled else 10,
        page_size=10,
    )


def _lifecycle() -> SourceConnectionLifecycleV1:
    value = SourceConnectionLifecycleV1(
        connector_installation_id="miro-team-a",
        installation_generation=3,
        canary_item_limit=10,
    )
    value.record_authorization_ready(
        installation_generation=3,
        secret_reference=SourceSecretReferenceV1(secret_id="secret://miro/a"),
    )
    value.record_authority_verified(
        installation_generation=3,
        authority_reference="team:team-a:user:admin-a",
    )
    value.record_scope_selected(
        installation_generation=3, scope_ids=("board:board-a",)
    )
    value.record_bounded_canary_passed(installation_generation=3, item_count=4)
    value.record_ready(installation_generation=3)
    value.activate(installation_generation=3)
    return value


@pytest.mark.postgres
def test_provider_reloads_exact_approved_generation_after_restart(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    artifact = _artifact()
    provider = MiroActivationBindingProviderV1(
        connect=connection_factory,
        load_enabled=lambda: artifact,
        load_lifecycle=lambda _artifact: _lifecycle(),
        resolve_credential=lambda: SourceRuntimeCredentialV1(
            secret=SecretStr("miro-access")
        ),
        refresh_credential=None,
        objects=InMemoryRawObjectStore(),
        reader=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
        run_id="production",
        now=lambda: NOW,
    )

    first = provider()[0]
    assert provider()[0].runner is first.runner
    restarted = MiroActivationBindingProviderV1(
        connect=connection_factory,
        load_enabled=lambda: artifact,
        load_lifecycle=lambda _artifact: _lifecycle(),
        resolve_credential=lambda: SourceRuntimeCredentialV1(
            secret=SecretStr("miro-access")
        ),
        refresh_credential=None,
        objects=InMemoryRawObjectStore(),
        reader=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
        run_id="production",
        now=lambda: NOW + timedelta(minutes=1),
    )
    runner = cast(MiroNativeAcquisitionRunnerV1, restarted()[0].runner)
    assert runner.store.current("production").captured_at == NOW

    changed = artifact.model_copy(update={"selected_board_ids": ("board-other",)})
    with pytest.raises(MiroRejected, match="reviewed lifecycle authority"):
        MiroActivationBindingProviderV1(
            connect=connection_factory,
            load_enabled=lambda: changed,
            load_lifecycle=lambda _artifact: _lifecycle(),
            resolve_credential=lambda: SourceRuntimeCredentialV1(
                secret=SecretStr("miro-access")
            ),
            refresh_credential=None,
            objects=InMemoryRawObjectStore(),
            reader=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
            run_id="other",
            now=lambda: NOW,
        )()


class Client:
    def __init__(self, authority: MiroInstallationV1) -> None:
        self.authority_digest = authority_digest(authority)
        self.responses = [
            CONTEXT,
            _raw({"data": [BOARD], "total": 1, "size": 1, "offset": 0, "limit": 10}),
            _raw(BOARD),
            _raw({"data": [], "size": 0, "limit": 10}),
            CONTEXT,
        ]
        self.calls: list[MiroCheckpointV1] = []

    def read(self, checkpoint: MiroCheckpointV1) -> bytes:
        self.calls.append(checkpoint)
        return self.responses.pop(0)


@pytest.mark.postgres
def test_runner_finishes_initial_cycle_and_starts_bounded_live_reconciliation(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    authority = _artifact()
    clock = [NOW]
    store = PostgresMiroCheckpointStore(
        connection_factory, authority, now=lambda: clock[0]
    )
    initial = store.initialize(
        MiroCheckpointV1(
            authority_digest=authority_digest(authority),
            run_id="production",
            captured_at=NOW,
        )
    )
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    client = Client(authority)
    runner = MiroNativeAcquisitionRunnerV1(
        authority=authority,
        store=store,
        client=cast(MiroReadOnlyClientV1, client),
        objects=objects,
        reader=objects,
        broker=broker,
        current_authority=lambda: authority,
        run_id="production",
        now=lambda: clock[0],
    )
    completed: list[bool] = []
    for _ in range(4):
        runner.process_once(
            on_initial_backfill_complete=lambda: completed.append(True)
        )
    assert completed == [True]
    assert store.current("production").kind == "done"
    assert initial.captured_at == NOW
    message = RawCaptureMessageV3.model_validate_json(broker.messages[2], strict=True)
    outputs = PersistedMiroRawNormalizerV2(
        connect=connection_factory, load_authority=lambda: authority
    )(
        message,
        objects.read(message.object_key),
        RawDeliveryV1(
            stream_name=message.stream_name,
            partition=0,
            offset=2,
            message=broker.messages[2],
        ),
    )
    assert [output.kind.value for output in outputs] == [
        "normalized_envelope",
        "control",
    ]

    clock[0] = NOW + timedelta(minutes=4)
    runner.process_once(on_initial_backfill_complete=lambda: completed.append(True))
    assert len(client.calls) == 4
    clock[0] = NOW + timedelta(minutes=5)
    runner.process_once(on_initial_backfill_complete=lambda: completed.append(True))
    assert len(client.calls) == 5
    assert client.calls[-1].kind == "context"
