from __future__ import annotations

from datetime import UTC, datetime
from typing import cast

from fyralis.app.source_activation_telegram import TelegramActivationBindingProviderV1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.connectors.runtime import (
    AcquisitionInstallationV1,
    AcquisitionResourceV1,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
)
from tests.connectors.test_telegram_governed import ScriptedProcess
from tests.connectors.test_telegram_normalization import _configuration


class State:
    def __init__(self) -> None:
        self.installations: list[AcquisitionInstallationV1] = []
        self.resources: list[AcquisitionResourceV1] = []

    def register_installation(
        self, installation: AcquisitionInstallationV1, *, now: datetime
    ) -> None:
        self.installations.append(installation)

    def register_resource(self, resource: AcquisitionResourceV1, *, now: datetime) -> None:
        self.resources.append(resource)

    def completed_cycle_attempts(
        self,
        _installation: AcquisitionInstallationV1,
        _resource: AcquisitionResourceV1,
    ) -> tuple[object, ...]:
        return (object(),)


def _active_lifecycle(configuration) -> SourceConnectionLifecycleV1:  # type: ignore[no-untyped-def]
    value = SourceConnectionLifecycleV1(
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=configuration.installation_generation,
        canary_item_limit=10,
    )
    value.record_authorization_ready(
        installation_generation=configuration.installation_generation,
        secret_reference=SourceSecretReferenceV1(secret_id="secret://telegram/session"),
    )
    value.record_authority_verified(
        installation_generation=configuration.installation_generation,
        authority_reference=str(configuration.expected_account_user_id),
    )
    value.record_scope_selected(
        installation_generation=configuration.installation_generation,
        scope_ids=tuple(str(item.chat_id) for item in configuration.selected_dialogs),
    )
    value.record_bounded_canary_passed(
        installation_generation=configuration.installation_generation,
        item_count=1,
    )
    value.record_ready(installation_generation=configuration.installation_generation)
    value.activate(installation_generation=configuration.installation_generation)
    return value


def test_provider_registers_updates_and_every_selected_chat_history() -> None:
    configuration = _configuration()
    lifecycle = _active_lifecycle(configuration)
    state = State()
    provider = TelegramActivationBindingProviderV1(
        state=cast(PostgresAcquisitionState, state),
        load_enabled=lambda: configuration,
        load_lifecycle=lambda _configuration: lifecycle,
        transport=ScriptedProcess(),
        objects=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
        owner_id="telegram-worker-a",
        now=lambda: datetime(2026, 11, 7, tzinfo=UTC),
    )

    first = provider()
    second = provider()

    assert len(first) == len(second) == 1
    assert first[0].runner is second[0].runner
    assert len(state.installations) == 1
    assert len(state.resources) == len(configuration.selected_dialogs) + 1
    assert sum(item.resource_id.endswith(":history") for item in state.resources) == len(
        configuration.selected_dialogs
    )
    assert sum(item.resource_id.endswith(":updates") for item in state.resources) == 1
