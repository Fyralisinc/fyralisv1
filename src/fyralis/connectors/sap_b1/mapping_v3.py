"""Closed expanded native snapshot. No SQL or projection is accepted from configuration.

Names/types originate in the per-table SAP SDK reference links in the manifest.
This is a fixed versioned profile, not a claim of patch-independent SAP compatibility.
Missing columns, unknown field kinds and oversized children refuse extraction.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from importlib.resources import files
from typing import Any

from .mapping import _scalar
from .types import SapB1Failure, sap_b1_canonical_json

_MANIFEST_BYTES = (
    files("fyralis.connectors.sap_b1").joinpath("expanded_schema_v3.json").read_bytes()
)
_MANIFEST = json.loads(_MANIFEST_BYTES)


def manifest_bytes_v3() -> bytes:
    return _MANIFEST_BYTES


def manifest_sha256_v3() -> str:
    return hashlib.sha256(_MANIFEST_BYTES).hexdigest()


def resource_manifest_v3(resource: str) -> dict[str, Any]:
    try:
        return copy.deepcopy(_MANIFEST["resources"][resource])
    except (KeyError, TypeError):
        raise SapB1Failure("invalid_expanded_resource") from None


def _fields(spec: dict[str, Any], record: object) -> dict[str, Any]:
    if type(record) is not dict or set(record) != {f["name"] for f in spec["fields"]}:
        raise SapB1Failure("invalid_expanded_projection")
    try:
        for f in spec["fields"]:
            _scalar(f, record[f["name"]], key=f["name"] in spec["key"])
    except (ValueError, TypeError, KeyError, UnicodeError):
        raise SapB1Failure("invalid_expanded_projection") from None
    return record.copy()


def native_key_values_v3(resource: str, record: dict[str, Any]) -> tuple[str | int, ...]:
    spec = resource_manifest_v3(resource)
    try:
        values = tuple(record[k] for k in spec["key"])
        for k, value in zip(spec["key"], values, strict=True):
            _scalar(next(f for f in spec["fields"] if f["name"] == k), value, key=True)
            if value is None or (
                type(value) is int and value < (-1 if resource == "SalesPersons" else 0)
            ):
                raise ValueError()
        return values
    except (ValueError, TypeError, KeyError):
        raise SapB1Failure("invalid_expanded_key") from None


def native_record_key_v3(resource: str, record: dict[str, Any]) -> str:
    values = native_key_values_v3(resource, record)
    return str(values[0]) if len(values) == 1 else sap_b1_canonical_json(values)


def native_key_order_v3(resource: str, engine: str, key: object) -> tuple[bytes | int, ...]:
    spec = resource_manifest_v3(resource)
    if engine not in ("sqlserver", "hana"):
        raise SapB1Failure("invalid_expanded_key")
    values: tuple[Any, ...] = tuple(key) if isinstance(key, (tuple, list)) else (key,)
    if len(values) != len(spec["key"]):
        raise SapB1Failure("invalid_expanded_key")
    native_key_values_v3(resource, dict(zip(spec["key"], values, strict=True)))
    return tuple(
        v.encode("utf-16-le" if engine == "sqlserver" else "utf-16-be") if type(v) is str else v
        for v in values
    )


def validate_native_header_v3(resource: str, record: object) -> dict[str, Any]:
    return _fields(resource_manifest_v3(resource), record)


def validate_native_record_v3(resource: str, record: object) -> dict[str, Any]:
    spec = resource_manifest_v3(resource)
    if type(record) is not dict:
        raise SapB1Failure("invalid_expanded_projection")
    props = {c["property"] for c in spec["children"]}
    if not props <= record.keys():
        raise SapB1Failure("invalid_expanded_children")
    result = _fields(spec, {k: v for k, v in record.items() if k not in props})
    parent = native_key_values_v3(resource, result)
    for child in spec["children"]:
        lines = record[child["property"]]
        if type(lines) is not list or len(lines) > 16:
            raise SapB1Failure("invalid_expanded_children")
        checked = [_fields(child, line) for line in lines]
        seen = set()
        for line in checked:
            identity = tuple(line[k] for k in child["key"])
            if tuple(line[k] for k in child["parent_fields"]) != parent or identity in seen:
                raise SapB1Failure("invalid_expanded_children")
            seen.add(identity)
        result[child["property"]] = checked
    return result


def validate_native_records_v3(resource: str, records: object) -> tuple[dict[str, Any], ...]:
    if type(records) is not tuple or len(records) > 8:
        raise SapB1Failure("invalid_expanded_projection")
    checked = tuple(validate_native_record_v3(resource, r) for r in records)
    if len({native_record_key_v3(resource, r) for r in checked}) != len(checked):
        raise SapB1Failure("invalid_expanded_key")
    for child in resource_manifest_v3(resource)["children"]:
        if sum(len(r[child["property"]]) for r in checked) > 128:
            raise SapB1Failure("invalid_expanded_children")
    return checked


def assemble_native_records_v3(
    resource: str,
    headers: tuple[dict[str, Any], ...],
    children: dict[str, tuple[dict[str, Any], ...]],
) -> tuple[dict[str, Any], ...]:
    spec = resource_manifest_v3(resource)
    if set(children) != {c["property"] for c in spec["children"]}:
        raise SapB1Failure("invalid_expanded_children")
    result = [validate_native_header_v3(resource, h) for h in headers]
    groups = {native_key_values_v3(resource, h): h for h in result}
    for c in spec["children"]:
        rows = children[c["property"]]
        if type(rows) is not tuple or len(rows) > 128:
            raise SapB1Failure("invalid_expanded_children")
        for h in result:
            h[c["property"]] = []
        for raw in rows:
            row = _fields(c, raw)
            parent = groups.get(tuple(row[k] for k in c["parent_fields"]))
            if parent is None:
                raise SapB1Failure("invalid_expanded_children")
            parent[c["property"]].append(row)
    return validate_native_records_v3(resource, tuple(result))


def fixed_query_v3(
    resource: str,
    engine: str,
    schema: str,
    *,
    cursor: object = None,
    child_property: str | None = None,
    child_keys: tuple[Any, ...] | None = None,
    sdk_text: bool = False,
) -> tuple[str, tuple[Any, ...]]:
    spec = resource_manifest_v3(resource)
    if (
        engine not in ("sqlserver", "hana")
        or type(schema) is not str
        or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,127}", schema)
        or type(sdk_text) is not bool
    ):
        raise SapB1Failure("invalid_expanded_query")

    def q(value: str) -> str:
        return "[" + value + "]" if engine == "sqlserver" else '"' + value + '"'

    parameters: list[Any] = []

    def bind(v: Any) -> str:
        if not sdk_text:
            parameters.append(v)
            return "?"
        if type(v) is int:
            return str(v)
        if type(v) is bytes:
            return "0x" + v.hex() if engine == "sqlserver" else "HEXTOBIN('" + v.hex() + "')"
        raise SapB1Failure("invalid_expanded_query")

    def binary(name: str, field: dict[str, Any]) -> str:
        col = q(name)
        if field["kind"] != "string":
            return col
        return (
            f"CONVERT(VARBINARY({field['length'] * 2}), {col})"
            if engine == "sqlserver"
            else f"STRTOBIN({col}, 'UTF-16BE')"
        )

    predicate = ""
    limit = 9
    if child_property is not None:
        if cursor is not None or type(child_keys) is not tuple or not 1 <= len(child_keys) <= 8:
            raise SapB1Failure("invalid_expanded_query")
        child = next((c for c in spec["children"] if c["property"] == child_property), None)
        if child is None:
            raise SapB1Failure("invalid_expanded_query")
        groups = []
        for key in child_keys:
            values = native_key_order_v3(resource, engine, key)
            groups.append(
                "("
                + " AND ".join(
                    binary(k, next(f for f in child["fields"] if f["name"] == k)) + " = " + bind(v)
                    for k, v in zip(child["parent_fields"], values, strict=True)
                )
                + ")"
            )
        predicate = " WHERE (" + " OR ".join(groups) + ")"
        spec = child
        limit = 129
    elif child_keys is not None:
        raise SapB1Failure("invalid_expanded_query")
    elif cursor is not None:
        values = native_key_order_v3(resource, engine, cursor)
        groups = []
        for index in range(len(values)):
            terms = []
            for j in range(index + 1):
                k = spec["key"][j]
                f = next(f for f in spec["fields"] if f["name"] == k)
                terms.append(binary(k, f) + (" > " if j == index else " = ") + bind(values[j]))
            groups.append("(" + " AND ".join(terms) + ")")
        predicate = " WHERE (" + " OR ".join(groups) + ")"
    columns = []
    for f in spec["fields"]:
        col = q(f["name"])
        if sdk_text:
            if f["kind"] == "date":
                col = (
                    f"CONVERT(NVARCHAR(10), {col}, 23)"
                    if engine == "sqlserver"
                    else f"TO_NVARCHAR({col}, 'YYYY-MM-DD')"
                )
            else:
                col = (
                    f"CAST({col} AS NVARCHAR(MAX))"
                    if engine == "sqlserver"
                    else f"TO_NVARCHAR({col})"
                )
            flag = f"CASE WHEN {q(f['name'])} IS NULL THEN 1 ELSE 0 END"
            flag = (
                f"CAST({flag} AS NVARCHAR(1))" if engine == "sqlserver" else f"TO_NVARCHAR({flag})"
            )
            columns.extend([col, flag])
        else:
            columns.append(col)
    order = ", ".join(
        binary(k, next(f for f in spec["fields"] if f["name"] == k)) for k in spec["key"]
    )
    start = f"SELECT TOP ({limit})" if engine == "sqlserver" else "SELECT"
    end = "" if engine == "sqlserver" else f" LIMIT {limit}"
    return f"{start} " + ", ".join(
        columns
    ) + f" FROM {q(schema)}.{q(spec['table'])}" + predicate + " ORDER BY " + order + end, tuple(
        parameters
    )


def service_layer_projection_v3(resource: str, record: object) -> dict[str, Any]:
    # No invented native values or inferred foreign/system currency equivalence.
    raise SapB1Failure("expanded_service_layer_semantics_unsupported")


def require_projection_compatibility_v3(
    resource: str,
    current_records: tuple[dict[str, Any], ...],
    proposed_records: tuple[dict[str, Any], ...],
    *,
    current_format: str = "native",
    approved_loss_paths: tuple[str, ...] = (),
) -> None:
    if current_format != "native":
        raise SapB1Failure("expanded_service_layer_semantics_unsupported")
    if approved_loss_paths:
        raise SapB1Failure("projection_loss")
    if any(type(rs) is not tuple or len(rs) > 512 for rs in (current_records, proposed_records)):
        raise SapB1Failure("invalid_expanded_projection")
    left = tuple(validate_native_record_v3(resource, r) for r in current_records)
    right = tuple(validate_native_record_v3(resource, r) for r in proposed_records)
    if any(len({native_record_key_v3(resource, r) for r in rs}) != len(rs) for rs in (left, right)):
        raise SapB1Failure("invalid_expanded_key")
    if {native_record_key_v3(resource, r): r for r in left} != {
        native_record_key_v3(resource, r): r for r in right
    }:
        raise SapB1Failure("incompatible_expanded_projection")
