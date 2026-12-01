"""Exact native Gmail approval; artifact bytes never replace the lifecycle owner."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from pathlib import Path

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionSnapshotV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_google_gmail_runtime import (
    GoogleGmailSourceOnboardingRuntimeConfigV1,
)
from fyralis.connectors.gmail import (
    GmailInstallationConfigV1,
    PostgresGmailMailboxState,
    gmail_authority_digest_v1,
)
from fyralis.evidence import Evidence, EvidenceLedger
from fyralis.evidence.postgres import ConnectionFactory
from fyralis.foundation import EvidenceId, PrincipalContext, PrincipalId, TenantId
from fyralis.ingestion import AuthorityAssertionV1


def google_gmail_runtime_generation_v1(
    configuration: GoogleGmailSourceOnboardingRuntimeConfigV1, generation: int
) -> GoogleGmailSourceOnboardingRuntimeConfigV1:
    floor = configuration.gmail.installation_generation
    if type(generation) is not int or generation < floor:
        raise ValueError("Gmail generation precedes configured floor")
    if generation == floor:
        return configuration
    return configuration.model_copy(
        update={
            "gmail": configuration.gmail.model_copy(update={"installation_generation": generation}),
            "disabled_configuration_path": configuration.disabled_configuration_path.parent
            / f"generation-{generation}"
            / configuration.disabled_configuration_path.name,
            "activation_directory": configuration.activation_directory / f"generation-{generation}",
        }
    )


def _protected_gmail(path: Path) -> GmailInstallationConfigV1 | None:
    if not path.exists():
        return None
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        raise PermissionError("Gmail approved artifact is unavailable")
    info = path.stat()
    if info.st_mode & 0o077 or info.st_size > 1_048_576:
        raise PermissionError("Gmail approved artifact is not protected")
    return GmailInstallationConfigV1.model_validate_json(path.read_bytes(), strict=True)


def gmail_native_authority_reference_v1(
    configuration: GoogleGmailSourceOnboardingRuntimeConfigV1,
) -> str:
    # Exactly the onboarding issuer's reviewed full template and delegated Workspace authority.
    raw = configuration.authority.model_dump_json() + "\n" + configuration.gmail.model_dump_json()
    return "google-dwd-gmail:" + hashlib.sha256(raw.encode()).hexdigest()


def load_current_gmail_configuration_v1(
    configuration: GoogleGmailSourceOnboardingRuntimeConfigV1,
    *,
    store: PostgresSourceConnectionStoreV1,
    tenant_id: str,
) -> GmailInstallationConfigV1 | None:
    template = configuration.gmail
    generation = store.latest_generation(
        connector_installation_id=template.connector_installation_id,
        minimum_generation=template.installation_generation,
    )
    selected = google_gmail_runtime_generation_v1(configuration, generation)
    lifecycle = store.load(
        connector_installation_id=template.connector_installation_id,
        installation_generation=generation,
    )
    if lifecycle is None or lifecycle.snapshot.state not in {
        SourceConnectionStateV1.ACTIVE,
        SourceConnectionStateV1.HEALTHY,
    }:
        return None
    return _reviewed_gmail_pair(selected, lifecycle.snapshot, tenant_id)


def _reviewed_gmail_pair(
    configuration: GoogleGmailSourceOnboardingRuntimeConfigV1,
    snapshot: SourceConnectionSnapshotV1,
    tenant_id: str,
) -> GmailInstallationConfigV1 | None:
    selected = configuration
    artifact = _protected_gmail(selected.activation_directory / "gmail-installation.json")
    approved = _protected_gmail(selected.disabled_configuration_path)
    if artifact is None or approved is None:
        return None
    mailboxes = artifact.selected_mailboxes
    expected = selected.gmail.model_copy(update={"selected_mailboxes": mailboxes, "enabled": True})
    if (
        artifact != expected
        or not artifact.enabled
        or approved.enabled
        or approved.model_copy(update={"enabled": True}) != artifact
        or artifact.tenant_id != tenant_id
        or configuration.authority.tenant_id != tenant_id
        or not set(mailboxes) <= set(selected.gmail.selected_mailboxes)
        or not {m.email_address for m in mailboxes} <= set(configuration.authority.allowed_subjects)
        or snapshot.authority_reference != gmail_native_authority_reference_v1(selected)
        or snapshot.secret_reference
        != SourceSecretReferenceV1(secret_id=configuration.authority.key_reference.secret_id)
        or snapshot.selected_scope_ids != tuple(m.email_address for m in mailboxes)
    ):
        raise PermissionError("Gmail artifact differs from current reviewed native authority")
    return artifact


def load_retired_gmail_configuration_v1(
    configuration: GoogleGmailSourceOnboardingRuntimeConfigV1,
    *,
    store: PostgresSourceConnectionStoreV1,
    tenant_id: str,
    assertion: AuthorityAssertionV1,
) -> GmailInstallationConfigV1 | None:
    template = configuration.gmail
    if (
        assertion.tenant_id != tenant_id
        or assertion.source_type != "gmail"
        or assertion.source_instance_id != template.source_instance_id
        or assertion.connector_installation_id != template.connector_installation_id
        or assertion.installation_generation < template.installation_generation
    ):
        return None
    latest = store.latest_generation(
        connector_installation_id=template.connector_installation_id,
        minimum_generation=template.installation_generation,
    )
    if latest <= assertion.installation_generation:
        return None
    old = store.load(
        connector_installation_id=template.connector_installation_id,
        installation_generation=assertion.installation_generation,
    )
    successor = store.load(
        connector_installation_id=template.connector_installation_id, installation_generation=latest
    )
    if (
        old is None
        or successor is None
        or old.snapshot.state is not SourceConnectionStateV1.DISCONNECTED
    ):
        return None
    selected = google_gmail_runtime_generation_v1(configuration, assertion.installation_generation)
    return _reviewed_gmail_pair(selected, old.snapshot, tenant_id)


class GmailStructuralEvidenceReaderV1:
    """Exact source-owned arrival reads for binding; ordinary serving never uses this reader."""

    def __init__(
        self,
        connect: ConnectionFactory,
        evidence: EvidenceLedger,
        current_configuration: Callable[[], GmailInstallationConfigV1 | None],
        authority_reference: Callable[[GmailInstallationConfigV1], str],
    ) -> None:
        self._connect = connect
        self._evidence = evidence
        self._current = current_configuration
        self._authority_reference = authority_reference

    def source_locators(
        self, tenant_id: TenantId, evidence_ids: tuple[EvidenceId, ...], principal: PrincipalContext
    ) -> dict[EvidenceId, str]:
        return {
            item.evidence_id: item.candidate.source_locator
            for evidence_id in dict.fromkeys(evidence_ids)
            if (item := self.get(tenant_id, evidence_id, principal)) is not None
        }

    def get(
        self, tenant_id: TenantId, evidence_id: EvidenceId, principal: PrincipalContext
    ) -> Evidence | None:
        current = self._current()
        if current is None:
            return None
        digest = gmail_authority_digest_v1(current)
        expected = PrincipalContext(
            tenant_id=current.tenant_id,
            principal_id=PrincipalId("gmail-grounding:" + digest),
            policy_version=1,
        )
        if tenant_id != current.tenant_id or principal != expected:
            return None
        reference = self._authority_reference(current)
        with self._connect() as connection:
            row = connection.execute(
                "SELECT digest.attribute_value, mailbox.attribute_value, "
                "native_ref.attribute_value, message_id.attribute_value, thread_id.attribute_value "
                "FROM evidence.document_revision_sections section JOIN evidence.document_heads "
                "head "
                "ON head.tenant_id=section.tenant_id AND "
                "head.source_instance_id=section.source_instance_id "
                "AND head.document_key=section.document_key AND "
                "head.current_revision_key=section.revision_key "
                "JOIN evidence.document_revision_attributes digest ON "
                "digest.tenant_id=head.tenant_id "
                "AND digest.source_instance_id=head.source_instance_id AND "
                "digest.document_key=head.document_key "
                "AND digest.revision_key=head.current_revision_key AND "
                "digest.attribute_key='gmail_authority_digest' "
                "JOIN evidence.document_revision_attributes mailbox ON "
                "mailbox.tenant_id=head.tenant_id "
                "AND mailbox.source_instance_id=head.source_instance_id AND "
                "mailbox.document_key=head.document_key "
                "AND mailbox.revision_key=head.current_revision_key AND "
                "mailbox.attribute_key='gmail_mailbox_address' "
                "JOIN evidence.document_revision_attributes native_ref ON "
                "native_ref.tenant_id=head.tenant_id "
                "AND native_ref.source_instance_id=head.source_instance_id AND "
                "native_ref.document_key=head.document_key "
                "AND native_ref.revision_key=head.current_revision_key AND "
                "native_ref.attribute_key='gmail_native_authority_reference' "
                "JOIN evidence.document_revision_attributes message_id ON "
                "message_id.tenant_id=head.tenant_id AND "
                "message_id.source_instance_id=head.source_instance_id AND "
                "message_id.document_key=head.document_key AND "
                "message_id.revision_key=head.current_revision_key AND "
                "message_id.attribute_key='gmail_message_id' "
                "JOIN evidence.document_revision_attributes thread_id ON "
                "thread_id.tenant_id=head.tenant_id AND "
                "thread_id.source_instance_id=head.source_instance_id AND "
                "thread_id.document_key=head.document_key AND "
                "thread_id.revision_key=head.current_revision_key AND "
                "thread_id.attribute_key='gmail_thread_id' "
                "WHERE section.tenant_id=%s AND section.evidence_id=%s AND "
                "head.source_instance_id=%s AND head.is_active",
                (tenant_id, evidence_id, current.source_instance_id),
            ).fetchone()
        if (
            row is None
            or row[0] != digest
            or row[1] not in {m.email_address for m in current.selected_mailboxes}
            or row[2] != reference
        ):
            return None
        state = PostgresGmailMailboxState(self._connect).current(current, row[1], row[3])
        if state is None or state.lifecycle_state != "active" or state.thread_id != row[4]:
            return None
        value = self._evidence.get_for_grounding(tenant_id, evidence_id, principal)
        if self._current() != current:
            return None
        self._authority_reference(current)
        return value

    def get_many(
        self, tenant_id: TenantId, evidence_ids: tuple[EvidenceId, ...], principal: PrincipalContext
    ) -> tuple[Evidence, ...]:
        return tuple(
            value
            for key in evidence_ids
            if (value := self.get(tenant_id, key, principal)) is not None
        )

    def visible_ids(
        self, tenant_id: TenantId, evidence_ids: tuple[EvidenceId, ...], principal: PrincipalContext
    ) -> frozenset[EvidenceId]:
        return frozenset(
            value.evidence_id for value in self.get_many(tenant_id, evidence_ids, principal)
        )

    def through_sequence(
        self, tenant_id: TenantId, maximum_sequence: int, principal: PrincipalContext
    ) -> tuple[Evidence, ...]:
        return self._evidence.through_sequence(tenant_id, maximum_sequence, principal)


def gmail_document_native_reference_v1(
    configuration: GoogleGmailSourceOnboardingRuntimeConfigV1,
    artifact: GmailInstallationConfigV1,
    connect: ConnectionFactory,
) -> str:
    selected = google_gmail_runtime_generation_v1(configuration, artifact.installation_generation)
    with connect() as connection:
        row = connection.execute(
            "SELECT authority_digest,installation_generation,source_type,enabled,paused "
            "FROM connector_runtime.ingestion_installations "
            "WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s",
            (artifact.tenant_id, artifact.source_instance_id, artifact.connector_installation_id),
        ).fetchone()
    if row != (
        gmail_authority_digest_v1(artifact),
        artifact.installation_generation,
        "gmail",
        True,
        False,
    ):
        raise PermissionError("Gmail native acquisition authority is not current")
    return gmail_native_authority_reference_v1(selected)


def assert_gmail_message_current_v1(
    configuration: GmailInstallationConfigV1,
    *,
    mailbox_address: str,
    message_id: str,
    thread_id: str,
    raw_content_digest: str,
    connect: ConnectionFactory,
) -> None:
    """Only the current source-owned hydrated body may enter canonical projection."""
    if not configuration.enabled or mailbox_address not in {
        mailbox.email_address for mailbox in configuration.selected_mailboxes
    }:
        raise PermissionError("Gmail message mailbox authority is unavailable")
    state = PostgresGmailMailboxState(connect).current(configuration, mailbox_address, message_id)
    if (
        state is None
        or state.lifecycle_state != "active"
        or state.thread_id != thread_id
        or state.custody_digest != raw_content_digest
    ):
        raise PermissionError("Gmail message custody is no longer current")


def gmail_deleted_message_has_known_custody_v1(
    configuration: GmailInstallationConfigV1,
    *,
    mailbox_address: str,
    message_id: str,
    thread_id: str,
    raw_content_digest: str,
    connect: ConnectionFactory,
) -> bool:
    """A known older hydrated frame may be retired only by its native deleted head."""
    if not configuration.enabled or mailbox_address not in {
        mailbox.email_address for mailbox in configuration.selected_mailboxes
    }:
        return False
    store = PostgresGmailMailboxState(connect)
    state = store.current(configuration, mailbox_address, message_id)
    if state is None or state.lifecycle_state != "deleted" or state.thread_id != thread_id:
        return False
    with connect() as connection:
        prior = connection.execute(
            "SELECT history_id FROM connector_runtime.gmail_mailbox_state_revisions "
            "WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s "
            "AND installation_generation=%s AND mailbox_address=%s AND message_id=%s "
            "AND thread_id=%s AND lifecycle_state='active' AND custody_digest=%s",
            (
                configuration.tenant_id,
                configuration.source_instance_id,
                configuration.connector_installation_id,
                configuration.installation_generation,
                mailbox_address,
                message_id,
                thread_id,
                raw_content_digest,
            ),
        ).fetchall()
    return (
        any(int(row[0]) < int(state.history_id) for row in prior)
        and store.current(configuration, mailbox_address, message_id) == state
    )
