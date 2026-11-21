"""Provider-backed verification of reviewed Google Drive user and group identities."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol
from urllib.parse import quote

from fyralis.connectors import (
    GOOGLE_DIRECTORY_GROUP_READONLY_SCOPE,
    GOOGLE_DIRECTORY_USER_READONLY_SCOPE,
    GOOGLE_DRIVE_READONLY_SCOPE,
    GoogleDriveOnboardingTemplateV1,
    GoogleDrivePermissionBindingV1,
    GoogleWorkspaceDwdTokenIssuerV1,
    SourceHttpClient,
    google_workspace_directory_dwd_client_v1,
)


class GoogleDrivePermissionAuthorityError(ValueError):
    """Safe provider identity failure without credentials or response content."""


class _Worker(Protocol):
    def process_one(self, *, now: datetime) -> object | None: ...


@dataclass(slots=True)
class GoogleDrivePermissionReassessmentWorkerV1:
    """Revalidate current identity authority before allowing another acquisition unit."""

    worker: _Worker
    verify_current: Callable[[], None]
    interval: timedelta
    last_verified_at: datetime | None = None

    def __post_init__(self) -> None:
        if self.interval <= timedelta(0):
            raise ValueError("Google Drive reassessment interval must be positive")

    def process_one(self, *, now: datetime) -> object | None:
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("Google Drive reassessment time must be timezone-aware")
        last = self.last_verified_at
        if last is None or now < last or now - last >= self.interval:
            self.verify_current()
            self.last_verified_at = now
        return self.worker.process_one(now=now)


@dataclass(frozen=True, slots=True)
class GoogleDriveVerifiedPermissionAuthorityV1:
    provider_principal_id: str
    bindings: tuple[GoogleDrivePermissionBindingV1, ...]


def _object(value: object, *, label: str) -> dict[str, object]:
    if type(value) is not dict:
        raise GoogleDrivePermissionAuthorityError(f"Google Drive returned malformed {label}")
    return value


def _text(value: object, *, label: str) -> str:
    if type(value) is not str or not value.strip() or len(value) > 4096:
        raise GoogleDrivePermissionAuthorityError(f"Google Drive returned malformed {label}")
    return value


def verify_google_drive_permission_authority_v1(
    *,
    issuer: GoogleWorkspaceDwdTokenIssuerV1,
    template: GoogleDriveOnboardingTemplateV1,
    directory_base_url: str,
    directory_customer_id: str,
    administrator_subject: str,
    impersonation_subject: str,
    directory_max_pages: int,
) -> GoogleDriveVerifiedPermissionAuthorityV1:
    """Resolve exact provider permission IDs after Directory user/group validation."""
    administrator = administrator_subject.casefold()
    subject = impersonation_subject.casefold()
    authority = issuer.authority
    required_scopes = {
        GOOGLE_DIRECTORY_GROUP_READONLY_SCOPE,
        GOOGLE_DIRECTORY_USER_READONLY_SCOPE,
        GOOGLE_DRIVE_READONLY_SCOPE,
    }
    if (
        template.tenant_id != authority.tenant_id
        or administrator not in authority.allowed_subjects
        or subject not in authority.allowed_subjects
        or not required_scopes <= set(authority.granted_scopes)
    ):
        raise GoogleDrivePermissionAuthorityError(
            "Google Drive permission authority does not match DWD"
        )
    try:
        directory = google_workspace_directory_dwd_client_v1(
            base_url=directory_base_url,
            customer_id=directory_customer_id,
            administrator_subject=administrator,
            issuer=issuer,
            max_pages=directory_max_pages,
            include_groups=True,
        )
        users = directory.discover_users()
        groups = directory.discover_groups()
        active_users = {
            user.primary_email for user in users.users if not user.suspended and not user.archived
        }
        available_groups = {group.primary_email for group in groups.groups}
        requested_users = {
            binding.email_address
            for binding in template.directory_bindings
            if binding.grantee_type == "user"
        }
        requested_groups = {
            binding.email_address
            for binding in template.directory_bindings
            if binding.grantee_type == "group"
        }
        if (
            administrator not in active_users
            or subject not in active_users
            or not requested_users <= active_users
            or not requested_groups <= available_groups
        ):
            raise GoogleDrivePermissionAuthorityError(
                "Google Drive reviewed identity is inactive or absent from Directory"
            )
        scopes = (GOOGLE_DRIVE_READONLY_SCOPE,)
        http = SourceHttpClient(
            base_url=template.drive_base_url,
            credential=issuer.credential(subject, scopes),
            credential_refresh=issuer.refreshing_credential(subject, scopes),
            limits=template.http_limits,
        )
        about = _object(
            http.get("/drive/v3/about", query={"fields": "user(permissionId)"}).payload,
            label="provider identity",
        )
        user = _object(about.get("user"), label="provider user")
        provider_principal_id = _text(user.get("permissionId"), label="provider permission ID")
        bindings: list[GoogleDrivePermissionBindingV1] = []
        for binding in template.directory_bindings:
            payload = _object(
                http.get(
                    f"/drive/v2/permissionIds/{quote(binding.email_address, safe='')}"
                ).payload,
                label="permission identity",
            )
            if set(payload) != {"kind", "id"} or payload.get("kind") != "drive#permissionId":
                raise GoogleDrivePermissionAuthorityError(
                    "Google Drive permission identity is malformed"
                )
            bindings.append(
                GoogleDrivePermissionBindingV1(
                    permission_id=_text(payload.get("id"), label="permission ID"),
                    grantee_type=binding.grantee_type,
                    fyralis_subject_id=binding.fyralis_subject_id,
                    provider_email_address=binding.email_address,
                )
            )
        resolved = tuple(bindings)
        if len({item.permission_id for item in resolved}) != len(resolved):
            raise GoogleDrivePermissionAuthorityError(
                "Google Drive permission identities are not unique"
            )
        subject_bindings = tuple(
            binding
            for binding in resolved
            if binding.grantee_type == "user"
            and binding.provider_email_address == subject
            and binding.permission_id == provider_principal_id
        )
        if len(subject_bindings) != 1:
            raise GoogleDrivePermissionAuthorityError(
                "Google Drive subject permission identity differs"
            )
        return GoogleDriveVerifiedPermissionAuthorityV1(
            provider_principal_id=provider_principal_id,
            bindings=resolved,
        )
    except GoogleDrivePermissionAuthorityError:
        raise
    except Exception as error:
        raise GoogleDrivePermissionAuthorityError(
            "Google Drive permission authority verification failed safely"
        ) from error


__all__ = [
    "GoogleDrivePermissionAuthorityError",
    "GoogleDrivePermissionReassessmentWorkerV1",
    "GoogleDriveVerifiedPermissionAuthorityV1",
    "verify_google_drive_permission_authority_v1",
]
