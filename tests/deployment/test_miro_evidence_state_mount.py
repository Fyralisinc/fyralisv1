"""The canonical Miro owner must see the same approved artifact metadata as its peers."""

import copy
import json
import os
from pathlib import Path

import pytest
import yaml

from scripts.check_deployment import validate_rendered_documents
from tests.deployment.test_helm_contract import ALL_ROLES
from tests.deployment.test_miro_app_setup_profile import render, values
from tests.deployment.test_notion_app_setup_profile import values as notion_values

ROOT = Path(__file__).parents[2]


def test_local_evidence_reads_current_approved_artifacts_without_provider_credentials():
    documents = list(
        yaml.safe_load_all((ROOT / "deploy/local/collaboration/workloads.yaml").read_text())
    )
    deployments = {d["metadata"]["name"]: d for d in documents if d["kind"] == "Deployment"}
    evidence = deployments["collaboration-evidence"]["spec"]["template"]["spec"]
    role = evidence["containers"][0]
    mounts = role["volumeMounts"]
    assert mounts == [
        {"name": "config", "mountPath": "/config", "readOnly": True},
        {"name": "state", "mountPath": "/state", "readOnly": True},
    ]
    assert evidence["volumes"] == [
        {"name": "config", "configMap": {"name": "onboarding-config"}},
        {
            "name": "state",
            "persistentVolumeClaim": {"claimName": "onboarding-state", "readOnly": True},
        },
    ]
    assert evidence["automountServiceAccountToken"] is False
    for name in (
        "collaboration-onboarding",
        "collaboration-poll",
        "collaboration-raw",
        "collaboration-prethink",
    ):
        peer = deployments[name]["spec"]["template"]["spec"]
        assert (
            next(v for v in peer["volumes"] if v["name"] == "state")["persistentVolumeClaim"][
                "claimName"
            ]
            == "onboarding-state"
        )
        assert peer["containers"][0]["image"] == role["image"]
    assert not any("secret" in v for v in evidence["volumes"])


@pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="requires pinned Helm")
@pytest.mark.parametrize("profile", ["miro", "notion"])
def test_helm_evidence_reads_issuer_configuration_and_state(tmp_path, profile):
    config = values() if profile == "miro" else notion_values()
    documents = render(tmp_path, config)
    assert validate_rendered_documents(documents) == []
    evidence = next(
        d
        for d in documents
        if d["kind"] == "Deployment"
        and d["metadata"]["labels"]["fyralis.io/role"] == "evidence-coordinator"
    )
    pod = evidence["spec"]["template"]["spec"]
    assert pod["containers"][0].get("volumeMounts") == [
        {
            "name": "source-onboarding-configuration",
            "mountPath": "/etc/fyralis/source-onboarding",
            "readOnly": True,
        },
        {
            "name": "source-onboarding-state",
            "mountPath": "/var/lib/fyralis/source-onboarding",
            "readOnly": True,
        },
    ]
    assert pod["volumes"] == [
        {
            "name": "source-onboarding-configuration",
            "configMap": {"name": config["sourceOnboarding"]["configMapName"]},
        },
        {
            "name": "source-onboarding-state",
            "persistentVolumeClaim": {
                "claimName": config["sourceOnboarding"]["stateClaimName"],
                "readOnly": True,
            },
        },
    ]
    assert pod["automountServiceAccountToken"] is False


@pytest.fixture(scope="module")
def miro_documents(tmp_path_factory):
    if "FYRALIS_HELM" not in os.environ:
        pytest.skip("requires pinned Helm")
    return render(tmp_path_factory.mktemp("evidence-artifacts"), values())


@pytest.mark.parametrize(
    "fault",
    [
        "missing",
        "writable",
        "foreign-state",
        "foreign-config",
        "foreign-key",
        "app-mount",
        "token-env",
    ],
)
def test_evidence_artifact_boundary_rejects_wrong_or_writable_metadata(miro_documents, fault):
    documents = copy.deepcopy(miro_documents)
    evidence = next(
        d
        for d in documents
        if d["kind"] == "Deployment"
        and d["metadata"]["labels"]["fyralis.io/role"] == "evidence-coordinator"
    )
    pod = evidence["spec"]["template"]["spec"]
    main = pod["containers"][0]
    if fault == "missing":
        main["volumeMounts"].pop()
        pod["volumes"].pop()
    elif fault == "writable":
        main["volumeMounts"][1]["readOnly"] = False
    elif fault == "foreign-state":
        pod["volumes"][1]["persistentVolumeClaim"]["claimName"] = "foreign"
    elif fault == "foreign-config":
        pod["volumes"][0]["configMap"]["name"] = "foreign"
    elif fault == "foreign-key":
        next(e for e in main["env"] if e["name"] == "FYRALIS_SOURCE_ONBOARDING_CONFIG")["value"] = (
            "/etc/fyralis/source-onboarding/foreign.json"
        )
    elif fault == "app-mount":
        pod["volumes"].append({"name": "miro-app", "secret": {"secretName": "miro-app"}})
        main["volumeMounts"].append(
            {"name": "miro-app", "mountPath": "/var/run/secrets/fyralis/miro-app", "readOnly": True}
        )
    else:
        main["env"].append(
            {
                "name": "PROVIDER_TOKEN",
                "valueFrom": {"secretKeyRef": {"name": "miro-token", "key": "credential"}},
            }
        )
    assert validate_rendered_documents(documents)


@pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="requires pinned Helm")
def test_without_issuer_default_evidence_contract_is_preserved(tmp_path):
    documents = render(tmp_path, json.loads(ALL_ROLES.read_text()))
    assert validate_rendered_documents(documents) == []
    evidence = next(
        d
        for d in documents
        if d["kind"] == "Deployment"
        and d["metadata"]["labels"]["fyralis.io/role"] == "evidence-coordinator"
    )
    pod = evidence["spec"]["template"]["spec"]
    assert "volumes" not in pod and "volumeMounts" not in pod["containers"][0]
    assert not any(
        e["name"] == "FYRALIS_SOURCE_ONBOARDING_CONFIG" for e in pod["containers"][0]["env"]
    )
