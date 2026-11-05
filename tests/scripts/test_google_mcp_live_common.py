from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError

from fyralis.connectors.gmail import GmailMcpIngestionV1
from fyralis.connectors.mcp import (
    McpInstallationAuthorityV1,
    McpRuntimeCredentialV1,
    McpToolCatalogV1,
    McpToolDefinitionV1,
)
from fyralis.connectors.runtime import RawCustodyConflict
from scripts.google_mcp_live_common import (
    GoogleMcpLiveSettingsV1,
    LocalConfirmedBroker,
    LocalRawObjects,
    external_output_root,
    load_protected_config,
    verify_google_token,
    verify_selected_profile,
)
from scripts.run_gmail_mcp_live_qualification import (
    GmailMcpLiveConfigV1,
)
from scripts.run_gmail_mcp_live_qualification import (
    _receipt as gmail_receipt,
)
from scripts.run_gmail_mcp_live_qualification import (
    main as gmail_main,
)
from scripts.run_google_calendar_mcp_live_qualification import (
    GoogleCalendarMcpLiveConfigV1,
)
from tests.connectors.test_gmail_mcp_ingestion import (
    NOW,
)
from tests.connectors.test_gmail_mcp_ingestion import (
    _authority as gmail_authority,
)
from tests.connectors.test_gmail_mcp_ingestion import (
    _catalog as gmail_catalog,
)
from tests.connectors.test_gmail_mcp_ingestion import (
    _Client as GmailClient,
)
from tests.connectors.test_google_calendar_mcp_ingestion import (
    _authority as calendar_authority,
)


def _settings(*, scopes: tuple[str, ...]) -> GoogleMcpLiveSettingsV1:
    return GoogleMcpLiveSettingsV1(
        agentic_oauth_client=True,
        credential_variable="FYRALIS_GOOGLE_TEST_ACCESS_TOKEN",
        expected_principal_email="disposable@example.com",
        expected_scopes=scopes,
        comparison_join_key="a" * 64,
    )


def _catalog(*, annotations: dict[str, object] | None = None) -> McpToolCatalogV1:
    return McpToolCatalogV1(
        protocol_version="2025-06-18",
        server_name="official-google-test",
        server_version="1",
        tools=(
            McpToolDefinitionV1(
                name="read_item",
                input_schema={"type": "object"},
                annotations=annotations or {"readOnlyHint": True, "destructiveHint": False},
            ),
        ),
    )


def _authority(catalog: McpToolCatalogV1) -> McpInstallationAuthorityV1:
    return McpInstallationAuthorityV1(
        enabled=True,
        tenant_id="tenant-test",
        source_instance_id="source-test",
        connector_installation_id="install-test",
        installation_generation=1,
        source_type="test",
        protocol_mode="modern",
        server_url="https://example.googleapis.com/mcp/v1",
        credential_reference="secret://google/test",
        allowed_tool_names=("read_item",),
        expected_tool_profile_digest=catalog.profile_digest(("read_item",)),
    )


def test_live_settings_reject_non_agentic_or_write_capable_scope() -> None:
    with pytest.raises(ValidationError, match="agentic OAuth client"):
        GoogleMcpLiveSettingsV1(
            agentic_oauth_client=False,
            credential_variable="FYRALIS_GOOGLE_TEST_ACCESS_TOKEN",
            expected_principal_email="disposable@example.com",
            expected_scopes=("https://www.googleapis.com/auth/gmail.readonly",),
            comparison_join_key="a" * 64,
        )
    with pytest.raises(ValidationError, match="read-only"):
        _settings(scopes=("https://www.googleapis.com/auth/gmail.modify",))


def test_exact_calendar_live_configuration_accepts_freebusy_scope() -> None:
    authority = calendar_authority()
    live = GoogleMcpLiveSettingsV1(
        agentic_oauth_client=True,
        credential_variable="FYRALIS_GOOGLE_CALENDAR_MCP_ACCESS_TOKEN",
        expected_principal_email=authority.verified_principal_email,
        expected_scopes=(
            "https://www.googleapis.com/auth/calendar.calendarlist.readonly",
            "https://www.googleapis.com/auth/calendar.events.freebusy",
            "https://www.googleapis.com/auth/calendar.events.readonly",
            "https://www.googleapis.com/auth/userinfo.email",
        ),
        comparison_join_key="a" * 64,
    )

    assert GoogleCalendarMcpLiveConfigV1(authority=authority, live=live).live == live


def test_selected_profile_requires_pinned_digest_and_read_only_annotations() -> None:
    catalog = _catalog()
    authority = _authority(catalog)
    assert verify_selected_profile(catalog, authority) == authority.expected_tool_profile_digest

    unsafe = _catalog(annotations={"readOnlyHint": False, "destructiveHint": False})
    changed_authority = _authority(unsafe)
    with pytest.raises(ValueError, match="not annotated read-only"):
        verify_selected_profile(unsafe, changed_authority)

    changed = catalog.model_copy(update={"server_version": "2"})
    with pytest.raises(ValueError, match="profile changed"):
        verify_selected_profile(changed, authority)
    assert verify_selected_profile(changed, authority, enforce_pin=False) == changed.profile_digest(
        ("read_item",)
    )


def test_private_configuration_and_external_output_guards(tmp_path: Path) -> None:
    config = tmp_path / "settings.json"
    config.write_text(
        _settings(
            scopes=(
                "https://www.googleapis.com/auth/gmail.readonly",
                "https://www.googleapis.com/auth/userinfo.email",
            )
        ).model_dump_json(),
        encoding="utf-8",
    )
    config.chmod(0o644)
    with pytest.raises(ValueError, match="permissions"):
        load_protected_config(config, GoogleMcpLiveSettingsV1)
    config.chmod(0o600)
    assert load_protected_config(config, GoogleMcpLiveSettingsV1).agentic_oauth_client

    output = external_output_root(tmp_path / "external-output")
    assert output.stat().st_mode & 0o777 == 0o700


def test_local_raw_custody_is_write_once_private_and_rejects_traversal(tmp_path: Path) -> None:
    objects = LocalRawObjects(tmp_path / "raw")
    content = b'{"sanitized":"fixture"}'
    digest = hashlib.sha256(content).hexdigest()
    key = f"raw/v3/{digest}"
    receipt = objects.put_if_absent(key, content, digest)
    path = tmp_path / "raw" / key
    assert receipt.content_digest == digest
    assert objects.read(key) == content
    assert path.stat().st_mode & 0o777 == 0o600
    with pytest.raises(RawCustodyConflict, match="identity"):
        objects.put_if_absent("raw/v3/../../escape.json", content, digest)


def test_token_verification_checks_principal_and_all_actual_scopes() -> None:
    settings = _settings(
        scopes=(
            "https://www.googleapis.com/auth/gmail.readonly",
            "https://www.googleapis.com/auth/userinfo.email",
        )
    )
    credential = McpRuntimeCredentialV1(bearer_token=SecretStr("synthetic-secret"))

    class Response:
        content = b"{}"

        def raise_for_status(self) -> None:
            return None

        def json(self) -> object:
            return {
                "email": "disposable@example.com",
                "scope": " ".join(settings.expected_scopes),
            }

    class Client:
        def __init__(self, **kwargs: object) -> None:
            assert kwargs == {"timeout": 15, "follow_redirects": False, "trust_env": False}

        async def __aenter__(self) -> Client:
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        async def post(self, url: str, **kwargs: object) -> Response:
            assert url == "https://oauth2.googleapis.com/tokeninfo"
            assert kwargs["data"] == {"access_token": "synthetic-secret"}
            return Response()

    asyncio.run(verify_google_token(settings, credential, client_factory=Client))

    class WriteScopeResponse(Response):
        def json(self) -> object:
            value = super().json()
            assert isinstance(value, dict)
            value["scope"] += " https://www.googleapis.com/auth/gmail.modify"
            return value

    class WriteScopeClient(Client):
        async def post(self, url: str, **kwargs: object) -> WriteScopeResponse:
            return WriteScopeResponse()

    with pytest.raises(ValueError, match="write-capable"):
        asyncio.run(verify_google_token(settings, credential, client_factory=WriteScopeClient))


def test_no_receipt_fixture_contains_provider_payload() -> None:
    settings = _settings(scopes=("https://www.googleapis.com/auth/gmail.readonly",))
    value = json.loads(settings.model_dump_json())
    assert "access_token" not in value


def test_gmail_runner_replays_sealed_local_custody_without_token_or_network(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fyralis.connectors.gmail import GmailMcpIngestionV1
    from scripts.google_mcp_live_common import LocalConfirmedBroker, seal_result

    catalog = gmail_catalog()
    authority = gmail_authority(catalog=catalog)
    output = tmp_path / "gmail-mcp-output"
    result = asyncio.run(
        GmailMcpIngestionV1(
            authority,
            GmailClient(catalog),
            current_authority=lambda: authority,
            objects=LocalRawObjects(output / "raw"),
            broker=LocalConfirmedBroker(output / "broker"),
        ).ingest(observed_at=NOW)
    )
    settings = _settings(
        scopes=(
            "https://www.googleapis.com/auth/gmail.readonly",
            "https://www.googleapis.com/auth/userinfo.email",
        )
    ).model_copy(
        update={
            "credential_variable": "FYRALIS_GOOGLE_GMAIL_MCP_ACCESS_TOKEN",
            "expected_principal_email": authority.verified_mailbox_address,
        }
    )
    config = GmailMcpLiveConfigV1(authority=authority, live=settings)
    seal_result(output, result=result, receipt=gmail_receipt(config, result, stage="capture"))
    before = (output / "qualification-receipt.json").read_bytes()
    configuration = tmp_path / "gmail-mcp-config.json"
    configuration.write_text(config.model_dump_json(), encoding="utf-8")
    configuration.chmod(0o600)
    monkeypatch.delenv("FYRALIS_GOOGLE_GMAIL_MCP_ACCESS_TOKEN", raising=False)

    assert (
        gmail_main(
            [
                "replay-only",
                "--configuration",
                str(configuration),
                "--output-root",
                str(output),
            ]
        )
        == 0
    )
    assert (output / "qualification-receipt.json").read_bytes() == before


def test_gmail_receipt_records_label_selection_without_exposing_query_text(tmp_path: Path) -> None:
    catalog = gmail_catalog()
    source = gmail_authority(catalog=catalog).source.model_copy(
        update={"label_ids": ("Label_Atlas",)}
    )
    authority = gmail_authority(catalog=catalog, source=source)
    client = GmailClient(catalog)
    result = asyncio.run(
        GmailMcpIngestionV1(
            authority,
            client,
            current_authority=lambda: authority,
            objects=LocalRawObjects(tmp_path / "raw"),
            broker=LocalConfirmedBroker(tmp_path / "broker"),
        ).ingest(observed_at=NOW)
    )
    settings = _settings(
        scopes=(
            "https://www.googleapis.com/auth/gmail.readonly",
            "https://www.googleapis.com/auth/userinfo.email",
        )
    ).model_copy(
        update={
            "credential_variable": "FYRALIS_GOOGLE_GMAIL_MCP_ACCESS_TOKEN",
            "expected_principal_email": authority.verified_mailbox_address,
        }
    )

    receipt = gmail_receipt(
        GmailMcpLiveConfigV1(authority=authority, live=settings),
        result,
        stage="capture",
    )

    assert receipt.coverage["label_filter_applied"] is True
    assert receipt.coverage["selected_label_count"] == 1
    assert receipt.coverage["search_query_sha256"] == hashlib.sha256(
        b'label:"Atlas"'
    ).hexdigest()
    assert "Atlas" not in receipt.model_dump_json()
