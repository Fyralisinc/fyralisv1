"""Bounded remote capability contracts; no central database or transport dependencies."""

from __future__ import annotations

import base64
import hashlib
from datetime import datetime
from typing import Literal

from pydantic import Field, field_validator

from fyralis.foundation import Contract

from .types import CompanyId, ResourceKind


class ErpAssignmentV1(Contract):
    schema_version: Literal["erp-capture-assignment-v1"] = "erp-capture-assignment-v1"
    tenant_id: CompanyId
    source_instance_id: str = Field(min_length=1, max_length=512)
    connector_installation_id: str = Field(min_length=1, max_length=512)
    installation_generation: int = Field(ge=1)
    resource_kind: ResourceKind
    resource_id: str = Field(min_length=1, max_length=512)
    lane: Literal["live", "backfill"]
    cursor_before: str = Field(min_length=1, max_length=4096)
    capture_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    captured_at: datetime
    cursor_version_before: int = Field(default=0, ge=0)
    fencing_token: int = Field(ge=1)
    lease_owner_id: str = Field(min_length=1, max_length=512)
    lease_proof: str = Field(pattern=r"^[a-f0-9]{64}$", repr=False)
    expires_at: datetime
    page_limit: Literal[1] = 1
    record_limit: int = Field(default=8, ge=1, le=8)
    payload_limit: int = Field(default=65536, ge=1, le=65536)
    timeout_seconds: float = Field(default=2.0, gt=0, le=10)
    configuration_reference: str = Field(pattern=r"^synthetic://[a-z_]+/(semantic|capacity)$")

    @field_validator("captured_at", "expires_at")
    @classmethod
    def aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("assignment timestamps require timezone")
        return value

    def require_local_scope(
        self, *, company_id: str, now: datetime, allow_expired: bool = False
    ) -> None:
        if (
            self.tenant_id != company_id
            or self.source_instance_id != f"erp_synthetic:{company_id}"
            or self.configuration_reference.split("/")[2] != company_id
            or (not allow_expired and self.expires_at <= now)
        ):
            raise ValueError("assignment scope or expiry rejected")

    def identity_digest(self) -> str:
        return hashlib.sha256(self.model_dump_json().encode()).hexdigest()


class ErpCompletionV1(Contract):
    schema_version: Literal["erp-capture-completion-v1"] = "erp-capture-completion-v1"
    assignment: ErpAssignmentV1
    outcome: Literal["page"] = "page"
    raw_base64: str = Field(max_length=87384, repr=False)
    raw_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    raw_length: int = Field(ge=0, le=65536)
    cursor_after: str = Field(min_length=1, max_length=4096)
    cycle_complete: bool

    def exact_bytes(self) -> bytes:
        try:
            raw = base64.b64decode(self.raw_base64, validate=True)
        except ValueError:
            raise ValueError("completion encoding rejected") from None
        if (
            len(raw) != self.raw_length
            or len(raw) > self.assignment.payload_limit
            or hashlib.sha256(raw).hexdigest() != self.raw_digest
        ):
            raise ValueError("completion integrity rejected")
        return raw


class ErpAcknowledgementV1(Contract):
    schema_version: Literal["erp-capture-acknowledgement-v1"] = "erp-capture-acknowledgement-v1"
    assignment_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    capture_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    raw_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    raw_length: int = Field(ge=0, le=65536)
    resource_id: str = Field(min_length=1, max_length=512)
    lane: Literal["live", "backfill"]
    cycle_complete: bool
    installation_generation: int = Field(ge=1)
    lease_fencing_token: int = Field(ge=1)
    receipt_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    object_key: str = Field(pattern=r"^raw/v3/[a-f0-9]{64}$")
    message_digest: str = Field(pattern=r"^[a-f0-9]{64}$")

    def matches(self, completion: ErpCompletionV1) -> bool:
        return (
            self.assignment_digest == completion.assignment.identity_digest()
            and self.capture_id == completion.assignment.capture_id
            and self.raw_digest == completion.raw_digest
            and self.raw_length == completion.raw_length
            and self.resource_id == completion.assignment.resource_id
            and self.lane == completion.assignment.lane
            and self.cycle_complete == completion.cycle_complete
            and self.installation_generation == completion.assignment.installation_generation
            and self.lease_fencing_token == completion.assignment.fencing_token
        )


class ErpFailureCompletionV1(Contract):
    schema_version: Literal["erp-capture-failure-v1"] = "erp-capture-failure-v1"
    assignment: ErpAssignmentV1
    outcome: Literal[
        "rate_limit",
        "outage",
        "timeout",
        "credential_expired",
        "terminal_denial",
        "malformed_response",
        "scope_or_cursor_mismatch",
        "payload_limit",
        "record_limit",
        "invalid_synthetic_endpoint",
    ]


class ErpFailureAcknowledgementV1(Contract):
    schema_version: Literal["erp-failure-acknowledgement-v1"] = "erp-failure-acknowledgement-v1"
    assignment_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    outcome: str
    condition: Literal["retry_scheduled", "action_required"]
    state_receipt_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
