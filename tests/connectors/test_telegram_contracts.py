from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError

from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.connectors.telegram import (
    TelegramAccountIdentityV1,
    TelegramAuthorizationStateKindV1,
    TelegramChatKindV1,
    TelegramDialogSelectionPolicyV1,
    TelegramDialogSelectionResultV1,
    TelegramInstallationConfigV1,
    TelegramMalformedResponse,
    TelegramOnboardingAuthorityV1,
    TelegramOnboardingClientV1,
    TelegramOnboardingLimitsV1,
    TelegramProcessTransportV1,
    finalize_telegram_installation_v1,
    select_telegram_dialogs_v1,
    telegram_authority_digest_v1,
)
from fyralis.foundation import PrincipalId, SourceInstanceId, TenantId

FIXTURES = Path(__file__).parent / "fixtures" / "telegram" / "contracts_v1"


def _fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


class ScriptedTelegramProcess:
    def __init__(self, *responses: bytes) -> None:
        self._responses = list(responses)
        self.requests: list[bytes] = []

    def exchange(self, request: bytes) -> bytes:
        self.requests.append(request)
        if not self._responses:
            raise AssertionError("unexpected Telegram process request")
        return self._responses.pop(0)


def _secret(name: str) -> EnvironmentSecretReferenceV1:
    return EnvironmentSecretReferenceV1(variable_name=name)


def _authority(**changes: object) -> TelegramOnboardingAuthorityV1:
    values: dict[str, object] = {
        "tenant_id": TenantId("tenant-synthetic"),
        "source_instance_id": SourceInstanceId("telegram:synthetic"),
        "connector_installation_id": "telegram-installation-synthetic",
        "installation_generation": 7,
        "api_id_reference": _secret("FYRALIS_TELEGRAM_API_ID"),
        "api_hash_reference": _secret("FYRALIS_TELEGRAM_API_HASH"),
        "session_encryption_key_reference": _secret("FYRALIS_TELEGRAM_SESSION_KEY"),
        "account_owner_principal_id": PrincipalId("principal:telegram-operator"),
    }
    values.update(changes)
    return TelegramOnboardingAuthorityV1.model_validate(values, strict=True)


def _client(
    process: ScriptedTelegramProcess,
    authority: TelegramOnboardingAuthorityV1 | None = None,
    **changes: object,
) -> TelegramOnboardingClientV1:
    return TelegramOnboardingClientV1(
        authority or _authority(),
        process,
        **changes,  # type: ignore[arg-type]
    )


def test_onboarding_authority_is_closed_and_contains_only_secret_references() -> None:
    authority = _authority()

    assert authority.installation_generation == 7
    assert authority.api_id_reference.variable_name == "FYRALIS_TELEGRAM_API_ID"
    assert not hasattr(authority, "api_id")
    assert not hasattr(authority, "api_hash")
    assert not hasattr(authority, "phone_number")
    assert not hasattr(authority, "session")

    values = authority.model_dump(mode="python")
    values["session"] = SecretStr("never-store-this")
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        TelegramOnboardingAuthorityV1.model_validate(values, strict=True)


def test_authorization_states_are_strict_and_sensitive_prompts_are_redacted() -> None:
    process = ScriptedTelegramProcess(
        _fixture("authorization_qr.json"),
        _fixture("authorization_code.json"),
        _fixture("authorization_password.json"),
    )
    client = _client(process)

    qr = client.authorization_state()
    code = client.authorization_state()
    password = client.authorization_state()

    assert qr.state is TelegramAuthorizationStateKindV1.WAIT_OTHER_DEVICE_CONFIRMATION
    assert qr.qr_link is not None
    assert qr.qr_link.get_secret_value().startswith("tg://login?")
    assert "synthetic-ephemeral-login-token" not in repr(qr)
    assert code.state is TelegramAuthorizationStateKindV1.WAIT_CODE
    assert code.code_delivery_kind == "telegram_message"
    assert code.code_timeout_seconds == 60
    assert password.state is TelegramAuthorizationStateKindV1.WAIT_PASSWORD
    assert password.password_hint == "synthetic hint"
    assert not hasattr(code, "code")
    assert not hasattr(password, "password")
    assert process.requests == [
        b'{"method":"authorization_state","protocol_version":1}',
        b'{"method":"authorization_state","protocol_version":1}',
        b'{"method":"authorization_state","protocol_version":1}',
    ]

    incomplete_code = json.loads(_fixture("authorization_code.json"))
    del incomplete_code["authorization"]["code_timeout_seconds"]
    with pytest.raises(TelegramMalformedResponse, match="malformed authorization_state response"):
        _client(ScriptedTelegramProcess(json.dumps(incomplete_code).encode())).authorization_state()


def test_authorization_actions_send_secrets_only_in_the_process_request() -> None:
    process = ScriptedTelegramProcess(
        _fixture("authorization_qr.json"),
        _fixture("authorization_code.json"),
        _fixture("authorization_password.json"),
        _fixture("authorization_qr.json"),
    )
    client = _client(process)

    client.request_qr_authorization()
    client.set_phone_number(SecretStr("+15550100001"))
    client.submit_authentication_code(SecretStr("12345"))
    client.submit_authentication_password(SecretStr("synthetic-password"))

    assert process.requests == [
        b'{"method":"request_qr_authorization","protocol_version":1}',
        (b'{"method":"set_phone_number","phone_number":"+15550100001","protocol_version":1}'),
        (
            b'{"authentication_code":"12345","method":"submit_authentication_code",'
            b'"protocol_version":1}'
        ),
        (
            b'{"authentication_password":"synthetic-password",'
            b'"method":"submit_authentication_password","protocol_version":1}'
        ),
    ]


def test_account_must_be_a_human_and_dialog_inventory_is_bound_to_it() -> None:
    process = ScriptedTelegramProcess(_fixture("account.json"), _fixture("dialogs_page.json"))
    client = _client(process)

    account = client.verify_account_identity()
    page = client.list_dialogs_page()

    assert isinstance(process, TelegramProcessTransportV1)
    assert account == TelegramAccountIdentityV1(
        user_id=900000001,
        is_bot=False,
        display_name="Synthetic Operator",
        usernames=("synthetic_operator",),
    )
    assert page.account_user_id == account.user_id
    assert len(page.dialogs) == 6
    assert page.dialogs[2].kind is TelegramChatKindV1.SUPERGROUP
    assert page.dialogs[2].is_forum is True
    assert page.dialogs[3].has_protected_content is True
    assert process.requests == [
        b'{"method":"account_identity","protocol_version":1}',
        b'{"method":"dialog_page","protocol_version":1}',
    ]

    bot_payload = json.loads(_fixture("account.json"))
    bot_payload["account"]["is_bot"] = True
    with pytest.raises(TelegramMalformedResponse, match="human user account"):
        _client(ScriptedTelegramProcess(json.dumps(bot_payload).encode())).verify_account_identity()


def test_dialog_inventory_requires_verified_account_and_rejects_substitution() -> None:
    client = _client(ScriptedTelegramProcess(_fixture("dialogs_page.json")))
    with pytest.raises(TelegramMalformedResponse, match="verified account"):
        client.list_dialogs_page()

    substituted = json.loads(_fixture("dialogs_page.json"))
    substituted["account_user_id"] = 900000002
    process = ScriptedTelegramProcess(
        _fixture("account.json"),
        json.dumps(substituted, sort_keys=True).encode(),
    )
    client = _client(process)
    client.verify_account_identity()
    with pytest.raises(TelegramMalformedResponse, match="account identity changed"):
        client.list_dialogs_page()


def test_unknown_version_fields_and_cursor_mismatch_fail_closed() -> None:
    unknown = json.loads(_fixture("account.json"))
    unknown["unexpected"] = True
    with pytest.raises(TelegramMalformedResponse, match="malformed account_identity response"):
        _client(ScriptedTelegramProcess(json.dumps(unknown).encode())).verify_account_identity()

    wrong_version = json.loads(_fixture("account.json"))
    wrong_version["protocol_version"] = 2
    with pytest.raises(TelegramMalformedResponse, match="malformed account_identity response"):
        _client(
            ScriptedTelegramProcess(json.dumps(wrong_version).encode())
        ).verify_account_identity()

    duplicate_version = _fixture("account.json").replace(
        b'"protocol_version": 1',
        b'"protocol_version": 1, "protocol_version": 1',
    )
    with pytest.raises(TelegramMalformedResponse, match="malformed account_identity response"):
        _client(ScriptedTelegramProcess(duplicate_version)).verify_account_identity()

    page = json.loads(_fixture("dialogs_page.json"))
    page["request_cursor"] = "different-cursor"
    process = ScriptedTelegramProcess(
        _fixture("account.json"),
        json.dumps(page).encode(),
    )
    client = _client(process)
    client.verify_account_identity()
    with pytest.raises(TelegramMalformedResponse, match="cursor substitution"):
        client.list_dialogs_page(cursor="expected-cursor")


def test_bulk_policy_selects_groups_channels_and_archives_but_not_dms_or_secrets() -> None:
    process = ScriptedTelegramProcess(_fixture("account.json"), _fixture("dialogs_page.json"))
    client = _client(process)
    client.verify_account_identity()
    page = client.list_dialogs_page()

    selection = select_telegram_dialogs_v1(page.dialogs, TelegramDialogSelectionPolicyV1())

    assert [item.chat_id for item in selection.selected_dialogs] == [
        -100104,
        -100103,
        -106,
        -102,
    ]
    assert selection.unsupported_secret_chat_ids == (105,)
    assert 101 not in {item.chat_id for item in selection.selected_dialogs}


def test_explicit_dm_selection_requires_consent_and_exclusion_wins_in_policy() -> None:
    process = ScriptedTelegramProcess(_fixture("account.json"), _fixture("dialogs_page.json"))
    client = _client(process)
    account = client.verify_account_identity()
    page = client.list_dialogs_page()
    policy = TelegramDialogSelectionPolicyV1(
        explicitly_included_dialog_ids=(101,),
        explicitly_excluded_dialog_ids=(-100103,),
    )
    selection = select_telegram_dialogs_v1(page.dialogs, policy)

    assert 101 in {item.chat_id for item in selection.selected_dialogs}
    assert -100103 not in {item.chat_id for item in selection.selected_dialogs}
    with pytest.raises(ValidationError, match="direct-message consent"):
        finalize_telegram_installation_v1(
            _authority(),
            account,
            selection,
            direct_message_consent=False,
        )

    installation = finalize_telegram_installation_v1(
        _authority(),
        account,
        selection,
        direct_message_consent=True,
    )
    assert isinstance(installation, TelegramInstallationConfigV1)
    assert installation.enabled is False
    assert installation.expected_account_user_id == 900000001
    assert installation.direct_message_consent is True
    assert [item.chat_id for item in installation.selected_dialogs] == [
        -100104,
        -106,
        -102,
        101,
    ]
    assert len(telegram_authority_digest_v1(installation)) == 64


def test_secret_chat_cannot_be_selected_even_when_explicitly_requested() -> None:
    process = ScriptedTelegramProcess(_fixture("account.json"), _fixture("dialogs_page.json"))
    client = _client(process)
    client.verify_account_identity()
    page = client.list_dialogs_page()
    selection = select_telegram_dialogs_v1(
        page.dialogs,
        TelegramDialogSelectionPolicyV1(explicitly_included_dialog_ids=(105,)),
    )

    assert 105 not in {item.chat_id for item in selection.selected_dialogs}
    assert selection.unsupported_secret_chat_ids == (105,)


def test_selection_result_rejects_unstable_or_invalid_secret_chat_identities() -> None:
    with pytest.raises(ValidationError, match="cannot be zero"):
        TelegramDialogSelectionResultV1(
            selected_dialogs=(),
            unsupported_secret_chat_ids=(0,),
        )
    with pytest.raises(ValidationError, match="unique and sorted"):
        TelegramDialogSelectionResultV1(
            selected_dialogs=(),
            unsupported_secret_chat_ids=(105, 104),
        )


def test_installation_revalidates_secret_references_and_digest_covers_limits() -> None:
    process = ScriptedTelegramProcess(_fixture("account.json"), _fixture("dialogs_page.json"))
    client = _client(process)
    account = client.verify_account_identity()
    page = client.list_dialogs_page()
    selection = select_telegram_dialogs_v1(page.dialogs, TelegramDialogSelectionPolicyV1())
    installation = finalize_telegram_installation_v1(
        _authority(),
        account,
        selection,
        direct_message_consent=False,
    )

    invalid = installation.model_dump(mode="python")
    invalid["api_hash_reference"] = invalid["api_id_reference"]
    with pytest.raises(ValidationError, match="secret references must be distinct"):
        TelegramInstallationConfigV1.model_validate(invalid, strict=True)

    changed_limits = installation.model_copy(
        update={"limits": TelegramOnboardingLimitsV1(max_dialogs_per_page=9999)}
    )
    assert telegram_authority_digest_v1(installation) != telegram_authority_digest_v1(
        changed_limits
    )


def test_authority_change_fails_before_process_io() -> None:
    original = _authority()
    changed = _authority(installation_generation=8)
    current = changed
    process = ScriptedTelegramProcess(_fixture("account.json"))
    client = _client(process, original, current_authority=lambda: current)

    with pytest.raises(TelegramMalformedResponse, match="authority changed"):
        client.verify_account_identity()
    assert process.requests == []
