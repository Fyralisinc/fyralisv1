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
    GoogleWorkspaceSourceOnboardingRuntimeConfigV1,
    compose_google_workspace_source_onboarding_runtime_v1,
)
from fyralis.connectors.google_workspace.dwd import GoogleWorkspaceDwdKeyReferenceV1
from tests.app.test_source_onboarding_google_gmail import configuration
from tests.app.test_source_onboarding_google_workspace_services import (
    _calendar_configuration,
    _drive_configuration,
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


def _runtime(tmp_path, monkeypatch, base_url, dsn, roles, passwords):
    _tokens(monkeypatch)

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

    return settings, store, compose(), connect


@pytest.mark.postgres
@pytest.mark.parametrize(
    "family,failure",
    [
        ("doc", (403, {}, b'{"error":"body denied"}')),
        ("sheet", (200, {}, b'{"invalid":"not a spreadsheet"}')),
    ],
)
def test_inventory_success_body_failure_corrects_same_scope_before_native_approval(
    tmp_path, monkeypatch, family, failure
):
    from tests.app.google_drive_canary_fixtures import probe_responses
    from tests.app.test_google_workspace_onboarding_successor_postgres import _verification

    root = _response(
        {
            "kind": "drive#file",
            "id": "shared_b",
            "name": "Shared",
            "mimeType": "application/vnd.google-apps.folder",
            "trashed": False,
            "driveId": "shared_b",
        }
    )
    responses = [
        *_verification("drive"),
        *_verification("drive"),
        root,
        *_verification("drive"),
        *probe_responses(family=family, failure=failure),
        *_verification("drive"),
        *probe_responses(family=family),
    ]
    expected_requests = len(responses)
    with (
        mock_source(responses) as (origin, requests),
        _disposable_database() as (dsn, roles, passwords),
    ):
        settings, _store, runtime, connect = _runtime(
            tmp_path, monkeypatch, origin, dsn, roles, passwords
        )
        app = runtime.mounted_app

        def post(action, *, selected=()):
            return app.handle(
                "POST",
                "/drive" + action,
                {
                    "content-type": "application/x-www-form-urlencoded",
                    "origin": "https://fyralis.example",
                },
                urlencode(
                    [
                        ("csrf_token", "csrf"),
                        ("generation", "1"),
                        *[("root", item) for item in selected],
                    ]
                ).encode(),
                csrf_token="csrf",
            )

        assert post("/connect").status == 303
        assert post("/selection", selected=("shared_b",)).status == 303
        initial = settings.drive_disabled_configuration_path.read_bytes()
        failure_response = post("/canary")
        assert failure_response.status == 400
        feedback = failure_response.body.decode()
        assert "Docs/Sheets" in feedback
        assert "https://console.cloud.google.com/apis/library/docs.googleapis.com" in feedback
        assert "https://console.cloud.google.com/apis/library/sheets.googleapis.com" in feedback
        assert "body denied" not in feedback and "not a spreadsheet" not in feedback
        current = runtime.service_bindings["drive"].current_lifecycle()
        assert current.snapshot.state is SourceConnectionStateV1.SCOPE_SELECTED
        assert settings.drive_disabled_configuration_path.read_bytes() == initial
        assert not settings.drive_activation_directory.exists()
        assert post("/canary").status == 303
        assert (
            runtime.service_bindings["drive"].current_lifecycle().snapshot.state
            is SourceConnectionStateV1.CANARY_PASSED
        )
        assert not settings.drive_activation_directory.exists()
        with connect() as connection:
            assert connection.execute(
                "SELECT count(*) FROM connector_runtime.raw_capture_attempts"
            ).fetchone() == (0,)
        assert len(requests) == expected_requests
