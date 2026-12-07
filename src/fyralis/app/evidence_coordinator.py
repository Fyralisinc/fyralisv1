from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol, cast

from psycopg import Connection
from psycopg.rows import dict_row
from pydantic import ValidationError

from fyralis.connectors import (
    DurableDeliveryReceiptV1,
    NormalizationRedriveAuditV1,
    RawDeliveryV1,
    ingestion_topic_v1,
    validate_bounded_native_control_v1,
)
from fyralis.evidence import (
    EvidenceLedger,
    RevisionCapability,
    SourceDescriptor,
    SourceDescriptorNotFound,
)
from fyralis.foundation import TenantId
from fyralis.ingestion import (
    AuthorityAssertionV1,
    AuthorityTransitionCompleteV1,
    ControlCompleteV1,
    IngestionDeliveryOutcomeV1,
    NormalizedDeliveryV1,
    NormalizedEnvelopeV1,
    NormalizedRecordKindV1,
    PipelineDeliveryOutcomeV1,
    TrustedBoundedSourceAuthorityV1,
    TrustedGitHubAuthorityV1,
    TrustedGrafanaAuthorityV1,
    TrustedJiraAuthorityV1,
    TrustedNativeChatAuthorityV1,
    TrustedSlackAuthorityV1,
    UnboundQuarantinedDeliveryV1,
    deserialize_normalized_envelope,
    normalized_wire_digest,
)
from fyralis.ingestion.erp_synthetic import TrustedErpSyntheticAuthorityV1
from fyralis.ingestion.sap_b1 import TrustedSapB1AuthorityV1

ConnectionFactory = Callable[[], Connection[Any]]
type TrustedAuthorityV1 = (
    TrustedJiraAuthorityV1
    | TrustedGitHubAuthorityV1
    | TrustedGrafanaAuthorityV1
    | TrustedSlackAuthorityV1
    | TrustedBoundedSourceAuthorityV1
    | TrustedNativeChatAuthorityV1
    | TrustedErpSyntheticAuthorityV1
    | TrustedSapB1AuthorityV1
)


def native_source_descriptor(
    ledger: EvidenceLedger, authority: TrustedAuthorityV1
) -> SourceDescriptor:
    source = authority.installation
    try:
        existing = ledger.descriptor(source.tenant_id, source.source_instance_id, 1)
    except SourceDescriptorNotFound:
        return ledger.register_source(
            SourceDescriptor(
                tenant_id=source.tenant_id,
                source_instance_id=source.source_instance_id,
                source_type=source.source_type,
                descriptor_version=1,
                revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
                semantic_role=f"attributed {source.source_type} work record",
                authority_notes="administrator-selected provider resources",
                freshness_notes="native provider acquisition",
            )
        )
    if existing.source_type != source.source_type:
        raise PermissionError("source descriptor type differs from native authority")
    return existing


class DurableDeliveryConsumer(Protocol):
    def poll(self) -> RawDeliveryV1 | None: ...

    def commit_durable(self, receipt: DurableDeliveryReceiptV1) -> None: ...


AuthorityLoader = Callable[[AuthorityAssertionV1], TrustedAuthorityV1]
DescriptorLoader = Callable[[TrustedAuthorityV1], SourceDescriptor]
EvidenceCoordinatorCall = Callable[
    [NormalizedDeliveryV1, TrustedAuthorityV1, SourceDescriptor],
    IngestionDeliveryOutcomeV1,
]
AuthorityObserver = Callable[[NormalizedEnvelopeV1, TrustedAuthorityV1], None]
ControlHandler = Callable[[bytes], None]


@dataclass(frozen=True)
class EvidenceCapabilityRegistrationV1:
    source: str
    accepted_normalizer_version: str
    authority_loader: AuthorityLoader
    descriptor_loader: DescriptorLoader
    coordinator: EvidenceCoordinatorCall
    authority_observer: AuthorityObserver | None = None
    retire_delivery: Callable[[RawDeliveryV1, NormalizedEnvelopeV1], bool] | None = None
    accepted_normalizer_versions: frozenset[str] | None = None

    def __post_init__(self) -> None:
        ingestion_topic_v1("normalized", self.source)
        if not self.accepted_normalizer_version.strip():
            raise ValueError("Evidence capability requires an explicit normalizer version")
        if self.accepted_normalizer_versions is not None and (
            type(self.accepted_normalizer_versions) is not frozenset
            or not self.accepted_normalizer_versions
            or any(
                not isinstance(v, str) or not v.strip() for v in self.accepted_normalizer_versions
            )
            or self.accepted_normalizer_version not in self.accepted_normalizer_versions
        ):
            raise ValueError("Evidence capability requires explicit registered versions")


class StaticEvidenceCapabilityRegistry:
    """Closed source dispatch assembled at the application composition boundary."""

    def __init__(self, registrations: Iterable[EvidenceCapabilityRegistrationV1]) -> None:
        values: dict[str, EvidenceCapabilityRegistrationV1] = {}
        for registration in registrations:
            if registration.source in values:
                raise ValueError("duplicate Evidence capability registration")
            values[registration.source] = registration
        if not values:
            raise ValueError("Evidence capability registry cannot be empty")
        self._registrations = values

    @property
    def sources(self) -> tuple[str, ...]:
        return tuple(sorted(self._registrations))

    def resolve(self, source: str) -> EvidenceCapabilityRegistrationV1:
        try:
            return self._registrations[source]
        except KeyError as error:
            raise ValueError("source has no Evidence capability") from error


class PostgresPipelineDeliveryStore:
    """Durable metadata-only outcomes for controls and authority-unbound poison records."""

    def __init__(self, connect: ConnectionFactory, *, clock: Callable[[], datetime]) -> None:
        self._connect = connect
        self._clock = clock

    def complete_control(
        self,
        delivery: RawDeliveryV1,
        *,
        cluster_id: str,
        schema_version: str,
    ) -> ControlCompleteV1:
        row = self._store(
            delivery,
            cluster_id=cluster_id,
            stage="control",
            schema_version=schema_version,
            outcome="CONTROL_COMPLETE",
            reason=None,
        )
        return ControlCompleteV1(
            outcome="CONTROL_COMPLETE",
            payload_digest=_digest(delivery.message),
            schema_version=schema_version,
            committed_at=row["committed_at"],
        )

    def quarantine(
        self,
        delivery: RawDeliveryV1,
        *,
        cluster_id: str,
        reason: str,
    ) -> UnboundQuarantinedDeliveryV1:
        stage, _source = _delivery_route(delivery)
        row = self._store(
            delivery,
            cluster_id=cluster_id,
            stage=stage,
            schema_version=None,
            outcome="QUARANTINED",
            reason=reason,
        )
        return UnboundQuarantinedDeliveryV1(
            outcome="QUARANTINED",
            payload_digest=_digest(delivery.message),
            reason=reason,
            committed_at=row["committed_at"],
        )

    def complete_authority_transition(
        self,
        delivery: RawDeliveryV1,
        *,
        cluster_id: str,
        tenant_id: str,
        record_kind: str,
    ) -> AuthorityTransitionCompleteV1:
        row = self._store(
            delivery,
            cluster_id=cluster_id,
            stage="normalized",
            schema_version="normalized-envelope-v1",
            outcome="AUTHORITY_TRANSITION_COMPLETE",
            reason=None,
        )
        return AuthorityTransitionCompleteV1(
            outcome="AUTHORITY_TRANSITION_COMPLETE",
            tenant_id=TenantId(tenant_id),
            normalized_wire_digest=normalized_wire_digest(delivery.message),
            record_kind=cast(Any, record_kind),
            committed_at=row["committed_at"],
        )

    def _store(
        self,
        delivery: RawDeliveryV1,
        *,
        cluster_id: str,
        stage: str,
        schema_version: str | None,
        outcome: str,
        reason: str | None,
    ) -> dict[str, Any]:
        values = (
            cluster_id,
            delivery.stream_name,
            delivery.partition,
            delivery.offset,
            stage,
            _digest(delivery.message),
            schema_version,
            outcome,
            reason,
        )
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                INSERT INTO ingestion.pipeline_delivery_receipts (
                    cluster_id, stream_name, partition_id, offset_id, stage,
                    payload_digest, schema_version, outcome, reason, committed_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (cluster_id, stream_name, partition_id, offset_id) DO NOTHING
                """,
                (*values, self._clock()),
            )
            cursor.execute(
                """
                SELECT * FROM ingestion.pipeline_delivery_receipts
                WHERE cluster_id = %s AND stream_name = %s
                  AND partition_id = %s AND offset_id = %s
                """,
                values[:4],
            )
            row: dict[str, Any] | None = cursor.fetchone()
        if row is None:
            raise RuntimeError("pipeline delivery receipt disappeared")
        actual = tuple(
            row[field]
            for field in (
                "cluster_id",
                "stream_name",
                "partition_id",
                "offset_id",
                "stage",
                "payload_digest",
                "schema_version",
                "outcome",
                "reason",
            )
        )
        if actual != values:
            raise ValueError("delivery position contains a different payload or outcome")
        return row


@dataclass
class EvidenceCoordinatorWorker:
    consumer: DurableDeliveryConsumer
    registry: StaticEvidenceCapabilityRegistry
    non_evidence_store: PostgresPipelineDeliveryStore
    cluster_id: str
    control_handlers: Mapping[str, ControlHandler] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.cluster_id.strip():
            raise ValueError("Evidence coordinator cluster identity cannot be blank")

    def process_one(self) -> IngestionDeliveryOutcomeV1 | PipelineDeliveryOutcomeV1 | None:
        delivery = self.consumer.poll()
        if delivery is None:
            return None
        stage, source = _delivery_route(delivery)
        if stage == "control":
            try:
                schema_version = _validate_control(delivery.message, source=source)
            except ValueError:
                outcome: IngestionDeliveryOutcomeV1 | PipelineDeliveryOutcomeV1 = (
                    self.non_evidence_store.quarantine(
                        delivery,
                        cluster_id=self.cluster_id,
                        reason="invalid_control_record",
                    )
                )
            else:
                handler = self.control_handlers.get(source)
                try:
                    if handler is not None and schema_version != "normalization-redrive-audit-v1":
                        handler(delivery.message)
                except PermissionError:
                    outcome = self.non_evidence_store.quarantine(
                        delivery,
                        cluster_id=self.cluster_id,
                        reason="source_control_authority_denied",
                    )
                else:
                    outcome = self.non_evidence_store.complete_control(
                        delivery,
                        cluster_id=self.cluster_id,
                        schema_version=schema_version,
                    )
            self._commit(delivery, outcome.outcome)
            return outcome

        registration = self.registry.resolve(source)
        try:
            envelope = deserialize_normalized_envelope(delivery.message)
        except ValueError:
            outcome = self.non_evidence_store.quarantine(
                delivery,
                cluster_id=self.cluster_id,
                reason="invalid_normalized_envelope",
            )
            self._commit(delivery, outcome.outcome)
            return outcome
        if envelope.authority_assertion.source_type != source:
            outcome = self.non_evidence_store.quarantine(
                delivery,
                cluster_id=self.cluster_id,
                reason="source_topic_mismatch",
            )
            self._commit(delivery, outcome.outcome)
            return outcome
        if envelope.producer_versions.normalizer_version not in (
            registration.accepted_normalizer_versions
            or frozenset({registration.accepted_normalizer_version})
        ):
            outcome = self.non_evidence_store.quarantine(
                delivery,
                cluster_id=self.cluster_id,
                reason="normalizer_version_mismatch",
            )
            self._commit(delivery, outcome.outcome)
            return outcome
        if registration.retire_delivery is not None and registration.retire_delivery(
            delivery, envelope
        ):
            outcome = self.non_evidence_store.quarantine(
                delivery, cluster_id=self.cluster_id, reason="retired_native_evidence_generation"
            )
            self._commit(delivery, outcome.outcome)
            return outcome
        try:
            authority = registration.authority_loader(envelope.authority_assertion)
        except PermissionError:
            outcome = self.non_evidence_store.quarantine(
                delivery,
                cluster_id=self.cluster_id,
                reason="source_authority_denied",
            )
            self._commit(delivery, outcome.outcome)
            return outcome
        if envelope.record_kind is not NormalizedRecordKindV1.EVIDENCE_SNAPSHOT:
            if registration.authority_observer is None:
                outcome = self.non_evidence_store.quarantine(
                    delivery,
                    cluster_id=self.cluster_id,
                    reason="unsupported_authority_transition",
                )
            else:
                registration.authority_observer(envelope, authority)
                outcome = self.non_evidence_store.complete_authority_transition(
                    delivery,
                    cluster_id=self.cluster_id,
                    tenant_id=str(authority.installation.tenant_id),
                    record_kind=envelope.record_kind.value,
                )
            self._commit(delivery, outcome.outcome)
            return outcome
        descriptor = registration.descriptor_loader(authority)
        outcome = registration.coordinator(
            NormalizedDeliveryV1(
                cluster_id=self.cluster_id,
                stream_name=delivery.stream_name,
                partition=delivery.partition,
                offset=delivery.offset,
                envelope_bytes=delivery.message,
            ),
            authority,
            descriptor,
        )
        if outcome.normalized_wire_digest != _digest(delivery.message):
            raise RuntimeError("durable coordinator outcome does not match delivery")
        if (
            outcome.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
            and registration.authority_observer is not None
        ):
            registration.authority_observer(envelope, authority)
        self._commit(delivery, outcome.outcome)
        return outcome

    def run_bounded(
        self, *, max_messages: int
    ) -> tuple[IngestionDeliveryOutcomeV1 | PipelineDeliveryOutcomeV1, ...]:
        if max_messages < 1:
            raise ValueError("Evidence coordinator message bound must be positive")
        outcomes: list[IngestionDeliveryOutcomeV1 | PipelineDeliveryOutcomeV1] = []
        while len(outcomes) < max_messages:
            outcome = self.process_one()
            if outcome is None:
                break
            outcomes.append(outcome)
        return tuple(outcomes)

    def _commit(self, delivery: RawDeliveryV1, outcome: str) -> None:
        self.consumer.commit_durable(
            DurableDeliveryReceiptV1(
                stream_name=delivery.stream_name,
                partition=delivery.partition,
                offset=delivery.offset,
                message_digest=_digest(delivery.message),
                outcome=cast(Any, outcome),
            )
        )


def _delivery_route(delivery: RawDeliveryV1) -> tuple[str, str]:
    parts = delivery.stream_name.split(".")
    if (
        len(parts) != 4
        or parts[:2] != ["fyralis", "v1"]
        or parts[2]
        not in {
            "normalized",
            "control",
        }
    ):
        raise ValueError("delivery stream is outside the Evidence coordinator manifest")
    ingestion_topic_v1(parts[2], parts[3])
    return parts[2], parts[3]


def _validate_control(payload: bytes, *, source: str) -> str:
    try:
        value = json.loads(payload, object_pairs_hook=_reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("invalid control JSON") from error
    if not isinstance(value, dict) or type(value.get("schema_version")) is not str:
        raise ValueError("invalid control record")
    schema = str(value["schema_version"])
    # Redrive is a shared transport concern, so its audit contract is valid on
    # every source control topic. Validate it before source-local controls;
    # otherwise sources with strict local schemas cannot durably record a
    # shared redrive attempt.
    if schema == "normalization-redrive-audit-v1":
        try:
            audit = NormalizationRedriveAuditV1.model_validate(value, strict=True)
        except ValidationError as error:
            raise ValueError("invalid redrive control") from error
        if audit.raw_stream_name != ingestion_topic_v1("raw", source):
            raise ValueError("redrive control source does not match its topic")
        return schema
    if source == "sap_b1":
        if (
            set(value) != {"schema_version", "reason", "capture_id", "raw_digest"}
            or schema != "sap-b1-control-v1"
            or value.get("reason") != "empty_page"
            or type(value.get("capture_id")) is not str
            or len(value["capture_id"]) != 32
            or not set(value["capture_id"]) <= set("0123456789abcdef")
            or type(value.get("raw_digest")) is not str
            or len(value["raw_digest"]) != 64
            or not set(value["raw_digest"]) <= set("0123456789abcdef")
        ):
            raise ValueError("invalid SAP control record")
        return schema
    if source == "erp_synthetic":
        from fyralis.connectors.erp_synthetic.normalization import ErpNormalizationControlV1

        ErpNormalizationControlV1.model_validate(value, strict=True)
        return schema
    if source in {"fireflies", "gmail", "google_calendar", "google_drive"}:
        from fyralis.connectors import (
            DocumentNormalizationControlV1,
        )

        try:
            control = DocumentNormalizationControlV1.model_validate(value, strict=True)
        except ValidationError as error:
            raise ValueError("invalid document normalization control") from error
        if control.source != source:
            raise ValueError("document normalization control source mismatch")
        return schema
    if source == "github" and schema == "github-resource-normalization-control-v1":
        expected = {"capture_id", "reason", "resource_id", "schema_version"}
        if (
            set(value) != expected
            or type(value.get("capture_id")) is not str
            or len(str(value["capture_id"])) != 32
            or not set(str(value["capture_id"])) <= set("0123456789abcdef")
            or value.get("reason") != "empty_provider_page"
            or type(value.get("resource_id")) is not str
            or not str(value["resource_id"]).strip()
        ):
            raise ValueError("invalid GitHub control record")
        return schema
    if source == "slack" and schema == "slack-resource-normalization-control-v1":
        expected = {
            "capture_id",
            "reason",
            "resource_id",
            "schema_version",
            "source_item_key",
        }
        if (
            set(value) != expected
            or type(value.get("capture_id")) is not str
            or len(str(value["capture_id"])) != 32
            or not set(str(value["capture_id"])) <= set("0123456789abcdef")
            or value.get("reason")
            not in {
                "attachment_only_message",
                "media_captured_pending_interpretation",
                "media_file_lifecycle_captured",
                "empty_file",
                "empty_message",
                "empty_page",
                "file_read_scope_unavailable",
                "file_too_large_for_text",
                "unsupported_binary_file",
                "unsupported_message",
            }
            or any(
                type(value.get(field)) is not str or not str(value[field]).strip()
                for field in ("resource_id", "source_item_key")
            )
        ):
            raise ValueError("invalid Slack control record")
        return schema
    if source == "github":
        from fyralis.connectors import GitHubWebhookControlV1

        try:
            GitHubWebhookControlV1.model_validate_json(payload, strict=True)
        except ValidationError as error:
            raise ValueError("invalid GitHub webhook control") from error
        return schema
    if source == "discord":
        from fyralis.connectors import (
            DiscordNativeControlV1,
        )

        try:
            if schema == "discord-managed-gateway-control-v2":
                from fyralis.app.discord_gateway_ingestion import DiscordGatewayControlV2

                DiscordGatewayControlV2.model_validate_json(payload, strict=True)
            else:
                DiscordNativeControlV1.model_validate(value, strict=True)
        except ValidationError as error:
            raise ValueError("invalid Discord native control") from error
        return schema
    if source == "signal":
        from fyralis.connectors import (
            SignalNativeControlV1,
        )

        try:
            SignalNativeControlV1.model_validate(value, strict=True)
        except ValidationError as error:
            raise ValueError("invalid Signal native control") from error
        return schema
    if source == "telegram":
        from fyralis.connectors import (
            TelegramManagedControlV2,
            TelegramNativeControlV1,
        )

        try:
            if schema == "telegram-managed-native-control-v2":
                TelegramManagedControlV2.model_validate_json(payload, strict=True)
            else:
                TelegramNativeControlV1.model_validate_json(payload, strict=True)
        except ValidationError as error:
            raise ValueError("invalid Telegram native control") from error
        return schema
    if source in {"ashby", "aws", "figma", "hibob", "miro"}:
        validate_bounded_native_control_v1(source, schema, payload)
        return schema
    expected = {
        "capture_id",
        "reason",
        "revision_key",
        "schema_version",
        "source_item_key",
    }
    if source != "jira" or schema != "jira-normalization-control-v1" or set(value) != expected:
        grafana_expected = {
            "capture_id",
            "object_content_digest",
            "raw_object_key",
            "resource_id",
            "resource_kind",
            "schema_version",
        }
        if (
            source == "grafana"
            and schema
            in {"grafana-configuration-custodied-v1", "grafana-empty-annotation-custodied-v1"}
            and set(value) == grafana_expected
            and all(
                type(value.get(field)) is str and str(value[field]).strip()
                for field in grafana_expected - {"schema_version"}
            )
            and len(str(value["capture_id"])) == 32
            and set(str(value["capture_id"])) <= set("0123456789abcdef")
            and len(str(value["object_content_digest"])) == 64
            and set(str(value["object_content_digest"])) <= set("0123456789abcdef")
            and str(value["raw_object_key"]).startswith("raw/v2/")
            and len(str(value["raw_object_key"])) == len("raw/v2/") + 64
            and set(str(value["raw_object_key"])[len("raw/v2/") :]) <= set("0123456789abcdef")
            and (
                (
                    schema == "grafana-configuration-custodied-v1"
                    and value["resource_kind"]
                    in {"grafana_folder_page", "grafana_dashboard_page", "grafana_alert_rule_page"}
                )
                or (
                    schema == "grafana-empty-annotation-custodied-v1"
                    and value["resource_kind"] == "grafana_annotation_page"
                )
            )
        ):
            return schema
        resource_expected = expected | {"resource_id"}
        if (
            source != "jira"
            or schema != "jira-resource-normalization-control-v1"
            or set(value) != resource_expected
            or value.get("reason") not in {"empty", "empty_page", "no_change", "restricted"}
            or any(
                type(value.get(field)) is not str or not str(value[field]).strip()
                for field in (
                    "capture_id",
                    "resource_id",
                    "revision_key",
                    "source_item_key",
                )
            )
        ):
            raise ValueError("unsupported control record")
        return schema
    if value["reason"] != "empty_description" or any(
        type(value[field]) is not str or not value[field].strip()
        for field in ("capture_id", "revision_key", "source_item_key")
    ):
        raise ValueError("invalid Jira control record")
    return schema


def _reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate control field")
        result[key] = value
    return result


def _digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()
