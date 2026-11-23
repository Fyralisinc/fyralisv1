import json

import pytest

from scripts.prepare_local_jira_authorization import publisher_values, resources


def test_service_limits_credentials_to_private_control_plane_and_persists_state():
    docs = resources()
    assert {d["kind"] for d in docs} == {
        "Namespace",
        "PersistentVolumeClaim",
        "Deployment",
        "Service",
    }
    deployment = next(d for d in docs if d["kind"] == "Deployment")
    assert deployment["spec"]["strategy"]["type"] == "Recreate"
    pod = deployment["spec"]["template"]["spec"]
    assert pod["automountServiceAccountToken"] is False
    main = pod["containers"][0]
    assert {v["name"] for v in main["volumeMounts"]} == {"private", "state"}
    assert main["securityContext"]["runAsNonRoot"] is True
    assert main["securityContext"]["readOnlyRootFilesystem"] is True
    assert main["readinessProbe"]["httpGet"]["scheme"] == "HTTPS"
    assert (
        next(v for v in pod["volumes"] if v["name"] == "private")["emptyDir"]["medium"] == "Memory"
    )
    assert next(v for v in pod["volumes"] if v["name"] == "state")["persistentVolumeClaim"]


def test_publisher_import_requires_private_exact_credentials(tmp_path):
    path = tmp_path / "publisher.json"
    path.write_text(json.dumps({"client_id": "qa-client", "client_secret": "synthetic-secret"}))
    path.chmod(0o600)
    assert publisher_values(path)["client_id"] == "qa-client"
    path.chmod(0o644)
    with pytest.raises(ValueError):
        publisher_values(path)
    path.chmod(0o600)
    path.write_text(
        json.dumps({"client_id": "qa-client", "client_secret": "synthetic-secret", "extra": "bad"})
    )
    with pytest.raises(ValueError):
        publisher_values(path)
