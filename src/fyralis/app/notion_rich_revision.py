"""Verify observed property snapshots; retain the existing sole document writer."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any

from psycopg.rows import dict_row

from fyralis.app.notion_installation_authority import (
    ConnectionFactory,
    PostgresNotionInstallationAuthorityStore,
    notion_authority_digest_v1,
)
from fyralis.app.notion_single_operator_authorization import (
    PostgresNotionSingleOperatorAuthorizationStore,
)
from fyralis.app.notion_visibility_observation import load_notion_delivery_custody_v1
from fyralis.connectors import (
    AcquisitionInstallationV1,
    RawCaptureMessageV3,
    RawCustodyReceiptV3,
    RawDeliveryV1,
    deserialize_raw_capture_message,
    raw_broker_message_bytes_v3,
)
from fyralis.connectors.notion.inventory import NotionCaptureWindowChanged
from fyralis.connectors.notion.managed_documents import (
    ManagedNotionDocumentAdaptationV2,
    ManagedNotionDocumentAdaptationV3,
)
from fyralis.connectors.notion.managed_types import ManagedNotionAuthorityV2
from fyralis.connectors.notion_documents import (
    _NOTION_DOCUMENT_POLICY_V1,
    _microseconds,
    normalize_notion_document_v1,
)
from fyralis.evidence import DocumentOccurrence
from fyralis.evidence.errors import DocumentRevisionConflict
from fyralis.ingestion import AuthorityAssertionV1

_PREFIX = "notion_rich_"


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _section_signature(sections: list[dict[str, Any]]) -> str:
    return _digest(
        [
            {
                key: section[key]
                for key in (
                    "content",
                    "heading_path",
                    "section_kind",
                    "native_block_ids",
                    "source_locator",
                )
            }
            for section in sections
        ]
    )


def _sections(occurrence: DocumentOccurrence) -> list[dict[str, Any]]:
    return [
        section.model_dump(mode="json")
        for section in normalize_notion_document_v1(occurrence).sections
    ]


class PostgresNotionRichRevisionResolverV1:
    """Reads only the exact selected current canonical document under fresh native authority."""

    def __init__(self, connect: ConnectionFactory):
        self._connect = connect
        self._authority = PostgresNotionInstallationAuthorityStore(connect)
        self._policy = PostgresNotionSingleOperatorAuthorizationStore(connect)

    def resolve(
        self,
        value: ManagedNotionDocumentAdaptationV2,
        *,
        installation: AcquisitionInstallationV1,
        authority: ManagedNotionAuthorityV2,
        closing_receipt: RawCustodyReceiptV3,
    ) -> ManagedNotionDocumentAdaptationV3:
        occurrence = value.occurrence
        row_id = value.primary_object_claim.reference_value
        assertion = AuthorityAssertionV1(
            tenant_id=installation.tenant_id,
            source_instance_id=installation.source_instance_id,
            connector_installation_id=installation.connector_installation_id,
            installation_generation=installation.installation_generation,
            source_type="notion",
        )

        def current() -> None:
            if (
                self._authority.load(assertion) != authority
                or notion_authority_digest_v1(authority) != installation.authority_digest
            ):
                raise PermissionError("Notion rich revision authority is not current")
            principal, grant = self._policy.load_data_source(authority, value.data_source_id)
            if (
                str(principal.principal_id) != "notion-ingestion"
                or grant.source_acl_version != occurrence.entitlement.source_acl_version
            ):
                raise PermissionError("Notion rich revision requires its exact service policy")
            selected = next(
                item
                for item in authority.selected_data_sources
                if item.data_source_id == value.data_source_id
            )
            if (
                occurrence.access != selected.access
                or occurrence.tenant_id != installation.tenant_id
                or occurrence.source_instance_id != installation.source_instance_id
            ):
                raise PermissionError("Notion rich document differs from its selected source")

        current()
        if (
            closing_receipt.resource_id
            != f"data_source/{value.data_source_id}/page/{row_id}/metadata"
        ):
            raise ValueError("Notion rich observation is not its exact row closing receipt")
        wire = raw_broker_message_bytes_v3(closing_receipt)
        delivery = RawDeliveryV1(
            stream_name=closing_receipt.stream_name,
            partition=closing_receipt.broker_receipt.partition,
            offset=closing_receipt.broker_receipt.offset,
            message=wire,
        )
        message = deserialize_raw_capture_message(wire)
        if not isinstance(message, RawCaptureMessageV3):
            raise ValueError("Notion rich observation requires V3 custody")
        custody = load_notion_delivery_custody_v1(
            self._connect, delivery, message, require_complete=True
        )
        if custody.receipt != closing_receipt or any(
            getattr(closing_receipt, key) != getattr(installation, key)
            for key in (
                "tenant_id",
                "source_instance_id",
                "connector_installation_id",
                "installation_generation",
            )
        ):
            raise ValueError("Notion rich observation differs from durable current custody")
        property_id = f"notion-properties:{row_id}"
        properties_block = next(
            block for block in occurrence.blocks if block.native_block_id == property_id
        )
        properties = json.loads(properties_block.text)
        observed = {
            name: raw
            for name, raw in properties.items()
            if raw["type"] in {"formula", "rollup", "files"}
        }
        ordinary = {name: raw for name, raw in properties.items() if name not in observed}
        base_blocks = tuple(
            block.model_copy(
                update={
                    "text": json.dumps(
                        ordinary, ensure_ascii=False, sort_keys=True, separators=(",", ":")
                    )
                }
            )
            if block.native_block_id == property_id
            else block
            for block in occurrence.blocks
        )
        base = occurrence.model_copy(update={"blocks": base_blocks})
        base_digest = _digest(
            {
                "blocks": [block.model_dump(mode="json") for block in base_blocks],
                "data_source_id": value.data_source_id,
                "revision_key": occurrence.revision_key,
                "row_page_id": row_id,
            }
        )
        observed_digest = _digest(observed)
        sections = _sections(occurrence)
        body_signature = _section_signature(
            [section for section in sections if property_id not in section["native_block_ids"]]
        )
        property_signature = _section_signature(
            [section for section in sections if property_id in section["native_block_ids"]]
        )
        metadata = {
            "title": occurrence.title,
            "source_locator": occurrence.source_locator,
            "mime_type": occurrence.mime_type,
            "source_created_at": occurrence.source_created_at,
            "source_updated_at": occurrence.source_updated_at,
            "author_locator": occurrence.author_locator,
        }
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                "SELECT revision.*, entitlement.last_observed_at FROM evidence.document_heads "
                "head JOIN evidence.document_revisions revision ON "
                "revision.tenant_id=head.tenant_id AND "
                "revision.source_instance_id=head.source_instance_id AND "
                "revision.document_key=head.document_key AND "
                "revision.revision_key=head.current_revision_key LEFT JOIN "
                "evidence.document_entitlement_heads entitlement ON "
                "entitlement.tenant_id=head.tenant_id AND "
                "entitlement.source_instance_id=head.source_instance_id AND "
                "entitlement.document_key=head.document_key WHERE head.tenant_id=%s AND "
                "head.source_instance_id=%s AND head.document_key=%s",
                (occurrence.tenant_id, occurrence.source_instance_id, occurrence.document_key),
            )
            stored = cursor.fetchone()
            attrs: dict[str, str] = {}
            old_sections: list[dict[str, Any]] = []
            if stored is not None:
                cursor.execute(
                    "SELECT attribute_key, attribute_value "
                    "FROM evidence.document_revision_attributes "
                    "WHERE tenant_id=%s AND source_instance_id=%s AND document_key=%s AND "
                    "revision_key=%s",
                    (
                        occurrence.tenant_id,
                        occurrence.source_instance_id,
                        occurrence.document_key,
                        stored["revision_key"],
                    ),
                )
                attrs = {row["attribute_key"]: row["attribute_value"] for row in cursor.fetchall()}
                if stored["section_count"] > _NOTION_DOCUMENT_POLICY_V1.max_sections:
                    raise ValueError("Notion canonical section count exceeds its native bound")
                cursor.execute(
                    "SELECT section.heading_path, section.section_kind, section.native_block_ids, "
                    "section.source_locator, section.content_digest, item.content FROM "
                    "evidence.document_revision_sections section JOIN evidence.items item ON "
                    "item.tenant_id=section.tenant_id "
                    "AND item.evidence_id=section.evidence_id WHERE "
                    "section.tenant_id=%s AND section.source_instance_id=%s AND "
                    "section.document_key=%s AND section.revision_key=%s ORDER BY section.ordinal "
                    "LIMIT %s",
                    (
                        occurrence.tenant_id,
                        occurrence.source_instance_id,
                        occurrence.document_key,
                        stored["revision_key"],
                        stored["section_count"] + 1,
                    ),
                )
                old_sections = list(cursor.fetchall())
                if len(old_sections) != stored["section_count"] or any(
                    _digest(section["content"]) != section["content_digest"]
                    for section in old_sections
                ):
                    raise ValueError("Notion canonical body failed integrity verification")
        current()
        if not observed and (
            stored is None or attrs.get("notion_rich_contract") != "observed-rich-properties-v3"
        ):
            raise ValueError(
                "Notion rich revision requires observed properties or its existing versioned head"
            )
        reuse = False
        if stored is not None:
            last_observed = stored["last_observed_at"]
            if attrs.get("notion_rich_observed_at"):
                last_observed = max(
                    last_observed, datetime.fromisoformat(attrs["notion_rich_observed_at"])
                )
            if (
                closing_receipt.captured_at < last_observed
                or occurrence.source_updated_at < stored["source_updated_at"]
            ):
                raise NotionCaptureWindowChanged(
                    "Notion rich observation is older than the current document"
                )
            if occurrence.source_updated_at == stored["source_updated_at"]:
                if attrs.get("notion_rich_contract") == "observed-rich-properties-v3":
                    stored_body = _section_signature(
                        [
                            section
                            for section in old_sections
                            if property_id not in section["native_block_ids"]
                        ]
                    )
                    stored_properties = _section_signature(
                        [
                            section
                            for section in old_sections
                            if property_id in section["native_block_ids"]
                        ]
                    )
                    base_matches = (
                        attrs.get("notion_rich_base_digest") == base_digest
                        and attrs.get("notion_rich_ordinary_digest") == _digest(ordinary)
                        and stored_body == body_signature
                        and attrs.get("notion_rich_property_body_digest") == stored_properties
                    )
                    reuse = (
                        attrs.get("notion_rich_observed_digest") == observed_digest and base_matches
                    )
                else:
                    base_matches = stored[
                        "raw_content_digest"
                    ] == base_digest and _section_signature(old_sections) == _section_signature(
                        _sections(base)
                    )
                if not base_matches or any(
                    stored[key] != expected for key, expected in metadata.items()
                ):
                    raise DocumentRevisionConflict(
                        "Notion rich snapshot changed immutable nonobserved content"
                    )
            if closing_receipt.captured_at == last_observed and not reuse:
                raise ValueError("Notion rich truth conflicts at the same observation time")
        if reuse:
            assert stored is not None
            key, order, predecessor = (
                stored["revision_key"],
                stored["revision_order"],
                stored["predecessor_revision_key"],
            )
            rich_attrs = {name: val for name, val in attrs.items() if name.startswith(_PREFIX)}
            capture_id = rich_attrs["notion_rich_capture_id"]
        else:
            key = "notion-rich-v3:" + _digest(
                [occurrence.revision_key, observed_digest, closing_receipt.capture_id]
            )
            order = _microseconds(closing_receipt.captured_at)
            predecessor = None if stored is None else stored["revision_key"]
            capture_id = closing_receipt.capture_id
            rich_attrs = {
                "notion_rich_contract": "observed-rich-properties-v3",
                "notion_rich_provider_revision": occurrence.revision_key,
                "notion_rich_observed_digest": observed_digest,
                "notion_rich_base_digest": base_digest,
                "notion_rich_ordinary_digest": _digest(ordinary),
                "notion_rich_property_body_digest": property_signature,
                "notion_rich_capture_id": capture_id,
                "notion_rich_observed_at": closing_receipt.captured_at.isoformat(),
            }
        adapted = occurrence.model_copy(
            update={
                "revision_key": key,
                "revision_order": order,
                "predecessor_revision_key": predecessor,
                "attributes": tuple(
                    sorted(
                        (
                            *(
                                (name, val)
                                for name, val in occurrence.attributes
                                if not name.startswith(_PREFIX)
                            ),
                            *rich_attrs.items(),
                        )
                    )
                ),
            }
        )
        return ManagedNotionDocumentAdaptationV3(
            data_source_id=value.data_source_id,
            occurrence=adapted,
            primary_object_claim=value.primary_object_claim,
            capture_inventory_digest=value.capture_inventory_digest,
            data_source_inventory_digest=value.data_source_inventory_digest,
            property_inventory_digest=value.property_inventory_digest,
            attachment_inventory_digest=value.attachment_inventory_digest,
            provider_revision_key=occurrence.revision_key,
            observed_values_digest=observed_digest,
            base_content_digest=base_digest,
            closing_capture_id=capture_id,
            observed_at=datetime.fromisoformat(rich_attrs["notion_rich_observed_at"]),
        )
