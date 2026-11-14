from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime
from typing import ClassVar, cast

import pytest
from psycopg import Connection
from pydantic import SecretStr

from fyralis.app import source_activation_hibob as activation
from fyralis.app.source_activation_hibob import (
    HiBobActivationBindingProviderV1,
    PersistedHiBobRawNormalizerV1,
)
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_native_runner import GovernedNativeAcquisitionRunnerV1
from fyralis.connectors.hibob import (
    HiBobInstallationV1,
    HiBobRejected,
    hibob_reviewed_scope_ids_v1,
)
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
from tests.connectors.test_hibob_native import METADATA, PEOPLE, authority

NOW = datetime(2026, 11, 8, 14, tzinfo=UTC)
SECRET_REFERENCE = "secret://kubernetes/fyralis/hibob-token/credential"


def _authority() -> HiBobInstallationV1:
    return authority(enabled=True)


def _lifecycle(
    value: HiBobInstallationV1, *, scope_ids: tuple[str, ...] | None = None
) -> SourceConnectionLifecycleV1:
    lifecycle = SourceConnectionLifecycleV1(
        connector_installation_id=value.connector_installation_id,
        installation_generation=value.installation_generation,
        canary_item_limit=2,
    )
    lifecycle.record_authorization_ready(
        installation_generation=value.installation_generation,
        secret_reference=SourceSecretReferenceV1(secret_id=SECRET_REFERENCE),
    )
    lifecycle.record_authority_verified(
        installation_generation=value.installation_generation,
        authority_reference=(
            f"company:{value.company_id}:service-user:{value.service_user_id}"
        ),
    )
    lifecycle.record_scope_selected(
        installation_generation=value.installation_generation,
        scope_ids=scope_ids or hibob_reviewed_scope_ids_v1(value),
    )
    lifecycle.record_bounded_canary_passed(
        installation_generation=value.installation_generation, item_count=2
    )
    lifecycle.record_ready(installation_generation=value.installation_generation)
    lifecycle.activate(installation_generation=value.installation_generation)
    return lifecycle


class Client:
    calls: ClassVar[list[tuple[str, ...]]] = []

    def __init__(self, value: HiBobInstallationV1, _token: object) -> None:
        self.value = value

    def metadata(self) -> bytes:
        type(self).calls.append(())
        return METADATA

    def people(self, _value: HiBobInstallationV1, ids: tuple[str, ...]) -> bytes:
        type(self).calls.append(ids)
        return json.dumps(
            {
                "employees": [
                    item
                    for item in json.loads(PEOPLE)["employees"]
                    if item["/root/id"]["value"] in ids
                ]
            }
        ).encode()


@pytest.mark.postgres
def test_metadata_first_cycle_restarts_people_from_custody_and_normalizes(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(activation, "HiBobReadOnlyClientV1", Client)
    Client.calls = []
    value = _authority()
    lifecycle = _lifecycle(value)
    state = PostgresAcquisitionState(connection_factory)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    provider = HiBobActivationBindingProviderV1(
        state=state,
        load_enabled=lambda: value,
        load_lifecycle=lambda _value: lifecycle,
        expected_secret_reference=SECRET_REFERENCE,
        resolve_credential=lambda _reference: SecretStr("hibob-token"),
        objects=objects,
        reader=objects,
        broker=broker,
        owner_id="hibob-worker",
        now=lambda: NOW,
    )
    runner = cast(GovernedNativeAcquisitionRunnerV1, provider()[0].runner)
    completed: list[bool] = []

    runner.process_once(on_initial_backfill_complete=lambda: completed.append(True))
    assert completed == []
    broker.fail_publishes = True
    with pytest.raises(RawCustodyError):
        runner.process_once(on_initial_backfill_complete=lambda: completed.append(True))
    assert Client.calls == [(), value.selected_employee_ids]
    broker.fail_publishes = False
    runner.process_once(on_initial_backfill_complete=lambda: completed.append(True))

    assert Client.calls == [(), value.selected_employee_ids]
    assert completed == [True]
    assert objects.write_count == broker.publish_count == 2
    normalizer = PersistedHiBobRawNormalizerV1(
        state=state,
        load_authority=lambda: value,
        producer_versions=ProducerVersionsV1(
            connector_version="hibob-native-v1",
            parser_version="hibob-profile-v1",
            normalizer_version="hibob-envelope-v1",
        ),
    )
    outputs = []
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
    assert outputs[0].kind is NormalizationOutputKindV1.CONTROL
    assert all(
        item.kind is NormalizationOutputKindV1.NORMALIZED_ENVELOPE
        for item in outputs[1:]
    )


def test_provider_rejects_reviewed_scope_drift() -> None:
    value = _authority()
    lifecycle = _lifecycle(value)
    changed = value.model_copy(update={"service_user_id": "other"})
    provider = HiBobActivationBindingProviderV1(
        state=cast(PostgresAcquisitionState, object()),
        load_enabled=lambda: changed,
        load_lifecycle=lambda _value: lifecycle,
        expected_secret_reference=SECRET_REFERENCE,
        resolve_credential=lambda _reference: SecretStr("hibob-token"),
        objects=InMemoryRawObjectStore(),
        reader=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
        owner_id="hibob-worker",
        now=lambda: NOW,
    )
    with pytest.raises(HiBobRejected, match="reviewed lifecycle authority"):
        provider()


def test_provider_rejects_superseded_per_employee_scope_contract() -> None:
    value = _authority()
    legacy_scopes = tuple(
        sorted(
            [f"employee:{item}" for item in value.selected_employee_ids]
            + [f"field:{item.id}" for item in value.selected_fields]
        )
    )
    lifecycle = _lifecycle(value, scope_ids=legacy_scopes)
    provider = HiBobActivationBindingProviderV1(
        state=cast(PostgresAcquisitionState, object()),
        load_enabled=lambda: value,
        load_lifecycle=lambda _value: lifecycle,
        expected_secret_reference=SECRET_REFERENCE,
        resolve_credential=lambda _reference: SecretStr("hibob-token"),
        objects=InMemoryRawObjectStore(),
        reader=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
        owner_id="hibob-worker",
        now=lambda: NOW,
    )
    with pytest.raises(HiBobRejected, match="reviewed lifecycle authority"):
        provider()
