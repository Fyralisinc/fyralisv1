from __future__ import annotations

import ipaddress
import unicodedata
from enum import StrEnum
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import Field, field_validator

from fyralis.connectors.http import EnvironmentSecretReferenceV1, SourceHttpLimitsV1
from fyralis.connectors.runtime.types import RawCustodyReceiptV2
from fyralis.foundation import Contract, SourceInstanceId, TenantId

NonBlank = Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")]
PositiveInteger = Annotated[int, Field(ge=1)]


def validate_fireflies_api_url(value: str) -> str:
    parsed = urlsplit(value)
    if (
        parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or parsed.path not in {"", "/"}
    ):
        raise ValueError("Fireflies API URL must be an unambiguous origin")
    normalized = value.rstrip("/")
    if normalized == "https://api.fireflies.ai":
        return normalized
    try:
        address = ipaddress.ip_address(parsed.hostname or "")
    except ValueError as error:
        raise ValueError(
            "Fireflies provider-free API URL must use literal loopback HTTP"
        ) from error
    if parsed.scheme != "http" or not address.is_loopback or parsed.port is None:
        raise ValueError("Fireflies provider-free API URL must use literal loopback HTTP")
    return normalized


class FirefliesCoverageModeV1(StrEnum):
    PRINCIPAL_ACCESSIBLE = "principal_accessible"
    ENTERPRISE_SUPER_ADMIN_TEAM = "enterprise_super_admin_team"


class FirefliesAcquisitionLimitsV1(Contract):
    page_size: Annotated[int, Field(ge=1, le=50)] = 50
    max_pages: Annotated[int, Field(ge=1, le=100_000)] = 10_000
    max_transcripts: Annotated[int, Field(ge=1, le=10_000_000)] = 1_000_000
    max_requests: Annotated[int, Field(ge=1, le=10_000_000)] = 1_100_000


class FirefliesInstallationConfigV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    enabled: bool = False
    api_url: NonBlank = "https://api.fireflies.ai"
    credential_reference: EnvironmentSecretReferenceV1
    expected_user_id: NonBlank
    coverage_mode: FirefliesCoverageModeV1
    limits: FirefliesAcquisitionLimitsV1 = FirefliesAcquisitionLimitsV1()
    http_limits: SourceHttpLimitsV1 = SourceHttpLimitsV1()

    @field_validator("api_url")
    @classmethod
    def api_origin_is_exact(cls, value: str) -> str:
        return validate_fireflies_api_url(value)

    @field_validator(
        "tenant_id", "source_instance_id", "connector_installation_id", "expected_user_id"
    )
    @classmethod
    def normalize_identity(cls, value: str) -> str:
        normalized = unicodedata.normalize("NFC", value)
        if not normalized.strip():
            raise ValueError("Fireflies identity cannot be blank")
        return normalized


class FirefliesPrincipalV1(Contract):
    user_id: NonBlank
    name: NonBlank
    email: NonBlank
    is_admin: bool


class FirefliesTranscriptReferenceV1(Contract):
    transcript_id: NonBlank
    created_at_milliseconds: Annotated[int, Field(ge=0)]


class FirefliesTranscriptDiscoveryV1(Contract):
    transcripts: tuple[FirefliesTranscriptReferenceV1, ...]
    pages: Annotated[int, Field(ge=1)]


class FirefliesTranscriptHydrationV1(Contract):
    installation_generation: PositiveInteger
    transcript_id: NonBlank
    discovered_created_at_milliseconds: Annotated[int, Field(ge=0)]
    operation_name: Literal["FyralisFirefliesTranscriptV1"] = "FyralisFirefliesTranscriptV1"
    query_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    variables: dict[str, str]
    provider_response: bytes
    provider_response_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class FirefliesTranscriptCaptureResultV1(Contract):
    hydration: FirefliesTranscriptHydrationV1
    receipt: RawCustodyReceiptV2
