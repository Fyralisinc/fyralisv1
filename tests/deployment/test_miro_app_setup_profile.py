"""Independent Miro app bootstrap is off by default and grants no poll app writes."""

import copy
import json
import os
import subprocess
from pathlib import Path

import pytest
import yaml

from scripts.check_deployment import (
    parse_rendered_documents,
    render_chart,
    validate_rendered_documents,
)
from tests.deployment.test_helm_contract import ALL_ROLES, CHART
from tests.deployment.test_notion_app_setup_profile import values as notion_values

ROOT = Path(__file__).parents[2]


def values(*, notion=False, webhook=False):
    result = notion_values(webhook=webhook)
    result["notionAppSetup"]["enabled"] = notion
    result["miroAppSetup"] = {
        "enabled": True,
        "secretName": "miro-app",
        "secretKey": "credential",
        "tokenSecretName": "miro-token",
        "tokenSecretKey": "credential",
        "apiServerCidr": "10.96.0.1/32",
        "apiServerPort": 443,
    }
    token = {
        "name": "miro-token",
        "key": "credential",
        "mountPath": "/var/run/secrets/fyralis/sources/miro/credential",
    }
    result["sourceOnboarding"]["credentialSecrets"].append(token)
    result["roles"]["pollBackfill"]["runtime"]["credentialSecrets"].append(token.copy())
    return result


def render(tmp_path, config):
    path = tmp_path / "miro.values.json"
    path.write_text(json.dumps(config))
    return parse_rendered_documents(render_chart(Path(os.environ["FYRALIS_HELM"]), CHART, path))


def indexed(documents):
    return {(d["kind"], d["metadata"]["name"]): d for d in documents}


@pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="requires pinned Helm")
def test_default_off_byte_equivalence(tmp_path):
    config = json.loads(ALL_ROLES.read_text())
    before = tmp_path / "before.json"
    before.write_text(json.dumps(config))
    config["miroAppSetup"] = {
        **values()["miroAppSetup"],
        "enabled": False,
        "secretName": "",
        "tokenSecretName": "",
        "apiServerCidr": "",
    }
    after = tmp_path / "after.json"
    after.write_text(json.dumps(config))
    helm = Path(os.environ["FYRALIS_HELM"])
    original = render_chart(helm, CHART, before)
    assert original == render_chart(helm, CHART, after)
    assert "miro-app" not in original
    assert validate_rendered_documents(parse_rendered_documents(original)) == []


@pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="requires pinned Helm")
@pytest.mark.parametrize(("notion", "webhook"), [(False, False), (True, False), (True, True)])
def test_enabled_independent_and_combined_profiles(tmp_path, notion, webhook):
    documents = render(tmp_path, values(notion=notion, webhook=webhook))
    assert validate_rendered_documents(documents) == []
    assert not any(d["kind"] == "Secret" for d in documents)
    role = next(
        d
        for d in documents
        if d["kind"] == "Role"
        and d["metadata"]["labels"].get("fyralis.io/miro-app-setup") == "true"
    )
    assert role["rules"] == [
        {
            "apiGroups": [""],
            "resources": ["secrets"],
            "resourceNames": ["miro-app"],
            "verbs": ["patch"],
        }
    ]
    ui, poll = [
        next(
            d
            for d in documents
            if d["kind"] == "Deployment" and d["metadata"]["labels"]["fyralis.io/role"] == name
        )
        for name in ("source-onboarding", "poll-backfill")
    ]
    for workload in (ui, poll):
        pod = workload["spec"]["template"]["spec"]
        mounts = pod["containers"][0]["volumeMounts"]
        for path in ("/var/run/secrets/fyralis/miro-app", "/var/run/secrets/fyralis/sources/miro"):
            mount = next(m for m in mounts if m["mountPath"] == path)
            assert mount["readOnly"] is True and "subPath" not in mount
    pollpod = poll["spec"]["template"]["spec"]
    assert (
        next(
            m
            for m in pollpod["containers"][0]["volumeMounts"]
            if m["name"] == "source-onboarding-state"
        )["readOnly"]
        is True
    )
    binding = next(
        d
        for d in documents
        if d["kind"] == "RoleBinding"
        and d["metadata"]["labels"].get("fyralis.io/miro-app-setup") == "true"
    )
    assert binding["subjects"][0]["name"] == ui["spec"]["template"]["spec"]["serviceAccountName"]
    assert binding["subjects"][0]["name"] != pollpod["serviceAccountName"]


@pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="requires pinned Helm")
@pytest.mark.parametrize(
    "fault",
    [
        "verb",
        "target",
        "binding",
        "namespace",
        "app-write",
        "token-subpath",
        "token-mode",
        "receipt-write",
        "api",
        "extra-role",
    ],
)
def test_widening_rejected(tmp_path, fault):
    documents = copy.deepcopy(render(tmp_path, values()))
    role = next(
        d
        for d in documents
        if d["kind"] == "Role"
        and d["metadata"]["labels"].get("fyralis.io/miro-app-setup") == "true"
    )
    binding = next(
        d
        for d in documents
        if d["kind"] == "RoleBinding"
        and d["metadata"]["labels"].get("fyralis.io/miro-app-setup") == "true"
    )
    poll = next(
        d
        for d in documents
        if d["kind"] == "Deployment"
        and d["metadata"]["labels"]["fyralis.io/role"] == "poll-backfill"
    )
    pod = poll["spec"]["template"]["spec"]
    mounts = pod["containers"][0]["volumeMounts"]
    if fault == "verb":
        role["rules"][0]["verbs"].append("get")
    elif fault == "target":
        role["rules"][0]["resourceNames"].append("foreign")
    elif fault == "binding":
        binding["subjects"][0]["name"] = pod["serviceAccountName"]
    elif fault == "namespace":
        binding["subjects"][0]["namespace"] = "foreign"
    elif fault == "app-write":
        next(m for m in mounts if m["name"] == "miro-app")["readOnly"] = False
    elif fault == "token-subpath":
        next(m for m in mounts if m["mountPath"].endswith("/miro"))["subPath"] = "credential"
    elif fault == "token-mode":
        token = next(m for m in mounts if m["mountPath"].endswith("/miro"))
        next(v for v in pod["volumes"] if v["name"] == token["name"])["secret"]["defaultMode"] = (
            0o444
        )
    elif fault == "receipt-write":
        next(m for m in mounts if m["name"] == "source-onboarding-state")["readOnly"] = False
    elif fault == "extra-role":
        next(
            d
            for d in documents
            if d["kind"] == "Role" and d["metadata"]["labels"]["fyralis.io/role"] == "poll-backfill"
        )["rules"][0]["resourceNames"].append("miro-app")
    else:
        policy = next(
            d
            for d in documents
            if d["kind"] == "NetworkPolicy"
            and d["metadata"]["labels"]["fyralis.io/role"] == "source-onboarding"
        )
        next(r for r in policy["spec"]["egress"] if "ipBlock" in json.dumps(r))["to"][0]["ipBlock"][
            "cidr"
        ] = "0.0.0.0/0"
    assert any("Miro app setup" in e for e in validate_rendered_documents(documents))


@pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="requires pinned Helm")
@pytest.mark.parametrize(
    "fault", ["app-token", "notion-app", "foreign-state", "missing-token", "token-key", "think"]
)
def test_invalid_values_rejected(tmp_path, fault):
    config = values(notion=True)
    if fault == "app-token":
        config["miroAppSetup"]["secretName"] = "miro-token"
    elif fault == "notion-app":
        config["miroAppSetup"]["secretName"] = "notion-customer-app"
    elif fault == "foreign-state":
        config["roles"]["pollBackfill"]["runtime"]["stateClaimName"] = "foreign"
    elif fault == "missing-token":
        config["sourceOnboarding"]["credentialSecrets"].pop()
    elif fault == "token-key":
        config["miroAppSetup"]["tokenSecretKey"] = "foreign"
    else:
        config["gates"]["think"] = True
    with pytest.raises((ValueError, RuntimeError)):
        render(tmp_path, config)


def test_local_overlay_preserves_base_and_existing_notion_profile():
    kubectl = os.environ.get("FYRALIS_KUBECTL")
    if not kubectl:
        pytest.skip("requires pinned kubectl")
    root = ROOT / "deploy/local"

    def build(name):
        return indexed(
            yaml.safe_load_all(subprocess.check_output([kubectl, "kustomize", str(root / name)]))
        )

    base, notion, enabled = [
        build(name)
        for name in (
            "collaboration",
            "collaboration-notion-app-bootstrap",
            "collaboration-miro-app-bootstrap",
        )
    ]
    for name in ("miro-app", "miro-token"):
        assert enabled[("Secret", name)]["data"] == {}
    assert enabled[("Secret", "notion-app")] == notion[("Secret", "notion-app")]
    assert enabled[("Role", "onboarding-miro-app")]["rules"] == [
        {
            "apiGroups": [""],
            "resources": ["secrets"],
            "resourceNames": ["miro-app"],
            "verbs": ["patch"],
        }
    ]
    assert enabled[("RoleBinding", "onboarding-miro-app")]["subjects"] == [
        {"kind": "ServiceAccount", "name": "onboarding", "namespace": "local-qualification"}
    ]
    for role in ("onboarding", "source-runtime"):
        old = base[("Role", role)]["rules"][0]["resourceNames"]
        assert old.count("miro-token") == 1
        assert enabled[("Role", role)]["rules"][0]["resourceNames"] == old
    for name in ("collaboration-onboarding", "collaboration-poll"):
        pod = enabled[("Deployment", name)]["spec"]["template"]["spec"]
        assert (
            pod["containers"][0]["image"]
            == base[("Deployment", name)]["spec"]["template"]["spec"]["containers"][0]["image"]
        )
        for mount in pod["containers"][0]["volumeMounts"]:
            if mount["name"] in {"miro-app", "miro-token"}:
                assert mount["readOnly"] is True and "subPath" not in mount
