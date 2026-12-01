from __future__ import annotations

import json
import shutil

import pytest
from pydantic import SecretStr

from fyralis.app import source_onboarding_slack_canary as canary
from fyralis.connectors.http import SourceHttpLimitsV1, SourceRuntimeCredentialV1
from fyralis.connectors.runtime import (
    NormalizationOutputKindV1,
    TrialCustodyConflict,
    TrialFileCustody,
)
from fyralis.connectors.slack import SlackAcquisitionError
from fyralis.foundation import AccessLabel
from fyralis.ingestion import deserialize_normalized_envelope
from tests.app.test_source_onboarding_slack_notion_native import _slack
from tests.connectors.test_source_http import mock_source


def responses(*, messages=None, identity=None, conversation=None):
    return [
        (200, {}, json.dumps(value).encode())
        for value in [
            identity or {"ok": True, "team_id": "T-SYNTHETIC", "user_id": "U-1"},
            {"ok": True, "channel": conversation or {"id": "C-ALLOWED", "name": "general"}},
            {
                "ok": True,
                "messages": messages
                if messages is not None
                else [{"ts": "1704067300.0", "user": "U-1", "text": "Work update"}],
                "has_more": False,
            },
        ]
    ]


def run(root, configuration, *, current=None, item_limit=2):
    return canary.capture_slack_onboarding_canary_v1(
        configuration=configuration,
        credential=SourceRuntimeCredentialV1(secret=SecretStr("fixture-token")),
        root=root,
        current_configuration=current or (lambda: configuration),
        item_limit=item_limit,
    )


def test_work_is_sealed_parsed_and_same_review_restarts_without_provider_reads(
    tmp_path, monkeypatch
):
    previews = []
    normalize = canary.normalize_slack_raw_v3

    def observe(*args, **kwargs):
        outputs = normalize(*args, **kwargs)
        previews.extend(
            deserialize_normalized_envelope(item.payload).root
            for item in outputs
            if item.kind is NormalizationOutputKindV1.NORMALIZED_ENVELOPE
        )
        return outputs

    monkeypatch.setattr(canary, "normalize_slack_raw_v3", observe)
    with mock_source(responses()) as (base_url, requests):
        configuration = _slack(base_url)
        assert run(tmp_path, configuration) == 1
        assert run(tmp_path, configuration) == 1
    assert len(requests) == 3
    assert "oldest=1704067200.000000" in requests[2][0]
    assert "limit=2" in requests[2][0]
    assert all("Work update" in item.payload.content for item in previews)
    assert all(item.payload.author_locator == "slack:user:U-1" for item in previews)
    assert configuration.enabled is False
    assert TrialFileCustody(tmp_path).verify_sealed().source_type == "slack"


def test_restricted_preview_preserves_exact_compartments(tmp_path, monkeypatch):
    authorities = []
    normalize = canary.normalize_slack_raw_v3

    def observe(*args, **kwargs):
        authorities.append(kwargs["authority"])
        return normalize(*args, **kwargs)

    monkeypatch.setattr(canary, "normalize_slack_raw_v3", observe)
    with mock_source(
        responses(conversation={"id": "C-ALLOWED", "is_private": True, "is_member": True})
    ) as (base_url, requests):
        configuration = _slack(base_url)
        selected = configuration.selected_conversations[0].model_copy(
            update={
                "conversation_kind": "private_channel",
                "access": AccessLabel(
                    tenant_id=configuration.tenant_id,
                    required_compartments=frozenset({"slack.private:C-ALLOWED", "employee:U-1"}),
                ),
            }
        )
        configuration = configuration.model_copy(
            update={
                "selected_conversations": (selected,),
                "conversation_kinds": frozenset({"private_channel"}),
            }
        )
        assert run(tmp_path, configuration) == 1
    assert len(requests) == 3
    assert authorities[0].restricted_conversations == (selected,)
    assert configuration.enabled is False


@pytest.mark.parametrize(
    "failure",
    [
        "workspace",
        "user",
        "bot",
        "kind",
        "member",
        "message",
        "oldest",
        "count",
        "characters",
        "http-size",
    ],
)
def test_native_scope_identity_and_work_failures_do_not_seal(tmp_path, failure):
    identity = {"ok": True, "team_id": "T-SYNTHETIC", "user_id": "U-1"}
    conversation = {"id": "C-ALLOWED", "is_private": True, "is_member": True}
    messages = [{"ts": "1704067300.0", "text": "Work"}]
    if failure == "workspace":
        identity["team_id"] = "other"
    elif failure == "user":
        identity["user_id"] = None
    elif failure == "bot":
        identity["bot_id"] = "B-1"
    elif failure == "kind":
        conversation["is_private"] = False
    elif failure == "member":
        conversation["is_member"] = False
    elif failure == "message":
        messages[0]["edited"] = "invalid"
    elif failure == "oldest":
        messages[0]["ts"] = "1.0"
    elif failure == "count":
        messages *= 3
    elif failure == "http-size":
        messages[0]["text"] = "x" * 2048
    else:
        messages[0]["text"] = "x" * 100001
    with mock_source(
        responses(messages=messages, identity=identity, conversation=conversation)
    ) as (base_url, requests):
        configuration = _slack(base_url)
        if failure == "http-size":
            configuration = configuration.model_copy(
                update={"http_limits": SourceHttpLimitsV1(max_response_bytes=1024, max_attempts=1)}
            )
        selected = configuration.selected_conversations[0].model_copy(
            update={
                "conversation_kind": "private_channel",
                "access": AccessLabel(
                    tenant_id=configuration.tenant_id,
                    required_compartments=frozenset({"slack.private:C-ALLOWED"}),
                ),
            }
        )
        configuration = configuration.model_copy(
            update={
                "selected_conversations": (selected,),
                "conversation_kinds": frozenset({"private_channel"}),
            }
        )
        with pytest.raises((ValueError, SlackAcquisitionError)):
            run(tmp_path, configuration)
    assert len(requests) == (
        1 if failure in {"workspace", "user", "bot"} else 2 if failure in {"kind", "member"} else 3
    )
    assert not TrialFileCustody(tmp_path).is_sealed()


def test_corrupt_or_copied_review_and_changed_configuration_are_rejected(tmp_path):
    root = tmp_path / "review-1"
    with mock_source(responses()) as (base_url, requests):
        configuration = _slack(base_url)
        assert run(root, configuration) == 1
        with pytest.raises(SlackAcquisitionError, match="authority changed"):
            run(
                root,
                configuration,
                current=lambda: configuration.model_copy(update={"enabled": True}),
            )
        copied = tmp_path / "review-2"
        shutil.copytree(root, copied)
        with pytest.raises(TrialCustodyConflict, match="authority"):
            run(copied, configuration)
        next((root / "raw").glob("*.json")).write_bytes(b"tampered")
        with pytest.raises(TrialCustodyConflict, match="raw object"):
            run(root, configuration)
    assert len(requests) == 3
