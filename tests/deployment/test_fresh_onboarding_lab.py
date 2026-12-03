"""Fresh deployment preparation only; no provider authorization or ingestion is exercised."""

import json
from copy import deepcopy
from pathlib import Path

import yaml

from scripts.prepare_local_fresh_onboarding import (
    NAMESPACE,
    ORIGIN,
    TENANT,
    fresh_profiles,
    fresh_workloads,
)

ROOT = Path(__file__).parents[2]


def test_profiles_start_without_old_app_identity_or_provider_account_bindings():
    example = json.loads(
        (ROOT / "deploy/local/fresh-onboarding/onboarding.example.json").read_text()
    )
    baseline = deepcopy(example)
    baseline["slack_notion"].update(slack_client_id="old-client", notion_client_id="old-notion")
    baseline["slack_notion"]["expected_slack_workspace_id"] = "TOLD"
    baseline["discord"]["authority"].update(
        application_id="123456", bot_user_id="234567", guild_id="345678"
    )
    previous = deepcopy(baseline)
    value = fresh_profiles(baseline, example["github"])
    assert baseline == previous
    assert value["origin"] == ORIGIN and value["tenant_id"] == TENANT
    assert value["github"].get("authority") is None
    for name in ["slack", "notion"]:
        assert name + "_client_id" not in value["slack_notion"]
        assert value["slack_notion"][name + "_app"]["secret_target"]["namespace"] == NAMESPACE
    assert value["slack_notion"]["expected_slack_workspace_id"] is None
    assert set(
        value["discord"]["authority"][k] for k in ["application_id", "bot_user_id", "guild_id"]
    ) == {"1"}
    assert value["jira"]["publisher_app"]["secret_target"]["namespace"] == NAMESPACE
    assert "oauth_client_id" not in value["jira"]
    assert (
        value["github"]["private_key_secret_name"]
        == value["github"]["webhook_secret_name"]
        == "github-app"
    )
    assert value["github"]["policy"]["installation_generation"] == 1
    assert value["telegram"]["session_secret_reference"]["secret_id"].startswith(
        f"secret://kubernetes/{NAMESPACE}/"
    )
    assert {s["source_key"] for s in value["machine_sources"]} == {
        "miro",
        "fireflies",
        "grafana",
        "figma",
        "ashby",
        "hibob",
    }
    assert "google_workspace" not in value and "signal" not in value
    assert (
        value["machine_sources"][0]["canary_item_limit"]
        == previous["machine_sources"][0]["canary_item_limit"]
    )


def test_fresh_workloads_keep_native_managed_roles_but_isolate_credentials_and_network():
    baseline = [
        d
        for file in ["resources.yaml", "workloads.yaml"]
        for d in yaml.safe_load_all((ROOT / "deploy/local/collaboration" / file).read_text())
        if d
    ]
    old = deepcopy(baseline)
    documents = fresh_workloads(baseline)
    assert baseline == old
    assert all(d["metadata"]["namespace"] == NAMESPACE for d in documents)
    deployments = [d for d in documents if d["kind"] == "Deployment"]
    assert len(deployments) == 9
    for deployment in deployments:
        spec = deployment["spec"]["template"]["spec"]
        role = deployment["metadata"]["name"].removeprefix("collaboration-")
        for c in spec.get("initContainers", []):
            if c["name"] == "kafka-proxy":
                assert c["env"] == [
                    {
                        "name": "LOCAL_KAFKA_IP",
                        "valueFrom": {
                            "secretKeyRef": {"key": "LOCAL_KAFKA_IP", "name": "transport-runtime"}
                        },
                    }
                ]
        main = next(c for c in spec["containers"] if c["name"] == "role")
        assert main["image"] == (
            "fyralis-collaboration-qualification:v51"
            if role == "onboarding"
            else "fyralis-collaboration-qualification:v52"
            if role == "evidence"
            else "fyralis-collaboration-qualification:v49"
        )
        env = {e["name"]: e.get("value") for e in main.get("env", [])}
        assert env["FYRALIS_THINK_ENABLED"] == env["FYRALIS_ROUTE_RELEASE_ENABLED"] == "false"
        assert not any(
            e.get("secretRef", {}).get("name") == "provider-apps" for e in main.get("envFrom", [])
        )
        volume = next((v for v in spec["volumes"] if v["name"] == "github-app"), None)
        assert (volume is not None) == (role in {"onboarding", "poll", "webhook"})
        if role == "webhook":
            assert volume["secret"]["items"] == [
                {"key": "webhook-secret", "path": "webhook-secret"}
            ]
        if role == "poll":
            assert {x["key"] for x in volume["secret"]["items"]} == {
                "private-key.pem",
                "registration.json",
            }
    grant = next(
        d for d in documents if d["kind"] == "Role" and d["metadata"]["name"] == "onboarding"
    )
    assert "github-app" in grant["rules"][0]["resourceNames"]
    assert not any(d["kind"] == "Secret" for d in documents)


def test_existing_github_authority_is_rejected_instead_of_cloned():
    import pytest

    with pytest.raises(ValueError, match="unbound guided policy"):
        fresh_profiles({}, {"authority": {"enabled": False, "github_app_id": 123}})


def test_prethink_uses_existing_grounding_principal_not_acquisition_owner():
    from fyralis.app.database_access import load_database_access_policy
    from scripts.prepare_local_fresh_onboarding import DATABASE_PRINCIPALS

    owner = DATABASE_PRINCIPALS["prethink-runtime"]
    assert owner == "identity-repair-redrive"
    policy = load_database_access_policy()["principals"]
    assert "ingestion.primary_lifecycle_heads" in policy[owner]["table_overrides"]
    assert "ingestion.primary_lifecycle_heads" not in policy["source-runtime"]["table_overrides"]
