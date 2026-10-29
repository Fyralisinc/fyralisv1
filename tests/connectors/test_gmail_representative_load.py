from __future__ import annotations

import base64
import copy
import hashlib
import json
import os
import resource
import time
from pathlib import Path

import pytest

from fyralis.connectors import normalize_document
from fyralis.connectors.gmail import (
    GMAIL_READONLY_SCOPE,
    GmailAuthorizationModeV1,
    GmailInstallationConfigV1,
    GmailMailboxV1,
    adapt_gmail_attachment_v1,
    adapt_gmail_message_v1,
    normalize_gmail_message_bundle_v1,
    replay_gmail_attachment_payloads_v1,
)
from fyralis.connectors.http import EnvironmentSecretReferenceV1

ROOT = Path(__file__).parents[2]
FIXTURES = ROOT / "tests/connectors/fixtures/gmail/contracts_v1"
RECEIPT = ROOT / "artifacts/evaluation/gmail-representative-load-v1/local.json"


def _canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def _configuration(mailboxes: int) -> GmailInstallationConfigV1:
    return GmailInstallationConfigV1(
        tenant_id="tenant-synthetic",
        source_instance_id="gmail:synthetic",
        connector_installation_id="gmail-installation-synthetic",
        installation_generation=3,
        enabled=True,
        credential_reference=EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_GMAIL_ACCESS_TOKEN"
        ),
        authorization_mode=GmailAuthorizationModeV1.DOMAIN_WIDE_DELEGATION,
        granted_scopes=(GMAIL_READONLY_SCOPE,),
        selected_mailboxes=tuple(
            GmailMailboxV1(
                email_address=f"mailbox-{index:02d}@example.invalid",
                owner_principal_id=f"principal:mailbox-{index:02d}",
            )
            for index in range(mailboxes)
        ),
    )


def _bundle(
    base_message: dict[str, object],
    attachment_response: bytes,
    *,
    index: int,
    mailboxes: int,
) -> bytes:
    message = copy.deepcopy(base_message)
    mailbox_index = index % mailboxes
    mailbox = f"mailbox-{mailbox_index:02d}@example.invalid"
    portable_index = index - 4 if index % 100 == 8 else index
    thread = f"thread-{mailbox_index:02d}-{index // (mailboxes * 25):06d}"
    message_id = f"message-{index:08d}"
    history_id = str(1_000_000 + index)
    body = (
        f"Synthetic company message {portable_index} records a bounded decision, owner and "
        "follow-up."
    )
    if index % 200 == 0:
        body = "\n".join(f"{body} Detail line {line}." for line in range(200))
    encoded_body = body.encode()
    message["id"] = message_id
    message["threadId"] = thread
    message["historyId"] = history_id
    message["internalDate"] = str(1_767_225_600_000 + index * 1_000)
    message["snippet"] = body[:100]
    payload = message["payload"]  # type: ignore[assignment]
    headers = payload["headers"]  # type: ignore[index]
    headers[0]["value"] = f"sender-{portable_index % 32:02d}@example.invalid"  # type: ignore[index]
    headers[1]["value"] = "company-team@example.invalid"  # type: ignore[index]
    headers[2]["value"] = f"Synthetic decision {portable_index}"  # type: ignore[index]
    headers.append(  # type: ignore[union-attr]
        {
            "name": "Message-ID",
            "value": f"<portable-{portable_index}@example.invalid>",
        }
    )
    text_part = payload["parts"][0]  # type: ignore[index]
    text_part["body"] = {  # type: ignore[index]
        "data": base64.urlsafe_b64encode(encoded_body).decode().rstrip("="),
        "size": len(encoded_body),
    }
    include_attachment = index % 4 == 0
    attachments: list[dict[str, object]] = []
    if not include_attachment:
        payload["parts"] = [text_part]  # type: ignore[index]
    else:
        attachments.append(
            {
                "attachment_id": "attachment-001",
                "filename": "decision.txt",
                "mime_type": "text/plain",
                "part_id": "1",
                "provider_response_base64": base64.b64encode(attachment_response).decode(),
                "provider_response_sha256": hashlib.sha256(attachment_response).hexdigest(),
            }
        )
    message_raw = _canonical(message)
    return _canonical(
        {
            "attachments": attachments,
            "history_id": history_id,
            "installation_generation": 3,
            "mailbox_address": mailbox,
            "message_id": message_id,
            "message_response_base64": base64.b64encode(message_raw).decode(),
            "message_response_sha256": hashlib.sha256(message_raw).hexdigest(),
            "schema_version": "gmail-raw-message-bundle-v1",
            "thread_id": thread,
        }
    )


def _exercise(*, messages: int, mailboxes: int) -> dict[str, object]:
    base_message = json.loads((FIXTURES / "message_normalization.json").read_bytes())
    attachment_response = (FIXTURES / "attachment.json").read_bytes()
    configuration = _configuration(mailboxes)
    started = time.perf_counter()
    raw_bytes = 0
    mime_parts = 0
    attachments = 0
    evidence_sections = 0
    digests: list[str] = []
    fusion_keys: dict[str, int] = {}
    threads: set[tuple[str, str]] = set()
    for index in range(messages):
        raw = _bundle(base_message, attachment_response, index=index, mailboxes=mailboxes)
        raw_bytes += len(raw)
        dossier = normalize_gmail_message_bundle_v1(raw)
        parent = adapt_gmail_message_v1(dossier, configuration, revision_order=index)
        evidence_sections += len(normalize_document(parent.occurrence).sections)
        mime_parts += 2 + len(dossier.attachments)
        attachments += len(dossier.attachments)
        threads.add((dossier.mailbox_address, dossier.thread_id))
        digests.append(dossier.semantic_revision_sha256)
        if parent.duplicate_fusion_key is not None:
            fusion_keys[parent.duplicate_fusion_key] = (
                fusion_keys.get(parent.duplicate_fusion_key, 0) + 1
            )
        for payload in replay_gmail_attachment_payloads_v1(raw, dossier):
            child = adapt_gmail_attachment_v1(
                payload, dossier, parent, configuration, revision_order=index
            )
            assert child.occurrence is not None
            evidence_sections += len(normalize_document(child.occurrence).sections)
    elapsed = time.perf_counter() - started
    return {
        "aggregate_digest": hashlib.sha256("".join(digests).encode()).hexdigest(),
        "api_equivalent_request_units": 5 * ((messages + 499) // 500)
        + 60 * messages
        + 20 * attachments,
        "attachment_children": attachments,
        "duplicate_copy_groups": sum(count > 1 for count in fusion_keys.values()),
        "elapsed_milliseconds": round(elapsed * 1_000),
        "evidence_sections": evidence_sections,
        "mailboxes": mailboxes,
        "maximum_processing_lag_milliseconds": round(elapsed * 1_000),
        "maximum_rss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1_024,
        "messages": messages,
        "mime_parts": mime_parts,
        "raw_bytes": raw_bytes,
        "retry_count": 0,
        "threads": len(threads),
    }


def test_representative_generator_is_replay_stable() -> None:
    first = _exercise(messages=40, mailboxes=4)
    second = _exercise(messages=40, mailboxes=4)
    for volatile in (
        "elapsed_milliseconds",
        "maximum_processing_lag_milliseconds",
        "maximum_rss_bytes",
    ):
        first.pop(volatile)
        second.pop(volatile)
    assert first == second
    assert first["messages"] == 40
    assert first["mailboxes"] == 4
    assert first["attachment_children"] == 10
    assert first["duplicate_copy_groups"] == 1


@pytest.mark.skipif(
    os.environ.get("FYRALIS_GMAIL_LOAD") != "1",
    reason="set FYRALIS_GMAIL_LOAD=1 for the representative Gmail load gate",
)
def test_representative_gmail_load_stays_within_local_resource_ceiling() -> None:
    observed = _exercise(messages=5_000, mailboxes=8)

    assert observed["aggregate_digest"] == (
        "d976a73d5f041947e2956eb633b5f6a3128c7badfff75a236659052dd1d17233"
    )
    assert observed["messages"] == 5_000
    assert observed["mailboxes"] == 8
    assert observed["attachment_children"] == 1_250
    assert observed["duplicate_copy_groups"] == 50
    assert observed["threads"] == 200
    assert observed["elapsed_milliseconds"] < 120_000
    assert observed["maximum_rss_bytes"] < 1_073_741_824


def test_committed_load_receipt_is_content_free_and_narrow() -> None:
    receipt = json.loads(RECEIPT.read_bytes())
    receipt_digest = receipt.pop("receipt_digest")
    assert (
        receipt_digest
        == hashlib.sha256(
            json.dumps(receipt, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
    )
    assert receipt["schema_version"] == "gmail-representative-load-receipt-v1"
    assert receipt["provider_free"] is True
    assert receipt["network_access_performed"] is False
    assert receipt["physical_model_calls"] == 0
    assert receipt["authorizes_live_gmail"] is False
    assert receipt["authorizes_production_capacity"] is False
    assert receipt["workload"] == {"mailboxes": 8, "messages": 5_000}
    assert receipt["observed"]["attachment_children"] == 1_250
    serialized = json.dumps(receipt, sort_keys=True)
    assert "Synthetic company message" not in serialized
    assert "@example.invalid" not in serialized
