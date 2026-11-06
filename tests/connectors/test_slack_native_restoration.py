from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from fyralis.connectors.runtime import (
    AcquisitionResourceV1,
    NormalizationOutputV1,
    RawCaptureMessageV3,
    RawDeliveryV1,
)
from fyralis.connectors.slack import (
    SlackAcquisitionError,
    SlackProviderFreeAcquisitionConfigV1,
    SlackResourceClientV1,
    normalize_slack_raw_v3,
    slack_acquisition_installation_v1,
    slack_initial_public_resources_v1,
)
from fyralis.ingestion import deserialize_normalized_envelope
from tests.connectors.test_slack_governed_acquisition import (
    NOW,
    _authority,
    _config,
    _credential,
    _fixture,
)
from tests.connectors.test_source_http import mock_source


def _resource(configuration: SlackProviderFreeAcquisitionConfigV1) -> AcquisitionResourceV1:
    installation = slack_acquisition_installation_v1(
        configuration.authority,
        authority_digest="a" * 64,
        credential_reference="secret://synthetic/slack/token",
    )
    return slack_initial_public_resources_v1(
        installation, authority=configuration.authority, as_of=NOW
    )[0]


def _normalize(raw: bytes, **changes: str) -> tuple[NormalizationOutputV1, ...]:
    message = RawCaptureMessageV3(
        schema_version="raw-capture-message-v3",
        tenant_id="tenant-synthetic",
        source_instance_id="slack:synthetic",
        connector_installation_id="slack-installation-synthetic",
        installation_generation=3,
        capture_id="3" * 32,
        captured_at=NOW,
        ingress_kind=changes.get("ingress_kind", "slack_poll"),
        resource_kind=changes.get("resource_kind", "slack_channel_history"),
        resource_id=changes.get("resource_id", "channel/C-ALLOWED/history"),
        stream_name="fyralis.v1.raw.slack",
        object_key=f"raw/v3/{'4' * 64}",
        object_content_digest=hashlib.sha256(raw).hexdigest(),
        object_content_length=len(raw),
    )
    return normalize_slack_raw_v3(
        message,
        raw,
        RawDeliveryV1(stream_name="fyralis.v1.raw.slack", partition=0, offset=1, message=b"native"),
        authority=_authority(),
    )


def test_native_pagination_keeps_exact_bytes_and_retries_within_budget() -> None:
    sleeps: list[float] = []
    first_raw = _fixture("history_page_1.json")
    second_raw = _fixture("history_page_2.json")
    with mock_source(
        [
            (200, {}, _fixture("auth.json")),
            (429, {"Retry-After": "2"}, b"private provider error"),
            (200, {}, first_raw),
            (200, {}, second_raw),
        ]
    ) as (base_url, requests):
        configuration = _config(base_url)
        client = SlackResourceClientV1(
            configuration,
            _credential(),
            current_authority=lambda: configuration.authority,
            sleep=sleeps.append,
        )
        resource = _resource(configuration)
        first = client.fetch(resource, cursor=None)
        second = client.fetch(resource, cursor=first.next_cursor)

    assert first.raw_response == first_raw and second.raw_response == second_raw
    assert first.raw_digest == hashlib.sha256(first_raw).hexdigest()
    assert first.next_cursor and not first.complete
    assert second.next_cursor is None and second.complete
    assert sleeps == [2.0]
    assert requests[1] == requests[2]
    assert parse_qs(urlsplit(requests[3][0]).query)["cursor"] == [first.next_cursor]


@pytest.mark.parametrize(
    "body",
    [
        b'{"ok":false,"error":"invalid_cursor","secret":"synthetic-slack-token"}',
        b'{"ok":true,"messages":[{}, {}, {}]}',
        b'{"ok":true,"messages":[{"ts":"invalid"}]}',
    ],
)
def test_native_bad_page_fails_secret_safe_then_explicit_retry_can_complete(body: bytes) -> None:
    with mock_source(
        [
            (200, {}, _fixture("auth.json")),
            (200, {}, body),
            (200, {}, _fixture("history_page_2.json")),
        ]
    ) as (base_url, _requests):
        configuration = _config(base_url)
        client = SlackResourceClientV1(
            configuration, _credential(), current_authority=lambda: configuration.authority
        )
        resource = _resource(configuration)
        with pytest.raises(SlackAcquisitionError) as error:
            client.fetch(resource, cursor="expired")
        assert "synthetic-slack-token" not in str(error.value)
        assert body.decode() not in str(error.value)
        corrected = client.fetch(resource, cursor=None)
    assert corrected.complete


def test_native_file_scope_denial_is_custodied_as_an_explicit_control() -> None:
    denial = json.dumps(
        {
            "error": "missing_scope",
            "needed": "files:read",
            "ok": False,
            "provided": "channels:history",
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    resource_id = "file/C-ALLOWED/1790869700.000000/F-SYNTHETIC"
    with mock_source([(200, {}, _fixture("auth.json")), (200, {}, denial)]) as (
        base_url,
        _requests,
    ):
        configuration = _config(base_url)
        page = SlackResourceClientV1(
            configuration,
            _credential(),
            current_authority=lambda: configuration.authority,
        ).fetch(
            _resource(configuration).model_copy(update={"resource_id": resource_id}), cursor=None
        )

    assert page.resource_kind == "slack_message_file_inaccessible"
    assert page.raw_response == denial
    output = _normalize(
        denial,
        resource_kind="slack_message_file_inaccessible",
        resource_id=resource_id,
    )[0]
    assert output.kind.value == "control"
    assert json.loads(output.payload)["reason"] == "file_read_scope_unavailable"


def test_native_v3_replay_is_credential_free_deterministic_and_deduplicates() -> None:
    payload = json.loads(_fixture("history_page_1.json"))
    payload["messages"].append(payload["messages"][0])
    raw = json.dumps(payload).encode()
    first = _normalize(raw)
    assert first == _normalize(raw)
    assert len(first) == 2
    envelope = deserialize_normalized_envelope(first[0].payload)
    assert envelope.normalized_at == NOW
    assert envelope.producer_versions.parser_version == "slack-json-v1"
    payload["messages"][-1] = {**payload["messages"][0], "text": "conflicting revision"}
    with pytest.raises(ValueError, match="conflicting content"):
        _normalize(json.dumps(payload).encode())


@pytest.mark.parametrize(
    "changes",
    [
        {"ingress_kind": "mcp_tool_call"},
        {
            "resource_kind": "slack_mcp_channel_history",
            "resource_id": "channel/C-ALLOWED/mcp/history",
        },
        {
            "resource_kind": "slack_mcp_thread_replies",
            "resource_id": "channel/C-ALLOWED/mcp/thread/1704067201.000000",
        },
    ],
)
def test_native_normalizer_retires_mcp_ingress_and_resource_kinds(changes: dict[str, str]) -> None:
    with pytest.raises(ValueError, match=r"unsupported|malformed"):
        _normalize(_fixture("history_page_1.json"), **changes)


def test_slack_source_has_no_mcp_imports_or_acquisition_modules() -> None:
    source = Path(__file__).parents[2] / "src" / "fyralis" / "connectors" / "slack"
    assert not list(source.glob("mcp_*.py"))
    for path in source.glob("*.py"):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                assert not any(
                    part == "mcp" or part.startswith("mcp_")
                    for part in (node.module or "").split(".")
                ), path
            elif isinstance(node, ast.Import):
                assert not any(
                    part == "mcp" or part.startswith("mcp_")
                    for alias in node.names
                    for part in alias.name.split(".")
                ), path
