from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import cast

from pydantic import SecretStr

from fyralis.app.source_activation_google_workspace import (
    GoogleWorkspaceActivationBindingProviderV1,
)
from fyralis.app.source_activation_supervisor import SourceActivationSupervisorV1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.connectors.google_drive import (
    GoogleDrivePermissionBindingV1,
    GoogleDrivePermissionPolicyV1,
    GoogleDriveTrustedRootV1,
    google_drive_authority_digest_v1,
)
from fyralis.connectors.google_workspace.dwd import GoogleWorkspaceDwdTokenIssuerV1
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.runtime import (
    AcquisitionInstallationV1,
    AcquisitionResourceV1,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
)
from tests.app.test_source_onboarding_google_gmail import configuration
from tests.app.test_source_onboarding_google_workspace_services import (
    _calendar_configuration,
    _directory,
    _drive_configuration,
    _response,
)
from tests.connectors.test_google_workspace_dwd import authority
from tests.connectors.test_source_http import mock_source

NOW = datetime(2026, 11, 8, tzinfo=UTC)
SECRET = "secret://kubernetes/fyralis/google-workspace/service-account.json"


class State:
    def __init__(self) -> None:
        self.installations: list[AcquisitionInstallationV1] = []
        self.resources: list[AcquisitionResourceV1] = []

    def register_installation(
        self, installation: AcquisitionInstallationV1, *, now: datetime
    ) -> None:
        self.installations.append(installation)

    def register_resource(self, resource: AcquisitionResourceV1, *, now: datetime) -> None:
        self.resources.append(resource)

    def registered_resource(
        self,
        _installation: AcquisitionInstallationV1,
        *,
        resource_id: str,
        lane: object,
    ) -> AcquisitionResourceV1 | None:
        return next(
            (
                resource
                for resource in self.resources
                if resource.resource_id == resource_id and resource.lane is lane
            ),
            None,
        )

    def completed_cycle_attempts(self, *args: object) -> tuple[object, ...]:
        return (object(),)


class Issuer:
    @property
    def authority(self):  # type: ignore[no-untyped-def]
        return authority()

    def credential(self, subject: str, scopes: tuple[str, ...]) -> SourceRuntimeCredentialV1:
        assert subject == "alice@example.com"
        assert scopes
        return SourceRuntimeCredentialV1(secret=SecretStr("access-token"))

    def refreshing_credential(self, subject: str, scopes: tuple[str, ...]):  # type: ignore[no-untyped-def]
        return lambda: self.credential(subject, scopes)


def _lifecycle(
    template,
    enabled,
    *,
    kind: str = "gmail",  # type: ignore[no-untyped-def]
) -> SourceConnectionLifecycleV1:
    raw = authority().model_dump_json() + "\n" + template.model_dump_json()
    if kind == "gmail":
        connector_id = enabled.connector_installation_id
        generation = enabled.installation_generation
        scopes = tuple(item.email_address for item in enabled.selected_mailboxes)
    elif kind == "calendar":
        connector_id = enabled.connector_installation_id
        generation = enabled.installation_generation
        scopes = tuple(
            sorted(
                json.dumps(
                    (subject.email_address, calendar.calendar_id),
                    separators=(",", ":"),
                )
                for subject in enabled.selected_subjects
                for calendar in subject.selected_calendars
            )
        )
    else:
        connector_id = enabled.authority.connector_installation_id
        generation = enabled.authority.installation_generation
        scopes = tuple(item.root_file_id for item in enabled.authority.selected_roots)
        raw += "\nalice@example.com"
    value = SourceConnectionLifecycleV1(
        connector_installation_id=connector_id,
        installation_generation=generation,
        canary_item_limit=10,
    )
    value.record_authorization_ready(
        installation_generation=generation,
        secret_reference=SourceSecretReferenceV1(secret_id=SECRET),
    )
    value.record_authority_verified(
        installation_generation=generation,
        authority_reference=f"google-dwd-{kind}:" + hashlib.sha256(raw.encode()).hexdigest(),
    )
    value.record_scope_selected(
        installation_generation=generation,
        scope_ids=scopes,
    )
    value.record_bounded_canary_passed(installation_generation=generation, item_count=1)
    value.record_ready(installation_generation=generation)
    value.activate(installation_generation=generation)
    return value


def _drive_policy(configuration) -> GoogleDrivePermissionPolicyV1:  # type: ignore[no-untyped-def]
    drive = configuration.authority
    return GoogleDrivePermissionPolicyV1(
        authority_digest=google_drive_authority_digest_v1(drive),
        tenant_id=drive.tenant_id,
        source_instance_id=drive.source_instance_id,
        connector_installation_id=drive.connector_installation_id,
        installation_generation=drive.installation_generation,
        policy_version="workspace-dwd-generation-1",
        bindings=(
            GoogleDrivePermissionBindingV1(
                permission_id=drive.provider_principal_id,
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
        ),
    )


def _enabled_drive(template):  # type: ignore[no-untyped-def]
    return template.configuration(
        provider_principal_id="permission-alice",
        selected_roots=(
            GoogleDriveTrustedRootV1(
                root_file_id="root_a",
                display_name="My Drive",
                access_ceiling=template.root_access_ceiling,
            ),
            GoogleDriveTrustedRootV1(
                root_file_id="shared_b",
                shared_drive_id="shared_b",
                display_name="Team shared root",
                access_ceiling=template.root_access_ceiling,
            ),
        ),
        enabled=True,
    )


def test_gmail_activation_registers_only_reviewed_selected_mailboxes(monkeypatch) -> None:
    monkeypatch.setattr(
        "fyralis.app.source_activation_google_workspace.GovernedNativeAcquisitionRunnerV1.process_once",
        lambda *a, **kw: None,
    )
    template = configuration("https://gmail.googleapis.com").model_copy(
        update={"query": None, "label_ids": ()}
    )
    enabled = template.model_copy(
        update={"enabled": True, "selected_mailboxes": (template.selected_mailboxes[0],)}
    )
    lifecycle = _lifecycle(template, enabled)
    state = State()
    provider = GoogleWorkspaceActivationBindingProviderV1(
        state=cast(PostgresAcquisitionState, state),
        connect=lambda: object(),
        authority=authority(),
        issuer=cast(GoogleWorkspaceDwdTokenIssuerV1, Issuer()),
        load_gmail=lambda: enabled,
        load_calendar=lambda: None,
        load_drive=lambda: None,
        load_drive_policy=lambda: None,
        load_lifecycle=lambda _connector, _generation: lifecycle,
        credential_reference=SECRET,
        drive_subject="alice@example.com",
        directory_base_url="http://127.0.0.1:9999",
        directory_customer_id="C-atlas",
        directory_administrator_subject="alice@example.com",
        directory_max_pages=10,
        objects=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
        owner_id="workspace-worker",
        gmail_template=template,
        calendar_template=_calendar_configuration("https://www.googleapis.com"),
        drive_template=_drive_configuration("http://127.0.0.1:9999"),
        now=lambda: NOW,
    )

    first = provider()
    second = provider()

    assert len(first) == len(second) == 1
    assert first[0].runner is second[0].runner
    assert not state.installations
    SourceActivationSupervisorV1(first).process_once()
    assert len(state.installations) == 1
    assert len(state.resources) == 1
    assert state.resources[0].resource_id.endswith("alice%40example.com")


def test_calendar_and_drive_activation_keep_independent_reviewed_scopes(monkeypatch) -> None:
    monkeypatch.setattr(
        "fyralis.app.source_activation_google_workspace.GovernedNativeAcquisitionRunnerV1.process_once",
        lambda *a, **kw: None,
    )
    gmail_template = configuration("https://gmail.googleapis.com").model_copy(
        update={"query": None, "label_ids": ()}
    )
    calendar_template = _calendar_configuration("https://www.googleapis.com")
    calendar_enabled = calendar_template.model_copy(update={"enabled": True})
    drive_template = _drive_configuration("http://127.0.0.1:9999")
    drive_enabled = _enabled_drive(drive_template)
    lifecycles = {
        calendar_enabled.connector_installation_id: _lifecycle(
            calendar_template, calendar_enabled, kind="calendar"
        ),
        drive_enabled.authority.connector_installation_id: _lifecycle(
            drive_template, drive_enabled, kind="drive"
        ),
    }
    state = State()
    provider = GoogleWorkspaceActivationBindingProviderV1(
        state=cast(PostgresAcquisitionState, state),
        connect=lambda: object(),
        authority=authority(),
        issuer=cast(GoogleWorkspaceDwdTokenIssuerV1, Issuer()),
        load_gmail=lambda: None,
        load_calendar=lambda: calendar_enabled,
        load_drive=lambda: drive_enabled,
        load_drive_policy=lambda: _drive_policy(drive_enabled),
        load_lifecycle=lambda connector, _generation: lifecycles[connector],
        credential_reference=SECRET,
        drive_subject="alice@example.com",
        directory_base_url="http://127.0.0.1:9999",
        directory_customer_id="C-atlas",
        directory_administrator_subject="alice@example.com",
        directory_max_pages=10,
        objects=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
        owner_id="workspace-worker",
        gmail_template=gmail_template,
        calendar_template=calendar_template,
        drive_template=drive_template,
        now=lambda: NOW,
    )

    bindings = provider()

    assert len(bindings) == 2
    assert not state.installations
    SourceActivationSupervisorV1(bindings).process_once()
    assert {item.source_type for item in state.installations} == {
        "google_calendar",
        "google_drive",
    }
    resource_ids = {item.resource_id for item in state.resources}
    assert len(resource_ids) == 7
    assert sum(item.startswith("calendar-list:") for item in resource_ids) == 1
    assert sum(item.startswith("events:") for item in resource_ids) == 2
    assert sum(item.startswith("acl:") for item in resource_ids) == 2
    assert {"root/root_a/metadata", "root/shared_b/metadata"} <= resource_ids


def test_drive_activation_rejects_missing_or_changed_permission_policy() -> None:
    gmail_template = configuration("https://gmail.googleapis.com").model_copy(
        update={"query": None, "label_ids": ()}
    )
    drive_template = _drive_configuration("http://127.0.0.1:9999")
    drive_enabled = _enabled_drive(drive_template)
    lifecycle = _lifecycle(drive_template, drive_enabled, kind="drive")

    def provider(policy):  # type: ignore[no-untyped-def]
        return GoogleWorkspaceActivationBindingProviderV1(
            state=cast(PostgresAcquisitionState, State()),
            connect=lambda: object(),
            authority=authority(),
            issuer=cast(GoogleWorkspaceDwdTokenIssuerV1, Issuer()),
            load_gmail=lambda: None,
            load_calendar=lambda: None,
            load_drive=lambda: drive_enabled,
            load_drive_policy=lambda: policy,
            load_lifecycle=lambda _connector, _generation: lifecycle,
            credential_reference=SECRET,
            drive_subject="alice@example.com",
            directory_base_url="http://127.0.0.1:9999",
            directory_customer_id="C-atlas",
            directory_administrator_subject="alice@example.com",
            directory_max_pages=10,
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
            owner_id="workspace-worker",
            gmail_template=gmail_template,
            calendar_template=_calendar_configuration("https://www.googleapis.com"),
            drive_template=drive_template,
            now=lambda: NOW,
        )

    import pytest

    with pytest.raises(ValueError, match="permission policy is unavailable"):
        provider(None)()[0].runner.process_once(on_initial_backfill_complete=lambda: None)
    changed = _drive_policy(drive_enabled).model_copy(
        update={
            "bindings": (
                GoogleDrivePermissionBindingV1(
                    permission_id=drive_enabled.authority.provider_principal_id,
                    grantee_type="user",
                    fyralis_subject_id="principal-mallory",
                    provider_email_address="alice@example.com",
                ),
            )
        }
    )
    with pytest.raises(ValueError, match="permission policy does not match activation"):
        provider(changed)()[0].runner.process_once(on_initial_backfill_complete=lambda: None)


def test_drive_group_removal_fences_active_acquisition() -> None:
    gmail_template = configuration("https://gmail.googleapis.com").model_copy(
        update={"query": None, "label_ids": ()}
    )
    with mock_source([_directory(), _response({"kind": "admin#directory#groups"})]) as (
        base_url,
        requests,
    ):
        drive_template = _drive_configuration(base_url)
        drive_enabled = _enabled_drive(drive_template)
        lifecycle = _lifecycle(drive_template, drive_enabled, kind="drive")
        provider = GoogleWorkspaceActivationBindingProviderV1(
            state=cast(PostgresAcquisitionState, State()),
            connect=lambda: object(),
            authority=authority(),
            issuer=cast(GoogleWorkspaceDwdTokenIssuerV1, Issuer()),
            load_gmail=lambda: None,
            load_calendar=lambda: None,
            load_drive=lambda: drive_enabled,
            load_drive_policy=lambda: _drive_policy(drive_enabled),
            load_lifecycle=lambda _connector, _generation: lifecycle,
            credential_reference=SECRET,
            drive_subject="alice@example.com",
            directory_base_url=base_url,
            directory_customer_id="C-atlas",
            directory_administrator_subject="alice@example.com",
            directory_max_pages=10,
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
            owner_id="workspace-worker",
            gmail_template=gmail_template,
            calendar_template=_calendar_configuration("https://www.googleapis.com"),
            drive_template=drive_template,
            drive_reassessment_interval_seconds=300,
            now=lambda: NOW,
        )
        supervisor = SourceActivationSupervisorV1(provider)

        assert supervisor.process_once() == 1

    assert lifecycle.snapshot.state is SourceConnectionStateV1.ACTION_REQUIRED
    assert len(requests) == 2
    assert requests[0][0].startswith("/admin/directory/v1/users?")
    assert requests[1][0].startswith("/admin/directory/v1/groups?")


def test_activation_rejects_scope_drift_after_review() -> None:
    template = configuration("https://gmail.googleapis.com").model_copy(
        update={"query": None, "label_ids": ()}
    )
    enabled = template.model_copy(update={"enabled": True})
    lifecycle = _lifecycle(template, enabled)
    narrowed = enabled.model_copy(update={"selected_mailboxes": (enabled.selected_mailboxes[0],)})
    provider = GoogleWorkspaceActivationBindingProviderV1(
        state=cast(PostgresAcquisitionState, State()),
        connect=lambda: object(),
        authority=authority(),
        issuer=cast(GoogleWorkspaceDwdTokenIssuerV1, Issuer()),
        load_gmail=lambda: narrowed,
        load_calendar=lambda: None,
        load_drive=lambda: None,
        load_drive_policy=lambda: None,
        load_lifecycle=lambda _connector, _generation: lifecycle,
        credential_reference=SECRET,
        drive_subject="alice@example.com",
        directory_base_url="http://127.0.0.1:9999",
        directory_customer_id="C-atlas",
        directory_administrator_subject="alice@example.com",
        directory_max_pages=10,
        objects=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
        owner_id="workspace-worker",
        gmail_template=template,
        calendar_template=_calendar_configuration("https://www.googleapis.com"),
        drive_template=_drive_configuration("http://127.0.0.1:9999"),
        now=lambda: NOW,
    )

    from tests.app.test_source_activation_supervisor import Runner
    from tests.app.test_source_activation_supervisor import lifecycle as peer_lifecycle

    peer = peer_lifecycle(state=SourceConnectionStateV1.ACTIVE)
    peer_runner = Runner()
    from fyralis.app.source_activation_supervisor import SourceAcquisitionBindingV1

    supervisor = SourceActivationSupervisorV1(
        lambda: (*provider(), SourceAcquisitionBindingV1(peer, peer_runner))
    )
    assert supervisor.process_once() == 2
    assert lifecycle.snapshot.state is SourceConnectionStateV1.ACTION_REQUIRED
    assert peer_runner.calls == 1


def test_activation_rejects_unqualified_filtered_gmail_lifecycle() -> None:
    template = configuration("https://gmail.googleapis.com")
    enabled = template.model_copy(update={"enabled": True})
    lifecycle = _lifecycle(template, enabled)
    provider = GoogleWorkspaceActivationBindingProviderV1(
        state=cast(PostgresAcquisitionState, State()),
        connect=lambda: object(),
        authority=authority(),
        issuer=cast(GoogleWorkspaceDwdTokenIssuerV1, Issuer()),
        load_gmail=lambda: enabled,
        load_calendar=lambda: None,
        load_drive=lambda: None,
        load_drive_policy=lambda: None,
        load_lifecycle=lambda _connector, _generation: lifecycle,
        credential_reference=SECRET,
        drive_subject="alice@example.com",
        directory_base_url="http://127.0.0.1:9999",
        directory_customer_id="C-atlas",
        directory_administrator_subject="alice@example.com",
        directory_max_pages=10,
        objects=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
        owner_id="workspace-worker",
        gmail_template=template,
        calendar_template=_calendar_configuration("https://www.googleapis.com"),
        drive_template=_drive_configuration("http://127.0.0.1:9999"),
        now=lambda: NOW,
    )

    import pytest

    with pytest.raises(ValueError, match="filtered Gmail lifecycle"):
        provider()[0].runner.process_once(on_initial_backfill_complete=lambda: None)
