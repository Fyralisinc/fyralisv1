from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import ClassVar, cast

import pytest
from psycopg import Connection
from pydantic import SecretStr

from fyralis.app import source_activation_aws as activation
from fyralis.app.source_activation_aws import (
    AwsActivationBindingProviderV1,
    PersistedAwsRawNormalizerV1,
)
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_native_runner import GovernedNativeAcquisitionRunnerV1
from fyralis.connectors.aws import AwsBootstrapCredentialsV1, AwsInstallationV1, AwsRejected
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    NormalizationOutputKindV1,
    PostgresAcquisitionState,
    RawCustodyError,
    RawDeliveryV1,
    deserialize_raw_capture_message_v3,
)
from tests.connectors.test_aws_native import authority, page

NOW = datetime(2026, 11, 8, 16, tzinfo=UTC)
SECRET_REFERENCE = "secret://kubernetes/fyralis/aws-bootstrap/credential"


def _authority() -> AwsInstallationV1:
    return authority(enabled=True, installation_generation=2)


def _lifecycle(value: AwsInstallationV1) -> SourceConnectionLifecycleV1:
    lifecycle = SourceConnectionLifecycleV1(
        connector_installation_id=value.connector_installation_id,
        installation_generation=value.installation_generation,
        canary_item_limit=1,
    )
    lifecycle.record_authorization_ready(
        installation_generation=value.installation_generation,
        secret_reference=SourceSecretReferenceV1(secret_id=SECRET_REFERENCE),
    )
    lifecycle.record_authority_verified(
        installation_generation=value.installation_generation,
        authority_reference=f"account:{value.account_id}:role:{value.role_arn}",
    )
    lifecycle.record_scope_selected(
        installation_generation=value.installation_generation,
        scope_ids=tuple(
            sorted(
                [f"region:{item}" for item in value.selected_regions]
                + [f"type:{item}" for item in value.selected_resource_types]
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
    calls: ClassVar[int] = 0

    def read(self, region: str, token: str, capture: Callable[[bytes], None]) -> None:
        assert region == "us-east-1" and token == ""
        type(self).calls += 1
        capture(page())


@pytest.mark.postgres
def test_cycle_restarts_from_preparse_custody_and_normalizes(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        activation.AwsReadOnlyClientV1,
        "assume_role",
        lambda *_args, **_kwargs: Client(),
    )
    Client.calls = 0
    value = _authority()
    lifecycle = _lifecycle(value)
    state = PostgresAcquisitionState(connection_factory)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker(fail_publishes=True)
    provider = AwsActivationBindingProviderV1(
        state=state,
        load_enabled=lambda: value,
        load_lifecycle=lambda _value: lifecycle,
        expected_secret_reference=SECRET_REFERENCE,
        resolve_bootstrap=lambda _reference: AwsBootstrapCredentialsV1(
            external_id=SecretStr("external")
        ),
        sdk=cast(activation.AwsSdkPort, object()),
        objects=objects,
        reader=objects,
        broker=broker,
        owner_id="aws-worker",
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
    message = deserialize_raw_capture_message_v3(broker.messages[0])
    outputs = PersistedAwsRawNormalizerV1(
        state=state, load_authority=lambda: value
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
    assert {item.kind for item in outputs} == {
        NormalizationOutputKindV1.NORMALIZED_ENVELOPE,
        NormalizationOutputKindV1.CONTROL,
    }


def test_provider_rejects_reviewed_role_drift() -> None:
    value = _authority()
    lifecycle = _lifecycle(value)
    changed = value.model_copy(
        update={"role_arn": "arn:aws:iam::123456789012:role/other"}
    )
    provider = AwsActivationBindingProviderV1(
        state=cast(PostgresAcquisitionState, object()),
        load_enabled=lambda: changed,
        load_lifecycle=lambda _value: lifecycle,
        expected_secret_reference=SECRET_REFERENCE,
        resolve_bootstrap=lambda _reference: AwsBootstrapCredentialsV1(
            external_id=SecretStr("external")
        ),
        sdk=cast(activation.AwsSdkPort, object()),
        objects=InMemoryRawObjectStore(),
        reader=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
        owner_id="aws-worker",
        now=lambda: NOW,
    )
    with pytest.raises(AwsRejected, match="reviewed lifecycle authority"):
        provider()
