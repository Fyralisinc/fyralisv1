from __future__ import annotations

import hashlib
import json
from typing import Annotated, Literal, Protocol

from pydantic import Field, model_validator

from fyralis.code_index import CodeIndexAuthorityV1
from fyralis.connectors import (
    AcquisitionCaptureAttemptV1,
    AcquisitionInstallationV1,
    AcquisitionResourceV1,
    RawCaptureMessageV2,
    RawCaptureMessageV3,
    RawCustodyReceiptV2,
    RawCustodyReceiptV3,
    deserialize_raw_capture_message,
    raw_broker_message_bytes_v2,
    raw_broker_message_bytes_v3,
)
from fyralis.foundation import Contract, TenantId

PositiveInteger = Annotated[int, Field(ge=1)]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
CaptureId = Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]


class GitHubCodeRawObjectsV1(Protocol):
    def read(self, key: str) -> bytes: ...


class GitHubCodeAccessProjectorV1(Protocol):
    def reconcile_access(self, authority: CodeIndexAuthorityV1) -> None: ...


class GitHubCodeOverlayProjectorV1(Protocol):
    def reconcile(
        self,
        authority: CodeIndexAuthorityV1,
        *,
        open_pulls: tuple[tuple[int, int], ...],
    ) -> int: ...


class GitHubOpenPullInventoryV1(Contract):
    schema_version: Literal["github-open-pull-inventory-v1"] = "github-open-pull-inventory-v1"
    tenant_id: TenantId
    source_instance_id: str
    connector_installation_id: str
    installation_generation: PositiveInteger
    repository_id: PositiveInteger
    terminal_cursor_version: PositiveInteger
    capture_ids: tuple[CaptureId, ...]
    page_digests: tuple[Sha256Hex, ...]
    open_pull_numbers: tuple[PositiveInteger, ...]

    @model_validator(mode="after")
    def inventory_is_canonical(self) -> GitHubOpenPullInventoryV1:
        if self.open_pull_numbers != tuple(sorted(set(self.open_pull_numbers))):
            raise ValueError("GitHub open pull inventory must be unique and sorted")
        if not self.capture_ids or len(self.capture_ids) != len(self.page_digests):
            raise ValueError("GitHub open pull inventory page lineage is incomplete")
        return self


class GitHubCodeLifecycleReceiptV1(Contract):
    schema_version: Literal["github-code-lifecycle-receipt-v1"] = "github-code-lifecycle-receipt-v1"
    tenant_id: TenantId
    source_instance_id: str
    connector_installation_id: str
    installation_generation: PositiveInteger
    repository_ids: tuple[PositiveInteger, ...]
    open_pulls: tuple[str, ...]
    inventory_digest: Sha256Hex
    retired_overlay_count: int = Field(ge=0)


class GitHubCodeLifecycleCoordinatorV1:
    """Project one complete governed open-PR inventory into code visibility."""

    def __init__(
        self,
        code: GitHubCodeAccessProjectorV1,
        overlays: GitHubCodeOverlayProjectorV1,
    ) -> None:
        self._code = code
        self._overlays = overlays

    def reconcile(
        self,
        authority: CodeIndexAuthorityV1,
        *,
        inventories: tuple[GitHubOpenPullInventoryV1, ...],
    ) -> GitHubCodeLifecycleReceiptV1:
        authority = CodeIndexAuthorityV1.model_validate(
            authority.model_dump(mode="python"), strict=True
        )
        if type(inventories) is not tuple:
            raise TypeError("GitHub code lifecycle requires an exact inventory tuple")
        inventories = tuple(
            GitHubOpenPullInventoryV1.model_validate(item.model_dump(mode="python"), strict=True)
            for item in inventories
        )
        repository_ids = tuple(item.repository_id for item in inventories)
        expected = authority.allowed_repository_ids if authority.active else ()
        if repository_ids != expected:
            raise ValueError(
                "GitHub code lifecycle requires a complete allowed-Repository inventory"
            )
        if any(
            item.tenant_id != authority.tenant_id
            or item.source_instance_id != authority.source_instance_id
            or item.connector_installation_id != authority.connector_installation_id
            or item.installation_generation != authority.installation_generation
            for item in inventories
        ):
            raise PermissionError("GitHub open pull inventory generation is stale")
        open_pulls = tuple(
            sorted(
                (item.repository_id, pull)
                for item in inventories
                for pull in item.open_pull_numbers
            )
        )
        inventory_bytes = json.dumps(
            [item.model_dump(mode="json") for item in inventories],
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        self._code.reconcile_access(authority)
        retired = self._overlays.reconcile(authority, open_pulls=open_pulls)
        return GitHubCodeLifecycleReceiptV1(
            tenant_id=authority.tenant_id,
            source_instance_id=str(authority.source_instance_id),
            connector_installation_id=authority.connector_installation_id,
            installation_generation=authority.installation_generation,
            repository_ids=repository_ids,
            open_pulls=tuple(f"{repository}:{pull}" for repository, pull in open_pulls),
            inventory_digest=hashlib.sha256(inventory_bytes).hexdigest(),
            retired_overlay_count=retired,
        )


def build_github_open_pull_inventory_v1(
    installation: AcquisitionInstallationV1,
    resource: AcquisitionResourceV1,
    attempts: tuple[AcquisitionCaptureAttemptV1, ...],
    *,
    objects: GitHubCodeRawObjectsV1,
) -> GitHubOpenPullInventoryV1:
    """Build an overlay-retirement inventory only from one complete open-work cycle."""

    repository_id = _open_work_repository(resource)
    if (
        installation.tenant_id != resource.tenant_id
        or installation.source_instance_id != resource.source_instance_id
        or installation.connector_installation_id != resource.connector_installation_id
        or installation.installation_generation != resource.installation_generation
        or installation.source_type != "github"
    ):
        raise PermissionError("GitHub open pull resource authority does not match installation")
    if type(attempts) is not tuple or not attempts:
        raise ValueError("GitHub open pull inventory requires one complete cycle")
    pulls: set[int] = set()
    seen_resources: dict[int, bytes] = {}
    for index, attempt in enumerate(attempts):
        if (
            attempt.tenant_id != installation.tenant_id
            or attempt.source_instance_id != installation.source_instance_id
            or attempt.connector_installation_id != installation.connector_installation_id
            or attempt.installation_generation != installation.installation_generation
            or attempt.resource_id != resource.resource_id
            or attempt.lane != resource.lane
            or attempt.cursor_version_before != attempts[0].cursor_version_before + index
            or attempt.status != "complete"
            or attempt.receipt is None
            or (index < len(attempts) - 1 and attempt.cycle_complete)
            or (index == len(attempts) - 1 and not attempt.cycle_complete)
        ):
            raise ValueError("GitHub open pull inventory cycle is incomplete or incoherent")
        if isinstance(attempt.receipt, RawCustodyReceiptV3):
            message = deserialize_raw_capture_message(raw_broker_message_bytes_v3(attempt.receipt))
        elif isinstance(attempt.receipt, RawCustodyReceiptV2):
            message = deserialize_raw_capture_message(raw_broker_message_bytes_v2(attempt.receipt))
        else:
            raise ValueError("GitHub open pull inventory requires resource-bound raw custody")
        if not isinstance(message, (RawCaptureMessageV2, RawCaptureMessageV3)):
            raise ValueError("GitHub open pull inventory requires resource-bound raw capture")
        if (
            message.tenant_id != installation.tenant_id
            or message.source_instance_id != installation.source_instance_id
            or message.connector_installation_id != installation.connector_installation_id
            or message.installation_generation != installation.installation_generation
            or message.capture_id != attempt.capture_id
            or message.ingress_kind != "github_poll"
            or message.resource_kind != "github_open_work_items"
            or message.resource_id != resource.resource_id
            or message.stream_name != "fyralis.v1.raw.github"
            or message.object_content_digest != attempt.page_digest
        ):
            raise ValueError("GitHub open pull raw context does not match resource")
        raw = objects.read(message.object_key)
        if (
            hashlib.sha256(raw).hexdigest() != message.object_content_digest
            or len(raw) != message.object_content_length
        ):
            raise ValueError("GitHub open pull raw custody failed integrity verification")
        for item in _array_page(raw):
            provider_id = _positive(item.get("id"), "resource ID")
            canonical = json.dumps(
                item, ensure_ascii=False, sort_keys=True, separators=(",", ":")
            ).encode()
            previous = seen_resources.setdefault(provider_id, canonical)
            if previous != canonical:
                raise ValueError("GitHub open pull cycle repeated conflicting resource content")
            if _text(item.get("state"), "work state").casefold() != "open":
                raise ValueError("GitHub open pull cycle contains non-open work")
            if type(item.get("pull_request")) is dict:
                pulls.add(_positive(item.get("number"), "pull number"))
    return GitHubOpenPullInventoryV1(
        tenant_id=installation.tenant_id,
        source_instance_id=str(installation.source_instance_id),
        connector_installation_id=installation.connector_installation_id,
        installation_generation=installation.installation_generation,
        repository_id=repository_id,
        terminal_cursor_version=attempts[-1].cursor_version_before + 1,
        capture_ids=tuple(item.capture_id for item in attempts),
        page_digests=tuple(item.page_digest for item in attempts),
        open_pull_numbers=tuple(sorted(pulls)),
    )


def _open_work_repository(resource: AcquisitionResourceV1) -> int:
    parts = resource.resource_id.split("/")
    if (
        resource.lane.value != "live"
        or resource.range_start is not None
        or resource.range_end is not None
        or len(parts) != 4
        or parts[0] != "repository"
        or parts[2:]
        != [
            "open_work_items",
            "none",
        ]
    ):
        raise ValueError("GitHub open pull inventory requires an open-work resource")
    try:
        repository = int(parts[1])
    except ValueError as error:
        raise ValueError("GitHub open pull resource identity is malformed") from error
    if repository < 1:
        raise ValueError("GitHub open pull resource identity is malformed")
    return repository


def _array_page(raw: bytes) -> list[dict[str, object]]:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate GitHub open pull field")
            result[key] = value
        return result

    try:
        value = json.loads(raw, object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise ValueError("GitHub open pull page is malformed") from error
    if type(value) is not list or any(type(item) is not dict for item in value):
        raise ValueError("GitHub open pull page is malformed")
    return value


def _positive(value: object, label: str) -> int:
    if type(value) is not int or value < 1:
        raise ValueError(f"GitHub open pull {label} is malformed")
    return value


def _text(value: object, label: str) -> str:
    if type(value) is not str or not value.strip():
        raise ValueError(f"GitHub open pull {label} is malformed")
    return value
