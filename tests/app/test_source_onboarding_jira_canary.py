from __future__ import annotations

import json
import shutil
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from pydantic import SecretStr

from fyralis.app.source_onboarding_jira_canary import capture_jira_onboarding_canary_v1
from fyralis.connectors.http import (
    EnvironmentSecretReferenceV1,
    SourceHttpLimitsV1,
    SourceRuntimeCredentialV1,
)
from fyralis.connectors.jira import JiraAcquisitionError, JiraCloudTrialInstallationConfigV1
from fyralis.connectors.runtime import TrialCustodyConflict, TrialFileCustody

FIXTURE = Path(__file__).parents[1] / "connectors/fixtures/jira/trial_v2/issues_page_1.json"


@contextmanager
def native_jira(page: dict, *, identity="account-owner"):
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append((self.path, None))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"accountId": identity}).encode())

        def do_POST(self):
            requests.append(
                (self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            )
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(page).encode())

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", requests
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=2)


def config():
    return JiraCloudTrialInstallationConfigV1(
        tenant_id="tenant-synthetic",
        source_instance_id="jira:synthetic",
        connector_installation_id="installation-synthetic",
        installation_generation=7,
        site_url="https://synthetic.atlassian.net",
        account_email="owner@example.invalid",
        expected_account_id="account-owner",
        credential_reference=EnvironmentSecretReferenceV1(variable_name="JIRA_CANARY_TOKEN"),
        allowed_project_ids=frozenset({"10001"}),
        http_limits=SourceHttpLimitsV1(max_attempts=1),
    )


def run(root, base_url, *, configuration=None, current_configuration=None, item_limit=1):
    configuration = configuration or config()
    return capture_jira_onboarding_canary_v1(
        configuration=configuration,
        credential=SourceRuntimeCredentialV1(secret=SecretStr("local-only-token")),
        root=root,
        current_configuration=current_configuration or (lambda: configuration),
        item_limit=item_limit,
        provider_free_base_url=base_url,
    )


def rich_page():
    page = json.loads(FIXTURE.read_bytes())
    issue = page["issues"][0]
    issue.update(
        expand="names,schema", self="https://synthetic.atlassian.net/rest/api/3/issue/20001"
    )
    issue["fields"]["project"].update(
        self="https://synthetic.atlassian.net/project/10001", avatarUrls={}
    )
    issue["fields"]["assignee"].update(active=True, accountType="atlassian")
    issue["fields"]["status"].update(id="3", self="https://synthetic.atlassian.net/status/3")
    return page


def test_native_rich_work_is_sealed_and_reparsed_on_same_review_restart(tmp_path):
    configuration = config()
    root = tmp_path / "review-1"
    with native_jira(rich_page()) as (base_url, requests):
        assert run(root, base_url, configuration=configuration) == 1
        assert run(root, base_url, configuration=configuration) == 1
    assert len(requests) == 2
    payload = requests[1][1]
    assert payload["maxResults"] == 1
    assert payload["jql"] == "project = 10001 ORDER BY id ASC"
    assert {"summary", "description", "project", "updated"} <= set(payload["fields"])
    assert "id" not in payload["fields"]
    manifest = TrialFileCustody(root).verify_sealed()
    assert set(manifest.resource_ids) == {"identity", "canary:issues:10001"}
    assert configuration.enabled is False
    assert not list(root.rglob("*normalized*"))


def test_mistaken_ids_only_work_can_be_explicitly_corrected_in_new_review(tmp_path):
    mistaken = {"isLast": True, "issues": [{"id": "20001"}]}
    with (
        native_jira(mistaken) as (base_url, requests),
        pytest.raises(ValueError, match="issue"),
    ):
        run(tmp_path / "mistaken-review", base_url)
    assert len(requests) == 2
    assert not TrialFileCustody(tmp_path / "mistaken-review").is_sealed()
    with native_jira(rich_page()) as (base_url, requests):
        assert run(tmp_path / "corrected-review", base_url) == 1
    assert len(requests) == 2
    assert TrialFileCustody(tmp_path / "corrected-review").verify_sealed()


@pytest.mark.parametrize("failure", ["scope", "count", "http-size", "principal"])
def test_native_invalid_work_and_identity_never_seal(tmp_path, failure):
    page = rich_page()
    configuration = config()
    identity = "account-owner"
    if failure == "scope":
        page["issues"][0]["fields"]["project"]["id"] = "99999"
    elif failure == "count":
        page["issues"] *= 2
    elif failure == "http-size":
        configuration = configuration.model_copy(
            update={"http_limits": SourceHttpLimitsV1(max_response_bytes=1024, max_attempts=1)}
        )
        page["issues"][0]["fields"]["summary"] = "x" * 2048
    else:
        identity = "wrong-account"
    with (
        native_jira(page, identity=identity) as (base_url, requests),
        pytest.raises((JiraAcquisitionError, ValueError)),
    ):
        run(tmp_path, base_url, configuration=configuration)
    assert len(requests) == (1 if failure == "principal" else 2)
    assert not TrialFileCustody(tmp_path).is_sealed()


def test_changed_disabled_authority_is_fenced_before_fetch_or_seal(tmp_path):
    original = config()
    calls = 0

    def current():
        nonlocal calls
        calls += 1
        return original if calls < 5 else original.model_copy(update={"enabled": True})

    with (
        native_jira(rich_page()) as (base_url, requests),
        pytest.raises(JiraAcquisitionError, match="authority changed"),
    ):
        run(tmp_path, base_url, configuration=original, current_configuration=current)
    assert len(requests) == 2
    assert not TrialFileCustody(tmp_path).is_sealed()


def test_sealed_restart_checks_raw_hash_and_review_identity(tmp_path):
    root = tmp_path / "review-1"
    with native_jira(rich_page()) as (base_url, requests):
        assert run(root, base_url) == 1
        with pytest.raises(TrialCustodyConflict, match="authority"):
            run(root, base_url, item_limit=2)
        # Copying prior custody into a fresh review does not silently reuse that sample.

        copied = tmp_path / "review-2"
        shutil.copytree(root, copied)
        with pytest.raises(TrialCustodyConflict, match="authority"):
            run(copied, base_url)
        raw = next((root / "raw").glob("*.json"))
        raw.write_bytes(b"tampered")
        with pytest.raises(TrialCustodyConflict, match="raw object"):
            run(root, base_url)
    assert len(requests) == 2


@pytest.mark.parametrize("item_limit", [0, 101, True])
def test_invalid_bounds_do_not_create_custody(tmp_path, item_limit):
    with pytest.raises(ValueError, match="item limit"):
        run(tmp_path / "review", "http://127.0.0.1:1", item_limit=item_limit)
    assert not (tmp_path / "review").exists()
