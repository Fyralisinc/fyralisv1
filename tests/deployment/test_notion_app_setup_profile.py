"""Optional app custody renders without granting the poller app-secret writes."""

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
from tests.deployment.test_notion_webhook_setup_helm import values as webhook_values

ROOT = Path(__file__).parents[2]


def values(*, webhook=False):
    result = webhook_values()
    result["notionWebhookSetup"]["enabled"] = webhook
    runtime = result["roles"]["pollBackfill"]["runtime"]
    runtime["stateClaimName"] = result["sourceOnboarding"]["stateClaimName"]
    runtime["sourceOnboardingConfigMapName"] = result["sourceOnboarding"]["configMapName"]
    result["notionAppSetup"] = {
        "enabled": True,
        "secretName": "notion-customer-app",
        "secretKey": "credential",
        "apiServerCidr": "10.96.0.1/32",
        "apiServerPort": 443,
    }
    return result


def render(tmp_path, config):
    path = tmp_path / "app.values.json"
    path.write_text(json.dumps(config))
    return parse_rendered_documents(render_chart(Path(os.environ["FYRALIS_HELM"]), CHART, path))


def resource(documents, kind, role):
    return next(
        d
        for d in documents
        if d["kind"] == kind
        and d["metadata"]["labels"]["fyralis.io/role"] == role
        and d["metadata"]["labels"].get("fyralis.io/notion-app-setup") != "true"
    )


@pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="requires pinned Helm")
def test_default_off_is_byte_equivalent_and_empty(tmp_path):
    baseline = json.loads(ALL_ROLES.read_text())
    omitted = tmp_path / "omitted.json"
    omitted.write_text(json.dumps(baseline))
    explicit = tmp_path / "disabled.json"
    baseline["notionAppSetup"] = {
        "enabled": False,
        "secretName": "",
        "secretKey": "credential",
        "apiServerCidr": "",
        "apiServerPort": 443,
    }
    explicit.write_text(json.dumps(baseline))
    helm = Path(os.environ["FYRALIS_HELM"])
    original = render_chart(helm, CHART, omitted)
    assert original == render_chart(helm, CHART, explicit)
    assert "notion-app-setup" not in original and "name: notion-app" not in original
    assert validate_rendered_documents(parse_rendered_documents(original)) == []


@pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="requires pinned Helm")
@pytest.mark.parametrize("webhook", [False, True])
def test_enabled_exact_app_role_mount_and_receipt_isolation(tmp_path, webhook):
    documents = render(tmp_path, values(webhook=webhook))
    assert validate_rendered_documents(documents) == []
    assert not any(d["kind"] == "Secret" for d in documents)
    role = next(
        d
        for d in documents
        if d["kind"] == "Role"
        and d["metadata"]["labels"].get("fyralis.io/notion-app-setup") == "true"
    )
    assert role["rules"] == [
        {
            "apiGroups": [""],
            "resources": ["secrets"],
            "resourceNames": ["notion-customer-app"],
            "verbs": ["patch"],
        }
    ]
    binding = next(
        d
        for d in documents
        if d["kind"] == "RoleBinding"
        and d["metadata"]["labels"].get("fyralis.io/notion-app-setup") == "true"
    )
    ui = next(
        d
        for d in documents
        if d["kind"] == "Deployment"
        and d["metadata"]["labels"]["fyralis.io/role"] == "source-onboarding"
    )
    poll = resource(documents, "Deployment", "poll-backfill")
    ui_pod = ui["spec"]["template"]["spec"]
    poll_pod = poll["spec"]["template"]["spec"]
    assert binding["subjects"] == [
        {
            "kind": "ServiceAccount",
            "name": ui_pod["serviceAccountName"],
            "namespace": "fyralis-contract",
        }
    ]
    assert poll_pod["automountServiceAccountToken"] is True
    for pod in (ui_pod, poll_pod):
        main = pod["containers"][0]
        mount = next(m for m in main["volumeMounts"] if m["name"] == "notion-app")
        assert mount == {
            "name": "notion-app",
            "mountPath": "/var/run/secrets/fyralis/notion-app",
            "readOnly": True,
        }
    assert (
        next(
            m
            for m in poll_pod["containers"][0]["volumeMounts"]
            if m["name"] == "source-onboarding-state"
        )["readOnly"]
        is True
    )


@pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="requires pinned Helm")
@pytest.mark.parametrize(
    "fault",
    [
        "target",
        "namespace",
        "verb",
        "binding",
        "poll-write",
        "subpath",
        "receipt-write",
        "extra-role",
        "api",
    ],
)
def test_broadened_app_profile_is_rejected(tmp_path, fault):
    documents = copy.deepcopy(render(tmp_path, values()))
    role = next(
        d
        for d in documents
        if d["kind"] == "Role"
        and d["metadata"]["labels"].get("fyralis.io/notion-app-setup") == "true"
    )
    binding = next(
        d
        for d in documents
        if d["kind"] == "RoleBinding"
        and d["metadata"]["labels"].get("fyralis.io/notion-app-setup") == "true"
    )
    poll = resource(documents, "Deployment", "poll-backfill")["spec"]["template"]["spec"]
    mount = next(m for m in poll["containers"][0]["volumeMounts"] if m["name"] == "notion-app")
    if fault == "target":
        role["rules"][0]["resourceNames"].append("oauth-token")
    elif fault == "namespace":
        binding["subjects"][0]["namespace"] = "foreign"
    elif fault == "verb":
        role["rules"][0]["verbs"].append("get")
    elif fault == "binding":
        binding["subjects"][0]["name"] = poll["serviceAccountName"]
    elif fault == "poll-write":
        mount["readOnly"] = False
    elif fault == "subpath":
        mount["subPath"] = "credential"
    elif fault == "receipt-write":
        next(
            m
            for m in poll["containers"][0]["volumeMounts"]
            if m["name"] == "source-onboarding-state"
        )["readOnly"] = False
    elif fault == "extra-role":
        resource(documents, "Role", "source-onboarding")["rules"][0]["resourceNames"].append(
            "notion-customer-app"
        )
    else:
        policy = resource(documents, "NetworkPolicy", "source-onboarding")
        next(r for r in policy["spec"]["egress"] if "ipBlock" in json.dumps(r))["to"][0]["ipBlock"][
            "cidr"
        ] = "0.0.0.0/0"
    assert any("Notion app setup" in error for error in validate_rendered_documents(documents))


@pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="requires pinned Helm")
@pytest.mark.parametrize("fault", ["empty", "shared-secret", "foreign-state", "think"])
def test_invalid_values_never_render(tmp_path, fault):
    config = values()
    if fault == "empty":
        config["notionAppSetup"]["secretName"] = ""
    elif fault == "shared-secret":
        config["notionAppSetup"]["secretName"] = "source-jira"
    elif fault == "foreign-state":
        config["roles"]["pollBackfill"]["runtime"]["stateClaimName"] = "foreign"
    else:
        config["gates"]["think"] = True
    with pytest.raises((ValueError, RuntimeError)):
        render(tmp_path, config)


def test_local_default_and_opt_in_profile_preserve_images_and_exact_app_permissions():
    kubectl = os.environ.get("FYRALIS_KUBECTL")
    if not kubectl:
        pytest.skip("requires pinned kubectl kustomize")
    base = ROOT / "deploy/local/collaboration"
    default = list(yaml.safe_load_all(subprocess.check_output([kubectl, "kustomize", str(base)])))
    literal = [
        d
        for name in ("resources.yaml", "workloads.yaml")
        for d in yaml.safe_load_all((base / name).read_text())
    ]

    def by_key(docs):
        return {(d["kind"], d["metadata"]["name"]): d for d in docs}

    assert by_key(default) == by_key(literal)
    assert not any(d["kind"] == "Secret" for d in default)
    enabled = list(
        yaml.safe_load_all(
            subprocess.check_output(
                [kubectl, "kustomize", str(base.parent / "collaboration-notion-app-bootstrap")]
            )
        )
    )
    indexed = by_key(enabled)
    original = by_key(default)
    assert indexed[("Secret", "notion-app")]["data"] == {}
    role = indexed[("Role", "onboarding-notion-app")]
    assert role["rules"] == [
        {
            "apiGroups": [""],
            "resources": ["secrets"],
            "resourceNames": ["notion-app"],
            "verbs": ["patch"],
        }
    ]
    assert indexed[("RoleBinding", "onboarding-notion-app")]["subjects"] == [
        {"kind": "ServiceAccount", "name": "onboarding", "namespace": "local-qualification"}
    ]
    assert indexed[("Role", "source-runtime")] == original[("Role", "source-runtime")]
    for name in ("collaboration-onboarding", "collaboration-poll"):
        pod = indexed[("Deployment", name)]["spec"]["template"]["spec"]
        previous = original[("Deployment", name)]["spec"]["template"]["spec"]
        assert pod["containers"][0]["image"] == previous["containers"][0]["image"]
        app_mount = next(
            m for m in pod["containers"][0]["volumeMounts"] if m["name"] == "notion-app"
        )
        assert app_mount["readOnly"] is True and "subPath" not in app_mount
        assert (
            next(v for v in pod["volumes"] if v["name"] == "notion-app")["secret"]["secretName"]
            == "notion-app"
        )
    poll = indexed[("Deployment", "collaboration-poll")]["spec"]["template"]["spec"]
    assert (
        next(m for m in poll["containers"][0]["volumeMounts"] if m["name"] == "state")["readOnly"]
        is True
    )
