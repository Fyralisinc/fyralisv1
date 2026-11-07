import hashlib
import hmac
import json
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime

from pydantic import SecretStr

from fyralis.connectors.runtime import AcquisitionInstallationV1, PostgresAcquisitionState

from .acquisition import GitHubCollectionV1
from .errors import GitHubAcquisitionError
from .governed import (
    github_acquisition_installation_v1,
    github_collection_resource_v1,
)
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


_HYDRATION_EVENTS = frozenset(
    {
        "issues",
        "issue_comment",
        "pull_request",
        "pull_request_review",
        "pull_request_review_comment",
        "push",
        "repository",
    }
)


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
                delivery.work_item_number
                if collection is GitHubCollectionV1.PULL_REVIEWS
                else None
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
