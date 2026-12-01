"""Cloud wiring for the qualified native GitHub code role."""

import json
import os
from copy import deepcopy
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
    path = tmp_path / "values.json"
    path.write_text(json.dumps(values))
    return parse_rendered_documents(render_chart(Path(os.environ["FYRALIS_HELM"]), CHART, path))


def native_code(documents):
    return next(
        d
        for d in documents
        if d["kind"] == "Deployment" and d["metadata"]["labels"]["fyralis.io/role"] == "code-index"
    )


def test_cloud_code_uses_verified_model_running_probes_and_isolated_credentials(tmp_path):
    documents = render(tmp_path, json.loads(ALL_ROLES.read_text()))
    assert validate_rendered_documents(documents) == []
    spec = native_code(documents)["spec"]
    assert spec["replicas"] == 1 and spec["strategy"] == {"type": "Recreate"}
    pod = spec["template"]["spec"]
    assert pod["automountServiceAccountToken"] is False
    assert len(pod["volumes"]) == 4
    main = pod["containers"][0]
    assert main["command"] == ["fyralis", "role", "run", "code-index"]
    env = {e["name"]: e for e in main["env"]}
    assert env["FYRALIS_CODE_EMBEDDING_MODEL_ROOT"]["value"] == "/opt/fyralis/models/jina-code"
    assert env["FYRALIS_CODE_REQUESTS_PER_TICK"]["value"] == "10"
    assert env["FYRALIS_THINK_ENABLED"]["value"] == "false"
    assert env["FYRALIS_ROUTE_RELEASE_ENABLED"]["value"] == "false"
    assert not {
        "FYRALIS_SOURCE_CREDENTIAL",
        "FYRALIS_RAW_CUSTODY_CREDENTIAL",
        "FYRALIS_MODEL_CREDENTIAL",
    } & set(env)
    assert {e["name"] for e in main["env"] if "valueFrom" in e} == {
        "FYRALIS_DATABASE_URL",
        "AWS_ACCESS_KEY_ID",
        "AWS_SECRET_ACCESS_KEY",
    }
    assert main["readinessProbe"]["httpGet"] == {"path": "/ready", "port": 8799}
    assert main["livenessProbe"]["httpGet"] == {"path": "/live", "port": 8799}
    assert all(m["readOnly"] for m in main["volumeMounts"][:3])
    assert pod["volumes"][-1] == {"name": "github-code-workspace", "emptyDir": {"sizeLimit": "4Gi"}}
    assert main["securityContext"]["readOnlyRootFilesystem"]


@pytest.mark.parametrize(
    "fault", ["think", "inline-secret", "model", "scope", "network", "probe", "workspace"]
)
def test_cloud_code_policy_rejects_wrong_authority_then_accepts_corrected_profile(tmp_path, fault):
    documents = render(tmp_path, json.loads(ALL_ROLES.read_text()))
    bad = deepcopy(documents)
    pod = native_code(bad)["spec"]["template"]["spec"]
    main = pod["containers"][0]
    env = {e["name"]: e for e in main["env"]}
    if fault == "think":
        env["FYRALIS_THINK_ENABLED"]["value"] = "true"
    elif fault == "inline-secret":
        env["AWS_SECRET_ACCESS_KEY"].clear()
        env["AWS_SECRET_ACCESS_KEY"].update({"name": "AWS_SECRET_ACCESS_KEY", "value": "fixture"})
    elif fault == "model":
        env["FYRALIS_CODE_EMBEDDING_MODEL_ROOT"]["value"] = "/unreviewed"
    elif fault == "scope":
        pod["volumes"][1]["secret"]["secretName"] = "fyralis-contract-fyralis-code-index-database"
    elif fault == "network":
        next(
            d
            for d in bad
            if d["kind"] == "NetworkPolicy"
            and d["metadata"]["labels"]["fyralis.io/role"] == "code-index"
        )["spec"]["egress"].append({})
    elif fault == "probe":
        main["readinessProbe"]["httpGet"]["port"] = 1234
    else:
        main["volumeMounts"][0]["readOnly"] = False
    assert any("code-index" in e for e in validate_rendered_documents(bad))
    assert validate_rendered_documents(documents) == []


@pytest.mark.parametrize("fault", ["missing-key", "missing-bucket", "autoscaling"])
def test_cloud_code_schema_requires_irreducible_active_configuration(tmp_path, fault):
    values = json.loads(ALL_ROLES.read_text())
    code = values["roles"]["codeIndex"]
    if fault == "missing-key":
        code["runtime"]["appSecretName"] = ""
    elif fault == "missing-bucket":
        code["runtime"]["codeS3Bucket"] = ""
    else:
        code["autoscaling"]["enabled"] = True
    with pytest.raises(RuntimeError):
        render(tmp_path, values)
