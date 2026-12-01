"""Cloud packaging for existing managed Notion aggregate and document route owners."""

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


def render(tmp_path, values):
    path = tmp_path / "profiles.json"
    path.write_text(json.dumps(values))
    return parse_rendered_documents(render_chart(Path(os.environ["FYRALIS_HELM"]), CHART, path))


def deployment(documents, role):
    return next(
        item
        for item in documents
        if item["kind"] == "Deployment" and item["metadata"]["labels"]["fyralis.io/role"] == role
    )


def test_managed_profiles_share_existing_configuration_and_routes_use_projection_database(tmp_path):
    documents = render(tmp_path, json.loads(ALL_ROLES.read_text()))
    assert validate_rendered_documents(documents) == []
    for role, mounts in (("notion-aggregate", 1), ("document-routes", 2)):
        item = deployment(documents, role)
        pod = item["spec"]["template"]["spec"]
        container = pod["containers"][0]
        env = {entry["name"]: entry for entry in container["env"]}
        assert (
            env["FYRALIS_SOURCE_ONBOARDING_CONFIG"]["value"]
            == "/etc/fyralis/source-onboarding/source-onboarding.json"
        )
        assert "FYRALIS_TENANT_ID" not in env
        assert "FYRALIS_SOURCE_CREDENTIAL" not in env and "FYRALIS_MODEL_CREDENTIAL" not in env
        assert len(container["volumeMounts"]) == mounts
        assert all(mount["readOnly"] for mount in container["volumeMounts"])
        assert pod["automountServiceAccountToken"] is False
        for flag in (
            "FYRALIS_SOURCE_INTAKE_ENABLED",
            "FYRALIS_ROUTE_RELEASE_ENABLED",
            "FYRALIS_THINK_ENABLED",
        ):
            assert env[flag]["value"] == "false"
        if role == "document-routes":
            assert env["FYRALIS_DATABASE_URL"]["valueFrom"]["secretKeyRef"] == {
                "name": "fyralis-contract-fyralis-document-projection-database",
                "key": "database-url",
            }
            assert env["FYRALIS_DOCUMENT_ROUTES_OWNER_ID"]["valueFrom"] == {
                "fieldRef": {"fieldPath": "metadata.uid"}
            }
            assert not any("KAFKA" in name or "S3" in name or "AWS" in name for name in env)
    policies = {
        item["metadata"]["labels"]["fyralis.io/role"]: item["spec"]
        for item in documents
        if item["kind"] == "NetworkPolicy"
    }
    assert len(policies["notion-aggregate"]["egress"]) == 4  # DNS + database/Kafka/raw objects.
    assert len(policies["document-routes"]["egress"]) == 2  # DNS + database only.


@pytest.mark.parametrize(
    ("profile", "field"),
    [
        ("notionAggregate", "sourceOnboardingConfigMapName"),
        ("documentRoutes", "sourceOnboardingConfigMapName"),
        ("documentRoutes", "stateClaimName"),
    ],
)
def test_missing_authority_reference_rejects_then_explicit_configuration_renders(
    tmp_path, profile, field
):
    values = json.loads(ALL_ROLES.read_text())
    selected = values["roles"][profile]["runtime"]
    correct = selected[field]
    selected[field] = ""
    with pytest.raises(RuntimeError) as failure:
        render(tmp_path, values)
    assert field in str(failure.value)
    selected[field] = correct
    assert validate_rendered_documents(render(tmp_path, values)) == []


@pytest.mark.parametrize(
    "fault", ["config", "state", "writable", "database", "secret", "owner", "think", "egress"]
)
def test_routes_render_validator_rejects_authority_or_credential_substitution(tmp_path, fault):
    documents = render(tmp_path, json.loads(ALL_ROLES.read_text()))
    pod = deployment(documents, "document-routes")["spec"]["template"]["spec"]
    container = pod["containers"][0]
    env = {entry["name"]: entry for entry in container["env"]}
    if fault in {"config", "state"}:
        del pod["volumes"][0 if fault == "config" else 1]
    elif fault == "writable":
        container["volumeMounts"][1]["readOnly"] = False
    elif fault == "database":
        env["FYRALIS_DATABASE_URL"]["valueFrom"]["secretKeyRef"]["name"] = (
            "fyralis-contract-fyralis-evidence-coordinator-database"
        )
    elif fault == "secret":
        container["env"].append({"name": "FYRALIS_MODEL_CREDENTIAL", "value": "forbidden"})
    elif fault == "owner":
        env["FYRALIS_DOCUMENT_ROUTES_OWNER_ID"]["valueFrom"] = {
            "fieldRef": {"fieldPath": "metadata.name"}
        }
    elif fault == "think":
        env["FYRALIS_THINK_ENABLED"]["value"] = "true"
    else:
        policy = next(
            item
            for item in documents
            if item["kind"] == "NetworkPolicy"
            and item["metadata"]["labels"]["fyralis.io/role"] == "document-routes"
        )
        policy["spec"]["egress"] = [{}]
    assert any(
        "document-routes" in violation for violation in validate_rendered_documents(documents)
    )
