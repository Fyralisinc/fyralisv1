"""Strict provider-free replay into the existing normalized transport."""

import hashlib
import json
from typing import Literal

from fyralis.connectors.runtime import (
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    RawCaptureMessage,
    RawCaptureMessageV3,
    RawDeliveryV1,
)
from fyralis.evidence import RevisionCapability
from fyralis.foundation import Contract
from fyralis.ingestion import (
    APPEND_COMMAND_DOMAIN_V1,
    AccessAssertionV1,
    AuthorityAssertionV1,
    EvidenceSnapshotEnvelopeV1,
    EvidenceSnapshotPayloadV1,
    NormalizedEnvelopeV1,
    NormalizedRecordKindV1,
    ProducerVersionsV1,
    RawLineageV1,
    SourceGroundedPrimaryObjectClaimV1,
    TrustedSourceAuthorityV1,
    derive_evidence_append_command_assertion_v1,
    serialize_normalized_envelope_v1,
)

from .errors import SignalNativeError
from .evidence import signal_evidence_candidate_v1
from .parsing import parse_signal_cli_event_v1
from .types import Sha256Hex, SignalNativeAuthorityV1, SignalNativeObservationV1


class SignalNativeControlV1(Contract):
    schema_version: Literal["signal-native-control-v1"] = "signal-native-control-v1"
    authority_digest: Sha256Hex
    raw_digest: Sha256Hex
    observation: SignalNativeObservationV1
    canonical_eligible: Literal[False] = False


class SignalRawNormalizerV1:
    def __init__(
        self, authority: SignalNativeAuthorityV1, *, producer_versions: ProducerVersionsV1
    ) -> None:
        self.authority = authority
        self.producer_versions = producer_versions

    def __call__(
        self, message: RawCaptureMessage, raw_page: bytes, delivery: RawDeliveryV1
    ) -> tuple[NormalizationOutputV1, ...]:
        authority = self.authority
        if not isinstance(message, RawCaptureMessageV3) or not authority.enabled:
            raise ValueError("Signal normalization requires enabled V3 custody")
        digest = hashlib.sha256(raw_page).hexdigest()
        if (
            any(
                getattr(message, name) != getattr(authority, name)
                for name in (
                    "tenant_id",
                    "source_instance_id",
                    "connector_installation_id",
                    "installation_generation",
                )
            )
            or message.stream_name != "fyralis.v1.raw.signal"
            or delivery.stream_name != message.stream_name
            or message.ingress_kind != "signal_linked_device_event"
            or message.resource_kind != "signal_cli_receive_notification"
            or message.resource_id != digest
            or message.capture_id != digest[:32]
            or message.object_content_digest != digest
            or message.object_content_length != len(raw_page)
        ):
            raise ValueError("Signal raw custody authority mismatch")
        try:
            observation = parse_signal_cli_event_v1(authority, raw_page)
        except SignalNativeError as error:
            raise ValueError("Signal raw replay rejected") from error
        try:
            candidate = signal_evidence_candidate_v1(authority, observation)
        except ValueError:
            payload = (
                SignalNativeControlV1(
                    authority_digest=authority.authority_digest,
                    raw_digest=digest,
                    observation=observation,
                )
                .model_dump_json()
                .encode()
            )
            return (
                NormalizationOutputV1(
                    stream_name="fyralis.v1.control.signal",
                    kind=NormalizationOutputKindV1.CONTROL,
                    message_key=digest,
                    payload=payload,
                ),
            )
        trusted = TrustedSourceAuthorityV1(
            active=True,
            tenant_id=authority.tenant_id,
            source_instance_id=authority.source_instance_id,
            connector_installation_id=authority.connector_installation_id,
            installation_generation=authority.installation_generation,
            source_type="signal",
        )
        command = derive_evidence_append_command_assertion_v1(
            trusted, source_item_key=candidate.source_item_key, revision_key=candidate.revision_key
        )
        envelope = NormalizedEnvelopeV1(
            EvidenceSnapshotEnvelopeV1(
                schema_version=1,
                record_kind=NormalizedRecordKindV1.EVIDENCE_SNAPSHOT,
                authority_assertion=AuthorityAssertionV1(**trusted.model_dump(exclude={"active"})),
                raw_lineage=RawLineageV1(
                    raw_object_key=message.object_key,
                    raw_content_digest_algorithm="sha256",
                    raw_content_digest=digest,
                    raw_topic=delivery.stream_name,
                    partition=delivery.partition,
                    offset=delivery.offset,
                    ingress_kind=message.ingress_kind,
                    delivery_id=f"{delivery.stream_name}:{delivery.partition}:{delivery.offset}",
                ),
                producer_versions=self.producer_versions,
                command_domain=APPEND_COMMAND_DOMAIN_V1,
                command_id_assertion=str(command.command_id),
                normalized_at=message.captured_at,
                payload=EvidenceSnapshotPayloadV1(
                    operation="upsert_snapshot",
                    source_item_key=candidate.source_item_key,
                    revision_key=candidate.revision_key,
                    predecessor_revision_key=None,
                    revision_order=candidate.revision_order,
                    revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
                    kind=candidate.kind,
                    content=candidate.content,
                    source_created_at=candidate.source_created_at,
                    source_updated_at=candidate.source_updated_at,
                    author_locator=candidate.author_locator,
                    source_locator=candidate.source_locator,
                    access_assertion=AccessAssertionV1(
                        tenant_id=candidate.tenant_id,
                        required_compartments=candidate.access.required_compartments,
                    ),
                    attributes=candidate.attributes,
                    primary_object_claim=SourceGroundedPrimaryObjectClaimV1(
                        claim_kind="source_grounded_primary_object",
                        relationship="message_belongs_to_signal_conversation",
                        object_kind="other",
                        reference_namespace="signal.conversation.identity.v1",
                        reference_value=json.dumps(
                            [authority.account_aci, observation.conversation_id],
                            separators=(",", ":"),
                        ),
                    ),
                ),
            )
        )
        return (
            NormalizationOutputV1(
                stream_name="fyralis.v1.normalized.signal",
                kind=NormalizationOutputKindV1.NORMALIZED_ENVELOPE,
                message_key=command.command_basis_digest,
                payload=serialize_normalized_envelope_v1(envelope),
            ),
        )
