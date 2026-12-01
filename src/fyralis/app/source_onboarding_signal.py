"""Source-owned signal-cli linked-device onboarding."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from dataclasses import dataclass

from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionGenerationError,
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_onboarding import TrialOnboardingError
from fyralis.connectors import SignalNativeAuthorityV1

StartSignalLink = Callable[[], SecretStr]
CompleteSignalLink = Callable[[], "SignalOnboardingInventoryV1 | None"]
RunSignalCanary = Callable[["SignalOnboardingConfigurationV1", int], int]
PersistSignalConfiguration = Callable[["SignalOnboardingConfigurationV1"], None]
LoadSignalConfiguration = Callable[[bool], "SignalOnboardingConfigurationV1"]


@dataclass(frozen=True, slots=True)
class SignalOnboardingConversationV1:
    conversation_id: str
    display_name: str


@dataclass(frozen=True, slots=True)
class SignalOnboardingInventoryV1:
    account_aci: str
    conversations: tuple[SignalOnboardingConversationV1, ...]


@dataclass(frozen=True, slots=True)
class SignalOnboardingConfigurationV1:
    authority: SignalNativeAuthorityV1
    selected_conversation_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.selected_conversation_ids or self.selected_conversation_ids != tuple(
            sorted(set(self.selected_conversation_ids))
        ):
            raise ValueError("Signal selected conversations must be unique and sorted")


class SignalSourceOnboardingBridgeV1:
    """Link one unofficial local device and activate a reviewed conversation scope."""

    def __init__(
        self,
        *,
        lifecycle: SourceConnectionLifecycleV1,
        authority_template: SignalNativeAuthorityV1,
        start_link: StartSignalLink,
        complete_link: CompleteSignalLink,
        run_bounded_canary: RunSignalCanary,
        persist_configuration: PersistSignalConfiguration,
        load_configuration: LoadSignalConfiguration | None = None,
    ) -> None:
        snapshot = lifecycle.snapshot
        if (
            authority_template.enabled
            or authority_template.connector_installation_id != snapshot.connector_installation_id
            or authority_template.installation_generation != snapshot.installation_generation
        ):
            raise TrialOnboardingError("Signal onboarding authority does not match lifecycle")
        self.lifecycle = lifecycle
        self._template = authority_template
        self._start_link = start_link
        self._complete_link = complete_link
        self._run_bounded_canary = run_bounded_canary
        self._persist_configuration = persist_configuration
        self._load_configuration = load_configuration
        self._link_uri: SecretStr | None = None
        self._inventory: SignalOnboardingInventoryV1 | None = None
        self._disabled: SignalOnboardingConfigurationV1 | None = None
        self._restore()

    @property
    def link_uri(self) -> SecretStr | None:
        return self._link_uri

    @property
    def inventory(self) -> SignalOnboardingInventoryV1 | None:
        return self._inventory

    def begin_link(self, *, installation_generation: int) -> SecretStr:
        self._check_generation(installation_generation)
        if self.lifecycle.snapshot.state is not SourceConnectionStateV1.SETUP:
            raise TrialOnboardingError("Signal linked-device setup has already started")
        link_uri = self._start_link()
        if not isinstance(link_uri, SecretStr) or not link_uri.get_secret_value().startswith(
            "sgnl://"
        ):
            raise TrialOnboardingError("signal-cli returned an invalid linked-device URI")
        self.lifecycle.record_authorization_ready(
            installation_generation=installation_generation,
            secret_reference=SourceSecretReferenceV1(
                secret_id="env://" + self._template.local_state_directory_reference.variable_name
            ),
        )
        self._link_uri = link_uri
        return link_uri

    def refresh_link(self, *, installation_generation: int) -> tuple[str, ...] | None:
        self._check_generation(installation_generation)
        if self.lifecycle.snapshot.state is not SourceConnectionStateV1.AUTHORIZATION_READY:
            raise TrialOnboardingError("Signal linked-device authorization is not pending")
        inventory = self._complete_link()
        if inventory is None:
            return None
        self._validate_inventory(inventory)
        self._inventory = inventory
        self._link_uri = None
        self.lifecycle.record_authority_verified(
            installation_generation=installation_generation,
            authority_reference=self._reference(),
        )
        return tuple(item.conversation_id for item in inventory.conversations)

    def select_conversations(
        self, *, installation_generation: int, conversation_ids: tuple[str, ...]
    ) -> tuple[str, ...]:
        self._check_generation(installation_generation)
        if self.lifecycle.snapshot.state is not SourceConnectionStateV1.AUTHORITY_VERIFIED:
            raise TrialOnboardingError("Signal authority must be verified before selection")
        inventory = self._inventory
        if inventory is None:
            raise TrialOnboardingError("Signal conversation inventory is unavailable")
        selected = tuple(sorted(set(conversation_ids)))
        discovered = {item.conversation_id for item in inventory.conversations}
        if (
            not selected
            or len(selected) != len(conversation_ids)
            or not set(selected) <= discovered
        ):
            raise TrialOnboardingError(
                "Signal conversation selection is outside linked-device visibility"
            )
        configuration = SignalOnboardingConfigurationV1(self._template, selected)
        self._persist_configuration(configuration)
        self._disabled = configuration
        self.lifecycle.record_scope_selected(
            installation_generation=installation_generation, scope_ids=selected
        )
        return selected

    def run_canary(self, *, installation_generation: int) -> int:
        self._check_generation(installation_generation)
        if self.lifecycle.snapshot.state is not SourceConnectionStateV1.SCOPE_SELECTED:
            raise TrialOnboardingError("Signal scope must be selected before canary")
        count = self._run_bounded_canary(
            self._exact_disabled(), self.lifecycle.snapshot.canary_item_limit
        )
        if type(count) is not int or count < 0:
            raise TrialOnboardingError("Signal canary returned an invalid count")
        self.lifecycle.record_bounded_canary_passed(
            installation_generation=installation_generation, item_count=count
        )
        return count

    def mark_ready(self, *, installation_generation: int) -> None:
        self._check_generation(installation_generation)
        self._exact_disabled()
        self.lifecycle.record_ready(installation_generation=installation_generation)

    def activate(self, *, installation_generation: int) -> SignalOnboardingConfigurationV1:
        self._check_generation(installation_generation)
        if self.lifecycle.snapshot.state is not SourceConnectionStateV1.READY:
            raise TrialOnboardingError("Signal canary must be reviewed before activation")
        disabled = self._exact_disabled()
        enabled = SignalOnboardingConfigurationV1(
            disabled.authority.model_copy(update={"enabled": True}),
            disabled.selected_conversation_ids,
        )
        self._persist_configuration(enabled)
        self.lifecycle.activate(installation_generation=installation_generation)
        return enabled

    def _restore(self) -> None:
        state = self.lifecycle.snapshot.state
        if state in {SourceConnectionStateV1.SETUP, SourceConnectionStateV1.AUTHORIZATION_READY}:
            return
        inventory = self._complete_link()
        if inventory is None:
            raise TrialOnboardingError(
                "Signal linked-device authority is unavailable after restart"
            )
        self._validate_inventory(inventory)
        self._inventory = inventory
        if self.lifecycle.snapshot.authority_reference != self._reference():
            raise TrialOnboardingError("Signal linked-device authority changed")
        if state is SourceConnectionStateV1.AUTHORITY_VERIFIED:
            return
        self._disabled = self._load(enabled=False)
        self._validate_selected(self._disabled)
        if state in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}:
            active = self._load(enabled=True)
            if active != SignalOnboardingConfigurationV1(
                self._disabled.authority.model_copy(update={"enabled": True}),
                self._disabled.selected_conversation_ids,
            ):
                raise TrialOnboardingError(
                    "Signal active configuration differs from reviewed scope"
                )

    def _validate_inventory(self, inventory: SignalOnboardingInventoryV1) -> None:
        ids = tuple(item.conversation_id for item in inventory.conversations)
        if (
            inventory.account_aci != self._template.account_aci
            or not ids
            or ids != tuple(sorted(set(ids)))
            or any(not item.display_name.strip() for item in inventory.conversations)
        ):
            raise TrialOnboardingError("Signal linked-device authority or inventory differs")

    def _reference(self) -> str:
        return (
            "signal-linked-device:"
            + hashlib.sha256(self._template.model_dump_json().encode()).hexdigest()
        )

    def _load(self, *, enabled: bool) -> SignalOnboardingConfigurationV1:
        if self._load_configuration is None:
            raise TrialOnboardingError("Signal reviewed configuration is unavailable after restart")
        value = self._load_configuration(enabled)
        if value.authority.enabled is not enabled:
            raise TrialOnboardingError("Signal configuration enablement differs from lifecycle")
        return value

    def _exact_disabled(self) -> SignalOnboardingConfigurationV1:
        value = self._disabled or self._load(enabled=False)
        self._validate_selected(value)
        return value

    def _validate_selected(self, value: SignalOnboardingConfigurationV1) -> None:
        if (
            value.authority != self._template
            or value.selected_conversation_ids != self.lifecycle.snapshot.selected_scope_ids
        ):
            raise TrialOnboardingError("Signal disabled configuration differs from reviewed scope")

    def _check_generation(self, generation: int) -> None:
        if (
            type(generation) is not int
            or generation != self.lifecycle.snapshot.installation_generation
        ):
            raise SourceConnectionGenerationError("Signal installation generation differs")


__all__ = [
    "CompleteSignalLink",
    "LoadSignalConfiguration",
    "PersistSignalConfiguration",
    "RunSignalCanary",
    "SignalOnboardingConfigurationV1",
    "SignalOnboardingConversationV1",
    "SignalOnboardingInventoryV1",
    "SignalSourceOnboardingBridgeV1",
    "StartSignalLink",
]
