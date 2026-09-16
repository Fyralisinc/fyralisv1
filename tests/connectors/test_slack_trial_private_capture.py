import hashlib
import json

import pytest
from pydantic import SecretStr

from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.runtime import TrialFileCustody, TrialObservationSpool
from fyralis.connectors.slack import (
    SlackAcquisitionError,
    SlackClientV1,
    normalize_slack_capture_v1,
    slack_configuration_digest_v1,
)
from tests.support.connectors_slack_trial_acquisition import config
from tests.support.connectors_source_http import mock_source


def _response(value: object) -> tuple[int, dict[str, str], bytes]:
    return 200, {}, json.dumps(value, sort_keys=True).encode()


def test_selected_private_dm_and_group_dm_capture_normalize_with_typed_containers(
    tmp_path,
) -> None:
    responses = [
        _response(
            {
                "ok": True,
                "team_id": "T-SYNTHETIC",
                "team": "Synthetic",
                "user_id": "U-CONSENTING",
            }
        ),
        _response(
            {
                "ok": True,
                "channel": {"id": "D-DIRECT", "is_im": True, "user": "U-OTHER"},
            }
        ),
        _response(
            {
                "ok": True,
                "channel": {
                    "id": "G-PRIVATE",
                    "name": "leadership",
                    "is_private": True,
                    "is_member": True,
                },
            }
        ),
        _response({"ok": True, "channel": {"id": "M-GROUP", "is_mpim": True}}),
        _response(
            {
                "ok": True,
                "messages": [
                    {
                        "type": "message",
                        "user": "U-1",
                        "text": "Direct update",
                        "ts": "1.1",
                        "reply_count": 1,
                    }
                ],
                "response_metadata": {"next_cursor": ""},
            }
        ),
        _response(
            {
                "ok": True,
                "messages": [
                    {
                        "type": "message",
                        "user": "U-2",
                        "text": "Private update",
                        "ts": "2.2",
                    }
                ],
                "response_metadata": {"next_cursor": ""},
            }
        ),
        _response(
            {
                "ok": True,
                "messages": [
                    {"type": "message", "user": "U-3", "text": "Group update", "ts": "3.3"}
                ],
                "response_metadata": {"next_cursor": ""},
            }
        ),
        _response(
            {
                "ok": True,
                "messages": [
                    {
                        "type": "message",
                        "user": "U-1",
                        "text": "Direct update",
                        "ts": "1.1",
                    },
                    {
                        "type": "message",
                        "user": "U-OTHER",
                        "text": "Direct reply",
                        "ts": "1.2",
                        "thread_ts": "1.1",
                    },
                ],
                "response_metadata": {"next_cursor": ""},
            }
        ),
    ]
    capture = TrialFileCustody(tmp_path / "capture")
    with mock_source(responses) as (base_url, requests):
        configuration = config(
            base_url,
            allowed_channel_ids=frozenset({"G-PRIVATE", "D-DIRECT", "M-GROUP"}),
            conversation_kinds=frozenset(
                {"private_channel", "direct_message", "group_direct_message"}
            ),
        )
        summary = SlackClientV1(
            configuration,
            SourceRuntimeCredentialV1(secret=SecretStr("xoxp-synthetic")),
        ).capture(capture)

    assert [request.split("?", 1)[0] for request, _ in requests[1:4]] == [
        "/api/conversations.info",
        "/api/conversations.info",
        "/api/conversations.info",
    ]
    assert {request.split("channel=", 1)[1] for request, _ in requests[1:4]} == {
        "D-DIRECT",
        "G-PRIVATE",
        "M-GROUP",
    }
    assert summary.channels == 3
    spool = TrialObservationSpool(tmp_path / "spool", capture.verify_sealed())
    normalized = normalize_slack_capture_v1(capture, configuration, spool)
    spool.seal(skips=normalized.skip_reasons, truncations=normalized.truncation_reasons)
    observations = spool.read_verified()

    assert normalized.staged == 4
    assert normalized.skip_reasons == ("thread_parent_duplicate:1",)
    by_container = {item.container_claim.reference_value: item for item in observations}
    assert by_container["G-PRIVATE"].container_claim.display_name == "leadership"
    assert by_container["D-DIRECT"].container_claim.display_name == "Direct message with U-OTHER"
    assert by_container["M-GROUP"].container_claim.display_name == "Group direct message M-GROUP"
    assert {dict(item.attributes)["slack_conversation_kind"] for item in observations} == {
        "private_channel",
        "direct_message",
        "group_direct_message",
    }


def test_private_capture_rejects_bot_authority_before_inventory(tmp_path) -> None:
    auth = _response(
        {
            "ok": True,
            "team_id": "T-SYNTHETIC",
            "user_id": "U-BOT",
            "bot_id": "B-1",
        }
    )
    with (
        mock_source([auth]) as (base_url, requests),
        pytest.raises(SlackAcquisitionError, match="user OAuth token"),
    ):
        SlackClientV1(
            config(
                base_url,
                allowed_channel_ids=frozenset({"D-DIRECT"}),
                conversation_kinds=frozenset({"direct_message"}),
            ),
            SourceRuntimeCredentialV1(secret=SecretStr("xoxb-synthetic")),
        ).capture(TrialFileCustody(tmp_path))
    assert len(requests) == 1


def test_public_only_configuration_keeps_pre_private_digest_semantics() -> None:
    configuration = config("http://127.0.0.1:7001")
    legacy = configuration.model_dump(mode="json", exclude={"enabled", "conversation_kinds"})
    legacy["limits"].pop("acquisition_workers")
    legacy["http_limits"].pop("minimum_request_interval_milliseconds")
    legacy["allowed_channel_ids"] = sorted(configuration.allowed_channel_ids)
    raw = json.dumps(legacy, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()

    assert slack_configuration_digest_v1(configuration) == hashlib.sha256(raw).hexdigest()


def test_private_selected_metadata_reads_are_bounded_before_http(tmp_path) -> None:
    configuration = config(
        "http://127.0.0.1:7001",
        allowed_channel_ids=frozenset({"D-1", "D-2"}),
        conversation_kinds=frozenset({"direct_message"}),
        limits=config("http://127.0.0.1:7001").limits.model_copy(update={"max_inventory_pages": 1}),
    )
    with pytest.raises(SlackAcquisitionError, match="request bound"):
        SlackClientV1(
            configuration,
            SourceRuntimeCredentialV1(secret=SecretStr("xoxp-synthetic")),
        ).capture(TrialFileCustody(tmp_path))
