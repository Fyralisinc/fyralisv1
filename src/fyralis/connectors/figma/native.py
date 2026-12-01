"""Bounded Figma REST acquisition and access-fenced file snapshot normalization."""

from __future__ import annotations

import hashlib
import hmac
import json
import math
import unicodedata
from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Annotated, Any, Literal, cast
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from pydantic import AwareDatetime, Field, SecretStr, TypeAdapter, model_validator

from fyralis.connectors.http import (
    SourceHttpError,
    SourceHttpLimitsV1,
    SourceHttpUnavailable,
    validated_retry_after_seconds,
)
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

Text = Annotated[str, Field(min_length=1, max_length=512, pattern=r"\S")]
Key = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,128}$")]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
SecretReference = Annotated[str, Field(pattern=r"^secret://[^\s]{1,500}$")]
KEY = TypeAdapter(Key)
TIME = TypeAdapter(AwareDatetime)


class FigmaError(Exception):
    """Credential-free rejection, with no provider body or token in the message."""


class FigmaRetryLater(SourceHttpUnavailable, FigmaError):
    """Retry the unchanged resource/cycle using external bounded scheduling."""


class FigmaQuotaBlocked(FigmaError):
    """A valid long quota deadline requires explicit review, never an automatic retry."""

    def __init__(
        self,
        retry_after_seconds: int,
        *,
        plan_tier: str | None = None,
        rate_limit_type: str | None = None,
    ) -> None:
        # This bounds diagnostic metadata, not the unchanged 60-second retry policy.
        if type(retry_after_seconds) is not int or not 60 < retry_after_seconds <= 31 * 86400:
            raise ValueError("Figma quota deadline is outside its feedback bound")
        self.retry_after_seconds = retry_after_seconds
        self.plan_tier = (
            plan_tier if plan_tier in {"enterprise", "org", "pro", "starter", "student"} else None
        )
        self.rate_limit_type = rate_limit_type if rate_limit_type in {"low", "high"} else None
        super().__init__(
            "Figma provider quota blocked this read (HTTP 429). Wait at least "
            f"{retry_after_seconds} seconds from the response before explicit verification "
            "and review. This does not indicate an expired credential; re-pasting the same "
            "token does not restore quota. No automatic retry is scheduled."
        )


def _figma_retry_after(
    status: int,
    value: str | None,
    *,
    plan_tier: str | None = None,
    rate_limit_type: str | None = None,
) -> float:
    if status != 429 and value is None:
        return 0
    try:
        seconds = validated_retry_after_seconds(
            value,
            maximum=31 * 86400 if status == 429 else SourceHttpLimitsV1().max_retry_after_seconds,
        )
    except SourceHttpError:
        raise FigmaError("Figma Retry-After is invalid or exceeds the fixed bound") from None
    if seconds > SourceHttpLimitsV1().max_retry_after_seconds:
        raise FigmaQuotaBlocked(int(seconds), plan_tier=plan_tier, rate_limit_type=rate_limit_type)
    return seconds


class FigmaNormalizationRejected(FigmaError, ValueError):
    """Park one raw delivery whose trusted Figma replay context does not match."""


class FigmaAuthorityV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: Text
    installation_generation: Annotated[int, Field(ge=1)]
    organization_id: Text
    organization_attestation_reference: Text
    credential_reference: SecretReference
    token_kind: Literal["plan_access_token", "personal_access_token"]
    credential_expires_on: date
    enabled: bool = False
    file_keys: Annotated[tuple[Key, ...], Field(max_length=100)] = ()
    # Figma now calls projects folders. Selection is DIRECT children only, no recursion.
    project_ids: Annotated[tuple[Key, ...], Field(max_length=100)] = ()
    selected_scopes: tuple[Literal["file_content:read", "folders:read"], ...]
    required_compartments: Annotated[frozenset[Text], Field(min_length=1)]
    max_requests: Annotated[int, Field(ge=1, le=500)] = 100
    max_response_bytes: Annotated[int, Field(ge=1024, le=33_554_432)] = 4_194_304
    max_items: Annotated[int, Field(ge=1, le=100_000)] = 10_000
    webhook_ids: Annotated[tuple[Key, ...], Field(max_length=100)] = ()
    webhook_passcode_reference: SecretReference | None = None

    @model_validator(mode="after")
    def selected_authority(self) -> FigmaAuthorityV1:
        if not self.file_keys and not self.project_ids:
            raise ValueError("Select at least one Figma file or project")
        for values in (self.file_keys, self.project_ids, self.webhook_ids):
            if len(values) != len(set(values)):
                raise ValueError("Figma roots and webhook identities must be unique")
        expected = (
            ("file_content:read", "folders:read") if self.project_ids else ("file_content:read",)
        )
        if self.selected_scopes != expected:
            raise ValueError("Figma requires exactly the selected granular read scopes")
        if bool(self.webhook_ids) != bool(self.webhook_passcode_reference):
            raise ValueError("Figma webhook IDs and passcode reference must be configured together")
        if self.webhook_ids and len(self.webhook_ids) != len(self.file_keys) + len(
            self.project_ids
        ):
            raise ValueError("Figma requires one webhook identity per selected root")
        return self

    def acquisition_installation(self) -> AcquisitionInstallationV1:
        return AcquisitionInstallationV1(
            tenant_id=self.tenant_id,
            source_instance_id=self.source_instance_id,
            connector_installation_id=self.connector_installation_id,
            installation_generation=self.installation_generation,
            source_type="figma",
            authority_digest=authority_digest(self),
            credential_reference=self.credential_reference,
            enabled=self.enabled,
        )


def authority_digest(authority: FigmaAuthorityV1) -> str:
    payload = authority.model_dump(mode="json", exclude={"enabled"})
    payload["required_compartments"] = sorted(authority.required_compartments)
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def trusted_figma_authority_v1(
    authority: FigmaAuthorityV1,
    *,
    accepted_file_keys: tuple[str, ...],
) -> TrustedBoundedSourceAuthorityV1:
    if not accepted_file_keys:
        raise ValueError("Figma canonical authority requires accepted file keys")
    return TrustedBoundedSourceAuthorityV1(
        installation=TrustedSourceAuthorityV1(
            active=authority.enabled,
            tenant_id=authority.tenant_id,
            source_instance_id=authority.source_instance_id,
            connector_installation_id=authority.connector_installation_id,
            installation_generation=authority.installation_generation,
            source_type="figma",
        ),
        authority_digest=authority_digest(authority),
        required_compartments=authority.required_compartments,
        allowed_primary_references=accepted_file_keys,
        scope_attributes=(("figma_organization_id", authority.organization_id),),
    )


class FigmaReadV1(Contract):
    kind: Literal["file", "project"]
    resource_id: Key
    cycle_id: Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]


class FigmaPageV1(Contract):
    installation_generation: Annotated[int, Field(ge=1)]
    authority_digest: Digest
    read: FigmaReadV1
    raw_response: bytes
    raw_digest: Digest
    file_keys: tuple[Key, ...]
    revision: str | None = None


def _json(raw: bytes, maximum: int) -> dict[str, Any]:
    def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in items:
            if key in result:
                raise ValueError("duplicate JSON property")
            result[key] = value
        return result

    def number(value: str) -> float:
        parsed = float(value)
        if not math.isfinite(parsed):
            raise ValueError("nonfinite JSON value")
        return parsed

    def constant(_: str) -> None:
        raise ValueError("non-JSON constant")

    try:
        if len(raw) > maximum:
            raise ValueError("byte bound")
        value = json.loads(
            raw, object_pairs_hook=pairs, parse_float=number, parse_constant=constant
        )
        if not isinstance(value, dict):
            raise ValueError("object required")
        return value
    except (ValueError, UnicodeError, RecursionError):
        raise FigmaError("Figma response malformed or exceeds byte bound") from None


def _authorize_read(
    authority: FigmaAuthorityV1,
    read: FigmaReadV1,
    project_inventory: FigmaPageV1 | None,
) -> None:
    if read.kind == "project":
        if read.resource_id not in authority.project_ids:
            raise FigmaError("Select this project in a new disabled authority generation")
    elif read.resource_id not in authority.file_keys:
        if project_inventory is None or project_inventory.read.kind != "project":
            raise FigmaError("Select this file or supply a selected project inventory")
        checked = decode_page(authority, project_inventory.read, project_inventory.raw_response)
        if (
            checked != project_inventory
            or checked.read.cycle_id != read.cycle_id
            or read.resource_id not in checked.file_keys
        ):
            raise FigmaError("File is outside the selected current-cycle project inventory")


def decode_page(
    authority: FigmaAuthorityV1,
    read: FigmaReadV1,
    raw: bytes,
    *,
    project_inventory: FigmaPageV1 | None = None,
) -> FigmaPageV1:
    _authorize_read(authority, read, project_inventory)
    payload = _json(raw, authority.max_response_bytes)
    try:
        if read.kind == "project":
            # Exact documented v2 folder-files response: no cursor or pagination exists.
            if set(payload) != {"name", "files"} or not isinstance(payload["name"], str):
                raise ValueError("folder schema")
            files = payload["files"]
            if not isinstance(files, list) or len(files) > authority.max_items:
                raise ValueError("file bound")
            keys: set[str] = set()
            for item in files:
                if not isinstance(item, dict) or not {"key", "name", "last_modified"} <= set(item):
                    raise ValueError("file descriptor")
                if set(item) - {"key", "name", "last_modified", "thumbnail_url"}:
                    raise ValueError("unexpected branch or pagination")
                if not isinstance(item["name"], str):
                    raise ValueError("file name")
                if "thumbnail_url" in item and not isinstance(item["thumbnail_url"], str):
                    raise ValueError("thumbnail")
                TIME.validate_python(item["last_modified"])
                keys.add(KEY.validate_python(item["key"], strict=True))
            file_keys = tuple(sorted(keys))
            revision = None
        else:
            # Keep the full evolving node JSON opaque; validate only the official semantic core.
            if not isinstance(payload.get("name"), str):
                raise ValueError("file name")
            revision = payload.get("version")
            if not isinstance(revision, str) or not revision:
                raise ValueError("version")
            TIME.validate_python(payload["lastModified"])
            document = payload["document"]
            if not isinstance(document, dict) or document.get("type") != "DOCUMENT":
                raise ValueError("document root")
            pending = [document]
            seen: set[str] = set()
            while pending:
                node = pending.pop()
                if not isinstance(node, dict) or not isinstance(node.get("id"), str):
                    raise ValueError("node identity")
                if node["id"] in seen or not isinstance(node.get("type"), str):
                    raise ValueError("duplicate node identity")
                seen.add(node["id"])
                children = node.get("children", [])
                if not isinstance(children, list) or len(seen) + len(pending) + len(children) > (
                    authority.max_items
                ):
                    raise ValueError("node bound")
                pending.extend(children)
            if "err" in payload or "error" in payload:
                raise ValueError("provider error")
            file_keys = (read.resource_id,)
    except (ValueError, KeyError, TypeError):
        raise FigmaError("Figma response outside supported schema or item bound") from None
    return FigmaPageV1(
        installation_generation=authority.installation_generation,
        authority_digest=authority_digest(authority),
        read=read,
        raw_response=raw,
        raw_digest=hashlib.sha256(raw).hexdigest(),
        file_keys=file_keys,
        revision=revision,
    )


class _NoRedirects(HTTPRedirectHandler):
    def redirect_request(
        self, req: Request, fp: Any, code: int, msg: str, headers: Any, newurl: str
    ) -> None:
        return None


class FigmaDiscoveredFolderV1(Contract):
    folder_id: Key
    name: Text
    parent_folder_id: Key | None = None


class FigmaFolderDiscoveryV1(Contract):
    folders: tuple[FigmaDiscoveredFolderV1, ...]


class FigmaWebhookSubscriptionV1(Contract):
    webhook_id: Key
    context: Literal["file", "project"]
    context_id: Key
    event_type: Literal["FILE_UPDATE"] = "FILE_UPDATE"
    endpoint: Text
    status: Literal["ACTIVE", "PAUSED"]
    description: Text


def _figma_webhook_id(value: Any) -> str:
    if type(value) is int:
        if value <= 0 or len(str(value)) > 30:
            raise ValueError("webhook ID")
        value = str(value)
    elif (
        type(value) is not str
        or not value.isascii()
        or not value.isdecimal()
        or value.startswith("0")
        or len(value) > 30
    ):
        raise ValueError("webhook ID")
    return KEY.validate_python(value, strict=True)


class FigmaWebhookClientV1:
    """Bounded Webhooks V2 owner used only for reviewed selected contexts."""

    def __init__(self, token: SecretStr, *, max_requests: int = 300) -> None:
        secret = token.get_secret_value()
        if not secret or any(char.isspace() for char in secret) or not secret.isascii():
            raise FigmaError("Figma credential invalid; replace the referenced token")
        if not 1 <= max_requests <= 500:
            raise FigmaError("Figma webhook request bound is invalid")
        self._secret = secret
        self._maximum = max_requests
        self._requests = 0
        self._opener = build_opener(ProxyHandler({}), _NoRedirects())

    def ensure_paused(
        self,
        authority: FigmaAuthorityV1,
        *,
        endpoint: str,
        passcode: SecretStr,
    ) -> tuple[FigmaWebhookSubscriptionV1, ...]:
        if authority.enabled or authority.webhook_ids:
            raise FigmaError("Figma webhook preparation requires unbound disabled authority")
        if not endpoint.startswith("https://") or len(endpoint) > 2048:
            raise FigmaError("Figma webhook endpoint must be bounded HTTPS")
        secret = passcode.get_secret_value()
        if not 16 <= len(secret) <= 100 or not secret.isascii():
            raise FigmaError("Figma webhook passcode is invalid")
        contexts: tuple[tuple[Literal["file", "project"], str], ...] = tuple(
            [("file", item) for item in authority.file_keys]
            + [("project", item) for item in authority.project_ids]
        )
        return tuple(
            self._ensure_one(
                authority,
                context=context,
                context_id=context_id,
                endpoint=endpoint,
                passcode=secret,
            )
            for context, context_id in contexts
        )

    def activate(self, authority: FigmaAuthorityV1, *, endpoint: str) -> None:
        if authority.enabled or not authority.webhook_ids:
            raise FigmaError("Figma webhook activation requires prepared disabled authority")
        if not endpoint.startswith("https://") or len(endpoint) > 2048:
            raise FigmaError("Figma webhook endpoint must be bounded HTTPS")
        contexts: tuple[tuple[Literal["file", "project"], str], ...] = tuple(
            [("file", item) for item in authority.file_keys]
            + [("project", item) for item in authority.project_ids]
        )
        description = (
            f"Fyralis {authority.connector_installation_id} generation "
            f"{authority.installation_generation}"
        )
        for webhook_id, (context, context_id) in zip(authority.webhook_ids, contexts, strict=True):
            payload = self._request(
                f"/v2/webhooks/{webhook_id}", method="PUT", body={"status": "ACTIVE"}
            )
            subscription = self._subscription(payload)
            if (
                subscription.webhook_id != webhook_id
                or subscription.context != context
                or subscription.context_id != context_id
                or subscription.event_type != "FILE_UPDATE"
                or subscription.endpoint != endpoint
                or subscription.status != "ACTIVE"
                or subscription.description != description
            ):
                raise FigmaError("Figma webhook activation returned changed authority")

    def delete(self, authority: FigmaAuthorityV1, *, endpoint: str) -> None:
        if not authority.webhook_ids or authority.webhook_passcode_reference is None:
            raise FigmaError("Figma webhook deletion requires bound authority")
        if not endpoint.startswith("https://") or len(endpoint) > 2048:
            raise FigmaError("Figma webhook endpoint must be bounded HTTPS")
        contexts: tuple[tuple[Literal["file", "project"], str], ...] = tuple(
            [("file", item) for item in authority.file_keys]
            + [("project", item) for item in authority.project_ids]
        )
        description = (
            f"Fyralis {authority.connector_installation_id} generation "
            f"{authority.installation_generation}"
        )
        for webhook_id, (context, context_id) in zip(authority.webhook_ids, contexts, strict=True):
            payload = self._request(
                f"/v2/webhooks/{webhook_id}",
                method="DELETE",
                missing_ok=True,
            )
            if not payload:
                continue
            deleted = self._subscription(payload)
            if (
                deleted.webhook_id != webhook_id
                or deleted.context != context
                or deleted.context_id != context_id
                or deleted.endpoint != endpoint
                or deleted.description != description
            ):
                raise FigmaError("Figma webhook deletion returned changed authority")

    def _ensure_one(
        self,
        authority: FigmaAuthorityV1,
        *,
        context: Literal["file", "project"],
        context_id: str,
        endpoint: str,
        passcode: str,
    ) -> FigmaWebhookSubscriptionV1:
        description = (
            f"Fyralis {authority.connector_installation_id} generation "
            f"{authority.installation_generation}"
        )
        query = urlencode({"context": context, "context_id": context_id})
        listed = self._request(f"/v2/webhooks?{query}", method="GET")
        values = listed.get("webhooks")
        if not isinstance(values, list) or len(values) > 20:
            raise FigmaError("Figma webhook inventory is malformed or exceeds its bound")
        owned = tuple(
            raw
            for raw in values
            if isinstance(raw, dict)
            and raw.get("context_id") == context_id
            and raw.get("endpoint") == endpoint
            and raw.get("description") == description
        )
        matches = tuple(self._subscription(raw) for raw in owned)
        if len(matches) > 1:
            raise FigmaError("Figma webhook inventory contains duplicate Fyralis authority")
        if matches:
            return matches[0]
        created = self._subscription(
            self._request(
                "/v2/webhooks",
                method="POST",
                body={
                    "event_type": "FILE_UPDATE",
                    "context": context,
                    "context_id": context_id,
                    "endpoint": endpoint,
                    "passcode": passcode,
                    "status": "PAUSED",
                    "description": description,
                },
            )
        )
        if (
            created.context != context
            or created.context_id != context_id
            or created.endpoint != endpoint
            or created.status != "PAUSED"
            or created.description != description
        ):
            raise FigmaError("Figma webhook creation returned changed authority")
        return created

    def _request(
        self,
        path: str,
        *,
        method: Literal["DELETE", "GET", "POST", "PUT"],
        body: dict[str, str] | None = None,
        missing_ok: bool = False,
    ) -> dict[str, Any]:
        if self._requests >= self._maximum:
            raise FigmaError("Figma webhook request budget exhausted")
        raw_body = None if body is None else json.dumps(body, separators=(",", ":")).encode()
        request = Request(
            "https://api.figma.com" + path,
            data=raw_body,
            headers={
                "X-Figma-Token": self._secret,
                "Accept": "application/json",
                **({"Content-Type": "application/json"} if raw_body is not None else {}),
            },
            method=method,
        )
        self._requests += 1
        try:
            with self._opener.open(request, timeout=20) as response:
                if response.status not in ({200} if method != "POST" else {200, 201}):
                    raise FigmaError("Figma webhook API returned an unexpected status")
                return _json(response.read(1_048_577), 1_048_576)
        except HTTPError as error:
            status = error.code
            retry_after = error.headers.get("Retry-After") if error.headers is not None else None
            plan_tier = (
                error.headers.get("X-Figma-Plan-Tier") if error.headers is not None else None
            )
            rate_limit_type = (
                error.headers.get("X-Figma-Rate-Limit-Type") if error.headers is not None else None
            )
            error.close()
            if status in {401, 403}:
                raise FigmaError(
                    "Figma token lacks webhooks:read/webhooks:write or context authority"
                ) from None
            if status == 429 or status >= 500:
                raise FigmaRetryLater(
                    "Figma webhook API must retry later",
                    retry_after_seconds=_figma_retry_after(
                        status, retry_after, plan_tier=plan_tier, rate_limit_type=rate_limit_type
                    ),
                ) from None
            if status == 404 and missing_ok:
                return {}
            raise FigmaError("Figma webhook API rejected the reviewed configuration") from None
        except (URLError, OSError, TimeoutError):
            raise FigmaRetryLater("Figma webhook API transport failed") from None

    @staticmethod
    def _subscription(value: Any) -> FigmaWebhookSubscriptionV1:
        if not isinstance(value, dict):
            raise FigmaError("Figma webhook response is malformed")
        try:
            context = str(value["context"]).lower()
            if context not in {"file", "project"}:
                raise ValueError("context")
            return FigmaWebhookSubscriptionV1(
                webhook_id=_figma_webhook_id(value["id"]),
                context=cast(Literal["file", "project"], context),
                context_id=KEY.validate_python(value["context_id"], strict=True),
                event_type=value["event_type"],
                endpoint=value["endpoint"],
                status=value["status"],
                description=value["description"],
            )
        except (KeyError, TypeError, ValueError):
            raise FigmaError("Figma webhook response is malformed") from None


def discover_figma_folders_v1(
    token: SecretStr,
    *,
    team_ids: tuple[str, ...],
    folder_ids: tuple[str, ...],
    max_requests: int = 100,
    max_response_bytes: int = 1_048_576,
    max_items: int = 10_000,
) -> FigmaFolderDiscoveryV1:
    """Discover current team/folder descendants for explicit onboarding review."""
    secret = token.get_secret_value()
    if not secret or any(char.isspace() for char in secret) or not secret.isascii():
        raise FigmaError("Figma credential invalid; replace the referenced token")
    if not team_ids and not folder_ids:
        return FigmaFolderDiscoveryV1(folders=())
    if not 1 <= max_requests <= 500 or not 1 <= max_items <= 100_000:
        raise FigmaError("Figma discovery bounds are invalid")
    opener = build_opener(ProxyHandler({}), _NoRedirects())
    requests = 0

    def get(path: str) -> dict[str, Any]:
        nonlocal requests
        if requests >= max_requests:
            raise FigmaError("Figma folder discovery exceeded its request bound")
        request = Request(
            "https://api.figma.com" + path,
            headers={"X-Figma-Token": secret, "Accept": "application/json"},
            method="GET",
        )
        requests += 1
        try:
            with opener.open(request, timeout=20) as response:
                if response.status != 200:
                    raise FigmaError("Figma returned an unexpected HTTP status")
                return _json(response.read(max_response_bytes + 1), max_response_bytes)
        except HTTPError as error:
            status = error.code
            retry_after = error.headers.get("Retry-After") if error.headers is not None else None
            plan_tier = (
                error.headers.get("X-Figma-Plan-Tier") if error.headers is not None else None
            )
            rate_limit_type = (
                error.headers.get("X-Figma-Rate-Limit-Type") if error.headers is not None else None
            )
            error.close()
            if status in {401, 403}:
                raise FigmaError(
                    "Figma token expired, lacks folders:read, or cannot access this root"
                ) from None
            if status == 429 or status >= 500:
                raise FigmaRetryLater(
                    "Figma folder discovery must retry later",
                    retry_after_seconds=_figma_retry_after(
                        status, retry_after, plan_tier=plan_tier, rate_limit_type=rate_limit_type
                    ),
                ) from None
            raise FigmaError("Figma folder root is unavailable") from None
        except (URLError, OSError, TimeoutError):
            raise FigmaRetryLater("Figma folder discovery transport failed") from None

    discovered: dict[str, FigmaDiscoveredFolderV1] = {}
    pending: list[str] = []

    def accept(item: Any, *, expected_parent: str | None) -> None:
        if not isinstance(item, dict) or not {"id", "name", "parent_folder_id"} <= set(item):
            raise FigmaError("Figma folder discovery returned an unsupported schema")
        if set(item) - {
            "id",
            "name",
            "parent_folder_id",
            "sharing_audience_control",
            "created_at",
        }:
            raise FigmaError("Figma folder discovery returned an unsupported schema")
        folder_id = KEY.validate_python(item["id"], strict=True)
        name = item["name"]
        parent = item["parent_folder_id"]
        if not isinstance(name, str) or not name.strip() or parent != expected_parent:
            raise FigmaError("Figma folder discovery returned inconsistent authority")
        candidate = FigmaDiscoveredFolderV1(
            folder_id=folder_id,
            name=name,
            parent_folder_id=parent,
        )
        previous = discovered.get(folder_id)
        if previous is not None and previous != candidate:
            raise FigmaError("Figma folder identity changed during discovery")
        if previous is None:
            if len(discovered) >= max_items:
                raise FigmaError("Figma folder discovery exceeded its item bound")
            discovered[folder_id] = candidate
            pending.append(folder_id)

    for team_id in sorted(set(team_ids)):
        payload = get(f"/v2/teams/{KEY.validate_python(team_id, strict=True)}/folders")
        if set(payload) != {"name", "folders"} or not isinstance(payload["name"], str):
            raise FigmaError("Figma team folder discovery returned an unsupported schema")
        if not isinstance(payload["folders"], list):
            raise FigmaError("Figma team folder discovery returned an unsupported schema")
        for item in payload["folders"]:
            accept(item, expected_parent=None)

    for folder_id in sorted(set(folder_ids)):
        checked = KEY.validate_python(folder_id, strict=True)
        payload = get(f"/v2/folders/{checked}/folders")
        if set(payload) != {"name", "folders"} or not isinstance(payload["name"], str):
            raise FigmaError("Figma folder discovery returned an unsupported schema")
        if checked not in discovered:
            if len(discovered) >= max_items:
                raise FigmaError("Figma folder discovery exceeded its item bound")
            discovered[checked] = FigmaDiscoveredFolderV1(
                folder_id=checked,
                name=payload["name"],
            )
            pending.append(checked)
        if not isinstance(payload["folders"], list):
            raise FigmaError("Figma folder discovery returned an unsupported schema")
        for item in payload["folders"]:
            accept(item, expected_parent=checked)

    expanded = set(folder_ids)
    while pending:
        folder_id = pending.pop(0)
        if folder_id in expanded:
            continue
        expanded.add(folder_id)
        payload = get(f"/v2/folders/{folder_id}/folders")
        if set(payload) != {"name", "folders"} or not isinstance(payload["folders"], list):
            raise FigmaError("Figma folder discovery returned an unsupported schema")
        if payload["name"] != discovered[folder_id].name:
            raise FigmaError("Figma folder identity changed during discovery")
        for item in payload["folders"]:
            accept(item, expected_parent=folder_id)

    return FigmaFolderDiscoveryV1(
        folders=tuple(sorted(discovered.values(), key=lambda item: item.folder_id))
    )


class FigmaClientV1:
    """Plan/PAT native core. Every physical request consumes one fixed-session budget."""

    def __init__(
        self, authority: FigmaAuthorityV1, load_credential: Callable[[str], SecretStr]
    ) -> None:
        if not authority.enabled:
            raise FigmaError("Figma installation disabled")
        if authority.credential_expires_on <= datetime.now(UTC).date():
            raise FigmaError("Figma token expired; rotate it before acquisition resumes")
        self.authority = authority
        self._token = load_credential(authority.credential_reference)
        token = self._token.get_secret_value()
        if not token or any(char.isspace() for char in token) or not token.isascii():
            raise FigmaError("Figma credential invalid; replace the referenced token")
        self._opener = build_opener(ProxyHandler({}), _NoRedirects())
        self._requests = 0

    def read(
        self,
        read: FigmaReadV1,
        *,
        project_inventory: FigmaPageV1 | None = None,
        inventory_custody: RawCustodyReceiptV3 | None = None,
    ) -> FigmaPageV1:
        _authorize_read(self.authority, read, project_inventory)
        if read.kind == "file" and read.resource_id not in self.authority.file_keys:
            if project_inventory is None or inventory_custody is None:
                raise FigmaError("Project discovery must be custodied before file reads")
            verify_custody(self.authority, project_inventory, inventory_custody)
        if self._requests >= self.authority.max_requests:
            raise FigmaError("Figma request budget exhausted; resume a later bounded session")
        path = (
            f"/v1/files/{read.resource_id}"
            if read.kind == "file"
            else f"/v2/folders/{read.resource_id}/files"
        )
        request = Request(
            "https://api.figma.com" + path,
            headers={
                "X-Figma-Token": self._token.get_secret_value(),
                "Accept": "application/json",
            },
            method="GET",
        )
        self._requests += 1
        try:
            with self._opener.open(request, timeout=20) as response:
                if response.status != 200:
                    raise FigmaError("Figma returned an unexpected HTTP status")
                raw = response.read(self.authority.max_response_bytes + 1)
        except HTTPError as error:
            status = error.code
            retry_after = error.headers.get("Retry-After") if error.headers is not None else None
            plan_tier = (
                error.headers.get("X-Figma-Plan-Tier") if error.headers is not None else None
            )
            rate_limit_type = (
                error.headers.get("X-Figma-Rate-Limit-Type") if error.headers is not None else None
            )
            error.close()
            if status in {401, 403}:
                raise FigmaError(
                    "Figma token expired or access denied; replace token or narrow scope"
                ) from None
            if status == 429 or status >= 500:
                raise FigmaRetryLater(
                    "Figma retry required; keep checkpoint unchanged",
                    retry_after_seconds=_figma_retry_after(
                        status, retry_after, plan_tier=plan_tier, rate_limit_type=rate_limit_type
                    ),
                ) from None
            raise FigmaError(
                "Figma read failed; absence proves neither deletion nor revocation"
            ) from None
        except (URLError, OSError, TimeoutError):
            raise FigmaRetryLater("Figma transport failed; keep checkpoint unchanged") from None
        return decode_page(self.authority, read, raw, project_inventory=project_inventory)


def capture_command(
    authority: FigmaAuthorityV1,
    page: FigmaPageV1,
    *,
    captured_at: datetime,
    project_inventory: FigmaPageV1 | None = None,
) -> RawCaptureCommandV3:
    if page != decode_page(
        authority, page.read, page.raw_response, project_inventory=project_inventory
    ):
        raise FigmaError("Figma page differs from its exact raw bytes or authority")
    capture_id = figma_capture_id_v1(authority, page.read)
    return RawCaptureCommandV3(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        capture_id=capture_id,
        captured_at=captured_at,
        ingress_kind="figma_rest",
        resource_kind=f"figma_{page.read.kind}",
        resource_id=page.read.resource_id,
        stream_name="fyralis.v1.raw.figma",
    )


def figma_capture_id_v1(authority: FigmaAuthorityV1, read: FigmaReadV1) -> str:
    """Derive one restart-stable capture identity before performing provider I/O."""

    identity = authority_digest(authority) + read.model_dump_json()
    return hashlib.sha256(identity.encode()).hexdigest()[:32]


def verify_custody(
    authority: FigmaAuthorityV1,
    page: FigmaPageV1,
    receipt: RawCustodyReceiptV3,
) -> None:
    command = capture_command(authority, page, captured_at=receipt.captured_at)
    if (
        receipt.capture_id != command.capture_id
        or receipt.page_digest != page.raw_digest
        or receipt.tenant_id != authority.tenant_id
        or receipt.source_instance_id != authority.source_instance_id
        or receipt.connector_installation_id != authority.connector_installation_id
        or receipt.installation_generation != authority.installation_generation
        or receipt.resource_id != page.read.resource_id
        or receipt.resource_kind != command.resource_kind
    ):
        raise FigmaError("Figma custody does not match selected authority and exact page")


def capture_and_advance_figma_page_v1(
    state: PostgresAcquisitionState,
    authority: FigmaAuthorityV1,
    lease: AcquisitionLeaseV1,
    page: FigmaPageV1,
    *,
    captured_at: datetime,
    now: datetime,
    next_eligible_at: datetime,
    objects: RawObjectStore,
    broker: RawBroker,
    project_inventory: FigmaPageV1 | None = None,
) -> AcquisitionCaptureResultV1:
    if not authority.enabled:
        raise FigmaError("Figma installation disabled")
    installation = authority.acquisition_installation()
    resource = state.resource_for_lease(installation, lease, now=now)
    if resource.resource_id != page.read.resource_id:
        raise FigmaError("Figma lease does not match the selected resource")
    command = capture_command(
        authority, page, captured_at=captured_at, project_inventory=project_inventory
    )
    return capture_and_advance_raw_page_v3(
        state,
        installation,
        lease,
        command,
        page,
        cursor_after=page.read.model_dump_json(),
        cycle_complete=True,
        next_eligible_at=next_eligible_at,
        objects=objects,
        broker=broker,
        now=now,
    )


class FigmaControlV1(Contract):
    schema_version: Literal["figma-native-control-v1"] = "figma-native-control-v1"
    authority_digest: Digest
    capture_id: Text
    raw_digest: Digest
    kind: Literal["file", "project"]
    resource_id: Key
    file_keys: tuple[Key, ...]
    revision: str | None
    required_compartments: frozenset[Text]
    canonical_eligible: Literal[False] = False
    workspace_complete: Literal[False] = False
    absence_proves_deletion: Literal[False] = False
    acl_verified: Literal[False] = False
    pagination: Literal["not_exposed_by_selected_endpoints"] = "not_exposed_by_selected_endpoints"


def normalize_figma_page_v1(
    authority: FigmaAuthorityV1,
    page: FigmaPageV1,
    command: RawCaptureCommandV3,
    *,
    project_inventory: FigmaPageV1 | None = None,
) -> NormalizationOutputV1:
    if command != capture_command(
        authority, page, captured_at=command.captured_at, project_inventory=project_inventory
    ):
        raise FigmaError("Figma normalization command escaped captured authority")
    control = FigmaControlV1(
        authority_digest=page.authority_digest,
        capture_id=command.capture_id,
        raw_digest=page.raw_digest,
        kind=page.read.kind,
        resource_id=page.read.resource_id,
        file_keys=page.file_keys,
        revision=page.revision,
        required_compartments=authority.required_compartments,
    )
    rendered = control.model_dump(mode="json")
    rendered["required_compartments"] = sorted(control.required_compartments)
    payload = json.dumps(rendered, sort_keys=True, separators=(",", ":")).encode()
    return NormalizationOutputV1(
        stream_name="fyralis.v1.control.figma",
        kind=NormalizationOutputKindV1.CONTROL,
        message_key=hashlib.sha256(payload).hexdigest(),
        payload=payload,
    )


class FigmaRawNormalizerV1:
    """Trusted replay binding for one exact Figma read and authority generation."""

    def __init__(
        self,
        authority: FigmaAuthorityV1,
        read: FigmaReadV1,
        *,
        producer_versions: ProducerVersionsV1,
        project_inventory: FigmaPageV1 | None = None,
        inventory_custody: RawCustodyReceiptV3 | None = None,
    ) -> None:
        if not authority.enabled:
            raise FigmaError("Figma raw normalization requires active authority")
        _authorize_read(authority, read, project_inventory)
        if read.kind == "file" and read.resource_id not in authority.file_keys:
            if project_inventory is None or inventory_custody is None:
                raise FigmaError("Figma discovered-file replay requires exact inventory custody")
            verify_custody(authority, project_inventory, inventory_custody)
        self.authority = authority
        self.read = read
        self.producer_versions = producer_versions
        self.project_inventory = project_inventory

    def __call__(
        self,
        message: RawCaptureMessage,
        raw_page: bytes,
        delivery: RawDeliveryV1,
    ) -> tuple[NormalizationOutputV1, ...]:
        if not isinstance(message, RawCaptureMessageV3):
            raise FigmaNormalizationRejected(
                "Figma raw normalization authority or replay context mismatch"
            )
        try:
            page = decode_page(
                self.authority,
                self.read,
                raw_page,
                project_inventory=self.project_inventory,
            )
        except FigmaError as error:
            raise FigmaNormalizationRejected("Figma raw normalization rejected") from error
        expected = capture_command(
            self.authority,
            page,
            captured_at=message.captured_at,
            project_inventory=self.project_inventory,
        )
        if (
            any(
                getattr(message, field) != value
                for field, value in expected.model_dump(mode="python").items()
            )
            or delivery.stream_name != message.stream_name
            or hashlib.sha256(raw_page).hexdigest() != message.object_content_digest
            or len(raw_page) != message.object_content_length
        ):
            raise FigmaNormalizationRejected(
                "Figma raw normalization authority or replay context mismatch"
            )
        if self.read.kind == "project":
            return (
                normalize_figma_page_v1(
                    self.authority,
                    page,
                    expected,
                    project_inventory=self.project_inventory,
                ),
            )
        try:
            envelope = _file_envelope(
                self.authority,
                page,
                message,
                delivery,
                producer_versions=self.producer_versions,
                normalized_at=message.captured_at,
            )
        except FigmaError as error:
            raise FigmaNormalizationRejected("Figma raw normalization rejected") from error
        if envelope is None:
            return (
                normalize_figma_page_v1(
                    self.authority,
                    page,
                    expected,
                    project_inventory=self.project_inventory,
                ),
            )
        payload = serialize_normalized_envelope_v1(envelope)
        return (
            NormalizationOutputV1(
                stream_name="fyralis.v1.normalized.figma",
                kind=NormalizationOutputKindV1.NORMALIZED_ENVELOPE,
                message_key=hashlib.sha256(payload).hexdigest(),
                payload=payload,
            ),
        )


def _file_envelope(
    authority: FigmaAuthorityV1,
    page: FigmaPageV1,
    message: RawCaptureMessageV3,
    delivery: RawDeliveryV1,
    *,
    producer_versions: ProducerVersionsV1,
    normalized_at: datetime,
) -> NormalizedEnvelopeV1 | None:
    payload = _json(page.raw_response, authority.max_response_bytes)
    text = _semantic_file_text(payload)
    if text is None or page.revision is None:
        return None
    updated_at = TIME.validate_python(payload["lastModified"])
    source_item_key = f"figma:file:{page.read.resource_id}"
    revision_key = f"figma-version:{page.revision}"
    trusted = TrustedSourceAuthorityV1(
        active=True,
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        source_type="figma",
    )
    command = derive_evidence_append_command_assertion_v1(
        trusted,
        source_item_key=source_item_key,
        revision_key=revision_key,
    )
    return NormalizedEnvelopeV1(
        EvidenceSnapshotEnvelopeV1(
            schema_version=1,
            record_kind=NormalizedRecordKindV1.EVIDENCE_SNAPSHOT,
            authority_assertion=AuthorityAssertionV1(
                tenant_id=authority.tenant_id,
                source_instance_id=authority.source_instance_id,
                connector_installation_id=authority.connector_installation_id,
                installation_generation=authority.installation_generation,
                source_type="figma",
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
            normalized_at=normalized_at,
            payload=EvidenceSnapshotPayloadV1(
                operation="upsert_snapshot",
                source_item_key=source_item_key,
                revision_key=revision_key,
                predecessor_revision_key=None,
                revision_order=int(updated_at.timestamp() * 1_000_000),
                revision_capability=FULL_SNAPSHOT_TOTAL_ORDER_V1,
                kind=DOCUMENT_EVIDENCE_KIND_V1,
                content=text,
                source_created_at=None,
                source_updated_at=updated_at,
                author_locator=None,
                source_locator=f"https://www.figma.com/file/{page.read.resource_id}",
                access_assertion=AccessAssertionV1(
                    tenant_id=authority.tenant_id,
                    required_compartments=authority.required_compartments,
                ),
                attributes=(
                    ("figma_authority_digest", page.authority_digest),
                    ("figma_file_key", page.read.resource_id),
                    ("figma_organization_id", authority.organization_id),
                    ("figma_version", page.revision),
                ),
                primary_object_claim=SourceGroundedPrimaryObjectClaimV1(
                    claim_kind="source_grounded_primary_object",
                    relationship="document_is_figma_file",
                    object_kind="document",
                    reference_namespace="figma.file.key",
                    reference_value=page.read.resource_id,
                ),
            ),
        )
    )


def _semantic_file_text(payload: dict[str, Any]) -> str | None:
    document = payload["document"]
    pending = [document]
    text: list[str] = []
    while pending:
        node = pending.pop()
        children = node.get("children", [])
        pending.extend(reversed(children))
        if node.get("type") != "TEXT":
            continue
        characters = node.get("characters")
        if not isinstance(characters, str):
            raise FigmaError("Figma text node is missing semantic content")
        normalized = unicodedata.normalize("NFC", characters).strip()
        if normalized:
            text.append(normalized)
    if not text:
        return None
    name = unicodedata.normalize("NFC", payload["name"]).strip()
    return f"Figma file: {name}\n\n" + "\n\n".join(text)


class FigmaReconciliationV1(Contract):
    """Confirmed custody for one bounded selected-root scan, never a workspace inventory."""

    receipts: tuple[RawCustodyReceiptV3, ...]
    controls: tuple[NormalizationOutputV1, ...]
    workspace_complete: Literal[False] = False
    absence_proves_deletion: Literal[False] = False


def reconcile_figma_roots_v1(
    authority: FigmaAuthorityV1,
    load_credential: Callable[[str], SecretStr],
    *,
    cycle_id: str,
    captured_at: datetime,
    objects: RawObjectStore,
    broker: RawBroker,
) -> FigmaReconciliationV1:
    """Periodic/webhook recovery scan; delivery failure stops before dependent file reads.

    Restart with the SAME cycle/time and already-custodied exact bytes to recover a pending
    handoff. A newly acquired revision belongs to a NEW cycle, never an overwrite of custody.
    Durable per-resource scheduling uses capture_and_advance_figma_page_v1 instead.
    """
    native = FigmaClientV1(authority, load_credential)
    receipts: list[RawCustodyReceiptV3] = []
    controls: list[NormalizationOutputV1] = []
    discovered: dict[str, tuple[FigmaPageV1, RawCustodyReceiptV3]] = {}
    for project_id in sorted(authority.project_ids):
        page = native.read(FigmaReadV1(kind="project", resource_id=project_id, cycle_id=cycle_id))
        command = capture_command(authority, page, captured_at=captured_at)
        receipt = capture_raw_page_v3(command, page, objects=objects, broker=broker)
        receipts.append(receipt)
        controls.append(normalize_figma_page_v1(authority, page, command))
        for key in page.file_keys:
            discovered.setdefault(key, (page, receipt))
        if len(set(authority.file_keys) | set(discovered)) > authority.max_items:
            raise FigmaError("Figma selected-root inventory exceeds the aggregate item bound")
    for key in sorted(set(authority.file_keys) | set(discovered)):
        inventory, custody = discovered.get(key, (None, None))
        page = native.read(
            FigmaReadV1(kind="file", resource_id=key, cycle_id=cycle_id),
            project_inventory=inventory,
            inventory_custody=custody,
        )
        command = capture_command(
            authority, page, captured_at=captured_at, project_inventory=inventory
        )
        receipts.append(capture_raw_page_v3(command, page, objects=objects, broker=broker))
        controls.append(
            normalize_figma_page_v1(authority, page, command, project_inventory=inventory)
        )
    return FigmaReconciliationV1(receipts=tuple(receipts), controls=tuple(controls))


class FigmaCanaryV1(Contract):
    authority_digest: Digest
    custody: RawCustodyReceiptV3
    provider_organization_verified: Literal[False] = False
    canonical_eligible: Literal[False] = False


def read_figma_canary_v1(
    authority: FigmaAuthorityV1,
    load_credential: Callable[[str], SecretStr],
    *,
    cycle_id: str,
    captured_at: datetime,
    objects: RawObjectStore,
    broker: RawBroker,
) -> FigmaCanaryV1:
    if authority.enabled:
        raise FigmaError("Canary requires disabled installation")
    read = FigmaReadV1(
        kind="file" if authority.file_keys else "project",
        resource_id=authority.file_keys[0] if authority.file_keys else authority.project_ids[0],
        cycle_id=cycle_id,
    )
    client = FigmaClientV1(authority.model_copy(update={"enabled": True}), load_credential)
    page = client.read(read)
    custody = capture_raw_page_v3(
        capture_command(authority, page, captured_at=captured_at),
        page,
        objects=objects,
        broker=broker,
    )
    return FigmaCanaryV1(authority_digest=authority_digest(authority), custody=custody)


def activate_figma_v1(
    authority: FigmaAuthorityV1,
    canary: FigmaCanaryV1,
    *,
    operator_id: str,
) -> FigmaAuthorityV1:
    receipt = canary.custody
    allowed = (
        receipt.resource_kind == "figma_file" and receipt.resource_id in authority.file_keys
    ) or (receipt.resource_kind == "figma_project" and receipt.resource_id in authority.project_ids)
    if (
        authority.enabled
        or not operator_id.strip()
        or not allowed
        or canary.authority_digest != authority_digest(authority)
        or receipt.tenant_id != authority.tenant_id
        or receipt.source_instance_id != authority.source_instance_id
        or receipt.connector_installation_id != authority.connector_installation_id
        or receipt.installation_generation != authority.installation_generation
    ):
        raise FigmaError("Activation requires matching disabled authority, canary and operator")
    return authority.model_copy(update={"enabled": True})


class FigmaWebhookWakeupV1(Contract):
    installation_generation: Annotated[int, Field(ge=1)]
    raw_response: bytes
    raw_digest: Digest
    event_type: Literal["PING", "FILE_UPDATE", "FILE_DELETE", "FILE_VERSION_UPDATE"]
    file_key: Key | None
    timestamp: AwareDatetime
    webhook_id: Key
    action: Literal["ping", "reconcile_selected_roots"]
    deletion_claim: Literal[False] = False


class FigmaWebhookControlV1(Contract):
    authority_digest: Digest
    raw_digest: Digest
    webhook_id: Key
    event_type: Literal["PING", "FILE_UPDATE", "FILE_DELETE", "FILE_VERSION_UPDATE"]
    file_key: Key | None
    action: Literal["ping", "reconcile_selected_roots"]


def replay_figma_webhook_v1(
    authority: FigmaAuthorityV1, raw: bytes, *, expected_digest: str
) -> FigmaWebhookControlV1:
    digest = hashlib.sha256(raw).hexdigest()
    if digest != expected_digest:
        raise FigmaError("Figma webhook custody digest mismatch")
    payload = _json(raw, min(authority.max_response_bytes, 65_536))
    try:
        webhook_id = _figma_webhook_id(payload["webhook_id"])
        if webhook_id not in authority.webhook_ids:
            raise ValueError("unselected webhook")
        event_type = payload["event_type"]
        return FigmaWebhookControlV1.model_validate(
            {
                "authority_digest": authority_digest(authority),
                "raw_digest": digest,
                "webhook_id": webhook_id,
                "event_type": event_type,
                "file_key": None if event_type == "PING" else payload["file_key"],
                "action": "ping" if event_type == "PING" else "reconcile_selected_roots",
            }
        )
    except (ValueError, KeyError, TypeError):
        raise FigmaError("Figma webhook replay is outside selected contract") from None


def custody_figma_webhook_v1(
    authority: FigmaAuthorityV1,
    raw: bytes,
    load_secret: Callable[[str], SecretStr],
    *,
    captured_at: datetime,
    objects: RawObjectStore,
    broker: RawBroker,
) -> tuple[FigmaWebhookWakeupV1, RawCustodyReceiptV3]:
    if authority.webhook_passcode_reference is None:
        raise FigmaError("Figma webhook is disabled")
    payload = _json(raw, min(authority.max_response_bytes, 65_536))
    passcode = payload.get("passcode")
    expected = load_secret(authority.webhook_passcode_reference).get_secret_value()
    if (
        not expected
        or not isinstance(passcode, str)
        or not hmac.compare_digest(passcode.encode(), expected.encode())
    ):
        raise FigmaError("Figma webhook passcode rejected")
    try:
        webhook_id = _figma_webhook_id(payload["webhook_id"])
        if webhook_id not in authority.webhook_ids:
            raise ValueError("unselected webhook")
        event_type = payload["event_type"]
        wakeup = FigmaWebhookWakeupV1.model_validate(
            {
                "installation_generation": authority.installation_generation,
                "raw_response": raw,
                "raw_digest": hashlib.sha256(raw).hexdigest(),
                "event_type": event_type,
                "webhook_id": webhook_id,
                "timestamp": TIME.validate_python(payload["timestamp"]),
                "file_key": None if event_type == "PING" else payload["file_key"],
                "action": "ping" if event_type == "PING" else "reconcile_selected_roots",
            }
        )
        # Project hooks may signal new direct children; they only wake selected root scans.
        if wakeup.file_key not in (None, *authority.file_keys) and not authority.project_ids:
            raise ValueError("unselected file")
        if not authority.enabled and wakeup.event_type != "PING":
            raise ValueError("disabled authority")
    except (ValueError, KeyError, TypeError):
        raise FigmaError("Figma webhook outside selected contract") from None
    command = RawCaptureCommandV3(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        capture_id=hashlib.sha256(
            (
                authority_digest(authority.model_copy(update={"enabled": False}))
                + wakeup.raw_digest
            ).encode()
        ).hexdigest()[:32],
        captured_at=captured_at,
        ingress_kind="figma_webhook",
        resource_kind="figma_webhook",
        resource_id=webhook_id,
        stream_name="fyralis.v1.raw.figma",
    )
    # Exact raw includes the provider passcode: restricted raw custody only, never control payloads.
    receipt = capture_raw_page_v3(command, wakeup, objects=objects, broker=broker)
    return wakeup, receipt
