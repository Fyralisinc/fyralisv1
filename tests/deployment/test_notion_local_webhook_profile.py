"""Keep the guided Notion handshake separate from source OAuth credentials."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def test_local_notion_webhook_has_only_named_signing_patch_and_private_state():
    resources = list(
        yaml.safe_load_all((ROOT / "deploy/local/collaboration/resources.yaml").read_text())
    )
    role = next(
        r for r in resources if r["kind"] == "Role" and r["metadata"]["name"] == "notion-webhook"
    )
    assert role["rules"] == [
        {
            "apiGroups": [""],
            "resources": ["secrets"],
            "resourceNames": ["notion-webhook-signing"],
            "verbs": ["patch"],
        }
    ]
    workloads = list(
        yaml.safe_load_all((ROOT / "deploy/local/collaboration/workloads.yaml").read_text())
    )
    spec = next(
        r
        for r in workloads
        if r["kind"] == "Deployment" and r["metadata"]["name"] == "collaboration-webhook"
    )["spec"]["template"]["spec"]
    assert spec["serviceAccountName"] == "notion-webhook"
    assert spec["automountServiceAccountToken"] is False
    mounts = {m["name"]: m for m in spec["containers"][0]["volumeMounts"]}
    assert mounts["state"]["readOnly"] is True
    assert mounts["notion-webhook-state"]["subPath"] == "notion-webhook-state"
    assert mounts["notion-webhook-signing"]["readOnly"] is True
    assert not any(m["name"] == "notion-token" for m in spec["containers"][0]["volumeMounts"])
    assert mounts["notion-webhook-api"]["readOnly"] is True
    assert spec["initContainers"][0]["name"] == "prepare-notion-webhook-state"
    assert all(
        m["name"] != "notion-webhook-api"
        for c in spec["initContainers"]
        for m in c.get("volumeMounts", [])
    )
    api = next(v for v in spec["volumes"] if v["name"] == "notion-webhook-api")
    assert api["projected"]["sources"][0]["serviceAccountToken"]["expirationSeconds"] == 3600
    assert all(
        e["value"] == "false"
        for e in spec["containers"][0]["env"]
        if e["name"] in {"FYRALIS_THINK_ENABLED", "FYRALIS_ROUTE_RELEASE_ENABLED"}
    )
