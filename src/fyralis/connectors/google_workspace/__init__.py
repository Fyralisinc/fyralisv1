from fyralis.connectors.google_workspace.composition import (
    gmail_dwd_client_v1,
    google_calendar_dwd_client_v1,
    google_drive_dwd_client_v1,
    google_workspace_directory_dwd_client_v1,
)
from fyralis.connectors.google_workspace.directory import (
    GoogleWorkspaceDirectoryClientV1,
    GoogleWorkspaceDirectoryError,
    GoogleWorkspaceDirectoryGroupInventoryV1,
    GoogleWorkspaceDirectoryGroupV1,
    GoogleWorkspaceDirectoryInventoryV1,
    GoogleWorkspaceDirectoryUserV1,
)
from fyralis.connectors.google_workspace.dwd import (
    GOOGLE_DIRECTORY_GROUP_READONLY_SCOPE,
    GOOGLE_DIRECTORY_USER_READONLY_SCOPE,
    GOOGLE_DRIVE_READONLY_SCOPE,
    GOOGLE_WORKSPACE_DWD_READONLY_SCOPES,
    GoogleWorkspaceDwdAuthorityV1,
    GoogleWorkspaceDwdError,
    GoogleWorkspaceDwdKeyReferenceV1,
    GoogleWorkspaceDwdTokenIssuerV1,
)

__all__ = [
    "GOOGLE_DIRECTORY_GROUP_READONLY_SCOPE",
    "GOOGLE_DIRECTORY_USER_READONLY_SCOPE",
    "GOOGLE_DRIVE_READONLY_SCOPE",
    "GOOGLE_WORKSPACE_DWD_READONLY_SCOPES",
    "GoogleWorkspaceDirectoryClientV1",
    "GoogleWorkspaceDirectoryError",
    "GoogleWorkspaceDirectoryGroupInventoryV1",
    "GoogleWorkspaceDirectoryGroupV1",
    "GoogleWorkspaceDirectoryInventoryV1",
    "GoogleWorkspaceDirectoryUserV1",
    "GoogleWorkspaceDwdAuthorityV1",
    "GoogleWorkspaceDwdError",
    "GoogleWorkspaceDwdKeyReferenceV1",
    "GoogleWorkspaceDwdTokenIssuerV1",
    "gmail_dwd_client_v1",
    "google_calendar_dwd_client_v1",
    "google_drive_dwd_client_v1",
    "google_workspace_directory_dwd_client_v1",
]
