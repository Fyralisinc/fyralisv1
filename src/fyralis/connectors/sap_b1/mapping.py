"""Closed V2 native projections; no source access, custody or approval authority.

Historical Service Layer records are never rewritten here. Their explicit semantic
projection is only a comparison oracle. SDK CAST/CASE behavior still needs actual
SDK qualification; the manifest and fake automation tests cannot establish it.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from datetime import date
from decimal import Decimal, DecimalException
from pathlib import Path
from typing import Any

from .types import SapB1Failure

_MANIFEST_BYTES = Path(__file__).with_name("real_schema_v2.json").read_bytes()
_MANIFEST = json.loads(_MANIFEST_BYTES)
_RESOURCES = _MANIFEST["resources"]


def manifest_bytes_v2() -> bytes:
    """The exact package bytes also embedded in the managed helper."""
    return _MANIFEST_BYTES


def manifest_sha256_v2() -> str:
    return hashlib.sha256(_MANIFEST_BYTES).hexdigest()


def resource_manifest_v2(resource: str) -> dict[str, Any]:
    if type(resource) is not str or resource not in _RESOURCES:
        raise SapB1Failure("invalid_real_resource")
    return copy.deepcopy(_RESOURCES[resource])


def _string(value: object, maximum: int, *, key: bool = False) -> None:
    if type(value) is not str:
        raise ValueError()
    units = len(value.encode("utf-16-le")) // 2
    if units > maximum or "\x00" in value or (key and not units):
        raise ValueError()
    if key and any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError()


def _scalar(field: dict[str, Any], value: Any, *, key: bool = False) -> None:
    if value is None:
        if not field["nullable"]:
            raise ValueError()
        return
    kind = field["kind"]
    if kind == "string":
        _string(value, field["length"], key=key)
    elif kind == "enum":
        if type(value) is not str or value not in field["values"]:
            raise ValueError()
    elif kind == "integer":
        if type(value) is not int or not field["minimum"] <= value <= field["maximum"]:
            raise ValueError()
    elif kind == "date":
        if type(value) is not str or date.fromisoformat(value).isoformat() != value:
            raise ValueError()
    elif kind == "decimal":
        if type(value) is not Decimal or not value.is_finite():
            raise ValueError()
        parts = value.as_tuple()
        exponent = parts.exponent
        if (
            type(exponent) is not int
            or exponent < -field["scale"]
            or exponent > field["precision"] - field["scale"]
            or len(parts.digits) + exponent > field["precision"] - field["scale"]
        ):
            raise ValueError()
    else:
        raise ValueError()


def _validate_fields(spec: dict[str, Any], record: object) -> dict[str, Any]:
    if type(record) is not dict or set(record) != {f["name"] for f in spec["fields"]}:
        raise ValueError()
    for field in spec["fields"]:
        _scalar(field, record[field["name"]], key=field["name"] in spec["key"])
    return record.copy()


def validate_native_record_v2(resource: str, record: object) -> dict[str, Any]:
    """Validate exactly the native projection, retaining explicit nulls and decimals."""
    spec = resource_manifest_v2(resource)
    try:
        if "child" not in spec:
            result = _validate_fields(spec, record)
        else:
            child = spec["child"]
            if type(record) is not dict or child["property"] not in record:
                raise ValueError()
            result = _validate_fields(
                spec, {k: v for k, v in record.items() if k != child["property"]}
            )
            lines = record[child["property"]]
            if type(lines) is not list or not 1 <= len(lines) <= 16:
                raise ValueError()
            checked = [_validate_fields(child, line) for line in lines]
            previous = -1
            for line in checked:
                if line["DocEntry"] != result["DocEntry"] or line["LineNum"] <= previous:
                    raise ValueError()
                previous = line["LineNum"]
            result[child["property"]] = checked
        return result
    except (ValueError, TypeError, KeyError, UnicodeError, DecimalException):
        raise SapB1Failure("invalid_real_projection") from None


def validate_native_records_v2(resource: str, records: object) -> tuple[dict[str, Any], ...]:
    """Page bounds and uniqueness; provider ordering uses the approved dialect separately."""
    spec = resource_manifest_v2(resource)
    if type(records) is not tuple or len(records) > 8:
        raise SapB1Failure("invalid_real_projection")
    checked = tuple(validate_native_record_v2(resource, record) for record in records)
    keys = [r[spec["key"][0]] for r in checked]
    if len(keys) != len(set(keys)) or sum(len(r.get("DocumentLines", [])) for r in checked) > 128:
        raise SapB1Failure("invalid_real_projection")
    return checked


def native_key_order_v2(resource: str, engine: str, key: object) -> bytes | int:
    spec = resource_manifest_v2(resource)
    try:
        if engine not in ("sqlserver", "hana"):
            raise ValueError()
        _scalar(spec["fields"][0], key, key=True)
        if isinstance(key, int):
            return key
        if not isinstance(key, str):
            raise ValueError()
        return key.encode({"sqlserver": "utf-16-le", "hana": "utf-16-be"}[engine])
    except (ValueError, TypeError, KeyError, AttributeError, UnicodeError):
        raise SapB1Failure("invalid_real_key") from None


def fixed_query_v2(
    resource: str,
    engine: str,
    schema: str,
    *,
    cursor: str | int | None = None,
    child_keys: tuple[int, ...] | None = None,
    sdk_text: bool = False,
) -> tuple[str, tuple[Any, ...]]:
    """Render only fixed templates. SDK cursors are binary hex or checked integers.

    This returns SQL for a trusted driver/automation owner; no query is accepted from
    configuration, helper IPC or a caller-supplied template.
    """
    spec = resource_manifest_v2(resource)
    try:
        if (
            type(engine) is not str
            or engine not in ("sqlserver", "hana")
            or type(schema) is not str
            or re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,127}", schema) is None
            or type(sdk_text) is not bool
        ):
            raise ValueError()
        queries = spec["queries"][engine]["sdk_text" if sdk_text else "database"]
        parameters: tuple[Any, ...] = ()
        substitutions: dict[str, str] = {"schema": schema}
        if child_keys is not None:
            if (
                "child" not in spec
                or cursor is not None
                or type(child_keys) is not tuple
                or not 1 <= len(child_keys) <= 8
                or any(type(k) is not int or not 0 <= k <= 2147483647 for k in child_keys)
                or len(set(child_keys)) != len(child_keys)
            ):
                raise ValueError()
            substitutions["keys"] = ", ".join(str(k) if sdk_text else "?" for k in child_keys)
            parameters = () if sdk_text else child_keys
            query = queries["children"]
        elif cursor is None:
            query = queries["header_first"]
        else:
            key = native_key_order_v2(resource, engine, cursor)
            if sdk_text:
                if isinstance(key, int):
                    value = str(key)
                else:
                    value = (
                        "0x" + key.hex()
                        if engine == "sqlserver"
                        else "HEXTOBIN('" + key.hex() + "')"
                    )
            else:
                value = "?"
                parameters = (key,)
            substitutions["cursor"] = value
            query = queries["header_after"]
        return query.format_map(substitutions), parameters
    except (ValueError, TypeError, KeyError):
        raise SapB1Failure("invalid_real_query") from None


def decode_sdk_text_row_v2(resource: str, row: object, *, child: bool = False) -> dict[str, Any]:
    """Read only text/null Variant pairs; never recover decimals from a Double."""
    spec = resource_manifest_v2(resource)
    try:
        if type(child) is not bool:
            raise ValueError()
        if child:
            spec = spec["child"]
        if type(row) is not tuple or len(row) != 2 * len(spec["fields"]):
            raise ValueError()
        result: dict[str, Any] = {}
        for index, field in enumerate(spec["fields"]):
            value, null = row[2 * index : 2 * index + 2]
            if type(null) is not str or null not in ("0", "1"):
                raise ValueError()
            if null == "1":
                if value is not None and (type(value) is not str or value != ""):
                    raise ValueError()
                value = None
            else:
                if type(value) is not str:
                    raise ValueError()
                if field["kind"] == "integer":
                    if re.fullmatch(r"(?:0|[1-9][0-9]{0,9})", value) is None:
                        raise ValueError()
                    value = int(value)
                elif field["kind"] == "decimal":
                    if re.fullmatch(r"-?(?:0|[1-9][0-9]{0,12})(?:\.[0-9]{1,6})?", value) is None:
                        raise ValueError()
                    value = Decimal(value)
            _scalar(field, value, key=field["name"] in spec["key"])
            result[field["name"]] = value
        return result
    except (ValueError, TypeError, KeyError, UnicodeError, DecimalException):
        raise SapB1Failure("invalid_real_text_row") from None


def assemble_native_documents_v2(
    resource: str, headers: object, children: object
) -> tuple[dict[str, Any], ...]:
    """Attach bounded independent child rows; no join row becomes a document."""
    spec = resource_manifest_v2(resource)
    try:
        if "child" not in spec or type(headers) is not tuple or not 1 <= len(headers) <= 8:
            raise ValueError()
        if type(children) is not tuple or len(children) > 128:
            raise ValueError()
        result = [_validate_fields(spec, header) for header in headers]
        by_key = {header["DocEntry"]: header for header in result}
        if len(by_key) != len(result):
            raise ValueError()
        for header in result:
            header["DocumentLines"] = []
        previous = (-1, -1)
        for child in children:
            line = _validate_fields(spec["child"], child)
            key = (line["DocEntry"], line["LineNum"])
            if key <= previous or key[0] not in by_key:
                raise ValueError()
            previous = key
            by_key[key[0]]["DocumentLines"].append(line)
        return validate_native_records_v2(resource, tuple(result))
    except (ValueError, TypeError, KeyError, UnicodeError, DecimalException):
        raise SapB1Failure("invalid_real_children") from None
