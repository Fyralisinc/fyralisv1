import hashlib
import json
from typing import Any

from fyralis.evidence.document_types import DocumentEntitlement, NormalizedDocumentRevision


def document_request_digest(revision: NormalizedDocumentRevision) -> str:
    return _digest(_canonical_revision(revision))


def document_manifest_digest(revision: NormalizedDocumentRevision) -> str:
    return _digest(
        {
            "document_key": revision.occurrence.document_key,
            "revision_key": revision.occurrence.revision_key,
            "sections": [
                {
                    "alignment": section.alignment.value,
                    "content_digest": section.content_digest,
                    "heading_path": list(section.heading_path),
                    "kind": section.section_kind.value,
                    "native_block_ids": list(section.native_block_ids),
                    "ordinal": section.ordinal,
                    "parent_section_key": section.parent_section_key,
                    "section_key": section.section_key,
                    "source_locator": section.source_locator,
                }
                for section in revision.sections
            ],
            "title": revision.occurrence.title,
        }
    )


def document_entitlement_digest(
    tenant_id: str,
    source_instance_id: str,
    document_key: str,
    entitlement: DocumentEntitlement,
    *,
    active: bool,
) -> str:
    return _digest(
        {
            "document_key": document_key,
            "entitlement": _canonical_entitlement(entitlement, active=active),
            "source_instance_id": source_instance_id,
            "tenant_id": tenant_id,
        }
    )


def document_entitlement_state_digest(
    entitlement: DocumentEntitlement,
    *,
    active: bool,
) -> str:
    state = _canonical_entitlement(entitlement, active=active)
    del state["observed_at"]
    return _digest(state)


def document_route_event_id(
    tenant_id: str,
    source_instance_id: str,
    document_key: str,
    revision_key: str,
    manifest_digest: str,
) -> str:
    return (
        "document_route_"
        + _digest(
            {
                "document_key": document_key,
                "manifest_digest": manifest_digest,
                "revision_key": revision_key,
                "source_instance_id": source_instance_id,
                "tenant_id": tenant_id,
            }
        )[:32]
    )


def _canonical_revision(revision: NormalizedDocumentRevision) -> dict[str, Any]:
    payload = revision.model_dump(mode="json")
    occurrence = payload["occurrence"]
    occurrence["attributes"] = sorted(occurrence["attributes"])
    occurrence["access"]["required_compartments"] = sorted(
        occurrence["access"]["required_compartments"]
    )
    occurrence["entitlement"]["allowed_principal_ids"] = sorted(
        occurrence["entitlement"]["allowed_principal_ids"]
    )
    occurrence["entitlement"]["allowed_group_ids"] = sorted(
        occurrence["entitlement"]["allowed_group_ids"]
    )
    for block in occurrence["blocks"]:
        block["attributes"] = sorted(block["attributes"])
    return payload


def _canonical_entitlement(
    entitlement: DocumentEntitlement,
    *,
    active: bool,
) -> dict[str, Any]:
    return {
        "active": active,
        "allowed_group_ids": sorted(entitlement.allowed_group_ids),
        "allowed_principal_ids": sorted(entitlement.allowed_principal_ids),
        "capability": entitlement.capability.value,
        "observed_at": entitlement.observed_at.isoformat(),
        "source_acl_version": entitlement.source_acl_version,
        "tenant_visible": entitlement.tenant_visible,
    }


def _digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
