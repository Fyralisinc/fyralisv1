"""Closed, fabricated ERP qualification contracts; no business projection."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import Field

from fyralis.foundation import Contract

ResourceKind = Literal["parties", "products", "invoices", "inventory_movements"]
CompanyId = Literal["synthetic_company_a", "synthetic_company_b"]


class ErpBoundsV1(Contract):
    max_records: int = Field(default=8, ge=1, le=8)
    max_payload_bytes: int = Field(default=65536, ge=1, le=65536)
    timeout_seconds: float = Field(default=2.0, gt=0, le=10)


class ErpPageEnvelopeV1(Contract):
    fixture_version: Literal["erp-synthetic-page-v1"]
    company_id: CompanyId
    resource_kind: ResourceKind
    cursor_before: str = Field(min_length=1, max_length=4096)
    cursor_after: str = Field(min_length=1, max_length=4096)
    cycle_complete: bool
    # Resource-specific malformed records must reach the normalizer's DLQ boundary.
    records: list[dict[str, Any]] = Field(max_length=8)


class ErpProviderFailure(Exception):
    """Content-free, actionable failure; retry belongs to the scheduler."""

    def __init__(self, kind: str, *, retry_after_seconds: int | None = None):
        self.kind = kind
        self.retry_after_seconds = retry_after_seconds
        super().__init__(f"synthetic ERP {kind}")


@dataclass
class ErpRawPageV1:
    installation_generation: int
    raw_response: bytes
    raw_digest: str
    envelope: ErpPageEnvelopeV1


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("duplicate JSON key")
        value[key] = item
    return value


def decode_page(
    raw: bytes,
    *,
    company_id: str,
    resource_kind: str,
    cursor_before: str,
    installation_generation: int,
    bounds: ErpBoundsV1,
) -> ErpRawPageV1:
    if len(raw) > bounds.max_payload_bytes:
        raise ErpProviderFailure("payload_limit")
    try:
        value = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_unique,
            parse_constant=lambda _: (_ for _ in ()).throw(ValueError()),
        )
        envelope = ErpPageEnvelopeV1.model_validate(value, strict=True)
    except (ValueError, UnicodeError):
        raise ErpProviderFailure("malformed_response") from None
    if (
        envelope.company_id != company_id
        or envelope.resource_kind != resource_kind
        or envelope.cursor_before != cursor_before
    ):
        raise ErpProviderFailure("scope_or_cursor_mismatch")
    if len(envelope.records) > bounds.max_records:
        raise ErpProviderFailure("record_limit")
    return ErpRawPageV1(installation_generation, raw, hashlib.sha256(raw).hexdigest(), envelope)
