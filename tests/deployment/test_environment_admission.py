"""Malformed rendered env correction before bundle normalization/publication."""

import json
import os
from copy import deepcopy
from pathlib import Path

import pytest
import yaml

from fyralis.app.migrations import load_migration_bundle
from scripts.check_deployment import (
    parse_rendered_documents,
    render_chart,
    validate_rendered_documents,
    write_migration_attempt_documents,
)
from tests.deployment.test_helm_contract import ALL_ROLES, CHART
from tests.deployment.test_migration_lifecycle import FIXTURE as MIGRATION_VALUES
from tests.deployment.test_miro_app_setup_profile import values as optional_values

pytestmark = pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="requires pinned Helm")


@pytest.fixture(scope="module")
def rendered(tmp_path_factory):
    directory = tmp_path_factory.mktemp("environment-admission-values")
    current_migration = json.loads(MIGRATION_VALUES.read_text())
    current_migration["migration"]["migrationSetDigest"] = (
        load_migration_bundle().migration_set_digest
    )
    migration = directory / "current-migration.json"
    migration.write_text(json.dumps(current_migration))
    optional = directory / "optional.json"
    optional.write_text(json.dumps(optional_values(notion=True, webhook=True)))
    helm = Path(os.environ["FYRALIS_HELM"])
    return {
        "roles": parse_rendered_documents(render_chart(helm, CHART, ALL_ROLES)),
        "migration": parse_rendered_documents(render_chart(helm, CHART, migration)),
        "optional": parse_rendered_documents(render_chart(helm, CHART, optional)),
    }


@pytest.mark.parametrize("profile", ["roles", "migration", "optional"])
@pytest.mark.parametrize(
    "fault",
    [
        "not-list",
        "scalar",
        "missing-name",
        "unhashable-name",
        "unhashable-value",
        "reference-not-map",
        "reference-value-not-map",
        "reference-name-not-string",
    ],
)
def test_malformed_environment_feedback_and_exact_correction_cover_each_container(
    rendered, profile, fault
):
    original = rendered[profile]
    assert validate_rendered_documents(original) == []
    original_bytes = json.dumps(original, sort_keys=True)
    producers = [
        (document_index, container_index)
        for document_index, document in enumerate(original)
        if document["kind"] in {"Deployment", "Job"}
        for container_index, _ in enumerate(document["spec"]["template"]["spec"]["containers"])
    ]
    assert producers
    for document_index, container_index in producers:
        changed = deepcopy(original)
        main = changed[document_index]["spec"]["template"]["spec"]["containers"][container_index]
        environment = main["env"]
        if fault == "not-list":
            main["env"] = {"private-sentinel-value": "not-a-list"}
        elif fault == "scalar":
            environment.append("private-sentinel-value")
        elif fault == "missing-name":
            environment.append({"value": "private-sentinel-value"})
        elif fault == "unhashable-name":
            environment[0]["name"] = ["private-sentinel-value"]
        elif fault == "unhashable-value":
            environment[0]["value"] = ["private-sentinel-value"]
        else:
            # Exercise the actual credential consumer where this producer has one.
            reference = next((e for e in environment if "valueFrom" in e), environment[0])
            reference.pop("value", None)
            if fault == "reference-name-not-string":
                reference["valueFrom"] = {
                    "secretKeyRef": {"name": ["private-sentinel-value"], "key": "credential"}
                }
            else:
                reference["valueFrom"] = (
                    "private-sentinel-value"
                    if fault == "reference-not-map"
                    else {"secretKeyRef": "private-sentinel-value"}
                )
        before = json.dumps(changed, sort_keys=True)
        violations = validate_rendered_documents(changed)
        assert violations and any("environment" in v and "rerun" in v for v in violations)
        assert "private-sentinel-value" not in repr(violations)
        assert json.dumps(changed, sort_keys=True) == before

    assert validate_rendered_documents(original) == []
    assert json.dumps(original, sort_keys=True) == original_bytes


def test_malformed_migration_render_corrects_before_private_publication(rendered, tmp_path):
    original = parse_rendered_documents(yaml.safe_dump_all(rendered["migration"]))
    bad = deepcopy(original)
    job = next(document for document in bad if document["kind"] == "Job")
    job["spec"]["template"]["spec"]["containers"][0]["env"].append("private-sentinel-value")
    bad = parse_rendered_documents(yaml.safe_dump_all(bad))
    output = tmp_path / "corrected-attempt"
    with pytest.raises(ValueError, match=r"environment.*rerun") as caught:
        write_migration_attempt_documents(bad, output)
    assert "private-sentinel-value" not in str(caught.value)
    assert not output.exists()
    paths = write_migration_attempt_documents(original, output)
    assert [p.name for p in paths] == [
        "00-service-account.yaml",
        "10-network-policy.yaml",
        "20-job.yaml",
    ]
    assert [parse_rendered_documents(p.read_text())[0]["kind"] for p in paths] == [
        "ServiceAccount",
        "NetworkPolicy",
        "Job",
    ]
    assert all(p.stat().st_mode & 0o777 == 0o600 for p in paths)
    assert output.stat().st_mode & 0o777 == 0o700
    before = [p.read_bytes() for p in paths]
    with pytest.raises(FileExistsError):
        write_migration_attempt_documents(original, output)
    assert [p.read_bytes() for p in paths] == before

    wrong_bundle = deepcopy(original)
    wrong_job = next(d for d in wrong_bundle if d["kind"] == "Job")
    wrong_job["metadata"]["annotations"]["fyralis.io/migration-set-digest"] = "0" * 64
    other_output = tmp_path / "wrong-bundle"
    with pytest.raises(ValueError, match="migration"):
        write_migration_attempt_documents(wrong_bundle, other_output)
    assert not other_output.exists()
