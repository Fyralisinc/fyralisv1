"""Audience choice correction through setup HTTP and disabled config only."""

from urllib.parse import urlencode

import pytest

from fyralis.app.notion_configuration import read_notion_configuration_v1
from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_onboarding import (
    build_managed_notion_configuration_v2,
    write_private_contract,
)
from fyralis.app.source_onboarding_slack_notion_http import SlackNotionSourceOnboardingHttpApp
from fyralis.app.trial_onboarding import TrialOnboardingSaveResultV1
from tests.app.test_source_onboarding_slack_notion_http import StubService, _bridge


@pytest.mark.parametrize("audience", ["company-wide", "team:product,employee:alice"])
def test_notion_audience_is_explicit_and_missing_choice_corrects_to_disabled_scope(
    tmp_path, audience
):
    disabled = tmp_path / "notion-disabled.json"

    class Service(StubService):
        def verify_authority(self, provider, expected_workspace_identity):
            super().verify_authority(provider, expected_workspace_identity)
            self.current = self.current.model_copy(
                update={
                    "notion": self.current.notion.model_copy(
                        update={"authorized_bot_id": "bot-synthetic"}
                    )
                }
            )
            return self.current

        def save_managed_notion_selection(self, *, resource_ids, resource_compartments):
            self.calls.append(("save-managed", resource_ids, resource_compartments))
            value = build_managed_notion_configuration_v2(
                self.current.notion,
                selected_resource_ids=resource_ids,
                resource_compartments=resource_compartments,
                tenant_id="tenant",
                source_instance_id="trial-notion-workspace-1",
                connector_installation_id="trial-notion-workspace-1",
                installation_generation=7,
                credential_variable_name="NOTION_TOKEN",
                base_url="https://api.notion.com",
            )
            write_private_contract(disabled, value)
            return TrialOnboardingSaveResultV1(notion_configuration_path=disabled)

    service = Service()
    bridge = _bridge(service)
    bridge.complete_oauth("notion", installation_generation=7, state="synthetic", code="synthetic")
    bridge.verify_authority("notion", installation_generation=7)
    app = SlackNotionSourceOnboardingHttpApp(
        bridge, provider="notion", installation_generation=7, origin="https://trial.example"
    )
    identifier = "page:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    page = app.handle("GET", "/", {}, b"", csrf_token="csrf")
    assert b"Enter or choose an audience" in page.body
    assert b'<option value="company-wide">' in page.body
    headers = {
        "origin": "https://trial.example",
        "content-type": "application/x-www-form-urlencoded",
    }
    form = dict(csrf_token="csrf", generation="7", resource_id=identifier)
    missing = app.handle("POST", "/selection", headers, urlencode(form).encode(), csrf_token="csrf")
    assert missing.status == 400 and b"Choose company-wide" in missing.body
    assert f'value="{identifier}" checked'.encode() in missing.body
    assert b"Resource selection failed safely" not in missing.body
    assert not disabled.exists() and not any(c[0] == "save-managed" for c in service.calls)
    assert bridge.lifecycle("notion").snapshot.state is SourceConnectionStateV1.AUTHORITY_VERIFIED
    forged = {**form, "resource_id": "page:foreign", "access.page:foreign": "company-wide"}
    rejected = app.handle(
        "POST", "/selection", headers, urlencode(forged).encode(), csrf_token="csrf"
    )
    assert rejected.status == 400 and not disabled.exists()
    assert bridge.lifecycle("notion").snapshot.state is SourceConnectionStateV1.AUTHORITY_VERIFIED
    form["access." + identifier] = audience
    corrected = app.handle(
        "POST", "/selection", headers, urlencode(form).encode(), csrf_token="csrf"
    )
    assert corrected.status == 303 and disabled.exists()
    value = read_notion_configuration_v1(disabled)
    assert value.enabled is False
    assert tuple(scope.replace("-", "") for scope in value.scope_ids) == (identifier,)
    assert bridge.lifecycle("notion").snapshot.state is SourceConnectionStateV1.SCOPE_SELECTED
    expected = (
        frozenset() if audience == "company-wide" else frozenset({"team:product", "employee:alice"})
    )
    assert service.calls[-1][2][identifier] == expected
    assert value.selected_pages[0].access.required_compartments == expected
