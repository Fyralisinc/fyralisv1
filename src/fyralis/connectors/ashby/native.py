"""Bounded Ashby jobs reads and replay-derived candidates; no canonical writer."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import math
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated, Any, Literal
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from pydantic import Field, JsonValue, SecretStr, ValidationError, field_validator, model_validator

from fyralis.connectors.runtime.acquisition import (
    AcquisitionCaptureResultV1,
    AcquisitionInstallationV1,
    AcquisitionLeaseV1,
    PostgresAcquisitionState,
    capture_and_advance_raw_page_v3,
)
from fyralis.connectors.runtime.custody import RawBroker, RawObjectStore, capture_raw_page_v3
from fyralis.connectors.runtime.types import (
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    RawCaptureCommandV3,
    RawCaptureMessage,
    RawCaptureMessageV3,
    RawCustodyReceiptV3,
    RawDeliveryV1,
    raw_object_key_v3,
)
from fyralis.foundation import Contract, SourceInstanceId, TenantId
from fyralis.ingestion import (
    APPEND_COMMAND_DOMAIN_V1,
    DOCUMENT_EVIDENCE_KIND_V1,
    FULL_SNAPSHOT_TOTAL_ORDER_V1,
    AccessAssertionV1,
    AuthorityAssertionV1,
    EvidenceSnapshotEnvelopeV1,
    EvidenceSnapshotPayloadV1,
    NormalizedEnvelopeV1,
    NormalizedRecordKindV1,
    ProducerVersionsV1,
    RawLineageV1,
    SourceGroundedPrimaryObjectClaimV1,
    TrustedBoundedSourceAuthorityV1,
    TrustedSourceAuthorityV1,
    derive_evidence_append_command_assertion_v1,
    serialize_normalized_envelope_v1,
)

Text = Annotated[str, Field(min_length=1, max_length=4096)]
Identifier = Annotated[
    str,
    Field(
        pattern=(
            r"^([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[1-8][0-9a-fA-F]{3}-"
            r"[89abAB][0-9a-fA-F]{3}-[0-9a-fA-F]{12}|"
            r"00000000-0000-0000-0000-000000000000|"
            r"ffffffff-ffff-ffff-ffff-ffffffffffff)$"
        )
    ),
]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Token = Annotated[str, Field(min_length=1, max_length=512)]


class AshbyError(ValueError):
    """Safe failures intentionally exclude provider bodies and credentials."""


class AshbyAuthenticationError(AshbyError):
    pass


class AshbySchemaError(AshbyError):
    pass


class AshbyRetryLater(AshbyError):
    def __init__(
        self, message: str, *, retry_after_seconds: float = 0, retryable: bool = True
    ) -> None:
        if not 0 <= retry_after_seconds <= 60 or type(retryable) is not bool:
            raise ValueError("Ashby retry disposition is outside the fixed source bound")
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds
        self.retryable = retryable


class AshbyFullSyncRequired(AshbyError):
    """Operator must reset BOTH cursor and sync token; absence is never a tombstone."""


class AshbyAuthorityV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: Text
    installation_generation: Annotated[int, Field(ge=1)]
    organization_id: Text
    organization_attestation_reference: Text
    credential_reference: Annotated[str, Field(pattern=r"^secret://[^\s]{1,500}$")]
    selected_scopes: tuple[Literal["jobs:read"], ...] = ("jobs:read",)
    selected_surface: Literal["jobs"] = "jobs"
    enabled: bool = False
    api_version: Literal["2026-01-01"] = "2026-01-01"
    page_size: Annotated[int, Field(ge=1, le=100)] = 100
    max_pages: Annotated[int, Field(ge=1, le=20)] = 20
    max_response_bytes: Annotated[int, Field(ge=1024, le=8_388_608)] = 1_048_576
    required_compartments: Annotated[frozenset[Text], Field(min_length=1)]

    @model_validator(mode="after")
    def selected_scope_is_exact(self) -> AshbyAuthorityV1:
        if self.selected_scopes != ("jobs:read",):
            raise ValueError("Ashby native jobs requires the exact selected read scope")
        return self

    def acquisition_installation(self) -> AcquisitionInstallationV1:
        return AcquisitionInstallationV1(
            tenant_id=self.tenant_id,
            source_instance_id=self.source_instance_id,
            connector_installation_id=self.connector_installation_id,
            installation_generation=self.installation_generation,
            source_type="ashby",
            authority_digest=authority_digest(self),
            credential_reference=self.credential_reference,
            enabled=self.enabled,
        )


def authority_digest(authority: AshbyAuthorityV1) -> str:
    value = authority.model_dump(mode="json", exclude={"enabled"})
    value["required_compartments"] = sorted(authority.required_compartments)
    body = json.dumps(value, sort_keys=True)
    return hashlib.sha256(body.encode()).hexdigest()


def trusted_ashby_authority_v1(authority: AshbyAuthorityV1) -> TrustedBoundedSourceAuthorityV1:
    return TrustedBoundedSourceAuthorityV1(
        installation=TrustedSourceAuthorityV1(
            active=authority.enabled,
            tenant_id=authority.tenant_id,
            source_instance_id=authority.source_instance_id,
            connector_installation_id=authority.connector_installation_id,
            installation_generation=authority.installation_generation,
            source_type="ashby",
        ),
        authority_digest=authority_digest(authority),
        required_compartments=authority.required_compartments,
        allowed_primary_references=(),
        scope_attributes=(("ashby_organization_id", authority.organization_id),),
    )


class AshbyHiringTeamRoleV1(Contract):
    userId: Identifier
    firstName: str
    lastName: str
    email: Text
    role: Text


class AshbyCustomFieldV1(Contract):
    """Closed provider field descriptor; values remain opaque and never become controls."""

    id: Identifier
    isPrivate: bool
    title: str
    value: JsonValue
    referenceIdentifier: str | None = None
    valueLabel: str | tuple[str | None, ...] | None = None

    @field_validator("value", mode="before")
    @classmethod
    def documented_value_shape(cls, value: Any) -> Any:
        def number(item: Any) -> bool:
            return type(item) is int or (type(item) is float and math.isfinite(item))

        if value is None or type(value) in {bool, str} or number(value):
            return value
        if isinstance(value, list) and all(type(item) is str for item in value):
            return value
        if isinstance(value, dict):
            # The official currency/range/compensation/location object branches permit
            # additionalProperties. The location branch has no required fields. Preserve
            # extras exactly; validate every property constrained by at least one branch.
            location = all(
                type(value[key]) is str for key in ("country", "region", "city") if key in value
            )
            currency = number(value.get("value")) and type(value.get("currencyCode")) is str
            numeric_range = (
                type(value.get("type")) is str
                and number(value.get("minValue"))
                and number(value.get("maxValue"))
            )
            if location or currency or numeric_range:
                return value
        raise ValueError("Ashby custom field value is outside its documented JSON union")


class AshbyJobAuthorV1(Contract):
    id: Identifier
    firstName: str
    lastName: str
    email: str | None
    globalRole: Literal[
        "Organization Admin", "Elevated Access", "Limited Access", "External Recruiter"
    ]
    isEnabled: bool
    updatedAt: str
    managerId: Identifier | None = None
    customFields: tuple[AshbyCustomFieldV1, ...] = ()

    @field_validator("managerId")
    @classmethod
    def present_manager_is_nonnull(cls, value: str | None) -> str:
        if value is None:
            raise ValueError("Ashby managerId cannot be explicitly null")
        return value


class AshbyJobV1(Contract):
    """Official unexpanded Job shape; custom fields and author stay provider metadata."""

    id: Identifier
    title: Text
    confidential: bool
    status: Literal["Draft", "Open", "Closed", "Archived"]
    employmentType: Literal["FullTime", "PartTime", "Intern", "Contract", "Temporary"]
    brandId: Identifier
    hiringTeam: tuple[AshbyHiringTeamRoleV1, ...]
    createdAt: datetime
    updatedAt: datetime
    locationId: Identifier | None = None
    departmentId: Identifier | None = None
    defaultInterviewPlanId: Identifier | None = None
    interviewPlanIds: tuple[Identifier, ...] = ()
    jobPostingIds: tuple[Identifier, ...] = ()
    customRequisitionId: str | None = None
    customFields: tuple[AshbyCustomFieldV1, ...] = ()
    author: AshbyJobAuthorV1 | None = None
    openedAt: datetime | None = None
    closedAt: datetime | None = None

    @field_validator("createdAt", "updatedAt", "openedAt", "closedAt")
    @classmethod
    def aware_timestamp(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("Ashby timestamp must carry a timezone")
        return value

    @model_validator(mode="after")
    def ordered_times(self) -> AshbyJobV1:
        if self.updatedAt < self.createdAt:
            raise ValueError("Ashby updated time precedes creation")
        return self


class AshbyJobsResponseV1(Contract):
    success: Literal[True]
    results: tuple[AshbyJobV1, ...]
    moreDataAvailable: bool
    nextCursor: Token | None = None
    syncToken: Token | None = None

    @model_validator(mode="after")
    def complete_pagination(self) -> AshbyJobsResponseV1:
        if self.moreDataAvailable and self.nextCursor is None:
            raise ValueError("Ashby continuation is missing")
        if not self.moreDataAvailable and (self.nextCursor is not None or self.syncToken is None):
            raise ValueError("Ashby terminal pagination is incomplete")
        ids = [job.id for job in self.results]
        if len(ids) != len(set(ids)):
            raise ValueError("Ashby page contains duplicate jobs")
        return self


class AshbyPositionV1(Contract):
    """Opaque position persisted by the shared acquisition state, not a visibility inventory."""

    cycle_id: Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]
    page_number: Annotated[int, Field(ge=0)] = 0
    cursor: Token | None = None
    sync_token: Token | None = None
    seen_cursor_digests: tuple[Digest, ...] = ()

    @model_validator(mode="after")
    def consistent_position(self) -> AshbyPositionV1:
        if (self.page_number == 0) != (self.cursor is None):
            raise ValueError("Ashby position requires an initial or continuation cursor")
        if len(self.seen_cursor_digests) != self.page_number:
            raise ValueError("Ashby cursor history does not match position")
        return self


class AshbyAcquiredPageV1(Contract):
    installation_generation: Annotated[int, Field(ge=1)]
    authority_digest: Digest
    position: AshbyPositionV1
    response: AshbyJobsResponseV1
    raw_response: bytes
    raw_digest: Digest


def _closed_json(raw: bytes) -> dict[str, Any]:
    def reject_constant(_: str) -> None:
        raise ValueError("non-JSON constant")

    def finite_float(rendered: str) -> float:
        value = float(rendered)
        if not math.isfinite(value):
            raise ValueError("nonfinite number")
        return value

    def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        value: dict[str, Any] = {}
        for key, child in items:
            if key in value:
                raise ValueError("duplicate field")
            value[key] = child
        return value

    try:
        value = json.loads(
            raw, object_pairs_hook=pairs, parse_constant=reject_constant, parse_float=finite_float
        )
        if not isinstance(value, dict):
            raise ValueError("object required")
        return value
    except (UnicodeError, ValueError) as error:
        raise AshbySchemaError("Ashby response is malformed JSON") from error


def decode_jobs_page(
    authority: AshbyAuthorityV1, position: AshbyPositionV1, raw: bytes
) -> AshbyAcquiredPageV1:
    if len(raw) > authority.max_response_bytes:
        raise AshbySchemaError("Ashby response exceeds byte bound")
    if position.page_number >= authority.max_pages:
        raise AshbyError("Ashby page bound reached; inventory remains incomplete")
    payload = _closed_json(raw)
    if type(payload.get("success")) is not bool:
        raise AshbySchemaError("Ashby success field must be a boolean")
    if payload.get("success") is False:
        codes: set[str] = set()
        error_info = payload.get("errorInfo")
        if isinstance(error_info, dict) and isinstance(error_info.get("code"), str):
            codes.add(error_info["code"])
        errors = payload.get("errors", [])
        if isinstance(errors, list):
            for item in errors:
                if isinstance(item, str):
                    codes.add(item)
                elif isinstance(item, dict) and isinstance(item.get("code"), str):
                    codes.add(item["code"])
        if codes & {
            "next_cursor_expired",
            "cursor_invalid",
            "invalid_next_cursor",
            "sync_token_expired",
            "sync_token_invalid",
            "incremental_sync_too_large",
        }:
            raise AshbyFullSyncRequired("Ashby requires a fresh full sync with both tokens cleared")
        raise AshbyError("Ashby API rejected the read; absence remains unknown")
    try:
        # JSON mode retains strict primitive validation while decoding timestamp/tuple wire values.
        response = AshbyJobsResponseV1.model_validate_json(raw, strict=True)
    except ValidationError as error:
        raise AshbySchemaError("Ashby jobs response is outside the supported schema") from error
    for job in payload["results"]:
        if any(
            field in job and job[field] is None
            for field in {"locationId", "departmentId", "defaultInterviewPlanId", "author"}
        ):
            raise AshbySchemaError("Ashby job identifiers cannot be explicitly null")
    if len(response.results) > authority.page_size:
        raise AshbySchemaError("Ashby response exceeds requested result bound")
    if response.moreDataAvailable:
        assert response.nextCursor is not None
        digest = hashlib.sha256(response.nextCursor.encode()).hexdigest()
        if response.nextCursor == position.cursor or digest in position.seen_cursor_digests:
            raise AshbySchemaError("Ashby repeated a continuation cursor")
        if response.syncToken is not None and response.syncToken != position.sync_token:
            raise AshbySchemaError("Ashby changed a sync token before the terminal page")
    return AshbyAcquiredPageV1(
        installation_generation=authority.installation_generation,
        authority_digest=authority_digest(authority),
        position=position,
        response=response,
        raw_response=raw,
        raw_digest=hashlib.sha256(raw).hexdigest(),
    )


class _NoRedirects(HTTPRedirectHandler):
    def redirect_request(
        self, req: Request, fp: Any, code: int, msg: str, headers: Any, newurl: str
    ) -> None:
        return None


class AshbyClientV1:
    """Only job.list is callable; fixed origin/version, no redirects or mutation methods."""

    def __init__(
        self,
        authority: AshbyAuthorityV1,
        load_credential: Callable[[str], SecretStr],
        *,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not authority.enabled:
            raise AshbyError("Ashby authority is disabled")
        self.authority = authority
        self._credential = load_credential(authority.credential_reference)
        value = self._credential.get_secret_value()
        if not value or ":" in value or any(character.isspace() for character in value):
            raise AshbyAuthenticationError("Ashby credential is invalid")
        self._sleep = sleep
        self._opener = build_opener(ProxyHandler({}), _NoRedirects())
        self._requests = 0

    def jobs_page(self, position: AshbyPositionV1) -> AshbyAcquiredPageV1:
        if position.page_number >= self.authority.max_pages:
            raise AshbyError("Ashby page bound reached; inventory remains incomplete")
        body: dict[str, Any] = {"limit": self.authority.page_size}
        if position.cursor is not None:
            body["cursor"] = position.cursor
        if position.sync_token is not None:
            body["syncToken"] = position.sync_token
        token = base64.b64encode((self._credential.get_secret_value() + ":").encode()).decode()
        request = Request(
            "https://api.ashbyhq.com/job.list",
            data=json.dumps(body, separators=(",", ":")).encode(),
            headers={
                "Authorization": f"Basic {token}",
                "Accept": "application/json",
                "Ashby-Version": self.authority.api_version,
                "Content-Type": "application/json",
            },
            method="POST",
        )
        for attempt in range(3):
            if self._requests >= self.authority.max_pages * 3:
                raise AshbyError("Ashby request budget exhausted")
            self._requests += 1
            try:
                with self._opener.open(request, timeout=20) as response:
                    if response.status != 200:
                        raise AshbyError("Ashby returned an unexpected HTTP status")
                    if response.headers.get("Ashby-Version") != self.authority.api_version:
                        raise AshbySchemaError(
                            "Ashby response API version does not match the request"
                        )
                    raw = response.read(self.authority.max_response_bytes + 1)
                return decode_jobs_page(self.authority, position, raw)
            except HTTPError as error:
                status = error.code
                retry_after = error.headers.get("Retry-After") if error.headers else None
                error.close()
                if status in {401, 403}:
                    raise AshbyAuthenticationError(
                        "Ashby authentication or read access denied"
                    ) from None
                if status not in {429, 500, 502, 503, 504}:
                    raise AshbyError("Ashby read failed; access or existence is unknown") from None
                delay = float(2**attempt)
                if retry_after is not None:
                    if not retry_after.isascii() or not retry_after.isdecimal():
                        raise AshbyRetryLater(
                            "Ashby requires external retry scheduling", retryable=False
                        ) from None
                    delay = max(delay, float(retry_after))
                    if delay > 60:
                        raise AshbyRetryLater(
                            "Ashby rate limit requires later scheduling", retryable=False
                        ) from None
                if attempt == 2:
                    raise AshbyRetryLater(
                        "Ashby retry bound exhausted", retry_after_seconds=delay
                    ) from None
                self._sleep(delay)
            except (URLError, TimeoutError, OSError):
                raise AshbyRetryLater(
                    "Ashby transport failed; retry the unchanged position"
                ) from None
        raise AssertionError("unreachable")


def next_position(page: AshbyAcquiredPageV1) -> AshbyPositionV1 | None:
    response = page.response
    if not response.moreDataAvailable:
        return None
    assert response.nextCursor is not None
    return AshbyPositionV1(
        cycle_id=page.position.cycle_id,
        page_number=page.position.page_number + 1,
        cursor=response.nextCursor,
        sync_token=page.position.sync_token,
        seen_cursor_digests=(
            *page.position.seen_cursor_digests,
            hashlib.sha256(response.nextCursor.encode()).hexdigest(),
        ),
    )


def capture_command(
    authority: AshbyAuthorityV1, page: AshbyAcquiredPageV1, *, captured_at: datetime
) -> RawCaptureCommandV3:
    if page != decode_jobs_page(authority, page.position, page.raw_response):
        raise AshbySchemaError("Ashby page differs from its exact bytes or authority")
    capture_id = ashby_capture_id_v1(authority, page.position)
    return RawCaptureCommandV3(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        capture_id=capture_id,
        captured_at=captured_at,
        ingress_kind="ashby_jobs_page",
        resource_kind="ashby_jobs",
        resource_id="jobs",
        stream_name="fyralis.v1.raw.ashby",
    )


def ashby_capture_id_v1(authority: AshbyAuthorityV1, position: AshbyPositionV1) -> str:
    """Derive one restart-stable page capture identity before provider I/O."""

    identity = authority_digest(authority) + position.model_dump_json()
    return hashlib.sha256(identity.encode()).hexdigest()[:32]


def capture_and_advance_ashby_page_v1(
    state: PostgresAcquisitionState,
    authority: AshbyAuthorityV1,
    lease: AcquisitionLeaseV1,
    page: AshbyAcquiredPageV1,
    *,
    captured_at: datetime,
    now: datetime,
    next_eligible_at: datetime,
    objects: RawObjectStore,
    broker: RawBroker,
) -> AcquisitionCaptureResultV1:
    if not authority.enabled:
        raise AshbyError("Ashby authority is disabled")
    installation = authority.acquisition_installation()
    command = capture_command(authority, page, captured_at=captured_at)
    current = state.cursor(installation, state.resource_for_lease(installation, lease, now=now))
    expected = page.position.model_dump_json()
    if current.cursor_value not in (expected, None) or (
        current.cursor_value is None and page.position.page_number != 0
    ):
        previous = state.capture_attempt(installation, command.capture_id)
        if previous.status != "complete":
            raise AshbyError("Ashby page does not match the persisted acquisition position")
    following = next_position(page)
    # On completion persist the sync token in an INITIAL next-cycle position. The shared
    # cycle_complete bit prevents it from being consumed before explicit reconciliation scheduling.
    if following is None:
        following = AshbyPositionV1(
            cycle_id=hashlib.sha256(
                (page.position.cycle_id + page.raw_digest).encode()
            ).hexdigest()[:32],
            sync_token=page.response.syncToken,
        )
    return capture_and_advance_raw_page_v3(
        state,
        installation,
        lease,
        command,
        page,
        cursor_after=following.model_dump_json(),
        cycle_complete=not page.response.moreDataAvailable,
        next_eligible_at=next_eligible_at,
        objects=objects,
        broker=broker,
        now=now,
    )


class AshbyJobControlV1(Contract):
    schema_version: Literal["ashby-job-control-v1"] = "ashby-job-control-v1"
    authority_digest: Digest
    capture_id: str
    raw_digest: Digest
    job_id: Identifier | None
    revision: datetime | None
    status: Literal["Draft", "Open", "Closed", "Archived"] | None
    disposition: Literal["custodied_job_metadata", "empty_page"]
    canonical_eligible: Literal[False] = False
    absence_proves_deletion: Literal[False] = False


def normalize_ashby_page_v1(
    authority: AshbyAuthorityV1, page: AshbyAcquiredPageV1, command: RawCaptureCommandV3
) -> tuple[NormalizationOutputV1, ...]:
    if command != capture_command(authority, page, captured_at=command.captured_at):
        raise AshbySchemaError("Ashby normalization command does not match captured authority")
    controls = [
        AshbyJobControlV1(
            authority_digest=page.authority_digest,
            capture_id=command.capture_id,
            raw_digest=page.raw_digest,
            job_id=job.id,
            revision=job.updatedAt,
            status=job.status,
            disposition="custodied_job_metadata",
        )
        for job in sorted(page.response.results, key=lambda job: job.id)
    ]
    if not controls:
        controls.append(
            AshbyJobControlV1(
                authority_digest=page.authority_digest,
                capture_id=command.capture_id,
                raw_digest=page.raw_digest,
                job_id=None,
                revision=None,
                status=None,
                disposition="empty_page",
            )
        )
    return tuple(
        NormalizationOutputV1(
            stream_name="fyralis.v1.control.ashby",
            kind=NormalizationOutputKindV1.CONTROL,
            message_key=hashlib.sha256(control.model_dump_json().encode()).hexdigest(),
            payload=control.model_dump_json().encode(),
        )
        for control in controls
    )


class AshbyRawNormalizerV1:
    """Credential-free exact replay from one trusted raw jobs-page position."""

    def __init__(
        self,
        authority: AshbyAuthorityV1,
        position: AshbyPositionV1,
        *,
        producer_versions: ProducerVersionsV1,
    ) -> None:
        self.authority = authority
        self.position = position
        self.producer_versions = producer_versions

    def __call__(
        self, message: RawCaptureMessage, raw_page: bytes, delivery: RawDeliveryV1
    ) -> tuple[NormalizationOutputV1, ...]:
        if not isinstance(message, RawCaptureMessageV3):
            raise AshbySchemaError("Ashby raw replay requires V3 custody")
        page = decode_jobs_page(self.authority, self.position, raw_page)
        expected = capture_command(self.authority, page, captured_at=message.captured_at)
        if (
            any(getattr(message, name) != value for name, value in expected.model_dump().items())
            or message.object_key != raw_object_key_v3(expected)
            or message.object_content_digest != page.raw_digest
            or message.object_content_length != len(raw_page)
        ):
            raise AshbySchemaError("Ashby raw normalization authority or position mismatch")
        if delivery.stream_name != message.stream_name:
            raise AshbySchemaError("Ashby raw delivery stream mismatch")
        if not page.response.results:
            return normalize_ashby_page_v1(self.authority, page, expected)
        return tuple(
            _job_snapshot_output(
                self.authority,
                job,
                message,
                delivery,
                producer_versions=self.producer_versions,
            )
            for job in sorted(page.response.results, key=lambda item: item.id)
        )


def _job_snapshot_output(
    authority: AshbyAuthorityV1,
    job: AshbyJobV1,
    message: RawCaptureMessageV3,
    delivery: RawDeliveryV1,
    *,
    producer_versions: ProducerVersionsV1,
) -> NormalizationOutputV1:
    if not authority.enabled:
        raise AshbyError("disabled Ashby authority cannot produce canonical candidates")
    revision_key = job.updatedAt.astimezone(UTC).isoformat(timespec="microseconds")
    trusted = TrustedSourceAuthorityV1(
        active=True,
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        source_type="ashby",
    )
    command = derive_evidence_append_command_assertion_v1(
        trusted,
        source_item_key=job.id,
        revision_key=revision_key,
    )
    content = json.dumps(
        {
            "confidential": job.confidential,
            "department_id": job.departmentId,
            "employment_type": job.employmentType,
            "location_id": job.locationId,
            "status": job.status,
            "title": job.title,
        },
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    envelope = NormalizedEnvelopeV1(
        EvidenceSnapshotEnvelopeV1(
            schema_version=1,
            record_kind=NormalizedRecordKindV1.EVIDENCE_SNAPSHOT,
            authority_assertion=AuthorityAssertionV1(
                tenant_id=authority.tenant_id,
                source_instance_id=authority.source_instance_id,
                connector_installation_id=authority.connector_installation_id,
                installation_generation=authority.installation_generation,
                source_type="ashby",
            ),
            raw_lineage=RawLineageV1(
                raw_object_key=message.object_key,
                raw_content_digest_algorithm="sha256",
                raw_content_digest=message.object_content_digest,
                raw_topic=delivery.stream_name,
                partition=delivery.partition,
                offset=delivery.offset,
                ingress_kind=message.ingress_kind,
                delivery_id=f"{delivery.stream_name}:{delivery.partition}:{delivery.offset}",
            ),
            producer_versions=producer_versions,
            command_domain=APPEND_COMMAND_DOMAIN_V1,
            command_id_assertion=str(command.command_id),
            normalized_at=message.captured_at,
            payload=EvidenceSnapshotPayloadV1(
                operation="upsert_snapshot",
                source_item_key=job.id,
                revision_key=revision_key,
                predecessor_revision_key=None,
                revision_order=_unix_microseconds(job.updatedAt),
                revision_capability=FULL_SNAPSHOT_TOTAL_ORDER_V1,
                kind=DOCUMENT_EVIDENCE_KIND_V1,
                content=content,
                source_created_at=job.createdAt,
                source_updated_at=job.updatedAt,
                author_locator=None if job.author is None else f"ashby:user:{job.author.id}",
                source_locator=f"ashby:job:{job.id}",
                access_assertion=AccessAssertionV1(
                    tenant_id=authority.tenant_id,
                    required_compartments=authority.required_compartments,
                ),
                attributes=(
                    ("ashby_authority_digest", authority_digest(authority)),
                    ("ashby_brand_id", job.brandId),
                    ("ashby_confidential", str(job.confidential).lower()),
                    ("ashby_organization_id", authority.organization_id),
                    ("ashby_status", job.status),
                ),
                primary_object_claim=SourceGroundedPrimaryObjectClaimV1(
                    claim_kind="source_grounded_primary_object",
                    relationship="document_is_ashby_job_record",
                    object_kind="document",
                    reference_namespace="ashby.job.id",
                    reference_value=job.id,
                ),
            ),
        )
    )
    payload = serialize_normalized_envelope_v1(envelope)
    return NormalizationOutputV1(
        stream_name="fyralis.v1.normalized.ashby",
        kind=NormalizationOutputKindV1.NORMALIZED_ENVELOPE,
        message_key=command.command_basis_digest,
        payload=payload,
    )


def _unix_microseconds(value: datetime) -> int:
    return int(value.astimezone(UTC).timestamp() * 1_000_000)


class AshbyCanaryReceiptV1(Contract):
    authority_digest: Digest
    custody: RawCustodyReceiptV3
    job_count: Annotated[int, Field(ge=0, le=100)]
    organization_verification: Literal["administrator_attested"] = "administrator_attested"
    provider_organization_identity_verified: Literal[False] = False
    inventory_complete: Literal[False] = False
    canonical_eligible: Literal[False] = False


def custody_ashby_canary_v1(
    authority: AshbyAuthorityV1,
    page: AshbyAcquiredPageV1,
    *,
    captured_at: datetime,
    objects: RawObjectStore,
    broker: RawBroker,
) -> AshbyCanaryReceiptV1:
    """Disabled-installation canary; returns a receipt, never activates the installation."""
    if authority.enabled or page.position.page_number != 0:
        raise AshbyError("Ashby canary requires a disabled installation and first page")
    command = capture_command(authority, page, captured_at=captured_at)
    receipt = capture_raw_page_v3(command, page, objects=objects, broker=broker)
    return AshbyCanaryReceiptV1(
        authority_digest=authority_digest(authority),
        custody=receipt,
        job_count=len(page.response.results),
    )


def read_ashby_canary_v1(
    authority: AshbyAuthorityV1,
    load_credential: Callable[[str], SecretStr],
    *,
    cycle_id: str,
    captured_at: datetime,
    objects: RawObjectStore,
    broker: RawBroker,
) -> AshbyCanaryReceiptV1:
    """Explicit one-page onboarding read while the persisted installation stays disabled."""
    if authority.enabled:
        raise AshbyError("Ashby onboarding canary requires a disabled installation")
    position = AshbyPositionV1(cycle_id=cycle_id)
    client = AshbyClientV1(authority.model_copy(update={"enabled": True}), load_credential)
    page = client.jobs_page(position)
    return custody_ashby_canary_v1(
        authority, page, captured_at=captured_at, objects=objects, broker=broker
    )


def activate_ashby_v1(
    authority: AshbyAuthorityV1, receipt: AshbyCanaryReceiptV1, *, operator_id: str
) -> AshbyAuthorityV1:
    """Explicit activation contract, pending deployment wiring and live qualification."""
    custody = receipt.custody
    if (
        authority.enabled
        or not operator_id.strip()
        or receipt.authority_digest != authority_digest(authority)
        or (
            custody.tenant_id,
            custody.source_instance_id,
            custody.connector_installation_id,
            custody.installation_generation,
            custody.resource_kind,
            custody.resource_id,
        )
        != (
            authority.tenant_id,
            authority.source_instance_id,
            authority.connector_installation_id,
            authority.installation_generation,
            "ashby_jobs",
            "jobs",
        )
    ):
        raise AshbyError("Ashby activation does not match the disabled authority and canary")
    return authority.model_copy(update={"enabled": True})


class AshbyWakeupPageV1(Contract):
    installation_generation: Annotated[int, Field(ge=1)]
    raw_response: bytes
    raw_digest: Digest


class AshbyWebhookControlV1(Contract):
    authority_digest: Digest
    raw_digest: Digest
    webhook_action_id: Identifier
    action: Literal["ping", "jobCreate", "jobUpdate"]
    disposition: Literal["endpoint_validation", "jobs_reconciliation_wakeup"]


def _ashby_webhook_event(
    raw: bytes,
) -> tuple[Literal["ping", "jobCreate", "jobUpdate"], str]:
    body = _closed_json(raw)
    if set(body) != {"webhookActionId", "action", "data"}:
        raise AshbySchemaError("Ashby webhook is outside the supported wakeup shape")
    action = body["action"]
    action_id = body["webhookActionId"]
    if action not in {"ping", "jobCreate", "jobUpdate"} or not isinstance(action_id, str):
        raise AshbySchemaError("Ashby webhook action is unsupported")
    try:
        uuid.UUID(action_id)
    except (ValueError, AttributeError) as error:
        raise AshbySchemaError("Ashby webhook action ID is invalid") from error
    data = body["data"]
    if action == "ping":
        if data != {"webhookActionType": "ping"}:
            raise AshbySchemaError("Ashby webhook ping is invalid")
    elif not isinstance(data, dict) or set(data) != {"job"} or not isinstance(data["job"], dict):
        raise AshbySchemaError("Ashby webhook job is missing")
    return action, action_id


def replay_ashby_webhook_wakeup_v1(
    authority: AshbyAuthorityV1, raw: bytes, *, expected_digest: str
) -> AshbyWebhookControlV1:
    digest = hashlib.sha256(raw).hexdigest()
    if digest != expected_digest:
        raise AshbySchemaError("Ashby webhook custody digest mismatch")
    action, action_id = _ashby_webhook_event(raw)
    return AshbyWebhookControlV1(
        authority_digest=authority_digest(authority),
        raw_digest=digest,
        webhook_action_id=action_id,
        action=action,
        disposition=("endpoint_validation" if action == "ping" else "jobs_reconciliation_wakeup"),
    )


def custody_ashby_webhook_wakeup_v1(
    authority: AshbyAuthorityV1,
    raw: bytes,
    *,
    signature: str,
    secret: SecretStr,
    captured_at: datetime,
    objects: RawObjectStore,
    broker: RawBroker,
) -> RawCustodyReceiptV3:
    """Authenticate/custody job wakeups; all content still comes from reconciled API reads.

    There is no timestamp/replay guarantee in the documented signature. Duplicate signed bodies
    are harmless wakeups; the receiver must rate-bound delivery and never apply webhook content.
    """
    if not authority.enabled or not secret.get_secret_value():
        raise AshbyError("Ashby webhook authority is disabled or unsigned")
    if len(raw) > authority.max_response_bytes:
        raise AshbySchemaError("Ashby webhook exceeds byte bound")
    expected = (
        "sha256=" + hmac.new(secret.get_secret_value().encode(), raw, hashlib.sha256).hexdigest()
    )
    if not hmac.compare_digest(signature.encode(), expected.encode()):
        raise AshbyAuthenticationError("Ashby webhook signature is invalid")
    _ashby_webhook_event(raw)
    # OverlayJob has a different schema from Job. Do not coerce it to a list response or apply
    # lifecycle. A verified envelope only requests a fresh bounded jobs reconciliation.
    page = AshbyWakeupPageV1(
        installation_generation=authority.installation_generation,
        raw_response=raw,
        raw_digest=hashlib.sha256(raw).hexdigest(),
    )
    command = RawCaptureCommandV3(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        capture_id=hashlib.sha256(
            (authority_digest(authority) + page.raw_digest + captured_at.isoformat()).encode()
        ).hexdigest()[:32],
        captured_at=captured_at,
        ingress_kind="ashby_webhook_wakeup",
        resource_kind="ashby_jobs",
        resource_id="jobs",
        stream_name="fyralis.v1.raw.ashby",
    )
    return capture_raw_page_v3(command, page, objects=objects, broker=broker)
