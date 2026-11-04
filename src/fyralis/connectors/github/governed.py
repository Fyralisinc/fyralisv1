from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Protocol

from pydantic import Field

from fyralis.connectors.runtime import (
    AcquisitionCaptureResultV1,
    AcquisitionInstallationV1,
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    AcquisitionStateConflict,
    PostgresAcquisitionState,
    RawBroker,
    RawCaptureCommandV3,
    RawObjectStore,
    capture_raw_page_v3,
)
from fyralis.foundation import Contract

from .acquisition import (
    _CAPABILITIES_BY_COLLECTION,
    GitHubCloudAcquisitionConfigV1,
    GitHubCollectionV1,
    GitHubProviderFreeAcquisitionConfigV1,
    GitHubRuntimeCredentialV1,
    _array,
    _assert_current_authority,
    _assert_enabled,
    _collection_request,
    _GitHubReadOnlyClientV1,
    _object,
    _positive_integer,
    _text,
    _timestamp,
)
from .errors import GitHubAcquisitionConflict, GitHubAcquisitionError
from .types import GitHubInstallationAuthorityV1

NonBlank = Annotated[str, Field(min_length=1, max_length=512, pattern=r"\S")]
GitHubAcquisitionConfigV1 = GitHubProviderFreeAcquisitionConfigV1 | GitHubCloudAcquisitionConfigV1


class GitHubRawCustody(RawObjectStore, Protocol):
    def read(self, key: str) -> bytes: ...


class GitHubGovernedResourceClientV1(Protocol):
    @property
    def max_pages(self) -> int: ...

    @property
    def ingress_kind(self) -> str: ...

    def assert_current_authority(self) -> None: ...

    def fetch(
        self, resource: AcquisitionResourceV1, *, cursor: str | None
    ) -> GitHubResourcePageV1: ...

    def replay_semantic_page(
        self, resource: AcquisitionResourceV1, raw_response: bytes
    ) -> bytes: ...


class GitHubResourcePageV1(Contract):
    installation_generation: int = Field(ge=1)
    resource_kind: NonBlank
    resource_id: NonBlank
    request_cursor: str | None
    next_cursor: str | None
    complete: bool
    raw_response: bytes
    raw_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    ingress_kind: str = "github_poll"
    semantic_response: bytes | None = None


class GitHubResourceClientV1:
    """Fetch exactly one bounded GitHub collection page for governed custody."""

    def __init__(
        self,
        configuration: GitHubAcquisitionConfigV1,
        credential: GitHubRuntimeCredentialV1,
        *,
        current_authority: Callable[[], GitHubInstallationAuthorityV1],
    ) -> None:
        self._configuration = configuration
        self._current_authority = current_authority
        if configuration.page_size * configuration.max_pages > configuration.max_resources:
            raise ValueError("GitHub page plan exceeds the configured resource bound")
        self._client = _GitHubReadOnlyClientV1(
            configuration, credential, sleep=time.sleep, opener=None
        )

    @property
    def max_pages(self) -> int:
        return self._configuration.max_pages

    def assert_current_authority(self) -> None:
        _assert_enabled(self._configuration)
        _assert_current_authority(self._configuration.authority, self._current_authority)

    @property
    def ingress_kind(self) -> str:
        return "github_poll"

    def replay_semantic_page(self, resource: AcquisitionResourceV1, raw_response: bytes) -> bytes:
        del resource
        return raw_response

    def fetch(self, resource: AcquisitionResourceV1, *, cursor: str | None) -> GitHubResourcePageV1:
        self.assert_current_authority()
        authority = self._configuration.authority
        expected = (
            authority.tenant_id,
            authority.source_instance_id,
            authority.connector_installation_id,
            authority.installation_generation,
        )
        actual = (
            resource.tenant_id,
            resource.source_instance_id,
            resource.connector_installation_id,
            resource.installation_generation,
        )
        if actual != expected:
            raise GitHubAcquisitionConflict(
                "GitHub resource authority does not match configuration authority"
            )
        repository_id, collection, parent = _parse_resource_id(resource.resource_id)
        if repository_id not in authority.allowed_repository_ids:
            raise GitHubAcquisitionError("GitHub repository is not allowlisted")
        if not _CAPABILITIES_BY_COLLECTION[collection].issubset(authority.enabled_capabilities):
            raise GitHubAcquisitionError("GitHub collection capability is not enabled")
        page_number = 1 if cursor is None else _positive_page(cursor)
        if page_number > self._configuration.max_pages:
            raise GitHubAcquisitionError("GitHub page bound exceeded")
        updated_since = (
            resource.range_start if resource.lane is AcquisitionLaneV1.BACKFILL else None
        )
        path, query = _collection_request(
            collection,
            repository_id=repository_id,
            parent_number=parent,
            updated_since=updated_since,
            page_number=page_number,
            page_size=self._configuration.page_size,
        )
        raw, value = self._client.get(path, query)
        items = _array(value, "resource page")
        seen: set[int] = set()
        for raw_item in items:
            item = _object(raw_item, "resource")
            resource_value = _positive_integer(item.get("id"), "resource ID")
            if resource_value in seen:
                raise GitHubAcquisitionConflict("GitHub repeated a resource ID within one page")
            seen.add(resource_value)
            if collection in {
                GitHubCollectionV1.WORK_ITEMS,
                GitHubCollectionV1.OPEN_WORK_ITEMS,
                GitHubCollectionV1.CLOSED_WORK_ITEMS,
            }:
                state = _text(item.get("state"), "work item state").casefold()
                expected_state = {
                    GitHubCollectionV1.OPEN_WORK_ITEMS: "open",
                    GitHubCollectionV1.CLOSED_WORK_ITEMS: "closed",
                }.get(collection)
                if state not in {"open", "closed"} or (
                    expected_state is not None and state != expected_state
                ):
                    raise GitHubAcquisitionConflict(
                        "GitHub work resource returned an unexpected state"
                    )
                updated = _timestamp(item.get("updated_at"), "work item updated time")
                if resource.range_start is not None and updated < resource.range_start:
                    raise GitHubAcquisitionConflict(
                        "GitHub work resource predates its approved range"
                    )
                if resource.range_end is not None and updated >= resource.range_end:
                    raise GitHubAcquisitionConflict(
                        "GitHub work resource exceeds its approved range"
                    )
        _assert_current_authority(authority, self._current_authority)
        complete = len(items) < self._configuration.page_size
        next_cursor = None if complete else str(page_number + 1)
        return GitHubResourcePageV1(
            installation_generation=authority.installation_generation,
            resource_kind=f"github_{collection.value}",
            resource_id=resource.resource_id,
            request_cursor=cursor,
            next_cursor=next_cursor,
            complete=complete,
            raw_response=raw,
            raw_digest=hashlib.sha256(raw).hexdigest(),
            semantic_response=raw,
        )


@dataclass
class GitHubGovernedAcquisitionWorker:
    state: PostgresAcquisitionState
    installation: AcquisitionInstallationV1
    client: GitHubGovernedResourceClientV1
    objects: GitHubRawCustody
    broker: RawBroker
    owner_id: str
    lease_ttl: timedelta = timedelta(minutes=5)
    live_poll_interval: timedelta = timedelta(minutes=5)
    after_stage: Callable[[str], None] | None = None

    def process_one(self, *, now: datetime) -> AcquisitionCaptureResultV1 | None:
        try:
            lease = self.state.acquire_next_lease(
                self.installation, owner_id=self.owner_id, now=now, ttl=self.lease_ttl
            )
        except AcquisitionStateConflict as error:
            if str(error) == "no acquisition resource is currently eligible":
                return None
            raise
        try:
            self.client.assert_current_authority()
            resource = self.state.resource_for_lease(self.installation, lease, now=now)
            cursor = self.state.cursor(self.installation, resource)
            if self.state.cycle_page_count(self.installation, resource) >= self.client.max_pages:
                raise GitHubAcquisitionError("GitHub page bound exceeded")
            capture_id = _capture_id(
                self.installation, resource, cursor.cursor_value, cursor.cursor_version
            )
            try:
                prior_attempt = self.state.capture_attempt(self.installation, capture_id)
                prior_command = self.state.capture_command(self.installation, capture_id)
            except AcquisitionStateConflict as error:
                if str(error) != "capture attempt is not prepared":
                    raise
                prior_attempt = None
                captured_at = now
            else:
                if not isinstance(prior_command, RawCaptureCommandV3):
                    raise GitHubAcquisitionError(
                        "current GitHub capture cannot resume a pre-V3 prepared attempt"
                    )
                captured_at = prior_command.captured_at
            resumed = self._resume_page(resource, capture_id)
            if resumed is None:
                page = self.client.fetch(resource, cursor=cursor.cursor_value)
                # Yield between pages so another due Repository can acquire the next lease.
                next_eligible = (
                    prior_attempt.next_eligible_at
                    if prior_attempt is not None
                    else (
                        now + timedelta(microseconds=1)
                        if not page.complete
                        else now + self.live_poll_interval
                    )
                )
            else:
                page, next_eligible = resumed
            command = RawCaptureCommandV3(
                tenant_id=self.installation.tenant_id,
                source_instance_id=self.installation.source_instance_id,
                connector_installation_id=self.installation.connector_installation_id,
                installation_generation=self.installation.installation_generation,
                capture_id=capture_id,
                captured_at=captured_at,
                ingress_kind=page.ingress_kind,
                resource_kind=page.resource_kind,
                resource_id=page.resource_id,
                stream_name="fyralis.v1.raw.github",
            )
            attempt = self.state.prepare_capture(
                self.installation,
                lease,
                resource,
                command,
                page_digest=page.raw_digest,
                cursor_after=page.next_cursor,
                cycle_complete=page.complete,
                next_eligible_at=next_eligible,
                now=now,
            )
            if self.after_stage is not None:
                self.after_stage("capture_prepared")
            if attempt.receipt is None:
                receipt = capture_raw_page_v3(
                    command, page, objects=self.objects, broker=self.broker
                )
                attempt = self.state.record_custody(
                    self.installation, lease, command, receipt, now=now
                )
            if self.after_stage is not None:
                self.after_stage("custody_recorded")
            semantic_response = page.semantic_response
            if semantic_response is None:
                semantic_response = self.client.replay_semantic_page(resource, page.raw_response)
            self._register_child_resources(
                resource, semantic_response, now=now
            )
            self.client.assert_current_authority()
            return self.state.advance_cursor(self.installation, lease, command.capture_id, now=now)
        finally:
            self.state.release_lease(self.installation, lease, now=now)

    def _resume_page(
        self, resource: AcquisitionResourceV1, capture_id: str
    ) -> tuple[GitHubResourcePageV1, datetime] | None:
        try:
            attempt = self.state.capture_attempt(self.installation, capture_id)
        except AcquisitionStateConflict as error:
            if str(error) == "capture attempt is not prepared":
                return None
            raise
        if attempt.receipt is None:
            return None
        raw = self.objects.read(attempt.receipt.object_receipt.object_key)
        if (
            hashlib.sha256(raw).hexdigest() != attempt.page_digest
            or len(raw) != attempt.receipt.object_receipt.content_length
        ):
            raise GitHubAcquisitionError("durable GitHub raw custody failed integrity verification")
        _, collection, _ = _parse_resource_id(resource.resource_id)
        return (
            GitHubResourcePageV1(
                installation_generation=self.installation.installation_generation,
                resource_kind=f"github_{collection.value}",
                resource_id=resource.resource_id,
                request_cursor=attempt.cursor_before,
                next_cursor=attempt.cursor_after,
                complete=attempt.cycle_complete,
                raw_response=raw,
                raw_digest=attempt.page_digest,
                ingress_kind=self.client.ingress_kind,
                semantic_response=self.client.replay_semantic_page(resource, raw),
            ),
            attempt.next_eligible_at,
        )

    def _register_child_resources(
        self, parent: AcquisitionResourceV1, raw_page: bytes, *, now: datetime
    ) -> None:
        repository_id, collection, _ = _parse_resource_id(parent.resource_id)
        if collection not in {
            GitHubCollectionV1.WORK_ITEMS,
            GitHubCollectionV1.OPEN_WORK_ITEMS,
            GitHubCollectionV1.CLOSED_WORK_ITEMS,
            GitHubCollectionV1.MCP_ISSUES,
            GitHubCollectionV1.MCP_OPEN_ISSUES,
            GitHubCollectionV1.MCP_CLOSED_ISSUES,
            GitHubCollectionV1.MCP_PULL_REQUESTS,
            GitHubCollectionV1.MCP_OPEN_PULL_REQUESTS,
            GitHubCollectionV1.MCP_CLOSED_PULL_REQUESTS,
        }:
            return
        try:
            values = json.loads(raw_page)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:  # pragma: no cover
            raise GitHubAcquisitionError("GitHub work page changed after validation") from error
        if type(values) is not list:
            raise GitHubAcquisitionError("GitHub work page changed after validation")
        for value in values:
            if type(value) is not dict:
                continue
            number = _positive_integer(value.get("number"), "pull number")
            is_mcp = collection.value.startswith("mcp_")
            is_pull = type(value.get("pull_request")) is dict
            children: tuple[GitHubCollectionV1, ...]
            if is_mcp:
                children = (GitHubCollectionV1.ISSUE_COMMENTS,)
                if is_pull:
                    children += (
                        GitHubCollectionV1.PULL_REVIEWS,
                        GitHubCollectionV1.REVIEW_COMMENTS,
                    )
            elif is_pull:
                children = (GitHubCollectionV1.PULL_REVIEWS,)
            else:
                children = ()
            for child in children:
                self.state.register_resource(
                    AcquisitionResourceV1(
                        tenant_id=parent.tenant_id,
                        source_instance_id=parent.source_instance_id,
                        connector_installation_id=parent.connector_installation_id,
                        installation_generation=parent.installation_generation,
                        resource_id=f"repository/{repository_id}/{child.value}/{number}",
                        lane=AcquisitionLaneV1.LIVE,
                    ),
                    # Existing due Repositories retain priority over newly discovered children.
                    now=now + timedelta(microseconds=1),
                )


def github_acquisition_installation_v1(
    authority: GitHubInstallationAuthorityV1,
    *,
    authority_digest: str,
    credential_reference: str,
) -> AcquisitionInstallationV1:
    return AcquisitionInstallationV1(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        source_type="github",
        authority_digest=authority_digest,
        credential_reference=credential_reference,
        enabled=authority.enabled,
    )


def github_collection_resource_v1(
    installation: AcquisitionInstallationV1,
    *,
    authority: GitHubInstallationAuthorityV1,
    repository_id: int,
    collection: GitHubCollectionV1,
    parent_number: int | None = None,
    lane: AcquisitionLaneV1 = AcquisitionLaneV1.LIVE,
    range_start: datetime | None = None,
    range_end: datetime | None = None,
) -> AcquisitionResourceV1:
    if installation.source_type != "github":
        raise ValueError("GitHub resource requires a GitHub installation")
    if (
        authority.tenant_id != installation.tenant_id
        or authority.source_instance_id != installation.source_instance_id
        or authority.connector_installation_id != installation.connector_installation_id
        or authority.installation_generation != installation.installation_generation
    ):
        raise ValueError("GitHub resource authority does not match installation")
    if repository_id not in authority.allowed_repository_ids:
        raise ValueError("GitHub repository is not allowlisted")
    if parent_number is not None and parent_number < 1:
        raise ValueError("GitHub parent number must be positive")
    return AcquisitionResourceV1(
        tenant_id=installation.tenant_id,
        source_instance_id=installation.source_instance_id,
        connector_installation_id=installation.connector_installation_id,
        installation_generation=installation.installation_generation,
        resource_id=(f"repository/{repository_id}/{collection.value}/{parent_number or 'none'}"),
        lane=lane,
        range_start=range_start,
        range_end=range_end,
    )


def github_initial_work_resources_v1(
    installation: AcquisitionInstallationV1,
    *,
    authority: GitHubInstallationAuthorityV1,
    as_of: datetime,
) -> tuple[AcquisitionResourceV1, ...]:
    if as_of.tzinfo is None:
        raise ValueError("GitHub history reference time must be timezone-aware")
    cutoff = as_of.astimezone(UTC) - timedelta(days=authority.approved_closed_history_days)
    resources: list[AcquisitionResourceV1] = []
    for repository_id in authority.allowed_repository_ids:
        resources.extend(
            (
                github_collection_resource_v1(
                    installation,
                    authority=authority,
                    repository_id=repository_id,
                    collection=GitHubCollectionV1.CLOSED_WORK_ITEMS,
                    lane=AcquisitionLaneV1.BACKFILL,
                    range_start=cutoff,
                    range_end=as_of.astimezone(UTC),
                ),
                github_collection_resource_v1(
                    installation,
                    authority=authority,
                    repository_id=repository_id,
                    collection=GitHubCollectionV1.ISSUE_COMMENTS,
                ),
                github_collection_resource_v1(
                    installation,
                    authority=authority,
                    repository_id=repository_id,
                    collection=GitHubCollectionV1.OPEN_WORK_ITEMS,
                ),
                github_collection_resource_v1(
                    installation,
                    authority=authority,
                    repository_id=repository_id,
                    collection=GitHubCollectionV1.REVIEW_COMMENTS,
                ),
                github_collection_resource_v1(
                    installation,
                    authority=authority,
                    repository_id=repository_id,
                    collection=GitHubCollectionV1.WORK_ITEMS,
                ),
            )
        )
    return tuple(sorted(resources, key=lambda item: item.resource_id))


def _parse_resource_id(value: str) -> tuple[int, GitHubCollectionV1, int | None]:
    parts = value.split("/")
    if len(parts) != 4 or parts[0] != "repository":
        raise GitHubAcquisitionError("malformed GitHub collection resource")
    try:
        repository_id = int(parts[1])
        collection = GitHubCollectionV1(parts[2])
        parent = None if parts[3] == "none" else int(parts[3])
    except ValueError as error:
        raise GitHubAcquisitionError("malformed GitHub collection resource") from error
    if repository_id < 1 or (parent is not None and parent < 1):
        raise GitHubAcquisitionError("malformed GitHub collection resource")
    return repository_id, collection, parent


def _positive_page(value: str) -> int:
    if not value.isascii() or not value.isdigit() or value.startswith("0"):
        raise GitHubAcquisitionError("malformed GitHub page cursor")
    return int(value)


def _capture_id(
    installation: AcquisitionInstallationV1,
    resource: AcquisitionResourceV1,
    cursor: str | None,
    cursor_version: int,
) -> str:
    basis = json.dumps(
        {
            "connector_installation_id": installation.connector_installation_id,
            "cursor": cursor,
            "cursor_version": cursor_version,
            "generation": installation.installation_generation,
            "lane": resource.lane.value,
            "resource_id": resource.resource_id,
            "source_instance_id": installation.source_instance_id,
            "tenant_id": installation.tenant_id,
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return hashlib.sha256(basis).hexdigest()[:32]
