import hashlib
import json
import unicodedata
from typing import Any

from pydantic import BaseModel


def normalize_alias(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def object_command_digest(request: BaseModel) -> str:
    payload = request.model_dump(mode="json")
    return _digest(payload)


def object_id_for(tenant_id: str, command_id: str) -> str:
    return f"obj_{_digest({'tenant': tenant_id, 'command': command_id})[:32]}"


def alias_id_for(tenant_id: str, object_id: str, normalized_alias: str) -> str:
    value = {"tenant": tenant_id, "object": object_id, "alias": normalized_alias}
    return f"alias_{_digest(value)[:32]}"


def source_reference_id_for(
    tenant_id: str, source_instance_id: str, namespace: str, value: str
) -> str:
    identity = {
        "tenant": tenant_id,
        "source": source_instance_id,
        "namespace": namespace,
        "value": value,
    }
    return f"oref_{_digest(identity)[:32]}"


def source_reference_assignment_id_for(
    tenant_id: str,
    source_instance_id: str,
    namespace: str,
    value: str,
    object_id: str,
    command_id: str,
) -> str:
    identity = {
        "tenant": tenant_id,
        "source": source_instance_id,
        "namespace": namespace,
        "value": value,
        "object": object_id,
        "command": command_id,
    }
    return f"oref_{_digest(identity)[:32]}"


def alias_decision_id_for(tenant_id: str, command_id: str) -> str:
    return f"oad_{_digest({'tenant': tenant_id, 'command': command_id})[:32]}"


def canonical_name_decision_id_for(tenant_id: str, command_id: str) -> str:
    return f"ocn_{_digest({'tenant': tenant_id, 'command': command_id})[:32]}"


def binding_id_for(tenant_id: str, command_id: str) -> str:
    return f"bind_{_digest({'tenant': tenant_id, 'command': command_id})[:32]}"


def merge_id_for(tenant_id: str, command_id: str) -> str:
    return f"merge_{_digest({'tenant': tenant_id, 'command': command_id})[:32]}"


def object_event_id(tenant_id: str, command_id: str, event_kind: str) -> str:
    value = {"tenant": tenant_id, "command": command_id, "event_kind": event_kind}
    return f"oevent_{_digest(value)[:32]}"


def _digest(value: Any) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()
