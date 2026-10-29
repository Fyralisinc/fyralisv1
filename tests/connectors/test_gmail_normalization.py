from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path

import pytest

from fyralis.connectors.gmail import (
    GmailBodyRoleV1,
    GmailNormalizationError,
    GmailNormalizationLimitsV1,
    normalize_gmail_message_bundle_v1,
)

FIXTURES = Path(__file__).parent / "fixtures" / "gmail" / "contracts_v1"


def _fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def _canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def _bundle(
    message: bytes | None = None,
    *,
    attachment: bytes | None = None,
    extra: dict[str, object] | None = None,
) -> bytes:
    message = message or _fixture("message_normalization.json")
    attachments: list[dict[str, object]] = []
    if attachment is not None or message == _fixture("message_normalization.json"):
        attachment = attachment or _fixture("attachment.json")
        attachments.append(
            {
                "attachment_id": "attachment-001",
                "filename": "decision.txt",
                "mime_type": "text/plain",
                "part_id": "1",
                "provider_response_base64": base64.b64encode(attachment).decode(),
                "provider_response_sha256": hashlib.sha256(attachment).hexdigest(),
            }
        )
    value: dict[str, object] = {
        "attachments": attachments,
        "history_id": "987654340",
        "installation_generation": 3,
        "mailbox_address": "operator@example.invalid",
        "message_id": "message-003",
        "message_response_base64": base64.b64encode(message).decode(),
        "message_response_sha256": hashlib.sha256(message).hexdigest(),
        "schema_version": "gmail-raw-message-bundle-v1",
        "thread_id": "thread-001",
    }
    value.update(extra or {})
    return _canonical(value)


def test_normalizes_exact_custody_into_deterministic_message_dossier() -> None:
    raw = _bundle()
    dossier = normalize_gmail_message_bundle_v1(raw)

    assert dossier.schema_version == "gmail-message-dossier-v1"
    assert dossier.mailbox_address == "operator@example.invalid"
    assert dossier.message_id == "message-003"
    assert dossier.thread_id == "thread-001"
    assert dossier.history_id == "987654340"
    assert dossier.internal_date_milliseconds == 1_793_224_800_000
    assert dossier.label_ids == ("IMPORTANT", "INBOX")
    assert [(item.name, item.value) for item in dossier.headers] == [
        ("From", "sender@example.invalid"),
        ("To", "operator@example.invalid"),
        ("Subject", "Synthetic decision"),
    ]
    assert [(item.role, item.content) for item in dossier.body_blocks] == [
        (GmailBodyRoleV1.AUTHORED, "Synthetic body.")
    ]
    assert len(dossier.attachments) == 1
    assert (
        dossier.attachments[0].decoded_content_sha256
        == hashlib.sha256(b"Synthetic attachment.").hexdigest()
    )
    assert dossier.raw_bundle_sha256 == hashlib.sha256(raw).hexdigest()
    assert dossier.model_dump_json() == normalize_gmail_message_bundle_v1(raw).model_dump_json()


def test_html_is_sanitized_without_fetching_or_executing_active_content() -> None:
    dossier = normalize_gmail_message_bundle_v1(_bundle(_fixture("message_html.json")))

    assert len(dossier.body_blocks) == 1
    content = dossier.body_blocks[0].content
    assert content == "Hello, Atlas 🚀 team!\nReview the launch plan."
    assert "script" not in content.casefold()
    assert "tracker" not in content.casefold()
    assert "https://" not in content


def test_plain_alternative_wins_and_quote_signature_regions_are_preserved() -> None:
    dossier = normalize_gmail_message_bundle_v1(_bundle(_fixture("message_alternative.json")))

    assert [(item.role, item.content) for item in dossier.body_blocks] == [
        (GmailBodyRoleV1.AUTHORED, "Approved for launch."),
        (GmailBodyRoleV1.QUOTED, "On Tue, Atlas wrote:\n> Please approve."),
        (GmailBodyRoleV1.SIGNATURE, "-- \nSarthak"),
    ]
    assert "HTML duplicate" not in "\n".join(item.content for item in dossier.body_blocks)


def test_declared_charset_and_duplicate_headers_are_preserved_deterministically() -> None:
    message = json.loads(_fixture("message_html.json"))
    payload = message["payload"]
    body = "café".encode("iso-8859-1")
    payload["mimeType"] = "text/plain"
    payload["body"] = {
        "data": base64.urlsafe_b64encode(body).decode().rstrip("="),
        "size": len(body),
    }
    payload["headers"] = [
        {"name": "Content-Type", "value": "text/plain; charset=iso-8859-1"},
        {"name": "Received", "value": "first"},
        {"name": "Received", "value": "second"},
    ]

    dossier = normalize_gmail_message_bundle_v1(_bundle(_canonical(message)))

    assert dossier.body_blocks[0].content == "café"
    assert [(item.name, item.value) for item in dossier.headers][-2:] == [
        ("Received", "first"),
        ("Received", "second"),
    ]


def test_semantic_revision_ignores_raw_json_formatting_but_custody_digest_does_not() -> None:
    compact = _bundle()
    value = json.loads(compact)
    pretty = json.dumps(value, indent=2).encode()

    first = normalize_gmail_message_bundle_v1(compact)
    second = normalize_gmail_message_bundle_v1(pretty)

    assert first.semantic_revision_sha256 == second.semantic_revision_sha256
    assert first.raw_bundle_sha256 != second.raw_bundle_sha256


def test_semantic_revision_ignores_provider_json_formatting_volatility() -> None:
    compact = normalize_gmail_message_bundle_v1(_bundle())
    pretty_message = json.dumps(
        json.loads(_fixture("message_normalization.json")), indent=2
    ).encode()
    pretty_attachment = json.dumps(json.loads(_fixture("attachment.json")), indent=2).encode()
    reformatted = normalize_gmail_message_bundle_v1(
        _bundle(pretty_message, attachment=pretty_attachment)
    )

    assert compact.semantic_revision_sha256 == reformatted.semantic_revision_sha256
    assert compact.message_response_sha256 != reformatted.message_response_sha256
    assert (
        compact.attachments[0].provider_response_sha256
        != reformatted.attachments[0].provider_response_sha256
    )


def test_label_only_change_preserves_content_revision_and_changes_mailbox_state() -> None:
    original = normalize_gmail_message_bundle_v1(_bundle())
    message = json.loads(_fixture("message_normalization.json"))
    message["historyId"] = "987654341"
    message["labelIds"] = ["INBOX"]
    changed = normalize_gmail_message_bundle_v1(
        _bundle(
            _canonical(message),
            attachment=_fixture("attachment.json"),
            extra={"history_id": "987654341"},
        )
    )

    assert original.content_revision_sha256 == changed.content_revision_sha256
    assert original.mailbox_state_revision_sha256 != changed.mailbox_state_revision_sha256
    assert original.semantic_revision_sha256 != changed.semantic_revision_sha256


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        ({"message_id": "substituted"}, "message identity"),
        ({"thread_id": "substituted"}, "thread identity"),
        ({"history_id": "1"}, "history identity"),
        ({"installation_generation": 0}, "installation generation"),
        ({"unexpected": True}, "raw bundle fields"),
    ],
)
def test_bundle_authority_and_shape_substitution_fails_closed(
    mutation: dict[str, object], message: str
) -> None:
    with pytest.raises(GmailNormalizationError, match=message):
        normalize_gmail_message_bundle_v1(_bundle(extra=mutation))


def test_embedded_message_and_attachment_digests_are_verified() -> None:
    value = json.loads(_bundle())
    value["message_response_sha256"] = "0" * 64
    with pytest.raises(GmailNormalizationError, match="message response digest"):
        normalize_gmail_message_bundle_v1(_canonical(value))

    value = json.loads(_bundle())
    value["attachments"][0]["provider_response_sha256"] = "0" * 64
    with pytest.raises(GmailNormalizationError, match="attachment response digest"):
        normalize_gmail_message_bundle_v1(_canonical(value))


def test_duplicate_json_fields_and_resource_limit_excess_fail_closed() -> None:
    raw = _bundle()
    duplicate = raw[:-1] + b',"message_id":"message-003"}'
    with pytest.raises(GmailNormalizationError, match="invalid raw bundle JSON"):
        normalize_gmail_message_bundle_v1(duplicate)

    with pytest.raises(GmailNormalizationError, match="raw bundle byte bound"):
        normalize_gmail_message_bundle_v1(
            raw,
            limits=GmailNormalizationLimitsV1(max_raw_bundle_bytes=len(raw) - 1),
        )

    with pytest.raises(GmailNormalizationError, match="MIME part bound"):
        normalize_gmail_message_bundle_v1(
            raw,
            limits=GmailNormalizationLimitsV1(max_mime_parts=1),
        )

    with pytest.raises(GmailNormalizationError, match="MIME depth bound"):
        normalize_gmail_message_bundle_v1(
            raw,
            limits=GmailNormalizationLimitsV1(max_mime_depth=1),
        )

    message = json.loads(_fixture("message_normalization.json"))
    message["unexpected"] = True
    with pytest.raises(GmailNormalizationError, match="message response fields"):
        normalize_gmail_message_bundle_v1(
            _bundle(_canonical(message), attachment=_fixture("attachment.json"))
        )


def test_attachment_reference_and_bytes_must_match_the_message() -> None:
    value = json.loads(_bundle())
    value["attachments"][0]["attachment_id"] = "substituted"
    with pytest.raises(GmailNormalizationError, match="attachment inventory"):
        normalize_gmail_message_bundle_v1(_canonical(value))

    response = json.loads(_fixture("attachment.json"))
    response["size"] += 1
    bad = _canonical(response)
    with pytest.raises(GmailNormalizationError, match="attachment size"):
        normalize_gmail_message_bundle_v1(_bundle(attachment=bad))
