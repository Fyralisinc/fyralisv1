import json
from pathlib import Path

import pytest
import yaml

from scripts import run_local_collaboration_port_forward as forward
from scripts.prepare_local_slack_onboarding import (
    NAMESPACE,
    ORIGIN,
    TENANT,
    slack_profile,
    slack_workloads,
)


def test_slack_lab_has_no_imported_authority_or_active_source():
    profile = slack_profile()
    assert set(profile) == {"tenant_id", "origin", "slack_notion"}
    assert profile["tenant_id"] == TENANT
    assert profile["origin"] == ORIGIN
    shared = profile["slack_notion"]
    assert shared["installation_generation"] == 1
    assert shared["expected_slack_workspace_id"] is None
    assert shared["slack_app"]["secret_target"]["namespace"] == NAMESPACE
    assert "client_secret" not in json.dumps(profile)
    assert "localhost:8790" not in json.dumps(profile)


def test_slack_lab_reuses_managed_roles_with_distinct_namespace_and_think_off():
    docs = [
        d
        for name in ["resources.yaml", "workloads.yaml"]
        for d in yaml.safe_load_all((Path("deploy/local/collaboration") / name).read_text())
        if d
    ]
    prepared = slack_workloads(docs)
    deployments = [d for d in prepared if d["kind"] == "Deployment"]
    assert len(deployments) == 8
    assert all(d["metadata"]["name"] != "collaboration-document-projection" for d in deployments)
    for d in prepared:
        assert d["metadata"]["namespace"] == NAMESPACE
    for d in deployments:
        role = next(c for c in d["spec"]["template"]["spec"]["containers"] if c["name"] == "role")
        env = {v["name"]: v.get("value") for v in role.get("env", [])}
        assert env["FYRALIS_THINK_ENABLED"] == "false"
        assert env["FYRALIS_ROUTE_RELEASE_ENABLED"] == "false"
        if d["metadata"]["name"] == "collaboration-evidence":
            assert role["image"].endswith(":v52")


@pytest.mark.parametrize("address", ["0.0.0.0", "192.168.1.1"])
def test_local_forward_rejects_nonloopback_before_kubectl(monkeypatch, address):
    monkeypatch.setattr(
        "sys.argv",
        [
            "forward",
            "--kubectl",
            "unused",
            "--kubeconfig",
            "unused",
            "--log",
            "unused",
            "--local-address",
            address,
        ],
    )
    with pytest.raises(SystemExit) as failure:
        forward.main()
    assert failure.value.code == 2
