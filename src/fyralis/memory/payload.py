import hashlib
import json
import unicodedata
from typing import Any

from fyralis.memory.edits import MemoryEdit, MemoryEditBatch
from fyralis.memory.types import MemoryRunContext


def normalize_meaning(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def memory_request_digest(batch: MemoryEditBatch, context: MemoryRunContext) -> str:
    value = {
        "batch_digest": batch.digest(),
        "expected_current_binding_ids": sorted(context.expected_current_binding_ids),
        "expected_object_registry_version": context.expected_object_registry_version,
        "principal": context.principal.model_dump(mode="json"),
        "semantic_run_id": str(context.semantic_run_id),
        "tenant_id": str(context.tenant_id),
    }
    return _digest(value)


def proposition_id_for(tenant_id: str, semantic_run_id: str, edit: MemoryEdit) -> str:
    value = {
        "edit": canonical_edit_value(edit),
        "run": semantic_run_id,
        "tenant": tenant_id,
    }
    return f"prop_{_digest(value)[:32]}"


def memory_commit_id(tenant_id: str, semantic_run_id: str) -> str:
    return f"mcommit_{_digest({'tenant': tenant_id, 'run': semantic_run_id})[:32]}"


def memory_event_id(tenant_id: str, commit_id: str) -> str:
    return f"mevent_{_digest({'tenant': tenant_id, 'commit': commit_id})[:32]}"


def exact_semantic_key(tenant_id: str, meaning: str, object_ids: tuple[str, ...]) -> str:
    value = {
        "tenant": tenant_id,
        "meaning": normalize_meaning(meaning),
        "objects": sorted(object_ids),
    }
    return _digest(value)


def canonical_edit_value(edit: MemoryEdit) -> dict[str, object]:
    value = edit.model_dump(mode="json")
    for field in (
        "object_ids",
        "basis_evidence_ids",
        "corroborating_evidence_ids",
        "reason_evidence_ids",
    ):
        if field in value:
            raw = value[field]
            if not isinstance(raw, list):
                raise TypeError(f"{field} must serialize as a list")
            value[field] = sorted(raw)
    return value


def _digest(value: Any) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()
