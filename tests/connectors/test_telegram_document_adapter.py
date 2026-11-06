from __future__ import annotations

import pytest

from fyralis.connectors import (
    TelegramMessageDocumentV1,
    adapt_telegram_message_v1,
)
from fyralis.connectors.telegram import (
    normalize_telegram_raw_page_v1,
)
from fyralis.evidence import EntitlementCapability
from fyralis.ingestion import SourceGroundedPrimaryObjectClaimV1
from tests.connectors.test_telegram_normalization import _bundle, _configuration


def _adapted(message_id: int = 7002) -> TelegramMessageDocumentV1:
    configuration = _configuration()
    dossier = normalize_telegram_raw_page_v1(_bundle(), configuration)
    return adapt_telegram_message_v1(
        dossier,
        message_id,
        configuration,
        revision_order=1,
    )


def test_message_becomes_internal_only_document_grounded_to_exact_dialog() -> None:
    adapted = _adapted()
    occurrence = adapted.occurrence

    assert occurrence.document_key.startswith("telegram:message:v1:")
    assert occurrence.revision_key == f"telegram-message-v1:{adapted.semantic_revision_sha256}"
    assert occurrence.entitlement.capability is EntitlementCapability.FINE_GRAINED
    assert occurrence.entitlement.tenant_visible is False
    assert occurrence.entitlement.allowed_principal_ids == (adapted.grounding_principal_id,)
    assert adapted.primary_object_claim == SourceGroundedPrimaryObjectClaimV1(
        claim_kind="source_grounded_primary_object",
        relationship="message_belongs_to_telegram_dialog",
        object_kind="other",
        reference_namespace="telegram.dialog.identity.v1",
        reference_value="[7,900000001,-100103]",
    )
    assert adapted.topic_reference_namespace == "telegram.topic.identity.v1"
    assert adapted.topic_reference_value == "[7,900000001,-100103,6900]"
    assert "Café launch links runbook" in occurrence.model_dump_json()
    assert dict(occurrence.attributes)["source_primary_reference_value"] == (
        adapted.primary_object_claim.reference_value
    )


def test_message_id_shared_between_dialogs_requires_exact_chat_selection() -> None:
    configuration = _configuration()
    dossier = normalize_telegram_raw_page_v1(_bundle(), configuration)
    original = next(item for item in dossier.messages if item.message_id == 7002)
    other = original.model_copy(update={"chat_id": -100104})
    dossier = dossier.model_copy(
        update={
            "messages": tuple(
                sorted((*dossier.messages, other), key=lambda item: (item.chat_id, item.message_id))
            )
        }
    )
    with pytest.raises(ValueError):
        adapt_telegram_message_v1(dossier, 7002, configuration, revision_order=1)
    adapted = adapt_telegram_message_v1(
        dossier, 7002, configuration, revision_order=1, chat_id=original.chat_id
    )
    assert adapted.primary_object_claim.reference_value == "[7,900000001,-100103]"


def test_actor_assertions_are_typed_guarded_references_not_people() -> None:
    adapted = _adapted()

    assert [(item.kind, item.provider_id, item.roles) for item in adapted.actor_references] == [
        ("chat", -100999, ("forward_origin",)),
        ("user", 501, ("author", "reaction_actor")),
    ]
    assert all(
        item.reference_namespace.startswith("telegram.actor.") for item in adapted.actor_references
    )


def test_service_event_is_typed_source_state_not_human_claim() -> None:
    adapted = _adapted(7003)

    assert any(
        dict(block.attributes).get("content_authority") == "provider_asserted_service_event"
        for block in adapted.occurrence.blocks
    )
    assert all(
        dict(block.attributes).get("content_authority") != "untrusted_human_message"
        for block in adapted.occurrence.blocks
    )
    assert [(item.provider_id, item.roles) for item in adapted.actor_references] == [
        (-100103, ("author",)),
        (503, ("service_subject",)),
    ]


def test_adapter_rejects_authority_message_or_claim_substitution() -> None:
    configuration = _configuration()
    dossier = normalize_telegram_raw_page_v1(_bundle(), configuration)
    with pytest.raises(ValueError, match="authority"):
        adapt_telegram_message_v1(
            dossier,
            7002,
            _configuration(generation=8),
            revision_order=1,
        )
    with pytest.raises(ValueError, match="absent"):
        adapt_telegram_message_v1(dossier, 9999, configuration, revision_order=1)

    adapted = _adapted()
    claim = adapted.primary_object_claim.model_copy(update={"reference_value": "[7,900000001,-9]"})
    with pytest.raises(ValueError, match="exact source claims"):
        TelegramMessageDocumentV1.model_validate(
            adapted.model_copy(update={"primary_object_claim": claim}).model_dump(mode="python"),
            strict=True,
        )
