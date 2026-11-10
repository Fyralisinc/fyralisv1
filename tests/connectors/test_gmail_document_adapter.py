from __future__ import annotations

from fyralis.connectors.gmail import (
    GMAIL_READONLY_SCOPE,
    GmailAuthorizationModeV1,
    GmailInstallationConfigV1,
    GmailMailboxV1,
    GmailMessageDocumentV1,
    adapt_gmail_message_v1,
    gmail_authority_digest_v1,
    normalize_gmail_message_bundle_v1,
)
from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.evidence import EntitlementCapability
from fyralis.ingestion import SourceGroundedPrimaryObjectClaimV1
from tests.connectors.test_gmail_normalization import _bundle


def _configuration(**changes: object) -> GmailInstallationConfigV1:
    values: dict[str, object] = {
        "tenant_id": "tenant-synthetic",
        "source_instance_id": "gmail:synthetic",
        "connector_installation_id": "gmail-installation-synthetic",
        "installation_generation": 3,
        "enabled": True,
        "api_url": "https://gmail.googleapis.com",
        "credential_reference": EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_GMAIL_ACCESS_TOKEN"
        ),
        "authorization_mode": GmailAuthorizationModeV1.USER_OAUTH,
        "granted_scopes": (GMAIL_READONLY_SCOPE,),
        "selected_mailboxes": (
            GmailMailboxV1(
                email_address="operator@example.invalid",
                owner_principal_id="principal:operator@example.invalid",
            ),
        ),
    }
    values.update(changes)
    return GmailInstallationConfigV1.model_validate(values, strict=True)


def _adapted(*, revision_order: int = 1, predecessor: str | None = None):  # type: ignore[no-untyped-def]
    return adapt_gmail_message_v1(
        normalize_gmail_message_bundle_v1(_bundle()),
        _configuration(),
        revision_order=revision_order,
        predecessor_revision_key=predecessor,
    )


def test_message_dossier_becomes_internal_only_canonical_document() -> None:
    adapted = _adapted()
    occurrence = adapted.occurrence

    assert occurrence.document_key.startswith("gmail:message:v1:")
    assert occurrence.revision_key == (
        f"gmail-message-content-v1:{adapted.content_revision_sha256}"
    )
    assert occurrence.raw_content_digest == adapted.content_revision_sha256
    assert occurrence.title == "Synthetic decision"
    assert occurrence.mime_type == "message/rfc822"
    assert occurrence.entitlement.capability is EntitlementCapability.FINE_GRAINED
    assert occurrence.entitlement.tenant_visible is False
    assert occurrence.entitlement.allowed_principal_ids == (adapted.grounding_principal_id,)
    assert occurrence.blocks[0].text == "Synthetic decision"
    assert occurrence.blocks[-1].text == "Synthetic body."
    assert len(adapted.portable_content_sha256) == 64
    assert adapted.duplicate_fusion_key is None
    assert adapted.primary_object_claim == SourceGroundedPrimaryObjectClaimV1(
        claim_kind="source_grounded_primary_object",
        relationship="document_is_gmail_message_occurrence",
        object_kind="document",
        reference_namespace="gmail.mailbox_message.identity.v1",
        reference_value='[3,"operator@example.invalid","message-003"]',
    )
    assert adapted.thread_reference_namespace == "gmail.mailbox_thread.identity.v1"
    assert adapted.thread_reference_value == '[3,"operator@example.invalid","thread-001"]'
    attributes = dict(occurrence.attributes)
    assert attributes["gmail_authority_digest"] == gmail_authority_digest_v1(_configuration())
    assert attributes["source_primary_reference_value"] == (
        adapted.primary_object_claim.reference_value
    )


def test_header_actor_references_are_guarded_assertions_not_people() -> None:
    adapted = _adapted()
    references = {item.reference_value: item.roles for item in adapted.actor_references}

    assert references == {
        "operator@example.invalid": ("recipient",),
        "sender@example.invalid": ("author",),
    }
    assert all(
        item.reference_namespace == "gmail.header.email" for item in adapted.actor_references
    )


def test_label_only_change_does_not_rewrite_canonical_message_content() -> None:
    dossier = normalize_gmail_message_bundle_v1(_bundle())
    changed = dossier.model_copy(
        update={
            "history_id": "987654341",
            "label_ids": ("INBOX",),
            "mailbox_state_revision_sha256": "1" * 64,
            "semantic_revision_sha256": "2" * 64,
        }
    )

    first = adapt_gmail_message_v1(dossier, _configuration(), revision_order=1)
    second = adapt_gmail_message_v1(changed, _configuration(), revision_order=1)

    assert first.occurrence == second.occurrence
    assert first.content_revision_sha256 == second.content_revision_sha256


def test_adapter_rejects_generation_or_mailbox_authority_substitution() -> None:
    dossier = normalize_gmail_message_bundle_v1(_bundle())
    changed_generation = _configuration(installation_generation=4)
    try:
        adapt_gmail_message_v1(dossier, changed_generation, revision_order=1)
    except ValueError as error:
        assert "authority" in str(error)
    else:
        raise AssertionError("generation substitution was accepted")

    other_mailbox = _configuration(
        selected_mailboxes=(
            GmailMailboxV1(
                email_address="other@example.invalid",
                owner_principal_id="principal:other@example.invalid",
            ),
        )
    )
    try:
        adapt_gmail_message_v1(dossier, other_mailbox, revision_order=1)
    except ValueError as error:
        assert "authority" in str(error)
    else:
        raise AssertionError("mailbox substitution was accepted")


def test_document_contract_rejects_coordinated_source_identity_substitution() -> None:
    adapted = _adapted()
    substituted = '[3,"operator@example.invalid","message-substituted"]'
    claim = adapted.primary_object_claim.model_copy(update={"reference_value": substituted})
    attributes = dict(adapted.occurrence.attributes)
    attributes["source_primary_reference_value"] = substituted
    attributes["gmail_message_id"] = "message-substituted"
    tampered = adapted.model_copy(
        update={
            "primary_object_claim": claim,
            "occurrence": adapted.occurrence.model_copy(
                update={"attributes": tuple(sorted(attributes.items()))}
            ),
        }
    )

    try:
        GmailMessageDocumentV1.model_validate(tampered.model_dump(mode="python"), strict=True)
    except ValueError as error:
        assert "exact source claims" in str(error)
    else:
        raise AssertionError("coordinated Gmail source identity substitution was accepted")
