from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionGenerationError,
    SourceConnectionLifecycleV1,
    SourceConnectionSnapshotV1,
    SourceConnectionStateV1,
    SourceConnectionTransitionReceiptV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_onboarding_telegram_bridge import (
    TelegramSourceOnboardingBridgeError,
    TelegramSourceOnboardingBridgeV1,
)
from fyralis.app.telegram_onboarding import (
    TelegramOnboardingError,
    TelegramOnboardingService,
    write_telegram_installation_v1,
)
from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.connectors.telegram import (
    TelegramAuthorizationStateKindV1,
    TelegramDialogSelectionPolicyV1,
    TelegramInstallationConfigV1,
    TelegramMalformedResponse,
    TelegramOnboardingAuthorityV1,
    TelegramOnboardingClientV1,
)
from fyralis.foundation import PrincipalId, SourceInstanceId, TenantId

FIXTURES = Path(__file__).parents[1] / "connectors" / "fixtures" / "telegram" / "contracts_v1"


class _Process:
    def __init__(self, *responses: bytes) -> None:
        self.responses = list(responses)
        self.requests: list[bytes] = []

    def exchange(self, request: bytes) -> bytes:
        self.requests.append(request)
        return self.responses.pop(0)


def _fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def _ready() -> bytes:
    return (
        b'{"authorization":{"state":"ready"},"method":"authorization_state","protocol_version":1}'
    )


def _authority() -> TelegramOnboardingAuthorityV1:
    return TelegramOnboardingAuthorityV1(
        tenant_id=TenantId("tenant-acme"),
        source_instance_id=SourceInstanceId("telegram:acme"),
        connector_installation_id="telegram-acme",
        installation_generation=3,
        api_id_reference=EnvironmentSecretReferenceV1(variable_name="FYRALIS_TELEGRAM_API_ID"),
        api_hash_reference=EnvironmentSecretReferenceV1(variable_name="FYRALIS_TELEGRAM_API_HASH"),
        session_encryption_key_reference=EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_TELEGRAM_SESSION_KEY"
        ),
        account_owner_principal_id=PrincipalId("principal:telegram-owner"),
    )


def _bridge(
    process: _Process,
    *,
    prepared_installation_path: Path,
    canary_item_count: int = 2,
) -> tuple[
    TelegramSourceOnboardingBridgeV1,
    SourceConnectionLifecycleV1,
    TelegramOnboardingService,
]:
    authority = _authority()
    service = TelegramOnboardingService(
        authority,
        TelegramOnboardingClientV1(authority, process),
    )
    lifecycle = SourceConnectionLifecycleV1(
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        canary_item_limit=10,
    )
    bridge = TelegramSourceOnboardingBridgeV1(
        authority=authority,
        service=service,
        lifecycle=lifecycle,
        session_secret_reference=SourceSecretReferenceV1(
            secret_id="vault://fyralis/telegram/acme/session"
        ),
        run_bounded_canary=lambda installation, limit: _canary(
            installation, limit, item_count=canary_item_count
        ),
        prepared_installation_path=prepared_installation_path,
        active_installation_path=prepared_installation_path.with_name("active.json"),
    )
    return bridge, lifecycle, service


def _canary(installation: TelegramInstallationConfigV1, limit: int, *, item_count: int) -> int:
    assert installation.enabled is False
    assert limit == 10
    return item_count


def test_qr_and_stale_generation_are_delegated_without_claiming_authorization(
    tmp_path: Path,
) -> None:
    process = _Process(_fixture("authorization_qr.json"))
    bridge, lifecycle, _service = _bridge(
        process, prepared_installation_path=tmp_path / "prepared.json"
    )

    with pytest.raises(SourceConnectionGenerationError, match="does not match"):
        bridge.connect_with_qr(installation_generation=4)
    assert process.requests == []

    snapshot = bridge.connect_with_qr(installation_generation=3)

    assert (
        snapshot.authorization_state
        is TelegramAuthorizationStateKindV1.WAIT_OTHER_DEVICE_CONFIRMATION
    )
    assert (
        bridge.qr_login_link(installation_generation=3).get_secret_value().startswith("tg://login?")
    )
    assert lifecycle.snapshot.state.value == SourceConnectionStateV1.SETUP.value
    assert lifecycle.receipts == ()


def test_phone_code_password_and_refresh_reflect_only_tdlib_verified_authority(
    tmp_path: Path,
) -> None:
    process = _Process(
        _fixture("authorization_code.json"),
        _fixture("authorization_password.json"),
        _ready(),
        _ready(),
        _fixture("account.json"),
        _fixture("dialogs_page.json"),
    )
    bridge, lifecycle, _service = _bridge(
        process, prepared_installation_path=tmp_path / "prepared.json"
    )

    bridge.connect_with_phone(
        installation_generation=3,
        phone_number=SecretStr("+15550100001"),
    )
    bridge.submit_code(installation_generation=3, code=SecretStr("12345"))
    bridge.submit_password(installation_generation=3, password=SecretStr("never-log-me"))

    assert lifecycle.snapshot.state.value == SourceConnectionStateV1.SETUP.value
    snapshot = bridge.refresh(installation_generation=3)

    assert snapshot.account is not None
    assert lifecycle.snapshot.state is SourceConnectionStateV1.AUTHORITY_VERIFIED
    assert lifecycle.snapshot.secret_reference == SourceSecretReferenceV1(
        secret_id="vault://fyralis/telegram/acme/session"
    )
    assert lifecycle.snapshot.authority_reference == "telegram-user://900000001"
    assert [receipt.to_state for receipt in lifecycle.receipts] == [
        SourceConnectionStateV1.AUTHORIZATION_READY,
        SourceConnectionStateV1.AUTHORITY_VERIFIED,
    ]
    serialized = lifecycle.snapshot.model_dump_json()
    assert "+15550100001" not in serialized
    assert "12345" not in serialized
    assert "never-log-me" not in serialized


def test_verified_selection_prepares_disabled_canary_then_explicitly_activates(
    tmp_path: Path,
) -> None:
    process = _Process(_ready(), _fixture("account.json"), _fixture("dialogs_page.json"))
    bridge, lifecycle, service = _bridge(
        process, prepared_installation_path=tmp_path / "prepared.json"
    )
    bridge.refresh(installation_generation=3)

    selected = bridge.preview_selection(
        installation_generation=3,
        policy=TelegramDialogSelectionPolicyV1(),
    )

    assert lifecycle.snapshot.state is SourceConnectionStateV1.AUTHORITY_VERIFIED
    assert lifecycle.snapshot.selected_scope_ids == ()
    assert lifecycle.snapshot.canary_item_count is None
    with pytest.raises(TelegramSourceOnboardingBridgeError, match="reviewed"):
        bridge.activate(installation_generation=3)

    policy = TelegramDialogSelectionPolicyV1()
    prepared = bridge.prepare_disabled_installation(
        installation_generation=3,
        policy=policy,
        direct_message_consent=False,
        non_private_allowed_principal_ids=(PrincipalId("principal:telegram-reader"),),
        telegram_terms_acknowledged=True,
    )
    assert prepared.enabled is False
    assert service.installation() == prepared
    assert lifecycle.snapshot.selected_scope_ids == tuple(
        sorted(f"telegram-dialog://{item.chat_id}" for item in selected.selected_dialogs)
    )
    assert bridge.run_canary(installation_generation=3) == 2
    assert lifecycle.snapshot.state is SourceConnectionStateV1.CANARY_PASSED
    bridge.mark_ready(installation_generation=3)
    active = bridge.activate(installation_generation=3)

    assert active.enabled is True
    assert lifecycle.snapshot.state is SourceConnectionStateV1.ACTIVE
    assert [receipt.to_state for receipt in lifecycle.receipts][-4:] == [
        SourceConnectionStateV1.SCOPE_SELECTED,
        SourceConnectionStateV1.CANARY_PASSED,
        SourceConnectionStateV1.READY,
        SourceConnectionStateV1.ACTIVE,
    ]


def test_prepared_scope_drift_and_oversized_canary_fail_closed(tmp_path: Path) -> None:
    process = _Process(_ready(), _fixture("account.json"), _fixture("dialogs_page.json"))
    bridge, lifecycle, service = _bridge(
        process,
        prepared_installation_path=tmp_path / "prepared.json",
        canary_item_count=11,
    )
    bridge.refresh(installation_generation=3)
    bridge.preview_selection(
        installation_generation=3,
        policy=TelegramDialogSelectionPolicyV1(),
    )

    with pytest.raises(TelegramSourceOnboardingBridgeError, match="does not match selected"):
        bridge.prepare_disabled_installation(
            installation_generation=3,
            policy=TelegramDialogSelectionPolicyV1(
                include_basic_groups=False,
                include_supergroups=False,
                include_channels=False,
                explicitly_included_dialog_ids=(-100104,),
            ),
            direct_message_consent=False,
            non_private_allowed_principal_ids=(PrincipalId("principal:telegram-reader"),),
            telegram_terms_acknowledged=True,
        )

    bridge.prepare_disabled_installation(
        installation_generation=3,
        policy=TelegramDialogSelectionPolicyV1(),
        direct_message_consent=False,
        non_private_allowed_principal_ids=(PrincipalId("principal:telegram-reader"),),
        telegram_terms_acknowledged=True,
    )
    with pytest.raises(ValueError, match="exceeded"):
        bridge.run_canary(installation_generation=3)

    assert service.installation().enabled is False
    assert lifecycle.snapshot.state is SourceConnectionStateV1.SCOPE_SELECTED


def test_empty_selection_and_bot_account_do_not_advance_unproved_evidence(
    tmp_path: Path,
) -> None:
    process = _Process(_ready(), _fixture("account.json"), _fixture("dialogs_page.json"))
    bridge, lifecycle, _service = _bridge(
        process, prepared_installation_path=tmp_path / "prepared.json"
    )
    bridge.refresh(installation_generation=3)

    with pytest.raises(TelegramSourceOnboardingBridgeError, match="at least one"):
        bridge.preview_selection(
            installation_generation=3,
            policy=TelegramDialogSelectionPolicyV1(
                explicitly_excluded_dialog_ids=(-100104, -100103, -106, -102),
            ),
        )
    assert lifecycle.snapshot.state is SourceConnectionStateV1.AUTHORITY_VERIFIED

    account = json.loads(_fixture("account.json"))
    account["account"]["is_bot"] = True
    bot_process = _Process(
        _ready(),
        json.dumps(account).encode(),
        _fixture("dialogs_page.json"),
    )
    bot_bridge, bot_lifecycle, _service = _bridge(
        bot_process, prepared_installation_path=tmp_path / "bot-prepared.json"
    )

    with pytest.raises(TelegramMalformedResponse, match="human user account"):
        bot_bridge.refresh(installation_generation=3)
    assert bot_lifecycle.snapshot.state is SourceConnectionStateV1.SETUP
    assert bot_lifecycle.receipts == ()


def test_bridge_rejects_lifecycle_for_a_different_generation(tmp_path: Path) -> None:
    authority = _authority()
    process = _Process()
    service = TelegramOnboardingService(
        authority,
        TelegramOnboardingClientV1(authority, process),
    )
    lifecycle = SourceConnectionLifecycleV1(
        connector_installation_id=authority.connector_installation_id,
        installation_generation=4,
        canary_item_limit=10,
    )

    with pytest.raises(ValueError, match="generations do not match"):
        TelegramSourceOnboardingBridgeV1(
            authority=authority,
            service=service,
            lifecycle=lifecycle,
            session_secret_reference=SourceSecretReferenceV1(
                secret_id="vault://fyralis/telegram/acme/session"
            ),
            run_bounded_canary=lambda _installation, _limit: 0,
            prepared_installation_path=tmp_path / "prepared.json",
            active_installation_path=tmp_path / "active.json",
        )


def test_prepared_installation_is_durable_before_scope_transition(
    tmp_path: Path,
) -> None:
    prepared_path = tmp_path / "prepared.json"

    def fail_scope(
        _before: SourceConnectionSnapshotV1,
        after: SourceConnectionSnapshotV1,
        _receipt: SourceConnectionTransitionReceiptV1,
    ) -> None:
        if after.state is SourceConnectionStateV1.SCOPE_SELECTED:
            raise RuntimeError("injected lifecycle commit failure")

    authority = _authority()
    process = _Process(_ready(), _fixture("account.json"), _fixture("dialogs_page.json"))
    service = TelegramOnboardingService(
        authority,
        TelegramOnboardingClientV1(authority, process),
    )
    lifecycle = SourceConnectionLifecycleV1(
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        canary_item_limit=10,
        commit_transition=fail_scope,
    )
    bridge = TelegramSourceOnboardingBridgeV1(
        authority=authority,
        service=service,
        lifecycle=lifecycle,
        session_secret_reference=SourceSecretReferenceV1(
            secret_id="vault://fyralis/telegram/acme/session"
        ),
        run_bounded_canary=lambda _installation, _limit: 1,
        prepared_installation_path=prepared_path,
        active_installation_path=tmp_path / "active.json",
    )
    bridge.refresh(installation_generation=3)
    bridge.preview_selection(
        installation_generation=3,
        policy=TelegramDialogSelectionPolicyV1(),
    )

    with pytest.raises(RuntimeError, match="injected lifecycle commit failure"):
        bridge.prepare_disabled_installation(
            installation_generation=3,
            policy=TelegramDialogSelectionPolicyV1(),
            direct_message_consent=False,
            non_private_allowed_principal_ids=(PrincipalId("principal:telegram-reader"),),
            telegram_terms_acknowledged=True,
        )

    assert prepared_path.is_file()
    assert b'"enabled":false' in prepared_path.read_bytes()
    assert lifecycle.snapshot.state is SourceConnectionStateV1.AUTHORITY_VERIFIED

    restored_lifecycle = SourceConnectionLifecycleV1.restore(
        snapshot=lifecycle.snapshot,
        receipts=lifecycle.receipts,
    )
    restored_process = _Process(_ready(), _fixture("account.json"), _fixture("dialogs_page.json"))
    restored_service = TelegramOnboardingService(
        authority,
        TelegramOnboardingClientV1(authority, restored_process),
    )
    restored = TelegramSourceOnboardingBridgeV1(
        authority=authority,
        service=restored_service,
        lifecycle=restored_lifecycle,
        session_secret_reference=SourceSecretReferenceV1(
            secret_id="vault://fyralis/telegram/acme/session"
        ),
        run_bounded_canary=lambda installation, limit: (
            1 if not installation.enabled and limit == 10 else -1
        ),
        prepared_installation_path=prepared_path,
        active_installation_path=tmp_path / "active.json",
    )
    with pytest.raises(TelegramSourceOnboardingBridgeError, match="current authority"):
        restored.run_canary(installation_generation=3)

    restored.refresh(installation_generation=3)
    assert restored_lifecycle.snapshot.state is SourceConnectionStateV1.SCOPE_SELECTED
    assert restored.run_canary(installation_generation=3) == 1

    reviewed_lifecycle = SourceConnectionLifecycleV1.restore(
        snapshot=restored_lifecycle.snapshot,
        receipts=restored_lifecycle.receipts,
    )
    reviewed_service = TelegramOnboardingService(
        authority,
        TelegramOnboardingClientV1(
            authority,
            _Process(_ready(), _fixture("account.json"), _fixture("dialogs_page.json")),
        ),
    )
    reviewed = TelegramSourceOnboardingBridgeV1(
        authority=authority,
        service=reviewed_service,
        lifecycle=reviewed_lifecycle,
        session_secret_reference=SourceSecretReferenceV1(
            secret_id="vault://fyralis/telegram/acme/session"
        ),
        run_bounded_canary=lambda _installation, _limit: 1,
        prepared_installation_path=prepared_path,
        active_installation_path=tmp_path / "active.json",
    )
    with pytest.raises(TelegramSourceOnboardingBridgeError, match="current authority"):
        reviewed.mark_ready(installation_generation=3)

    reviewed.refresh(installation_generation=3)
    reviewed.mark_ready(installation_generation=3)
    assert reviewed.activate(installation_generation=3).enabled is True


def test_restart_rejects_changed_account_scope_and_audience(tmp_path: Path) -> None:
    prepared_path = tmp_path / "prepared.json"
    process = _Process(_ready(), _fixture("account.json"), _fixture("dialogs_page.json"))
    bridge, lifecycle, service = _bridge(
        process,
        prepared_installation_path=prepared_path,
    )
    bridge.refresh(installation_generation=3)
    bridge.preview_selection(
        installation_generation=3,
        policy=TelegramDialogSelectionPolicyV1(),
    )
    prepared = bridge.prepare_disabled_installation(
        installation_generation=3,
        policy=TelegramDialogSelectionPolicyV1(),
        direct_message_consent=False,
        non_private_allowed_principal_ids=(PrincipalId("principal:telegram-reader"),),
        telegram_terms_acknowledged=True,
    )
    snapshot = lifecycle.snapshot
    receipts = lifecycle.receipts

    changed_account = json.loads(_fixture("account.json"))
    changed_account["account"]["user_id"] = 900000002
    account_service = TelegramOnboardingService(
        _authority(),
        TelegramOnboardingClientV1(
            _authority(),
            _Process(_ready(), json.dumps(changed_account).encode(), _fixture("dialogs_page.json")),
        ),
    )
    account_bridge = TelegramSourceOnboardingBridgeV1(
        authority=_authority(),
        service=account_service,
        lifecycle=SourceConnectionLifecycleV1.restore(snapshot=snapshot, receipts=receipts),
        session_secret_reference=SourceSecretReferenceV1(
            secret_id="vault://fyralis/telegram/acme/session"
        ),
        run_bounded_canary=lambda _installation, _limit: 0,
        prepared_installation_path=prepared_path,
        active_installation_path=tmp_path / "active.json",
    )
    with pytest.raises(TelegramMalformedResponse, match="account identity changed"):
        account_bridge.refresh(installation_generation=3)

    dialogs = json.loads(_fixture("dialogs_page.json"))
    selected_ids = {item.chat_id for item in prepared.selected_dialogs}
    dialogs["dialogs"] = [
        item for item in dialogs["dialogs"] if item["chat_id"] not in selected_ids
    ]
    scope_authority = _authority()
    scope_service = TelegramOnboardingService(
        scope_authority,
        TelegramOnboardingClientV1(
            scope_authority,
            _Process(_ready(), _fixture("account.json"), json.dumps(dialogs).encode()),
        ),
    )
    scope_bridge = TelegramSourceOnboardingBridgeV1(
        authority=scope_authority,
        service=scope_service,
        lifecycle=SourceConnectionLifecycleV1.restore(snapshot=snapshot, receipts=receipts),
        session_secret_reference=SourceSecretReferenceV1(
            secret_id="vault://fyralis/telegram/acme/session"
        ),
        run_bounded_canary=lambda _installation, _limit: 0,
        prepared_installation_path=prepared_path,
        active_installation_path=tmp_path / "active.json",
    )
    with pytest.raises(TelegramOnboardingError, match="scope is not currently visible"):
        scope_bridge.refresh(installation_generation=3)

    audience_path = tmp_path / "audience-mismatch.json"
    write_telegram_installation_v1(
        audience_path,
        prepared.model_copy(update={"dialog_audiences": prepared.dialog_audiences[:-1]}),
    )
    audience_authority = _authority()
    audience_service = TelegramOnboardingService(
        audience_authority,
        TelegramOnboardingClientV1(audience_authority, _Process()),
    )
    with pytest.raises(TelegramOnboardingError, match="audience does not match"):
        TelegramSourceOnboardingBridgeV1(
            authority=audience_authority,
            service=audience_service,
            lifecycle=SourceConnectionLifecycleV1.restore(
                snapshot=snapshot,
                receipts=receipts,
            ),
            session_secret_reference=SourceSecretReferenceV1(
                secret_id="vault://fyralis/telegram/acme/session"
            ),
            run_bounded_canary=lambda _installation, _limit: 0,
            prepared_installation_path=audience_path,
            active_installation_path=tmp_path / "active-audience.json",
        )

    assert service.installation() == prepared


def test_enabled_artifact_recovers_activation_commit_crash_and_healthy_restart(
    tmp_path: Path,
) -> None:
    prepared_path = tmp_path / "prepared.json"
    active_path = tmp_path / "active.json"
    process = _Process(_ready(), _fixture("account.json"), _fixture("dialogs_page.json"))
    bridge, lifecycle, _service = _bridge(
        process,
        prepared_installation_path=prepared_path,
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

    def fail_active(
        _before: SourceConnectionSnapshotV1,
        after: SourceConnectionSnapshotV1,
        _receipt: SourceConnectionTransitionReceiptV1,
    ) -> None:
        if after.state is SourceConnectionStateV1.ACTIVE:
            raise RuntimeError("injected activation commit failure")

    ready_lifecycle = SourceConnectionLifecycleV1.restore(
        snapshot=lifecycle.snapshot,
        receipts=lifecycle.receipts,
        commit_transition=fail_active,
    )
    ready_service = TelegramOnboardingService(
        _authority(),
        TelegramOnboardingClientV1(
            _authority(),
            _Process(_ready(), _fixture("account.json"), _fixture("dialogs_page.json")),
        ),
    )
    ready_bridge = TelegramSourceOnboardingBridgeV1(
        authority=_authority(),
        service=ready_service,
        lifecycle=ready_lifecycle,
        session_secret_reference=SourceSecretReferenceV1(
            secret_id="vault://fyralis/telegram/acme/session"
        ),
        run_bounded_canary=lambda _installation, _limit: 0,
        prepared_installation_path=prepared_path,
        active_installation_path=active_path,
    )
    ready_bridge.refresh(installation_generation=3)
    with pytest.raises(RuntimeError, match="injected activation commit failure"):
        ready_bridge.activate(installation_generation=3)

    assert ready_lifecycle.snapshot.state is SourceConnectionStateV1.READY
    assert b'"enabled":true' in active_path.read_bytes()

    recovered_lifecycle = SourceConnectionLifecycleV1.restore(
        snapshot=ready_lifecycle.snapshot,
        receipts=ready_lifecycle.receipts,
    )
    recovered_authority = _authority()
    recovered = TelegramSourceOnboardingBridgeV1(
        authority=recovered_authority,
        service=TelegramOnboardingService(
            recovered_authority,
            TelegramOnboardingClientV1(
                recovered_authority,
                _Process(_ready(), _fixture("account.json"), _fixture("dialogs_page.json")),
            ),
        ),
        lifecycle=recovered_lifecycle,
        session_secret_reference=SourceSecretReferenceV1(
            secret_id="vault://fyralis/telegram/acme/session"
        ),
        run_bounded_canary=lambda _installation, _limit: 0,
        prepared_installation_path=prepared_path,
        active_installation_path=active_path,
    )
    assert recovered.requires_authority_refresh is True
    recovered.refresh(installation_generation=3)
    assert recovered_lifecycle.snapshot.state is SourceConnectionStateV1.ACTIVE
    recovered_lifecycle.record_initial_sync_healthy(installation_generation=3)

    healthy_authority = _authority()
    healthy = TelegramSourceOnboardingBridgeV1(
        authority=healthy_authority,
        service=TelegramOnboardingService(
            healthy_authority,
            TelegramOnboardingClientV1(
                healthy_authority,
                _Process(_ready(), _fixture("account.json"), _fixture("dialogs_page.json")),
            ),
        ),
        lifecycle=SourceConnectionLifecycleV1.restore(
            snapshot=recovered_lifecycle.snapshot,
            receipts=recovered_lifecycle.receipts,
        ),
        session_secret_reference=SourceSecretReferenceV1(
            secret_id="vault://fyralis/telegram/acme/session"
        ),
        run_bounded_canary=lambda _installation, _limit: 0,
        prepared_installation_path=prepared_path,
        active_installation_path=active_path,
    )
    healthy.refresh(installation_generation=3)
    assert healthy.lifecycle_snapshot.state is SourceConnectionStateV1.HEALTHY


def test_active_restart_rejects_missing_or_changed_enabled_artifact(tmp_path: Path) -> None:
    prepared_path = tmp_path / "prepared.json"
    active_path = tmp_path / "active.json"
    process = _Process(_ready(), _fixture("account.json"), _fixture("dialogs_page.json"))
    bridge, lifecycle, _service = _bridge(
        process,
        prepared_installation_path=prepared_path,
    )
    bridge.refresh(installation_generation=3)
    policy = TelegramDialogSelectionPolicyV1()
    bridge.preview_selection(installation_generation=3, policy=policy)
    prepared = bridge.prepare_disabled_installation(
        installation_generation=3,
        policy=policy,
        direct_message_consent=False,
        non_private_allowed_principal_ids=(PrincipalId("principal:telegram-reader"),),
        telegram_terms_acknowledged=True,
    )
    bridge.run_canary(installation_generation=3)
    bridge.mark_ready(installation_generation=3)
    bridge.activate(installation_generation=3)
    active_snapshot = lifecycle.snapshot
    active_receipts = lifecycle.receipts

    active_path.unlink()
    missing_authority = _authority()
    with pytest.raises(TelegramSourceOnboardingBridgeError, match="no persisted enabled"):
        TelegramSourceOnboardingBridgeV1(
            authority=missing_authority,
            service=TelegramOnboardingService(
                missing_authority,
                TelegramOnboardingClientV1(missing_authority, _Process()),
            ),
            lifecycle=SourceConnectionLifecycleV1.restore(
                snapshot=active_snapshot,
                receipts=active_receipts,
            ),
            session_secret_reference=SourceSecretReferenceV1(
                secret_id="vault://fyralis/telegram/acme/session"
            ),
            run_bounded_canary=lambda _installation, _limit: 0,
            prepared_installation_path=prepared_path,
            active_installation_path=active_path,
        )

    write_telegram_installation_v1(
        active_path,
        prepared.model_copy(update={"enabled": True, "expected_account_user_id": 900000002}),
    )
    changed_authority = _authority()
    with pytest.raises(TelegramSourceOnboardingBridgeError, match="does not match"):
        TelegramSourceOnboardingBridgeV1(
            authority=changed_authority,
            service=TelegramOnboardingService(
                changed_authority,
                TelegramOnboardingClientV1(changed_authority, _Process()),
            ),
            lifecycle=SourceConnectionLifecycleV1.restore(
                snapshot=active_snapshot,
                receipts=active_receipts,
            ),
            session_secret_reference=SourceSecretReferenceV1(
                secret_id="vault://fyralis/telegram/acme/session"
            ),
            run_bounded_canary=lambda _installation, _limit: 0,
            prepared_installation_path=prepared_path,
            active_installation_path=active_path,
        )
