from pathlib import Path
from typing import cast

import pytest

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionGenerationError,
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_onboarding import TrialOnboardingError
from fyralis.app.source_onboarding_slack_notion import (
    SlackNotionSourceOnboardingBridgeV1,
)
from fyralis.app.trial_onboarding import (
    TrialOnboardingSaveResultV1,
    TrialOnboardingService,
    TrialOnboardingSnapshotV1,
)
from fyralis.app.trial_onboarding_oauth import TrialOAuthConnectionV1, TrialOAuthProvider
from fyralis.connectors.notion import NotionDiscoveredPageV1, NotionDiscoveryResultV1
from fyralis.connectors.slack import SlackDiscoveredConversationV1, SlackDiscoveryResultV1


class StubTrialOnboardingService:
    def __init__(self) -> None:
        self.current = TrialOnboardingSnapshotV1()
        self.calls: list[tuple[object, ...]] = []

    def begin(self, provider: TrialOAuthProvider) -> str:
        self.calls.append(("begin", provider))
        return f"https://provider.example/authorize/{provider}"

    def complete_authorization(
        self, provider: TrialOAuthProvider, *, state: str, code: str
    ) -> TrialOAuthConnectionV1:
        self.calls.append(("complete", provider, state, code))
        return TrialOAuthConnectionV1(
            provider=provider,
            external_installation_id=("T-ACME" if provider == "slack" else "workspace-1"),
            external_user_id="U-ADMIN" if provider == "slack" else None,
            workspace_name="Acme",
            token_variable_name="TOKEN",
            granted_scopes=(),
        )

    def verify_authority(
        self, provider: TrialOAuthProvider, expected_workspace_identity: str
    ) -> TrialOnboardingSnapshotV1:
        self.calls.append(("verify", provider, expected_workspace_identity))
        update = (
            {"slack": slack_discovery(workspace_id=expected_workspace_identity)}
            if provider == "slack"
            else {"notion": notion_discovery(workspace_identity=expected_workspace_identity)}
        )
        self.current = self.current.model_copy(update=update)
        return self.current

    def deny(self, provider: TrialOAuthProvider, *, state: str, error: str) -> None:
        self.calls.append(("deny", provider, state, error))

    def snapshot(self) -> TrialOnboardingSnapshotV1:
        return self.current

    def save_selection(
        self,
        *,
        slack_conversation_ids: frozenset[str],
        notion_page_ids: frozenset[str],
    ) -> TrialOnboardingSaveResultV1:
        self.calls.append(("save", slack_conversation_ids, notion_page_ids))
        if slack_conversation_ids:
            assert self.current.slack is not None
            discovered = {item.conversation_id for item in self.current.slack.conversations}
            if not slack_conversation_ids <= discovered:
                raise TrialOnboardingError("selected resource is outside Slack discovery")
            return TrialOnboardingSaveResultV1(
                slack_configuration_path=Path("/private/slack-installation.json")
            )
        if notion_page_ids:
            assert self.current.notion is not None
            discovered = {item.page_id for item in self.current.notion.pages}
            if not notion_page_ids <= discovered:
                raise TrialOnboardingError("selected resource is outside Notion discovery")
            return TrialOnboardingSaveResultV1(
                notion_configuration_path=Path("/private/notion-installation.json")
            )
        raise TrialOnboardingError("select at least one discovered resource")

    def recompose_existing(
        self,
        provider: TrialOAuthProvider,
        *,
        expected_workspace_identity: str,
        selected_scope_ids: frozenset[str] = frozenset(),
    ) -> TrialOnboardingSaveResultV1:
        self.calls.append(("recompose", provider, expected_workspace_identity, selected_scope_ids))
        update = (
            {"slack": slack_discovery(workspace_id=expected_workspace_identity)}
            if provider == "slack"
            else {"notion": notion_discovery(workspace_identity=expected_workspace_identity)}
        )
        self.current = self.current.model_copy(update=update)
        return TrialOnboardingSaveResultV1(
            slack_configuration_path=(
                Path("/private/slack-installation.json")
                if provider == "slack" and selected_scope_ids
                else None
            ),
            notion_configuration_path=(
                Path("/private/notion-installation.json")
                if provider == "notion" and selected_scope_ids
                else None
            ),
        )


def slack_discovery(*, workspace_id: str = "T-ACME") -> SlackDiscoveryResultV1:
    return SlackDiscoveryResultV1(
        workspace_id=workspace_id,
        workspace_name="Acme",
        authorizing_user_id="U-ADMIN",
        conversations=(
            SlackDiscoveredConversationV1(
                conversation_id="C-PUBLIC",
                display_name="general",
                kind="public_channel",
                is_member=True,
            ),
            SlackDiscoveredConversationV1(
                conversation_id="G-PRIVATE",
                display_name="leadership",
                kind="private_channel",
                is_member=True,
            ),
        ),
    )


def notion_discovery(*, workspace_identity: str = "workspace-1") -> NotionDiscoveryResultV1:
    return NotionDiscoveryResultV1(
        workspace_identity=workspace_identity,
        workspace_name="Acme",
        pages=(
            NotionDiscoveredPageV1(
                page_id="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
                display_name="Roadmap",
                url="https://notion.example/roadmap",
            ),
        ),
    )


def bridge(
    service: StubTrialOnboardingService,
    *,
    validate_active_installation=None,
) -> SlackNotionSourceOnboardingBridgeV1:
    return SlackNotionSourceOnboardingBridgeV1(
        cast(TrialOnboardingService, service),
        installation_generation=7,
        canary_item_limit=10,
        slack_secret_reference=SourceSecretReferenceV1(
            secret_id="trial-vault://oauth/slack-user-token"
        ),
        notion_secret_reference=SourceSecretReferenceV1(
            secret_id="trial-vault://oauth/notion-access-token"
        ),
        validate_active_installation=validate_active_installation,
    )


def connect(adapter: SlackNotionSourceOnboardingBridgeV1, provider: TrialOAuthProvider) -> None:
    adapter.complete_oauth(
        provider,
        installation_generation=7,
        state=f"state-{provider}",
        code=f"code-{provider}",
    )
    assert adapter.lifecycle(provider).snapshot.state is SourceConnectionStateV1.AUTHORIZATION_READY
    adapter.verify_authority(provider, installation_generation=7)


def lifecycle(
    provider: TrialOAuthProvider,
    *,
    state: SourceConnectionStateV1,
    connector_installation_id: str | None = None,
) -> SourceConnectionLifecycleV1:
    authority = "T-ACME" if provider == "slack" else "workspace-1"
    value = SourceConnectionLifecycleV1(
        connector_installation_id=(connector_installation_id or f"trial-{provider}-{authority}"),
        installation_generation=7,
        canary_item_limit=10,
    )
    value.record_authorization_ready(
        installation_generation=7,
        secret_reference=SourceSecretReferenceV1(
            secret_id=f"trial-vault://oauth/{provider}-"
            + ("user-token" if provider == "slack" else "access-token")
        ),
    )
    if state is SourceConnectionStateV1.AUTHORIZATION_READY:
        return value
    value.record_authority_verified(
        installation_generation=7,
        authority_reference=authority,
    )
    if state is SourceConnectionStateV1.AUTHORITY_VERIFIED:
        return value
    value.record_scope_selected(
        installation_generation=7,
        scope_ids=(("C-PUBLIC",) if provider == "slack" else ("aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",)),
    )
    if state is SourceConnectionStateV1.SCOPE_SELECTED:
        return value
    value.record_bounded_canary_passed(installation_generation=7, item_count=1)
    if state is SourceConnectionStateV1.CANARY_PASSED:
        return value
    value.record_ready(installation_generation=7)
    if state is SourceConnectionStateV1.READY:
        return value
    value.activate(installation_generation=7)
    if state is SourceConnectionStateV1.HEALTHY:
        value.record_initial_sync_healthy(installation_generation=7)
    return value


def test_slack_lifecycle_is_created_from_verified_workspace_then_selects_scope() -> None:
    service = StubTrialOnboardingService()
    adapter = bridge(service)

    assert adapter.begin_oauth("slack", installation_generation=7).endswith("/slack")
    connect(adapter, "slack")
    lifecycle = adapter.lifecycle("slack")
    assert lifecycle.snapshot.connector_installation_id == "trial-slack-T-ACME"
    assert lifecycle.snapshot.authority_reference == "T-ACME"

    result = adapter.save_slack_selection(
        installation_generation=7,
        conversation_ids=frozenset({"G-PRIVATE", "C-PUBLIC"}),
    )
    assert result.slack_configuration_path == Path("/private/slack-installation.json")
    assert lifecycle.snapshot.state is SourceConnectionStateV1.SCOPE_SELECTED
    assert lifecycle.snapshot.selected_scope_ids == ("C-PUBLIC", "G-PRIVATE")
    assert lifecycle.snapshot.canary_item_count is None


def test_notion_uses_exact_discovered_workspace_and_page_identity() -> None:
    service = StubTrialOnboardingService()
    adapter = bridge(service)
    connect(adapter, "notion")

    lifecycle = adapter.lifecycle("notion")
    result = adapter.save_notion_selection(
        installation_generation=7,
        page_ids=frozenset({"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}),
    )
    assert lifecycle.snapshot.connector_installation_id == "trial-notion-workspace-1"
    assert lifecycle.snapshot.authority_reference == "workspace-1"
    assert lifecycle.snapshot.selected_scope_ids == ("aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",)
    assert result.notion_configuration_path == Path("/private/notion-installation.json")


def test_generation_provider_and_replay_fail_without_extra_provider_calls() -> None:
    service = StubTrialOnboardingService()
    adapter = bridge(service)

    with pytest.raises(SourceConnectionGenerationError, match="generation"):
        adapter.begin_oauth("slack", installation_generation=6)
    with pytest.raises(PermissionError, match="does not match"):
        adapter.begin_oauth("github", installation_generation=7)  # type: ignore[arg-type]
    assert service.calls == []

    connect(adapter, "slack")
    call_count = len(service.calls)
    with pytest.raises(TrialOnboardingError, match="already exists"):
        adapter.complete_oauth("slack", installation_generation=7, state="other", code="other")
    assert len(service.calls) == call_count


def test_selection_rejects_changed_inventory_authority_before_saving() -> None:
    service = StubTrialOnboardingService()
    adapter = bridge(service)
    connect(adapter, "slack")
    service.current = TrialOnboardingSnapshotV1(slack=slack_discovery(workspace_id="T-OTHER"))

    with pytest.raises(TrialOnboardingError, match="current provider discovery"):
        adapter.save_slack_selection(
            installation_generation=7,
            conversation_ids=frozenset({"C-PUBLIC"}),
        )
    assert adapter.lifecycle("slack").snapshot.state is SourceConnectionStateV1.AUTHORITY_VERIFIED
    assert not any(call[0] == "save" for call in service.calls)


def test_lifecycle_is_unavailable_until_callback_proves_workspace() -> None:
    adapter = bridge(StubTrialOnboardingService())
    with pytest.raises(TrialOnboardingError, match="not verified"):
        adapter.lifecycle("slack")


def test_denied_callback_is_generation_fenced_and_does_not_create_lifecycle() -> None:
    service = StubTrialOnboardingService()
    adapter = bridge(service)

    adapter.deny_oauth(
        "notion",
        installation_generation=7,
        state="state-notion",
        error="access_denied",
    )

    assert service.calls == [("deny", "notion", "state-notion", "access_denied")]
    with pytest.raises(TrialOnboardingError, match="not verified"):
        adapter.lifecycle("notion")


def test_bound_canary_review_and_activation_use_exact_disabled_configuration() -> None:
    service = StubTrialOnboardingService()
    calls: list[tuple[object, ...]] = []

    def run_canary(provider: TrialOAuthProvider, path: Path, limit: int) -> int:
        calls.append(("canary", provider, path, limit))
        return 2

    def activate(
        provider: TrialOAuthProvider,
        path: Path,
        generation: int,
        authority_reference: str,
    ) -> None:
        calls.append(("activate", provider, path, generation, authority_reference))

    adapter = SlackNotionSourceOnboardingBridgeV1(
        cast(TrialOnboardingService, service),
        installation_generation=7,
        canary_item_limit=10,
        slack_secret_reference=SourceSecretReferenceV1(
            secret_id="trial-vault://oauth/slack-user-token"
        ),
        notion_secret_reference=SourceSecretReferenceV1(
            secret_id="trial-vault://oauth/notion-access-token"
        ),
        run_bounded_canary=run_canary,
        activate_installation=activate,
    )
    connect(adapter, "slack")
    adapter.save_slack_selection(
        installation_generation=7,
        conversation_ids=frozenset({"C-PUBLIC"}),
    )

    assert adapter.lifecycle_callbacks_bound
    assert adapter.run_canary("slack", installation_generation=7) == 2
    assert adapter.lifecycle("slack").snapshot.state is SourceConnectionStateV1.CANARY_PASSED
    adapter.mark_ready("slack", installation_generation=7)
    adapter.activate("slack", installation_generation=7)

    assert adapter.lifecycle("slack").snapshot.state is SourceConnectionStateV1.ACTIVE
    assert calls == [
        ("canary", "slack", Path("/private/slack-installation.json"), 10),
        (
            "activate",
            "slack",
            Path("/private/slack-installation.json"),
            7,
            "T-ACME",
        ),
    ]


def test_unbound_or_failed_lifecycle_callback_cannot_advance_selected_scope() -> None:
    service = StubTrialOnboardingService()
    adapter = bridge(service)
    connect(adapter, "notion")
    adapter.save_notion_selection(
        installation_generation=7,
        page_ids=frozenset({"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}),
    )
    with pytest.raises(TrialOnboardingError, match="not installed"):
        adapter.run_canary("notion", installation_generation=7)
    assert adapter.lifecycle("notion").snapshot.state is SourceConnectionStateV1.SCOPE_SELECTED

    def fail_canary(_provider: TrialOAuthProvider, _path: Path, _limit: int) -> int:
        raise RuntimeError("synthetic canary failure")

    failed = SlackNotionSourceOnboardingBridgeV1(
        cast(TrialOnboardingService, StubTrialOnboardingService()),
        installation_generation=7,
        canary_item_limit=10,
        slack_secret_reference=SourceSecretReferenceV1(
            secret_id="trial-vault://oauth/slack-user-token"
        ),
        notion_secret_reference=SourceSecretReferenceV1(
            secret_id="trial-vault://oauth/notion-access-token"
        ),
        run_bounded_canary=fail_canary,
        activate_installation=lambda _provider, _path, _generation, _authority: None,
    )
    connect(failed, "slack")
    failed.save_slack_selection(
        installation_generation=7,
        conversation_ids=frozenset({"C-PUBLIC"}),
    )
    with pytest.raises(RuntimeError, match="synthetic canary"):
        failed.run_canary("slack", installation_generation=7)
    assert failed.lifecycle("slack").snapshot.state is SourceConnectionStateV1.SCOPE_SELECTED


@pytest.mark.parametrize(
    ("provider", "state"),
    [
        ("slack", SourceConnectionStateV1.AUTHORITY_VERIFIED),
        ("slack", SourceConnectionStateV1.SCOPE_SELECTED),
        ("notion", SourceConnectionStateV1.READY),
        ("notion", SourceConnectionStateV1.ACTIVE),
        ("slack", SourceConnectionStateV1.HEALTHY),
    ],
)
def test_restart_recomposes_verified_authority_and_selected_configuration(
    provider: TrialOAuthProvider,
    state: SourceConnectionStateV1,
) -> None:
    service = StubTrialOnboardingService()
    validations: list[tuple[object, ...]] = []
    adapter = bridge(
        service,
        validate_active_installation=lambda *arguments: validations.append(arguments),
    )
    restored = lifecycle(provider, state=state)

    adapter.recompose(provider, lifecycle=restored)

    assert adapter.lifecycle(provider) is restored
    assert adapter.snapshot == service.current
    expected_scope = frozenset(restored.snapshot.selected_scope_ids)
    assert service.calls == [
        (
            "recompose",
            provider,
            restored.snapshot.authority_reference,
            expected_scope,
        )
    ]
    if state in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}:
        assert validations == [
            (
                provider,
                Path(f"/private/{provider}-installation.json"),
                7,
                restored.snapshot.authority_reference,
            )
        ]
    else:
        assert validations == []


def test_active_restart_requires_successful_enabled_artifact_validation() -> None:
    restored = lifecycle("slack", state=SourceConnectionStateV1.ACTIVE)
    service = StubTrialOnboardingService()
    unbound = bridge(service)
    with pytest.raises(TrialOnboardingError, match="validator is not installed"):
        unbound.recompose("slack", lifecycle=restored)
    with pytest.raises(TrialOnboardingError, match="not verified"):
        unbound.lifecycle("slack")

    def reject(*_arguments: object) -> None:
        raise TrialOnboardingError("enabled artifact changed")

    rejected = bridge(StubTrialOnboardingService(), validate_active_installation=reject)
    with pytest.raises(TrialOnboardingError, match="artifact changed"):
        rejected.recompose("slack", lifecycle=restored)
    with pytest.raises(TrialOnboardingError, match="not verified"):
        rejected.lifecycle("slack")


@pytest.mark.parametrize(
    "state",
    [SourceConnectionStateV1.ACTION_REQUIRED, SourceConnectionStateV1.DISCONNECTED],
)
def test_cleanup_restart_restores_durable_fence_without_retired_provider_token(
    state: SourceConnectionStateV1,
) -> None:
    restored = lifecycle("slack", state=SourceConnectionStateV1.ACTIVE)
    if state is SourceConnectionStateV1.ACTION_REQUIRED:
        restored.require_action(installation_generation=7)
    else:
        restored.disconnect(installation_generation=7)
    service = StubTrialOnboardingService()
    adapter = bridge(service)

    adapter.recompose("slack", lifecycle=restored)

    assert adapter.lifecycle("slack") is restored
    assert service.calls == []


def test_restart_rejects_unverified_or_changed_authority_before_attachment() -> None:
    service = StubTrialOnboardingService()
    adapter = bridge(service)

    with pytest.raises(TrialOnboardingError, match="OAuth must restart"):
        adapter.recompose(
            "slack",
            lifecycle=lifecycle("slack", state=SourceConnectionStateV1.AUTHORIZATION_READY),
        )
    assert service.calls == []

    changed = lifecycle(
        "slack",
        state=SourceConnectionStateV1.SCOPE_SELECTED,
        connector_installation_id="trial-slack-T-OTHER",
    )
    with pytest.raises(TrialOnboardingError, match="configured authority"):
        adapter.recompose("slack", lifecycle=changed)
    with pytest.raises(TrialOnboardingError, match="not verified"):
        adapter.lifecycle("slack")
    assert service.calls == []


def test_outstanding_oauth_is_started_again_instead_of_rehydrating_state() -> None:
    first_service = StubTrialOnboardingService()
    assert bridge(first_service).begin_oauth("slack", installation_generation=7).endswith("/slack")

    restarted_service = StubTrialOnboardingService()
    assert (
        bridge(restarted_service).begin_oauth("slack", installation_generation=7).endswith("/slack")
    )
    assert restarted_service.calls == [("begin", "slack")]


def test_disconnect_failure_requires_action_before_retrying_provider_cleanup() -> None:
    service = StubTrialOnboardingService()
    cleanup_attempts = 0
    cleaned: list[TrialOAuthProvider] = []

    def cleanup(provider: TrialOAuthProvider) -> None:
        nonlocal cleanup_attempts
        cleanup_attempts += 1
        if cleanup_attempts == 1:
            raise TrialOnboardingError("provider cleanup failed")
        cleaned.append(provider)

    adapter = SlackNotionSourceOnboardingBridgeV1(
        cast(TrialOnboardingService, service),
        installation_generation=7,
        canary_item_limit=10,
        slack_secret_reference=SourceSecretReferenceV1(
            secret_id="trial-vault://oauth/slack-user-token"
        ),
        notion_secret_reference=SourceSecretReferenceV1(
            secret_id="trial-vault://oauth/notion-access-token"
        ),
        validate_active_installation=lambda *_arguments: None,
        disconnect_installation=cleanup,
        retire_credential=lambda _provider: None,
    )
    adapter.recompose("slack", lifecycle=lifecycle("slack", state=SourceConnectionStateV1.ACTIVE))

    with pytest.raises(TrialOnboardingError, match="provider cleanup failed"):
        adapter.disconnect("slack", installation_generation=7)
    assert adapter.lifecycle("slack").snapshot.state is SourceConnectionStateV1.ACTION_REQUIRED

    adapter.disconnect("slack", installation_generation=7)
    assert cleaned == ["slack"]
    assert adapter.lifecycle("slack").snapshot.state is SourceConnectionStateV1.DISCONNECTED
