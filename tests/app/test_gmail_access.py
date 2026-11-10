from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta

import psycopg
from psycopg import Connection

from fyralis.app.gmail_access import GmailMessageAccessService, GmailRetrievalFusionService
from fyralis.app.gmail_documents import GmailMessageProjectionService
from fyralis.connectors.gmail import (
    GMAIL_READONLY_SCOPE,
    GmailAuthorizationModeV1,
    GmailHeaderV1,
    GmailInstallationConfigV1,
    GmailMailboxMutationV1,
    GmailMailboxV1,
    PostgresGmailMailboxState,
    adapt_gmail_message_v1,
    normalize_gmail_message_bundle_v1,
)
from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId
from fyralis.objects import ObjectRegistry
from tests.connectors.test_gmail_normalization import _bundle


def _configuration(
    *mailboxes: tuple[str, str],
    generation: int = 3,
    enabled: bool = True,
) -> GmailInstallationConfigV1:
    return GmailInstallationConfigV1(
        tenant_id="tenant-synthetic",
        source_instance_id="gmail:synthetic",
        connector_installation_id="gmail-installation-synthetic",
        installation_generation=generation,
        enabled=enabled,
        api_url="https://gmail.googleapis.com",
        credential_reference=EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_GMAIL_ACCESS_TOKEN"
        ),
        authorization_mode=(
            GmailAuthorizationModeV1.USER_OAUTH
            if len(mailboxes) == 1
            else GmailAuthorizationModeV1.DOMAIN_WIDE_DELEGATION
        ),
        granted_scopes=(GMAIL_READONLY_SCOPE,),
        selected_mailboxes=tuple(
            GmailMailboxV1(email_address=mailbox, owner_principal_id=owner)
            for mailbox, owner in mailboxes
        ),
    )


def _adaptation(
    configuration: GmailInstallationConfigV1,
    *,
    mailbox: str = "operator@example.invalid",
    message_id: str = "message-003",
    thread_id: str = "thread-001",
    content_suffix: str = "",
):  # type: ignore[no-untyped-def]
    dossier = normalize_gmail_message_bundle_v1(_bundle())
    dossier = dossier.model_copy(
        update={
            "headers": (
                *dossier.headers,
                GmailHeaderV1(
                    ordinal=len(dossier.headers),
                    name="Message-ID",
                    value="<shared-message@example.invalid>",
                ),
            )
        }
    )
    body_blocks = dossier.body_blocks
    content_revision = dossier.content_revision_sha256
    if content_suffix:
        body_blocks = (
            dossier.body_blocks[0].model_copy(
                update={"content": dossier.body_blocks[0].content + content_suffix}
            ),
        )
        content_revision = "9" * 64
    dossier = dossier.model_copy(
        update={
            "installation_generation": configuration.installation_generation,
            "mailbox_address": mailbox,
            "message_id": message_id,
            "thread_id": thread_id,
            "body_blocks": body_blocks,
            "content_revision_sha256": content_revision,
        }
    )
    return adapt_gmail_message_v1(dossier, configuration, revision_order=1)


def _services(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
):  # type: ignore[no-untyped-def]
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    evidence.register_source(
        SourceDescriptor(
            tenant_id="tenant-synthetic",
            source_instance_id="gmail:synthetic",
            descriptor_version=1,
            source_type="gmail",
            semantic_role="source-grounded mailbox message occurrence",
            authority_notes="provider-free exact Gmail custody",
            freshness_notes="one complete message content revision",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    objects = ObjectRegistry(connection_factory, evidence, clock=FrozenClock(instant))
    return (
        evidence,
        GmailMessageProjectionService(evidence, objects),
        GmailMessageAccessService(evidence),
        GmailRetrievalFusionService(evidence),
    )


def _principal(identity: str) -> PrincipalContext:
    return PrincipalContext(
        tenant_id="tenant-synthetic",
        principal_id=PrincipalId(identity),
        policy_version=1,
    )


def _project(
    service: GmailMessageProjectionService,
    adaptation,  # type: ignore[no-untyped-def]
    command_id: str,
):  # type: ignore[no-untyped-def]
    return service.project(
        adaptation,
        principal=_principal(adaptation.grounding_principal_id),
        command_id=command_id,
    )


def _observed_after(adaptation, minutes: int) -> datetime:  # type: ignore[no-untyped-def]
    assert adaptation.occurrence.source_updated_at is not None
    return adaptation.occurrence.source_updated_at + timedelta(minutes=minutes)


def test_owner_only_access_and_disconnect_hide_already_stored_evidence(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
) -> None:
    evidence, projection, access, _ = _services(connection_factory, instant)
    configuration = _configuration(("operator@example.invalid", "principal:mailbox-owner"))
    adaptation = _adaptation(configuration)
    projected = _project(projection, adaptation, "gmail-project-owner-only")

    allowed = access.apply_current(
        adaptation,
        configuration,
        observed_at=_observed_after(adaptation, 1),
        command_id="gmail-access-owner-only",
    )

    evidence_ids = frozenset(item.evidence_id for item in projected.document.inserted_evidence)
    assert allowed.decision.access_state == "allowed"
    assert allowed.decision.allowed_principal_ids == ("principal:mailbox-owner",)
    assert (
        evidence.visible_evidence_ids(
            "tenant-synthetic", evidence_ids, _principal("principal:mailbox-owner")
        )
        == evidence_ids
    )
    assert (
        evidence.visible_evidence_ids(
            "tenant-synthetic", evidence_ids, _principal("sender@example.invalid")
        )
        == frozenset()
    )

    disconnected = configuration.model_copy(update={"enabled": False})
    revoked = access.apply_current(
        adaptation,
        disconnected,
        observed_at=_observed_after(adaptation, 2),
        command_id="gmail-access-disconnected",
    )

    assert revoked.decision.access_state == "revoked"
    assert (
        evidence.visible_evidence_ids(
            "tenant-synthetic", evidence_ids, _principal("principal:mailbox-owner")
        )
        == frozenset()
    )
    stale_restore = access.apply_current(
        adaptation,
        configuration,
        observed_at=_observed_after(adaptation, 1),
        command_id="gmail-access-stale-restore",
    )
    assert stale_restore.decision.access_state == "allowed"
    assert not stale_restore.entitlement.changed
    assert (
        evidence.visible_evidence_ids(
            "tenant-synthetic", evidence_ids, _principal("principal:mailbox-owner")
        )
        == frozenset()
    )
    assert (
        evidence.claim_outbox(
            "tenant-synthetic", "think-worker", 100, instant + timedelta(minutes=10)
        )
        == ()
    )
    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT count(*) FROM evidence.route_outbox WHERE tenant_id=%s",
            ("tenant-synthetic",),
        ).fetchone() == (0,)
        assert connection.execute(
            "SELECT count(*) FROM evidence.route_readiness WHERE tenant_id=%s",
            ("tenant-synthetic",),
        ).fetchone() == (0,)


def test_generation_change_and_mailbox_deselection_fail_closed(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
) -> None:
    evidence, projection, access, _ = _services(connection_factory, instant)
    configuration = _configuration(
        ("operator@example.invalid", "principal:operator"),
        ("other@example.invalid", "principal:other"),
    )
    adaptation = _adaptation(configuration)
    projected = _project(projection, adaptation, "gmail-project-fail-closed")
    evidence_ids = frozenset(item.evidence_id for item in projected.document.inserted_evidence)

    generation_changed = _configuration(
        ("operator@example.invalid", "principal:operator"),
        ("other@example.invalid", "principal:other"),
        generation=4,
    )
    generation_receipt = access.apply_current(
        adaptation,
        generation_changed,
        observed_at=_observed_after(adaptation, 1),
        command_id="gmail-access-generation-changed",
    )
    assert generation_receipt.decision.access_state == "revoked"

    deselected = _configuration(("other@example.invalid", "principal:other"))
    deselected = deselected.model_copy(
        update={"authorization_mode": GmailAuthorizationModeV1.DOMAIN_WIDE_DELEGATION}
    )
    deselected_receipt = access.apply_current(
        adaptation,
        deselected,
        observed_at=_observed_after(adaptation, 2),
        command_id="gmail-access-mailbox-deselected",
    )
    assert deselected_receipt.decision.access_state == "revoked"
    replaced = configuration.model_copy(update={"connector_installation_id": "gmail-replacement"})
    replaced_receipt = access.apply_current(
        adaptation,
        replaced,
        observed_at=_observed_after(adaptation, 3),
        command_id="gmail-access-installation-replaced",
    )
    assert replaced_receipt.decision.access_state == "revoked"
    assert (
        evidence.visible_evidence_ids(
            "tenant-synthetic", evidence_ids, _principal("principal:operator")
        )
        == frozenset()
    )


def test_exact_deleted_mailbox_head_hides_stored_occurrence(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
) -> None:
    evidence, projection, access, _ = _services(connection_factory, instant)
    configuration = _configuration(("operator@example.invalid", "principal:mailbox-owner"))
    adaptation = _adaptation(configuration)
    projected = _project(projection, adaptation, "gmail-project-lifecycle-delete")
    access.apply_current(
        adaptation,
        configuration,
        observed_at=_observed_after(adaptation, 1),
        command_id="gmail-access-lifecycle-active",
    )
    state = PostgresGmailMailboxState(connection_factory)
    state.register_configuration(configuration, now=_observed_after(adaptation, 2))
    deleted = state.apply(
        configuration,
        GmailMailboxMutationV1(
            mailbox_address="operator@example.invalid",
            message_id="message-003",
            thread_id="thread-001",
            history_id="987654350",
            basis="history_delete",
            lifecycle_state="deleted",
        ),
        observed_at=_observed_after(adaptation, 3),
    ).current

    receipt = access.apply_lifecycle(
        adaptation,
        configuration,
        deleted,
        observed_at=_observed_after(adaptation, 3),
        command_id="gmail-access-lifecycle-deleted",
    )

    evidence_ids = frozenset(item.evidence_id for item in projected.document.inserted_evidence)
    assert receipt.decision.access_state == "revoked"
    assert receipt.decision.mailbox_lifecycle_state == "deleted"
    assert receipt.decision.mailbox_lifecycle_revision_digest == deleted.revision_digest
    assert (
        evidence.visible_evidence_ids(
            "tenant-synthetic", evidence_ids, _principal("principal:mailbox-owner")
        )
        == frozenset()
    )


def test_access_rejects_a_different_tenant_identity_before_writes(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
) -> None:
    _, projection, access, _ = _services(connection_factory, instant)
    configuration = _configuration(("operator@example.invalid", "principal:operator"))
    adaptation = _adaptation(configuration)
    _project(projection, adaptation, "gmail-project-tenant-mismatch")
    other = configuration.model_copy(update={"tenant_id": "tenant-other"})

    try:
        access.apply_current(
            adaptation,
            other,
            observed_at=_observed_after(adaptation, 1),
            command_id="gmail-access-tenant-mismatch",
        )
    except ValueError as error:
        assert "stored source identity" in str(error)
    else:
        raise AssertionError("different Gmail tenant changed stored access")

    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT count(*) FROM evidence.document_entitlement_receipts "
            "WHERE tenant_id=%s AND command_id=%s",
            ("tenant-synthetic", "gmail-access-tenant-mismatch"),
        ).fetchone() == (0,)


def test_retrieval_fuses_only_equivalent_copies_visible_to_the_principal(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
) -> None:
    evidence, projection, access, fusion = _services(connection_factory, instant)
    configuration = _configuration(
        ("first@example.invalid", "principal:shared-owner"),
        ("second@example.invalid", "principal:shared-owner"),
    )
    first = _adaptation(
        configuration,
        mailbox="first@example.invalid",
        message_id="message-first",
        thread_id="thread-first",
    )
    second = _adaptation(
        configuration,
        mailbox="second@example.invalid",
        message_id="message-second",
        thread_id="thread-second",
    )
    changed = _adaptation(
        configuration,
        mailbox="second@example.invalid",
        message_id="message-changed",
        thread_id="thread-second",
        content_suffix=" Different body.",
    )
    for ordinal, adaptation in enumerate((first, second, changed), start=1):
        _project(projection, adaptation, f"gmail-project-copy-{ordinal}")
        access.apply_current(
            adaptation,
            configuration,
            observed_at=_observed_after(adaptation, ordinal),
            command_id=f"gmail-access-copy-{ordinal}",
        )

    result = fusion.select_visible(
        (first, second, changed), principal=_principal("principal:shared-owner")
    )

    assert len(result.selected_document_keys) == 2
    assert len(result.fused_groups) == 1
    group = result.fused_groups[0]
    assert group.representative_document_key in {
        first.occurrence.document_key,
        second.occurrence.document_key,
    }
    assert set(group.equivalent_document_keys) == {
        first.occurrence.document_key,
        second.occurrence.document_key,
    }
    assert changed.occurrence.document_key in result.selected_document_keys
    assert (
        evidence.document_manifest(
            "tenant-synthetic",
            "gmail:synthetic",
            first.occurrence.document_key,
            _principal("principal:shared-owner"),
        )
        is not None
    )
    assert (
        evidence.document_manifest(
            "tenant-synthetic",
            "gmail:synthetic",
            second.occurrence.document_key,
            _principal("principal:shared-owner"),
        )
        is not None
    )


def test_retrieval_never_uses_a_hidden_copy_to_create_a_fusion_group(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
) -> None:
    _, projection, access, fusion = _services(connection_factory, instant)
    configuration = _configuration(
        ("first@example.invalid", "principal:first-owner"),
        ("second@example.invalid", "principal:second-owner"),
    )
    first = _adaptation(
        configuration,
        mailbox="first@example.invalid",
        message_id="message-first",
        thread_id="thread-first",
    )
    second = _adaptation(
        configuration,
        mailbox="second@example.invalid",
        message_id="message-second",
        thread_id="thread-second",
    )
    for ordinal, adaptation in enumerate((first, second), start=1):
        _project(projection, adaptation, f"gmail-project-private-copy-{ordinal}")
        access.apply_current(
            adaptation,
            configuration,
            observed_at=_observed_after(adaptation, ordinal),
            command_id=f"gmail-access-private-copy-{ordinal}",
        )

    result = fusion.select_visible((first, second), principal=_principal("principal:first-owner"))

    assert result.selected_document_keys == (first.occurrence.document_key,)
    assert result.fused_groups == ()
