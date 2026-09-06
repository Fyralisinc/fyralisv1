import hashlib
import json
import unicodedata
from datetime import UTC, datetime
from typing import Any

from fyralis.evidence.types import EvidenceCandidate, SourceDescriptor


def stable_payload_digest(candidate: EvidenceCandidate) -> str:
    """Digest all source-stable immutable fields; exclude delivery/recording metadata."""

    return hashlib.sha256(canonical_evidence_candidate_bytes(candidate)).hexdigest()


def canonical_evidence_candidate_bytes(candidate: EvidenceCandidate) -> bytes:
    """Expose the existing stable EvidenceCandidate digest preimage unchanged."""

    payload = {
        "access": {
            "required_compartments": sorted(candidate.access.required_compartments),
            "tenant_id": str(candidate.access.tenant_id),
        },
        "attributes": sorted(
            ((_text(key), _text(value)) for key, value in candidate.attributes),
            key=lambda item: item[0],
        ),
        "author_locator": _optional_text(candidate.author_locator),
        "content": _text(candidate.content),
        "kind": candidate.kind.value,
        "predecessor_revision_key": _optional_text(candidate.predecessor_revision_key),
        "revision_key": _text(candidate.revision_key),
        "revision_order": candidate.revision_order,
        "source_created_at": _datetime(candidate.source_created_at),
        "source_instance_id": str(candidate.source_instance_id),
        "source_item_key": _text(candidate.source_item_key),
        "source_locator": _text(candidate.source_locator),
        "source_updated_at": _datetime(candidate.source_updated_at),
        "tenant_id": str(candidate.tenant_id),
    }
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def source_descriptor_digest(descriptor: SourceDescriptor) -> str:
    return _digest(descriptor.model_dump(mode="json"))


def evidence_id_for(candidate: EvidenceCandidate) -> str:
    identity = {
        "revision_key": _text(candidate.revision_key),
        "source_instance_id": str(candidate.source_instance_id),
        "source_item_key": _text(candidate.source_item_key),
        "tenant_id": str(candidate.tenant_id),
    }
    return f"ev_{_digest(identity)[:32]}"


def route_event_id(tenant_id: str, evidence_id: str, route: str) -> str:
    return f"route_{_digest({'tenant': tenant_id, 'evidence': evidence_id, 'route': route})[:32]}"


def _digest(value: Any) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def _text(value: str) -> str:
    return unicodedata.normalize("NFC", value)


def _optional_text(value: str | None) -> str | None:
    return None if value is None else _text(value)


def _datetime(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.astimezone(UTC).isoformat(timespec="microseconds")
