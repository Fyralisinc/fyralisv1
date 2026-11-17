"""Source-proven terminal retirement of disconnected native normalized Evidence."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

from psycopg import Connection

from fyralis.app.figma_authority import (
    _assert_current_figma_installation,
    load_current_figma_configuration_v1,
)
from fyralis.app.figma_ingestion_capability import FIGMA_MANAGED_PRODUCER_VERSIONS
from fyralis.app.grafana_authority import load_current_grafana_configuration_v1
from fyralis.app.grafana_ingestion_capability import (
    GRAFANA_MANAGED_PRODUCER_VERSIONS,
    current_grafana_authority_v1,
)
from fyralis.app.hr_source_authority import (
    _reference as hr_reference,
)
from fyralis.app.hr_source_authority import (
    _scopes as hr_scopes,
)
from fyralis.app.hr_source_authority import (
    _trusted as trusted_hr,
)
from fyralis.app.hr_source_authority import (
    current_hr_authority_v1,
    load_current_hr_configuration_v1,
)
from fyralis.app.hr_source_ingestion_capability import HR_MANAGED_PRODUCER_VERSIONS
from fyralis.app.source_activation_ashby import _position as ashby_position
from fyralis.app.source_activation_figma import _read_context
from fyralis.app.source_activation_hibob import _checkpoint as hibob_checkpoint
from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.connectors.ashby.native import AshbyAuthorityV1, AshbyRawNormalizerV1
from fyralis.connectors.figma import (
    FigmaAuthorityV1,
    FigmaRawNormalizerV1,
    authority_digest,
    decode_page,
    normalize_figma_page_v1,
    trusted_figma_authority_v1,
)
from fyralis.connectors.figma.native import FigmaControlV1
from fyralis.connectors.grafana import (
    GrafanaInstallationConfigV1,
    GrafanaRawPageKindV1,
    normalize_grafana_raw_capture_v1,
    replay_grafana_raw_page_custody_v1,
    trusted_grafana_authority_v1,
)
from fyralis.connectors.hibob.native import HiBobInstallationV1, HiBobRawNormalizerV1
from fyralis.connectors.runtime import (
    RawCaptureCommandV2,
    RawCaptureCommandV3,
    RawCustodyReceiptV3,
    RawDeliveryV1,
    RawObjectReader,
    RawObjectReceiptV2,
    deserialize_raw_capture_message,
    raw_object_key_v2,
)
from fyralis.connectors.runtime.types import (
    raw_broker_message_bytes_v3,
    raw_broker_message_for_capture_v2,
)
from fyralis.evidence import RevisionCapability, SourceDescriptor
from fyralis.ingestion import (
    EvidenceSnapshotEnvelopeV1,
    NormalizedEnvelopeV1,
    RejectedNormalizedEnvelopeV1,
    adapt_bounded_source_snapshot_v1,
    adapt_grafana_snapshot_v1,
    serialize_normalized_envelope_v1,
)

RETIRED_NATIVE_EVIDENCE_REASON_V1 = "retired_native_evidence_generation"
ConnectionFactory = Callable[[], Connection[Any]]


def _protected(path: Path, model: Any) -> Any:
    if (
        not path.is_absolute()
        or path.is_symlink()
        or not path.is_file()
        or path.stat().st_mode & 0o077
        or path.stat().st_size > 1_048_576
    ):
        raise PermissionError("Retired source approval is unavailable or unprotected")
    try:
        return model.model_validate_json(path.read_bytes(), strict=True)
    except (OSError, ValueError) as error:
        raise PermissionError("Retired source approval is malformed") from error


def _retired_configuration(configuration: Any, generation: int, tenant_id: str) -> Any:
    directory = configuration.artifact_directory
    if generation != configuration.installation_generation:
        directory = directory / f"generation-{generation}"
    model = {
        "grafana": GrafanaInstallationConfigV1,
        "figma": FigmaAuthorityV1,
        "ashby": AshbyAuthorityV1,
        "hibob": HiBobInstallationV1,
    }[configuration.source_key]
    approved = _protected(directory / "disabled.json", model)
    old = _protected(directory / "enabled.json", model)
    if (
        approved.enabled
        or not old.enabled
        or approved.model_copy(update={"enabled": True}) != old
        or old.tenant_id != tenant_id
        or old.source_instance_id != configuration.source_instance_id
        or old.connector_installation_id != configuration.connector_installation_id
        or old.installation_generation != generation
    ):
        raise PermissionError("Retired source differs from exact protected review")
    return old


def _grafana_original(
    envelope: NormalizedEnvelopeV1, old: GrafanaInstallationConfigV1, reader: RawObjectReader
) -> tuple[bytes, ...]:
    lineage = envelope.raw_lineage
    raw = reader.read(lineage.raw_object_key)
    if hashlib.sha256(raw).hexdigest() != lineage.raw_content_digest:
        raise PermissionError("Retired Grafana original custody digest differs")
    if len(raw) > (old.http_limits.max_response_bytes * 4 + 2) // 3 + 65_536:
        raise PermissionError("Retired Grafana custody exceeds its original bounded response")
    if lineage.ingress_kind == "grafana_webhook":
        value = json.loads(raw)
        capture_id = str(value["signed_payload_digest"])[:32]
        resource_kind, resource_id = "grafana_webhook_delivery", f"signed-payload:{capture_id}"
    elif lineage.ingress_kind == "grafana_poll":
        page = replay_grafana_raw_page_custody_v1(raw, old)
        identity = {
            "kind": page.kind,
            "request_cursor": page.request_cursor,
            "resource_id": page.resource_id,
            "window_from_milliseconds": page.window_from_milliseconds,
            "window_to_milliseconds": page.window_to_milliseconds,
        }
        capture_id = hashlib.sha256(
            json.dumps(identity, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
        ).hexdigest()[:32]
        if page.kind is not GrafanaRawPageKindV1.ANNOTATIONS:
            raise PermissionError("Retired Grafana Evidence is not an occurrence custody page")
        resource_kind, resource_id = "grafana_annotation_page", page.resource_id
    else:
        raise PermissionError("Retired Grafana ingress differs from original producer")
    command = RawCaptureCommandV2(
        tenant_id=old.tenant_id,
        source_instance_id=old.source_instance_id,
        connector_installation_id=old.connector_installation_id,
        installation_generation=old.installation_generation,
        capture_id=capture_id,
        ingress_kind=lineage.ingress_kind,
        resource_kind=resource_kind,
        resource_id=resource_id,
        stream_name="fyralis.v1.raw.grafana",
    )
    if (
        lineage.raw_topic != command.stream_name
        or lineage.raw_object_key != raw_object_key_v2(command)
        or lineage.delivery_id != f"{lineage.raw_topic}:{lineage.partition}:{lineage.offset}"
    ):
        raise PermissionError("Retired Grafana raw lineage differs from original source identity")
    wire = raw_broker_message_for_capture_v2(
        command,
        RawObjectReceiptV2(
            object_key=lineage.raw_object_key,
            content_digest=lineage.raw_content_digest,
            content_length=len(raw),
        ),
    )
    raw_delivery = RawDeliveryV1(
        stream_name=lineage.raw_topic,
        partition=lineage.partition,
        offset=lineage.offset,
        message=wire,
    )
    outputs = normalize_grafana_raw_capture_v1(
        deserialize_raw_capture_message(wire),
        raw,
        raw_delivery,
        configuration=old,
        producer_versions=envelope.producer_versions,
        normalized_at=envelope.root.normalized_at,
    )
    return tuple(output.payload for output in outputs if output.kind.value == "normalized_envelope")


def _figma_original(
    envelope: NormalizedEnvelopeV1,
    old: FigmaAuthorityV1,
    connect: ConnectionFactory,
    reader: RawObjectReader,
) -> tuple[bytes, ...]:
    lineage = envelope.raw_lineage
    with connect() as connection:
        rows = connection.execute(
            "SELECT command_payload,receipt_payload,command_digest,cursor_after "
            "FROM connector_runtime.raw_capture_attempts WHERE tenant_id=%s "
            "AND source_instance_id=%s "
            "AND connector_installation_id=%s AND installation_generation=%s "
            "AND status='complete' AND cycle_complete "
            "AND receipt_payload->'object_receipt'->>'object_key'=%s LIMIT 2",
            (
                old.tenant_id,
                old.source_instance_id,
                old.connector_installation_id,
                old.installation_generation,
                lineage.raw_object_key,
            ),
        ).fetchall()
    if len(rows) != 1:
        raise PermissionError("Retired Figma Evidence lacks unique complete original custody")
    command = RawCaptureCommandV3.model_validate_json(json.dumps(rows[0][0]), strict=True)
    receipt = RawCustodyReceiptV3.model_validate_json(json.dumps(rows[0][1]), strict=True)
    expected_command = RawCaptureCommandV3.model_validate(
        receipt.model_dump(mode="python", include=set(RawCaptureCommandV3.model_fields)),
        strict=True,
    )
    if (
        command != expected_command
        or receipt.tenant_id != old.tenant_id
        or receipt.source_instance_id != old.source_instance_id
        or receipt.connector_installation_id != old.connector_installation_id
        or receipt.installation_generation != old.installation_generation
    ):
        raise PermissionError("Retired Figma original receipt differs from its command authority")
    command_digest = hashlib.sha256(
        json.dumps(
            command.model_dump(mode="json"),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode()
    ).hexdigest()
    if (
        command_digest != rows[0][2]
        or receipt.page_digest != lineage.raw_content_digest
        or receipt.stream_name != lineage.raw_topic
        or receipt.ingress_kind != lineage.ingress_kind
        or receipt.resource_kind != "figma_file"
        or lineage.delivery_id != f"{lineage.raw_topic}:{lineage.partition}:{lineage.offset}"
    ):
        raise PermissionError("Retired Figma original command or lineage differs")
    wire = raw_broker_message_bytes_v3(receipt)
    raw = reader.read(lineage.raw_object_key)
    if len(raw) > old.max_response_bytes or hashlib.sha256(raw).hexdigest() != receipt.page_digest:
        raise PermissionError("Retired Figma original body exceeds or differs from custody")
    context = _read_context(rows[0][3])
    inventory = None
    inventory_receipt = None
    if context.project_inventory_capture_id is not None:
        with connect() as connection:
            parent = connection.execute(
                "SELECT command_payload,receipt_payload,command_digest,cursor_after "
                "FROM connector_runtime.raw_capture_attempts WHERE tenant_id=%s "
                "AND source_instance_id=%s AND connector_installation_id=%s "
                "AND installation_generation=%s AND capture_id=%s "
                "AND status='complete' AND cycle_complete",
                (
                    old.tenant_id,
                    old.source_instance_id,
                    old.connector_installation_id,
                    old.installation_generation,
                    context.project_inventory_capture_id,
                ),
            ).fetchone()
        if parent is None:
            raise PermissionError("Retired Figma original folder custody is unavailable")
        parent_command = RawCaptureCommandV3.model_validate_json(json.dumps(parent[0]), strict=True)
        inventory_receipt = RawCustodyReceiptV3.model_validate_json(
            json.dumps(parent[1]), strict=True
        )
        expected_parent = RawCaptureCommandV3.model_validate(
            inventory_receipt.model_dump(
                mode="python", include=set(RawCaptureCommandV3.model_fields)
            ),
            strict=True,
        )
        if (
            parent_command != expected_parent
            or inventory_receipt.tenant_id != old.tenant_id
            or inventory_receipt.source_instance_id != old.source_instance_id
            or inventory_receipt.connector_installation_id != old.connector_installation_id
            or inventory_receipt.installation_generation != old.installation_generation
        ):
            raise PermissionError("Retired Figma folder receipt differs from its command authority")
        parent_digest = hashlib.sha256(
            json.dumps(
                parent_command.model_dump(mode="json"),
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
            ).encode()
        ).hexdigest()
        parent_context = _read_context(parent[3])
        if (
            parent_digest != parent[2]
            or parent_context.read.kind != "project"
            or parent_context.read.resource_id not in old.project_ids
            or inventory_receipt.capture_id != context.project_inventory_capture_id
            or inventory_receipt.captured_at != parent_command.captured_at
        ):
            raise PermissionError("Retired Figma folder command/context differs from original")
        parent_raw = reader.read(inventory_receipt.object_receipt.object_key)
        if (
            len(parent_raw) != inventory_receipt.object_receipt.content_length
            or len(parent_raw) > old.max_response_bytes
            or hashlib.sha256(parent_raw).hexdigest() != inventory_receipt.page_digest
        ):
            raise PermissionError("Retired Figma original folder bytes differ from custody")
        inventory = decode_page(old, parent_context.read, parent_raw)
    normalizer = FigmaRawNormalizerV1(
        old,
        context.read,
        producer_versions=envelope.producer_versions,
        project_inventory=inventory,
        inventory_custody=inventory_receipt,
    )
    outputs = normalizer(
        deserialize_raw_capture_message(wire),
        raw,
        RawDeliveryV1(
            stream_name=lineage.raw_topic,
            partition=lineage.partition,
            offset=lineage.offset,
            message=wire,
        ),
    )
    return tuple(output.payload for output in outputs if output.kind.value == "normalized_envelope")


def _hr_original(
    envelope: NormalizedEnvelopeV1, old: Any, connect: ConnectionFactory, reader: RawObjectReader
) -> tuple[bytes, ...]:
    """Reproduce one retired native jobs/profile wire from complete immutable custody."""
    lineage = envelope.raw_lineage
    with connect() as connection:
        rows = connection.execute(
            "SELECT command_payload,receipt_payload,command_digest,"
            "cursor_before,cursor_version_before "
            "FROM connector_runtime.raw_capture_attempts WHERE tenant_id=%s "
            "AND source_instance_id=%s "
            "AND connector_installation_id=%s AND installation_generation=%s AND status='complete' "
            "AND receipt_payload->'object_receipt'->>'object_key'=%s LIMIT 2",
            (
                old.tenant_id,
                old.source_instance_id,
                old.connector_installation_id,
                old.installation_generation,
                lineage.raw_object_key,
            ),
        ).fetchall()
    if len(rows) != 1:
        raise PermissionError("Retired HR Evidence lacks unique complete original custody")
    command = RawCaptureCommandV3.model_validate_json(json.dumps(rows[0][0]), strict=True)
    receipt = RawCustodyReceiptV3.model_validate_json(json.dumps(rows[0][1]), strict=True)
    expected_command = RawCaptureCommandV3.model_validate(
        receipt.model_dump(mode="python", include=set(RawCaptureCommandV3.model_fields)),
        strict=True,
    )
    digest = hashlib.sha256(
        json.dumps(
            command.model_dump(mode="json"),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode()
    ).hexdigest()
    if (
        command != expected_command
        or digest != rows[0][2]
        or receipt.tenant_id != old.tenant_id
        or receipt.source_instance_id != old.source_instance_id
        or receipt.connector_installation_id != old.connector_installation_id
        or receipt.installation_generation != old.installation_generation
        or receipt.page_digest != lineage.raw_content_digest
        or receipt.stream_name != lineage.raw_topic
        or receipt.ingress_kind != lineage.ingress_kind
        or lineage.delivery_id != f"{lineage.raw_topic}:{lineage.partition}:{lineage.offset}"
    ):
        raise PermissionError("Retired HR original command, receipt or lineage differs")
    raw = reader.read(lineage.raw_object_key)
    limit = (
        old.max_response_bytes
        if isinstance(old, AshbyAuthorityV1)
        else old.http_limits.max_response_bytes
    )
    if (
        len(raw) > limit
        or len(raw) != receipt.object_receipt.content_length
        or hashlib.sha256(raw).hexdigest() != receipt.page_digest
    ):
        raise PermissionError("Retired HR original body exceeds or differs from custody")
    wire = raw_broker_message_bytes_v3(receipt)
    message = deserialize_raw_capture_message(wire)
    delivery = RawDeliveryV1(
        stream_name=lineage.raw_topic,
        partition=lineage.partition,
        offset=lineage.offset,
        message=wire,
    )
    normalizer = (
        AshbyRawNormalizerV1(
            old,
            ashby_position(rows[0][3], old, rows[0][4]),
            producer_versions=envelope.producer_versions,
        )
        if isinstance(old, AshbyAuthorityV1)
        else HiBobRawNormalizerV1(
            old,
            hibob_checkpoint(rows[0][3], old, rows[0][4], receipt.captured_at),
            producer_versions=envelope.producer_versions,
        )
    )
    return tuple(
        output.payload
        for output in normalizer(message, raw, delivery)
        if output.kind.value == "normalized_envelope"
    )


def _retirement_context(
    configuration: Any,
    generation: int,
    *,
    tenant_id: str,
    authority_connect: ConnectionFactory,
    store: PostgresSourceConnectionStoreV1,
) -> tuple[Any, int, Any] | None:
    source = configuration.source_key
    latest = store.latest_generation(
        connector_installation_id=configuration.connector_installation_id,
        minimum_generation=configuration.installation_generation,
    )
    if generation >= latest:
        return None
    predecessor = store.load(
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=generation,
    )
    successor = store.load(
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=latest,
    )
    if (
        predecessor is None
        or predecessor.snapshot.state is not SourceConnectionStateV1.DISCONNECTED
        or successor is None
        or successor.snapshot.state
        not in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
    ):
        return None
    if not any(r.to_state is SourceConnectionStateV1.ACTIVE for r in predecessor.receipts):
        raise PermissionError("Retired Evidence predecessor was never explicitly activated")
    old = _retired_configuration(configuration, generation, tenant_id)
    loader = (
        load_current_hr_configuration_v1
        if source in {"ashby", "hibob"}
        else load_current_grafana_configuration_v1
        if source == "grafana"
        else load_current_figma_configuration_v1
    )
    current = loader(configuration, store=store, tenant_id=tenant_id)
    if (
        current is None
        or predecessor.snapshot.authority_reference != successor.snapshot.authority_reference
    ):
        return None
    target = configuration.target()
    expected_secret = (
        f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"
    )
    if (
        predecessor.snapshot.secret_reference is None
        or predecessor.snapshot.secret_reference.secret_id != expected_secret
    ):
        raise PermissionError("Retired Evidence credential locator differs from reviewed source")
    if source == "grafana":
        if (
            old.credential_reference.variable_name != configuration.credential_variable_name
            or old.webhook.signing_secret_reference is None
            or old.webhook.signing_secret_reference.variable_name
            != configuration.webhook_signing_secret_variable_name
        ):
            raise PermissionError(
                "Retired Grafana configuration differs from managed secret template"
            )
    elif source in {"ashby", "hibob"}:
        credential = (
            expected_secret if source == "ashby" else configuration.native_credential_reference
        )
        if (
            old.credential_reference != credential
            or old.required_compartments != configuration.required_compartments
        ):
            raise PermissionError(
                "Retired HR configuration differs from managed credential/audience"
            )
    elif old.credential_reference != expected_secret:
        raise PermissionError("Retired Figma configuration differs from managed secret template")
    if source in {"ashby", "hibob"}:
        if not isinstance(current, (AshbyAuthorityV1, HiBobInstallationV1)):
            raise PermissionError("Retired HR successor has another source contract")
        current_hr_authority_v1(authority_connect, current)
        expected_reference = hr_reference(old)
        scopes = set(hr_scopes(old))
    elif source == "grafana":
        current_grafana_authority_v1(authority_connect, cast(GrafanaInstallationConfigV1, current))
        expected_reference = f"org:{old.expected_organization_id}"
        scopes = {
            *(f"folder:{v}" for v in old.selected_folder_uids),
            *(f"dashboard:{v}" for v in old.selected_dashboard_uids),
            *(f"alert:{v}" for v in old.selected_alert_rule_uids),
        }
    else:
        _assert_current_figma_installation(authority_connect, cast(FigmaAuthorityV1, current))
        expected_reference = f"organization:{old.organization_id}"
        scopes = {
            *(f"file:{v}" for v in old.file_keys),
            *(f"project:{v}" for v in old.project_ids),
        }
        if old.required_compartments != configuration.required_compartments:
            raise PermissionError("Retired Figma audience differs from configured source")
    if (
        predecessor.snapshot.authority_reference != expected_reference
        or set(predecessor.snapshot.selected_scope_ids) != scopes
    ):
        raise PermissionError("Retired Evidence approval differs from disconnected native scope")
    return old, latest, successor.snapshot


def build_retired_native_evidence_callback(
    configuration: Any,
    *,
    tenant_id: str,
    connect: ConnectionFactory,
    authority_connect: ConnectionFactory,
    reader: RawObjectReader | None,
    cluster_id: str,
) -> Callable[[RawDeliveryV1, NormalizedEnvelopeV1], bool]:
    if configuration.source_key not in {"grafana", "figma", "ashby", "hibob"}:
        raise ValueError("Native Evidence retirement requires its source-owned proof")
    source = configuration.source_key
    store = PostgresSourceConnectionStoreV1(authority_connect, tenant_id=tenant_id)

    def retire(delivery: RawDeliveryV1, envelope: NormalizedEnvelopeV1) -> bool:
        asserted = envelope.authority_assertion
        if (
            asserted.tenant_id != tenant_id
            or asserted.source_type != source
            or asserted.source_instance_id != configuration.source_instance_id
            or asserted.connector_installation_id != configuration.connector_installation_id
            or asserted.installation_generation < configuration.installation_generation
        ):
            raise PermissionError(
                "Retired Evidence does not belong to the configured native source"
            )
        context = _retirement_context(
            configuration,
            asserted.installation_generation,
            tenant_id=tenant_id,
            authority_connect=authority_connect,
            store=store,
        )
        if context is None:
            return False
        old, latest, successor_snapshot = context
        if not isinstance(envelope.root, EvidenceSnapshotEnvelopeV1):
            raise PermissionError("Retired native Evidence is not an occurrence/file snapshot")
        digest = hashlib.sha256(delivery.message).hexdigest()
        with connect() as connection:
            known = connection.execute(
                "SELECT 1 FROM ingestion.normalized_delivery_receipts "
                "WHERE normalized_wire_digest=%s AND validated_authority @> %s::jsonb "
                "AND outcome='EVIDENCE_STORED_PENDING_GROUNDING' LIMIT 1",
                (digest, json.dumps(asserted.model_dump(mode="json"))),
            ).fetchone()
            terminal = connection.execute(
                "SELECT 1 FROM ingestion.pipeline_delivery_receipts "
                "WHERE cluster_id=%s AND stream_name=%s AND partition_id=%s AND offset_id=%s "
                "AND payload_digest=%s AND outcome='QUARANTINED' AND reason=%s",
                (
                    cluster_id,
                    delivery.stream_name,
                    delivery.partition,
                    delivery.offset,
                    digest,
                    RETIRED_NATIVE_EVIDENCE_REASON_V1,
                ),
            ).fetchone()
        if serialize_normalized_envelope_v1(envelope) != delivery.message:
            raise PermissionError("Retired Evidence wire is not the canonical original envelope")
        if known is None and terminal is None:
            expected_versions = (
                HR_MANAGED_PRODUCER_VERSIONS[source]
                if source in {"ashby", "hibob"}
                else GRAFANA_MANAGED_PRODUCER_VERSIONS
                if source == "grafana"
                else FIGMA_MANAGED_PRODUCER_VERSIONS
            )
            if envelope.producer_versions != expected_versions:
                raise PermissionError(
                    "Pending retired Evidence producer versions differ from managed contract"
                )
            if reader is None:
                raise PermissionError(
                    "Pending retired Evidence needs its bounded original custody reader"
                )
            expected = (
                _hr_original(envelope, old, connect, reader)
                if source in {"ashby", "hibob"}
                else _grafana_original(envelope, old, reader)
                if source == "grafana"
                else _figma_original(envelope, old, connect, reader)
            )
            if delivery.message not in expected:
                raise PermissionError(
                    "Retired Evidence full normalized wire differs from original custody"
                )
        descriptor = SourceDescriptor(
            tenant_id=asserted.tenant_id,
            source_instance_id=asserted.source_instance_id,
            source_type=source,
            descriptor_version=1,
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
            semantic_role="retired native Evidence validation",
            authority_notes="disconnected exact review",
            freshness_notes="no current source authorization",
        )
        if source in {"ashby", "hibob"}:
            adapted = adapt_bounded_source_snapshot_v1(
                envelope, authority=trusted_hr(old), active_descriptor=descriptor
            )
        elif source == "grafana":
            adapted = adapt_grafana_snapshot_v1(
                envelope, authority=trusted_grafana_authority_v1(old), active_descriptor=descriptor
            )
        else:
            adapted = adapt_bounded_source_snapshot_v1(
                envelope,
                authority=trusted_figma_authority_v1(
                    old,
                    accepted_file_keys=(
                        envelope.root.payload.primary_object_claim.reference_value,
                    ),
                ),
                active_descriptor=descriptor,
            )
        if isinstance(adapted, RejectedNormalizedEnvelopeV1):
            raise PermissionError("Retired Evidence fails its original typed source contract")
        # No authoritative condition may change during replay before the shared journal commits.
        fresh = store.load(
            connector_installation_id=configuration.connector_installation_id,
            installation_generation=latest,
        )
        if (
            fresh is None
            or fresh.snapshot != successor_snapshot
            or store.latest_generation(
                connector_installation_id=configuration.connector_installation_id,
                minimum_generation=configuration.installation_generation,
            )
            != latest
        ):
            raise PermissionError("Native successor changed during retired Evidence validation")
        return True

    return retire


def build_retired_figma_control_callback(
    configuration: Any,
    *,
    tenant_id: str,
    connect: ConnectionFactory,
    authority_connect: ConnectionFactory,
    reader: RawObjectReader | None,
    cluster_id: str,
) -> Callable[[bytes], bool]:
    if configuration.source_key != "figma":
        raise ValueError("Folder control retirement belongs only to Figma")
    store = PostgresSourceConnectionStoreV1(authority_connect, tenant_id=tenant_id)

    def retire(payload: bytes) -> bool:
        control = FigmaControlV1.model_validate_json(payload, strict=True)
        if control.kind != "project":
            return False
        with connect() as connection:
            rows = connection.execute(
                "SELECT installation_generation,command_payload,receipt_payload,command_digest,"
                "cursor_after "
                "FROM connector_runtime.raw_capture_attempts WHERE tenant_id=%s "
                "AND source_instance_id=%s "
                "AND connector_installation_id=%s AND capture_id=%s AND page_digest=%s "
                "AND resource_id=%s AND status='complete' AND cycle_complete LIMIT 2",
                (
                    tenant_id,
                    configuration.source_instance_id,
                    configuration.connector_installation_id,
                    control.capture_id,
                    control.raw_digest,
                    control.resource_id,
                ),
            ).fetchall()
        if len(rows) != 1:
            return False  # The ordinary source projector retains invalid/unknown control rejection.
        generation, command_payload, receipt_payload, command_digest, cursor_after = rows[0]
        if generation < configuration.installation_generation:
            raise PermissionError("Retired Figma control predates this configured source")
        context = _retirement_context(
            configuration,
            generation,
            tenant_id=tenant_id,
            authority_connect=authority_connect,
            store=store,
        )
        if context is None:
            return False
        old, latest, successor_snapshot = context
        if (
            control.authority_digest != authority_digest(old)
            or control.required_compartments != old.required_compartments
            or control.resource_id not in old.project_ids
        ):
            raise PermissionError("Retired Figma control differs from exact disconnected scope")
        digest = hashlib.sha256(payload).hexdigest()
        with connect() as connection:
            known = connection.execute(
                "SELECT 1 FROM ingestion.pipeline_delivery_receipts WHERE cluster_id=%s "
                "AND stream_name='fyralis.v1.control.figma' AND payload_digest=%s "
                "AND outcome='CONTROL_COMPLETE' UNION ALL "
                "SELECT 1 FROM connector_runtime.figma_folder_inventory_heads WHERE tenant_id=%s "
                "AND source_instance_id=%s AND connector_installation_id=%s "
                "AND installation_generation=%s AND control_digest=%s LIMIT 1",
                (
                    cluster_id,
                    digest,
                    tenant_id,
                    configuration.source_instance_id,
                    configuration.connector_installation_id,
                    generation,
                    digest,
                ),
            ).fetchone()
        if known is None:
            if reader is None:
                raise PermissionError("Pending retired Figma control needs original custody reader")
            command = RawCaptureCommandV3.model_validate_json(
                json.dumps(command_payload), strict=True
            )
            receipt = RawCustodyReceiptV3.model_validate_json(
                json.dumps(receipt_payload), strict=True
            )
            expected_command = RawCaptureCommandV3.model_validate(
                receipt.model_dump(mode="python", include=set(RawCaptureCommandV3.model_fields)),
                strict=True,
            )
            computed = hashlib.sha256(
                json.dumps(
                    command.model_dump(mode="json"),
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode()
            ).hexdigest()
            read = _read_context(cursor_after).read
            if (
                command != expected_command
                or computed != command_digest
                or receipt.tenant_id != tenant_id
                or receipt.source_instance_id != old.source_instance_id
                or receipt.connector_installation_id != old.connector_installation_id
                or receipt.installation_generation != generation
                or receipt.resource_kind != "figma_project"
                or read.kind != "project"
                or read.resource_id != control.resource_id
            ):
                raise PermissionError("Retired Figma control original capture metadata differs")
            raw = reader.read(receipt.object_receipt.object_key)
            if (
                len(raw) > old.max_response_bytes
                or len(raw) != receipt.object_receipt.content_length
                or hashlib.sha256(raw).hexdigest() != receipt.page_digest
            ):
                raise PermissionError("Retired Figma project original custody differs")
            expected = normalize_figma_page_v1(old, decode_page(old, read, raw), command).payload
            if payload != expected:
                raise PermissionError(
                    "Retired Figma project full control differs from original custody"
                )
        fresh = store.load(
            connector_installation_id=configuration.connector_installation_id,
            installation_generation=latest,
        )
        if (
            fresh is None
            or fresh.snapshot != successor_snapshot
            or store.latest_generation(
                connector_installation_id=configuration.connector_installation_id,
                minimum_generation=configuration.installation_generation,
            )
            != latest
        ):
            raise PermissionError("Native successor changed during retired control validation")
        return True

    return retire
