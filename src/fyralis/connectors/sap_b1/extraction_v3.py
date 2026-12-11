"""Exact V3 native read results; historical V1/OData codecs remain independent."""

from __future__ import annotations

import base64
import hashlib
import json
from decimal import Decimal, DecimalException
from typing import Any, cast

from .extraction import _pairs
from .mapping_v3 import (
    manifest_sha256_v3,
    native_key_order_v3,
    native_key_values_v3,
    resource_manifest_v3,
    validate_native_record_v3,
    validate_native_records_v3,
)
from .real_types_v3 import (
    EXPANDED_CONFIG_ADAPTER,
    SapB1DatabaseConfigV3,
    SapB1DiApiConfigV3,
    SapB1ExpandedConfigV3,
    SapB1RealBoundsV3,
    sap_b1_expanded_authority_digest,
)
from .types import FINAL_CURSOR, SapB1Failure, SapB1PageV1, sap_b1_canonical_json

EXTRACTION_VERSION_V3 = "sap-b1-native-extraction-v3"
CURSOR_PREFIX_V3 = "sap-b1-key:v3:"


def _config(config: SapB1ExpandedConfigV3) -> SapB1ExpandedConfigV3:
    if type(config) not in (SapB1DatabaseConfigV3, SapB1DiApiConfigV3):
        raise ValueError()
    return EXPANDED_CONFIG_ADAPTER.validate_python(config.model_dump(mode="python"))


def _json(raw: bytes) -> Any:
    def invalid(_: str) -> None:
        raise ValueError()

    try:
        return json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_pairs,
            parse_int=int,
            parse_float=Decimal,
            parse_constant=invalid,
        )
    except DecimalException:
        raise ValueError("invalid numeric token") from None


def _scope(config: SapB1ExpandedConfigV3) -> dict[str, Any]:
    return {
        "method": config.method,
        "authority_digest": sap_b1_expanded_authority_digest(config),
        "resource": config.resource,
        "manifest_sha256": manifest_sha256_v3(),
    }


def _binding(config: SapB1ExpandedConfigV3) -> dict[str, Any]:
    return {
        **_scope(config),
        "schema_version": EXTRACTION_VERSION_V3,
        "company_db": config.company_db,
        "profile_version": config.profile_version,
        "projection_version": config.projection_version,
        "udf_policy": config.udf_policy,
        "stable_extract_id": config.stable_extract_id,
        "cutoff_ref": config.cutoff_ref,
        "reader_version": config.query_set_version
        if isinstance(config, SapB1DatabaseConfigV3)
        else config.enumeration_version,
    }


def _field_tags(resource: str) -> dict[str, Any]:
    spec = resource_manifest_v3(resource)
    return {"key": spec["key"], "fields": spec["fields"], "children": spec["children"]}


def _wire_record(resource: str, value: object) -> dict[str, Any]:
    """Only declared decimal fields may recover an exact integer JSON number token."""
    spec = resource_manifest_v3(resource)
    if type(value) is not dict:
        raise ValueError()
    result = value.copy()

    def decimals(fields: list[dict[str, Any]], record: dict[str, Any]) -> dict[str, Any]:
        checked = record.copy()
        for field in fields:
            item = checked.get(field["name"])
            if field["kind"] == "decimal" and type(item) is int:
                checked[field["name"]] = Decimal(item)
        return checked

    result = decimals(spec["fields"], result)
    for child in spec["children"]:
        lines = result.get(child["property"])
        if type(lines) is list:
            result[child["property"]] = [
                decimals(child["fields"], line) if type(line) is dict else line for line in lines
            ]
    return validate_native_record_v3(resource, result)


def decode_projected_record_v3(resource: str, content: str) -> dict[str, Any]:
    try:
        if type(content) is not str:
            raise ValueError()
        raw = content.encode()
        if not 1 <= len(raw) <= 1048576:
            raise ValueError()
        record = _wire_record(resource, _json(raw))
        if sap_b1_canonical_json(record).encode() != raw:
            raise ValueError()
        return record
    except (
        ValueError,
        TypeError,
        KeyError,
        UnicodeError,
        RecursionError,
        DecimalException,
        SapB1Failure,
    ):
        raise SapB1Failure("invalid_extraction") from None


def native_key_order_for_config_v3(
    config: SapB1ExpandedConfigV3, key: str | int | tuple[str | int, ...]
) -> tuple[bytes | int, ...]:
    config = _config(config)
    engine = (
        config.engine
        if isinstance(config, SapB1DatabaseConfigV3)
        else {
            "dst_MSSQL2019": "sqlserver",
            "dst_HANADB": "hana",
        }[config.server.db_server_type]
    )
    return native_key_order_v3(config.resource, engine, key)


def encode_native_cursor_v3(
    config: SapB1ExpandedConfigV3, key: str | int | tuple[str | int, ...]
) -> str:
    try:
        config = _config(config)
        native_key_order_for_config_v3(config, key)
        value = {**_scope(config), "schema_version": "sap-b1-native-key-v3", "key": key}
        return (
            CURSOR_PREFIX_V3
            + base64.urlsafe_b64encode(sap_b1_canonical_json(value).encode()).decode()
        )
    except (ValueError, TypeError, KeyError, UnicodeError, SapB1Failure):
        raise SapB1Failure("invalid_continuation") from None


def decode_native_cursor_v3(
    config: SapB1ExpandedConfigV3, cursor: str
) -> str | int | tuple[str | int, ...] | None:
    try:
        config = _config(config)
        if type(cursor) is not str:
            raise ValueError()
        if cursor == "":
            return None
        if len(cursor) > 4096 or not cursor.startswith(CURSOR_PREFIX_V3):
            raise ValueError()
        value = _json(
            base64.b64decode(cursor[len(CURSOR_PREFIX_V3) :], altchars=b"-_", validate=True)
        )
        if type(value) is not dict or set(value) != set(_scope(config)) | {"schema_version", "key"}:
            raise ValueError()
        key = value["key"]
        if type(key) is list:
            key = tuple(key)
        if type(key) not in (str, int, tuple) or encode_native_cursor_v3(config, key) != cursor:
            raise ValueError()
        return cast(str | int, key)
    except (ValueError, TypeError, KeyError, UnicodeError, RecursionError, SapB1Failure):
        raise SapB1Failure("invalid_continuation") from None


def encode_native_extraction_v3(
    config: SapB1ExpandedConfigV3,
    records: tuple[dict[str, Any], ...],
    cursor_before: str,
    cursor_after: str,
    cycle_complete: bool,
) -> SapB1PageV1:
    try:
        config = _config(config)
        records = validate_native_records_v3(config.resource, records)
        value = {
            **_binding(config),
            "native_field_tags": _field_tags(config.resource),
            "records": records,
            "ordered_native_keys": [native_key_values_v3(config.resource, r) for r in records],
            "cursor_before": cursor_before,
            "cursor_after": cursor_after,
            "cycle_complete": cycle_complete,
        }
        raw = sap_b1_canonical_json(value).encode()
    except (ValueError, TypeError, KeyError, UnicodeError, RecursionError, SapB1Failure):
        raise SapB1Failure("invalid_extraction") from None
    return decode_native_extraction_v3(config, raw, expected_cursor_before=cursor_before)


def decode_native_extraction_v3(
    config: SapB1ExpandedConfigV3,
    raw: bytes,
    bounds: SapB1RealBoundsV3 | None = None,
    *,
    expected_cursor_before: str | None = None,
) -> SapB1PageV1:
    try:
        config = _config(config)
        if bounds is not None and bounds != config.bounds:
            raise ValueError()
        if type(raw) is not bytes or not 1 <= len(raw) <= config.bounds.max_response_bytes:
            raise ValueError()
        value = _json(raw)
        binding = _binding(config)
        fields = {
            "native_field_tags",
            "records",
            "ordered_native_keys",
            "cursor_before",
            "cursor_after",
            "cycle_complete",
        }
        if type(value) is not dict or set(value) != set(binding) | fields:
            raise ValueError()
        if any(value[k] != v for k, v in binding.items()) or sap_b1_canonical_json(
            value["native_field_tags"]
        ) != sap_b1_canonical_json(_field_tags(config.resource)):
            raise ValueError()
        if type(value["records"]) is not list:
            raise ValueError()
        records = validate_native_records_v3(
            config.resource, tuple(_wire_record(config.resource, r) for r in value["records"])
        )
        keys = [native_key_values_v3(config.resource, r) for r in records]
        incoming = value["ordered_native_keys"]
        if (
            type(incoming) is not list
            or len(incoming) != len(keys)
            or sap_b1_canonical_json(incoming) != sap_b1_canonical_json(keys)
        ):
            raise ValueError()
        before, after = value["cursor_before"], value["cursor_after"]
        if any(type(c) is not str or len(c) > 4096 for c in (before, after)):
            raise ValueError()
        if expected_cursor_before is not None and before != expected_cursor_before:
            raise ValueError()
        previous_key = decode_native_cursor_v3(config, before)
        previous = (
            None if previous_key is None else native_key_order_for_config_v3(config, previous_key)
        )
        for key in keys:
            order = native_key_order_for_config_v3(config, key)
            if previous is not None and order <= previous:
                raise ValueError()
            previous = order
        complete = value["cycle_complete"]
        if type(complete) is not bool:
            raise ValueError()
        if (complete and after != FINAL_CURSOR) or (
            not complete
            and (
                len(keys) != config.bounds.max_records
                or after != encode_native_cursor_v3(config, keys[-1])
            )
        ):
            raise ValueError()
        # Validate canonical typed values after schema-guided decimal number recovery.
        value["records"] = records
        if sap_b1_canonical_json(value).encode() != raw:
            raise ValueError()
        return SapB1PageV1(raw, hashlib.sha256(raw).hexdigest(), records, after, complete)
    except (
        ValueError,
        TypeError,
        KeyError,
        UnicodeError,
        RecursionError,
        DecimalException,
        SapB1Failure,
    ):
        raise SapB1Failure("invalid_extraction") from None
