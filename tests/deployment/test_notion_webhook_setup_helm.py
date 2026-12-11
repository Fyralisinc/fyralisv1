"""Closed optional guided Notion setup permissions; existing profiles stay unchanged."""

import copy
import json
import os
from pathlib import Path

import pytest

from scripts.check_deployment import (
    parse_rendered_documents,
    render_chart,
    validate_rendered_documents,
)
from tests.deployment.test_helm_contract import ALL_ROLES, CHART

pytestmark = pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="requires pinned Helm")


def values():
    result = json.loads(ALL_ROLES.read_text())
    result["gates"].update(think=False, routeRelease=False)
    result["sourceOnboarding"] = {
        "enabled": True,
        "replicas": 1,
        "configMapName": "source-onboarding",
        "databaseSecretName": "source-database",
        "passwordHashSecretName": "source-password",
        "tlsSecretName": "source-tls",
        "stateClaimName": "source-onboarding-state",
        "credentialSecrets": [
            {
                "name": "source-jira",
                "key": "credential",
                "mountPath": "/var/run/secrets/fyralis/sources/jira/credential",
            }
        ],
        "ingressNetwork": {"namespace": "ingress", "podLabel": "gateway"},
        "databaseNetwork": {"namespace": "database", "podLabel": "postgres"},
        "providerNetwork": {"namespace": "egress", "podLabel": "https-proxy"},
    }
    result["notionWebhookSetup"] = {
        "enabled": True,
        "signingSecretName": "notion-webhook-signing",
        "signingSecretKey": "verification_token",
        "apiServerCidr": "10.96.0.1/32",
        "apiServerPort": 443,
    }
    return result


def render(tmp_path, config):
    path = tmp_path / "notion-webhook.values.json"
    path.write_text(json.dumps(config))
    return parse_rendered_documents(render_chart(Path(os.environ["FYRALIS_HELM"]), CHART, path))


def resource(documents, kind, role):
    return next(
        d
        for d in documents
        if d["kind"] == kind and d["metadata"]["labels"]["fyralis.io/role"] == role
    )


@pytest.fixture(scope="module")
def enabled(tmp_path_factory):
    return render(tmp_path_factory.mktemp("notion-webhook-helm"), values())


def test_default_none_preserves_existing_profiles_and_optional_bundle_is_exact(tmp_path, enabled):
    default = render(tmp_path, json.loads(ALL_ROLES.read_text()))
    assert validate_rendered_documents(default) == []
    assert not any(
        d["kind"] in {"Role", "RoleBinding"}
        and d["metadata"]["labels"]["fyralis.io/role"] == "webhook-api"
        for d in default
    )
    assert validate_rendered_documents(enabled) == []
    receiver = resource(enabled, "Deployment", "webhook-api")["spec"]["template"]["spec"]
    assert receiver["automountServiceAccountToken"] is False
    assert receiver["initContainers"][0]["volumeMounts"] == [
        {"name": "source-onboarding-state", "mountPath": "/state"}
    ]
    mounts = receiver["containers"][0]["volumeMounts"]
    assert [m["subPath"] for m in mounts if m.get("readOnly") is False] == ["notion-webhook-state"]
    assert next(m for m in mounts if m["name"] == "notion-webhook-signing") == {
        "name": "notion-webhook-signing",
        "mountPath": "/var/run/secrets/fyralis/notion-webhook-signing",
        "readOnly": True,
    }
    assert not any("notion-token" in json.dumps(m) for m in mounts)
    # Validation normalizes only a checked copy; operator artifacts are not mutated.
    assert (
        resource(enabled, "Deployment", "webhook-api")["metadata"]["labels"][
            "fyralis.io/notion-webhook-setup"
        ]
        == "true"
    )


@pytest.mark.parametrize("fault", ["secret", "api", "network", "state", "dedicated"])
def test_missing_or_mistaken_configuration_is_actionable_then_corrected(tmp_path, fault):
    config = values()
    if fault == "secret":
        config["notionWebhookSetup"]["signingSecretName"] = ""
    elif fault == "api":
        config["notionWebhookSetup"]["apiServerCidr"] = ""
    elif fault == "network":
        config["notionWebhookSetup"]["apiServerCidr"] = "0.0.0.0/0"
    elif fault == "state":
        config["sourceOnboarding"]["stateClaimName"] = "foreign-state"
    else:
        config["notionWebhookSetup"]["signingSecretName"] = "source-jira"
    with pytest.raises(RuntimeError) as failure:
        render(tmp_path, config)
    assert (
        "notionWebhookSetup" in str(failure.value)
        or "signingSecretName" in str(failure.value)
        or "apiServerCidr" in str(failure.value)
    )
    assert validate_rendered_documents(render(tmp_path, values())) == []


@pytest.mark.parametrize(
    "fault",
    [
        "role",
        "verb",
        "binding",
        "init-token",
        "whole-state",
        "subpath",
        "token",
        "automatic-token",
        "api",
        "signing-subpath",
        "missing-role",
        "role-api",
        "binding-meta",
        "role-extra",
        "think",
    ],
)
def test_partial_or_broadened_bundle_never_bypasses_existing_hardening(enabled, fault):
    documents = copy.deepcopy(enabled)
    pod = resource(documents, "Deployment", "webhook-api")["spec"]["template"]["spec"]
    container = pod["containers"][0]
    role = resource(documents, "Role", "webhook-api")
    if fault == "role":
        role["rules"][0]["resourceNames"].append("oauth-token")
    elif fault == "verb":
        role["rules"][0]["verbs"].append("get")
    elif fault == "binding":
        resource(documents, "RoleBinding", "webhook-api")["subjects"][0]["name"] = (
            "foreign-service-account"
        )
    elif fault == "init-token":
        pod["initContainers"][0]["volumeMounts"].append(
            {
                "name": "notion-webhook-api-access",
                "mountPath": "/var/run/secrets/kubernetes.io/serviceaccount",
                "readOnly": True,
            }
        )
    elif fault == "whole-state":
        next(
            m
            for m in container["volumeMounts"]
            if m["mountPath"] == "/var/lib/fyralis/source-onboarding"
        )["readOnly"] = False
    elif fault == "subpath":
        next(m for m in container["volumeMounts"] if m.get("subPath") == "notion-webhook-state")[
            "subPath"
        ] = "."
    elif fault == "token":
        next(v for v in pod["volumes"] if v["name"] == "notion-webhook-api-access")["projected"][
            "sources"
        ][0]["serviceAccountToken"]["expirationSeconds"] = 86400
    elif fault == "automatic-token":
        pod["automountServiceAccountToken"] = True
    elif fault == "api":
        resource(documents, "NetworkPolicy", "webhook-api")["spec"]["egress"][1]["to"] = [
            {"ipBlock": {"cidr": "0.0.0.0/0"}}
        ]
    elif fault == "signing-subpath":
        next(m for m in container["volumeMounts"] if m["name"] == "notion-webhook-signing")[
            "subPath"
        ] = "verification_token"
    elif fault == "missing-role":
        documents.remove(role)
    elif fault == "role-api":
        role["apiVersion"] = "v1"
    elif fault == "binding-meta":
        resource(documents, "RoleBinding", "webhook-api")["metadata"]["namespace"] = "foreign"
    elif fault == "role-extra":
        role["unapproved"] = True
    else:
        next(e for e in container["env"] if e["name"] == "FYRALIS_THINK_ENABLED")["value"] = "true"
    assert validate_rendered_documents(documents)
