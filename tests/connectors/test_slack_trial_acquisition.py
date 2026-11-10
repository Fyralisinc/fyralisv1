import json
import threading
from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError

from fyralis.connectors.http import (
    EnvironmentSecretReferenceV1,
    SourceHttpLimitsV1,
    SourceJsonResponseV1,
    SourceRuntimeCredentialV1,
)
from fyralis.connectors.runtime import TrialFileCustody
from fyralis.connectors.slack import (
    SlackAcquisitionError,
    SlackClientV1,
    SlackInstallationConfigV1,
    SlackTrialLimitsV1,
)
from tests.connectors.test_source_http import mock_source

FIXTURES = Path(__file__).parent / "fixtures" / "slack" / "trial_v1"


def config(base_url: str, **changes: object) -> SlackInstallationConfigV1:
    values: dict[str, object] = {
        "tenant_id": "tenant-synthetic",
        "source_instance_id": "slack:synthetic",
        "connector_installation_id": "slack-installation-synthetic",
        "installation_generation": 3,
        "enabled": True,
        "base_url": base_url,
        "expected_workspace_id": "T-SYNTHETIC",
        "credential_reference": EnvironmentSecretReferenceV1(variable_name="FYRALIS_SLACK_TOKEN"),
        "allowed_channel_ids": frozenset({"C-ALLOWED"}),
        "oldest_timestamp": "1704067200.000000",
        "http_limits": SourceHttpLimitsV1(),
        "limits": SlackTrialLimitsV1(),
    }
    values.update(changes)
    return SlackInstallationConfigV1.model_validate(values, strict=True)


def fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def test_slack_capture_is_allowlisted_paginated_and_includes_thread_replies(tmp_path) -> None:
    responses = [
        (200, {}, fixture("auth.json")),
        (200, {}, fixture("channels_page_1.json")),
        (200, {}, fixture("channels_page_2.json")),
        (200, {}, fixture("history_page_1.json")),
        (200, {}, fixture("history_page_2.json")),
        (200, {}, fixture("replies.json")),
    ]
    with mock_source(responses) as (base_url, requests):
        summary = SlackClientV1(
            config(base_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic-slack")),
            sleep=lambda _: None,
        ).capture(TrialFileCustody(tmp_path))

    paths = [path for path, _ in requests]
    assert paths[0] == "/api/auth.test"
    assert paths[1].startswith("/api/conversations.list?")
    assert "cursor=channels-next" in paths[2]
    assert "channel=C-ALLOWED" in paths[3]
    assert "cursor=history-next" in paths[4]
    assert paths[5].startswith("/api/conversations.replies?")
    assert "ts=1704067201.000000" in paths[5]
    assert summary.workspace_id == "T-SYNTHETIC"
    assert summary.channels == 1
    assert summary.history_pages == 2
    assert summary.thread_pages == 1
    assert summary.messages_seen == 3
    assert len(list((tmp_path / "raw").glob("*.json"))) == 6


def test_slack_rejects_wrong_workspace_missing_allowlist_and_disabled_config(tmp_path) -> None:
    wrong_auth = json.dumps({"ok": True, "team_id": "T-OTHER", "user_id": "U1"}).encode()
    with (
        mock_source([(200, {}, wrong_auth)]) as (base_url, _),
        pytest.raises(SlackAcquisitionError, match="workspace identity"),
    ):
        SlackClientV1(
            config(base_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        ).capture(TrialFileCustody(tmp_path / "wrong-workspace"))

    with (
        mock_source(
            [(200, {}, fixture("auth.json")), (200, {}, fixture("channels_missing.json"))]
        ) as (base_url, _),
        pytest.raises(SlackAcquisitionError, match="allowlisted channel"),
    ):
        SlackClientV1(
            config(base_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        ).capture(TrialFileCustody(tmp_path / "missing-channel"))

    with pytest.raises(SlackAcquisitionError, match="disabled"):
        SlackClientV1(
            config("http://127.0.0.1:7001", enabled=False),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        ).capture(TrialFileCustody(tmp_path / "disabled"))


def test_slack_disabled_selection_probe_is_exact_and_bounded() -> None:
    metadata = json.dumps(
        {
            "ok": True,
            "channel": {
                "id": "C-ALLOWED",
                "name": "general",
                "is_im": False,
                "is_mpim": False,
                "is_private": False,
            },
        }
    ).encode()
    history = json.dumps(
        {
            "ok": True,
            "messages": [{"type": "message", "ts": "1704067201.000000"}],
            "has_more": False,
            "response_metadata": {"next_cursor": ""},
        }
    ).encode()
    with mock_source(
        [(200, {}, fixture("auth.json")), (200, {}, metadata), (200, {}, history)]
    ) as (base_url, requests):
        count = SlackClientV1(
            config(base_url, enabled=False),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic-slack")),
            sleep=lambda _: None,
        ).probe_disabled_selection(item_limit=2)

    assert count == 1
    paths = [path for path, _ in requests]
    assert paths == [
        "/api/auth.test",
        "/api/conversations.info?channel=C-ALLOWED",
        "/api/conversations.history?channel=C-ALLOWED&inclusive=true&limit=2&oldest=1704067200.000000",
    ]


def test_slack_disabled_selection_probe_rejects_enabled_or_wrong_resource() -> None:
    with pytest.raises(SlackAcquisitionError, match="requires a disabled"):
        SlackClientV1(
            config("http://127.0.0.1:7001"),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        ).probe_disabled_selection(item_limit=1)

    metadata = json.dumps(
        {"ok": True, "channel": {"id": "C-OTHER", "name": "other"}}
    ).encode()
    with (
        mock_source([(200, {}, fixture("auth.json")), (200, {}, metadata)]) as (
            base_url,
            _,
        ),
        pytest.raises(SlackAcquisitionError, match="different conversation"),
    ):
        SlackClientV1(
            config(base_url, enabled=False),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        ).probe_disabled_selection(item_limit=1)


def test_slack_contract_defaults_off_and_requires_explicit_bounds() -> None:
    disabled = config("http://127.0.0.1:7001", enabled=False)
    assert disabled.enabled is False
    with pytest.raises(ValidationError):
        config("http://127.0.0.1:7001", allowed_channel_ids=frozenset())
    with pytest.raises(ValidationError):
        SlackTrialLimitsV1(max_requests=0)
    assert SlackTrialLimitsV1().acquisition_workers == 1
    with pytest.raises(ValidationError):
        SlackTrialLimitsV1(acquisition_workers=17)
    with pytest.raises(ValidationError, match="greater than zero"):
        config("http://127.0.0.1:7001", oldest_timestamp="0.000000")


def test_slack_capture_parallelizes_conversations_but_keeps_a_deterministic_manifest(
    tmp_path,
) -> None:
    configuration = config(
        "http://127.0.0.1:7001",
        allowed_channel_ids=frozenset({"C-ONE", "C-TWO"}),
        limits=SlackTrialLimitsV1(acquisition_workers=2),
    )
    client = SlackClientV1(
        configuration,
        SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
    )
    histories_started = threading.Barrier(2, timeout=2)

    def response(value: object) -> SourceJsonResponseV1:
        raw = json.dumps(value, sort_keys=True).encode()
        return SourceJsonResponseV1(raw=raw, payload=json.loads(raw))

    def get(path: str, query: object = None) -> SourceJsonResponseV1:
        if path == "/api/auth.test":
            return response({"ok": True, "team_id": "T-SYNTHETIC", "user_id": "U-1"})
        if path == "/api/conversations.list":
            return response(
                {
                    "ok": True,
                    "channels": [{"id": "C-TWO"}, {"id": "C-ONE"}],
                    "response_metadata": {"next_cursor": ""},
                }
            )
        assert path == "/api/conversations.history"
        histories_started.wait()
        return response(
            {
                "ok": True,
                "messages": [],
                "response_metadata": {"next_cursor": ""},
            }
        )

    client._http.get = get  # type: ignore[method-assign]
    custody = TrialFileCustody(tmp_path)
    summary = client.capture(custody)

    assert summary.channels == 2
    assert custody.verify_sealed().resource_ids == (
        "channel-inventory",
        "history:C-ONE",
        "history:C-TWO",
        "identity",
    )


def test_slack_capture_root_rejects_installation_generation_change_before_http(tmp_path) -> None:
    capture = TrialFileCustody(tmp_path)
    with mock_source(
        [
            (200, {}, fixture("auth.json")),
            (200, {}, fixture("channels_page_2.json")),
            (200, {}, fixture("history_page_2.json")),
        ]
    ) as (base_url, _):
        SlackClientV1(
            config(base_url), SourceRuntimeCredentialV1(secret=SecretStr("synthetic"))
        ).capture(capture)
        bound_base_url = base_url

    with pytest.raises(SlackAcquisitionError, match="capture authority"):
        SlackClientV1(
            config(bound_base_url, installation_generation=4),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        ).capture(TrialFileCustody(tmp_path))

    with pytest.raises(SlackAcquisitionError, match="capture authority"):
        SlackClientV1(
            config(bound_base_url, allowed_channel_ids=frozenset({"C-OTHER"})),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        ).capture(TrialFileCustody(tmp_path))
