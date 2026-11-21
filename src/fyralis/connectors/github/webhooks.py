import base64
import hashlib
import hmac
import json
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Literal, TypedDict

from pydantic import Field, SecretStr

from fyralis.connectors.runtime import (
    AcquisitionInstallationV1,
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    PostgresAcquisitionState,
    RawBroker,
    RawCaptureCommandV3,
    RawCaptureMessageV3,
    RawCustodyReceiptV3,
    RawDeliveryV1,
    RawObjectStore,
    capture_raw_page_v3,
)
from fyralis.foundation import Contract
from fyralis.ingestion import TrustedGitHubAuthorityV1

from .acquisition import GitHubCollectionV1
from .errors import GitHubAcquisitionError
from .governed import (
    github_acquisition_installation_v1,
    github_collection_resource_v1,
)
from .policy import GITHUB_NATIVE_WEBHOOK_EVENTS_V1
from .types import GitHubInstallationAuthorityV1


@dataclass(frozen=True)
class GitHubVerifiedWebhookV1:
    delivery_id: str
    event_name: str
    installation_generation: int
    provider_installation_id: int
    repository_id: int
    work_item_number: int | None
    payload_digest: str


@dataclass(frozen=True)
class GitHubWebhookWakeReceiptV1:
    delivery_id: str
    event_name: str
    repository_id: int
    resource_ids: tuple[str, ...]
    changed_resource_ids: tuple[str, ...]


class GitHubWebhookControlV1(Contract):
    schema_version: Literal["github-webhook-control-v1"] = "github-webhook-control-v1"
    capture_id: Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]
    delivery_id: Annotated[str, Field(min_length=1, max_length=200)]
    event_name: Literal[
        "issues",
        "issue_comment",
        "pull_request",
        "pull_request_review",
        "pull_request_review_comment",
        "push",
        "repository",
    ]
    repository_id: Annotated[int, Field(ge=1)]
    payload_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    disposition: Literal["native_reconciliation_wakeup"] = "native_reconciliation_wakeup"
    canonical_eligible: Literal[False] = False


@dataclass
class _GitHubWebhookCustodyPageV1:
    installation_generation: int
    raw_response: bytes
    raw_digest: str


class _GitHubWebhookCustodyEnvelopeV1(TypedDict):
    delivery_id: str
    event_name: str
    installation_generation: int
    payload_digest: str
    repository_id: int


_HYDRATION_EVENTS = frozenset(GITHUB_NATIVE_WEBHOOK_EVENTS_V1)


def _closed_object(body: bytes) -> dict[str, object]:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate field")
            result[key] = value
        return result

    try:
        value = json.loads(body, object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise GitHubAcquisitionError("GitHub webhook body is malformed") from error
    if type(value) is not dict:
        raise GitHubAcquisitionError("GitHub webhook body is malformed")
    return value


def _nested_id(payload: dict[str, object], field: str) -> int:
    nested = payload.get(field)
    if type(nested) is not dict:
        raise GitHubAcquisitionError(f"GitHub webhook {field} identity is malformed")
    value = nested.get("id")
    if type(value) is not int or value < 1:
        raise GitHubAcquisitionError(f"GitHub webhook {field} identity is malformed")
    return value


def _work_item_number(payload: dict[str, object], event_name: str) -> int | None:
    field = {
        "issues": "issue",
        "issue_comment": "issue",
        "pull_request": "pull_request",
        "pull_request_review": "pull_request",
        "pull_request_review_comment": "pull_request",
    }.get(event_name)
    if field is None:
        return None
    nested = payload.get(field)
    if type(nested) is not dict:
        raise GitHubAcquisitionError(f"GitHub webhook {field} identity is malformed")
    value = nested.get("number")
    if type(value) is not int or value < 1:
        raise GitHubAcquisitionError(f"GitHub webhook {field} identity is malformed")
    return value


def verify_github_webhook_v1(
    authority: GitHubInstallationAuthorityV1,
    *,
    headers: Mapping[str, str],
    body: bytes,
    secret: SecretStr,
) -> GitHubVerifiedWebhookV1:
    if not authority.enabled:
        raise GitHubAcquisitionError("GitHub connector is disabled")
    normalized_headers = {key.casefold(): value for key, value in headers.items()}
    delivery_id = normalized_headers.get("x-github-delivery", "")
    try:
        if str(uuid.UUID(delivery_id)) != delivery_id:
            raise ValueError
    except ValueError as error:
        raise GitHubAcquisitionError("GitHub webhook delivery ID is malformed") from error
    event_name = normalized_headers.get("x-github-event", "")
    if event_name not in _HYDRATION_EVENTS:
        raise GitHubAcquisitionError("GitHub webhook event is unsupported")
    supplied = normalized_headers.get("x-hub-signature-256", "")
    expected = (
        "sha256="
        + hmac.new(secret.get_secret_value().encode("utf-8"), body, hashlib.sha256).hexdigest()
    )
    if not hmac.compare_digest(supplied, expected):
        raise GitHubAcquisitionError("GitHub webhook signature is invalid")
    payload = _closed_object(body)
    installation_id = _nested_id(payload, "installation")
    repository_id = _nested_id(payload, "repository")
    if installation_id != authority.provider_installation_id:
        raise GitHubAcquisitionError("GitHub webhook installation is not trusted")
    if repository_id not in authority.allowed_repository_ids:
        raise GitHubAcquisitionError("GitHub webhook repository is not allowlisted")
    return GitHubVerifiedWebhookV1(
        delivery_id=delivery_id,
        event_name=event_name,
        installation_generation=authority.installation_generation,
        provider_installation_id=installation_id,
        repository_id=repository_id,
        work_item_number=_work_item_number(payload, event_name),
        payload_digest=hashlib.sha256(body).hexdigest(),
    )


def custody_github_webhook_v1(
    authority: GitHubInstallationAuthorityV1,
    *,
    headers: Mapping[str, str],
    body: bytes,
    secret: SecretStr,
    captured_at: datetime,
    objects: RawObjectStore,
    broker: RawBroker,
) -> tuple[GitHubVerifiedWebhookV1, RawCustodyReceiptV3]:
    """Authenticate and custody a control event; REST remains the sole content owner."""

    delivery = verify_github_webhook_v1(authority, headers=headers, body=body, secret=secret)
    envelope = json.dumps(
        {
            "body_base64": base64.b64encode(body).decode("ascii"),
            "delivery_id": delivery.delivery_id,
            "event_name": delivery.event_name,
            "installation_generation": delivery.installation_generation,
            "payload_digest": delivery.payload_digest,
            "repository_id": delivery.repository_id,
            "schema_version": "github-webhook-custody-v1",
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    page = _GitHubWebhookCustodyPageV1(
        installation_generation=authority.installation_generation,
        raw_response=envelope,
        raw_digest=hashlib.sha256(envelope).hexdigest(),
    )
    command = RawCaptureCommandV3(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        capture_id=hashlib.sha256(
            (_webhook_authority_digest(authority) + delivery.delivery_id).encode()
        ).hexdigest()[:32],
        captured_at=captured_at,
        ingress_kind="github_webhook_wakeup",
        resource_kind="github_repository",
        resource_id=str(delivery.repository_id),
        stream_name="fyralis.v1.raw.github",
    )
    receipt = capture_raw_page_v3(
        command,
        page,
        objects=objects,
        broker=broker,
        partition_key=hashlib.sha256(str(delivery.repository_id).encode()).hexdigest(),
    )
    return delivery, receipt


def normalize_github_webhook_control_v1(
    message: RawCaptureMessageV3,
    raw: bytes,
    delivery: RawDeliveryV1,
    *,
    authority: TrustedGitHubAuthorityV1,
) -> NormalizationOutputV1:
    if (
        not authority.installation.active
        or message.ingress_kind != "github_webhook_wakeup"
        or message.resource_kind != "github_repository"
        or message.stream_name != "fyralis.v1.raw.github"
        or delivery.stream_name != message.stream_name
        or message.tenant_id != authority.installation.tenant_id
        or message.source_instance_id != authority.installation.source_instance_id
        or message.connector_installation_id != authority.installation.connector_installation_id
        or message.installation_generation != authority.installation.installation_generation
        or hashlib.sha256(raw).hexdigest() != message.object_content_digest
    ):
        raise GitHubAcquisitionError("GitHub webhook custody authority differs")
    envelope = _webhook_custody_envelope(raw)
    repository_id = envelope["repository_id"]
    if (
        repository_id not in authority.allowed_repository_ids
        or message.resource_id != str(repository_id)
        or envelope["installation_generation"] != message.installation_generation
    ):
        raise GitHubAcquisitionError("GitHub webhook custody scope differs")
    control = GitHubWebhookControlV1.model_validate(
        {
            "capture_id": message.capture_id,
            "delivery_id": envelope["delivery_id"],
            "event_name": envelope["event_name"],
            "repository_id": repository_id,
            "payload_digest": envelope["payload_digest"],
        },
        strict=True,
    )
    payload = control.model_dump_json().encode()
    return NormalizationOutputV1(
        stream_name="fyralis.v1.control.github",
        kind=NormalizationOutputKindV1.CONTROL,
        message_key=hashlib.sha256(control.delivery_id.encode()).hexdigest(),
        payload=payload,
    )


def _webhook_custody_envelope(raw: bytes) -> _GitHubWebhookCustodyEnvelopeV1:
    value = _closed_object(raw)
    expected = {
        "body_base64",
        "delivery_id",
        "event_name",
        "installation_generation",
        "payload_digest",
        "repository_id",
        "schema_version",
    }
    if set(value) != expected or value.get("schema_version") != "github-webhook-custody-v1":
        raise GitHubAcquisitionError("GitHub webhook custody envelope is malformed")
    body_base64 = value["body_base64"]
    delivery_id = value["delivery_id"]
    event_name = value["event_name"]
    installation_generation = value["installation_generation"]
    payload_digest = value["payload_digest"]
    repository_id = value["repository_id"]
    if type(body_base64) is not str:
        raise GitHubAcquisitionError("GitHub webhook custody body is malformed")
    try:
        body = base64.b64decode(body_base64, validate=True)
    except (TypeError, ValueError) as error:
        raise GitHubAcquisitionError("GitHub webhook custody body is malformed") from error
    if (
        type(delivery_id) is not str
        or type(event_name) is not str
        or type(installation_generation) is not int
        or type(repository_id) is not int
        or type(payload_digest) is not str
        or hashlib.sha256(body).hexdigest() != payload_digest
    ):
        raise GitHubAcquisitionError("GitHub webhook custody envelope is malformed")
    return {
        "delivery_id": delivery_id,
        "event_name": event_name,
        "installation_generation": installation_generation,
        "payload_digest": payload_digest,
        "repository_id": repository_id,
    }


def _webhook_authority_digest(authority: GitHubInstallationAuthorityV1) -> str:
    payload = json.dumps(
        authority.model_dump(mode="json"), sort_keys=True, separators=(",", ":")
    ).encode()
    return hashlib.sha256(payload).hexdigest()


def wake_github_webhook_v1(
    state: PostgresAcquisitionState,
    installation: AcquisitionInstallationV1,
    authority: GitHubInstallationAuthorityV1,
    delivery: GitHubVerifiedWebhookV1,
    *,
    authority_digest: str,
    credential_reference: str,
    now: datetime,
) -> GitHubWebhookWakeReceiptV1:
    """Wake exact native API collections; webhook content never advances a cursor."""

    if type(authority) is not GitHubInstallationAuthorityV1:
        raise TypeError("GitHub webhook wake requires an exact authority")
    if type(delivery) is not GitHubVerifiedWebhookV1:
        raise TypeError("GitHub webhook wake requires an exact verified delivery")
    expected_installation = github_acquisition_installation_v1(
        authority,
        authority_digest=authority_digest,
        credential_reference=credential_reference,
    )
    if expected_installation != installation:
        raise GitHubAcquisitionError("GitHub webhook authority does not match installation")
    if (
        delivery.installation_generation != authority.installation_generation
        or delivery.provider_installation_id != authority.provider_installation_id
        or delivery.repository_id not in authority.allowed_repository_ids
    ):
        raise GitHubAcquisitionError("GitHub webhook delivery does not match authority")

    collections = {
        "issues": (
            GitHubCollectionV1.OPEN_WORK_ITEMS,
            GitHubCollectionV1.WORK_ITEMS,
        ),
        "issue_comment": (
            GitHubCollectionV1.ISSUE_COMMENTS,
            GitHubCollectionV1.OPEN_WORK_ITEMS,
            GitHubCollectionV1.WORK_ITEMS,
        ),
        "pull_request": (
            GitHubCollectionV1.OPEN_WORK_ITEMS,
            GitHubCollectionV1.WORK_ITEMS,
        ),
        "pull_request_review": (GitHubCollectionV1.PULL_REVIEWS,),
        "pull_request_review_comment": (
            GitHubCollectionV1.PULL_REVIEWS,
            GitHubCollectionV1.REVIEW_COMMENTS,
        ),
        # Repository and push events belong to the separately governed code lane. The work lane
        # acknowledges them without fabricating a work-resource wake.
        "push": (),
        "repository": (),
    }[delivery.event_name]
    resources = tuple(
        github_collection_resource_v1(
            installation,
            authority=authority,
            repository_id=delivery.repository_id,
            collection=collection,
            parent_number=(
                delivery.work_item_number if collection is GitHubCollectionV1.PULL_REVIEWS else None
            ),
        )
        for collection in collections
    )
    changed = tuple(
        resource.resource_id
        for resource in resources
        if state.wake_resource(installation, resource, now=now)
    )
    return GitHubWebhookWakeReceiptV1(
        delivery_id=delivery.delivery_id,
        event_name=delivery.event_name,
        repository_id=delivery.repository_id,
        resource_ids=tuple(resource.resource_id for resource in resources),
        changed_resource_ids=changed,
    )


class GitHubWebhookDeliveryGuardV1:
    """Bounded process-local replay guard for provider-free qualification only."""

    def __init__(self, *, max_delivery_ids: int) -> None:
        if max_delivery_ids < 1:
            raise ValueError("GitHub webhook delivery bound must be positive")
        self._max_delivery_ids = max_delivery_ids
        self._delivery_ids: set[str] = set()

    def accept(self, delivery: GitHubVerifiedWebhookV1) -> bool:
        if delivery.delivery_id in self._delivery_ids:
            return False
        if len(self._delivery_ids) >= self._max_delivery_ids:
            raise GitHubAcquisitionError("GitHub webhook replay-guard bound exceeded")
        self._delivery_ids.add(delivery.delivery_id)
        return True
