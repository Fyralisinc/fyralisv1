from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError

from fyralis.connectors.gmail import (
    GmailAcquisitionError,
    GmailAcquisitionLimitsV1,
    GmailAuthorizationModeV1,
    GmailHistoryExpired,
    GmailInstallationConfigV1,
    GmailMailboxV1,
    GmailMalformedResponse,
    GmailReadOnlyClientV1,
)
from fyralis.connectors.http import (
    EnvironmentSecretReferenceV1,
    SourceHttpLimitsV1,
    SourceRuntimeCredentialV1,
)
from tests.connectors.test_source_http import mock_source

FIXTURES = Path(__file__).parent / "fixtures" / "gmail" / "contracts_v1"
READONLY_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"


def _fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def _mailbox(address: str = "operator@example.invalid") -> GmailMailboxV1:
    return GmailMailboxV1(
        email_address=address,
        owner_principal_id=f"principal:{address.casefold()}",
    )


def _configuration(base_url: str, **changes: object) -> GmailInstallationConfigV1:
    values: dict[str, object] = {
        "tenant_id": "tenant-synthetic",
        "source_instance_id": "gmail:synthetic",
        "connector_installation_id": "gmail-installation-synthetic",
        "installation_generation": 3,
        "enabled": True,
        "api_url": base_url,
        "credential_reference": EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_GMAIL_ACCESS_TOKEN"
        ),
        "authorization_mode": GmailAuthorizationModeV1.USER_OAUTH,
        "granted_scopes": (READONLY_SCOPE,),
        "selected_mailboxes": (_mailbox(),),
        "limits": GmailAcquisitionLimitsV1(page_size=2),
        "http_limits": SourceHttpLimitsV1(max_attempts=1),
    }
    values.update(changes)
    return GmailInstallationConfigV1.model_validate(values, strict=True)


def _client(
    configuration: GmailInstallationConfigV1,
    credential: SourceRuntimeCredentialV1 | None = None,
    **kwargs: object,
) -> GmailReadOnlyClientV1:
    return GmailReadOnlyClientV1(
        configuration,
        credential or SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        credential_mailbox_address="operator@example.invalid",
        **kwargs,  # type: ignore[arg-type]
    )


def test_installation_is_disabled_by_default_strict_and_readonly() -> None:
    configuration = GmailInstallationConfigV1(
        tenant_id="tenant-synthetic",
        source_instance_id="gmail:synthetic",
        connector_installation_id="gmail-installation-synthetic",
        installation_generation=3,
        credential_reference=EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_GMAIL_ACCESS_TOKEN"
        ),
        authorization_mode=GmailAuthorizationModeV1.USER_OAUTH,
        granted_scopes=(READONLY_SCOPE,),
        selected_mailboxes=(_mailbox(),),
    )

    assert configuration.enabled is False
    assert configuration.api_url == "https://gmail.googleapis.com"
    assert configuration.granted_scopes == (READONLY_SCOPE,)
    assert configuration.include_spam_trash is False
    assert not hasattr(configuration, "credential")

    values = configuration.model_dump(mode="python")
    values["unexpected"] = True
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        GmailInstallationConfigV1.model_validate(values, strict=True)

    for scopes in (
        ("https://mail.google.com/",),
        ("https://www.googleapis.com/auth/gmail.metadata",),
        (READONLY_SCOPE, "https://www.googleapis.com/auth/gmail.modify"),
    ):
        with pytest.raises(ValidationError, match=r"gmail\.readonly"):
            _configuration("http://127.0.0.1:43123", granted_scopes=scopes)


def test_mailboxes_are_normalized_unique_sorted_and_authorization_mode_is_explicit() -> None:
    configuration = _configuration(
        "http://127.0.0.1:43123",
        authorization_mode=GmailAuthorizationModeV1.DOMAIN_WIDE_DELEGATION,
        selected_mailboxes=(
            _mailbox("Second@Example.Invalid"),
            _mailbox("first@example.invalid"),
        ),
    )
    assert configuration.authorization_mode is GmailAuthorizationModeV1.DOMAIN_WIDE_DELEGATION
    assert [item.email_address for item in configuration.selected_mailboxes] == [
        "first@example.invalid",
        "second@example.invalid",
    ]

    with pytest.raises(ValidationError, match="unique"):
        _configuration(
            "http://127.0.0.1:43123",
            selected_mailboxes=(_mailbox(), _mailbox("OPERATOR@example.invalid")),
        )
    with pytest.raises(ValidationError, match="exactly one mailbox"):
        _configuration(
            "http://127.0.0.1:43123",
            selected_mailboxes=(_mailbox(), _mailbox("second@example.invalid")),
        )


@pytest.mark.parametrize(
    "api_url",
    [
        "https://example.invalid",
        "http://10.0.0.5:8080",
        "http://localhost:8080",
        "http://user:secret@127.0.0.1:8080",
        "http://127.0.0.1:8080/gmail",
        "https://gmail.googleapis.com?token=secret",
    ],
)
def test_api_origin_is_exact_production_or_literal_loopback(api_url: str) -> None:
    with pytest.raises(ValidationError, match=r"Gmail API|loopback"):
        _configuration(api_url)


def test_disabled_connector_rejects_before_http_and_never_renders_secret() -> None:
    token = "synthetic-gmail-token-never-log"
    credential = SourceRuntimeCredentialV1(secret=SecretStr(token))
    with mock_source([]) as (base_url, requests):
        client = _client(
            _configuration(base_url, enabled=False),
            credential,
        )
        with pytest.raises(GmailAcquisitionError, match="disabled"):
            client.verify_mailbox("operator@example.invalid")

    assert requests == []
    assert token not in repr(client)
    assert token not in credential.model_dump_json()


def test_profile_verification_is_mailbox_bound_and_strict() -> None:
    token = "synthetic-gmail-token-never-log"
    with mock_source([(200, {}, _fixture("profile.json"))]) as (base_url, requests):
        client = _client(
            _configuration(base_url),
            SourceRuntimeCredentialV1(secret=SecretStr(token)),
        )
        profile = client.verify_mailbox("operator@example.invalid")

    assert profile.email_address == "operator@example.invalid"
    assert profile.messages_total == 42
    assert profile.threads_total == 17
    assert profile.history_id == "987654321"
    assert requests == [
        (
            "/gmail/v1/users/operator%40example.invalid/profile",
            f"Bearer {token}",
        )
    ]

    mismatch = (
        b'{"emailAddress":"other@example.invalid","messagesTotal":1,'
        b'"threadsTotal":1,"historyId":"9"}'
    )
    with mock_source([(200, {}, mismatch)]) as (base_url, _):
        client = _client(
            _configuration(base_url),
        )
        with pytest.raises(GmailAcquisitionError, match="profile does not match"):
            client.verify_mailbox("operator@example.invalid")

    unknown = (
        b'{"emailAddress":"operator@example.invalid","messagesTotal":1,'
        b'"threadsTotal":1,"historyId":"9","unknown":true}'
    )
    with mock_source([(200, {}, unknown)]) as (base_url, _):
        client = _client(
            _configuration(base_url),
        )
        with pytest.raises(GmailMalformedResponse, match="profile fields"):
            client.verify_mailbox("operator@example.invalid")


def test_unselected_mailbox_rejects_before_http() -> None:
    with mock_source([]) as (base_url, requests):
        client = _client(
            _configuration(base_url),
        )
        with pytest.raises(GmailAcquisitionError, match="not selected"):
            client.verify_mailbox("other@example.invalid")
    assert requests == []


def test_runtime_credential_is_bound_to_one_selected_mailbox() -> None:
    with mock_source([]) as (base_url, requests):
        configuration = _configuration(
            base_url,
            authorization_mode=GmailAuthorizationModeV1.DOMAIN_WIDE_DELEGATION,
            selected_mailboxes=(
                _mailbox(),
                _mailbox("second@example.invalid"),
            ),
        )
        client = _client(configuration)
        with pytest.raises(GmailAcquisitionError, match="credential is not bound"):
            client.verify_mailbox("second@example.invalid")
    assert requests == []


def test_message_page_is_bounded_exact_and_preserves_raw_response() -> None:
    with mock_source([(200, {}, _fixture("messages_page.json"))]) as (base_url, requests):
        configuration = _configuration(
            base_url,
            query="after:2026/01/01 -label:draft",
            label_ids=("INBOX", "IMPORTANT"),
            include_spam_trash=True,
        )
        client = _client(
            configuration,
        )
        page = client.list_messages_page("operator@example.invalid", page_token="opaque-page-1")

    assert page.raw_response == _fixture("messages_page.json")
    assert [(item.message_id, item.thread_id) for item in page.messages] == [
        ("message-001", "thread-001"),
        ("message-002", "thread-002"),
    ]
    assert page.next_page_token == "opaque-page-2"
    assert page.result_size_estimate == 3
    assert requests == [
        (
            "/gmail/v1/users/operator%40example.invalid/messages?maxResults=2"
            "&includeSpamTrash=true&q=after%3A2026%2F01%2F01+-label%3Adraft"
            "&labelIds=IMPORTANT&labelIds=INBOX&pageToken=opaque-page-1"
            "&fields=messages%28id%2CthreadId%29%2CnextPageToken%2CresultSizeEstimate",
            "Bearer synthetic",
        )
    ]


def test_message_page_rejects_conflicting_duplicate_and_unknown_fields() -> None:
    conflict = (
        b'{"messages":[{"id":"same","threadId":"thread-1"},'
        b'{"id":"same","threadId":"thread-2"}],"resultSizeEstimate":2}'
    )
    with mock_source([(200, {}, conflict)]) as (base_url, _):
        client = _client(
            _configuration(base_url),
        )
        with pytest.raises(GmailMalformedResponse, match="conflicting duplicate"):
            client.list_messages_page("operator@example.invalid")

    unknown = b'{"messages":[],"resultSizeEstimate":0,"trace":"private"}'
    with mock_source([(200, {}, unknown)]) as (base_url, _):
        client = _client(
            _configuration(base_url),
        )
        with pytest.raises(GmailMalformedResponse, match="message-page fields"):
            client.list_messages_page("operator@example.invalid")


def test_history_page_preserves_specific_changes_and_expired_cursor_is_typed() -> None:
    with mock_source([(200, {}, _fixture("history_page.json"))]) as (base_url, requests):
        client = _client(
            _configuration(base_url),
        )
        page = client.list_history_page(
            "operator@example.invalid",
            start_history_id="987654300",
            page_token="opaque-history-1",
        )

    assert page.raw_response == _fixture("history_page.json")
    assert page.history_id == "987654330"
    assert page.next_page_token == "opaque-history-2"
    assert [item.history_id for item in page.records] == ["987654310", "987654320"]
    assert page.records[0].messages_added[0].message_id == "message-003"
    assert page.records[0].labels_added[0].label_ids == ("IMPORTANT", "INBOX")
    assert page.records[1].messages_deleted[0].message_id == "message-001"
    assert page.records[1].labels_removed[0].label_ids == ("INBOX",)
    assert requests[0][0].startswith(
        "/gmail/v1/users/operator%40example.invalid/history?maxResults=2"
        "&startHistoryId=987654300&pageToken=opaque-history-1&fields="
    )

    with mock_source([(404, {}, b'{"error":{"message":"history expired"}}')]) as (
        base_url,
        _,
    ):
        client = _client(
            _configuration(base_url),
        )
        with pytest.raises(GmailHistoryExpired, match="full resync") as caught:
            client.list_history_page("operator@example.invalid", start_history_id="987654300")
        assert "history expired" not in str(caught.value)


def test_history_inputs_and_bounds_fail_before_returning_partial_data() -> None:
    with mock_source([]) as (base_url, requests):
        client = _client(_configuration(base_url))
        for invalid in ("", "-1", "abc", "1 2"):
            with pytest.raises(ValueError, match="history ID"):
                client.list_history_page("operator@example.invalid", start_history_id=invalid)
    assert requests == []

    too_many = (
        b'{"messages":[{"id":"1","threadId":"t1"},'
        b'{"id":"2","threadId":"t2"},{"id":"3","threadId":"t3"}],'
        b'"resultSizeEstimate":3}'
    )
    with mock_source([(200, {}, too_many)]) as (base_url, _):
        client = _client(
            _configuration(base_url, limits=GmailAcquisitionLimitsV1(page_size=2)),
        )
        with pytest.raises(GmailMalformedResponse, match="page size"):
            client.list_messages_page("operator@example.invalid")

    out_of_order = b'{"history":[{"id":"12"},{"id":"11"}],"historyId":"13"}'
    with mock_source([(200, {}, out_of_order)]) as (base_url, _):
        client = _client(_configuration(base_url))
        with pytest.raises(GmailMalformedResponse, match="strictly increasing"):
            client.list_history_page("operator@example.invalid", start_history_id="10")


def test_authentication_and_ambiguous_access_fail_safely() -> None:
    with mock_source([(401, {}, b'{"error":{"message":"private credential"}}')]) as (
        base_url,
        _,
    ):
        client = _client(_configuration(base_url))
        with pytest.raises(GmailAcquisitionError, match="authentication failed") as caught:
            client.verify_mailbox("operator@example.invalid")
        assert "private credential" not in str(caught.value)

    with mock_source([(403, {}, b'{"error":{"message":"private policy"}}')]) as (
        base_url,
        _,
    ):
        client = _client(_configuration(base_url))
        with pytest.raises(GmailAcquisitionError, match="access or existence is unknown"):
            client.list_messages_page("operator@example.invalid")

    with mock_source([(403, {}, b'{"error":{"message":"private policy"}}')]) as (
        base_url,
        _,
    ):
        client = _client(_configuration(base_url))
        with pytest.raises(GmailAcquisitionError, match="access or existence is unknown") as caught:
            client.list_history_page("operator@example.invalid", start_history_id="987654300")
        assert not isinstance(caught.value, GmailHistoryExpired)


def test_current_installation_generation_is_rechecked_after_http() -> None:
    configured = _configuration("http://127.0.0.1:43123")
    changed = configured.model_copy(update={"installation_generation": 4})
    authorities = iter((configured, changed))
    with mock_source([(200, {}, _fixture("profile.json"))]) as (base_url, _):
        configured = configured.model_copy(update={"api_url": base_url})
        changed = changed.model_copy(update={"api_url": base_url})
        authorities = iter((configured, changed))
        client = _client(
            configured,
            current_configuration=lambda: next(authorities),
        )
        with pytest.raises(GmailAcquisitionError, match="authority changed"):
            client.verify_mailbox("operator@example.invalid")


def test_http_rate_limit_retry_is_bounded_by_shared_source_client() -> None:
    sleeps: list[float] = []
    with mock_source(
        [
            (429, {"Retry-After": "2"}, b'{"private":"not logged"}'),
            (200, {}, _fixture("profile.json")),
        ]
    ) as (base_url, requests):
        client = _client(
            _configuration(
                base_url,
                http_limits=SourceHttpLimitsV1(max_attempts=2, max_retry_after_seconds=5),
            ),
            sleep=sleeps.append,
        )
        assert client.verify_mailbox("operator@example.invalid").history_id == "987654321"

    assert sleeps == [2.0]
    assert len(requests) == 2


def test_sanitized_fixtures_are_digest_locked() -> None:
    manifest = json.loads((FIXTURES / "manifest.json").read_text(encoding="utf-8"))
    for filename, expected_digest in manifest["files"].items():
        assert hashlib.sha256((FIXTURES / filename).read_bytes()).hexdigest() == expected_digest
    joined = b"".join((FIXTURES / name).read_bytes() for name in sorted(manifest["files"]))
    assert b"gmail.com" not in joined
    assert b"tenant-acme" not in joined
    assert b'@example.com"' not in joined
