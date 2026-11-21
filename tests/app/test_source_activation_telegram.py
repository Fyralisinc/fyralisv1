from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import cast

import pytest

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
from fyralis.connectors.telegram import TelegramAcquisitionError, TelegramDialogSelectionPolicyV1
from fyralis.foundation import PrincipalId
from tests.app.test_source_onboarding_telegram_bridge import _bridge, _fixture, _Process, _ready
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
        authority_reference=f"telegram-user://{configuration.expected_account_user_id}",
    )
    value.record_scope_selected(
        installation_generation=configuration.installation_generation,
        scope_ids=tuple(
            sorted(f"telegram-dialog://{item.chat_id}" for item in configuration.selected_dialogs)
        ),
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
        session_reference="secret://telegram/session",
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


def test_provider_rejects_unreviewed_session() -> None:
    configuration = _configuration()
    provider = TelegramActivationBindingProviderV1(
        state=cast(PostgresAcquisitionState, State()),
        load_enabled=lambda: configuration,
        load_lifecycle=lambda _configuration: _active_lifecycle(configuration),
        transport=ScriptedProcess(),
        session_reference="secret://telegram/other",
        objects=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
        owner_id="telegram-worker-a",
    )

    with pytest.raises(TelegramAcquisitionError, match="reviewed lifecycle"):
        provider()


def test_actual_onboarding_artifact_activates_and_pause_fences_cached_worker(
    tmp_path: Path,
) -> None:
    bridge, lifecycle, _service = _bridge(
        _Process(_ready(), _fixture("account.json"), _fixture("dialogs_page.json")),
        prepared_installation_path=tmp_path / "prepared.json",
    )
    bridge.refresh(installation_generation=3)
    policy = TelegramDialogSelectionPolicyV1()
    bridge.preview_selection(installation_generation=3, policy=policy)
    bridge.prepare_disabled_installation(
        installation_generation=3,
        policy=policy,
        direct_message_consent=False,
        non_private_allowed_principal_ids=(PrincipalId("principal:telegram-reader"),),
        telegram_terms_acknowledged=True,
    )
    bridge.run_canary(installation_generation=3)
    bridge.mark_ready(installation_generation=3)
    configuration = bridge.activate(installation_generation=3)
    state = State()
    process = ScriptedProcess()
    provider = TelegramActivationBindingProviderV1(
        state=cast(PostgresAcquisitionState, state),
        load_enabled=lambda: configuration,
        load_lifecycle=lambda _configuration: lifecycle,
        transport=process,
        session_reference="vault://fyralis/telegram/acme/session",
        objects=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
        owner_id="telegram-worker-a",
    )
    binding = provider()[0]
    assert len(state.resources) == len(configuration.selected_dialogs) + 1
    lifecycle.pause(installation_generation=3)
    with pytest.raises(TelegramAcquisitionError, match="reviewed lifecycle"):
        binding.runner.worker.process_one(now=datetime.now(UTC))
    assert process.requests == []
    with pytest.raises(TelegramAcquisitionError, match="reviewed lifecycle"):
        provider()
    lifecycle.resume_to_ready(installation_generation=3)
    lifecycle.activate(installation_generation=3)
    assert provider()[0].runner is binding.runner
