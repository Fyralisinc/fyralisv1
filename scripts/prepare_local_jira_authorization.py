"""Local managed authorization service packaging; no provider or BYOC credentials are embedded."""

from __future__ import annotations

import argparse
import base64
import json
import re
import subprocess
from pathlib import Path
from typing import Any

from fyralis.app.jira_byoc_service import private_file

NAMESPACE = "fyralis-jira-authorization"
IMAGE = "fyralis-collaboration-qualification:v53"
PREPARE = """from pathlib import Path
import os
import json
import time
publisher = Path('/publisher')
while not all((publisher / name).is_file() and (publisher / name).stat().st_size
              for name in ['client_id', 'client_secret']):
    time.sleep(2)
root = Path('/private')
root.mkdir(exist_ok=True)
root.chmod(0o700)
config = json.loads(Path('/settings/base.json').read_text())
config['client_id'] = (publisher / 'client_id').read_text().strip()
for name, source in [
    ('publisher-secret', publisher / 'client_secret'),
    ('encryption-key', Path('/keys/encryption-key')),
    ('tls.key', Path('/tls-source/tls.key')),
    ('tls.crt', Path('/tls-source/tls.crt')),
]:
    p = root / name
    p.write_bytes(source.read_bytes())
    p.chmod(0o600)
    os.chown(p, 1000, 1000)
p = root / 'config.json'
p.write_text(json.dumps(config))
p.chmod(0o600)
os.chown(p, 1000, 1000)
os.chown(root, 1000, 1000)
state = Path('/state')
state.chmod(0o700)
os.chown(state, 1000, 1000)
"""


def resources(namespace: str = NAMESPACE) -> list[dict[str, Any]]:
    labels = {"app": "jira-authorization"}

    def metadata(name: str) -> dict[str, str]:
        return {"name": name, "namespace": namespace}

    mounts = [
        {"name": name, "mountPath": path, "readOnly": readonly}
        for name, path, readonly in [
            ("private", "/private", False),
            ("state", "/state", False),
            ("settings", "/settings", True),
            ("publisher", "/publisher", True),
            ("keys", "/keys", True),
            ("tls", "/tls-source", True),
        ]
    ]
    security = {
        "runAsUser": 1000,
        "runAsGroup": 1000,
        "runAsNonRoot": True,
        "allowPrivilegeEscalation": False,
        "readOnlyRootFilesystem": True,
        "capabilities": {"drop": ["ALL"]},
    }

    def probe(path: str) -> dict[str, Any]:
        return {
            "httpGet": {"path": path, "port": 8443, "scheme": "HTTPS"},
            "periodSeconds": 5,
            "failureThreshold": 12,
        }

    pod = {
        "automountServiceAccountToken": False,
        "securityContext": {"seccompProfile": {"type": "RuntimeDefault"}},
        "initContainers": [
            {
                "name": "prepare-private-config",
                "image": IMAGE,
                "imagePullPolicy": "Never",
                "command": ["python", "-B", "-c", PREPARE],
                "volumeMounts": mounts,
                "securityContext": {
                    "runAsUser": 0,
                    "allowPrivilegeEscalation": False,
                    "capabilities": {"drop": ["ALL"], "add": ["CHOWN", "FOWNER"]},
                },
                "resources": {
                    "requests": {"cpu": "10m", "memory": "64Mi"},
                    "limits": {"cpu": "500m", "memory": "256Mi"},
                },
            }
        ],
        "containers": [
            {
                "name": "authorization",
                "image": IMAGE,
                "imagePullPolicy": "Never",
                "command": ["python", "-B", "-m", "fyralis.app.jira_byoc_service"],
                "args": [
                    "--config",
                    "/private/config.json",
                    "--listen",
                    "0.0.0.0",
                    "--port",
                    "8443",
                    "--tls-certificate",
                    "/private/tls.crt",
                    "--tls-key",
                    "/private/tls.key",
                ],
                "ports": [{"containerPort": 8443}],
                "volumeMounts": [
                    {"name": "private", "mountPath": "/private", "readOnly": True},
                    {"name": "state", "mountPath": "/state"},
                ],
                "securityContext": security,
                "startupProbe": probe("/readyz"),
                "readinessProbe": probe("/readyz"),
                "livenessProbe": probe("/healthz"),
                "resources": {
                    "requests": {"cpu": "50m", "memory": "128Mi"},
                    "limits": {"cpu": "1", "memory": "512Mi"},
                },
            }
        ],
        "volumes": [
            {"name": "private", "emptyDir": {"medium": "Memory"}},
            {"name": "state", "persistentVolumeClaim": {"claimName": "jira-authorization-state"}},
            {
                "name": "settings",
                "secret": {"secretName": "jira-authorization-settings", "defaultMode": 0o400},
            },
            {
                "name": "publisher",
                "secret": {"secretName": "jira-publisher", "optional": True, "defaultMode": 0o400},
            },
            {"name": "keys", "secret": {"secretName": "jira-encryption", "defaultMode": 0o400}},
            {"name": "tls", "secret": {"secretName": "jira-tls", "defaultMode": 0o400}},
        ],
    }
    return [
        {"apiVersion": "v1", "kind": "Namespace", "metadata": {"name": namespace}},
        {
            "apiVersion": "v1",
            "kind": "PersistentVolumeClaim",
            "metadata": metadata("jira-authorization-state"),
            "spec": {
                "accessModes": ["ReadWriteOnce"],
                "resources": {"requests": {"storage": "1Gi"}},
            },
        },
        {
            "apiVersion": "apps/v1",
            "kind": "Deployment",
            "metadata": metadata("jira-authorization"),
            "spec": {
                "replicas": 1,
                "strategy": {"type": "Recreate"},
                "selector": {"matchLabels": labels},
                "template": {"metadata": {"labels": labels}, "spec": pod},
            },
        },
        {
            "apiVersion": "v1",
            "kind": "Service",
            "metadata": metadata("jira-authorization"),
            "spec": {"selector": labels, "ports": [{"port": 8443, "targetPort": 8443}]},
        },
    ]


def publisher_values(path: Path) -> dict[str, str]:
    try:
        value = json.loads(private_file(path, 8192))
        if set(value) != {"client_id", "client_secret"}:
            raise ValueError
        client, secret = value["client_id"], value["client_secret"]
        if not isinstance(client, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,512}", client):
            raise ValueError
        if (
            not isinstance(secret, str)
            or not 1 <= len(secret) <= 4096
            or any(ord(c) < 33 or ord(c) > 126 for c in secret)
        ):
            raise ValueError
        return {"client_id": client, "client_secret": secret}
    except (ValueError, TypeError, KeyError):
        raise ValueError(
            "Use a private publisher JSON file with valid client_id and client_secret only"
        ) from None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publisher-credentials", type=Path, required=True)
    parser.add_argument("--kubectl", required=True)
    parser.add_argument("--kubeconfig", required=True)
    args = parser.parse_args()
    try:
        values = publisher_values(args.publisher_credentials)
        k = [args.kubectl, "--kubeconfig", args.kubeconfig, "-n", NAMESPACE]
        current = subprocess.run(
            [*k, "get", "secret", "jira-publisher", "-o", "json"], capture_output=True, check=True
        )
        if json.loads(current.stdout).get("data"):
            raise ValueError("Publisher slot is not empty; changes require reviewed rotation")
        patch = {
            "data": {
                key: base64.b64encode(value.encode()).decode() for key, value in values.items()
            }
        }
        subprocess.run(
            [*k, "patch", "secret", "jira-publisher", "--type=merge", "--patch-file=/dev/stdin"],
            input=json.dumps(patch).encode(),
            capture_output=True,
            check=True,
        )
    except Exception:
        parser.exit(
            1,
            "Publisher import did not complete. Check private JSON, empty service slot "
            "and Kubernetes access. No credential values printed.\n",
        )
    print(
        "Publisher credentials saved only in the authorization namespace. "
        "Wait for projection/readiness before Jira authorization."
    )


if __name__ == "__main__":
    main()
