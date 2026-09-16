import hashlib
import hmac
import json
import uuid
from collections.abc import Mapping
from dataclasses import dataclass

from pydantic import SecretStr

from .errors import GitHubAcquisitionError
from .types import GitHubInstallationAuthorityV1


@dataclass(frozen=True)
class GitHubVerifiedWebhookV1:
    delivery_id: str
    event_name: str
    installation_generation: int
    provider_installation_id: int
    repository_id: int
    payload_digest: str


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
        payload_digest=hashlib.sha256(body).hexdigest(),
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
