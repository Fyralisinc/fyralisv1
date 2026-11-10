from __future__ import annotations

import hashlib

import pytest

from fyralis.connectors import (
    GoogleDriveChangePageV1,
    GoogleDriveChangeV1,
    GoogleDriveDiscoveredFileV1,
    GoogleDriveInstallationAuthorityV1,
    GoogleDriveRootInventoryV1,
    GoogleDriveStableRootInventoryV1,
    plan_google_drive_change_page_v1,
    resolve_google_drive_membership_v1,
)
from fyralis.connectors.google_drive.client import _authority_digest
from tests.connectors.test_google_drive_provider_free_inventory import _authority


def _stable(
    *,
    include_tracked: bool = True,
    authority: GoogleDriveInstallationAuthorityV1 | None = None,
) -> GoogleDriveStableRootInventoryV1:
    authority = _authority() if authority is None else authority
    shared_drive_id = authority.selected_roots[0].shared_drive_id
    root = GoogleDriveDiscoveredFileV1(
        file_id="folder-root",
        parent_file_id=None,
        shared_drive_id=shared_drive_id,
        name="Selected folder",
        mime_type="application/vnd.google-apps.folder",
        created_time="2026-09-01T01:02:03.456Z",
        modified_time="2026-10-06T04:05:06.123Z",
        depth=0,
    )
    tracked = GoogleDriveDiscoveredFileV1(
        file_id="doc-tracked",
        parent_file_id="folder-root",
        shared_drive_id=shared_drive_id,
        name="Tracked document",
        mime_type="application/vnd.google-apps.document",
        created_time="2026-09-01T01:02:03.456Z",
        modified_time="2026-10-06T04:05:06.123Z",
        depth=1,
    )
    files = (tracked, root) if include_tracked else (root,)
    inventory = GoogleDriveRootInventoryV1(
        authority_digest=_authority_digest(authority),
        root_file_id="folder-root",
        files=files,
        page_count=1,
        file_count=len(files),
        folder_count=1,
    )
    return GoogleDriveStableRootInventoryV1(
        authority_digest=_authority_digest(authority),
        inventory=inventory,
        start_page_token="token-10",
        new_start_page_token="token-11",
        change_page_count=1,
    )


def _page(*changes: GoogleDriveChangeV1) -> GoogleDriveChangePageV1:
    raw = b'{"kind":"drive#changeList"}'
    return GoogleDriveChangePageV1(
        installation_generation=3,
        root_file_id="folder-root",
        request_cursor="token-11",
        next_cursor="token-12",
        complete=True,
        changes=changes,
        raw_response=raw,
        raw_digest=hashlib.sha256(raw).hexdigest(),
    )


def test_change_plan_distinguishes_tracked_refresh_membership_inspection_and_restriction() -> None:
    authority = _authority()
    page = _page(
        GoogleDriveChangeV1(change_type="file", file_id="doc-tracked", removed=False),
        GoogleDriveChangeV1(change_type="file", file_id="doc-untracked", removed=False),
        GoogleDriveChangeV1(change_type="file", file_id="doc-tracked", removed=True),
        GoogleDriveChangeV1(change_type="file", file_id="doc-never-seen", removed=True),
    )

    plan = plan_google_drive_change_page_v1(page, _stable(), authority)

    assert [(item.change_sequence, item.action, item.file_id) for item in plan.actions] == [
        (0, "refresh_tracked_file", "doc-tracked"),
        (1, "inspect_file_membership", "doc-untracked"),
        (2, "restrict_tracked_file", "doc-tracked"),
    ]
    assert plan.untracked_removal_count == 1
    assert plan.change_page_digest == page.raw_digest


def test_change_plan_never_upgrades_removed_to_deleted() -> None:
    plan = plan_google_drive_change_page_v1(
        _page(GoogleDriveChangeV1(change_type="file", file_id="doc-tracked", removed=True)),
        _stable(),
        _authority(),
    )

    payload = plan.model_dump_json()
    assert plan.actions[0].action == "restrict_tracked_file"
    assert "delet" not in payload.lower()


def test_change_plan_is_bound_to_inventory_and_authority() -> None:
    authority = _authority()
    page = _page(GoogleDriveChangeV1(change_type="file", file_id="doc-tracked", removed=False))
    tracked = plan_google_drive_change_page_v1(page, _stable(), authority)
    untracked = plan_google_drive_change_page_v1(page, _stable(include_tracked=False), authority)

    assert tracked.inventory_digest != untracked.inventory_digest
    assert tracked.actions[0].action == "refresh_tracked_file"
    assert untracked.actions[0].action == "inspect_file_membership"

    changed = authority.model_copy(update={"installation_generation": 4})
    with pytest.raises(ValueError, match="authority does not match"):
        plan_google_drive_change_page_v1(page, _stable(), changed)
    escaped = _page(
        GoogleDriveChangeV1(
            change_type="file",
            file_id="doc-tracked",
            shared_drive_id="other-drive",
            removed=False,
        )
    )
    with pytest.raises(ValueError, match="selected drive"):
        plan_google_drive_change_page_v1(escaped, _stable(), authority)


def test_membership_resolution_uses_complete_successor_inventory_without_deletion_claim() -> None:
    authority = _authority()
    prior = _stable(include_tracked=False, authority=authority)
    plan = plan_google_drive_change_page_v1(
        _page(GoogleDriveChangeV1(change_type="file", file_id="doc-entered", removed=False)),
        prior,
        authority,
    )
    root = prior.inventory.files[0]
    entered = GoogleDriveDiscoveredFileV1(
        file_id="doc-entered",
        parent_file_id="folder-root",
        shared_drive_id=None,
        name="Entered document",
        mime_type="application/vnd.google-apps.document",
        created_time="2026-09-01T01:02:03.456Z",
        modified_time="2026-10-07T04:05:06.123Z",
        depth=1,
    )
    successor = GoogleDriveStableRootInventoryV1(
        authority_digest=prior.authority_digest,
        inventory=GoogleDriveRootInventoryV1(
            authority_digest=prior.authority_digest,
            root_file_id="folder-root",
            files=(entered, root),
            page_count=1,
            file_count=2,
            folder_count=1,
        ),
        start_page_token="token-12",
        new_start_page_token="token-13",
        change_page_count=1,
    )

    present = resolve_google_drive_membership_v1(
        plan,
        action_sequence=0,
        prior=prior,
        successor=successor,
        authority=authority,
    )
    absent = resolve_google_drive_membership_v1(
        plan,
        action_sequence=0,
        prior=prior,
        successor=prior.model_copy(
            update={"start_page_token": "token-12", "new_start_page_token": "token-13"}
        ),
        authority=authority,
    )

    assert present.disposition == "became_visible_in_selected_root"
    assert present.discovered_file == entered
    assert absent.disposition == "not_visible_in_selected_root"
    assert absent.discovered_file is None
    assert absent.requires_restriction is False
    assert "delet" not in absent.model_dump_json().lower()
    assert present.successor_inventory_digest != absent.successor_inventory_digest


def test_membership_resolution_detects_tracked_move_out_and_rejects_wrong_lineage() -> None:
    authority = _authority()
    prior = _stable(authority=authority)
    plan = plan_google_drive_change_page_v1(
        _page(GoogleDriveChangeV1(change_type="file", file_id="doc-tracked", removed=False)),
        prior,
        authority,
    )
    successor = _stable(include_tracked=False, authority=authority).model_copy(
        update={"start_page_token": "token-12", "new_start_page_token": "token-13"}
    )

    moved = resolve_google_drive_membership_v1(
        plan,
        action_sequence=0,
        prior=prior,
        successor=successor,
        authority=authority,
    )

    assert moved.disposition == "not_visible_in_selected_root"
    assert moved.requires_restriction is True
    with pytest.raises(ValueError, match="prior inventory"):
        resolve_google_drive_membership_v1(
            plan,
            action_sequence=0,
            prior=successor,
            successor=successor,
            authority=authority,
        )
    with pytest.raises(ValueError, match="successor inventory"):
        resolve_google_drive_membership_v1(
            plan,
            action_sequence=0,
            prior=prior,
            successor=successor.model_copy(
                update={
                    "authority_digest": "0" * 64,
                    "inventory": successor.inventory.model_copy(
                        update={"authority_digest": "0" * 64}
                    ),
                }
            ),
            authority=authority,
        )


def test_empty_change_page_produces_an_explicit_empty_plan() -> None:
    plan = plan_google_drive_change_page_v1(_page(), _stable(), _authority())

    assert plan.actions == ()
    assert plan.untracked_removal_count == 0


def test_shared_drive_change_refreshes_or_restricts_only_the_selected_drive() -> None:
    base = _authority()
    selected = base.selected_roots[0].model_copy(update={"shared_drive_id": "drive-atlas"})
    authority = base.model_copy(update={"selected_roots": (selected,)})
    page = _page(
        GoogleDriveChangeV1(change_type="drive", shared_drive_id="drive-atlas", removed=False),
        GoogleDriveChangeV1(change_type="drive", shared_drive_id="drive-atlas", removed=True),
    )

    plan = plan_google_drive_change_page_v1(page, _stable(authority=authority), authority)

    assert [item.action for item in plan.actions] == [
        "refresh_selected_root",
        "restrict_selected_root",
    ]
    with pytest.raises(ValueError, match="selected drive"):
        plan_google_drive_change_page_v1(page, _stable(), _authority())


def test_selected_my_drive_root_change_targets_the_whole_root() -> None:
    plan = plan_google_drive_change_page_v1(
        _page(GoogleDriveChangeV1(change_type="file", file_id="folder-root", removed=True)),
        _stable(),
        _authority(),
    )

    assert plan.actions[0].action == "restrict_selected_root"
    assert plan.actions[0].selected_root_file_id == "folder-root"
    assert plan.actions[0].file_id is None
