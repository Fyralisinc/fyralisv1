"""Prepare first-time profiles without copying provider grants or identities."""

from __future__ import annotations

import json
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from typing import Any

from fyralis.app.source_onboarding_runtime import SourceOnboardingRuntimeConfigV1

NAMESPACE = "fyralis-fresh-onboarding"
TENANT = "tenant-fresh-onboarding-20261118"
ORIGIN = "https://127.0.0.1:8791"


# Secret provisioning must use the runtime owner, not merely a credential that passes SELECT 1.
DATABASE_PRINCIPALS = {
    "onboarding-runtime": "source-runtime",
    "poll-runtime": "source-runtime",
    "raw-runtime": "source-runtime",
    "evidence-runtime": "evidence-coordinator",
    "prethink-runtime": "identity-repair-redrive",
    "notion-aggregate-runtime": "notion-aggregate",
    "document-routes-runtime": "document-projection",
}


def fresh_profiles(baseline: dict[str, Any], github: dict[str, Any]) -> dict[str, Any]:
    """Copy policy/budgets only; no saved files, provider credentials or grants are inputs."""

    if github.get("authority") is not None or github.get("policy") is None:
        raise ValueError("Fresh GitHub setup requires an unbound guided policy")

    def reset(value: Any, key: str = "") -> Any:
        if isinstance(value, dict):
            return {k: reset(v, k) for k, v in value.items()}
        if isinstance(value, list):
            return [reset(v) for v in value]
        if key == "tenant_id":
            return TENANT
        if key.endswith("namespace"):
            return NAMESPACE
        if key in {"source_instance_id", "connector_installation_id"}:
            return "fresh-" + value
        if key == "installation_generation":
            return 1
        if key in {"expected_slack_workspace_id", "expected_notion_workspace_id"}:
            return None
        if isinstance(value, str):
            return value.replace(
                "secret://kubernetes/local-qualification/", f"secret://kubernetes/{NAMESPACE}/"
            )
        return value

    result: dict[str, Any] = reset(deepcopy(baseline))
    result["origin"] = ORIGIN
    result["github"] = reset(deepcopy(github))
    result["github"]["app_name"] = "Fyralis Fresh Onboarding QA"
    # Guided app custody: IDs/secrets are supplied through the protected UI, not copied.
    oauth = result["slack_notion"]
    for name in ("slack", "notion"):
        oauth.pop(name + "_client_id", None)
        oauth.pop(name + "_client_secret_reference", None)
        oauth[name + "_app"] = {
            "secret_target": {
                "namespace": NAMESPACE,
                "secret_name": name + "-app",
                "secret_key": "credential",
            },
            "secret_mount_root": "/var/run/secrets/fyralis/" + name + "-app",
            "state_directory": "/state/" + name + "-app-state",
        }
    oauth.pop("slack_signing_secret_reference", None)
    oauth["slack_oldest_timestamp"] = (
        f"{int((datetime.now(UTC) - timedelta(days=7)).timestamp())}.000000"
    )
    jira = result["jira"]
    jira.pop("oauth_client_id", None)
    jira.pop("oauth_client_secret_reference", None)
    jira["publisher_app"] = {
        "secret_target": {
            "namespace": NAMESPACE,
            "secret_name": "jira-publisher-app",
            "secret_key": "credential",
        },
        "secret_mount_root": "/var/run/secrets/fyralis/jira-publisher-app",
        "state_directory": "/state/jira-publisher-app-state",
    }
    # Initial Discord placeholders are non-authoritative schema scaffolding. Actual app/bot/guild
    # identity comes from the submitted token and administrator's explicit guild selection.
    discord = result["discord"]["authority"]
    for key in ("application_id", "bot_user_id", "guild_id"):
        discord[key] = "1"
    discord.pop("excluded_channel_ids", None)
    discord["enabled"] = False
    # GitHub guided creation requires a single Secret with three distinct keys.
    g = result["github"]
    g["private_key_namespace"] = g["webhook_namespace"] = NAMESPACE
    g["private_key_secret_name"] = g["webhook_secret_name"] = "github-app"
    g["private_key_mount_root"] = g["webhook_mount_root"] = "/var/run/secrets/fyralis/github-app"
    g["disabled_authority_path"] = "/state/github/disabled.json"
    g["activation_directory"] = "/state/github/active"
    # No unavailable enterprise source or preapproved grant is fabricated.
    result.pop("google_workspace", None)
    result.pop("signal", None)
    SourceOnboardingRuntimeConfigV1.model_validate_json(json.dumps(result), strict=True)
    return result


def fresh_workloads(documents: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep native role composition, with separate state and proxy upstream."""
    result = deepcopy(documents)
    for doc in result:
        doc["metadata"]["namespace"] = NAMESPACE
        for subject in doc.get("subjects", []):
            if "namespace" in subject:
                subject["namespace"] = NAMESPACE
        if doc["kind"] == "Role" and doc["metadata"]["name"] == "onboarding":
            doc["rules"][0]["resourceNames"].append("github-app")
        if doc["kind"] != "Deployment":
            continue
        pod = doc["spec"]["template"]["spec"]
        pod.setdefault("initContainers", [])
        role = doc["metadata"]["name"].removeprefix("collaboration-")
        for container in pod["containers"] + pod.get("initContainers", []):
            container["image"] = (
                "fyralis-collaboration-qualification:v51"
                if role == "onboarding" and container["name"] == "role"
                else "fyralis-collaboration-qualification:v52"
                if role == "evidence" and container["name"] == "role"
                else "fyralis-collaboration-qualification:v49"
            )
            # Legacy publisher credentials must never enter a fresh setup through envFrom.
            container["envFrom"] = [
                e
                for e in container.get("envFrom", [])
                if e.get("secretRef", {}).get("name") != "provider-apps"
            ]
            if container["name"] == "role" and role in {"onboarding", "poll", "webhook"}:
                container.setdefault("volumeMounts", []).append(
                    {
                        "name": "github-app",
                        "mountPath": "/var/run/secrets/fyralis/github-app",
                        "readOnly": True,
                    }
                )
        if role == "onboarding":
            # A non-secret floor policy is deployment scaffolding, not a Telegram session.
            policy = {
                "tenant_id": TENANT,
                "source_instance_id": "telegram-fresh-onboarding",
                "connector_installation_id": "telegram-fresh-onboarding",
                "installation_generation": 1,
                "account_owner_principal_id": "fresh-onboarding-operator",
                "api_id_reference": {"variable_name": "FYRALIS_TELEGRAM_API_ID"},
                "api_hash_reference": {"variable_name": "FYRALIS_TELEGRAM_API_HASH"},
                "session_encryption_key_reference": {
                    "variable_name": "FYRALIS_TELEGRAM_SESSION_KEY"
                },
                "limits": {
                    "max_dialogs_per_page": 20,
                    "max_history_items_per_page": 3,
                    "max_updates_per_batch": 20,
                    "max_process_response_bytes": 8388608,
                },
            }
            bootstrap = (
                "import os,json;from pathlib import Path;"
                "p=Path('/state/telegram/authority.json');"
                "p.parent.mkdir(parents=True,exist_ok=True,mode=0o700);"
                "p.parent.chmod(0o700);v=" + repr(json.dumps(policy, sort_keys=True)) + ";"
                "exists=p.exists();"
                "assert not p.is_symlink();"
                "assert not exists or json.loads(p.read_text())==json.loads(v);"
                "fd=None if exists else os.open(p,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);"
                "None if fd is None else os.write(fd,v.encode());"
                "None if fd is None else os.close(fd)"
            )
            pod["initContainers"].append(
                {
                    "name": "prepare-telegram-authority",
                    "image": "fyralis-collaboration-qualification:v49",
                    "imagePullPolicy": "Never",
                    "command": ["python", "-c", bootstrap],
                    "volumeMounts": [{"name": "state", "mountPath": "/state"}],
                }
            )
        for volume in pod.get("volumes", []):
            if "secret" in volume and volume["secret"]["secretName"] != "local-tls":
                volume["secret"]["optional"] = True
        if role in {"onboarding", "poll", "webhook"}:
            secret = {"secretName": "github-app", "optional": True, "defaultMode": 0o400}
            if role == "poll":
                secret["items"] = [
                    {"key": n, "path": n} for n in ["private-key.pem", "registration.json"]
                ]
            if role == "webhook":
                secret["items"] = [{"key": "webhook-secret", "path": "webhook-secret"}]
            pod["volumes"].append({"name": "github-app", "secret": secret})
    return result


def main() -> None:
    import argparse
    from pathlib import Path

    import yaml  # type: ignore[import-untyped]

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-profile", type=Path, required=True)
    parser.add_argument("--github-profile", type=Path, required=True)
    parser.add_argument("--output-directory", type=Path, required=True)
    args = parser.parse_args()
    baseline = json.loads(args.baseline_profile.read_text())
    github = json.loads(args.github_profile.read_text())
    profiles = fresh_profiles(baseline, github.get("github", github))
    root = Path(__file__).resolve().parents[1]
    documents = [
        doc
        for name in ("resources.yaml", "workloads.yaml")
        for doc in yaml.safe_load_all((root / "deploy/local/collaboration" / name).read_text())
        if doc
    ]
    # A new output directory prevents accidental overwrites of prior qualification evidence.
    args.output_directory.mkdir(mode=0o700, parents=False, exist_ok=False)
    for name, content in {
        "onboarding.json": json.dumps(profiles, indent=2) + "\n",
        "workloads.yaml": yaml.safe_dump_all(fresh_workloads(documents), sort_keys=False),
        "database-principals.json": json.dumps(DATABASE_PRINCIPALS, indent=2) + "\n",
    }.items():
        path = args.output_directory / name
        path.write_text(content)
        path.chmod(0o600)
    print("Prepared fresh profiles/workloads only; no credentials, deployment or activation")


if __name__ == "__main__":
    main()
