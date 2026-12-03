"""Current native Fireflies approval and source-owned structural reads."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionSnapshotV1,
    SourceConnectionStateV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_machine_runtime import FirefliesSourceOnboardingRuntimeConfigV1
from fyralis.connectors.fireflies.types import (
    FirefliesInstallationConfigV1,
    fireflies_authority_digest_v1,
)
from fyralis.connectors.fireflies_documents import (
    FirefliesMeetingAnalysisDocumentV1,
    FirefliesMeetingDocumentV1,
)
from fyralis.evidence import Evidence, EvidenceLedger
from fyralis.evidence.postgres import ConnectionFactory
from fyralis.foundation import EvidenceId, PrincipalContext, PrincipalId, TenantId
from fyralis.ingestion import AuthorityAssertionV1, DocumentProjectionEnvelopeV1


def fireflies_runtime_generation_v1(
    configuration: FirefliesSourceOnboardingRuntimeConfigV1,
    generation: int,
) -> FirefliesSourceOnboardingRuntimeConfigV1:
    if type(generation) is not int or generation < configuration.installation_generation:
        raise ValueError("Fireflies generation precedes configured floor")
    if generation == configuration.installation_generation:
        return configuration
    return configuration.model_copy(
        update={
            "installation_generation": generation,
            "artifact_directory": configuration.artifact_directory / f"generation-{generation}",
        }
    )


def _protected(path: Path) -> FirefliesInstallationConfigV1 | None:
    if not path.exists():
        return None
    if (
        not path.is_absolute()
        or path.is_symlink()
        or not path.is_file()
        or path.stat().st_mode & 0o077
        or path.stat().st_size > 1_048_576
    ):
        raise PermissionError("Fireflies approved artifact is not protected")
    return FirefliesInstallationConfigV1.model_validate_json(path.read_bytes(), strict=True)


def load_current_fireflies_configuration_v1(
    configuration: FirefliesSourceOnboardingRuntimeConfigV1,
    *,
    store: PostgresSourceConnectionStoreV1,
    tenant_id: str,
) -> FirefliesInstallationConfigV1 | None:
    generation = store.latest_generation(
        connector_installation_id=configuration.connector_installation_id,
        minimum_generation=configuration.installation_generation,
    )
    lifecycle = store.load(
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=generation,
    )
    if lifecycle is None or lifecycle.snapshot.state not in {
        SourceConnectionStateV1.ACTIVE,
        SourceConnectionStateV1.HEALTHY,
    }:
        return None
    selected = fireflies_runtime_generation_v1(configuration, generation)
    return _reviewed_fireflies_pair(selected, lifecycle.snapshot, tenant_id)


def _reviewed_fireflies_pair(
    selected: FirefliesSourceOnboardingRuntimeConfigV1,
    snapshot: SourceConnectionSnapshotV1,
    tenant_id: str,
) -> FirefliesInstallationConfigV1 | None:
    generation = selected.installation_generation
    _, disabled_path, enabled_path, _ = selected.artifact_paths()
    artifact, reviewed = _protected(enabled_path), _protected(disabled_path)
    if artifact is None or reviewed is None:
        return None
    if (
        not artifact.enabled
        or reviewed.enabled
        or reviewed.model_copy(update={"enabled": True}) != artifact
        or artifact.tenant_id != tenant_id
        or artifact.source_instance_id != selected.source_instance_id
        or artifact.connector_installation_id != selected.connector_installation_id
        or artifact.installation_generation != generation
        or artifact.api_url != selected.api_url
        or artifact.credential_reference.variable_name != selected.credential_variable_name
        or not artifact.webhook_enabled
        or artifact.webhook_resend_on_change != selected.webhook_resend_on_change
        or artifact.webhook_signing_secret_reference is None
        or artifact.webhook_signing_secret_reference.variable_name
        != selected.webhook_signing_secret_variable_name
        or snapshot.authority_reference != artifact.expected_user_id
        or snapshot.selected_scope_ids != ("coverage:" + artifact.coverage_mode.value,)
        or snapshot.secret_reference is None
        or snapshot.secret_reference.secret_id
        != f"secret://kubernetes/{selected.secret_namespace}/{selected.secret_name}/{selected.secret_key}"
    ):
        raise PermissionError("Fireflies artifact differs from current reviewed native authority")
    return artifact


class FirefliesStructuralEvidenceReaderV1:
    """Read pending exact source sections solely for Meeting binding."""

    def __init__(
        self,
        connect: ConnectionFactory,
        evidence: EvidenceLedger,
        current_configuration: Callable[[], FirefliesInstallationConfigV1 | None],
    ) -> None:
        self._connect, self._evidence, self._current = connect, evidence, current_configuration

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
        digest = fireflies_authority_digest_v1(current)
        if tenant_id != current.tenant_id or principal != PrincipalContext(
            tenant_id=tenant_id,
            principal_id=PrincipalId("fireflies-grounding:" + digest),
            policy_version=1,
        ):
            return None
        with self._connect() as connection:
            row = connection.execute(
                "SELECT "
                "digest.attribute_value,generation.attribute_value,"
                "connector.attribute_value,entitlement.source_acl_version "
                "FROM evidence.document_revision_sections section JOIN "
                "evidence.document_heads head "
                "USING(tenant_id,source_instance_id,document_key) "
                "JOIN evidence.document_entitlement_heads eh ON eh.tenant_id=head.tenant_id "
                "AND eh.source_instance_id=head.source_instance_id AND "
                "eh.document_key=head.document_key "
                "JOIN evidence.document_entitlement_transitions entitlement ON "
                "entitlement.tenant_id=eh.tenant_id "
                "AND entitlement.source_instance_id=eh.source_instance_id AND "
                "entitlement.document_key=eh.document_key "
                "AND entitlement.entitlement_version=eh.entitlement_version "
                + " ".join(
                    "JOIN evidence.document_revision_attributes "
                    + alias
                    + " ON "
                    + alias
                    + ".tenant_id=head.tenant_id AND "
                    + alias
                    + ".source_instance_id=head.source_instance_id AND "
                    + alias
                    + ".document_key=head.document_key AND "
                    + alias
                    + ".revision_key=head.current_revision_key AND "
                    + alias
                    + ".attribute_key='"
                    + attribute
                    + "'"
                    for alias, attribute in (
                        ("digest", "fireflies_authority_digest"),
                        ("generation", "fireflies_installation_generation"),
                        ("connector", "fireflies_connector_installation_id"),
                    )
                )
                + " WHERE section.tenant_id=%s AND section.evidence_id=%s AND "
                "head.source_instance_id=%s "
                "AND section.revision_key=head.current_revision_key AND head.is_active",
                (tenant_id, evidence_id, current.source_instance_id),
            ).fetchone()
        if (
            row is None
            or row[2] != current.connector_installation_id
            or not (
                row[:3]
                == (digest, str(current.installation_generation), current.connector_installation_id)
                or str(row[3]).startswith("fireflies-managed-v1:" + digest + ":")
            )
        ):
            return None
        value = self._evidence.get_for_grounding(tenant_id, evidence_id, principal)
        return value if self._current() == current else None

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


def assert_fireflies_custody_v1(
    connect: ConnectionFactory,
    configuration: FirefliesInstallationConfigV1,
    envelope: DocumentProjectionEnvelopeV1,
    adaptation: FirefliesMeetingDocumentV1 | FirefliesMeetingAnalysisDocumentV1,
    *,
    require_native: bool = True,
) -> None:
    """Current generation's completed governed custody, exact original object and transcript."""
    lineage = envelope.raw_lineage
    with connect() as connection:
        row = connection.execute(
            "SELECT EXISTS (SELECT 1 FROM connector_runtime.fireflies_transcript_custody capture "
            + (
                "JOIN connector_runtime.ingestion_installations native USING "
                "(tenant_id,source_instance_id,connector_installation_id,installation_generation) "
                if require_native
                else ""
            )
            + "WHERE capture.tenant_id=%s AND capture.source_instance_id=%s "
            "AND capture.connector_installation_id=%s AND capture.installation_generation=%s "
            + (
                "AND native.enabled AND NOT native.paused AND native.authority_digest=%s "
                "AND native.source_type='fireflies' "
                if require_native
                else ""
            )
            + "AND capture.status='complete' "
            "AND capture.raw_message_digest=capture.receipt_payload->>'raw_message_digest' "
            "AND capture.receipt_payload->>'resource_kind'='fireflies_transcript' "
            "AND capture.receipt_payload->>'resource_id'=%s "
            "AND capture.receipt_payload->'object_receipt'->>'object_key'=%s "
            "AND capture.receipt_payload->'object_receipt'->>'content_digest'=%s "
            "AND capture.receipt_payload->>'stream_name'=%s "
            "AND capture.captured_at=%s "
            "AND (capture.receipt_payload->'broker_receipt'->>'partition')::bigint=%s "
            "AND (capture.receipt_payload->'broker_receipt'->>'offset')::bigint>=%s)",
            (
                configuration.tenant_id,
                configuration.source_instance_id,
                configuration.connector_installation_id,
                configuration.installation_generation,
                *((fireflies_authority_digest_v1(configuration),) if require_native else ()),
                adaptation.primary_object_claim.reference_value,
                lineage.raw_object_key,
                lineage.raw_content_digest,
                lineage.raw_topic,
                envelope.normalized_at,
                lineage.partition,
                lineage.offset,
            ),
        ).fetchone()
    if row != (True,):
        raise PermissionError("Fireflies document lacks completed current exact raw custody")


def load_retired_fireflies_configuration_v1(
    configuration: FirefliesSourceOnboardingRuntimeConfigV1,
    *,
    store: PostgresSourceConnectionStoreV1,
    tenant_id: str,
    assertion: AuthorityAssertionV1,
) -> FirefliesInstallationConfigV1 | None:
    if (
        assertion.tenant_id != tenant_id
        or assertion.source_type != "fireflies"
        or assertion.source_instance_id != configuration.source_instance_id
        or assertion.connector_installation_id != configuration.connector_installation_id
        or assertion.installation_generation < configuration.installation_generation
    ):
        return None
    latest = store.latest_generation(
        connector_installation_id=configuration.connector_installation_id,
        minimum_generation=configuration.installation_generation,
    )
    if latest <= assertion.installation_generation:
        return None
    old = store.load(
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=assertion.installation_generation,
    )
    if old is None or old.snapshot.state is not SourceConnectionStateV1.DISCONNECTED:
        return None
    return _reviewed_fireflies_pair(
        fireflies_runtime_generation_v1(configuration, assertion.installation_generation),
        old.snapshot,
        tenant_id,
    )


def fireflies_normalized_delivery_retirable_v1(
    connect: ConnectionFactory,
    *,
    current_configuration: Callable[[], FirefliesInstallationConfigV1 | None],
    retired_configuration: Callable[[AuthorityAssertionV1], FirefliesInstallationConfigV1 | None],
    envelope: DocumentProjectionEnvelopeV1,
) -> bool:
    """Retire only exact custodied stale input behind a newer current native document."""
    from fyralis.connectors.document_projection import decode_document_projection_v1
    from fyralis.connectors.fireflies_documents import (
        FirefliesMeetingAnalysisDocumentV1,
        FirefliesMeetingDocumentV1,
    )

    current = current_configuration()
    if current is None:
        return False
    assertion = envelope.authority_assertion
    if (
        assertion.tenant_id != current.tenant_id
        or assertion.source_instance_id != current.source_instance_id
        or assertion.connector_installation_id != current.connector_installation_id
        or assertion.source_type != "fireflies"
    ):
        return False
    old = (
        current
        if assertion.installation_generation == current.installation_generation
        else retired_configuration(assertion)
    )
    if old is None:
        return False
    adaptation = decode_document_projection_v1(envelope)
    if not isinstance(adaptation, (FirefliesMeetingDocumentV1, FirefliesMeetingAnalysisDocumentV1)):
        return False
    if adaptation.authority_digest != fireflies_authority_digest_v1(old):
        return False
    assert_fireflies_custody_v1(
        connect,
        old,
        envelope,
        adaptation,
        require_native=old.installation_generation == current.installation_generation,
    )
    with connect() as connection:
        row = connection.execute(
            "SELECT EXISTS (SELECT 1 FROM evidence.document_heads head "
            "JOIN evidence.document_entitlement_heads eh "
            "USING(tenant_id,source_instance_id,document_key) "
            "JOIN evidence.document_entitlement_transitions entitlement ON "
            "entitlement.tenant_id=eh.tenant_id "
            "AND entitlement.source_instance_id=eh.source_instance_id AND "
            "entitlement.document_key=eh.document_key "
            "AND entitlement.entitlement_version=eh.entitlement_version "
            "JOIN evidence.document_revision_sections section ON section.tenant_id=head.tenant_id "
            "AND section.source_instance_id=head.source_instance_id AND "
            "section.document_key=head.document_key "
            "AND section.revision_key=head.current_revision_key "
            "WHERE head.tenant_id=%s AND head.source_instance_id=%s AND head.document_key=%s "
            "AND head.is_active AND eh.is_active AND entitlement.observed_at>%s "
            "AND split_part(entitlement.source_acl_version,':',2)=%s "
            "AND "
            "evidence.current_native_source_authority_valid(section.tenant_id,section.evidence_id))",
            (
                current.tenant_id,
                current.source_instance_id,
                adaptation.occurrence.document_key,
                envelope.normalized_at,
                fireflies_authority_digest_v1(current),
            ),
        ).fetchone()
    return row == (True,) and current_configuration() == current
