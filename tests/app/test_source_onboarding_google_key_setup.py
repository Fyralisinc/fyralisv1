"""Workspace credential acquisition is distinct from delegated service activation."""

import base64
import json
from urllib.parse import urlencode

import pytest
from pydantic import SecretStr

from fyralis.app.google_workspace_key_setup import GoogleWorkspaceKeySetupV1
from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_onboarding_credential_custody import (
    KubernetesSecretTargetV1,
    SourceCredentialCustodyError,
    SourceCredentialProjectionPendingError,
)
from fyralis.connectors.google_workspace import GoogleWorkspaceDwdKeyReferenceV1
from fyralis.connectors.google_workspace.dwd import GOOGLE_WORKSPACE_DWD_READONLY_SCOPES
from tests.app.test_source_onboarding_google_workspace_http import _app
from tests.connectors.test_google_workspace_dwd import (
    authority,
    private_key_pem,
    service_account_json,
)


def test_first_time_workspace_renders_exact_scopes_api_setup_and_enterprise_boundary():
    app, _, _ = _app()
    page = app.handle("GET", "/", {}, b"", csrf_token="csrf")
    for scope in GOOGLE_WORKSPACE_DWD_READONLY_SCOPES:
        assert scope.encode() in page.body
    assert b"console.cloud.google.com/iam-admin/serviceaccounts" in page.body
    assert b"console.cloud.google.com/apis/library/admin.googleapis.com" in page.body
    assert b"Personal Gmail does not provide company-wide delegation" in page.body


def _configured(tmp_path):
    app, calendar, drive = _app()
    target = KubernetesSecretTargetV1(namespace="fyralis", secret_name="workspace-key")
    mounted = tmp_path / "mount"
    mounted.mkdir()
    patches = []

    def patch(**kwargs):
        assert kwargs["target"] == target
        patches.append(json.loads(kwargs["merge_patch"]))

    setup = GoogleWorkspaceKeySetupV1(
        authority=authority(
            key_reference=GoogleWorkspaceDwdKeyReferenceV1(
                secret_id="secret://kubernetes/fyralis/workspace-key/credential"
            )
        ),
        administrator_subject="alice@example.com",
        target=target,
        mount=mounted,
        receipt=tmp_path / "state" / "key.json",
        lifecycles=lambda: {
            "gmail": app._gmail.lifecycle,
            "calendar": calendar.lifecycle,
            "drive": drive.lifecycle,
        },
        patch_secret=patch,
    )
    app._credential_setup = setup
    return app, setup, patches, calendar, drive


def _post(app, path, fields, **headers):
    return app.handle(
        "POST",
        path,
        {
            "origin": "https://fyralis.example",
            "content-type": "application/x-www-form-urlencoded",
            **headers,
        },
        urlencode(fields).encode(),
        csrf_token="csrf",
    )


def test_workspace_original_invalid_key_corrected_uploaded_projected_and_verified(tmp_path):
    app, setup, patches, calendar, drive = _configured(tmp_path)
    common = {"csrf_token": "csrf", "generation": "1"}
    rejected = _post(app, "/credentials", common | {"service_account_json": "secret-invalid"})
    assert rejected.status == 400 and b"secret-invalid" not in rejected.body
    assert patches == []
    key = service_account_json(private_key_pem()).get_secret_value()
    # Exercise the actual browser file-upload encoding, not a direct custody call.
    parts = []
    for name, value in (common | {"service_account_json": key}).items():
        filename = '; filename="key.json"' if name == "service_account_json" else ""
        parts.append(
            f'--bound\r\nContent-Disposition: form-data; name="{name}"{filename}\r\n\r\n{value}\r\n'
        )
    body = ("".join(parts) + "--bound--\r\n").encode()
    saved = app.handle(
        "POST",
        "/credentials",
        {
            "origin": "https://fyralis.example",
            "content-type": "multipart/form-data; boundary=bound",
        },
        body,
        csrf_token="csrf",
    )
    assert saved.status == 303 and len(patches) == 1
    assert key.encode() not in saved.body
    assert "private_key" not in setup.receipt.read_text()
    assert calendar.lifecycle.snapshot.state is SourceConnectionStateV1.SETUP
    blocked = _post(app, "/calendar/connect", common)
    assert blocked.status == 400 and calendar.calls == []
    assert _post(app, "/credentials/reuse", common).status == 400
    assert len(patches) == 1
    path = setup.mount / setup.target.secret_key
    path.write_bytes(base64.b64decode(patches[0]["data"]["credential"]))
    path.chmod(0o600)
    assert _post(app, "/credentials/reuse", common).status == 303
    setup.confirm()
    assert _post(app, "/calendar/connect", common).status == 303
    assert _post(app, "/drive/connect", common).status == 303
    assert calendar.calls == drive.calls == ["connect"]
    assert _post(app, "/credentials", common | {"service_account_json": key}).status == 400
    assert len(patches) == 1  # Verified service fences shared-key replacement.


@pytest.mark.parametrize(
    "change",
    [
        {"csrf_token": "wrong"},
        {"generation": "2"},
        {"unexpected": "field"},
    ],
)
def test_workspace_key_form_denies_before_custody(tmp_path, change):
    app, _, patches, calendar, _ = _configured(tmp_path)
    fields = {"csrf_token": "csrf", "generation": "1", "service_account_json": "invalid"}
    assert _post(app, "/credentials", fields | change).status in {400, 403}
    assert patches == [] and calendar.calls == []
    assert _post(app, "/credentials", fields, origin="https://evil.example").status == 403


def test_workspace_key_identity_duplicate_json_and_mismatched_projection_are_denied(tmp_path):
    _, setup, patches, _, _ = _configured(tmp_path)
    raw = service_account_json(private_key_pem()).get_secret_value()
    for invalid in (
        raw.replace('"client_id": "123456789012345678901"', '"client_id": "999"'),
        '{"client_id":"duplicate",' + raw[1:],
        raw.replace("https://oauth2.googleapis.com/token", "https://evil.example/token"),
    ):
        with pytest.raises(SourceCredentialCustodyError):
            setup.save(SecretStr(invalid))
    assert patches == []
    setup.save(SecretStr(raw))
    path = setup.mount / setup.target.secret_key
    path.write_text(service_account_json(private_key_pem()).get_secret_value())
    path.chmod(0o600)
    with pytest.raises(SourceCredentialProjectionPendingError):
        setup.confirm()
    path.write_text(raw)
    path.chmod(0o644)
    with pytest.raises(SourceCredentialCustodyError):
        setup.confirm()


def test_gmail_checks_protected_key_after_csrf_before_provider_and_recovers(tmp_path):
    from fyralis.app.source_onboarding_google_gmail_http import GoogleGmailSourceOnboardingHttpApp
    from tests.app.test_source_onboarding_google_gmail_http import Bridge

    _, setup, patches, _, _ = _configured(tmp_path)
    bridge = Bridge()
    app = GoogleGmailSourceOnboardingHttpApp(
        bridge,
        installation_generation=7,
        origin="https://fyralis.example",
        credential_ready=setup.confirm,
    )
    fields = {"csrf_token": "csrf", "generation": "7"}
    assert _post(app, "/connect", fields | {"csrf_token": "bad"}).status == 403
    assert _post(app, "/connect", fields).status == 400
    assert bridge.calls == []
    setup.save(service_account_json(private_key_pem()))
    path = setup.mount / setup.target.secret_key
    path.write_bytes(base64.b64decode(patches[0]["data"]["credential"]))
    path.chmod(0o600)
    assert _post(app, "/connect", fields).status == 303
    assert bridge.calls == [("connect", 7)]
