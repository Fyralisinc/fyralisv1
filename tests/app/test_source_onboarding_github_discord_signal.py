from __future__ import annotations

import pytest
from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
)
from fyralis.app.source_onboarding import TrialOnboardingError
from fyralis.app.source_onboarding_discord import (
    DiscordOnboardingChannelV1,
    DiscordOnboardingGuildV1,
    DiscordOnboardingIdentityV1,
    DiscordOnboardingInventoryV1,
    DiscordSourceOnboardingBridgeV1,
)
from fyralis.app.source_onboarding_github import GitHubSourceOnboardingBridgeV1
from fyralis.app.source_onboarding_signal import (
    SignalOnboardingConfigurationV1,
    SignalOnboardingConversationV1,
    SignalOnboardingInventoryV1,
    SignalSourceOnboardingBridgeV1,
)
from fyralis.connectors.discord import DiscordNativeAuthorityV1
from fyralis.connectors.github import (
    GitHubAccountTypeV1,
    GitHubCapabilityV1,
    GitHubDiscoveredRepositoryV1,
    GitHubDiscoveryResultV1,
    GitHubInstallationAuthorityV1,
    GitHubSecretReferenceV1,
)
from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.connectors.signal import SignalNativeAuthorityV1


def _lifecycle(name: str) -> SourceConnectionLifecycleV1:
    return SourceConnectionLifecycleV1(
        connector_installation_id=name, installation_generation=4, canary_item_limit=3
    )


def _github_authority() -> GitHubInstallationAuthorityV1:
    return GitHubInstallationAuthorityV1(
        tenant_id="tenant-atlas",
        source_instance_id="github:atlas",
        connector_installation_id="github-atlas",
        installation_generation=4,
        enabled=False,
        github_app_id=10,
        provider_installation_id=20,
        provider_account_id=30,
        provider_account_type=GitHubAccountTypeV1.ORGANIZATION,
        allowed_repository_ids=(101, 102),
        approved_closed_history_days=365,
        enabled_capabilities=(
            GitHubCapabilityV1.CONTENTS,
            GitHubCapabilityV1.ISSUES,
            GitHubCapabilityV1.METADATA,
            GitHubCapabilityV1.PULL_REQUESTS,
        ),
        credential_private_key_reference=GitHubSecretReferenceV1(
            secret_id="secret://kubernetes/fyralis/github/private-key"
        ),
        webhook_secret_reference=GitHubSecretReferenceV1(
            secret_id="secret://kubernetes/fyralis/github/webhook"
        ),
        github_api_version="2022-11-28",
        normalizer_policy_version="github-normalizer-v1",
        adapter_policy_version="github-adapter-v1",
        graph_policy_version="github-graph-v1",
    )


def _github_inventory(authority: GitHubInstallationAuthorityV1) -> GitHubDiscoveryResultV1:
    return GitHubDiscoveryResultV1(
        installation_generation=authority.installation_generation,
        repositories=tuple(
            GitHubDiscoveredRepositoryV1(
                repository_id=repository_id,
                name=f"repo-{repository_id}",
                full_name=f"atlas/repo-{repository_id}",
                owner_id=authority.provider_account_id,
                owner_type=authority.provider_account_type,
            )
            for repository_id in authority.allowed_repository_ids
        ),
        ignored_repository_ids=(),
    )


def test_github_app_scope_stays_disabled_through_canary_review_and_restart() -> None:
    stored: dict[bool, GitHubInstallationAuthorityV1] = {}
    calls: list[str] = []
    lifecycle = _lifecycle("github-atlas")

    def canary(authority: GitHubInstallationAuthorityV1, limit: int) -> int:
        assert authority.enabled is False
        assert authority.allowed_repository_ids == (102,)
        assert limit == 3
        calls.append("canary")
        return 2

    bridge = GitHubSourceOnboardingBridgeV1(
        lifecycle=lifecycle,
        authority_template=_github_authority(),
        verify_installation=_github_inventory,
        run_bounded_canary=canary,
        persist_authority=lambda value: stored.__setitem__(value.enabled, value),
        load_authority=stored.__getitem__,
    )
    assert bridge.connect(installation_generation=4) == (101, 102)
    with pytest.raises(TrialOnboardingError, match="outside"):
        bridge.select_repositories(installation_generation=4, repository_ids=(999,))
    assert bridge.select_repositories(installation_generation=4, repository_ids=(102,)) == (102,)
    assert stored[False].enabled is False
    assert bridge.run_canary(installation_generation=4) == 2
    with pytest.raises(TrialOnboardingError, match="reviewed"):
        bridge.activate(installation_generation=4)
    bridge.mark_ready(installation_generation=4)
    enabled = bridge.activate(installation_generation=4)

    assert enabled.enabled is True and enabled.allowed_repository_ids == (102,)
    assert lifecycle.snapshot.state is SourceConnectionStateV1.ACTIVE
    assert calls == ["canary"]
    restored = SourceConnectionLifecycleV1.restore(
        snapshot=lifecycle.snapshot, receipts=lifecycle.receipts
    )
    uninstall_attempts = 0
    retired: list[bool] = []

    def uninstall(authority: GitHubInstallationAuthorityV1) -> None:
        nonlocal uninstall_attempts
        uninstall_attempts += 1
        assert authority == stored[True]
        if uninstall_attempts == 1:
            raise TrialOnboardingError("synthetic uninstall failure")

    restarted = GitHubSourceOnboardingBridgeV1(
        lifecycle=restored,
        authority_template=_github_authority(),
        verify_installation=_github_inventory,
        run_bounded_canary=canary,
        persist_authority=lambda value: stored.__setitem__(value.enabled, value),
        load_authority=stored.__getitem__,
        uninstall_installation=uninstall,
        retire_credentials=lambda: retired.append(True),
    )
    with pytest.raises(TrialOnboardingError, match="uninstall failure"):
        restarted.disconnect(installation_generation=4)
    assert restored.snapshot.state is SourceConnectionStateV1.ACTION_REQUIRED
    restarted.disconnect(installation_generation=4)
    assert restored.snapshot.state is SourceConnectionStateV1.DISCONNECTED
    assert retired == [True]
    restarted.disconnect(installation_generation=4)
    assert retired == [True, True]


def _discord_authority() -> DiscordNativeAuthorityV1:
    return DiscordNativeAuthorityV1(
        tenant_id="tenant-atlas",
        source_instance_id="discord:atlas",
        connector_installation_id="discord-atlas",
        installation_generation=4,
        enabled=False,
        application_id="100000000000000001",
        bot_user_id="100000000000000002",
        guild_id="100000000000000003",
        bot_token_reference=EnvironmentSecretReferenceV1(variable_name="DISCORD_BOT_TOKEN"),
        granted_intents=frozenset(
            {"GUILDS", "GUILD_MESSAGES", "GUILD_MESSAGE_REACTIONS", "MESSAGE_CONTENT"}
        ),
    )


def _discord_inventory(_authority: DiscordNativeAuthorityV1) -> DiscordOnboardingInventoryV1:
    return DiscordOnboardingInventoryV1(
        application_id="100000000000000001",
        bot_user_id="100000000000000002",
        guild_id="100000000000000003",
        guild_name="Atlas Guild",
        channels=(
            DiscordOnboardingChannelV1("200000000000000001", "engineering", "text"),
            DiscordOnboardingChannelV1("200000000000000002", "finance", "text"),
        ),
    )


def _discord_identity(_authority: DiscordNativeAuthorityV1) -> DiscordOnboardingIdentityV1:
    return DiscordOnboardingIdentityV1(
        application_id="100000000000000001",
        bot_user_id="100000000000000002",
        guilds=(DiscordOnboardingGuildV1("100000000000000003", "Atlas Guild"),),
    )


def test_discord_bot_scope_compiles_to_disabled_channel_exclusions() -> None:
    stored: dict[bool, DiscordNativeAuthorityV1] = {}
    lifecycle = _lifecycle("discord-atlas")

    def canary(authority: DiscordNativeAuthorityV1, selected: tuple[str, ...], limit: int) -> int:
        assert authority.enabled is False
        assert authority.excluded_channel_ids == ("200000000000000002",)
        assert selected == ("200000000000000001",) and limit == 3
        return 1

    bridge = DiscordSourceOnboardingBridgeV1(
        lifecycle=lifecycle,
        authority_template=_discord_authority(),
        discover_bot=_discord_identity,
        verify_installation=_discord_inventory,
        run_bounded_canary=canary,
        persist_authority=lambda value: stored.__setitem__(value.enabled, value),
        load_authority=stored.__getitem__,
    )
    assert bridge.connect(installation_generation=4) == ("100000000000000003",)
    assert bridge.select_guild(
        installation_generation=4, guild_id="100000000000000003"
    ) == (
        "200000000000000001",
        "200000000000000002",
    )
    with pytest.raises(TrialOnboardingError, match="outside"):
        bridge.select_channels(installation_generation=4, channel_ids=("999999999999999999",))
    bridge.select_channels(installation_generation=4, channel_ids=("200000000000000001",))
    assert bridge.run_canary(installation_generation=4) == 1
    with pytest.raises(TrialOnboardingError, match="reviewed"):
        bridge.activate(installation_generation=4)
    bridge.mark_ready(installation_generation=4)
    enabled = bridge.activate(installation_generation=4)

    assert enabled.enabled is True
    assert enabled.excluded_channel_ids == ("200000000000000002",)
    assert lifecycle.snapshot.state is SourceConnectionStateV1.ACTIVE


def _signal_authority() -> SignalNativeAuthorityV1:
    return SignalNativeAuthorityV1(
        tenant_id="tenant-atlas",
        source_instance_id="signal:atlas",
        connector_installation_id="signal-atlas",
        installation_generation=4,
        enabled=False,
        account_aci="11111111-1111-4111-8111-111111111111",
        account_owner_principal_id="principal-owner",
        account_wide_collection_approved=True,
        bridge_version="0.14.9",
        bridge_executable_sha256="a" * 64,
        unix_socket_path="/run/fyralis/signal-cli.sock",
        local_state_directory_reference=EnvironmentSecretReferenceV1(
            variable_name="SIGNAL_STATE_DIRECTORY"
        ),
    )


def _signal_inventory() -> SignalOnboardingInventoryV1:
    return SignalOnboardingInventoryV1(
        account_aci="11111111-1111-4111-8111-111111111111",
        conversations=(
            SignalOnboardingConversationV1("group:alpha", "Atlas Engineering"),
            SignalOnboardingConversationV1("recipient:bravo", "Maya"),
        ),
    )


def test_signal_link_selection_is_persisted_beside_account_authority() -> None:
    stored: dict[bool, SignalOnboardingConfigurationV1] = {}
    lifecycle = _lifecycle("signal-atlas")
    linked = [False]

    def complete() -> SignalOnboardingInventoryV1 | None:
        return _signal_inventory() if linked[0] else None

    def canary(configuration: SignalOnboardingConfigurationV1, limit: int) -> int:
        assert configuration.authority.enabled is False
        assert configuration.selected_conversation_ids == ("group:alpha",)
        assert limit == 3
        return 1

    bridge = SignalSourceOnboardingBridgeV1(
        lifecycle=lifecycle,
        authority_template=_signal_authority(),
        start_link=lambda: SecretStr("sgnl://linkdevice?uuid=synthetic"),
        complete_link=complete,
        run_bounded_canary=canary,
        persist_configuration=lambda value: stored.__setitem__(value.authority.enabled, value),
        load_configuration=stored.__getitem__,
    )
    assert bridge.begin_link(installation_generation=4).get_secret_value().startswith("sgnl://")
    assert bridge.refresh_link(installation_generation=4) is None
    linked[0] = True
    assert bridge.refresh_link(installation_generation=4) == (
        "group:alpha",
        "recipient:bravo",
    )
    with pytest.raises(TrialOnboardingError, match="outside"):
        bridge.select_conversations(installation_generation=4, conversation_ids=("group:unknown",))
    bridge.select_conversations(installation_generation=4, conversation_ids=("group:alpha",))
    assert bridge.run_canary(installation_generation=4) == 1
    with pytest.raises(TrialOnboardingError, match="reviewed"):
        bridge.activate(installation_generation=4)
    bridge.mark_ready(installation_generation=4)
    enabled = bridge.activate(installation_generation=4)

    assert enabled.authority.enabled is True
    assert enabled.selected_conversation_ids == ("group:alpha",)
    assert lifecycle.snapshot.state is SourceConnectionStateV1.ACTIVE
