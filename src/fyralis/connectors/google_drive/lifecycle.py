from __future__ import annotations

import hashlib
import json
from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.foundation import Contract

from .client import _authority_digest
from .types import (
    GoogleDriveChangePageV1,
    GoogleDriveDiscoveredFileV1,
    GoogleDriveId,
    GoogleDriveInstallationAuthorityV1,
    GoogleDriveStableRootInventoryV1,
)

GoogleDriveLifecycleActionKindV1 = Literal[
    "refresh_tracked_file",
    "inspect_file_membership",
    "restrict_tracked_file",
    "refresh_selected_root",
    "restrict_selected_root",
]


class GoogleDriveLifecycleActionV1(Contract):
    change_sequence: Annotated[int, Field(ge=0)]
    action: GoogleDriveLifecycleActionKindV1
    file_id: GoogleDriveId | None = None
    selected_root_file_id: GoogleDriveId | None = None
    shared_drive_id: GoogleDriveId | None = None

    @model_validator(mode="after")
    def identity_matches_action(self) -> GoogleDriveLifecycleActionV1:
        if self.action in {
            "refresh_tracked_file",
            "inspect_file_membership",
            "restrict_tracked_file",
        }:
            if (
                self.file_id is None
                or self.selected_root_file_id is not None
                or self.shared_drive_id is not None
            ):
                raise ValueError("Google Drive file lifecycle action identity is malformed")
        elif self.selected_root_file_id is None or self.file_id is not None:
            raise ValueError("Google Drive root lifecycle action identity is malformed")
        return self


class GoogleDriveChangePlanV1(Contract):
    schema_version: Literal["google-drive-change-plan-v1"] = "google-drive-change-plan-v1"
    authority_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    installation_generation: Annotated[int, Field(ge=1)]
    root_file_id: GoogleDriveId
    inventory_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    change_page_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    source_change_count: Annotated[int, Field(ge=0)]
    untracked_removal_count: Annotated[int, Field(ge=0)]
    actions: tuple[GoogleDriveLifecycleActionV1, ...]

    @model_validator(mode="after")
    def counts_and_order_match(self) -> GoogleDriveChangePlanV1:
        sequences = tuple(action.change_sequence for action in self.actions)
        if sequences != tuple(sorted(set(sequences))):
            raise ValueError("Google Drive lifecycle action order is malformed")
        if self.source_change_count != len(self.actions) + self.untracked_removal_count:
            raise ValueError("Google Drive lifecycle plan counts are malformed")
        if any(
            (action.action.endswith("selected_root"))
            != (action.selected_root_file_id == self.root_file_id)
            or (not action.action.endswith("selected_root") and action.file_id == self.root_file_id)
            for action in self.actions
        ):
            raise ValueError("Google Drive lifecycle action root identity is malformed")
        return self


GoogleDriveMembershipDispositionV1 = Literal[
    "became_visible_in_selected_root",
    "remains_visible_in_selected_root",
    "not_visible_in_selected_root",
]


class GoogleDriveMembershipResolutionV1(Contract):
    schema_version: Literal["google-drive-membership-resolution-v1"] = (
        "google-drive-membership-resolution-v1"
    )
    plan_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    action_sequence: Annotated[int, Field(ge=0)]
    file_id: GoogleDriveId
    prior_inventory_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    successor_inventory_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    successor_stable_inventory_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    disposition: GoogleDriveMembershipDispositionV1
    prior_tracked: bool
    discovered_file: GoogleDriveDiscoveredFileV1 | None = None
    requires_restriction: bool

    @model_validator(mode="after")
    def disposition_matches_file(self) -> GoogleDriveMembershipResolutionV1:
        present = self.disposition != "not_visible_in_selected_root"
        if present != (self.discovered_file is not None):
            raise ValueError("Google Drive membership result file is malformed")
        if self.requires_restriction != (
            self.prior_tracked and self.disposition == "not_visible_in_selected_root"
        ):
            raise ValueError("Google Drive membership restriction result is malformed")
        return self


def plan_google_drive_change_page_v1(
    page: GoogleDriveChangePageV1,
    stable: GoogleDriveStableRootInventoryV1,
    authority: GoogleDriveInstallationAuthorityV1,
) -> GoogleDriveChangePlanV1:
    authority_digest = _authority_digest(authority)
    if (
        page.installation_generation != authority.installation_generation
        or stable.authority_digest != authority_digest
        or stable.inventory.authority_digest != authority_digest
        or page.root_file_id != stable.inventory.root_file_id
    ):
        raise ValueError("Google Drive change authority does not match inventory")
    root = next(
        (item for item in authority.selected_roots if item.root_file_id == page.root_file_id),
        None,
    )
    if root is None:
        raise ValueError("Google Drive change authority does not match selected root")
    if any(item.shared_drive_id != root.shared_drive_id for item in stable.inventory.files):
        raise ValueError("Google Drive inventory does not match selected drive")

    tracked = {item.file_id for item in stable.inventory.files}
    actions: list[GoogleDriveLifecycleActionV1] = []
    untracked_removals = 0
    for sequence, change in enumerate(page.changes):
        if change.change_type == "drive":
            if root.shared_drive_id is None or change.shared_drive_id != root.shared_drive_id:
                raise ValueError("Google Drive change authority does not match selected drive")
            actions.append(
                GoogleDriveLifecycleActionV1(
                    change_sequence=sequence,
                    action=(
                        "restrict_selected_root" if change.removed else "refresh_selected_root"
                    ),
                    selected_root_file_id=root.root_file_id,
                    shared_drive_id=change.shared_drive_id,
                )
            )
            continue

        assert change.file_id is not None
        if change.shared_drive_id != root.shared_drive_id:
            raise ValueError("Google Drive change authority does not match selected drive")
        if change.file_id == root.root_file_id:
            actions.append(
                GoogleDriveLifecycleActionV1(
                    change_sequence=sequence,
                    action=(
                        "restrict_selected_root" if change.removed else "refresh_selected_root"
                    ),
                    selected_root_file_id=root.root_file_id,
                    shared_drive_id=root.shared_drive_id,
                )
            )
            continue
        is_tracked = change.file_id in tracked
        if change.removed and not is_tracked:
            untracked_removals += 1
            continue
        action: GoogleDriveLifecycleActionKindV1
        if change.removed:
            action = "restrict_tracked_file"
        elif is_tracked:
            action = "refresh_tracked_file"
        else:
            action = "inspect_file_membership"
        actions.append(
            GoogleDriveLifecycleActionV1(
                change_sequence=sequence,
                action=action,
                file_id=change.file_id,
            )
        )

    return GoogleDriveChangePlanV1(
        authority_digest=authority_digest,
        installation_generation=authority.installation_generation,
        root_file_id=page.root_file_id,
        inventory_digest=_digest(stable.inventory.model_dump(mode="json")),
        change_page_digest=page.raw_digest,
        source_change_count=len(page.changes),
        untracked_removal_count=untracked_removals,
        actions=tuple(actions),
    )


def resolve_google_drive_membership_v1(
    plan: GoogleDriveChangePlanV1,
    *,
    action_sequence: int,
    prior: GoogleDriveStableRootInventoryV1,
    successor: GoogleDriveStableRootInventoryV1,
    authority: GoogleDriveInstallationAuthorityV1,
) -> GoogleDriveMembershipResolutionV1:
    value = GoogleDriveChangePlanV1.model_validate(
        plan.model_dump(mode="python"), strict=True
    )
    old = GoogleDriveStableRootInventoryV1.model_validate(
        prior.model_dump(mode="python"), strict=True
    )
    new = GoogleDriveStableRootInventoryV1.model_validate(
        successor.model_dump(mode="python"), strict=True
    )
    trusted = GoogleDriveInstallationAuthorityV1.model_validate(
        authority.model_dump(mode="python"), strict=True
    )
    authority_digest = _authority_digest(trusted)
    prior_digest = _digest(old.inventory.model_dump(mode="json"))
    successor_digest = _digest(new.inventory.model_dump(mode="json"))
    prior_stable_digest = _digest(old.model_dump(mode="json"))
    successor_stable_digest = _digest(new.model_dump(mode="json"))
    if (
        not trusted.enabled
        or value.authority_digest != authority_digest
        or value.installation_generation != trusted.installation_generation
        or value.root_file_id != old.inventory.root_file_id
        or value.inventory_digest != prior_digest
        or old.authority_digest != authority_digest
        or old.inventory.authority_digest != authority_digest
    ):
        raise ValueError("Google Drive membership plan does not match prior inventory")
    selected = next(
        (item for item in trusted.selected_roots if item.root_file_id == value.root_file_id), None
    )
    if (
        selected is None
        or new.authority_digest != authority_digest
        or new.inventory.authority_digest != authority_digest
        or new.inventory.root_file_id != value.root_file_id
        or successor_stable_digest == prior_stable_digest
        or any(
            item.shared_drive_id != selected.shared_drive_id for item in new.inventory.files
        )
    ):
        raise ValueError("Google Drive membership successor inventory is not exact")
    action = next(
        (item for item in value.actions if item.change_sequence == action_sequence), None
    )
    if (
        action is None
        or action.file_id is None
        or action.action not in {"inspect_file_membership", "refresh_tracked_file"}
    ):
        raise ValueError("Google Drive lifecycle action does not support membership resolution")
    prior_file = next(
        (item for item in old.inventory.files if item.file_id == action.file_id), None
    )
    if (action.action == "inspect_file_membership") == (prior_file is not None):
        raise ValueError("Google Drive membership action does not match prior inventory")
    discovered = next(
        (item for item in new.inventory.files if item.file_id == action.file_id), None
    )
    if discovered is None:
        disposition: GoogleDriveMembershipDispositionV1 = "not_visible_in_selected_root"
    elif action.action == "inspect_file_membership":
        disposition = "became_visible_in_selected_root"
    else:
        disposition = "remains_visible_in_selected_root"
    return GoogleDriveMembershipResolutionV1(
        plan_digest=_digest(value.model_dump(mode="json")),
        action_sequence=action.change_sequence,
        file_id=action.file_id,
        prior_inventory_digest=prior_digest,
        successor_inventory_digest=successor_digest,
        successor_stable_inventory_digest=successor_stable_digest,
        disposition=disposition,
        prior_tracked=prior_file is not None,
        discovered_file=discovered,
        requires_restriction=(
            prior_file is not None and disposition == "not_visible_in_selected_root"
        ),
    )


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
