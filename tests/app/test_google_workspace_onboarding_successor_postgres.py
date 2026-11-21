"""Native independent Calendar/Drive setup, reviewed successor and cold restoration."""

from urllib.parse import urlencode

import psycopg
import pytest

from fyralis.app.database_access import bind_tenant_session
from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_google_gmail_runtime import (
    GoogleGmailSourceOnboardingRuntimeConfigV1,
)
from fyralis.app.source_onboarding_google_workspace_runtime import (
    GoogleWorkspaceCurrentLifecyclesV1,
    GoogleWorkspaceSourceOnboardingRuntimeConfigV1,
    compose_google_workspace_source_onboarding_runtime_v1,
)
from fyralis.connectors.google_workspace.dwd import GoogleWorkspaceDwdKeyReferenceV1
from tests.app.test_source_onboarding_google_gmail import configuration
from tests.app.test_source_onboarding_google_workspace_services import (
    _about,
    _calendar_configuration,
    _calendar_list,
    _directory,
    _drive_configuration,
    _drive_roots,
    _groups,
    _permission_ids,
    _response,
    _tokens,
)
from tests.connectors.test_google_workspace_dwd import (
    authority,
    private_key_pem,
    service_account_json,
)
from tests.connectors.test_source_http import mock_source
from tests.deployment.test_database_access_postgres import _disposable_database


def _verification(service):
    if service == "calendar":
        return [_directory(), _calendar_list()]
    return [_directory(), _groups(), _about(), *_permission_ids(), *_drive_roots()]


def _round(service, *, restarted=False, first=False):
    rows = _verification(service)
    if restarted:
        rows += _verification(service)
    rows += _verification(service)
    if service == "drive":
        if first:
            rows.append(_drive_roots()[0])
        rows.append(
            _response(
                {
                    "kind": "drive#file",
                    "id": "shared_b",
                    "name": "Team shared root",
                    "mimeType": "application/vnd.google-apps.folder",
                    "trashed": False,
                    "driveId": "shared_b",
                }
            )
        )
    rows += _verification(service)
    if service == "calendar":
        rows.append(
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
    else:
        from tests.app.google_drive_canary_fixtures import probe_responses

        rows.extend(probe_responses(root="root_a" if first else "shared_b"))
    rows += _verification(service)
    return rows


@pytest.mark.postgres
@pytest.mark.parametrize("service", ["calendar", "drive"])
def test_native_workspace_service_reviewed_successor_restart(tmp_path, monkeypatch, service):
    _tokens(monkeypatch)
    responses = [_response({"kind": "admin#directory#users", "users": []})]
    if service == "drive":
        responses.append(_groups())
    responses += _round(service, first=True)
    responses += _round(service, restarted=True)
    with (
        mock_source(responses) as (base_url, requests),
        _disposable_database() as (dsn, roles, passwords),
    ):

        def connect():
            connection = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            try:
                bind_tenant_session(connection, "tenant-atlas")
                return connection
            except BaseException:
                connection.close()
                raise

        store = PostgresSourceConnectionStoreV1(connect, tenant_id="tenant-atlas")
        mount = tmp_path / "key"
        mount.mkdir()
        key = service_account_json(private_key_pem()).get_secret_value()
        mounted = mount / "service-account.json"
        mounted.write_text(key)
        mounted.chmod(0o600)
        delegated = authority().model_copy(
            update={
                "key_reference": GoogleWorkspaceDwdKeyReferenceV1(
                    secret_id="secret://kubernetes/fyralis/google-workspace/service-account.json",
                )
            }
        )
        gmail = GoogleGmailSourceOnboardingRuntimeConfigV1(
            authority=delegated,
            gmail=configuration(base_url),
            directory_base_url=base_url,
            directory_customer_id="C-atlas",
            administrator_subject="alice@example.com",
            canary_item_limit=2,
            secret_namespace="fyralis",
            secret_name="google-workspace",
            secret_mount_root=mount,
            disabled_configuration_path=tmp_path / "gmail-reviewed.json",
            activation_directory=tmp_path / "gmail-active",
        )
        settings = GoogleWorkspaceSourceOnboardingRuntimeConfigV1(
            gmail=gmail,
            calendar=_calendar_configuration(base_url),
            drive=_drive_configuration(base_url),
            drive_impersonation_subject="alice@example.com",
            calendar_canary_item_limit=2,
            drive_canary_item_limit=2,
            calendar_disabled_configuration_path=tmp_path / "calendar-reviewed.json",
            calendar_activation_directory=tmp_path / "calendar-active",
            drive_disabled_configuration_path=tmp_path / "drive-reviewed.json",
            drive_activation_directory=tmp_path / "drive-active",
        )

        def compose():
            return compose_google_workspace_source_onboarding_runtime_v1(
                settings,
                origin="https://fyralis.example",
                store=store,
            )

        runtime = compose()
        app = runtime.mounted_app
        group = GoogleWorkspaceCurrentLifecyclesV1(runtime.service_bindings)
        other = "drive" if service == "calendar" else "calendar"
        field = "calendar" if service == "calendar" else "root"
        from fyralis.app.source_onboarding_google_calendar import _scope_id

        wide = (
            (
                _scope_id("alice@example.com", "alice@example.com"),
                _scope_id("alice@example.com", "team@example.com"),
            )
            if service == "calendar"
            else ("root_a", "shared_b")
        )
        narrow = (wide[-1],)
        disabled = getattr(settings, f"{service}_disabled_configuration_path")

        def get():
            return app.handle("GET", f"/{service}", {}, b"", csrf_token="csrf")

        def post(
            action, generation, selection=(), *, csrf="csrf", origin="https://fyralis.example"
        ):
            values = [("csrf_token", csrf), ("generation", str(generation))]
            values += [(field, item) for item in selection]
            return app.handle(
                "POST",
                f"/{service}{action}",
                {
                    "content-type": "application/x-www-form-urlencoded",
                    "origin": origin,
                },
                urlencode(values).encode(),
                csrf_token="csrf",
            )

        assert get().status == 200 and not requests
        assert post("/connect", 1, csrf="wrong").status == 403
        assert post("/connect", 1, origin="https://foreign.example").status == 403
        assert not requests
        assert post("/connect", 1).status == 400
        assert group[service].snapshot.state is SourceConnectionStateV1.AUTHORIZATION_READY
        assert post("/connect", 1).status == 303
        assert post("/selection", 1, wide).status == 303
        assert post("/activate", 1).status == 400
        for action in ("/canary", "/ready", "/activate"):
            assert post(action, 1).status == 303
        old = getattr(app, f"_{service}")
        first_bytes = disabled.read_bytes()
        count = len(requests)
        assert post("/selection", 1, narrow).status == 400
        assert disabled.read_bytes() == first_bytes and len(requests) == count
        assert post("/reconnect", 1).status == 303
        assert len(requests) == count
        assert (
            store.load(
                connector_installation_id=f"{service}-atlas", installation_generation=1
            ).snapshot.state
            is SourceConnectionStateV1.DISCONNECTED
        )
        assert group[service].snapshot.installation_generation == 2
        assert group[service].snapshot.state is SourceConnectionStateV1.SETUP
        assert group[service].snapshot.selected_scope_ids == ()
        assert group[other].snapshot.state is SourceConnectionStateV1.SETUP
        assert group["gmail"].snapshot.state is SourceConnectionStateV1.SETUP
        assert post("/connect", 1).status == 400 and len(requests) == count
        with pytest.raises(ValueError):
            old.run_canary(installation_generation=1)
        assert len(requests) == count
        assert post("/connect", 2).status == 303
        count = len(requests)
        restarted = compose()
        app = restarted.mounted_app
        page = get()
        assert page.status == 200 and b"Reverify" in page.body
        assert len(requests) == count
        assert post("/connect", 2).status == 303
        assert post("/selection", 2, narrow).status == 303
        for action in ("/canary", "/ready", "/activate"):
            assert post(action, 2).status == 303
        assert disabled.read_bytes() == first_bytes
        assert (disabled.parent / "generation-2" / disabled.name).is_file()
        count = len(requests)
        final = compose()
        assert (
            final.service_bindings[service].current_lifecycle().snapshot.installation_generation
            == 2
        )
        app = final.mounted_app
        assert b"connected" in get().body
        assert len(requests) == count and mounted.read_text() == key
