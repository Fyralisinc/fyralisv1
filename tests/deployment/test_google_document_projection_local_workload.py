"""Google's separate document owner has a managed, credential-free local slot."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def test_local_document_projection_is_dormant_separate_and_read_only():
    documents = list(
        yaml.safe_load_all((ROOT / "deploy/local/collaboration/workloads.yaml").read_text())
    )
    deployments = {value["metadata"]["name"]: value for value in documents}
    document = deployments["collaboration-document-projection"]
    assert document["spec"]["replicas"] == 0  # No company Workspace delegation is available.
    assert deployments["collaboration-evidence"]["spec"]["replicas"] == 1
    pod = document["spec"]["template"]["spec"]
    assert pod["automountServiceAccountToken"] is False
    main = pod["containers"][0]
    assert main["args"] == ["document-projection"]
    assert "envFrom" not in main
    env = {item["name"]: item for item in main["env"]}
    assert env["FYRALIS_THINK_ENABLED"]["value"] == "false"
    assert env["FYRALIS_ROUTE_RELEASE_ENABLED"]["value"] == "false"
    assert env["FYRALIS_DATABASE_URL"]["valueFrom"]["secretKeyRef"] == {
        "name": "document-routes-runtime",
        "key": "FYRALIS_DATABASE_URL",
    }
    assert env["FYRALIS_DOCUMENT_PROJECTION_CONSUMER_GROUP"]["value"] == (
        "fyralis-collaboration-document-projection-v1"
    )
    assert {item["name"] for item in main["volumeMounts"]} == {"config", "state"}
    assert all(item["readOnly"] is True for item in main["volumeMounts"])
    assert {value["name"] for value in pod["volumes"]} == {"config", "state"}
    secret_keys = {
        item["valueFrom"]["secretKeyRef"]["key"] for item in main["env"] if "valueFrom" in item
    }
    assert secret_keys == {
        "FYRALIS_DATABASE_URL",
        "FYRALIS_KAFKA_CLUSTER_ID",
        "FYRALIS_RAW_KAFKA_ALLOW_INSECURE_PLAINTEXT",
        "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS",
        "FYRALIS_RAW_KAFKA_SECURITY_PROTOCOL",
    }
    assert len(pod["initContainers"]) == 1
    assert pod["initContainers"][0]["name"] == "kafka-proxy"
