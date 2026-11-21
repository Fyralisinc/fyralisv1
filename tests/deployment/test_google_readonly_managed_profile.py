"""DWD keys are mounted read-only without granting Secret mutation authority."""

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
from tests.deployment.test_helm_contract import CHART
from tests.deployment.test_notion_webhook_setup_helm import resource
from tests.deployment.test_notion_webhook_setup_helm import values as shared_values

pytestmark = pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="requires pinned Helm")


def values(*, mixed=False):
    config = shared_values()
    config["notionWebhookSetup"]["enabled"] = False
    dwd = {
        "name": "google-workspace-dwd",
        "key": "service-account.json",
        "mountPath": "/var/run/secrets/fyralis/sources/google/service-account.json",
        "writable": False,
    }
    for target in (config["sourceOnboarding"], config["roles"]["pollBackfill"]["runtime"]):
        old = target["credentialSecrets"]
        target["credentialSecrets"] = [copy.deepcopy(dwd)] + (old if mixed else [])
    config["roles"]["pollBackfill"]["runtime"]["stateReadOnly"] = True
    return config


def render(tmp_path, config):
    path = tmp_path / "google.values.json"
    path.write_text(json.dumps(config))
    return parse_rendered_documents(render_chart(Path(os.environ["FYRALIS_HELM"]), CHART, path))


@pytest.mark.parametrize("mixed", (False, True))
def test_readonly_dwd_mount_keeps_only_explicit_mutable_secret_patch(tmp_path, mixed):
    config = values(mixed=mixed)
    documents = render(tmp_path, config)
    assert validate_rendered_documents(documents) == []
    for role, target in (
        ("source-onboarding", config["sourceOnboarding"]),
        ("poll-backfill", config["roles"]["pollBackfill"]["runtime"]),
    ):
        pod = resource(documents, "Deployment", role)["spec"]["template"]["spec"]
        main = pod["containers"][0]
        mount = next(m for m in main["volumeMounts"] if m.get("subPath") == "service-account.json")
        assert mount["readOnly"] is True
        assert (
            next(v for v in pod["volumes"] if v["name"] == mount["name"])["secret"]["secretName"]
            == "google-workspace-dwd"
        )
        names = [v["name"] for v in target["credentialSecrets"] if v.get("writable", True)]
        rules = resource(documents, "Role", role)["rules"]
        assert rules == (
            [
                {
                    "apiGroups": [""],
                    "resources": ["secrets"],
                    "resourceNames": names,
                    "verbs": ["patch"],
                }
            ]
            if names
            else []
        )
    poll = resource(documents, "Deployment", "poll-backfill")["spec"]["template"]["spec"]
    assert (
        next(
            m
            for m in poll["containers"][0]["volumeMounts"]
            if m["name"] == "source-onboarding-state"
        )["readOnly"]
        is True
    )
    for role in ("raw-normalizer", "document-projection", "document-routes"):
        pod = resource(documents, "Deployment", role)["spec"]["template"]["spec"]
        assert not any(
            v.get("secret", {}).get("secretName") == "google-workspace-dwd"
            for v in pod.get("volumes", [])
        )


def test_defaults_preserve_mutable_tokens_and_optional_app_patch(tmp_path):
    original = shared_values()
    original["notionWebhookSetup"]["enabled"] = False
    explicit = copy.deepcopy(original)
    for target in (explicit["sourceOnboarding"], explicit["roles"]["pollBackfill"]["runtime"]):
        for credential in target["credentialSecrets"]:
            credential["writable"] = True
    explicit["roles"]["pollBackfill"]["runtime"]["stateReadOnly"] = False
    assert render(tmp_path, original) == render(tmp_path, explicit)
    # The existing optional webhook retains its one named signing PATCH even
    # when every ordinary credential is mount-only; normalization leaves rules[].
    config = values()
    config["notionWebhookSetup"]["enabled"] = True
    documents = render(tmp_path, config)
    assert validate_rendered_documents(documents) == []
    rules = resource(documents, "Role", "source-onboarding")["rules"]
    assert rules[0]["resourceNames"] == [config["notionWebhookSetup"]["signingSecretName"]]


@pytest.mark.parametrize("field", ("writable", "stateReadOnly"))
def test_mistaken_boolean_is_actionable_then_explicit_correction_renders(tmp_path, field):
    config = values()
    target = (
        config["sourceOnboarding"]["credentialSecrets"][0]
        if field == "writable"
        else config["roles"]["pollBackfill"]["runtime"]
    )
    target[field] = "false"
    with pytest.raises(RuntimeError):
        render(tmp_path, config)
    target[field] = field != "writable"
    assert validate_rendered_documents(render(tmp_path, config)) == []


def test_empty_or_wildcard_secret_rules_are_never_unbounded_authority(tmp_path):
    documents = render(tmp_path, values())
    assert validate_rendered_documents(documents) == []
    for role in ("source-onboarding", "poll-backfill"):
        for names in (None, [], ["*"]):
            altered = copy.deepcopy(documents)
            resource(altered, "Role", role)["rules"] = [
                {
                    "apiGroups": [""],
                    "resources": ["secrets"],
                    "resourceNames": names,
                    "verbs": ["patch"],
                }
            ]
            assert any(role + " Role" in v for v in validate_rendered_documents(altered))


def test_document_worker_requires_trusted_cluster_identity_then_renders(tmp_path):
    config = values()
    runtime = config["roles"]["documentProjection"]["runtime"]
    runtime["normalizedKafkaClusterId"] = "qualification-cluster-from-admin"
    documents = render(tmp_path, config)
    assert validate_rendered_documents(documents) == []
    pod = resource(documents, "Deployment", "document-projection")["spec"]["template"]["spec"]
    container = pod["containers"][0]
    field = next(v for v in container["env"] if v["name"] == "FYRALIS_KAFKA_CLUSTER_ID")
    assert field == {
        "name": "FYRALIS_KAFKA_CLUSTER_ID",
        "value": "qualification-cluster-from-admin",
    }
    runtime["normalizedKafkaClusterId"] = ""
    with pytest.raises(RuntimeError, match="normalizedKafkaClusterId"):
        render(tmp_path, config)
    runtime["normalizedKafkaClusterId"] = "qualification-cluster-from-admin"
    assert validate_rendered_documents(render(tmp_path, config)) == []
    field.pop("value")
    field["valueFrom"] = {"fieldRef": {"fieldPath": "metadata.uid"}}
    assert any("cluster identity" in v for v in validate_rendered_documents(documents))
    field.pop("valueFrom")
    field["value"] = "qualification-cluster-from-admin"
    assert validate_rendered_documents(documents) == []
    container["env"].remove(field)
    assert any("document-projection" in v for v in validate_rendered_documents(documents))
