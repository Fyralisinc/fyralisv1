from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from typing import Annotated, Any, Literal

from psycopg import Connection
from pydantic import Field

from fyralis.app.authorization import AuthorizationCoordinator, ScopeAuthorizationV1
from fyralis.connectors.google_drive.client import _authority_digest
from fyralis.connectors.google_drive.lifecycle import GoogleDriveChangePlanV1
from fyralis.connectors.google_drive.types import (
    GoogleDriveId,
    GoogleDriveInstallationAuthorityV1,
    GoogleDriveStableRootInventoryV1,
)
from fyralis.foundation import Clock, Contract

ConnectionFactory = Callable[[], Connection[Any]]


class GoogleDriveLifecycleRestrictionReceiptV1(Contract):
    schema_version: Literal["google-drive-lifecycle-restriction-receipt-v1"] = (
        "google-drive-lifecycle-restriction-receipt-v1"
    )
    plan_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    authority_version: Annotated[int, Field(ge=1)]
    restricted_file_ids: tuple[GoogleDriveId, ...]
    deferred_action_sequences: tuple[Annotated[int, Field(ge=0)], ...]


class GoogleDriveLifecycleRestrictionService:
    """Apply only inventory-proven, fail-closed Drive access restrictions."""

    def __init__(self, connect: ConnectionFactory, *, clock: Clock | None = None) -> None:
        self._authorization = AuthorizationCoordinator(connect, clock=clock)

    def execute(
        self,
        plan: GoogleDriveChangePlanV1,
        *,
        stable: GoogleDriveStableRootInventoryV1,
        authority: GoogleDriveInstallationAuthorityV1,
        authority_version: int,
    ) -> GoogleDriveLifecycleRestrictionReceiptV1:
        value = GoogleDriveChangePlanV1.model_validate(
            plan.model_dump(mode="python"), strict=True
        )
        inventory = GoogleDriveStableRootInventoryV1.model_validate(
            stable.model_dump(mode="python"), strict=True
        )
        trusted = GoogleDriveInstallationAuthorityV1.model_validate(
            authority.model_dump(mode="python"), strict=True
        )
        if authority_version < 1:
            raise ValueError("Google Drive authority version must be positive")
        authority_digest = _authority_digest(trusted)
        inventory_digest = _digest(inventory.inventory.model_dump(mode="json"))
        if (
            not trusted.enabled
            or value.authority_digest != authority_digest
            or value.installation_generation != trusted.installation_generation
            or inventory.authority_digest != authority_digest
            or inventory.inventory.authority_digest != authority_digest
            or value.root_file_id != inventory.inventory.root_file_id
            or value.inventory_digest != inventory_digest
        ):
            raise ValueError("Google Drive lifecycle authority does not match exact inventory")
        selected = next(
            (
                item
                for item in trusted.selected_roots
                if item.root_file_id == inventory.inventory.root_file_id
            ),
            None,
        )
        if selected is None or any(
            item.shared_drive_id != selected.shared_drive_id for item in inventory.inventory.files
        ):
            raise ValueError("Google Drive lifecycle authority does not match selected root")

        tracked = {item.file_id for item in inventory.inventory.files}
        restricted: set[GoogleDriveId] = set()
        deferred: list[int] = []
        for action in value.actions:
            if action.action == "restrict_tracked_file":
                assert action.file_id is not None
                if action.file_id not in tracked:
                    raise ValueError(
                        "Google Drive restriction targets a file outside the exact inventory"
                    )
                restricted.add(action.file_id)
            elif action.action == "restrict_selected_root":
                if action.selected_root_file_id != inventory.inventory.root_file_id:
                    raise ValueError("Google Drive restriction targets a different selected root")
                restricted.update(tracked)
            else:
                deferred.append(action.change_sequence)

        restricted_file_ids = tuple(sorted(restricted))
        self._authorization.record_scope_access_batch(
            tuple(
                ScopeAuthorizationV1(
                    tenant_id=trusted.tenant_id,
                    source_instance_id=trusted.source_instance_id,
                    scope_kind="primary",
                    reference_namespace="google_drive.file.id",
                    reference_value=file_id,
                    authority_version=authority_version,
                    access_state="revoked",
                    required_compartments=frozenset(),
                )
                for file_id in restricted_file_ids
            )
        )
        return GoogleDriveLifecycleRestrictionReceiptV1(
            plan_digest=_digest(value.model_dump(mode="json")),
            authority_version=authority_version,
            restricted_file_ids=restricted_file_ids,
            deferred_action_sequences=tuple(deferred),
        )


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
