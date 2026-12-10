"""Lossless fixed V2-to-V3 upgrade; approval/cutover remain native owner duties."""

from typing import Any

from fyralis.connectors.sap_b1.mapping import resource_manifest_v2, validate_native_record_v2
from fyralis.connectors.sap_b1.mapping_v3 import (
    native_record_key_v3,
    validate_native_record_v3,
)
from fyralis.connectors.sap_b1.types import SapB1Failure, sap_b1_canonical_json


def require_v2_to_v3_projection_upgrade(
    resource: str,
    current_records: tuple[dict[str, Any], ...],
    proposed_records: tuple[dict[str, Any], ...],
    *,
    approved_loss_paths: tuple[str, ...] = (),
) -> None:
    """New fields may be captured; every previously promised field must agree.

    V2 uses native column spelling, so this compares the original fixed meanings
    directly. It neither invents Service Layer currency semantics nor discards a
    previously captured V3 field on rollback.
    """
    if (
        type(current_records) is not tuple
        or type(proposed_records) is not tuple
        or len(current_records) > 512
        or len(proposed_records) > 512
        or approved_loss_paths != ()
    ):
        raise SapB1Failure("incompatible_projection_upgrade")
    spec = resource_manifest_v2(resource)
    old_fields = tuple(field["name"] for field in spec["fields"])
    child_fields = tuple(field["name"] for field in spec.get("child", {}).get("fields", ()))
    try:
        left = {}
        for row in current_records:
            checked = validate_native_record_v2(resource, row)
            key = native_record_key_v3(resource, checked)
            if key in left:
                raise ValueError()
            left[key] = checked
        right = {}
        for row in proposed_records:
            checked = validate_native_record_v3(resource, row)
            key = native_record_key_v3(resource, checked)
            if key in right:
                raise ValueError()
            reduced = {field: checked[field] for field in old_fields}
            if child_fields:
                reduced["DocumentLines"] = [
                    {field: line[field] for field in child_fields}
                    for line in checked["DocumentLines"]
                ]
            right[key] = validate_native_record_v2(resource, reduced)
        if sap_b1_canonical_json(left) != sap_b1_canonical_json(right):
            raise ValueError()
    except (ValueError, TypeError, KeyError, SapB1Failure):
        raise SapB1Failure("incompatible_projection_upgrade") from None
