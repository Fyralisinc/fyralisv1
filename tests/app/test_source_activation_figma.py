from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import ClassVar, cast

import pytest
from psycopg import Connection
from pydantic import SecretStr

from fyralis.app import source_activation_figma as activation
from fyralis.app.source_activation_figma import (
    FigmaActivationBindingProviderV1,
    PersistedFigmaRawNormalizerV1,
)
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_native_runner import GovernedNativeAcquisitionRunnerV1
from fyralis.connectors.figma import FigmaAuthorityV1, FigmaError, decode_page
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    PostgresAcquisitionState,
    RawCustodyError,
    RawDeliveryV1,
    deserialize_raw_capture_message_v3,
)
from fyralis.ingestion import ProducerVersionsV1
from tests.connectors.test_figma_native import FILE, PROJECT, authority

NOW = datetime(2026, 11, 8, 8, tzinfo=UTC)


def _authority() -> FigmaAuthorityV1:
    return authority(
        enabled=True,
        file_keys=(),
        project_ids=("Folder",),
        selected_scopes=("file_content:read", "folders:read"),
    )


def _lifecycle(value: FigmaAuthorityV1) -> SourceConnectionLifecycleV1:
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
        scope_ids=tuple(
            sorted(
                [f"file:{item}" for item in value.file_keys]
                + [f"project:{item}" for item in value.project_ids]
            )
        ),
    )
    lifecycle.record_bounded_canary_passed(
        installation_generation=value.installation_generation, item_count=1
    )
    lifecycle.record_ready(installation_generation=value.installation_generation)
    lifecycle.activate(installation_generation=value.installation_generation)
    return lifecycle


class Client:
    calls: ClassVar[list[tuple[str, str]]] = []

    def __init__(self, value: FigmaAuthorityV1, _credential: object) -> None:
        self.authority = value

    def read(self, read, *, project_inventory=None, inventory_custody=None):  # type: ignore[no-untyped-def]
        del inventory_custody
        self.calls.append((read.kind, read.resource_id))
        raw = PROJECT if read.kind == "project" else FILE
        return decode_page(
            self.authority,
            read,
            raw,
            project_inventory=project_inventory,
        )


@pytest.mark.postgres
def test_project_inventory_registers_files_and_normalizes_exact_persisted_context(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(activation, "FigmaClientV1", Client)
    Client.calls = []
    value = _authority()
    lifecycle = _lifecycle(value)
    state = PostgresAcquisitionState(connection_factory)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    provider = FigmaActivationBindingProviderV1(
        state=state,
        load_enabled=lambda: value,
        load_lifecycle=lambda _value: lifecycle,
        resolve_credential=lambda _reference: SecretStr("figma-token"),
        objects=objects,
        reader=objects,
        broker=broker,
        owner_id="figma-worker",
        now=lambda: NOW,
    )
    runner = cast(GovernedNativeAcquisitionRunnerV1, provider()[0].runner)
    completed: list[bool] = []

    runner.process_once(on_initial_backfill_complete=lambda: completed.append(True))
    assert completed == []
    resources = state.registered_resources(value.acquisition_installation())
    assert [item.resource_id for item in resources] == [
        "Discovered",
        "Folder",
    ]

    runner.process_once(on_initial_backfill_complete=lambda: completed.append(True))
    assert completed == [True]
    assert Client.calls == [("project", "Folder"), ("file", "Discovered")]
    assert len(broker.messages) == 2

    normalizer = PersistedFigmaRawNormalizerV1(
        state=state,
        reader=objects,
        load_authority=lambda: value,
        producer_versions=ProducerVersionsV1(
            connector_version="figma-native-v1",
            parser_version="figma-rest-file-v1",
            normalizer_version="figma-file-snapshot-v1",
        ),
    )
    outputs: list[NormalizationOutputV1] = []
    for offset, raw_message in enumerate(broker.messages):
        message = deserialize_raw_capture_message_v3(raw_message)
        outputs.extend(
            normalizer(
                message,
                objects.read(message.object_key),
                RawDeliveryV1(
                    stream_name=message.stream_name,
                    partition=0,
                    offset=offset,
                    message=raw_message,
                ),
            )
        )
    assert [item.kind for item in outputs] == [
        NormalizationOutputKindV1.CONTROL,
        NormalizationOutputKindV1.NORMALIZED_ENVELOPE,
    ]

    duplicate_message = deserialize_raw_capture_message_v3(broker.messages[1])
    duplicate = normalizer(
        duplicate_message,
        objects.read(duplicate_message.object_key),
        RawDeliveryV1(
            stream_name=duplicate_message.stream_name,
            partition=0,
            offset=1,
            message=broker.messages[1],
        ),
    )
    assert duplicate == (outputs[1],)


@pytest.mark.postgres
def test_prepared_capture_restarts_from_raw_custody_without_second_provider_read(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(activation, "FigmaClientV1", Client)
    Client.calls = []
    value = authority(enabled=True)
    lifecycle = _lifecycle(value)
    state = PostgresAcquisitionState(connection_factory)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker(fail_publishes=True)
    provider = FigmaActivationBindingProviderV1(
        state=state,
        load_enabled=lambda: value,
        load_lifecycle=lambda _value: lifecycle,
        resolve_credential=lambda _reference: SecretStr("figma-token"),
        objects=objects,
        reader=objects,
        broker=broker,
        owner_id="figma-worker",
        now=lambda: NOW,
    )
    runner = cast(GovernedNativeAcquisitionRunnerV1, provider()[0].runner)

    with pytest.raises(RawCustodyError):
        runner.process_once(on_initial_backfill_complete=lambda: None)
    assert Client.calls == [("file", "Selected")]
    broker.fail_publishes = False

    runner.process_once(on_initial_backfill_complete=lambda: None)
    assert Client.calls == [("file", "Selected")]
    assert objects.write_count == broker.publish_count == 1


def test_provider_rejects_scope_drift() -> None:
    value = _authority()
    lifecycle = _lifecycle(value)
    changed = value.model_copy(update={"project_ids": ("Other",)})
    provider = FigmaActivationBindingProviderV1(
        state=cast(PostgresAcquisitionState, object()),
        load_enabled=lambda: changed,
        load_lifecycle=lambda _value: lifecycle,
        resolve_credential=lambda _reference: SecretStr("figma-token"),
        objects=InMemoryRawObjectStore(),
        reader=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
        owner_id="figma-worker",
        now=lambda: NOW,
    )
    with pytest.raises(FigmaError, match="reviewed lifecycle authority"):
        provider()
