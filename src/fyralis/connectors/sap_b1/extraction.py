"""Exact typed extraction bytes, distinct from historical OData wire pages."""

from __future__ import annotations

import base64
import hashlib
import json
from datetime import date, time
from decimal import Decimal, DecimalException
from typing import Any

from .alternate_types import (
    SapB1AlternateBoundsV1,
    SapB1AlternateConfig,
    sap_b1_alternate_authority_digest,
)
from .types import FINAL_CURSOR, SapB1Failure, SapB1PageV1, sap_b1_canonical_json

EXTRACTION_VERSION = "sap-b1-typed-extraction-v1"
FIELD_TYPES = {
    "ItemCode": "string",
    "ItemName": "nullable-string",
    "Valid": "enum:tYES,tNO",
    "UpdateDate": "nullable-date",
    "UpdateTime": "nullable-time",
    "AvgPrice": "nullable-decimal",
}
CURSOR_PREFIX = "sap-b1-key:v1:"


def _binding(config: SapB1AlternateConfig) -> dict[str, Any]:
    return {
        "schema_version": EXTRACTION_VERSION,
        "method": config.method,
        "authority_digest": sap_b1_alternate_authority_digest(config),
        "company_db": config.company_db,
        "resource": config.resource,
        "stable_extract_id": config.stable_extract_id,
        "cutoff_ref": config.cutoff_ref,
        "projection_version": config.projection_version,
        "reader_version": config.query_set_version
        if config.method == "database"
        else config.enumeration_version,
    }


def _pairs(values: list[tuple[str, object]]) -> dict[str, Any]:
    result = {}
    for key, value in values:
        if key in result:
            raise ValueError("duplicate field")
        result[key] = value
    return result


def _json(raw: bytes) -> object:
    def invalid(_: str) -> None:
        raise ValueError("nonfinite number")

    try:
        return json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_pairs,
            parse_float=Decimal,
            parse_int=Decimal,
            parse_constant=invalid,
        )
    except DecimalException:
        raise ValueError("invalid numeric token") from None


def _key(value: object) -> str:
    if (
        type(value) is not str
        or not 1 <= len(value) <= 256
        or any(ord(c) < 32 or ord(c) == 127 for c in value)
    ):
        raise ValueError("invalid native key")
    return value


def encode_key_cursor(config: SapB1AlternateConfig, key: str) -> str:
    value = {**_binding(config), "key": _key(key)}
    return CURSOR_PREFIX + base64.urlsafe_b64encode(sap_b1_canonical_json(value).encode()).decode()


def decode_key_cursor(config: SapB1AlternateConfig, cursor: str) -> str | None:
    """Empty starts the scan; terminal cursors cannot trigger another provider read."""
    if cursor == "":
        return None
    try:
        if type(cursor) is not str or len(cursor) > 4096 or not cursor.startswith(CURSOR_PREFIX):
            raise ValueError()
        raw = base64.b64decode(cursor[len(CURSOR_PREFIX) :], altchars=b"-_", validate=True)
        value = _json(raw)
        if type(value) is not dict or set(value) != set(_binding(config)) | {"key"}:
            raise ValueError()
        key = _key(value["key"])
        if value != {**_binding(config), "key": key} or encode_key_cursor(config, key) != cursor:
            raise ValueError()
        return key
    except (ValueError, TypeError, KeyError, UnicodeError, RecursionError):
        raise SapB1Failure("invalid_continuation") from None


def _record(value: object) -> dict[str, Any]:
    if type(value) is not dict or set(value) != set(FIELD_TYPES):
        raise ValueError("projection differs")
    _key(value["ItemCode"])
    name = value["ItemName"]
    if name is not None and (type(name) is not str or len(name) > 4096):
        raise ValueError("invalid item name")
    if value["Valid"] not in ("tYES", "tNO") or type(value["Valid"]) is not str:
        raise ValueError("invalid validity enum")
    for field, decoder in (("UpdateDate", date.fromisoformat), ("UpdateTime", time.fromisoformat)):
        item = value[field]
        if item is not None:
            if type(item) is not str or decoder(item).isoformat() != item:
                raise ValueError("invalid date/time")
            if field == "UpdateTime" and len(item) != 8:
                raise ValueError("time requires seconds without timezone")
    number = value["AvgPrice"]
    if number is not None and (
        type(number) is not Decimal
        or not number.is_finite()
        or len(number.as_tuple().digits) > 38
        or not isinstance(number.as_tuple().exponent, int)
        or abs(int(number.as_tuple().exponent)) > 38
    ):
        raise ValueError("invalid exact decimal")
    return value.copy()


def decode_projected_record_v1(content: str) -> dict[str, Any]:
    """Validate canonical Items V1 content with the same typed extraction schema."""
    try:
        if type(content) is not str:
            raise ValueError()
        raw = content.encode("utf-8")
        if not 1 <= len(raw) <= 65536:
            raise ValueError()
        record = _record(_json(raw))
        if sap_b1_canonical_json(record).encode() != raw:
            raise ValueError()
        return record
    except (ValueError, TypeError, KeyError, UnicodeError, RecursionError, DecimalException):
        raise SapB1Failure("invalid_extraction") from None


def encode_extraction(
    config: SapB1AlternateConfig,
    records: tuple[dict[str, Any], ...],
    cursor_before: str,
    cursor_after: str,
    cycle_complete: bool,
) -> SapB1PageV1:
    """Capture only the approved property projection, retaining every selected field."""
    try:
        if type(records) is not tuple or len(records) > config.bounds.max_records:
            raise ValueError("record count exceeds bound")
        if any(type(c) is not str or len(c) > 4096 for c in (cursor_before, cursor_after)):
            raise ValueError("cursor bound differs")
        # Encoding does not coerce driver floats, dates, keys or absent fields.
        checked = tuple(_record(record) for record in records)
        value = {
            **_binding(config),
            "field_types": FIELD_TYPES,
            "ordered_native_keys": [r["ItemCode"] for r in checked],
            "records": checked,
            "cursor_before": cursor_before,
            "cursor_after": cursor_after,
            "cycle_complete": cycle_complete,
        }
        raw = sap_b1_canonical_json(value).encode()
    except (ValueError, TypeError, KeyError, UnicodeError, RecursionError):
        raise SapB1Failure("invalid_extraction") from None
    return decode_extraction(config, raw)


def decode_extraction(
    config: SapB1AlternateConfig,
    raw: bytes,
    bounds: SapB1AlternateBoundsV1 | None = None,
    *,
    expected_cursor_before: str | None = None,
) -> SapB1PageV1:
    """Credential-free cold decoding; exact approved config is mandatory."""
    try:
        if bounds is not None and bounds != config.bounds:
            raise ValueError("bounds differ")
        if type(raw) is not bytes or not 1 <= len(raw) <= config.bounds.max_response_bytes:
            raise ValueError("page bytes exceed bound")
        value = _json(raw)
        fields = {
            "field_types",
            "ordered_native_keys",
            "records",
            "cursor_before",
            "cursor_after",
            "cycle_complete",
        }
        binding = _binding(config)
        if type(value) is not dict or set(value) != set(binding) | fields:
            raise ValueError("envelope fields differ")
        if any(value[k] != v for k, v in binding.items()) or value["field_types"] != FIELD_TYPES:
            raise ValueError("envelope binding differs")
        records = value["records"]
        if type(records) is not list or len(records) > config.bounds.max_records:
            raise ValueError("record count exceeds bound")
        records = tuple(_record(record) for record in records)
        keys = [record["ItemCode"] for record in records]
        if value["ordered_native_keys"] != keys or len(keys) != len(set(keys)):
            raise ValueError("native key sequence differs")
        if expected_cursor_before is not None and value["cursor_before"] != expected_cursor_before:
            raise ValueError("native cursor before differs")
        before = decode_key_cursor(config, value["cursor_before"])
        if before is not None and before in keys:
            raise ValueError("repeated cursor key")
        complete = value["cycle_complete"]
        after = value["cursor_after"]
        if type(complete) is not bool:
            raise ValueError("terminal flag type differs")
        if complete:
            if after != FINAL_CURSOR:
                raise ValueError("terminal cursor differs")
        elif not keys or after != encode_key_cursor(config, keys[-1]):
            raise ValueError("keyset cursor differs")
        # Only encoder's canonical bytes are this format; rejects corrupt/ambiguous encodings.
        if sap_b1_canonical_json(value).encode() != raw:
            raise ValueError("noncanonical extraction")
        return SapB1PageV1(
            raw_response=raw,
            raw_digest=hashlib.sha256(raw).hexdigest(),
            records=records,
            cursor_after=after,
            cycle_complete=complete,
        )
    except (ValueError, TypeError, KeyError, UnicodeError, RecursionError, SapB1Failure):
        raise SapB1Failure("invalid_extraction") from None
