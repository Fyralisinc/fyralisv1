"""First-time machine setup must guide credential acquisition before native verification."""

import pytest

from fyralis.app.source_onboarding_machine_http import MachineCredentialSourceOnboardingHttpApp
from fyralis.app.source_onboarding_machine_runtime import _SOURCE_PRESENTATION
from tests.app.test_source_onboarding_machine import _app, _post


@pytest.mark.parametrize(
    ("source", "required_copy"),
    [
        ("fireflies", ("Developer settings", "transcript", "API key")),
        ("grafana", ("Service accounts", "Viewer", "expiration")),
        ("ashby", ("API Credentials", "jobsRead", "Organization Admin")),
        ("hibob", ("service user", "permission group", "View")),
        ("figma", ("file_content:read", "expiry", "plan access token")),
        ("aws", ("CloudFormation", "RoleArn", "external ID")),
    ],
)
def test_first_time_machine_setup_has_ordered_provider_setup_before_credential_entry(
    source, required_copy
):
    base, _ = _app([])
    name, label, help_text, help_url, fields = _SOURCE_PRESENTATION[source]
    app = MachineCredentialSourceOnboardingHttpApp(
        base._bridge,
        source_key=source,
        source_name=name,
        credential_label=label,
        credential_help_text=help_text,
        credential_help_url=help_url,
        fields=fields,
        installation_generation=2,
        origin="https://fyralis.example",
    )
    response = app.handle("GET", "/", {}, b"", csrf_token="csrf")
    text = response.body.decode()
    assert 'class="provider-setup-guide"' in text
    assert text.index("1. Prepare") < text.index("2. Save")
    assert all(copy in text for copy in required_copy)
    assert 'rel="noopener noreferrer"' in text
    assert app._bridge.lifecycle.snapshot.state.value == "setup"


def test_missing_credential_has_actionable_feedback_and_corrected_request_verifies_once():
    calls = []
    app, _ = _app(calls)
    values = {"csrf_token": "csrf", "generation": "2", "base_url": "https://grafana.example"}
    rejected = _post(app, "/credentials", values)
    assert rejected.status == 400
    assert b"Service-account token is required" in rejected.body
    assert not calls
    corrected = _post(app, "/credentials", values | {"credential": "synthetic-private-token"})
    assert corrected.status == 303
    assert len(calls) == 1 and calls[0][0] == "verify"
    assert b"synthetic-private-token" not in corrected.body


def test_missing_source_detail_preserves_secret_and_corrected_values_verify_only_once():
    calls = []
    app, store = _app(calls)
    values = {"csrf_token": "csrf", "generation": "2", "credential": "synthetic-secret-value"}
    rejected = _post(app, "/credentials", values)
    assert rejected.status == 400
    assert b"Grafana URL is required" in rejected.body
    assert b"synthetic-secret-value" not in rejected.body
    assert not calls and store.credential.get_secret_value() == "unset"
    assert app._bridge.lifecycle.snapshot.state.value == "setup"
    corrected = _post(app, "/credentials", values | {"base_url": "https://grafana.example"})
    assert corrected.status == 303
    assert [call[0] for call in calls] == ["verify"]
    assert app._bridge.lifecycle.snapshot.state.value == "authority_verified"


@pytest.mark.parametrize("credential", ["", "   "])
def test_empty_or_whitespace_credential_is_actionable_before_custody(credential):
    calls = []
    app, store = _app(calls)
    response = _post(
        app,
        "/credentials",
        {
            "csrf_token": "csrf",
            "generation": "2",
            "base_url": "https://grafana.example",
            "credential": credential,
        },
    )
    assert response.status == 400
    assert b"Service-account token is required" in response.body
    assert not calls and store.credential.get_secret_value() == "unset"
