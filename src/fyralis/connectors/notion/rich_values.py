"""Finite provider-returned values, never formula evaluation or linked-page authorization."""

import math
from datetime import date, datetime

from .coverage import NotionUnsupportedCoverage
from .types import canonical_notion_object_id


def _number(value: object) -> None:
    if value is None or type(value) is int:
        return
    if type(value) is not float or not math.isfinite(value):
        raise ValueError("Notion numeric result is malformed")


def _date(value: object) -> None:
    if value is None:
        return
    if type(value) is not dict or set(value) != {"start", "end", "time_zone"}:
        raise ValueError("Notion date result is malformed")
    for key in ("start", "end"):
        instant = value[key]
        if instant is None and key == "end":
            continue
        if type(instant) is not str:
            raise ValueError("Notion date result is malformed")
        try:
            if "T" in instant:
                datetime.fromisoformat(instant.replace("Z", "+00:00"))
            else:
                date.fromisoformat(instant)
        except ValueError as error:
            raise ValueError("Notion date result is malformed") from error
    zone = value["time_zone"]
    if zone is not None and (type(zone) is not str or not zone):
        raise ValueError("Notion date timezone is malformed")


def notion_formula_value_v1(value: object) -> dict[str, object]:
    """Retain a resolved scalar returned on the approved row; do not evaluate its dependencies."""
    if type(value) is not dict or type(value.get("type")) is not str:
        raise ValueError("Notion formula result is malformed")
    kind = value["type"]
    if kind == "unsupported":
        if set(value) != {"type", "unsupported"} or value["unsupported"] != {}:
            raise ValueError("Notion unsupported formula result is malformed")
        raise NotionUnsupportedCoverage("property", "formula")
    if kind not in {"string", "number", "boolean", "date"} or set(value) != {"type", kind}:
        raise ValueError("Unknown or conflicting Notion formula result")
    scalar = value[kind]
    if kind == "number":
        _number(scalar)
    elif kind == "date":
        _date(scalar)
    elif scalar is not None and type(scalar) is not (bool if kind == "boolean" else str):
        raise ValueError("Notion formula scalar is malformed")
    return dict(value)


def notion_relation_reference_v1(value: object) -> dict[str, object]:
    if type(value) is not dict or set(value) != {"id"} or type(value["id"]) is not str:
        raise ValueError("Notion relation reference is malformed")
    return {
        "reference_namespace": "notion.page.id",
        "reference_value": canonical_notion_object_id(value["id"]),
    }


def notion_rollup_item_v1(item: object) -> dict[str, object]:
    if (
        type(item) is not dict
        or item.get("object") != "property_item"
        or type(item.get("id")) is not str
    ):
        raise ValueError("Notion rollup item is malformed")
    kind = item.get("type")
    if type(kind) is not str or kind not in item:
        raise ValueError("Notion rollup item type is malformed")
    value = item[kind]
    if kind == "relation":
        value = notion_relation_reference_v1(value)
    elif kind == "number":
        _number(value)
    elif kind == "date":
        _date(value)
    elif kind == "checkbox":
        if type(value) is not bool:
            raise ValueError("Notion rollup checkbox is malformed")
    elif kind == "formula":
        try:
            value = notion_formula_value_v1(value)
        except NotionUnsupportedCoverage as error:
            raise NotionUnsupportedCoverage("property", "rollup") from error
    elif kind in {"url", "email", "phone_number"}:
        if value is not None and type(value) is not str:
            raise ValueError("Notion rollup string is malformed")
    elif kind in {"select", "status"}:
        if value is not None and (type(value) is not dict or type(value.get("name")) is not str):
            raise ValueError("Notion rollup option is malformed")
    elif kind == "multi_select":
        if type(value) is not list or any(
            type(option) is not dict or type(option.get("name")) is not str for option in value
        ):
            raise ValueError("Notion rollup options are malformed")
    elif kind in {"people", "created_by", "last_edited_by"}:
        if type(value) is not dict or type(value.get("id")) is not str:
            raise ValueError("Notion rollup user reference is malformed")
        value = {key: data for key, data in value.items() if key != "avatar_url"}
    elif kind in {"created_time", "last_edited_time"}:
        if type(value) is not str:
            raise ValueError("Notion rollup timestamp is malformed")
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    elif kind in {"files", "button", "place", "rollup"}:
        if (kind == "files" and type(value) is not list) or (
            kind != "files" and value is not None and type(value) is not dict
        ):
            raise ValueError("Notion rollup nested value is malformed")
        raise NotionUnsupportedCoverage("property", "rollup")
    elif kind in {"rich_text", "title"}:
        if type(value) is not dict or type(value.get("plain_text")) is not str:
            raise ValueError("Notion rollup text is malformed")
        value = {"plain_text": value["plain_text"]}
    else:
        raise ValueError("Unknown Notion rollup item type")
    return {"type": kind, "value": value}


def notion_rollup_value_v1(value: object, items: list[dict[str, object]]) -> dict[str, object]:
    """Use the verified final aggregate, never a partial recomputation."""
    if type(value) is not dict or type(value.get("function")) is not str or not value["function"]:
        raise ValueError("Notion rollup metadata is malformed")
    kind = value.get("type")
    if kind in {"unsupported", "incomplete"}:
        if set(value) != {"type", "function", kind} or value[kind] != {}:
            raise ValueError("Notion unavailable rollup metadata is malformed")
        raise NotionUnsupportedCoverage("property", "rollup")
    if kind not in {"number", "date", "array"} or set(value) != {"type", "function", kind}:
        raise ValueError("Unknown or conflicting Notion rollup metadata")
    if kind == "number":
        _number(value[kind])
    elif kind == "date":
        _date(value[kind])
    elif value["array"] != []:
        raise ValueError("Notion property-item rollup array metadata must be empty")
    return {
        "type": kind,
        "function": value["function"],
        "value": items if kind == "array" else value[kind],
        "source_items": items,
    }


def notion_file_column_value_v1(
    value: object, *, row_id: str, property_id: str
) -> list[dict[str, object]]:
    """File-entry observations: names/kinds/locators; no URLs or invented file identity."""
    import re
    from urllib.parse import urlsplit

    if (
        type(value) is not list
        or type(property_id) is not str
        or not re.fullmatch(r"(?:[A-Za-z0-9._~-]|%[0-9A-Fa-f]{2}){1,256}", property_id)
    ):
        raise ValueError("Notion files column or property identity is malformed")
    row = canonical_notion_object_id(row_id)
    result = []
    for index, item in enumerate(value):
        if type(item) is not dict or type(item.get("type")) is not str:
            raise ValueError("Notion files entry is malformed")
        kind, name = item["type"], item.get("name")
        if kind not in {"file", "external", "file_upload"} or set(item) != {"name", "type", kind}:
            raise ValueError("Unknown or conflicting Notion files entry")
        if type(name) is not str or not name.strip() or len(name) > 4096:
            raise ValueError("Notion files entry name is malformed")
        source = item[kind]
        if type(source) is not dict:
            raise ValueError("Notion files source is malformed")
        if kind == "file_upload":
            if set(source) != {"id"} or type(source["id"]) is not str:
                raise ValueError("Notion uploaded file reference is malformed")
            upload = canonical_notion_object_id(source["id"])
        else:
            allowed = {"url", "expiry_time"} if kind == "file" else {"url"}
            if "url" not in source or set(source) - allowed or type(source["url"]) is not str:
                raise ValueError("Notion files URL metadata is malformed")
            parsed = urlsplit(source["url"])
            _ = parsed.port
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.hostname
                or parsed.username is not None
                or parsed.password is not None
                or any(char.isspace() for char in source["url"])
            ):
                raise ValueError("Notion files URL is malformed")
            if "expiry_time" in source:
                expiry = source["expiry_time"]
                if (
                    type(expiry) is not str
                    or datetime.fromisoformat(expiry.replace("Z", "+00:00")).tzinfo is None
                ):
                    raise ValueError("Notion files expiry metadata is malformed")
        descriptor: dict[str, object] = {
            "name": name,
            "source_kind": kind,
            "representation": "reference_only",
            "reference_namespace": "notion.row_property_entry.observation",
            "reference_value": f"{row}:property:{property_id}:entry:{index}",
            "identity": "observation_locator_not_file_identity",
            "byte_custody": "not_performed",
            "text_extraction": "not_performed",
        }
        if kind == "file_upload":
            descriptor["provider_upload_id"] = upload
        result.append(descriptor)
    return result
