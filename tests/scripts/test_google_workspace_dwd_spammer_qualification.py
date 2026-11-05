from __future__ import annotations

import pytest

from fyralis.connectors.google_workspace import (
    GoogleWorkspaceDirectoryInventoryV1,
    GoogleWorkspaceDirectoryUserV1,
)
from scripts.run_google_workspace_dwd_spammer_qualification import (
    _validate_directory_selection,
)


def inventory(*users: GoogleWorkspaceDirectoryUserV1) -> GoogleWorkspaceDirectoryInventoryV1:
    return GoogleWorkspaceDirectoryInventoryV1(users=users, page_count=1)


def user(email: str, *, suspended: bool = False) -> GoogleWorkspaceDirectoryUserV1:
    return GoogleWorkspaceDirectoryUserV1(
        provider_user_id=f"id-{email}",
        primary_email=email,
        full_name="Synthetic User",
        is_admin=False,
        suspended=suspended,
        archived=False,
        org_unit_path="/",
    )


def test_selected_subjects_must_be_source_grounded_and_active() -> None:
    _validate_directory_selection(inventory(user("alice@example.com")), ("alice@example.com",))
    with pytest.raises(ValueError, match="absent"):
        _validate_directory_selection(inventory(user("alice@example.com")), ("bob@example.com",))
    with pytest.raises(ValueError, match="not active"):
        _validate_directory_selection(
            inventory(user("alice@example.com", suspended=True)),
            ("alice@example.com",),
        )
