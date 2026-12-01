from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import ClassVar, cast

import pytest
from psycopg import Connection
from pydantic import SecretStr

from fyralis.app import source_activation_ashby as activation
from fyralis.app.source_activation_ashby import (
    AshbyActivationBindingProviderV1,
    PersistedAshbyRawNormalizerV1,
)
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_native_runner import GovernedNativeAcquisitionRunnerV1
from fyralis.connectors.ashby import AshbyAuthorityV1, AshbyError, decode_jobs_page
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    NormalizationOutputKindV1,
    PostgresAcquisitionState,
    RawCustodyError,
    RawDeliveryV1,
    deserialize_raw_capture_message_v3,
)
from fyralis.ingestion import ProducerVersionsV1
from tests.connectors.test_ashby_native import RAW, authority

NOW = datetime(2026, 11, 8, 12, tzinfo=UTC)


def _authority() -> AshbyAuthorityV1:
    return authority(enabled=True)


def _lifecycle(value: AshbyAuthorityV1) -> SourceConnectionLifecycleV1:
    lifecycle = SourceConnectionLifecycleV1(
        connector_installation_id=value.connector_installation_id,
        installation_generation=value.installation_generation,
        canary_item_limit=1,
    )
    lifecycle.record_authorization_ready(
        installation_generation=value.installation_generation,
        secret_reference=SourceSecretReferenceV1(secret_id=value.credential_reference),
    )
    lifecycle.record_authority_verified(
        installation_generation=value.installation_generation,
        authority_reference=f"organization:{value.organization_id}",
    )
    lifecycle.record_scope_selected(
        installation_generation=value.installation_generation,
        scope_ids=("jobs:read",),
    )
    lifecycle.record_bounded_canary_passed(
        installation_generation=value.installation_generation, item_count=1
    )
    lifecycle.record_ready(installation_generation=value.installation_generation)
    lifecycle.activate(installation_generation=value.installation_generation)
    return lifecycle


class Client:
    calls: ClassVar[int] = 0

    def __init__(self, value: AshbyAuthorityV1, _credential: object) -> None:
        self.authority = value

    def jobs_page(self, position):  # type: ignore[no-untyped-def]
        type(self).calls += 1
        return decode_jobs_page(self.authority, position, RAW)


@pytest.mark.postgres
def test_jobs_cycle_normalizes_and_restart_reuses_raw_custody(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(activation, "AshbyClientV1", Client)
    Client.calls = 0
    value = _authority()
    lifecycle = _lifecycle(value)
    state = PostgresAcquisitionState(connection_factory)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker(fail_publishes=True)
    provider = AshbyActivationBindingProviderV1(
        state=state,
        load_enabled=lambda: value,
        load_lifecycle=lambda _value: lifecycle,
        resolve_credential=lambda _reference: SecretStr("ashby-key"),
        objects=objects,
        reader=objects,
        broker=broker,
        owner_id="ashby-worker",
        now=lambda: NOW,
    )
    runner = cast(GovernedNativeAcquisitionRunnerV1, provider()[0].runner)

    with pytest.raises(RawCustodyError):
        runner.process_once(on_initial_backfill_complete=lambda: None)
    assert Client.calls == 1
    broker.fail_publishes = False
    completed: list[bool] = []
    runner.process_once(on_initial_backfill_complete=lambda: completed.append(True))

    assert Client.calls == 1
    assert completed == [True]
    assert objects.write_count == broker.publish_count == 1
    message = deserialize_raw_capture_message_v3(broker.messages[0])
    outputs = PersistedAshbyRawNormalizerV1(
        state=state,
        load_authority=lambda: value,
        producer_versions=ProducerVersionsV1(
            connector_version="ashby-native-v1",
            parser_version="ashby-job-v1",
            normalizer_version="ashby-envelope-v1",
        ),
    )(
        message,
        objects.read(message.object_key),
        RawDeliveryV1(
            stream_name=message.stream_name,
            partition=0,
            offset=0,
            message=broker.messages[0],
        ),
    )
    assert outputs
    assert all(item.kind is NormalizationOutputKindV1.NORMALIZED_ENVELOPE for item in outputs)


def test_provider_rejects_reviewed_scope_drift() -> None:
    value = _authority()
    lifecycle = _lifecycle(value)
    changed = value.model_copy(update={"organization_id": "other"})
    provider = AshbyActivationBindingProviderV1(
        state=cast(PostgresAcquisitionState, object()),
        load_enabled=lambda: changed,
        load_lifecycle=lambda _value: lifecycle,
        resolve_credential=lambda _reference: SecretStr("ashby-key"),
        objects=InMemoryRawObjectStore(),
        reader=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
        owner_id="ashby-worker",
        now=lambda: NOW,
    )
    with pytest.raises(AshbyError, match="reviewed lifecycle authority"):
        provider()
