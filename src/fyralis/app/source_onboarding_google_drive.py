"""Source-owned Google Drive DWD setup with explicit trusted-root scope."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from pathlib import Path
from urllib.parse import quote

from pydantic import SecretStr

from fyralis.app.source_connection_catalog import SourceSetupMode
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionGenerationError,
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_onboarding import TrialOnboardingError, write_private_contract
from fyralis.app.source_onboarding_credential_bridge import SourceOnboardingCredentialBridgeV1
from fyralis.connectors import (
    GOOGLE_DIRECTORY_GROUP_READONLY_SCOPE,
    GOOGLE_DIRECTORY_USER_READONLY_SCOPE,
    GOOGLE_DRIVE_READONLY_SCOPE,
    GoogleDriveOnboardingTemplateV1,
    GoogleDrivePermissionBindingV1,
    GoogleDrivePermissionPolicyV1,
    GoogleDriveProviderFreeConfigV1,
    GoogleDriveTrustedRootV1,
    GoogleWorkspaceDwdAuthorityV1,
    GoogleWorkspaceDwdTokenIssuerV1,
    SourceHttpClient,
    google_drive_authority_digest_v1,
    google_workspace_directory_dwd_client_v1,
)


def _object(value: object, *, label: str) -> dict[str, object]:
    if type(value) is not dict:
        raise TrialOnboardingError(f"Google Drive returned malformed {label}")
    return value


def _text(value: object, *, label: str) -> str:
    if type(value) is not str or not value.strip() or len(value) > 4096:
        raise TrialOnboardingError(f"Google Drive returned malformed {label}")
    return value


class GoogleDriveSourceOnboardingBridgeV1:
    """One independently activated Drive installation under a Workspace DWD authority."""

    def __init__(
        self,
        *,
        lifecycle: SourceConnectionLifecycleV1,
        authority: GoogleWorkspaceDwdAuthorityV1,
        current_authority: Callable[[], GoogleWorkspaceDwdAuthorityV1],
        resolve_secret: Callable[[SourceSecretReferenceV1], SecretStr],
        configuration: GoogleDriveOnboardingTemplateV1,
        directory_base_url: str,
        directory_customer_id: str,
        administrator_subject: str,
        impersonation_subject: str,
        disabled_configuration_path: Path,
        activation_directory: Path,
        directory_max_pages: int = 10,
    ) -> None:
        snapshot = lifecycle.snapshot
        if (
            not authority.enabled
            or configuration.tenant_id != authority.tenant_id
            or configuration.connector_installation_id != snapshot.connector_installation_id
            or configuration.installation_generation != snapshot.installation_generation
            or administrator_subject.casefold() not in authority.allowed_subjects
            or impersonation_subject.casefold() not in authority.allowed_subjects
            or not {
                GOOGLE_DIRECTORY_GROUP_READONLY_SCOPE,
                GOOGLE_DIRECTORY_USER_READONLY_SCOPE,
                GOOGLE_DRIVE_READONLY_SCOPE,
            }
            <= set(authority.granted_scopes)
        ):
            raise TrialOnboardingError("Google Drive setup authority does not match configuration")
        if not disabled_configuration_path.is_absolute() or not activation_directory.is_absolute():
            raise ValueError("Google Drive setup paths must be absolute")
        self.lifecycle = lifecycle
        self._authority = authority
        self._current_authority = current_authority
        self._template = configuration
        self._reference = SourceSecretReferenceV1(secret_id=authority.key_reference.secret_id)
        self._issuer = GoogleWorkspaceDwdTokenIssuerV1(
            authority,
            key_loader=lambda reference: resolve_secret(
                SourceSecretReferenceV1(secret_id=reference.secret_id)
            ),
            current_authority=current_authority,
        )
        self._directory_base_url = directory_base_url
        self._customer_id = directory_customer_id
        self._administrator = administrator_subject.casefold()
        self._subject = impersonation_subject.casefold()
        matching_subject = tuple(
            binding
            for binding in self._template.directory_bindings
            if binding.grantee_type == "user" and binding.email_address == self._subject
        )
        if len(matching_subject) != 1:
            raise TrialOnboardingError(
                "Google Drive impersonation subject needs one reviewed user binding"
            )
        self._directory_max_pages = directory_max_pages
        self._disabled_path = disabled_configuration_path
        self._enabled_path = activation_directory / "google-drive-installation.json"
        self._enabled_policy_path = activation_directory / "google-drive-permission-policy.json"
        self._available: tuple[str, ...] = ()
        self._available_roots: dict[str, GoogleDriveTrustedRootV1] = {}
        self._provider_principal_id: str | None = None
        self._provider_bindings: tuple[GoogleDrivePermissionBindingV1, ...] = ()
        self._bridge = SourceOnboardingCredentialBridgeV1(
            lifecycle=lifecycle,
            setup_mode=SourceSetupMode.ENTERPRISE_DELEGATION,
            verify_authority=self._verify,
            discover_scope=self._discover,
            select_scope=self._select,
            run_bounded_canary=self._canary,
        )
        if snapshot.state not in {
            SourceConnectionStateV1.SETUP,
            SourceConnectionStateV1.AUTHORIZATION_READY,
        }:
            self._assert_current()
            self._verify(self._reference)
            if snapshot.state is SourceConnectionStateV1.AUTHORITY_VERIFIED:
                self._bridge.discover(installation_generation=snapshot.installation_generation)
            else:
                self._validate_selected()
                self._read_exact(self._disabled_path, enabled=False)
                if snapshot.state in {
                    SourceConnectionStateV1.ACTIVE,
                    SourceConnectionStateV1.HEALTHY,
                }:
                    self._read_exact(self._enabled_path, enabled=True)
                    self._read_exact_policy()

    @property
    def impersonation_subject(self) -> str:
        return self._subject

    @property
    def available_roots(self) -> tuple[tuple[str, str], ...]:
        return tuple(
            (value, self._available_roots[value].display_name) for value in self._available
        )

    @property
    def access_mapping(self) -> tuple[tuple[str, str, str, str], ...]:
        """Reviewed email/type, provider permission ID and Fyralis access subject."""

        by_subject = {
            (item.grantee_type, item.fyralis_subject_id): item.permission_id
            for item in self._permission_bindings()
        }
        return tuple(
            (
                binding.email_address,
                binding.grantee_type,
                by_subject[(binding.grantee_type, binding.fyralis_subject_id)],
                binding.fyralis_subject_id,
            )
            for binding in self._template.directory_bindings
        )

    def connect(self, *, installation_generation: int) -> tuple[str, ...]:
        self._check_generation(installation_generation)
        if self.lifecycle.snapshot.state is SourceConnectionStateV1.SETUP:
            self._bridge.accept_secret_reference(
                installation_generation=installation_generation, secret_reference=self._reference
            )
        self._bridge.verify_authority(installation_generation=installation_generation)
        return self._bridge.discover(installation_generation=installation_generation)

    def select_roots(
        self, *, installation_generation: int, root_file_ids: tuple[str, ...]
    ) -> tuple[str, ...]:
        return self._bridge.select(
            installation_generation=installation_generation, scope_ids=root_file_ids
        )

    def run_canary(self, *, installation_generation: int) -> int:
        return self._bridge.run_canary(installation_generation=installation_generation)

    def mark_ready(self, *, installation_generation: int) -> None:
        self._check_generation(installation_generation)
        self._assert_current()
        self._read_exact(self._disabled_path, enabled=False)
        self.lifecycle.record_ready(installation_generation=installation_generation)

    def activate(self, *, installation_generation: int) -> None:
        self._check_generation(installation_generation)
        if self.lifecycle.snapshot.state is not SourceConnectionStateV1.READY:
            raise TrialOnboardingError("Google Drive canary must be reviewed before activation")
        self._verify(self._reference)
        self._validate_selected()
        configuration = self._read_exact(self._disabled_path, enabled=False)
        self._assert_current()
        write_private_contract(
            self._enabled_path,
            configuration.model_copy(
                update={"authority": configuration.authority.model_copy(update={"enabled": True})}
            ),
        )
        write_private_contract(self._enabled_policy_path, self._permission_policy())
        self.lifecycle.activate(installation_generation=installation_generation)

    def _check_generation(self, generation: int) -> None:
        if generation != self.lifecycle.snapshot.installation_generation:
            raise SourceConnectionGenerationError("Google Drive installation generation differs")

    def _authority_reference(self) -> str:
        raw = (
            self._authority.model_dump_json()
            + "\n"
            + self._template.model_dump_json()
            + "\n"
            + self._subject
        )
        return "google-dwd-drive:" + hashlib.sha256(raw.encode()).hexdigest()

    def _permission_policy(self) -> GoogleDrivePermissionPolicyV1:
        authority = self._expected(
            self.lifecycle.snapshot.selected_scope_ids, enabled=True
        ).authority
        return GoogleDrivePermissionPolicyV1(
            authority_digest=google_drive_authority_digest_v1(authority),
            tenant_id=authority.tenant_id,
            source_instance_id=authority.source_instance_id,
            connector_installation_id=authority.connector_installation_id,
            installation_generation=authority.installation_generation,
            policy_version=f"workspace-dwd-generation-{authority.installation_generation}",
            bindings=self._permission_bindings(),
        )

    def _read_exact_policy(self) -> GoogleDrivePermissionPolicyV1:
        try:
            if (
                self._enabled_policy_path.is_symlink()
                or not self._enabled_policy_path.is_file()
                or self._enabled_policy_path.stat().st_mode & 0o077
                or self._enabled_policy_path.stat().st_size > 1_048_576
            ):
                raise ValueError("unprotected permission policy")
            policy = GoogleDrivePermissionPolicyV1.model_validate_json(
                self._enabled_policy_path.read_bytes(), strict=True
            )
            if policy != self._permission_policy():
                raise ValueError("changed permission policy")
            return policy
        except Exception as error:
            raise TrialOnboardingError(
                "Google Drive permission mapping does not match reviewed authority"
            ) from error

    def _assert_current(self) -> None:
        snapshot = self.lifecycle.snapshot
        if (
            self._current_authority() != self._authority
            or snapshot.secret_reference != self._reference
            or (
                snapshot.authority_reference is not None
                and snapshot.authority_reference != self._authority_reference()
            )
        ):
            raise TrialOnboardingError("Google Drive DWD setup authority changed")

    def _http(self) -> SourceHttpClient:
        scopes = (GOOGLE_DRIVE_READONLY_SCOPE,)
        return SourceHttpClient(
            base_url=self._template.drive_base_url,
            credential=self._issuer.credential(self._subject, scopes),
            credential_refresh=self._issuer.refreshing_credential(self._subject, scopes),
            limits=self._template.http_limits,
        )

    def _verify(self, reference: SourceSecretReferenceV1) -> str:
        self._assert_current()
        if reference != self._reference:
            raise TrialOnboardingError("Google Drive DWD key reference differs")
        try:
            inventory = google_workspace_directory_dwd_client_v1(
                base_url=self._directory_base_url,
                customer_id=self._customer_id,
                administrator_subject=self._administrator,
                issuer=self._issuer,
                max_pages=self._directory_max_pages,
                include_groups=True,
            )
            users = inventory.discover_users()
            groups = inventory.discover_groups()
            active = {
                user.primary_email
                for user in users.users
                if not user.suspended and not user.archived
            }
            if self._administrator not in active or self._subject not in active:
                raise TrialOnboardingError("Google Drive DWD subject is not active")
            available_groups = {group.primary_email for group in groups.groups}
            requested_users = {
                binding.email_address
                for binding in self._template.directory_bindings
                if binding.grantee_type == "user"
            }
            requested_groups = {
                binding.email_address
                for binding in self._template.directory_bindings
                if binding.grantee_type == "group"
            }
            if not requested_users <= active or not requested_groups <= available_groups:
                raise TrialOnboardingError(
                    "Google Drive reviewed identity is inactive or absent from Directory"
                )
            about = _object(
                self._http().get("/drive/v3/about", query={"fields": "user(permissionId)"}).payload,
                label="provider identity",
            )
            user = _object(about.get("user"), label="provider user")
            provider_principal_id = _text(
                user.get("permissionId"), label="provider permission ID"
            )
            if (
                self._provider_principal_id is not None
                and provider_principal_id != self._provider_principal_id
            ):
                raise TrialOnboardingError("Google Drive provider principal differs")
            bindings = self._resolve_permission_bindings()
            subject_binding = next(
                binding
                for template_binding, binding in zip(
                    self._template.directory_bindings, bindings, strict=True
                )
                if template_binding.email_address == self._subject
                and template_binding.grantee_type == "user"
            )
            if subject_binding.permission_id != provider_principal_id:
                raise TrialOnboardingError("Google Drive subject permission identity differs")
            if self._provider_bindings and bindings != self._provider_bindings:
                raise TrialOnboardingError("Google Drive provider permission mapping differs")
            roots = self._discover_provider_roots()
            self._provider_principal_id = provider_principal_id
            self._provider_bindings = bindings
            self._available_roots = {root.root_file_id: root for root in roots}
            self._available = tuple(sorted(self._available_roots))
            if not self._available:
                raise TrialOnboardingError("Google Drive has no deployment-approved root")
            self._assert_current()
            return self._authority_reference()
        except Exception as error:
            raise TrialOnboardingError("Google Drive DWD verification failed safely") from error

    def _discover(self, reference: SourceSecretReferenceV1, authority: str) -> tuple[str, ...]:
        self._assert_current()
        return self._available

    def _select(self, authority: str, scope: tuple[str, ...]) -> tuple[str, ...]:
        self._verify(self._reference)
        if not set(scope) <= set(self._available):
            raise TrialOnboardingError("Google Drive selection is no longer approved")
        http = self._http()
        for root_id in scope:
            root = self._available_roots[root_id]
            fields = "kind,id,name,mimeType,trashed,driveId"
            payload = _object(
                http.get(
                    f"/drive/v3/files/{quote(root_id, safe='')}", query={"fields": fields}
                ).payload,
                label="root metadata",
            )
            if (
                _text(payload.get("id"), label="root ID") != root_id
                or payload.get("kind") != "drive#file"
                or payload.get("mimeType") != "application/vnd.google-apps.folder"
                or payload.get("trashed") is not False
                or (
                    root.shared_drive_id is not None
                    and payload.get("driveId") != root.shared_drive_id
                )
            ):
                raise TrialOnboardingError("Google Drive selected root differs from provider")
        write_private_contract(self._disabled_path, self._expected(scope, enabled=False))
        return scope

    def _expected(
        self, scope: tuple[str, ...], *, enabled: bool
    ) -> GoogleDriveProviderFreeConfigV1:
        return self._template.configuration(
            provider_principal_id=self._provider_principal(),
            selected_roots=tuple(self._available_roots[root_id] for root_id in sorted(scope)),
            enabled=enabled,
        )

    def _validate_selected(self) -> None:
        if not set(self.lifecycle.snapshot.selected_scope_ids) <= set(self._available):
            raise TrialOnboardingError("Google Drive selected root is no longer approved")

    def _read_exact(self, path: Path, *, enabled: bool) -> GoogleDriveProviderFreeConfigV1:
        self._assert_current()
        try:
            if (
                path.is_symlink()
                or not path.is_file()
                or path.stat().st_mode & 0o077
                or path.stat().st_size > 1_048_576
            ):
                raise ValueError("unprotected configuration")
            configuration = GoogleDriveProviderFreeConfigV1.model_validate_json(
                path.read_bytes(), strict=True
            )
            if configuration != self._expected(
                self.lifecycle.snapshot.selected_scope_ids, enabled=enabled
            ):
                raise ValueError("changed configuration")
            return configuration
        except Exception as error:
            raise TrialOnboardingError(
                "Google Drive setup configuration does not match reviewed selection"
            ) from error

    def _canary(
        self, reference: SourceSecretReferenceV1, authority: str, scope: tuple[str, ...], limit: int
    ) -> int:
        try:
            self._verify(reference)
            self._validate_selected()
            self._read_exact(self._disabled_path, enabled=False)
            root = next(
                item
                for item in self._available_roots.values()
                if item.root_file_id == scope[0]
            )
            query: dict[str, str | int] = {
                "q": f"'{root.root_file_id}' in parents and trashed = false",
                "pageSize": min(limit, self._template.crawl_limits.page_size),
                "fields": "files(id),nextPageToken",
            }
            if root.shared_drive_id is not None:
                query.update(
                    {
                        "corpora": "drive",
                        "driveId": root.shared_drive_id,
                        "includeItemsFromAllDrives": "true",
                        "supportsAllDrives": "true",
                    }
                )
            payload = _object(
                self._http().get("/drive/v3/files", query=query).payload, label="root page"
            )
            files = payload.get("files", [])
            if type(files) is not list or len(files) > limit:
                raise TrialOnboardingError("Google Drive canary exceeded its item bound")
            for item in files:
                row = _object(item, label="file reference")
                _text(row.get("id"), label="file ID")
            self._assert_current()
            return len(files)
        except Exception as error:
            raise TrialOnboardingError("Google Drive bounded canary failed safely") from error

    def _provider_principal(self) -> str:
        if self._provider_principal_id is None:
            raise TrialOnboardingError("Google Drive provider identity is not verified")
        return self._provider_principal_id

    def _permission_bindings(self) -> tuple[GoogleDrivePermissionBindingV1, ...]:
        if not self._provider_bindings:
            raise TrialOnboardingError("Google Drive permission identities are not verified")
        return self._provider_bindings

    def _resolve_permission_bindings(self) -> tuple[GoogleDrivePermissionBindingV1, ...]:
        http = self._http()
        values: list[GoogleDrivePermissionBindingV1] = []
        for binding in self._template.directory_bindings:
            payload = _object(
                http.get(
                    f"/drive/v2/permissionIds/{quote(binding.email_address, safe='')}"
                ).payload,
                label="permission identity",
            )
            if set(payload) != {"kind", "id"} or payload.get("kind") != "drive#permissionId":
                raise TrialOnboardingError("Google Drive permission identity is malformed")
            values.append(
                GoogleDrivePermissionBindingV1(
                    permission_id=_text(payload.get("id"), label="permission ID"),
                    grantee_type=binding.grantee_type,
                    fyralis_subject_id=binding.fyralis_subject_id,
                    provider_email_address=binding.email_address,
                )
            )
        resolved = tuple(values)
        if len({item.permission_id for item in resolved}) != len(resolved):
            raise TrialOnboardingError("Google Drive permission identities are not unique")
        return resolved

    def _discover_provider_roots(self) -> tuple[GoogleDriveTrustedRootV1, ...]:
        http = self._http()
        fields = "kind,id,name,mimeType,trashed,driveId"
        mine = _object(
            http.get(
                "/drive/v3/files/root",
                query={"fields": fields, "supportsAllDrives": "true"},
            ).payload,
            label="My Drive root",
        )
        if (
            mine.get("kind") != "drive#file"
            or mine.get("mimeType") != "application/vnd.google-apps.folder"
            or mine.get("trashed") is not False
            or mine.get("driveId") is not None
        ):
            raise TrialOnboardingError("Google Drive My Drive root is malformed")
        roots = [
            GoogleDriveTrustedRootV1(
                root_file_id=_text(mine.get("id"), label="My Drive root ID"),
                display_name=_text(mine.get("name"), label="My Drive root name"),
                access_ceiling=self._template.root_access_ceiling,
            )
        ]
        token: str | None = None
        seen_tokens: set[str] = set()
        for _ in range(self._template.max_shared_drive_pages):
            query: dict[str, str | int] = {
                "pageSize": 100,
                "fields": "kind,drives(kind,id,name,hidden),nextPageToken",
            }
            if token is not None:
                query["pageToken"] = token
            payload = _object(
                http.get("/drive/v3/drives", query=query).payload,
                label="Shared Drive list",
            )
            if payload.get("kind") != "drive#driveList":
                raise TrialOnboardingError("Google Drive Shared Drive list is malformed")
            drives = payload.get("drives", [])
            if type(drives) is not list or len(drives) > 100:
                raise TrialOnboardingError("Google Drive Shared Drive page exceeded its bound")
            for raw in drives:
                drive = _object(raw, label="Shared Drive")
                if (
                    drive.get("kind") != "drive#drive"
                    or type(drive.get("hidden", False)) is not bool
                ):
                    raise TrialOnboardingError("Google Drive Shared Drive is malformed")
                if drive.get("hidden", False):
                    continue
                drive_id = _text(drive.get("id"), label="Shared Drive ID")
                roots.append(
                    GoogleDriveTrustedRootV1(
                        root_file_id=drive_id,
                        shared_drive_id=drive_id,
                        display_name=_text(drive.get("name"), label="Shared Drive name"),
                        access_ceiling=self._template.root_access_ceiling,
                    )
                )
            raw_token = payload.get("nextPageToken")
            if raw_token is None:
                break
            token = _text(raw_token, label="Shared Drive page token")
            if token in seen_tokens:
                raise TrialOnboardingError("Google Drive Shared Drive page token repeated")
            seen_tokens.add(token)
        else:
            raise TrialOnboardingError("Google Drive Shared Drive discovery exceeded page bound")
        if len({root.root_file_id for root in roots}) != len(roots):
            raise TrialOnboardingError("Google Drive returned duplicate root identities")
        return tuple(sorted(roots, key=lambda root: root.root_file_id))


__all__ = ["GoogleDriveSourceOnboardingBridgeV1"]
