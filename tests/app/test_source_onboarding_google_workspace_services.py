from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

import pytest

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
)
from fyralis.app.source_onboarding import TrialOnboardingError
from fyralis.app.source_onboarding_google_calendar import (
    GoogleCalendarSourceOnboardingBridgeV1,
)
from fyralis.app.source_onboarding_google_drive import GoogleDriveSourceOnboardingBridgeV1
from fyralis.app.source_onboarding_google_gmail_runtime import (
    GoogleGmailSourceOnboardingRuntimeConfigV1,
)
from fyralis.app.source_onboarding_google_workspace_runtime import (
    GoogleWorkspaceSourceOnboardingRuntimeConfigV1,
    compose_google_workspace_source_onboarding_runtime_v1,
)
from fyralis.connectors.gmail.types import (
    GMAIL_READONLY_SCOPE,
    GmailAuthorizationModeV1,
    GmailInstallationConfigV1,
    GmailMailboxV1,
)
from fyralis.connectors.google_calendar.types import (
    GOOGLE_CALENDAR_READONLY_SCOPES,
    GoogleCalendarAuthorizationModeV1,
    GoogleCalendarInstallationConfigV1,
    GoogleCalendarSelectedCalendarV1,
    GoogleCalendarSubjectV1,
)
from fyralis.connectors.google_drive.types import (
    GoogleDriveCrawlLimitsV1,
    GoogleDriveDirectoryBindingV1,
    GoogleDriveOnboardingTemplateV1,
    GoogleDrivePermissionBindingV1,
    GoogleDrivePermissionPolicyV1,
    GoogleDriveProviderFreeConfigV1,
)
from fyralis.connectors.google_workspace import dwd
from fyralis.connectors.google_workspace.dwd import GoogleWorkspaceDwdKeyReferenceV1
from fyralis.connectors.http import EnvironmentSecretReferenceV1, SourceHttpLimitsV1
from fyralis.foundation import AccessLabel
from tests.connectors.test_google_workspace_directory import user
from tests.connectors.test_google_workspace_dwd import (
    CapturingOpener,
    authority,
    private_key_pem,
    service_account_json,
)
from tests.connectors.test_source_http import mock_source


def _response(payload: object) -> tuple[int, dict[str, str], bytes]:
    return 200, {"Content-Type": "application/json"}, json.dumps(payload).encode()


def _directory() -> tuple[int, dict[str, str], bytes]:
    return _response(
        {
            "kind": "admin#directory#users",
            "users": [
                user("alice-id", "alice@example.com"),
                user("bob-id", "bob@example.com", suspended=True),
            ],
        }
    )


def _tokens(monkeypatch: pytest.MonkeyPatch) -> None:
    responses = [
        b'{"access_token":"directory-token","expires_in":3600,"token_type":"Bearer"}',
        b'{"access_token":"service-token","expires_in":3600,"token_type":"Bearer"}',
    ] * 10
    monkeypatch.setattr(dwd, "build_opener", lambda *args: CapturingOpener(responses))


def _resolve(_reference):
    return service_account_json(private_key_pem())


def _calendar_configuration(base_url: str) -> GoogleCalendarInstallationConfigV1:
    return GoogleCalendarInstallationConfigV1(
        tenant_id="tenant-atlas",
        source_instance_id="calendar:atlas",
        connector_installation_id="calendar-atlas",
        installation_generation=1,
        api_url=base_url,
        credential_reference=EnvironmentSecretReferenceV1(variable_name="CALENDAR_DWD_KEY"),
        authorization_mode=GoogleCalendarAuthorizationModeV1.DOMAIN_WIDE_DELEGATION,
        granted_scopes=GOOGLE_CALENDAR_READONLY_SCOPES,
        selected_subjects=(
            GoogleCalendarSubjectV1(
                email_address="alice@example.com",
                owner_principal_id="principal-alice",
                selected_calendars=(
                    GoogleCalendarSelectedCalendarV1(calendar_id="alice@example.com"),
                    GoogleCalendarSelectedCalendarV1(calendar_id="team@example.com"),
                ),
            ),
        ),
        http_limits=SourceHttpLimitsV1(max_attempts=1),
    )


def _calendar_list() -> tuple[int, dict[str, str], bytes]:
    return _response(
        {
            "kind": "calendar#calendarList",
            "items": [
                {
                    "kind": "calendar#calendarListEntry",
                    "id": "alice@example.com",
                    "etag": "etag-primary",
                    "summary": "Alice",
                    "timeZone": "UTC",
                    "accessRole": "owner",
                    "primary": True,
                },
                {
                    "kind": "calendar#calendarListEntry",
                    "id": "team@example.com",
                    "etag": "etag-team",
                    "summary": "Team",
                    "timeZone": "UTC",
                    "accessRole": "reader",
                },
            ],
        }
    )


def test_calendar_has_independent_scope_canary_activation_and_recovery(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _tokens(monkeypatch)
    responses: list[tuple] = []
    for index in range(5):
        responses.extend((_directory(), _calendar_list()))
        if index == 2:
            responses.append(
                _response(
                    {
                        "accessRole": "reader",
                        "timeZone": "UTC",
                        "updated": "2026-11-07T00:00:00Z",
                        "nextSyncToken": "sync-1",
                        "items": [{"id": "event-1", "status": "cancelled"}],
                    }
                )
            )
    with mock_source(responses) as (base_url, requests):
        lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id="calendar-atlas",
            installation_generation=1,
            canary_item_limit=2,
        )
        kwargs = dict(
            authority=authority(),
            current_authority=authority,
            resolve_secret=_resolve,
            configuration=_calendar_configuration(base_url),
            directory_base_url=base_url,
            directory_customer_id="C-atlas",
            administrator_subject="alice@example.com",
            disabled_configuration_path=tmp_path / "calendar-disabled.json",
            activation_directory=tmp_path / "active",
        )
        bridge = GoogleCalendarSourceOnboardingBridgeV1(lifecycle=lifecycle, **kwargs)
        scopes = bridge.connect(installation_generation=1)
        assert len(scopes) == 2
        chosen = next(value for value in scopes if "team@example.com" in value)
        bridge.select_calendars(installation_generation=1, scope_ids=(chosen,))
        assert bridge.run_canary(installation_generation=1) == 1
        bridge.mark_ready(installation_generation=1)
        bridge.activate(installation_generation=1)
        enabled = GoogleCalendarInstallationConfigV1.model_validate_json(
            (tmp_path / "active/google-calendar-installation.json").read_bytes()
        )
        assert enabled.enabled is True
        assert enabled.selected_subjects[0].selected_calendars[0].calendar_id == "team@example.com"
        restored = SourceConnectionLifecycleV1.restore(
            snapshot=lifecycle.snapshot, receipts=lifecycle.receipts
        )
        GoogleCalendarSourceOnboardingBridgeV1(lifecycle=restored, **kwargs)
        assert restored.snapshot.state is SourceConnectionStateV1.ACTIVE
        event_request = next(path for path, _headers in requests if "/events?" in path)
        assert "maxResults=2" in event_request


def _drive_configuration(base_url: str) -> GoogleDriveOnboardingTemplateV1:
    return GoogleDriveOnboardingTemplateV1(
        tenant_id="tenant-atlas",
        source_instance_id="drive:atlas",
        connector_installation_id="drive-atlas",
        installation_generation=1,
        root_access_ceiling=AccessLabel(
            tenant_id="tenant-atlas", required_compartments=frozenset({"company"})
        ),
        directory_bindings=(
            GoogleDriveDirectoryBindingV1(
                email_address="alice@example.com",
                grantee_type="user",
                fyralis_subject_id="principal-alice",
            ),
            GoogleDriveDirectoryBindingV1(
                email_address="engineering@example.com",
                grantee_type="group",
                fyralis_subject_id="group-engineering",
            ),
        ),
        drive_base_url=base_url,
        docs_base_url=base_url,
        sheets_base_url=base_url,
        http_limits=SourceHttpLimitsV1(max_attempts=1),
        crawl_limits=GoogleDriveCrawlLimitsV1(page_size=10),
    )


def _about() -> tuple[int, dict[str, str], bytes]:
    return _response({"user": {"permissionId": "permission-alice"}})


def _groups() -> tuple[int, dict[str, str], bytes]:
    return _response(
        {
            "kind": "admin#directory#groups",
            "groups": [
                {
                    "kind": "admin#directory#group",
                    "id": "group-engineering-id",
                    "email": "engineering@example.com",
                    "name": "Engineering",
                    "adminCreated": True,
                }
            ],
        }
    )


def _permission_ids() -> tuple[tuple[int, dict[str, str], bytes], ...]:
    return (
        _response({"kind": "drive#permissionId", "id": "permission-engineering"}),
        _response({"kind": "drive#permissionId", "id": "permission-alice"}),
    )


def _drive_roots() -> tuple[tuple[int, dict[str, str], bytes], ...]:
    return (
        _response(
            {
                "kind": "drive#file",
                "id": "root_a",
                "name": "My Drive",
                "mimeType": "application/vnd.google-apps.folder",
                "trashed": False,
            }
        ),
        _response(
            {
                "kind": "drive#driveList",
                "drives": [
                    {
                        "kind": "drive#drive",
                        "id": "shared_b",
                        "name": "Team shared root",
                        "hidden": False,
                    }
                ],
            }
        ),
    )


def test_drive_binds_impersonation_roots_access_ceiling_and_independent_activation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _tokens(monkeypatch)
    root = {
        "kind": "drive#file",
        "id": "shared_b",
        "name": "Team shared root",
        "mimeType": "application/vnd.google-apps.folder",
        "trashed": False,
        "driveId": "shared_b",
    }
    responses: list[tuple] = []
    for index in range(4):
        responses.extend((_directory(), _groups(), _about(), *_permission_ids(), *_drive_roots()))
        if index == 1:
            responses.append(_response(root))
        if index == 2:
            from tests.app.google_drive_canary_fixtures import probe_responses

            responses.extend(probe_responses())
    with mock_source(responses) as (base_url, requests):
        lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id="drive-atlas",
            installation_generation=1,
            canary_item_limit=2,
        )
        kwargs = dict(
            authority=authority(),
            current_authority=authority,
            resolve_secret=_resolve,
            configuration=_drive_configuration(base_url),
            directory_base_url=base_url,
            directory_customer_id="C-atlas",
            administrator_subject="alice@example.com",
            impersonation_subject="alice@example.com",
            disabled_configuration_path=tmp_path / "drive-disabled.json",
            activation_directory=tmp_path / "active",
        )
        bridge = GoogleDriveSourceOnboardingBridgeV1(lifecycle=lifecycle, **kwargs)
        assert bridge.connect(installation_generation=1) == ("root_a", "shared_b")
        bridge.select_roots(installation_generation=1, root_file_ids=("shared_b",))
        disabled = GoogleDriveProviderFreeConfigV1.model_validate_json(
            (tmp_path / "drive-disabled.json").read_bytes()
        )
        selected = disabled.authority.selected_roots[0]
        assert selected.shared_drive_id == "shared_b"
        assert selected.access_ceiling.required_compartments == frozenset({"company"})
        assert bridge.impersonation_subject == "alice@example.com"
        assert bridge.run_canary(installation_generation=1) == 1
        bridge.mark_ready(installation_generation=1)
        bridge.activate(installation_generation=1)
        enabled = GoogleDriveProviderFreeConfigV1.model_validate_json(
            (tmp_path / "active/google-drive-installation.json").read_bytes()
        )
        assert enabled.authority.enabled is True
        assert enabled.authority.selected_roots == (selected,)
        policy = GoogleDrivePermissionPolicyV1.model_validate_json(
            (tmp_path / "active/google-drive-permission-policy.json").read_bytes()
        )
        assert policy.bindings == (
            GoogleDrivePermissionBindingV1(
                permission_id="permission-alice",
                grantee_type="user",
                fyralis_subject_id="principal-alice",
                provider_email_address="alice@example.com",
            ),
            GoogleDrivePermissionBindingV1(
                permission_id="permission-engineering",
                grantee_type="group",
                fyralis_subject_id="group-engineering",
                provider_email_address="engineering@example.com",
            ),
        )
        assert any("pageSize=2" in path for path, _headers in requests)
        assert any(path.startswith("/drive/v3/files/root?") for path, _headers in requests)
        assert any(path.startswith("/drive/v3/drives?") for path, _headers in requests)


def test_drive_changed_impersonation_or_root_template_fails_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _tokens(monkeypatch)
    with mock_source([_directory(), _groups(), _about(), *_permission_ids(), *_drive_roots()]) as (
        base_url,
        _requests,
    ):
        lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id="drive-atlas",
            installation_generation=1,
            canary_item_limit=2,
        )
        kwargs = dict(
            authority=authority(),
            current_authority=authority,
            resolve_secret=_resolve,
            configuration=_drive_configuration(base_url),
            directory_base_url=base_url,
            directory_customer_id="C-atlas",
            administrator_subject="alice@example.com",
            impersonation_subject="alice@example.com",
            disabled_configuration_path=tmp_path / "drive-disabled.json",
            activation_directory=tmp_path / "active",
        )
        bridge = GoogleDriveSourceOnboardingBridgeV1(lifecycle=lifecycle, **kwargs)
        bridge.connect(installation_generation=1)
        changed = dict(kwargs)
        changed["impersonation_subject"] = "bob@example.com"
        with pytest.raises(TrialOnboardingError, match="reviewed user binding"):
            GoogleDriveSourceOnboardingBridgeV1(lifecycle=lifecycle, **changed)


def test_drive_rejects_absent_group_and_duplicate_permission_identity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _tokens(monkeypatch)
    missing_group = _response({"kind": "admin#directory#groups"})
    duplicate_permissions = (
        _response({"kind": "drive#permissionId", "id": "permission-alice"}),
        _response({"kind": "drive#permissionId", "id": "permission-alice"}),
    )
    suspended_subject = _response(
        {
            "kind": "admin#directory#users",
            "users": [user("alice-id", "alice@example.com", suspended=True)],
        }
    )
    cases = (
        [_directory(), missing_group],
        [_directory(), _groups(), _about(), *duplicate_permissions],
        [suspended_subject, _groups()],
    )
    for index, responses in enumerate(cases):
        with mock_source(responses) as (base_url, _requests):
            lifecycle = SourceConnectionLifecycleV1(
                connector_installation_id="drive-atlas",
                installation_generation=1,
                canary_item_limit=2,
            )
            bridge = GoogleDriveSourceOnboardingBridgeV1(
                lifecycle=lifecycle,
                authority=authority(),
                current_authority=authority,
                resolve_secret=_resolve,
                configuration=_drive_configuration(base_url),
                directory_base_url=base_url,
                directory_customer_id="C-atlas",
                administrator_subject="alice@example.com",
                impersonation_subject="alice@example.com",
                disabled_configuration_path=tmp_path / f"drive-disabled-{index}.json",
                activation_directory=tmp_path / f"active-{index}",
            )
            with pytest.raises(TrialOnboardingError, match="verification failed safely"):
                bridge.connect(installation_generation=1)


class _EmptyStore:
    def latest_generation(self, *, connector_installation_id: str, minimum_generation: int):
        return minimum_generation

    def load(self, *, connector_installation_id: str, installation_generation: int):
        return None

    def commit_transition(self, *args) -> None:
        return None


def test_workspace_runtime_composes_three_distinct_service_lifecycles(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    secret_root = tmp_path / "secrets"
    secret_root.mkdir()
    secret_id = "secret://kubernetes/fyralis/google-workspace/service-account.json"
    workspace_authority = authority().model_copy(
        update={"key_reference": GoogleWorkspaceDwdKeyReferenceV1(secret_id=secret_id)}
    )
    gmail = GmailInstallationConfigV1(
        tenant_id="tenant-atlas",
        source_instance_id="gmail:atlas",
        connector_installation_id="gmail-atlas",
        installation_generation=1,
        api_url="http://127.0.0.1:43210",
        credential_reference=EnvironmentSecretReferenceV1(variable_name="GMAIL_DWD_KEY"),
        authorization_mode=GmailAuthorizationModeV1.DOMAIN_WIDE_DELEGATION,
        granted_scopes=(GMAIL_READONLY_SCOPE,),
        selected_mailboxes=(
            GmailMailboxV1(email_address="alice@example.com", owner_principal_id="principal-alice"),
        ),
    )
    gmail_runtime = GoogleGmailSourceOnboardingRuntimeConfigV1(
        authority=workspace_authority,
        gmail=gmail,
        directory_base_url="http://127.0.0.1:43210",
        directory_customer_id="C-atlas",
        administrator_subject="alice@example.com",
        canary_item_limit=2,
        secret_namespace="fyralis",
        secret_name="google-workspace",
        secret_mount_root=secret_root,
        disabled_configuration_path=tmp_path / "gmail-disabled.json",
        activation_directory=tmp_path / "gmail-active",
    )
    config = GoogleWorkspaceSourceOnboardingRuntimeConfigV1(
        gmail=gmail_runtime,
        calendar=_calendar_configuration("http://127.0.0.1:43210"),
        drive=_drive_configuration("http://127.0.0.1:43210"),
        drive_impersonation_subject="alice@example.com",
        calendar_canary_item_limit=2,
        drive_canary_item_limit=2,
        calendar_disabled_configuration_path=tmp_path / "calendar-disabled.json",
        calendar_activation_directory=tmp_path / "calendar-active",
        drive_disabled_configuration_path=tmp_path / "drive-disabled.json",
        drive_activation_directory=tmp_path / "drive-active",
    )
    runtime = compose_google_workspace_source_onboarding_runtime_v1(
        config,
        origin="https://fyralis.example",
        store=cast(Any, _EmptyStore()),
    )
    assert set(runtime.service_bindings) == {"gmail", "calendar", "drive"}
    assert (
        len(
            {
                binding.lifecycle.snapshot.connector_installation_id
                for binding in runtime.service_bindings.values()
            }
        )
        == 3
    )
    page = runtime.mounted_app.handle("GET", "/", {}, b"", csrf_token="csrf")
    assert page.status == 200
    assert b"activate independently" in page.body
    from urllib.parse import urlencode

    from fyralis.app.source_onboarding_credential_custody import SourceCredentialCustodyError

    confirmations = []

    def require_shared_key() -> None:
        confirmations.append("confirm")
        raise SourceCredentialCustodyError("Explicit key setup is required")

    setup = runtime.mounted_app._credential_setup
    assert setup is not None
    monkeypatch.setattr(setup, "confirm", require_shared_key)
    for service in ("gmail", "calendar", "drive"):
        response = runtime.mounted_app.handle(
            "POST",
            f"/{service}/connect",
            {
                "origin": "https://fyralis.example",
                "content-type": "application/x-www-form-urlencoded",
            },
            urlencode({"csrf_token": "csrf", "generation": "1"}).encode(),
            csrf_token="csrf",
        )
        assert response.status == 400
    assert confirmations == ["confirm"] * 3


def test_workspace_runtime_uses_drive_identity_binding_independent_of_gmail(tmp_path: Path) -> None:
    secret_root = tmp_path / "secrets"
    secret_root.mkdir()
    secret_id = "secret://kubernetes/fyralis/google-workspace/service-account.json"
    workspace_authority = authority().model_copy(
        update={"key_reference": GoogleWorkspaceDwdKeyReferenceV1(secret_id=secret_id)}
    )
    gmail_runtime = GoogleGmailSourceOnboardingRuntimeConfigV1(
        authority=workspace_authority,
        gmail=GmailInstallationConfigV1(
            tenant_id="tenant-atlas",
            source_instance_id="gmail:atlas",
            connector_installation_id="gmail-atlas",
            installation_generation=1,
            api_url="http://127.0.0.1:43210",
            credential_reference=EnvironmentSecretReferenceV1(variable_name="GMAIL_DWD_KEY"),
            authorization_mode=GmailAuthorizationModeV1.DOMAIN_WIDE_DELEGATION,
            granted_scopes=(GMAIL_READONLY_SCOPE,),
            selected_mailboxes=(
                GmailMailboxV1(
                    email_address="carol@example.com", owner_principal_id="principal-carol"
                ),
            ),
        ),
        directory_base_url="http://127.0.0.1:43210",
        directory_customer_id="C-atlas",
        administrator_subject="alice@example.com",
        canary_item_limit=2,
        secret_namespace="fyralis",
        secret_name="google-workspace",
        secret_mount_root=secret_root,
        disabled_configuration_path=tmp_path / "gmail-disabled.json",
        activation_directory=tmp_path / "gmail-active",
    )
    value = GoogleWorkspaceSourceOnboardingRuntimeConfigV1(
        gmail=gmail_runtime,
        calendar=_calendar_configuration("http://127.0.0.1:43210"),
        drive=_drive_configuration("http://127.0.0.1:43210"),
        drive_impersonation_subject="alice@example.com",
        calendar_canary_item_limit=2,
        drive_canary_item_limit=2,
        calendar_disabled_configuration_path=tmp_path / "calendar-disabled.json",
        calendar_activation_directory=tmp_path / "calendar-active",
        drive_disabled_configuration_path=tmp_path / "drive-disabled.json",
        drive_activation_directory=tmp_path / "drive-active",
    )
    assert value.drive.directory_bindings[0].fyralis_subject_id == "group-engineering"
