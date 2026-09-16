import hashlib
import json
import unicodedata
from collections.abc import Sequence
from datetime import UTC, datetime
from enum import Enum
from typing import Any

from fyralis.ingestion.types import NormalizedEnvelopeV1


def serialize_normalized_envelope_v1(envelope: NormalizedEnvelopeV1) -> bytes:
    """Return the deterministic UTF-8 JSON custody representation for a v1 envelope."""

    if type(envelope) is not NormalizedEnvelopeV1:
        raise TypeError("normalized wire serializer requires the exact NormalizedEnvelopeV1 type")
    dumped = envelope.model_dump(mode="python", warnings=False)
    validated = NormalizedEnvelopeV1.model_validate(dumped, strict=True)
    value = _canonical_value(validated.model_dump(mode="python"))
    return _encode_canonical_json(value)


def deserialize_normalized_envelope(payload: bytes) -> NormalizedEnvelopeV1:
    """Dispatch strict normalized-envelope bytes to the supported version model."""

    if not isinstance(payload, bytes):
        raise TypeError("normalized envelope payload must be bytes")
    try:
        decoded = payload.decode("utf-8")
        value = json.loads(
            decoded,
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=_reject_non_finite_number,
        )
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("invalid normalized envelope UTF-8 JSON") from error
    if not isinstance(value, dict):
        raise ValueError("normalized envelope must be a JSON object")
    version = value.get("schema_version")
    if type(version) is not int or version != 1:
        raise ValueError(f"unsupported normalized envelope schema_version: {version}")
    normalized_strings = _encode_canonical_json(_canonical_value(value))
    envelope = NormalizedEnvelopeV1.model_validate_json(normalized_strings, strict=True)
    canonical = serialize_normalized_envelope_v1(envelope)
    return NormalizedEnvelopeV1.model_validate_json(canonical, strict=True)


def normalized_wire_digest(payload: bytes) -> str:
    """Digest exact delivered wire bytes; this is not an Evidence or command digest."""

    if not isinstance(payload, bytes):
        raise TypeError("normalized wire digest input must be bytes")
    return hashlib.sha256(payload).hexdigest()


def _canonical_value(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.astimezone(UTC).isoformat(timespec="microseconds")
    if isinstance(value, Enum):
        return _canonical_value(value.value)
    if isinstance(value, str):
        return unicodedata.normalize("NFC", value)
    if value is None or isinstance(value, (bool, int)):
        return value
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise TypeError("canonical JSON object keys must be strings")
            normalized_key = unicodedata.normalize("NFC", key)
            if normalized_key in result:
                raise ValueError("canonical JSON object keys collide after NFC normalization")
            result[normalized_key] = _canonical_value(item)
        return result
    if isinstance(value, (set, frozenset)):
        canonical = [_canonical_value(item) for item in value]
        sort_keys = [_canonical_sort_key(item) for item in canonical]
        if len(sort_keys) != len(set(sort_keys)):
            raise ValueError("canonical set members collide after normalization")
        return sorted(canonical, key=_canonical_sort_key)
    if isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        return [_canonical_value(item) for item in value]
    raise TypeError(f"unsupported canonical JSON value: {type(value).__name__}")


def _canonical_sort_key(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def _encode_canonical_json(value: Any) -> bytes:
    return json.dumps(
        value,
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise ValueError(f"duplicate normalized envelope field: {key}")
        value[key] = item
    return value


def _reject_non_finite_number(value: str) -> None:
    raise ValueError(f"non-finite JSON number is forbidden: {value}")
