"""Exhausted read outages retain retry authority across every Google SDK wrapper."""

from email.message import Message
from types import SimpleNamespace
from urllib.error import HTTPError

import pytest
from pydantic import SecretStr

from fyralis.app.source_transport_recovery import retryable_source_transport_failure
from fyralis.connectors.google_drive.client import GoogleDriveProviderFreeClientV1
from fyralis.connectors.google_drive.content import GoogleDriveContentFamilyV1
from fyralis.connectors.google_workspace.dwd import GoogleWorkspaceDwdTokenIssuerV1
from fyralis.connectors.http import (
    SourceHttpLimitsV1,
    SourceHttpUnavailable,
    SourceRuntimeCredentialV1,
)
from tests.connectors.test_gmail_contracts import _client as gmail_client
from tests.connectors.test_gmail_contracts import _configuration as gmail_config
from tests.connectors.test_google_calendar_contracts import (
    _client as calendar_client,
)
from tests.connectors.test_google_calendar_contracts import (
    _configuration as calendar_config,
)
from tests.connectors.test_google_drive_provider_free_inventory import _config as drive_config
from tests.connectors.test_google_workspace_dwd import (
    GMAIL_READONLY_SCOPE,
    CapturingOpener,
    authority,
    private_key_pem,
    service_account_json,
)
from tests.connectors.test_source_http import mock_source


@pytest.mark.parametrize(
    "path",
    ["gmail", "calendar", "changes", "stable_root", "file", "doc", "permissions", "root", "crawl"],
)
def test_read_outage_preserves_typed_retry_and_provider_deadline(path):
    with mock_source([(429, {"Retry-After": "10"}, b"private-provider-error")]) as (
        origin,
        requests,
    ):
        with pytest.raises(SourceHttpUnavailable) as caught:
            if path == "gmail":
                gmail_client(gmail_config(origin))._get("operator@example.invalid", "profile")
            elif path == "calendar":
                calendar_client(calendar_config(origin))._get(
                    "/calendar/v3/users/me/calendarList",
                    query={},
                    collection="calendar_list",
                    access_error="unavailable",
                )
            else:
                config = drive_config(origin)
                client = GoogleDriveProviderFreeClientV1(
                    config,
                    SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
                    current_authority=lambda: config.authority,
                )
                expected = config.authority
                root = expected.selected_roots[0]
                calls = {
                    "changes": lambda: client.fetch_change_page(root.root_file_id, "cursor"),
                    "stable_root": lambda: client.capture_selected_root_consistently(
                        root.root_file_id
                    ),
                    "file": lambda: client._read_file(
                        expected,
                        root,
                        SimpleNamespace(
                            content_family=GoogleDriveContentFamilyV1.TEXT, file_id="file"
                        ),
                        inventory_digest="a" * 64,
                    ),
                    "doc": lambda: client._read_google_doc(
                        expected, root, "doc", inventory_digest=None
                    ),
                    "permissions": lambda: client._read_permissions("doc"),
                    "root": lambda: client.crawl_selected_root(root.root_file_id),
                    "crawl": lambda: client._crawl_selected_root(expected, root, pages=None),
                }
                calls[path]()
        assert caught.value.retry_after_seconds == 10
        assert retryable_source_transport_failure(caught.value)
        assert "private-provider-error" not in str(caught.value)
        assert len(requests) == 1


def test_dwd_safe_assertion_exchange_retains_exhausted_rate_limit():
    headers = Message()
    headers["Retry-After"] = "10"
    error = HTTPError("https://oauth2.googleapis.com/token", 429, "unavailable", headers, None)
    config = authority(http_limits=SourceHttpLimitsV1(max_attempts=1))
    opener = CapturingOpener([error])
    issuer = GoogleWorkspaceDwdTokenIssuerV1(
        config,
        key_loader=lambda _: service_account_json(private_key_pem()),
        current_authority=lambda: config,
        opener=opener,
    )
    with pytest.raises(SourceHttpUnavailable) as caught:
        issuer.credential("alice@example.com", (GMAIL_READONLY_SCOPE,))
    assert caught.value.retry_after_seconds == 10
    assert retryable_source_transport_failure(caught.value)
    assert len(opener.requests) == 1


@pytest.mark.parametrize(
    "status,header",
    [(401, None), (403, None), (400, None), (429, None), (429, "301"), (503, "not-a-delay")],
)
def test_dwd_terminal_failure_cannot_be_classified_as_outage(status, header):
    from fyralis.connectors.google_workspace.dwd import GoogleWorkspaceDwdError

    headers = Message()
    if header is not None:
        headers["Retry-After"] = header
    config = authority(http_limits=SourceHttpLimitsV1(max_attempts=2))
    opener = CapturingOpener([HTTPError(config.token_url, status, "failure", headers, None)])
    issuer = GoogleWorkspaceDwdTokenIssuerV1(
        config,
        key_loader=lambda _: service_account_json(private_key_pem()),
        current_authority=lambda: config,
        opener=opener,
        sleep=lambda _: None,
    )
    with pytest.raises(GoogleWorkspaceDwdError) as caught:
        issuer.credential("alice@example.com", (GMAIL_READONLY_SCOPE,))
    assert not retryable_source_transport_failure(caught.value)
    assert len(opener.requests) == 1


@pytest.mark.parametrize(
    "error",
    [
        TimeoutError(),
        HTTPError("https://oauth2.googleapis.com/token", 503, "failure", Message(), None),
    ],
)
def test_dwd_exhaustion_then_explicit_provider_correction_does_not_cache_failure(error):
    config = authority(http_limits=SourceHttpLimitsV1(max_attempts=2))
    opener = CapturingOpener(
        [
            error,
            error,
            b'{"access_token":"synthetic-corrected","expires_in":3600,"token_type":"Bearer"}',
        ]
    )
    sleeps = []
    issuer = GoogleWorkspaceDwdTokenIssuerV1(
        config,
        key_loader=lambda _: service_account_json(private_key_pem()),
        current_authority=lambda: config,
        opener=opener,
        sleep=sleeps.append,
    )
    with pytest.raises(SourceHttpUnavailable) as caught:
        issuer.credential("alice@example.com", (GMAIL_READONLY_SCOPE,))
    assert caught.value.retry_after_seconds == 2
    assert sleeps == [1]
    assert (
        issuer.credential("alice@example.com", (GMAIL_READONLY_SCOPE,)).secret.get_secret_value()
        == "synthetic-corrected"
    )
    assert len(opener.requests) == 3


def test_dwd_valid_retry_after_waits_then_mints_only_current_authority():
    config = authority(http_limits=SourceHttpLimitsV1(max_attempts=2))
    headers = Message()
    headers["Retry-After"] = "10"
    opener = CapturingOpener(
        [
            HTTPError(config.token_url, 503, "unavailable", headers, None),
            b'{"access_token":"synthetic","expires_in":3600,"token_type":"Bearer"}',
        ]
    )
    sleeps = []
    issuer = GoogleWorkspaceDwdTokenIssuerV1(
        config,
        key_loader=lambda _: service_account_json(private_key_pem()),
        current_authority=lambda: config,
        opener=opener,
        sleep=sleeps.append,
    )
    issuer.credential("alice@example.com", (GMAIL_READONLY_SCOPE,))
    assert sleeps == [10] and len(opener.requests) == 2
    assert all(
        request.method == "POST" and "?" not in request.full_url for request in opener.requests
    )


def test_dwd_authority_change_during_retry_prevents_another_assertion_exchange():
    from fyralis.connectors.google_workspace.dwd import GoogleWorkspaceDwdError

    config = authority(http_limits=SourceHttpLimitsV1(max_attempts=2))
    current = [config]
    opener = CapturingOpener([TimeoutError()])

    def changed(_):
        current[0] = config.model_copy(update={"authority_generation": 2})

    issuer = GoogleWorkspaceDwdTokenIssuerV1(
        config,
        key_loader=lambda _: service_account_json(private_key_pem()),
        current_authority=lambda: current[0],
        opener=opener,
        sleep=changed,
    )
    with pytest.raises(GoogleWorkspaceDwdError, match="authority changed") as caught:
        issuer.credential("alice@example.com", (GMAIL_READONLY_SCOPE,))
    assert not retryable_source_transport_failure(caught.value)
    assert len(opener.requests) == 1
