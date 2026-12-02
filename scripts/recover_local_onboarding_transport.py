"""Reconcile only named local-lab infrastructure addresses after Docker restarts.

No provider Secrets, lifecycle rows, operator tokens or source activation are read or changed.
"""

from __future__ import annotations

import argparse
import base64
import ipaddress
import json
import subprocess
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from psycopg.conninfo import conninfo_to_dict, make_conninfo

DATABASE_SECRETS = (
    "onboarding-runtime",
    "poll-runtime",
    "raw-runtime",
    "evidence-runtime",
    "prethink-runtime",
    "notion-aggregate-runtime",
    "document-routes-runtime",
)
LABS = {
    "fyralis-fresh-onboarding": "fyralis-fresh",
    "fyralis-slack-onboarding": "fyralis-slack",
    "fyralis-github": None,
    "local-qualification": None,
}
LEGACY_CONTAINERS = {
    "fyralis-github": {
        "postgres": "fyralis-github-reconnect-proof",
        "kafka": "fyralis-github-live-kafka",
        "s3": "fyralis-v1-ingestion-local-s3-1",
    },
    "local-qualification": {
        "postgres": "fyralis-onboarding-live-postgres",
        "kafka": "fyralis-github-live-kafka",
        "s3": "fyralis-v1-ingestion-local-s3-1",
    },
}


def deployment_secret_references(spec: dict[str, Any]) -> set[str]:
    references = set()
    for container in spec.get("containers", []) + spec.get("initContainers", []):
        for entry in container.get("env", []):
            reference = entry.get("valueFrom", {}).get("secretKeyRef")
            if reference:
                references.add(reference["name"])
        for entry in container.get("envFrom", []):
            if "secretRef" in entry:
                references.add(entry["secretRef"]["name"])
    return references


def transport_updates(
    secrets: dict[str, dict[str, str]],
    *,
    database_ip: str,
    kafka_ip: str,
    storage_ip: str,
    database_secrets: tuple[str, ...] = DATABASE_SECRETS,
) -> dict[str, dict[str, str]]:
    for address in (database_ip, kafka_ip, storage_ip):
        if not ipaddress.ip_address(address).is_private:
            raise ValueError("Local infrastructure must use private addresses")
    updates: dict[str, dict[str, str]] = {}
    for name in database_secrets:
        value = secrets[name]["FYRALIS_DATABASE_URL"]
        params = conninfo_to_dict(value)
        params["host"] = database_ip
        params.pop("hostaddr", None)
        new = make_conninfo("", **params)
        # Compare parsed values: URL/DSN formatting alone must not restart workloads.
        if conninfo_to_dict(value) != conninfo_to_dict(new):
            updates[name] = {"FYRALIS_DATABASE_URL": new}
    current = secrets["transport-runtime"]
    endpoint = urlsplit(current["FYRALIS_RAW_S3_ENDPOINT_URL"])
    if endpoint.scheme != "http" or endpoint.port != 9000 or endpoint.username:
        raise ValueError("Unexpected local object-store endpoint")
    desired = {
        "LOCAL_KAFKA_IP": kafka_ip,
        "FYRALIS_RAW_S3_ENDPOINT_URL": urlunsplit(
            (
                endpoint.scheme,
                f"{storage_ip}:9000",
                endpoint.path,
                endpoint.query,
                endpoint.fragment,
            )
        ),
    }
    changed = {key: value for key, value in desired.items() if current.get(key) != value}
    if changed:
        updates["transport-runtime"] = changed
    return updates


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--namespace", choices=LABS, required=True)
    parser.add_argument("--kubectl", default="kubectl")
    parser.add_argument("--kubeconfig", type=Path, required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument(
        "--object-store-identity",
        type=Path,
        required=True,
        help="Prior trusted JSON receipt containing object_container_id and mounts",
    )
    parser.add_argument(
        "--apply", action="store_true", help="Patch infrastructure only; restart affected roles"
    )
    args = parser.parse_args()
    identity = json.loads(args.object_store_identity.read_text())
    if not identity.get("object_container_id") or not identity.get("mounts"):
        parser.error("Object-store identity requires retained container ID and mounts")
    if args.receipt.exists():
        parser.error("Use a new receipt path; preserve earlier recovery evidence")
    kube = [args.kubectl, "--kubeconfig", str(args.kubeconfig), "-n", args.namespace]

    def run(command: list[str], payload: object = None) -> bytes:
        result = subprocess.run(
            command,
            input=None if payload is None else json.dumps(payload).encode(),
            capture_output=True,
        )
        if result.returncode:
            raise RuntimeError("Local infrastructure command failed; no secret output emitted")
        return result.stdout

    prefix = LABS[args.namespace]
    containers = LEGACY_CONTAINERS.get(args.namespace) or {
        service: f"{prefix}-{service}" for service in ("postgres", "kafka", "s3")
    }
    database_secrets = (
        ("local-runtime", "local-code-runtime")
        if args.namespace == "fyralis-github"
        else DATABASE_SECRETS
    )
    addresses = {}

    def inspect_storage() -> dict[str, Any]:
        observed = json.loads(run(["docker", "inspect", containers["s3"]]))[0]
        if (
            observed["Id"] != identity["object_container_id"]
            or observed["Mounts"] != identity["mounts"]
            or not observed["State"]["Running"]
        ):
            raise RuntimeError("Original object-store identity differs; review retained custody")
        return observed

    for service in ("postgres", "kafka", "s3"):
        container = (
            inspect_storage()
            if service == "s3"
            else json.loads(run(["docker", "inspect", containers[service]]))[0]
        )
        if not container["State"]["Running"]:
            raise RuntimeError("Start the named lab infrastructure before recovery")
        addresses[service] = container["NetworkSettings"]["Networks"]["kind"]["IPAddress"]
    values = {}
    for name in (*database_secrets, "transport-runtime"):
        secret = json.loads(run([*kube, "get", "secret", name, "-o", "json"]))
        values[name] = {
            key: base64.b64decode(value).decode() for key, value in secret["data"].items()
        }
    updates = transport_updates(
        values,
        database_ip=addresses["postgres"],
        kafka_ip=addresses["kafka"],
        storage_ip=addresses["s3"],
        database_secrets=database_secrets,
    )
    # Authenticate only to the identity-checked destination, never the obsolete IP.
    # Explicit credentials prevent fallback to a different ambient AWS identity.
    import boto3
    from botocore.config import Config

    transport = values["transport-runtime"]
    endpoint = updates.get("transport-runtime", {}).get(
        "FYRALIS_RAW_S3_ENDPOINT_URL", transport["FYRALIS_RAW_S3_ENDPOINT_URL"]
    )
    try:
        if not all(
            transport.get(key, "").strip()
            for key in (
                "AWS_ACCESS_KEY_ID",
                "AWS_SECRET_ACCESS_KEY",
                "FYRALIS_RAW_S3_BUCKET",
                "FYRALIS_RAW_S3_REGION",
            )
        ):
            raise ValueError("Storage preflight requires explicit credentials, bucket and region")
        client = boto3.client(
            "s3",
            endpoint_url=endpoint,
            aws_access_key_id=transport["AWS_ACCESS_KEY_ID"],
            aws_secret_access_key=transport["AWS_SECRET_ACCESS_KEY"],
            aws_session_token=transport.get("AWS_SESSION_TOKEN"),
            region_name=transport["FYRALIS_RAW_S3_REGION"],
            config=Config(
                connect_timeout=3,
                read_timeout=3,
                retries={"max_attempts": 0},
                s3={"addressing_style": "path"},
            ),
        )
        try:
            client.head_bucket(Bucket=transport["FYRALIS_RAW_S3_BUCKET"])
        finally:
            client.close()
    except Exception:
        raise RuntimeError(
            "Original object-store credential preflight failed; no changes applied"
        ) from None
    deployments = json.loads(run([*kube, "get", "deployments", "-o", "json"]))["items"]
    affected = []
    for deployment in deployments:
        spec = deployment["spec"]["template"]["spec"]
        refs = deployment_secret_references(spec)
        if refs.intersection(updates):
            affected.append(deployment["metadata"]["name"])
    if args.apply:
        if inspect_storage()["NetworkSettings"]["Networks"]["kind"]["IPAddress"] != addresses["s3"]:
            raise RuntimeError(
                "Original object-store address moved during preflight; retry recovery"
            )
        for name, fields in updates.items():
            run(
                [*kube, "patch", "secret", name, "--type=merge", "--patch-file=/dev/stdin"],
                {
                    "data": {
                        key: base64.b64encode(value.encode()).decode()
                        for key, value in fields.items()
                    }
                },
            )
        for name in affected:
            run([*kube, "rollout", "restart", "deployment/" + name])
    result: dict[str, Any] = {
        "namespace": args.namespace,
        "applied": args.apply,
        "changed_infrastructure_fields": {name: sorted(fields) for name, fields in updates.items()},
        "affected_deployments": affected,
        "provider_secrets_changed": False,
        "activation_changed": False,
        "object_store_preflight_passed": True,
        "think_enabled": False,
    }
    args.receipt.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with args.receipt.open("x") as output:
        args.receipt.chmod(0o600)
        json.dump(result, output, indent=2)
        output.write("\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
