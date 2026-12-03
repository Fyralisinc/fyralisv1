#!/usr/bin/env python3
from __future__ import annotations

import argparse
import copy
import hashlib
import ipaddress
import json
import os
import re
import subprocess
from collections.abc import Sequence
from itertools import pairwise
from pathlib import Path
from typing import Any, cast

import yaml  # type: ignore[import-untyped]

from fyralis import __version__
from fyralis.app.commands import ROLE_SPECS, CredentialClass, RuntimeRole
from fyralis.app.migrations import load_migration_bundle
from fyralis.app.release import validate_release_manifest
from scripts.build_release import source_tree_digest
from scripts.check_release import check_manifest_artifacts
from scripts.verify_signed_release import verify_signed_release

ROOT = Path(__file__).resolve().parents[1]
CHART = ROOT / "deploy" / "helm" / "fyralis"
VALIDATION = CHART / "validation.json"
EXPECTED_HELM_VERSION = "v3.21.4"
_IMAGE = re.compile(r"ghcr\.io/fyralisinc/fyralis@sha256:[a-f0-9]{64}")
_FORBIDDEN = ("fyraliscore", "services/", "lib.shared", "lib.observability")
_API_VERSIONS = {
    "Deployment": "apps/v1",
    "HorizontalPodAutoscaler": "autoscaling/v2",
    "Job": "batch/v1",
    "NetworkPolicy": "networking.k8s.io/v1",
    "PodDisruptionBudget": "policy/v1",
    "ServiceAccount": "v1",
    "Service": "v1",
    "Role": "rbac.authorization.k8s.io/v1",
    "RoleBinding": "rbac.authorization.k8s.io/v1",
}
_SECRET_ENV = {
    CredentialClass.DATABASE: "FYRALIS_DATABASE_URL",
    CredentialClass.SOURCE: "FYRALIS_SOURCE_CREDENTIAL",
    CredentialClass.RAW_CUSTODY: "FYRALIS_RAW_CUSTODY_CREDENTIAL",
    CredentialClass.RAW_TRANSPORT: "FYRALIS_RAW_TRANSPORT_CREDENTIAL",
    CredentialClass.NORMALIZED_TRANSPORT: "FYRALIS_NORMALIZED_TRANSPORT_CREDENTIAL",
    CredentialClass.MODEL: "FYRALIS_MODEL_CREDENTIAL",
}
_SECRET_SUFFIX_KEY = {
    CredentialClass.DATABASE: ("database", "database-url"),
    CredentialClass.SOURCE: ("source", "credential"),
    CredentialClass.RAW_CUSTODY: ("raw-custody", "credential"),
    CredentialClass.RAW_TRANSPORT: ("raw-transport", "credential"),
    CredentialClass.NORMALIZED_TRANSPORT: ("normalized-transport", "credential"),
    CredentialClass.MODEL: ("model", "credential"),
}
_PLAIN_ENV = {
    "FYRALIS_ROLE",
    "FYRALIS_RELEASE_VERSION",
    "FYRALIS_ROLE_ENABLED",
    "FYRALIS_SOURCE_INTAKE_ENABLED",
    "FYRALIS_ROUTE_RELEASE_ENABLED",
    "FYRALIS_THINK_ENABLED",
    "FYRALIS_DATABASE_CONNECTIONS_PER_POD",
}
_NOTION_AGGREGATE_WORKLOAD = "notion-aggregate"
_DOCUMENT_PROJECTION_WORKLOAD = "document-projection"
_DOCUMENT_ROUTES_WORKLOAD = "document-routes"
_SOURCE_ONBOARDING_WORKLOAD = "source-onboarding"
_DEPLOYMENT_NAMES = {role.value for role in RuntimeRole} | {
    _NOTION_AGGREGATE_WORKLOAD,
    _DOCUMENT_PROJECTION_WORKLOAD,
    _DOCUMENT_ROUTES_WORKLOAD,
}
_NOTION_REQUIRED_RUNTIME_ENV = {
    "FYRALIS_EVIDENCE_COORDINATOR_WORKLOAD": "notion-aggregate",
    "FYRALIS_SOURCE_ONBOARDING_CONFIG": None,
    "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS": None,
    "FYRALIS_RAW_KAFKA_SECURITY_PROTOCOL": None,
    "FYRALIS_RAW_KAFKA_SASL_MECHANISM": None,
    "FYRALIS_NOTION_AGGREGATE_CONSUMER_GROUP_ID": None,
    "FYRALIS_RAW_S3_BUCKET": None,
    "FYRALIS_RAW_S3_REGION": None,
    "FYRALIS_RAW_S3_ADDRESSING_STYLE": None,
    "FYRALIS_RAW_S3_RETENTION_CLASS": None,
    "FYRALIS_DATABASE_CONNECT_TIMEOUT_SECONDS": None,
}
_NOTION_OPTIONAL_RUNTIME_ENV = {
    "FYRALIS_RAW_KAFKA_SASL_USERNAME",
    "FYRALIS_RAW_S3_ENDPOINT_URL",
    "FYRALIS_RAW_S3_SERVER_SIDE_ENCRYPTION",
    "FYRALIS_RAW_S3_KMS_KEY_ID",
}
_NOTION_SECRET_ENV = {
    "FYRALIS_DATABASE_URL": ("database", "database-url"),
    "FYRALIS_RAW_TRANSPORT_CREDENTIAL": ("raw-transport", "credential"),
    "AWS_ACCESS_KEY_ID": ("raw-custody", "access-key-id"),
    "AWS_SECRET_ACCESS_KEY": ("raw-custody", "secret-access-key"),
}
_DOCUMENT_PROJECTION_RUNTIME_ENV = {
    "FYRALIS_KAFKA_CLUSTER_ID",
    "FYRALIS_EVIDENCE_COORDINATOR_WORKLOAD",
    "FYRALIS_SOURCE_ONBOARDING_CONFIG",
    "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS",
    "FYRALIS_RAW_KAFKA_SECURITY_PROTOCOL",
    "FYRALIS_RAW_KAFKA_SASL_MECHANISM",
    "FYRALIS_RAW_KAFKA_SASL_USERNAME",
    "FYRALIS_DOCUMENT_PROJECTION_CONSUMER_GROUP",
    "FYRALIS_DATABASE_CONNECT_TIMEOUT_SECONDS",
}
_DOCUMENT_PROJECTION_SECRET_ENV = {
    "FYRALIS_DATABASE_URL": ("database", "database-url"),
    "FYRALIS_NORMALIZED_TRANSPORT_CREDENTIAL": ("normalized-transport", "credential"),
}
_SOURCE_POLL_REQUIRED_RUNTIME_ENV = {
    "FYRALIS_SOURCE_ONBOARDING_CONFIG",
    "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS",
    "FYRALIS_RAW_KAFKA_SECURITY_PROTOCOL",
    "FYRALIS_RAW_KAFKA_SASL_MECHANISM",
    "FYRALIS_RAW_S3_BUCKET",
    "FYRALIS_RAW_S3_REGION",
    "FYRALIS_RAW_S3_ADDRESSING_STYLE",
    "FYRALIS_RAW_S3_RETENTION_CLASS",
    "FYRALIS_DATABASE_CONNECT_TIMEOUT_SECONDS",
    "FYRALIS_JIRA_BACKFILL_DAYS",
}
_SOURCE_POLL_OPTIONAL_RUNTIME_ENV = {
    "FYRALIS_RAW_KAFKA_SASL_USERNAME",
    "FYRALIS_RAW_S3_ENDPOINT_URL",
    "FYRALIS_RAW_S3_SERVER_SIDE_ENCRYPTION",
    "FYRALIS_RAW_S3_KMS_KEY_ID",
}
_SOURCE_POLL_SECRET_ENV = {"JIRA_OAUTH_CLIENT_SECRET"}
_SOURCE_NORMALIZER_REQUIRED_RUNTIME_ENV = {
    "FYRALIS_SOURCE_ONBOARDING_CONFIG",
    "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS",
    "FYRALIS_RAW_KAFKA_SECURITY_PROTOCOL",
    "FYRALIS_RAW_KAFKA_SASL_MECHANISM",
    "FYRALIS_RAW_NORMALIZER_CONSUMER_GROUP",
    "FYRALIS_RAW_S3_BUCKET",
    "FYRALIS_RAW_S3_REGION",
    "FYRALIS_RAW_S3_ADDRESSING_STYLE",
    "FYRALIS_RAW_S3_RETENTION_CLASS",
    "FYRALIS_DATABASE_CONNECT_TIMEOUT_SECONDS",
}
_SOURCE_NORMALIZER_OPTIONAL_RUNTIME_ENV = {
    "FYRALIS_RAW_KAFKA_SASL_USERNAME",
    "FYRALIS_RAW_S3_ENDPOINT_URL",
    "FYRALIS_RAW_S3_SERVER_SIDE_ENCRYPTION",
    "FYRALIS_RAW_S3_KMS_KEY_ID",
}
_SOURCE_WEBHOOK_REQUIRED_RUNTIME_ENV = {
    "FYRALIS_SOURCE_ONBOARDING_CONFIG",
    "FYRALIS_WEBHOOK_LISTEN_HOST",
    "FYRALIS_WEBHOOK_LISTEN_PORT",
    "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS",
    "FYRALIS_RAW_KAFKA_SECURITY_PROTOCOL",
    "FYRALIS_RAW_KAFKA_SASL_MECHANISM",
    "FYRALIS_RAW_S3_BUCKET",
    "FYRALIS_RAW_S3_REGION",
    "FYRALIS_RAW_S3_ADDRESSING_STYLE",
    "FYRALIS_RAW_S3_RETENTION_CLASS",
    "FYRALIS_DATABASE_CONNECT_TIMEOUT_SECONDS",
}
_SOURCE_WEBHOOK_OPTIONAL_RUNTIME_ENV = {
    "FYRALIS_RAW_KAFKA_SASL_USERNAME",
    "FYRALIS_RAW_S3_ENDPOINT_URL",
    "FYRALIS_RAW_S3_SERVER_SIDE_ENCRYPTION",
    "FYRALIS_RAW_S3_KMS_KEY_ID",
}


def _run(command: Sequence[str]) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(command, check=False, capture_output=True, text=True)
    if result.returncode != 0:
        detail = "\n".join(part.strip() for part in (result.stdout, result.stderr) if part.strip())
        raise RuntimeError(f"command failed ({' '.join(command[:3])}): {detail[-4000:]}")
    return result


def _git(root: Path, *arguments: str) -> str:
    result = subprocess.run(
        ["git", *arguments],
        cwd=root,
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Git source check failed: {(result.stderr or result.stdout).strip()}")
    return result.stdout


def current_source_identity(root: Path) -> tuple[str, str]:
    status = _git(root, "status", "--porcelain", "--untracked-files=all")
    if status:
        raise RuntimeError("deployment proof requires a clean Git source tree")
    revision = _git(root, "rev-parse", "HEAD").strip()
    inventory = _git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    paths = [root / item for item in inventory.split("\x00") if item]
    return revision, source_tree_digest(root, paths)


def _validation_policy(chart: Path) -> dict[str, object]:
    value = json.loads((chart / "validation.json").read_text(encoding="utf-8"))
    if value != {
        "schemaVersion": "fyralis-helm-validation-v1",
        "helmVersion": EXPECTED_HELM_VERSION,
        "archiveUrl": f"https://get.helm.sh/helm-{EXPECTED_HELM_VERSION}-linux-amd64.tar.gz",
        "archiveSha256": "61f88ab166748cb19604d7884cb100ae9ccb13804ddeb98e08af167eacbb6a14",
        "binarySha256": "cd27ec335b9c961a0a098cce870fded88429210edc898fd213da0b16e67333bd",
    }:
        raise ValueError("Helm validation policy does not match the approved pin")
    return cast(dict[str, object], value)


def render_chart(
    helm: Path,
    chart: Path,
    values: Path,
    *,
    release_name: str = "fyralis-contract",
    image_digest: str | None = None,
) -> str:
    policy = _validation_policy(chart)
    if hashlib.sha256(helm.read_bytes()).hexdigest() != policy["binarySha256"]:
        raise RuntimeError("Helm executable digest does not match validation policy")
    version = _run([str(helm), "version", "--template", "{{.Version}}"]).stdout.strip()
    if version != policy["helmVersion"]:
        raise RuntimeError("Helm runtime version does not match validation policy")
    overrides = [] if image_digest is None else ["--set-string", f"image.digest={image_digest}"]
    _run([str(helm), "lint", str(chart), "--values", str(values), "--strict", *overrides])
    rendered = _run(
        [
            str(helm),
            "template",
            release_name,
            str(chart),
            "--namespace",
            "fyralis-contract",
            "--values",
            str(values),
            "--include-crds",
            *overrides,
        ]
    ).stdout
    if hashlib.sha256(helm.read_bytes()).hexdigest() != policy["binarySha256"]:
        raise RuntimeError("Helm executable changed during deployment validation")
    return rendered


def parse_rendered_documents(rendered: str) -> list[dict[str, Any]]:
    documents: list[dict[str, Any]] = []
    for raw in yaml.safe_load_all(rendered):
        if raw is None:
            continue
        if not isinstance(raw, dict):
            raise ValueError("rendered Helm document must be an object")
        documents.append(cast(dict[str, Any], raw))
    return documents


def migration_attempt_documents(
    documents: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Return only one explicit migration attempt after proving all workloads are stopped."""

    deployments = [item for item in documents if item.get("kind") == "Deployment"]
    if len(deployments) != len(_DEPLOYMENT_NAMES) or any(
        item.get("spec", {}).get("replicas") != 0 for item in deployments
    ):
        raise ValueError("migration attempts require every Fyralis workload at zero replicas")
    if any(
        item.get("kind") in {"HorizontalPodAutoscaler", "PodDisruptionBudget"} for item in documents
    ):
        raise ValueError("migration attempts cannot include workload scaling resources")
    for deployment in deployments:
        pod = _pod_spec(deployment)
        containers = [] if pod is None else pod.get("containers", [])
        if not isinstance(containers, list) or len(containers) != 1:
            raise ValueError("migration attempts require exact disabled workloads")
        environment = containers[0].get("env", []) if isinstance(containers[0], dict) else []
        by_name = {
            item.get("name"): item.get("value") for item in environment if isinstance(item, dict)
        }
        if any(
            by_name.get(name) != "false"
            for name in (
                "FYRALIS_ROLE_ENABLED",
                "FYRALIS_SOURCE_INTAKE_ENABLED",
                "FYRALIS_ROUTE_RELEASE_ENABLED",
                "FYRALIS_THINK_ENABLED",
            )
        ):
            raise ValueError("migration attempts require every workload and global gate disabled")
    by_kind = {
        kind: [
            item
            for item in documents
            if item.get("kind") == kind and _labels(item).get("fyralis.io/role") == "migration"
        ]
        for kind in ("ServiceAccount", "NetworkPolicy", "Job")
    }
    if any(len(items) != 1 for items in by_kind.values()):
        raise ValueError("render must contain exactly one migration identity, policy, and Job")
    return [by_kind["ServiceAccount"][0], by_kind["NetworkPolicy"][0], by_kind["Job"][0]]


def write_migration_attempt_documents(
    documents: list[dict[str, Any]], destination: Path
) -> tuple[Path, ...]:
    violations = validate_rendered_documents(documents)
    if violations:
        raise ValueError(f"migration attempt render is invalid: {violations}")
    selected = migration_attempt_documents(documents)
    if destination.parent.is_symlink():
        raise ValueError("migration output parent cannot be a symlink")
    destination.mkdir(mode=0o700)
    names = (
        "00-service-account.yaml",
        "10-network-policy.yaml",
        "20-job.yaml",
    )
    paths: list[Path] = []
    try:
        for name, document in zip(names, selected, strict=True):
            path = destination / name
            content = yaml.safe_dump(document, sort_keys=True).encode("utf-8")
            descriptor = os.open(
                path,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
                0o600,
            )
            paths.append(path)
            with os.fdopen(descriptor, "wb") as output:
                output.write(content)
                output.flush()
                os.fsync(output.fileno())
    except BaseException:
        for path in paths:
            path.unlink(missing_ok=True)
        destination.rmdir()
        raise
    return tuple(paths)


def validate_release_rollout_documents(
    documents: list[dict[str, Any]],
) -> list[str]:
    """Keep one-shot migration resources outside normal Helm release history."""

    if any(_labels(item).get("fyralis.io/role") == "migration" for item in documents):
        return ["main release render contains migration-attempt resources"]
    return []


def _labels(document: dict[str, Any]) -> dict[str, str]:
    metadata = document.get("metadata")
    if not isinstance(metadata, dict) or not isinstance(metadata.get("labels"), dict):
        return {}
    return cast(dict[str, str], metadata["labels"])


def _resource_name(release_name: str, suffix: str) -> str:
    base = f"{release_name}-fyralis"
    full = f"{base}-{suffix}"
    if len(full) <= 63:
        return full.removesuffix("-")
    maximum_base_length = 45 - len(suffix)
    if maximum_base_length < 1:
        raise ValueError("resource suffix is too long for a collision-resistant name")
    short_base = base[:maximum_base_length].removesuffix("-")
    identity_hash = hashlib.sha256(full.encode("utf-8")).hexdigest()[:16]
    return f"{short_base}-{identity_hash}-{suffix}"[:63].removesuffix("-")


def _selector_labels(release_name: str, role: str) -> dict[str, str]:
    return {
        "app.kubernetes.io/name": "fyralis",
        "app.kubernetes.io/instance": release_name,
        "fyralis.io/role": role,
    }


def _base_labels(release_name: str, role: str) -> dict[str, str]:
    return {
        "app.kubernetes.io/name": "fyralis",
        "app.kubernetes.io/instance": release_name,
        "app.kubernetes.io/version": __version__,
        "app.kubernetes.io/managed-by": "Helm",
        "fyralis.io/role": role,
    }


def _pod_spec(document: dict[str, Any]) -> dict[str, Any] | None:
    try:
        if document["kind"] == "Deployment":
            return cast(dict[str, Any], document["spec"]["template"]["spec"])
        if document["kind"] == "Job":
            return cast(dict[str, Any], document["spec"]["template"]["spec"])
    except (KeyError, TypeError):
        return None
    return None


def _credential_classes(environment: list[dict[str, Any]]) -> set[CredentialClass]:
    by_name = {item.get("name"): item for item in environment if isinstance(item, dict)}
    return {credential for credential, variable in _SECRET_ENV.items() if variable in by_name}


def _validate_notion_aggregate_deployment(
    deployment: dict[str, Any],
    service_account: dict[str, Any] | None,
    network_policy: dict[str, Any] | None,
    *,
    release_name: str | None,
) -> tuple[list[str], str | None]:
    """Validate the one independent Notion aggregate workload without making it a runtime role."""

    role = _NOTION_AGGREGATE_WORKLOAD
    violations: list[str] = []
    labels = _labels(deployment)
    if labels.get("app.kubernetes.io/version") != __version__:
        violations.append(f"{role} does not bind the release version label")
    if labels.get("fyralis.io/think-bearing") != "false":
        violations.append(f"{role} has an incorrect Think-bearing label")
    specification = deployment.get("spec", {})
    if not isinstance(specification, dict) or set(specification) != {
        "replicas",
        "selector",
        "template",
    }:
        violations.append(f"{role} Deployment spec contains unapproved controls")
    replicas = specification.get("replicas") if isinstance(specification, dict) else None
    if not _bounded_integer(replicas, minimum=0, maximum=100):
        violations.append(f"{role} has an invalid replica count")
    template = specification.get("template") if isinstance(specification, dict) else None
    if not isinstance(template, dict) or set(template) != {"metadata", "spec"}:
        violations.append(f"{role} Pod template contains unapproved fields")
    pod = _pod_spec(deployment)
    if pod is None:
        return [*violations, f"{role} has no valid PodSpec"], None
    active = _bounded_integer(replicas, minimum=1, maximum=100)
    if set(pod) != {
        "serviceAccountName",
        "automountServiceAccountToken",
        "terminationGracePeriodSeconds",
        "securityContext",
        "containers",
    } | ({"volumes"} if active else set()):
        violations.append(f"{role} PodSpec contains an unapproved field")
    if pod.get("terminationGracePeriodSeconds") != 30:
        violations.append(f"{role} termination grace period is not exact")
    template_metadata = template.get("metadata") if isinstance(template, dict) else None
    pod_labels = template_metadata.get("labels") if isinstance(template_metadata, dict) else None
    if not isinstance(template_metadata, dict) or set(template_metadata) != {"labels"}:
        violations.append(f"{role} Pod template metadata is not exact")
    if release_name is not None:
        expected_pod_labels = {
            **_selector_labels(release_name, role),
            "app.kubernetes.io/version": __version__,
            "fyralis.io/think-bearing": "false",
        }
        if pod_labels != expected_pod_labels:
            violations.append(f"{role} Pod labels do not match its release identity")
        expected_selector = {"matchLabels": _selector_labels(release_name, role)}
        if specification.get("selector") != expected_selector:
            violations.append(f"{role} Deployment selector is not bound to its workload")
    containers = pod.get("containers")
    if not isinstance(containers, list) or len(containers) != 1:
        return [*violations, f"{role} must have exactly one container"], None
    container = cast(dict[str, Any], containers[0])
    if set(container) != {
        "name",
        "image",
        "imagePullPolicy",
        "command",
        "env",
        "securityContext",
        "resources",
        "startupProbe",
        "livenessProbe",
        "readinessProbe",
    } | ({"volumeMounts"} if active else set()):
        violations.append(f"{role} container contains an unapproved field")
    if container.get("name") != role or container.get("imagePullPolicy") != "IfNotPresent":
        violations.append(f"{role} container identity is not exact")
    if container.get("command") != ["fyralis", "role", "run", "evidence-coordinator"]:
        violations.append(f"{role} command does not use the approved coordinator lifecycle")
    image = container.get("image")
    valid_image = image if isinstance(image, str) and _IMAGE.fullmatch(image) is not None else None
    if valid_image is None:
        violations.append(f"{role} image is not the approved digest reference")

    environment = container.get("env")
    if not isinstance(environment, list) or any(not isinstance(item, dict) for item in environment):
        violations.append(f"{role} environment is not explicit")
        environment = []
    names = [item.get("name") for item in environment if isinstance(item, dict)]
    if len(names) != len(set(names)):
        violations.append(f"{role} repeats an environment variable")
    by_name = {item.get("name"): item for item in environment if isinstance(item, dict)}
    allowed_plain = _PLAIN_ENV | set(_NOTION_REQUIRED_RUNTIME_ENV) | _NOTION_OPTIONAL_RUNTIME_ENV
    allowed = allowed_plain | set(_NOTION_SECRET_ENV)
    unknown = set(names) - allowed
    if unknown:
        violations.append(f"{role} has unapproved environment variables: {unknown}")
    expected_base = {
        "FYRALIS_ROLE": "evidence-coordinator",
        "FYRALIS_RELEASE_VERSION": __version__,
        "FYRALIS_DATABASE_CONNECTIONS_PER_POD": "1",
    }
    for name, value in expected_base.items():
        if by_name.get(name, {}).get("value") != value:
            violations.append(f"{role} has an invalid {name} value")
    for name in (
        "FYRALIS_ROLE_ENABLED",
        "FYRALIS_SOURCE_INTAKE_ENABLED",
        "FYRALIS_ROUTE_RELEASE_ENABLED",
        "FYRALIS_THINK_ENABLED",
    ):
        if by_name.get(name, {}).get("value") not in {"true", "false"}:
            violations.append(f"{role} has a noncanonical {name} value")
    for name, fixed in _NOTION_REQUIRED_RUNTIME_ENV.items():
        item = by_name.get(name, {})
        setting_value = item.get("value")
        if set(item) != {"name", "value"} or not isinstance(setting_value, str):
            violations.append(f"{role} has a malformed required setting {name}")
        elif fixed is not None and setting_value != fixed:
            violations.append(f"{role} has an invalid {name} value")
    for name in allowed_plain:
        plain_item = by_name.get(name)
        if plain_item is not None and (
            set(plain_item) != {"name", "value"} or "valueFrom" in plain_item
        ):
            violations.append(f"{role} has a malformed plain setting {name}")

    active = _bounded_integer(replicas, minimum=1, maximum=100)
    enabled = by_name.get("FYRALIS_ROLE_ENABLED", {}).get("value")
    if active and enabled != "true":
        violations.append(f"{role} is active while its workload switch is off")
    if by_name.get("FYRALIS_SOURCE_INTAKE_ENABLED", {}).get("value") != "false":
        violations.append(f"{role} must not enable source acquisition")
    if by_name.get("FYRALIS_ROUTE_RELEASE_ENABLED", {}).get("value") != "false":
        violations.append(f"{role} must keep route release disabled")
    if by_name.get("FYRALIS_THINK_ENABLED", {}).get("value") != "false":
        violations.append(f"{role} must keep Think disabled")
    if active:
        for name in _NOTION_REQUIRED_RUNTIME_ENV:
            runtime_value = by_name.get(name, {}).get("value")
            if not isinstance(runtime_value, str) or not runtime_value:
                violations.append(f"{role} active runtime setting {name} is empty")
        if by_name.get("FYRALIS_RAW_KAFKA_SECURITY_PROTOCOL", {}).get("value") not in {
            "SSL",
            "SASL_SSL",
        }:
            violations.append(f"{role} Kafka transport is not encrypted")
        if by_name.get("FYRALIS_RAW_KAFKA_SECURITY_PROTOCOL", {}).get(
            "value"
        ) == "SASL_SSL" and not by_name.get("FYRALIS_RAW_KAFKA_SASL_USERNAME", {}).get("value"):
            violations.append(f"{role} SASL transport lacks a username")
        endpoint = by_name.get("FYRALIS_RAW_S3_ENDPOINT_URL", {}).get("value")
        if endpoint is not None and (
            not isinstance(endpoint, str) or not endpoint.startswith("https://")
        ):
            violations.append(f"{role} S3 endpoint is not HTTPS")
        encryption = by_name.get("FYRALIS_RAW_S3_SERVER_SIDE_ENCRYPTION", {}).get("value")
        key_id = by_name.get("FYRALIS_RAW_S3_KMS_KEY_ID", {}).get("value")
        if (encryption == "aws:kms") != (isinstance(key_id, str) and bool(key_id)):
            violations.append(f"{role} S3 KMS configuration is incoherent")
    expected_secret_names = (
        {
            name
            for name in _NOTION_SECRET_ENV
            if name != "FYRALIS_RAW_TRANSPORT_CREDENTIAL"
            or by_name.get("FYRALIS_RAW_KAFKA_SECURITY_PROTOCOL", {}).get("value") == "SASL_SSL"
        }
        if active
        else set()
    )
    actual_secret_names = {
        name for name in names if isinstance(name, str) and "valueFrom" in by_name.get(name, {})
    }
    if actual_secret_names != expected_secret_names:
        violations.append(f"{role} credential exposure does not match its workload policy")
    for name in expected_secret_names:
        item = by_name[name]
        reference = item.get("valueFrom", {}).get("secretKeyRef")
        suffix, key = _NOTION_SECRET_ENV[name]
        expected_secret = (
            None if release_name is None else _resource_name(release_name, f"{role}-{suffix}")
        )
        if (
            set(item) != {"name", "valueFrom"}
            or set(item.get("valueFrom", {})) != {"secretKeyRef"}
            or not isinstance(reference, dict)
            or set(reference) != {"name", "key"}
            or reference.get("name") != expected_secret
            or reference.get("key") != key
        ):
            violations.append(f"{role} credential {name} is not an exact workload-scoped ref")

    if container.get("securityContext") != {
        "allowPrivilegeEscalation": False,
        "readOnlyRootFilesystem": True,
        "capabilities": {"drop": ["ALL"]},
    }:
        violations.append(f"{role} container security context is not hardened")
    violations.extend(_validate_resources(container.get("resources"), role=role))
    for probe_name, kind in (
        ("startupProbe", "live"),
        ("livenessProbe", "live"),
        ("readinessProbe", "ready"),
    ):
        probe = container.get(probe_name)
        expected = ["fyralis", "role", "probe", "evidence-coordinator", kind]
        if (
            not isinstance(probe, dict)
            or set(probe)
            != {
                "exec",
                "initialDelaySeconds",
                "periodSeconds",
                "timeoutSeconds",
                "failureThreshold",
            }
            or probe.get("exec") != {"command": expected}
        ):
            violations.append(f"{role} {probe_name} is not the approved exec probe")
    if pod.get("securityContext") != {
        "runAsNonRoot": True,
        "runAsUser": 65532,
        "runAsGroup": 65532,
        "fsGroup": 65532,
        "seccompProfile": {"type": "RuntimeDefault"},
    }:
        violations.append(f"{role} Pod security context is not hardened")
    if pod.get("automountServiceAccountToken") is not False:
        violations.append(f"{role} mounts a Kubernetes service-account token")
    expected_account = None if release_name is None else _resource_name(release_name, role)
    if pod.get("serviceAccountName") != expected_account:
        violations.append(f"{role} does not use its workload ServiceAccount")
    if (
        service_account is None
        or service_account.get("automountServiceAccountToken") is not False
        or service_account.get("metadata", {}).get("name") != expected_account
        or set(service_account)
        != {
            "apiVersion",
            "kind",
            "metadata",
            "automountServiceAccountToken",
        }
        or set(service_account.get("metadata", {})) != {"name", "labels"}
    ):
        violations.append(f"{role} ServiceAccount is absent or contains unapproved authority")
    violations.extend(
        _validate_authority_profile_mounts(
            pod, container, role=role, active=active, state_required=False
        )
    )
    violations.extend(
        _validate_profile_network(
            network_policy, role=role, release_name=release_name, active=active, target_count=3
        )
    )
    return violations, valid_image


def _validate_authority_profile_mounts(
    pod: dict[str, Any],
    container: dict[str, Any],
    *,
    role: str,
    active: bool,
    state_required: bool,
) -> list[str]:
    if not active:
        return []
    expected_mounts = [
        {
            "name": "source-onboarding-configuration",
            "mountPath": "/etc/fyralis/source-onboarding",
            "readOnly": True,
        }
    ]
    if state_required:
        expected_mounts.append(
            {
                "name": "source-onboarding-state",
                "mountPath": "/var/lib/fyralis/source-onboarding",
                "readOnly": True,
            }
        )
    volumes = pod.get("volumes")
    if (
        container.get("volumeMounts") != expected_mounts
        or not isinstance(volumes, list)
        or len(volumes) != len(expected_mounts)
    ):
        return [
            f"{role} requires exact read-only onboarding configuration"
            + (" and state mounts" if state_required else " mount")
        ]
    by_name = {item.get("name"): item for item in volumes if isinstance(item, dict)}
    config = by_name.get("source-onboarding-configuration", {})
    if (
        set(config) != {"name", "configMap"}
        or set(config.get("configMap", {})) != {"name"}
        or not config["configMap"].get("name")
    ):
        return [f"{role} onboarding configuration ConfigMap reference is missing or invalid"]
    if state_required:
        state = by_name.get("source-onboarding-state", {})
        if (
            set(state) != {"name", "persistentVolumeClaim"}
            or set(state.get("persistentVolumeClaim", {})) != {"claimName"}
            or not state["persistentVolumeClaim"].get("claimName")
        ):
            return [f"{role} onboarding state PVC reference is missing or invalid"]
    env = {item.get("name"): item for item in container.get("env", [])}
    config_path = env.get("FYRALIS_SOURCE_ONBOARDING_CONFIG", {}).get("value", "")
    if (
        not isinstance(config_path, str)
        or re.fullmatch(r"/etc/fyralis/source-onboarding/[A-Za-z0-9._-]+", config_path) is None
    ):
        return [f"{role} onboarding configuration path is not its mounted ConfigMap key"]
    return []


def _validate_profile_network(
    policy: dict[str, Any] | None,
    *,
    role: str,
    release_name: str | None,
    active: bool,
    target_count: int,
) -> list[str]:
    spec = {} if policy is None else policy.get("spec", {})
    if (
        set(spec) != {"podSelector", "policyTypes", "ingress", "egress"}
        or spec.get("policyTypes") != ["Ingress", "Egress"]
        or spec.get("ingress") != []
        or spec.get("podSelector")
        != (None if release_name is None else {"matchLabels": _selector_labels(release_name, role)})
    ):
        return [f"{role} network policy identity or ingress is not exact"]
    egress = spec.get("egress")
    if not active:
        return [] if egress == [] else [f"{role} inactive workload must deny all egress"]
    dns = {
        "to": [
            {"namespaceSelector": {"matchLabels": {"kubernetes.io/metadata.name": "kube-system"}}}
        ],
        "ports": [{"protocol": "UDP", "port": 53}, {"protocol": "TCP", "port": 53}],
    }
    if not isinstance(egress, list) or len(egress) != target_count + 1 or egress[0] != dns:
        return [
            f"{role} network policy must allow DNS and exactly its declared dependency selectors"
        ]
    for target in egress[1:]:
        if (
            not isinstance(target, dict)
            or set(target) != {"to"}
            or not isinstance(target["to"], list)
            or len(target["to"]) != 1
        ):
            return [f"{role} network policy dependency is not an exact namespace/Pod selector"]
        peer = target["to"][0]
        if not isinstance(peer, dict) or set(peer) != {"namespaceSelector", "podSelector"}:
            return [f"{role} network policy dependency is not an exact namespace/Pod selector"]
        for selector, label in (
            ("namespaceSelector", "kubernetes.io/metadata.name"),
            ("podSelector", "app.kubernetes.io/name"),
        ):
            value = peer.get(selector)
            if (
                not isinstance(value, dict)
                or set(value) != {"matchLabels"}
                or set(value.get("matchLabels", {})) != {label}
                or not value["matchLabels"].get(label)
            ):
                return [f"{role} network policy dependency selector is empty or malformed"]
    return []


def _validate_document_projection_deployment(
    deployment: dict[str, Any],
    service_account: dict[str, Any] | None,
    network_policy: dict[str, Any] | None,
    *,
    release_name: str | None,
    routes_only: bool = False,
) -> tuple[list[str], str | None]:
    """Validate the credential-free canonical document projection workload."""

    role = _DOCUMENT_ROUTES_WORKLOAD if routes_only else _DOCUMENT_PROJECTION_WORKLOAD
    violations: list[str] = []
    labels = _labels(deployment)
    if labels.get("app.kubernetes.io/version") != __version__:
        violations.append(f"{role} does not bind the release version label")
    if labels.get("fyralis.io/think-bearing") != "false":
        violations.append(f"{role} has an incorrect Think-bearing label")
    specification = deployment.get("spec", {})
    replicas = specification.get("replicas") if isinstance(specification, dict) else None
    active = _bounded_integer(replicas, minimum=1, maximum=100)
    pod = _pod_spec(deployment)
    if pod is None:
        return [*violations, f"{role} has no valid PodSpec"], None
    expected_pod_fields = {
        "serviceAccountName",
        "automountServiceAccountToken",
        "terminationGracePeriodSeconds",
        "securityContext",
        "containers",
    }
    if active:
        expected_pod_fields.add("volumes")
    if set(pod) != expected_pod_fields:
        violations.append(f"{role} PodSpec contains an unapproved field")
    containers = pod.get("containers")
    if not isinstance(containers, list) or len(containers) != 1:
        return [*violations, f"{role} must have exactly one container"], None
    container = cast(dict[str, Any], containers[0])
    expected_container_fields = {
        "name",
        "image",
        "imagePullPolicy",
        "command",
        "env",
        "securityContext",
        "resources",
        "startupProbe",
        "livenessProbe",
        "readinessProbe",
    }
    if active:
        expected_container_fields.add("volumeMounts")
    if set(container) != expected_container_fields:
        violations.append(f"{role} container contains an unapproved field")
    if container.get("name") != role or container.get("command") != [
        "fyralis",
        "role",
        "run",
        "evidence-coordinator",
    ]:
        violations.append(f"{role} container identity or command is not exact")
    image = container.get("image")
    valid_image = image if isinstance(image, str) and _IMAGE.fullmatch(image) else None
    if valid_image is None:
        violations.append(f"{role} image is not the approved digest reference")
    environment = container.get("env")
    if not isinstance(environment, list) or any(not isinstance(item, dict) for item in environment):
        violations.append(f"{role} environment is not explicit")
        environment = []
    names = [item.get("name") for item in environment if isinstance(item, dict)]
    by_name = {item.get("name"): item for item in environment if isinstance(item, dict)}
    optional_names = set() if routes_only else {"FYRALIS_RAW_KAFKA_SASL_USERNAME"}
    if not active and not routes_only:
        optional_names.add("FYRALIS_KAFKA_CLUSTER_ID")
    runtime_names = (
        {
            "FYRALIS_EVIDENCE_COORDINATOR_WORKLOAD",
            "FYRALIS_SOURCE_ONBOARDING_CONFIG",
            "FYRALIS_DOCUMENT_ROUTES_OWNER_ID",
            "FYRALIS_DATABASE_CONNECT_TIMEOUT_SECONDS",
        }
        if routes_only
        else _DOCUMENT_PROJECTION_RUNTIME_ENV
    )
    secret_names = (
        {"FYRALIS_DATABASE_URL": ("database", "database-url")}
        if routes_only
        else _DOCUMENT_PROJECTION_SECRET_ENV
    )
    expected_names = _PLAIN_ENV | (runtime_names - optional_names)
    allowed_names = expected_names | optional_names
    if active:
        expected_names |= set(secret_names)
        allowed_names |= set(secret_names)
    if not expected_names <= set(names) <= allowed_names or len(names) != len(set(names)):
        violations.append(f"{role} environment does not match its exact workload policy")
    if (
        by_name.get("FYRALIS_ROLE", {}).get("value") != "evidence-coordinator"
        or by_name.get("FYRALIS_EVIDENCE_COORDINATOR_WORKLOAD", {}).get("value") != role
    ):
        violations.append(f"{role} workload selection is not exact")
    for name, (suffix, key) in secret_names.items():
        item = by_name.get(name)
        if not active:
            if item is not None:
                violations.append(f"{role} exposes {name} while inactive")
            continue
        reference = (
            {} if not isinstance(item, dict) else item.get("valueFrom", {}).get("secretKeyRef", {})
        )
        expected_secret = (
            None
            if release_name is None
            else _resource_name(
                release_name, f"{_DOCUMENT_PROJECTION_WORKLOAD if routes_only else role}-{suffix}"
            )
        )
        if reference != {"name": expected_secret, "key": key}:
            violations.append(f"{role} credential {name} is not an exact workload-scoped ref")
    violations.extend(
        _validate_authority_profile_mounts(
            pod, container, role=role, active=active, state_required=True
        )
    )
    if active and not routes_only:
        cluster = by_name.get("FYRALIS_KAFKA_CLUSTER_ID", {})
        value = cluster.get("value")
        if (
            set(cluster) != {"name", "value"}
            or not isinstance(value, str)
            or re.fullmatch(r"\S{1,192}", value) is None
        ):
            violations.append(f"{role} requires a trusted deployment Kafka cluster identity")
    if routes_only:
        if active and by_name.get("FYRALIS_DOCUMENT_ROUTES_OWNER_ID") != {
            "name": "FYRALIS_DOCUMENT_ROUTES_OWNER_ID",
            "valueFrom": {"fieldRef": {"fieldPath": "metadata.uid"}},
        }:
            violations.append(f"{role} owner identity must be the Pod UID")
        for name in (
            "FYRALIS_SOURCE_INTAKE_ENABLED",
            "FYRALIS_ROUTE_RELEASE_ENABLED",
            "FYRALIS_THINK_ENABLED",
        ):
            if by_name.get(name, {}).get("value") != "false":
                violations.append(f"{role} must keep {name} false")
        if by_name.get("FYRALIS_DATABASE_CONNECTIONS_PER_POD", {}).get("value") != "1":
            violations.append(f"{role} requires exactly one database connection")
        if container.get("securityContext") != {
            "allowPrivilegeEscalation": False,
            "readOnlyRootFilesystem": True,
            "capabilities": {"drop": ["ALL"]},
        }:
            violations.append(f"{role} container security context is not hardened")
        violations.extend(_validate_resources(container.get("resources"), role=role))
    expected_account = None if release_name is None else _resource_name(release_name, role)
    if (
        pod.get("automountServiceAccountToken") is not False
        or pod.get("serviceAccountName") != expected_account
        or service_account is None
        or service_account.get("automountServiceAccountToken") is not False
    ):
        violations.append(f"{role} ServiceAccount authority is not exact")
    violations.extend(
        _validate_profile_network(
            network_policy,
            role=role,
            release_name=release_name,
            active=active,
            target_count=1 if routes_only else 2,
        )
    )
    return violations, valid_image


def _cpu_millis(value: object) -> int | None:
    if not isinstance(value, str) or re.fullmatch(r"([1-9][0-9]*)(m)?", value) is None:
        return None
    return int(value.removesuffix("m")) if value.endswith("m") else int(value) * 1000


def _memory_mib(value: object) -> int | None:
    if not isinstance(value, str) or re.fullmatch(r"([1-9][0-9]*)(Mi|Gi)", value) is None:
        return None
    amount = int(value.removesuffix("Mi").removesuffix("Gi"))
    return amount * 1024 if value.endswith("Gi") else amount


def _bounded_integer(value: object, *, minimum: int, maximum: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and minimum <= value <= maximum


def _validate_resources(value: object, *, role: str) -> list[str]:
    if not isinstance(value, dict):
        return [f"{role} resources are not an object"]
    if set(value) != {"requests", "limits"}:
        return [f"{role} resources do not contain exact requests and limits"]
    requests = value.get("requests")
    limits = value.get("limits")
    if not isinstance(requests, dict) or not isinstance(limits, dict):
        return [f"{role} resources are incomplete"]
    if set(requests) != {"cpu", "memory"} or set(limits) != {"cpu", "memory"}:
        return [f"{role} resources are incomplete"]
    request_cpu = _cpu_millis(requests.get("cpu"))
    limit_cpu = _cpu_millis(limits.get("cpu"))
    request_memory = _memory_mib(requests.get("memory"))
    limit_memory = _memory_mib(limits.get("memory"))
    if None in {request_cpu, limit_cpu, request_memory, limit_memory}:
        return [f"{role} resources use an unsupported quantity"]
    if cast(int, request_cpu) > cast(int, limit_cpu) or cast(int, request_memory) > cast(
        int, limit_memory
    ):
        return [f"{role} resource requests exceed limits"]
    return []


def _source_secret_patch_rules_valid(rules: object) -> bool:
    if rules == []:
        return True
    if not isinstance(rules, list) or len(rules) != 1 or not isinstance(rules[0], dict):
        return False
    rule = rules[0]
    names = rule.get("resourceNames")
    return (
        set(rule) == {"apiGroups", "resources", "resourceNames", "verbs"}
        and rule.get("apiGroups") == [""]
        and rule.get("resources") == ["secrets"]
        and rule.get("verbs") == ["patch"]
        and isinstance(names, list)
        and bool(names)
        and all(
            isinstance(name, str)
            and len(name) <= 253
            and re.fullmatch(r"[a-z0-9]([-a-z0-9.]*[a-z0-9])?", name) is not None
            for name in names
        )
    )


def _validate_source_onboarding_workload(
    deployment: dict[str, Any],
    service_account: dict[str, Any] | None,
    network_policy: dict[str, Any] | None,
    service: dict[str, Any] | None,
    role: dict[str, Any] | None,
    role_binding: dict[str, Any] | None,
    *,
    release_name: str | None,
) -> tuple[list[str], str | None]:
    """Validate the isolated, exact-authority Sources control-plane workload."""

    violations: list[str] = []
    name = (
        None if release_name is None else _resource_name(release_name, _SOURCE_ONBOARDING_WORKLOAD)
    )
    selector = (
        None
        if release_name is None
        else _selector_labels(release_name, _SOURCE_ONBOARDING_WORKLOAD)
    )
    specification = deployment.get("spec", {})
    if set(specification) != {"replicas", "strategy", "selector", "template"}:
        violations.append("source-onboarding Deployment spec contains unapproved controls")
    if specification.get("replicas") != 1 or specification.get("strategy") != {"type": "Recreate"}:
        violations.append("source-onboarding must be one non-overlapping replica")
    if specification.get("selector") != {"matchLabels": selector}:
        violations.append("source-onboarding Deployment selector is not exact")
    template = specification.get("template", {})
    if set(template) != {"metadata", "spec"}:
        violations.append("source-onboarding Pod template contains unapproved fields")
    expected_pod_labels = (
        None if selector is None else {**selector, "app.kubernetes.io/version": __version__}
    )
    if template.get("metadata") != {"labels": expected_pod_labels}:
        violations.append("source-onboarding Pod labels are not exact")
    pod = template.get("spec", {})
    if set(pod) != {
        "serviceAccountName",
        "automountServiceAccountToken",
        "terminationGracePeriodSeconds",
        "securityContext",
        "containers",
        "volumes",
    }:
        violations.append("source-onboarding PodSpec contains an unapproved field")
    if (
        pod.get("serviceAccountName") != name
        or pod.get("automountServiceAccountToken") is not True
        or pod.get("terminationGracePeriodSeconds") != 30
    ):
        violations.append("source-onboarding Pod identity or token authority is invalid")
    if pod.get("securityContext") != {
        "runAsNonRoot": True,
        "runAsUser": 65532,
        "runAsGroup": 65532,
        "fsGroup": 65532,
        "seccompProfile": {"type": "RuntimeDefault"},
    }:
        violations.append("source-onboarding Pod security context is not hardened")
    containers = pod.get("containers")
    container = containers[0] if isinstance(containers, list) and len(containers) == 1 else {}
    if set(container) != {
        "name",
        "image",
        "imagePullPolicy",
        "command",
        "env",
        "ports",
        "securityContext",
        "resources",
        "startupProbe",
        "livenessProbe",
        "readinessProbe",
        "volumeMounts",
    }:
        violations.append("source-onboarding container contains an unapproved field")
    image = container.get("image")
    valid_image = image if isinstance(image, str) and _IMAGE.fullmatch(image) else None
    if valid_image is None:
        violations.append("source-onboarding image is not the approved digest reference")
    if (
        container.get("name") != _SOURCE_ONBOARDING_WORKLOAD
        or container.get("imagePullPolicy") != "IfNotPresent"
    ):
        violations.append("source-onboarding container identity is not exact")
    command = container.get("command")
    expected_command_tail = [
        "fyralis",
        "source-onboarding",
        "--config",
        None,
        "--host",
        "0.0.0.0",
        "--port",
        "8443",
        "--tls-certificate",
        "/var/run/secrets/fyralis/tls/tls.crt",
        "--tls-private-key",
        "/var/run/secrets/fyralis/tls/tls.key",
    ]
    if (
        not isinstance(command, list)
        or len(command) != len(expected_command_tail)
        or command[:3] != expected_command_tail[:3]
        or command[4:] != expected_command_tail[4:]
        or not isinstance(command[3], str)
        or not command[3].startswith("/etc/fyralis/source-onboarding/")
        or "/../" in command[3]
    ):
        violations.append("source-onboarding command is not the HTTPS-only entry point")
    environment = container.get("env")
    environment_by_name = (
        {
            item.get("name"): item
            for item in environment
            if isinstance(item, dict) and isinstance(item.get("name"), str)
        }
        if isinstance(environment, list)
        else {}
    )
    if (
        not isinstance(environment, list)
        or len(environment_by_name) != len(environment)
        or "FYRALIS_SOURCE_ONBOARDING_BOOTSTRAP_TOKEN" in environment_by_name
        or not {
            "FYRALIS_DATABASE_URL",
            "FYRALIS_SOURCE_ADMIN_PASSWORD_HASH",
            "FYRALIS_SIGNAL_STATE_DIRECTORY",
        }
        <= set(environment_by_name)
    ):
        violations.append("source-onboarding environment is not exact")
    elif environment_by_name["FYRALIS_SIGNAL_STATE_DIRECTORY"] != {
        "name": "FYRALIS_SIGNAL_STATE_DIRECTORY",
        "value": "/var/lib/fyralis/source-onboarding/signal",
    } or any(
        set(item) != {"name", "valueFrom"}
        or set(item.get("valueFrom", {})) != {"secretKeyRef"}
        or set(item.get("valueFrom", {}).get("secretKeyRef", {})) != {"name", "key"}
        for name, item in environment_by_name.items()
        if name != "FYRALIS_SIGNAL_STATE_DIRECTORY"
    ):
        violations.append("source-onboarding credential references are malformed")
    if container.get("securityContext") != {
        "allowPrivilegeEscalation": False,
        "readOnlyRootFilesystem": True,
        "capabilities": {"drop": ["ALL"]},
    }:
        violations.append("source-onboarding container security context is not hardened")
    violations.extend(
        _validate_resources(container.get("resources"), role=_SOURCE_ONBOARDING_WORKLOAD)
    )
    for probe_name in ("startupProbe", "livenessProbe", "readinessProbe"):
        probe = container.get(probe_name, {})
        if probe.get("httpGet") != {"path": "/healthz", "port": "https", "scheme": "HTTPS"}:
            violations.append(f"source-onboarding {probe_name} is not HTTPS")
    mounts = container.get("volumeMounts")
    volumes = pod.get("volumes")
    if not isinstance(mounts, list) or not isinstance(volumes, list):
        violations.append("source-onboarding volumes are incomplete")
    else:
        mount_names = {item.get("name") for item in mounts if isinstance(item, dict)}
        volume_names = {item.get("name") for item in volumes if isinstance(item, dict)}
        if mount_names != volume_names or not {"configuration", "tls", "state"} <= mount_names:
            violations.append("source-onboarding volume inventory is not exact")
        if any(
            item.get("readOnly") is not True
            for item in mounts
            if isinstance(item, dict) and item.get("name") != "state"
        ):
            violations.append("source-onboarding secret/config mounts are writable")
    if (
        service_account is None
        or service_account.get("automountServiceAccountToken") is not True
        or service_account.get("metadata", {}).get("name") != name
    ):
        violations.append("source-onboarding ServiceAccount authority is invalid")
    rules = None if role is None else role.get("rules")
    if not _source_secret_patch_rules_valid(rules):
        violations.append("source-onboarding Role must be empty or exact-name Secret PATCH only")
    if role_binding is None or role_binding.get("roleRef") != {
        "apiGroup": "rbac.authorization.k8s.io",
        "kind": "Role",
        "name": name,
    }:
        violations.append("source-onboarding RoleBinding is invalid")
    if service is None or service.get("spec", {}).get("type") != "ClusterIP":
        violations.append("source-onboarding Service is absent or externally exposed")
    elif service.get("spec", {}).get("ports") != [
        {"name": "https", "port": 443, "targetPort": "https", "protocol": "TCP"}
    ]:
        violations.append("source-onboarding Service is not HTTPS-only")
    policy_spec = {} if network_policy is None else network_policy.get("spec", {})
    if (
        network_policy is None
        or policy_spec.get("podSelector") != {"matchLabels": selector}
        or policy_spec.get("policyTypes") != ["Ingress", "Egress"]
        or not policy_spec.get("ingress")
        or not policy_spec.get("egress")
        or "ipBlock" in json.dumps(policy_spec)
    ):
        violations.append("source-onboarding NetworkPolicy is not exact-selector bounded")
    return violations, valid_image


def _notion_webhook_setup_bundle(
    documents: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[str]]:
    """Validate the closed optional extension, then validate its unchanged base profile.

    No generic authority exception: every removed field/resource is checked exactly
    here. Unconfigured renders take the original validation path unchanged.
    """
    present = any(
        _labels(d).get("fyralis.io/notion-webhook-setup") == "true"
        or (
            d.get("kind") in {"Role", "RoleBinding"}
            and _labels(d).get("fyralis.io/role") == "webhook-api"
        )
        or any(
            v.get("name") in {"notion-webhook-api-access", "notion-webhook-signing"}
            for v in (_pod_spec(d) or {}).get("volumes", [])
        )
        for d in documents
    )
    if not present:
        return documents, []
    documents = copy.deepcopy(documents)
    errors: list[str] = []

    def require(condition: bool, message: str) -> None:
        if not condition:
            errors.append("Notion webhook setup: " + message)

    def resource(kind: str, role: str) -> dict[str, Any]:
        found = [
            d
            for d in documents
            if d.get("kind") == kind and _labels(d).get("fyralis.io/role") == role
        ]
        require(len(found) == 1, f"requires one {role} {kind}")
        return found[0] if found else {}

    web = resource("Deployment", "webhook-api")
    ui = resource("Deployment", "source-onboarding")
    pod = _pod_spec(web) or {}
    ui_pod = _pod_spec(ui) or {}
    main: dict[str, Any] = next(iter(pod.get("containers", [])), {})
    ui_main: dict[str, Any] = next(iter(ui_pod.get("containers", [])), {})
    require(
        _labels(web).get("fyralis.io/notion-webhook-setup") == "true",
        "missing explicit optional profile marker",
    )
    require(
        _bounded_integer(web.get("spec", {}).get("replicas"), minimum=1, maximum=100)
        and ui.get("spec", {}).get("replicas") == 1,
        "requires active receiver and operator UI",
    )
    require(
        pod.get("automountServiceAccountToken") is False,
        "receiver automatic token mount must stay false",
    )
    env = {v.get("name"): v.get("value") for v in main.get("env", [])}
    require(
        env.get("FYRALIS_THINK_ENABLED") == env.get("FYRALIS_ROUTE_RELEASE_ENABLED") == "false",
        "Think and route release must remain false",
    )
    volumes = {v.get("name"): v for v in pod.get("volumes", [])}
    ui_volumes = {v.get("name"): v for v in ui_pod.get("volumes", [])}
    signing = volumes.get("notion-webhook-signing", {})
    secret = signing.get("secret", {})
    items = secret.get("items", [])
    key = items[0].get("key") if len(items) == 1 else None
    name = secret.get("secretName")
    require(
        isinstance(name, str)
        and len(name) <= 253
        and re.fullmatch(r"[a-z0-9]([-a-z0-9.]*[a-z0-9])?", name) is not None
        and isinstance(key, str)
        and re.fullmatch(r"[A-Za-z0-9._-]{1,253}", key) is not None,
        "requires dedicated signing Secret/key",
    )
    require(
        signing
        == {
            "name": "notion-webhook-signing",
            "secret": {
                "secretName": name,
                "defaultMode": 288,
                "items": [{"key": key, "path": key}],
            },
        },
        "signing volume is not exact",
    )
    require(
        ui_volumes.get("notion-webhook-signing") == signing,
        "UI and receiver must project the same signing Secret",
    )
    signing_mount = {
        "name": "notion-webhook-signing",
        "mountPath": "/var/run/secrets/fyralis/notion-webhook-signing",
        "readOnly": True,
    }
    state_mount = {
        "name": "source-onboarding-state",
        "mountPath": "/var/lib/fyralis/source-onboarding/notion-webhook-state",
        "subPath": "notion-webhook-state",
        "readOnly": False,
    }
    api_mount = {
        "name": "notion-webhook-api-access",
        "mountPath": "/var/run/secrets/kubernetes.io/serviceaccount",
        "readOnly": True,
    }
    for mount in (signing_mount, state_mount, api_mount):
        require(
            main.get("volumeMounts", []).count(mount) == 1,
            "receiver setup/signing/API mount is not exact",
        )
    require(
        ui_main.get("volumeMounts", []).count(signing_mount) == 1,
        "UI signing mount must be whole-directory read-only",
    )
    require(
        {
            "name": "source-onboarding-state",
            "mountPath": "/var/lib/fyralis/source-onboarding",
            "readOnly": True,
        }
        in main.get("volumeMounts", []),
        "whole source state must remain read-only",
    )
    require(
        all(m.get("readOnly") is True or m == state_mount for m in main.get("volumeMounts", [])),
        "only setup subdirectory may be writable",
    )
    require(
        volumes.get("source-onboarding-state", {}).get("persistentVolumeClaim")
        == ui_volumes.get("state", {}).get("persistentVolumeClaim"),
        "UI/receiver state claim differs",
    )
    require(
        volumes.get("source-onboarding-configuration", {}).get("configMap")
        == ui_volumes.get("configuration", {}).get("configMap"),
        "UI/receiver configuration differs",
    )
    projected = {
        "name": "notion-webhook-api-access",
        "projected": {
            "defaultMode": 288,
            "sources": [
                {"serviceAccountToken": {"path": "token", "expirationSeconds": 600}},
                {
                    "configMap": {
                        "name": "kube-root-ca.crt",
                        "items": [{"key": "ca.crt", "path": "ca.crt"}],
                    }
                },
            ],
        },
    }
    require(
        volumes.get("notion-webhook-api-access") == projected,
        "receiver projected API token/CA is not exact",
    )
    init = {
        "name": "notion-webhook-state",
        "image": main.get("image"),
        "imagePullPolicy": "IfNotPresent",
        "command": [
            "python",
            "-c",
            "from pathlib import Path; p=Path('/state/notion-webhook-state'); "
            "p.mkdir(mode=0o700, exist_ok=True); p.chmod(0o700)",
        ],
        "securityContext": {
            "allowPrivilegeEscalation": False,
            "readOnlyRootFilesystem": True,
            "capabilities": {"drop": ["ALL"]},
        },
        "resources": {
            "requests": {"cpu": "10m", "memory": "32Mi"},
            "limits": {"cpu": "100m", "memory": "64Mi"},
        },
        "volumeMounts": [{"name": "source-onboarding-state", "mountPath": "/state"}],
    }
    require(
        pod.get("initContainers") == [init],
        "initializer must be exact nonroot state mkdir without API/signing credentials",
    )
    web_role = resource("Role", "webhook-api")
    web_binding = resource("RoleBinding", "webhook-api")
    ui_role = resource("Role", "source-onboarding")
    ui_binding = resource("RoleBinding", "source-onboarding")
    expected_role_metadata = {
        "name": web.get("metadata", {}).get("name"),
        "labels": {**_labels(ui_role), "fyralis.io/role": "webhook-api"},
    }
    for document, fields in (
        (web_role, {"apiVersion", "kind", "metadata", "rules"}),
        (web_binding, {"apiVersion", "kind", "metadata", "subjects", "roleRef"}),
    ):
        require(
            set(document) == fields
            and document.get("apiVersion") == "rbac.authorization.k8s.io/v1"
            and document.get("metadata") == expected_role_metadata,
            "receiver Role/Binding metadata, API version or fields are not exact",
        )
    require(
        web_role.get("rules")
        == [
            {
                "apiGroups": [""],
                "resources": ["secrets"],
                "resourceNames": [name],
                "verbs": ["patch"],
            }
        ],
        "receiver authority must be one named signing Secret PATCH only",
    )
    subject: dict[str, Any] = next(iter(ui_binding.get("subjects", [])), {})
    subject_namespace = subject.get("namespace")
    web_name = web.get("metadata", {}).get("name")
    require(
        web_role.get("metadata", {}).get("name") == web_name
        and web_binding.get("metadata", {}).get("name") == web_name,
        "receiver Role/Binding identity differs",
    )
    require(
        web_binding.get("subjects")
        == [
            {
                "kind": "ServiceAccount",
                "name": pod.get("serviceAccountName"),
                "namespace": subject_namespace,
            }
        ]
        and web_binding.get("roleRef")
        == {"apiGroup": "rbac.authorization.k8s.io", "kind": "Role", "name": web_name},
        "receiver RoleBinding is not exact",
    )
    ui_rules = ui_role.get("rules", [])
    ui_names = ui_rules[0].get("resourceNames", []) if len(ui_rules) == 1 else []
    require(ui_names.count(name) == 1, "operator Role must include signing Secret exactly once")
    for d in documents:
        if d.get("kind") != "Deployment":
            continue
        for container in (_pod_spec(d) or {}).get("containers", []):
            require(
                all(
                    e.get("valueFrom", {}).get("secretKeyRef", {}).get("name") != name
                    for e in container.get("env", [])
                ),
                "signing Secret cannot alias environment/OAuth/database credentials",
            )
        for volume in (_pod_spec(d) or {}).get("volumes", []):
            if volume.get("secret", {}).get("secretName") == name:
                require(
                    d in (web, ui) and volume == signing,
                    "signing Secret must be dedicated and mounted only by UI/receiver",
                )
    api_rule = None
    for role in ("webhook-api", "source-onboarding"):
        policy = resource("NetworkPolicy", role)
        egress = policy.get("spec", {}).get("egress", [])
        ips = [rule for rule in egress if "ipBlock" in json.dumps(rule)]
        require(len(ips) == 1, "requires one bounded API egress rule per setup workload")
        if ips:
            rule = ips[0]
            try:
                cidr = rule["to"][0]["ipBlock"]["cidr"]
                network = ipaddress.ip_network(cidr, strict=True)
                valid = network.prefixlen == network.max_prefixlen
            except (KeyError, IndexError, TypeError, ValueError):
                cidr, valid = "", False
            require(
                valid
                and rule
                == {
                    "to": [{"ipBlock": {"cidr": cidr}}],
                    "ports": [{"protocol": "TCP", "port": 443}],
                },
                "API egress must be one host TCP443, without exceptions or extra targets",
            )
            require(api_rule is None or api_rule == rule, "UI/receiver API endpoint differs")
            api_rule = rule
            policy["spec"]["egress"] = [r for r in egress if r is not rule]
    # Remove only the exact extension after checking it. All original profile checks run below.
    web.get("metadata", {}).get("labels", {}).pop("fyralis.io/notion-webhook-setup", None)
    pod.pop("initContainers", None)
    pod["volumes"] = [
        v
        for v in pod.get("volumes", [])
        if v.get("name") not in {"notion-webhook-signing", "notion-webhook-api-access"}
    ]
    main["volumeMounts"] = [
        m for m in main.get("volumeMounts", []) if m not in (signing_mount, state_mount, api_mount)
    ]
    ui_pod["volumes"] = [
        v for v in ui_pod.get("volumes", []) if v.get("name") != "notion-webhook-signing"
    ]
    ui_main["volumeMounts"] = [m for m in ui_main.get("volumeMounts", []) if m != signing_mount]
    if len(ui_rules) == 1:
        remaining = [n for n in ui_names if n != name]
        if remaining:
            ui_rules[0]["resourceNames"] = remaining
        else:
            ui_role["rules"] = []
    return [d for d in documents if d is not web_role and d is not web_binding], errors


def _source_app_setup_bundle(
    documents: list[dict[str, Any]],
    *,
    source: str,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Validate either concrete app bundle, then apply unchanged base checks."""
    assert source in {"notion", "miro"}
    marker = f"fyralis.io/{source}-app-setup"
    app_volume = f"{source}-app"
    present = any(
        _labels(d).get(marker) == "true"
        or any(v.get("name") == app_volume for v in (_pod_spec(d) or {}).get("volumes", []))
        for d in documents
    )
    if not present:
        return documents, []
    documents = copy.deepcopy(documents)
    errors: list[str] = []

    def require(condition: bool, message: str) -> None:
        if not condition:
            errors.append(f"{source.title()} app setup: " + message)

    def resource(kind: str, role: str) -> dict[str, Any]:
        found = [
            d
            for d in documents
            if d.get("kind") == kind
            and _labels(d).get("fyralis.io/role") == role
            and (
                kind == "Deployment"
                or not any(
                    _labels(d).get(tag) == "true"
                    for tag in ("fyralis.io/notion-app-setup", "fyralis.io/miro-app-setup")
                )
            )
        ]
        require(len(found) == 1, f"requires one {role} {kind}")
        return found[0] if found else {}

    ui, poll = resource("Deployment", "source-onboarding"), resource("Deployment", "poll-backfill")
    require(_labels(ui).get(marker) == "true", "missing explicit UI profile marker")
    require(
        ui.get("spec", {}).get("replicas") == 1
        and _bounded_integer(poll.get("spec", {}).get("replicas"), minimum=1, maximum=100),
        "requires active UI and poll",
    )
    ui_pod, poll_pod = _pod_spec(ui) or {}, _pod_spec(poll) or {}
    ui_main: dict[str, Any] = next(iter(ui_pod.get("containers", [])), {})
    poll_main: dict[str, Any] = next(iter(poll_pod.get("containers", [])), {})
    env = {v.get("name"): v.get("value") for v in poll_main.get("env", [])}
    require(
        env.get("FYRALIS_THINK_ENABLED") == env.get("FYRALIS_ROUTE_RELEASE_ENABLED") == "false",
        "Think and route release must stay false",
    )
    volumes = {v.get("name"): v for v in ui_pod.get("volumes", [])}
    app = volumes.get(app_volume, {})
    secret = app.get("secret", {})
    name = secret.get("secretName")
    items = secret.get("items", [])
    key = items[0].get("key") if len(items) == 1 else None
    require(
        isinstance(name, str)
        and bool(name)
        and isinstance(key, str)
        and re.fullmatch(r"[A-Za-z0-9._-]{1,253}", key) is not None
        and app
        == {
            "name": app_volume,
            "secret": {
                "secretName": name,
                "optional": True,
                "defaultMode": 0o440,
                "items": [{"key": key, "path": key}],
            },
        },
        "app Secret must be one protected projected key",
    )
    mount = {
        "name": app_volume,
        "mountPath": f"/var/run/secrets/fyralis/{source}-app",
        "readOnly": True,
    }
    for pod, main in ((ui_pod, ui_main), (poll_pod, poll_main)):
        require(
            [v for v in pod.get("volumes", []) if v.get("name") == app_volume] == [app],
            "UI/poll app target differs or is duplicated",
        )
        require(
            [m for m in main.get("volumeMounts", []) if m.get("name") == app_volume] == [mount],
            "app mount must be read-only without subPath",
        )
    ui_state = volumes.get("state", {}).get("persistentVolumeClaim", {}).get("claimName")
    poll_volumes = {v.get("name"): v for v in poll_pod.get("volumes", [])}
    require(
        bool(ui_state)
        and poll_volumes.get("source-onboarding-state", {})
        .get("persistentVolumeClaim", {})
        .get("claimName")
        == ui_state,
        "receipt PVC must be shared exactly",
    )
    require(
        [m for m in poll_main.get("volumeMounts", []) if m.get("name") == "source-onboarding-state"]
        == [
            {
                "name": "source-onboarding-state",
                "mountPath": "/var/lib/fyralis/source-onboarding",
                "readOnly": True,
            }
        ],
        "poll receipt state must be read-only",
    )
    require(
        any(
            m.get("name") == "state" and m.get("readOnly", False) is False
            for m in ui_main.get("volumeMounts", [])
        ),
        "only onboarding writes app receipts",
    )
    ui_config = volumes.get("configuration", {}).get("configMap", {}).get("name")
    require(
        bool(ui_config)
        and poll_volumes.get("source-onboarding-configuration", {}).get("configMap", {}).get("name")
        == ui_config,
        "UI/poll configuration must match",
    )
    extensions = [
        d
        for d in documents
        if _labels(d).get(marker) == "true" and d.get("kind") in {"Role", "RoleBinding"}
    ]
    role = next((d for d in extensions if d.get("kind") == "Role"), {})
    binding = next((d for d in extensions if d.get("kind") == "RoleBinding"), {})
    require(
        len(extensions) == 2 and bool(role) and bool(binding),
        "requires exactly one app Role and RoleBinding",
    )
    release = _labels(ui).get("app.kubernetes.io/instance")
    role_name = _resource_name(release, f"{source}-app-setup") if isinstance(release, str) else None
    expected_labels = {
        key: value
        for key, value in _labels(ui).items()
        if key not in {"fyralis.io/notion-app-setup", "fyralis.io/miro-app-setup"} or key == marker
    }
    for document in (role, binding):
        require(
            document.get("metadata") == {"name": role_name, "labels": expected_labels},
            "app RBAC metadata is not exact",
        )
    require(
        set(role) == {"apiVersion", "kind", "metadata", "rules"}
        and role.get("apiVersion") == "rbac.authorization.k8s.io/v1"
        and role.get("rules")
        == [
            {
                "apiGroups": [""],
                "resources": ["secrets"],
                "resourceNames": [name],
                "verbs": ["patch"],
            }
        ],
        "app Role must PATCH one named Secret only",
    )
    subjects = binding.get("subjects", [])
    base_binding = resource("RoleBinding", "source-onboarding")
    require(
        subjects == base_binding.get("subjects"),
        "app binding namespace/account differs from onboarding",
    )
    require(
        len(subjects) == 1
        and subjects[0].get("kind") == "ServiceAccount"
        and subjects[0].get("name") == ui_pod.get("serviceAccountName")
        and set(subjects[0]) == {"kind", "name", "namespace"}
        and bool(subjects[0].get("namespace"))
        and binding.get("roleRef")
        == {"apiGroup": "rbac.authorization.k8s.io", "kind": "Role", "name": role_name}
        and set(binding) == {"apiVersion", "kind", "metadata", "subjects", "roleRef"}
        and binding.get("apiVersion") == "rbac.authorization.k8s.io/v1",
        "app RoleBinding must grant only onboarding",
    )
    require(
        ui_pod.get("serviceAccountName") != poll_pod.get("serviceAccountName")
        and poll_pod.get("automountServiceAccountToken") is True,
        "poll must preserve its existing OAuth-refresh identity without app patch authority",
    )
    for document in documents:
        if document.get("kind") in {"Role", "RoleBinding"} and document not in extensions:
            if document.get("kind") == "Role":
                for rule in document.get("rules", []):
                    if "secrets" in rule.get("resources", []):
                        require(
                            name not in rule.get("resourceNames", [])
                            and "*" not in rule.get("resourceNames", []),
                            "app target must not enter another role",
                        )
            elif document.get("roleRef", {}).get("name") == role_name:
                require(False, "app role cannot be bound to another workload")
        if document.get("kind") != "Deployment":
            continue
        for main in (_pod_spec(document) or {}).get("containers", []):
            require(
                all(
                    e.get("valueFrom", {}).get("secretKeyRef", {}).get("name") != name
                    for e in main.get("env", [])
                ),
                "app Secret cannot alias environment/database credentials",
            )
        for volume in (_pod_spec(document) or {}).get("volumes", []):
            if volume.get("secret", {}).get("secretName") == name:
                require(
                    document in (ui, poll) and volume == app,
                    "app Secret must be dedicated to UI/poll only",
                )
    policy = resource("NetworkPolicy", "source-onboarding")
    egress = policy.get("spec", {}).get("egress", [])
    ips = [r for r in egress if "ipBlock" in json.dumps(r)]
    require(len(ips) == 1, "requires one bounded onboarding API endpoint")
    if ips:
        rule = ips[0]
        try:
            cidr = rule["to"][0]["ipBlock"]["cidr"]
            network = ipaddress.ip_network(cidr, strict=True)
            valid = network.prefixlen == network.max_prefixlen
        except (KeyError, IndexError, TypeError, ValueError):
            cidr, valid = "", False
        require(
            valid
            and rule
            == {"to": [{"ipBlock": {"cidr": cidr}}], "ports": [{"protocol": "TCP", "port": 443}]},
            "API egress must be one host TCP443",
        )
        # The webhook extension validates this shared UI rule itself when also enabled.
        if not any(
            _labels(d).get("fyralis.io/notion-webhook-setup") == "true"
            or (source == "miro" and _labels(d).get("fyralis.io/notion-app-setup") == "true")
            for d in documents
        ):
            policy["spec"]["egress"] = [r for r in egress if r is not rule]
    ui.get("metadata", {}).get("labels", {}).pop(marker, None)
    for pod, main in ((ui_pod, ui_main), (poll_pod, poll_main)):
        pod["volumes"] = [v for v in pod.get("volumes", []) if v.get("name") != app_volume]
        main["volumeMounts"] = [
            m for m in main.get("volumeMounts", []) if m.get("name") != app_volume
        ]
    return [d for d in documents if d not in extensions], errors


def _miro_app_setup_bundle(
    documents: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[str]]:
    """Validate the second source's token directory and empty bootstrap targets too."""
    present = any(_labels(d).get("fyralis.io/miro-app-setup") == "true" for d in documents)
    if not present:
        return _source_app_setup_bundle(documents, source="miro")
    documents = copy.deepcopy(documents)
    errors: list[str] = []

    def require(condition: bool, message: str) -> None:
        if not condition:
            errors.append("Miro app setup: " + message)

    deployments = {
        _labels(d).get("fyralis.io/role"): d for d in documents if d.get("kind") == "Deployment"
    }
    token_name = None
    for role_name in ("source-onboarding", "poll-backfill"):
        pod = _pod_spec(deployments.get(role_name, {})) or {}
        main: dict[str, Any] = next(iter(pod.get("containers", [])), {})
        mounts = [
            m
            for m in main.get("volumeMounts", [])
            if m.get("mountPath") == "/var/run/secrets/fyralis/sources/miro"
        ]
        require(len(mounts) == 1, "requires exactly one OAuth token directory")
        mount = mounts[0] if mounts else {}
        require(
            set(mount) == {"name", "mountPath", "readOnly"} and mount.get("readOnly") is True,
            "token mount must be read-only without subPath",
        )
        volumes = [v for v in pod.get("volumes", []) if v.get("name") == mount.get("name")]
        volume = volumes[0] if len(volumes) == 1 else {}
        secret = volume.get("secret", {})
        items = secret.get("items", [])
        key = items[0].get("key") if len(items) == 1 else None
        name = secret.get("secretName")
        require(
            bool(name)
            and isinstance(key, str)
            and secret
            == {
                "secretName": name,
                "optional": True,
                "defaultMode": 0o440,
                "items": [{"key": key, "path": key}],
            },
            "token projection must be one protected optional key",
        )
        require(token_name is None or token_name == name, "UI/poll token targets differ")
        token_name = name
        roles = [
            d
            for d in documents
            if d.get("kind") == "Role"
            and _labels(d).get("fyralis.io/role") == role_name
            and _labels(d).get("fyralis.io/miro-app-setup") != "true"
            and _labels(d).get("fyralis.io/notion-app-setup") != "true"
        ]
        rules = roles[0].get("rules", []) if len(roles) == 1 else []
        require(
            len(rules) == 1
            and rules[0].get("verbs") == ["patch"]
            and rules[0].get("resourceNames", []).count(name) == 1,
            "existing OAuth role must retain exactly named token PATCH",
        )
    normalized, app_errors = _source_app_setup_bundle(documents, source="miro")
    for document in documents:
        if document.get("kind") != "Deployment":
            continue
        pod = _pod_spec(document) or {}
        for volume in pod.get("volumes", []):
            if volume.get("secret", {}).get("secretName") == token_name:
                require(
                    _labels(document).get("fyralis.io/role")
                    in {"source-onboarding", "poll-backfill"},
                    "OAuth token must not be projected into another workload",
                )
        for container in pod.get("containers", []):
            require(
                all(
                    env.get("valueFrom", {}).get("secretKeyRef", {}).get("name") != token_name
                    for env in container.get("env", [])
                ),
                "OAuth token must not alias environment/database credentials",
            )
    return normalized, errors + app_errors


def _evidence_approved_state_bundle(
    documents: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[str]]:
    """The active native artifact issuer and canonical reader share metadata, never tokens."""
    ui = next(
        (
            d
            for d in documents
            if d.get("kind") == "Deployment"
            and _labels(d).get("fyralis.io/role") == "source-onboarding"
        ),
        None,
    )
    evidence = next(
        (
            d
            for d in documents
            if d.get("kind") == "Deployment"
            and _labels(d).get("fyralis.io/role") == "evidence-coordinator"
        ),
        None,
    )
    if (
        ui is None
        or evidence is None
        or not _bounded_integer(evidence.get("spec", {}).get("replicas"), minimum=1, maximum=100)
    ):
        return documents, []
    documents = copy.deepcopy(documents)
    ui = next(
        d
        for d in documents
        if d.get("kind") == "Deployment"
        and _labels(d).get("fyralis.io/role") == "source-onboarding"
    )
    evidence = next(
        d
        for d in documents
        if d.get("kind") == "Deployment"
        and _labels(d).get("fyralis.io/role") == "evidence-coordinator"
    )
    ui_pod, pod = _pod_spec(ui) or {}, _pod_spec(evidence) or {}
    ui_main: dict[str, Any] = next(iter(ui_pod.get("containers", [])), {})
    main: dict[str, Any] = next(iter(pod.get("containers", [])), {})
    volumes = {v.get("name"): v for v in ui_pod.get("volumes", [])}
    config_name = volumes.get("configuration", {}).get("configMap", {}).get("name")
    claim = volumes.get("state", {}).get("persistentVolumeClaim", {}).get("claimName")
    command = ui_main.get("command", [])
    paths = [value for previous, value in pairwise(command) if previous == "--config"]
    expected_mounts = [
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
    expected_volumes = [
        {"name": "source-onboarding-configuration", "configMap": {"name": config_name}},
        {
            "name": "source-onboarding-state",
            "persistentVolumeClaim": {"claimName": claim, "readOnly": True},
        },
    ]
    selected = [
        v for v in main.get("env", []) if v.get("name") == "FYRALIS_SOURCE_ONBOARDING_CONFIG"
    ]
    errors = []
    if not (
        config_name
        and claim
        and len(paths) == 1
        and main.get("volumeMounts") == expected_mounts
        and pod.get("volumes") == expected_volumes
        and selected == [{"name": "FYRALIS_SOURCE_ONBOARDING_CONFIG", "value": paths[0]}]
    ):
        errors.append(
            "Evidence approved artifacts require exact issuer configuration/key "
            "and read-only state PVC; no credential mounts"
        )
    main.pop("volumeMounts", None)
    pod.pop("volumes", None)
    main["env"] = [
        v for v in main.get("env", []) if v.get("name") != "FYRALIS_SOURCE_ONBOARDING_CONFIG"
    ]
    return documents, errors


def _source_onboarding_api_network_bundle(
    documents: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[str]]:
    """Check the configured credential-custody host before base policy validation."""
    key = "fyralis.io/credential-api-server-cidr"
    if not any(key in d.get("metadata", {}).get("annotations", {}) for d in documents):
        return documents, []
    documents = copy.deepcopy(documents)
    errors: list[str] = []
    legacy_api_bundle = any(
        any(
            _labels(d).get(label) == "true"
            for label in (
                "fyralis.io/notion-webhook-setup",
                "fyralis.io/notion-app-setup",
                "fyralis.io/miro-app-setup",
            )
        )
        for d in documents
    )
    for document in documents:
        annotations = document.get("metadata", {}).get("annotations", {})
        if key not in annotations:
            continue
        cidr = annotations[key]
        try:
            network = ipaddress.ip_network(cidr, strict=True)
            valid_host = network.prefixlen == network.max_prefixlen
        except (TypeError, ValueError):
            valid_host = False
        expected = {
            "to": [{"ipBlock": {"cidr": cidr}}],
            "ports": [{"protocol": "TCP", "port": 443}],
        }
        egress = document.get("spec", {}).get("egress", [])
        ips = [rule for rule in egress if "ipBlock" in json.dumps(rule)]
        if not (
            document.get("kind") == "NetworkPolicy"
            and _labels(document).get("fyralis.io/role") == "source-onboarding"
            and valid_host
            and ips == [expected]
        ):
            errors.append(
                "Credential custody API egress must match its configured single host TCP443"
            )
            continue
        del annotations[key]
        if not annotations:
            document["metadata"].pop("annotations")
        # Existing app/webhook bundles still validate and remove their shared endpoint.
        if not legacy_api_bundle:
            egress.remove(expected)
    return documents, errors


def _github_code_bundle(
    documents: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[str]]:
    """Validate native code inputs before the common role isolation checks.

    Only the checked native extension is normalized to the generic role envelope;
    rendered workloads never contain the generic source/custody placeholders.
    """
    code = next(
        (
            d
            for d in documents
            if d.get("kind") == "Deployment" and _labels(d).get("fyralis.io/role") == "code-index"
        ),
        None,
    )
    if code is None or code.get("spec", {}).get("replicas", 0) == 0:
        return documents, []
    documents = copy.deepcopy(documents)
    code = next(
        d
        for d in documents
        if d.get("kind") == "Deployment" and _labels(d).get("fyralis.io/role") == "code-index"
    )
    pod = _pod_spec(code) or {}
    main: dict[str, Any] = next(iter(pod.get("containers", [])), {})
    entries = main.get("env", [])
    env = {e.get("name"): e for e in entries}
    plain = {
        "FYRALIS_SOURCE_ONBOARDING_CONFIG",
        "FYRALIS_DATABASE_TLS_ROOT_CERT",
        "FYRALIS_CODE_EMBEDDING_MODEL_ROOT",
        "FYRALIS_CODE_WORKSPACE",
        "FYRALIS_CODE_HEALTH_PORT",
        "FYRALIS_CODE_REQUESTS_PER_TICK",
        "FYRALIS_CODE_S3_BUCKET",
        "FYRALIS_RAW_S3_BUCKET",
        "FYRALIS_RAW_S3_REGION",
        "FYRALIS_RAW_S3_RETENTION_CLASS",
        "FYRALIS_RAW_S3_ADDRESSING_STYLE",
        "FYRALIS_RAW_S3_SERVER_SIDE_ENCRYPTION",
        "HTTPS_PROXY",
        "AWS_EC2_METADATA_DISABLED",
    }
    optional = {"FYRALIS_RAW_S3_KMS_KEY_ID", "FYRALIS_RAW_S3_ENDPOINT_URL"}
    secrets = {"AWS_ACCESS_KEY_ID": "access-key-id", "AWS_SECRET_ACCESS_KEY": "secret-access-key"}
    errors = []

    def require(ok: bool, message: str) -> None:
        if not ok:
            errors.append("code-index " + message)

    require(
        len(env) == len(entries)
        and set(env) <= _PLAIN_ENV | plain | optional | set(secrets) | {"FYRALIS_DATABASE_URL"},
        "has duplicate/unapproved environment",
    )
    require(plain <= set(env), "lacks native code runtime settings")
    for name in plain | (optional & set(env)):
        require(
            set(env.get(name, {})) == {"name", "value"}
            and isinstance(env.get(name, {}).get("value"), str),
            "has malformed plain settings",
        )

    def value(name: str) -> str:
        result = env.get(name, {}).get("value", "")
        return result if isinstance(result, str) else ""

    fixed = {
        "FYRALIS_CODE_EMBEDDING_MODEL_ROOT": "/opt/fyralis/models/jina-code",
        "FYRALIS_CODE_WORKSPACE": "/var/lib/fyralis/code",
        "FYRALIS_DATABASE_TLS_ROOT_CERT": "/var/run/fyralis/database-trust/ca.pem",
        "FYRALIS_CODE_HEALTH_PORT": "8799",
        "AWS_EC2_METADATA_DISABLED": "true",
        "FYRALIS_THINK_ENABLED": "false",
        "FYRALIS_ROUTE_RELEASE_ENABLED": "false",
        "FYRALIS_SOURCE_INTAKE_ENABLED": "true",
        "FYRALIS_RAW_S3_RETENTION_CLASS": "raw-30d",
        "FYRALIS_RAW_S3_ADDRESSING_STYLE": "auto",
    }
    require(
        all(value(k) == v for k, v in fixed.items()), "has unsafe model/workspace/gate settings"
    )
    require(
        bool(
            re.fullmatch(
                r"/etc/fyralis/source-onboarding/[A-Za-z0-9._-]+",
                value("FYRALIS_SOURCE_ONBOARDING_CONFIG"),
            )
        ),
        "has unsafe config path",
    )
    require(
        bool(re.fullmatch(r"http://[a-z0-9.-]+:[0-9]+", value("HTTPS_PROXY"))),
        "requires a credential-free private egress proxy",
    )
    try:
        require(
            1 <= int(value("FYRALIS_CODE_REQUESTS_PER_TICK")) <= 1000, "request budget is invalid"
        )
    except ValueError:
        require(False, "request budget is invalid")
    require(
        bool(value("FYRALIS_RAW_S3_REGION"))
        and all(
            re.fullmatch(r"[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]", value(k))
            for k in ["FYRALIS_RAW_S3_BUCKET", "FYRALIS_CODE_S3_BUCKET"]
        )
        and value("FYRALIS_RAW_S3_BUCKET") != value("FYRALIS_CODE_S3_BUCKET"),
        "requires distinct raw/code buckets and region",
    )
    require(
        value("FYRALIS_RAW_S3_SERVER_SIDE_ENCRYPTION") in {"AES256", "aws:kms"}
        and (value("FYRALIS_RAW_S3_SERVER_SIDE_ENCRYPTION") == "aws:kms")
        == bool(value("FYRALIS_RAW_S3_KMS_KEY_ID")),
        "has incoherent S3 encryption",
    )
    require(
        not value("FYRALIS_RAW_S3_ENDPOINT_URL")
        or bool(
            re.fullmatch(r"https://[^/@\s]+(?::[0-9]+)?/?", value("FYRALIS_RAW_S3_ENDPOINT_URL"))
        ),
        "S3 endpoint must use HTTPS without credentials",
    )
    release = _labels(code).get("app.kubernetes.io/instance", "")
    require(bool(release), "lacks its release identity")
    for name, key in secrets.items():
        require(
            env.get(name)
            == {
                "name": name,
                "valueFrom": {
                    "secretKeyRef": {
                        "name": _resource_name(release, "code-index-raw-custody"),
                        "key": key,
                    }
                },
            },
            "custody credentials must be exact role-scoped Secret refs",
        )
    volumes = pod.get("volumes", [])
    config: dict[str, Any] = next((v for v in volumes if v.get("name") == "github-code-config"), {})
    app: dict[str, Any] = next((v for v in volumes if v.get("name") == "github-code-app"), {})
    secret: dict[str, Any] = app.get("secret", {})
    items = secret.get("items", [])
    require(
        len(volumes) == 4
        and config
        == {
            "name": "github-code-config",
            "configMap": {"name": config.get("configMap", {}).get("name")},
        }
        and bool(config.get("configMap", {}).get("name")),
        "requires exact config projection",
    )
    require(
        set(app) == {"name", "secret"}
        and set(secret) == {"secretName", "defaultMode", "items"}
        and secret.get("defaultMode") == 0o440
        and len(items) == 1
        and set(items[0]) == {"key", "path"}
        and items[0]["key"] == items[0]["path"]
        and bool(re.fullmatch(r"[A-Za-z0-9._-]+", items[0]["key"]))
        and bool(secret.get("secretName"))
        and secret.get("secretName")
        not in {
            _resource_name(release, "code-index-database"),
            _resource_name(release, "code-index-raw-custody"),
        },
        "requires an isolated App key projection",
    )
    trust: dict[str, Any] = next(
        (v for v in volumes if v.get("name") == "github-code-database-trust"), {}
    )
    require(
        trust
        == {
            "name": "github-code-database-trust",
            "configMap": {"name": trust.get("configMap", {}).get("name")},
        }
        and bool(trust.get("configMap", {}).get("name")),
        "requires public database CA projection",
    )
    require(
        {"name": "github-code-workspace", "emptyDir": {"sizeLimit": "4Gi"}} in volumes,
        "requires a bounded disposable workspace",
    )
    require(
        main.get("volumeMounts")
        == [
            {
                "name": "github-code-config",
                "mountPath": "/etc/fyralis/source-onboarding",
                "readOnly": True,
            },
            {
                "name": "github-code-app",
                "mountPath": "/var/run/secrets/fyralis/sources/github",
                "readOnly": True,
            },
            {
                "name": "github-code-database-trust",
                "mountPath": "/var/run/fyralis/database-trust",
                "readOnly": True,
            },
            {"name": "github-code-workspace", "mountPath": "/var/lib/fyralis"},
        ],
        "requires read-only authority and only a writable workspace",
    )
    require(
        code["spec"].get("replicas") == 1
        and code["spec"].get("strategy") == {"type": "Recreate"}
        and pod.get("terminationGracePeriodSeconds") == 60,
        "requires one non-overlapping owner",
    )
    for name, path in [
        ("startupProbe", "/live"),
        ("livenessProbe", "/live"),
        ("readinessProbe", "/ready"),
    ]:
        probe = main.get(name, {})
        require(
            set(probe)
            == {
                "httpGet",
                "initialDelaySeconds",
                "periodSeconds",
                "timeoutSeconds",
                "failureThreshold",
            }
            and probe.get("httpGet") == {"path": path, "port": 8799},
            "probes must address the running code process",
        )
        if isinstance(probe, dict):
            probe.pop("httpGet", None)
            probe["exec"] = {
                "command": [
                    "fyralis",
                    "role",
                    "probe",
                    "code-index",
                    "ready" if name == "readinessProbe" else "live",
                ]
            }
    policy = next(
        (
            d
            for d in documents
            if d.get("kind") == "NetworkPolicy"
            and _labels(d).get("fyralis.io/role") == "code-index"
        ),
        {},
    )
    spec = policy.get("spec", {})
    egress = spec.get("egress", [])
    dns = {
        "to": [
            {"namespaceSelector": {"matchLabels": {"kubernetes.io/metadata.name": "kube-system"}}}
        ],
        "ports": [{"protocol": "UDP", "port": 53}, {"protocol": "TCP", "port": 53}],
    }
    require(
        spec.get("ingress") == [] and len(egress) == 4 and egress[0] == dns,
        "network must be private and selector bounded",
    )
    for rule in egress[1:]:
        target: dict[str, Any] = next(iter(rule.get("to", [])), {})
        require(
            set(rule) == {"to"}
            and len(rule.get("to", [])) == 1
            and set(target) == {"namespaceSelector", "podSelector"}
            and set(target["namespaceSelector"]) == {"matchLabels"}
            and set(target["podSelector"]) == {"matchLabels"}
            and set(target["namespaceSelector"]["matchLabels"]) == {"kubernetes.io/metadata.name"}
            and set(target["podSelector"]["matchLabels"]) == {"app.kubernetes.io/name"}
            and all(
                isinstance(v, str) and bool(v)
                for v in [
                    target["namespaceSelector"]["matchLabels"]["kubernetes.io/metadata.name"],
                    target["podSelector"]["matchLabels"]["app.kubernetes.io/name"],
                ]
            ),
            "egress cannot grant unbounded network access",
        )
    # Normalize checked fields; keep the common security/DB/identity/image checks.
    code["spec"].pop("strategy", None)
    pod["terminationGracePeriodSeconds"] = 30
    pod.pop("volumes", None)
    main.pop("volumeMounts", None)
    main["env"] = [e for e in entries if e.get("name") in _PLAIN_ENV | {"FYRALIS_DATABASE_URL"}]
    for name, suffix in [
        ("FYRALIS_SOURCE_CREDENTIAL", "source"),
        ("FYRALIS_RAW_CUSTODY_CREDENTIAL", "raw-custody"),
    ]:
        main["env"].append(
            {
                "name": name,
                "valueFrom": {
                    "secretKeyRef": {
                        "name": _resource_name(release, "code-index-" + suffix),
                        "key": "credential",
                    }
                },
            }
        )
    other = next(
        (
            d
            for d in documents
            if d.get("kind") == "Deployment" and _labels(d).get("fyralis.io/role") == "webhook-api"
        ),
        {},
    )
    other_main: dict[str, Any] = next(iter((_pod_spec(other) or {}).get("containers", [])), {})
    gates = {e.get("name"): e.get("value") for e in other_main.get("env", [])}
    for e in main["env"]:
        if e.get("name") in {"FYRALIS_ROUTE_RELEASE_ENABLED", "FYRALIS_THINK_ENABLED"}:
            e["value"] = gates.get(e["name"], e.get("value"))
    spec["egress"] = []
    return documents, errors


def _environment_shape_violations(documents: list[dict[str, Any]]) -> list[str]:
    violations = []
    for document_index, document in enumerate(documents):
        pod = _pod_spec(document)
        if not isinstance(pod, dict) or not isinstance(pod.get("containers"), list):
            continue  # Other structural checks retain ownership of the Pod envelope.
        for container_index, container in enumerate(pod["containers"]):
            if not isinstance(container, dict):
                continue
            location = f"environment at document {document_index}, container {container_index}"
            environment = container.get("env")
            if not isinstance(environment, list):
                violations.append(
                    f"{location} must be an explicit list; correct it and rerun validation"
                )
                continue
            for index, item in enumerate(environment):
                problem = None
                if (
                    not isinstance(item, dict)
                    or not isinstance(item.get("name"), str)
                    or not item["name"]
                ):
                    problem = "must be an object with a nonempty string name"
                elif "value" in item and not isinstance(item["value"], str):
                    problem = "value must be a string"
                elif "valueFrom" in item:
                    references = item["valueFrom"]
                    if not isinstance(references, dict) or any(
                        not isinstance(reference, dict)
                        or any(not isinstance(value, (str, bool)) for value in reference.values())
                        for reference in references.values()
                    ):
                        problem = (
                            "valueFrom must contain reference objects with string or boolean fields"
                        )
                if problem is not None:
                    violations.append(
                        f"{location}, entry {index} {problem}; correct it and rerun validation"
                    )
    return violations


def validate_rendered_documents(
    documents: list[dict[str, Any]],
    *,
    expected_image: str | None = None,
) -> list[str]:
    # Bundle normalizers read cross-workload env before the common role checks.
    # Reject malformed structures first; never discard or repair caller entries.
    environment_violations = _environment_shape_violations(documents)
    if environment_violations:
        return environment_violations
    documents, code_violations = _github_code_bundle(documents)
    documents, api_network_violations = _source_onboarding_api_network_bundle(documents)
    documents, evidence_state_violations = _evidence_approved_state_bundle(documents)
    documents, miro_violations = _miro_app_setup_bundle(documents)
    documents, app_violations = _source_app_setup_bundle(documents, source="notion")
    documents, setup_violations = _notion_webhook_setup_bundle(documents)
    violations: list[str] = [
        *code_violations,
        *api_network_violations,
        *evidence_state_violations,
        *miro_violations,
        *app_violations,
        *setup_violations,
    ]
    allowed_kinds = {
        "Deployment",
        "HorizontalPodAutoscaler",
        "Job",
        "NetworkPolicy",
        "PodDisruptionBudget",
        "ServiceAccount",
        "Service",
        "Role",
        "RoleBinding",
    }
    unexpected = sorted(
        str(document.get("kind"))
        for document in documents
        if document.get("kind") not in allowed_kinds
    )
    if unexpected:
        violations.append(f"render contains unapproved Kubernetes kinds: {unexpected}")

    identities: list[tuple[object, object, object]] = []
    release_instances = {
        _labels(document).get("app.kubernetes.io/instance") for document in documents
    }
    release_name: str | None = None
    if len(release_instances) != 1 or not isinstance(next(iter(release_instances), None), str):
        violations.append("rendered resources do not share one release identity")
    else:
        release_name = cast(str, next(iter(release_instances)))

    for document in documents:
        kind = document.get("kind")
        if kind == "ServiceAccount":
            expected_document_keys = {
                "apiVersion",
                "kind",
                "metadata",
                "automountServiceAccountToken",
            }
        elif kind == "Role":
            expected_document_keys = {"apiVersion", "kind", "metadata", "rules"}
        elif kind == "RoleBinding":
            expected_document_keys = {"apiVersion", "kind", "metadata", "subjects", "roleRef"}
        else:
            expected_document_keys = {"apiVersion", "kind", "metadata", "spec"}
        if set(document) != expected_document_keys:
            violations.append(f"{kind} contains unapproved top-level fields")
        if kind in _API_VERSIONS and document.get("apiVersion") != _API_VERSIONS[kind]:
            violations.append(f"{kind} uses an unapproved apiVersion")
        metadata = document.get("metadata", {})
        name = metadata.get("name") if isinstance(metadata, dict) else None
        identities.append((document.get("apiVersion"), kind, name))
        if (
            not isinstance(name, str)
            or len(name) > 63
            or re.fullmatch(r"[a-z0-9]([-a-z0-9]*[a-z0-9])?", name) is None
        ):
            violations.append(f"render contains an invalid Kubernetes resource name: {name!r}")
        labels = _labels(document)
        expected_metadata_keys = (
            {"name", "labels", "annotations"} if kind == "Job" else {"name", "labels"}
        )
        if not isinstance(metadata, dict) or set(metadata) != expected_metadata_keys:
            violations.append(f"{kind} {name} metadata contains unapproved fields")
        role = labels.get("fyralis.io/role")
        if release_name is not None and isinstance(role, str):
            expected_labels = _base_labels(release_name, role)
            if kind == "Deployment" and "fyralis.io/think-bearing" in labels:
                expected_labels["fyralis.io/think-bearing"] = labels.get(
                    "fyralis.io/think-bearing", ""
                )
            if labels != expected_labels:
                violations.append(f"{kind} {name} does not use the exact release labels")
            if kind == "NetworkPolicy" and role == "migration":
                selector = document.get("spec", {}).get("podSelector", {}).get("matchLabels", {})
                attempt = (
                    selector.get("fyralis.io/migration-attempt")
                    if isinstance(selector, dict)
                    else None
                )
                suffix = f"migration-{attempt}"
            elif kind == "NetworkPolicy" and role != _SOURCE_ONBOARDING_WORKLOAD:
                suffix = f"{role}-deny-all"
            elif kind == "Job" and role == "migration":
                annotations = metadata.get("annotations", {})
                attempt = (
                    annotations.get("fyralis.io/migration-attempt")
                    if isinstance(annotations, dict)
                    else None
                )
                suffix = f"migration-{attempt}"
            else:
                suffix = role
            if kind in _API_VERSIONS and name != _resource_name(release_name, suffix):
                violations.append(f"{kind} {name} is not bound to the release identity")

    if len(identities) != len(set(identities)):
        violations.append("render contains duplicate Kubernetes resource identities")

    serialized = json.dumps(documents, sort_keys=True).casefold()
    for forbidden in _FORBIDDEN:
        if forbidden in serialized:
            violations.append(f"render contains forbidden donor reference: {forbidden}")
    if "0.0.0.0/0" in serialized or "::/0" in serialized:
        violations.append("render contains an unrestricted network range")

    deployment_documents = [
        document for document in documents if document.get("kind") == "Deployment"
    ]
    deployments = {
        _labels(document).get("fyralis.io/role"): document for document in deployment_documents
    }
    source_onboarding_enabled = _SOURCE_ONBOARDING_WORKLOAD in deployments
    expected_roles = _DEPLOYMENT_NAMES | (
        {_SOURCE_ONBOARDING_WORKLOAD} if source_onboarding_enabled else set()
    )
    if len(deployment_documents) != len(expected_roles) or set(deployments) != expected_roles:
        violations.append("rendered Deployment role inventory does not match the role catalog")
    if "think" in deployments:
        violations.append("render contains a forbidden standalone Think Deployment")

    service_account_documents = [
        document for document in documents if document.get("kind") == "ServiceAccount"
    ]
    service_accounts = {
        _labels(document).get("fyralis.io/role"): document for document in service_account_documents
    }
    network_policy_documents = [
        document for document in documents if document.get("kind") == "NetworkPolicy"
    ]
    network_policies = {
        _labels(document).get("fyralis.io/role"): document for document in network_policy_documents
    }
    services = {
        _labels(document).get("fyralis.io/role"): document
        for document in documents
        if document.get("kind") == "Service"
    }
    roles = {
        _labels(document).get("fyralis.io/role"): document
        for document in documents
        if document.get("kind") == "Role"
    }
    role_bindings = {
        _labels(document).get("fyralis.io/role"): document
        for document in documents
        if document.get("kind") == "RoleBinding"
    }
    poll_role = roles.get(RuntimeRole.POLL_BACKFILL.value)
    if poll_role is not None and not _source_secret_patch_rules_valid(poll_role.get("rules")):
        violations.append("poll-backfill Role must be empty or exact-name Secret PATCH only")
    images: set[str] = set()
    account_names: set[str] = set()
    gate_values: set[tuple[object, object, object]] = set()
    webhook_document = deployments.get(RuntimeRole.WEBHOOK_API.value)
    webhook_replicas = (
        None if webhook_document is None else webhook_document.get("spec", {}).get("replicas")
    )
    webhook_active = _bounded_integer(webhook_replicas, minimum=1, maximum=100)

    for role in RuntimeRole:
        role_document = deployments.get(role.value)
        if role_document is None:
            continue
        labels = _labels(role_document)
        if labels.get("app.kubernetes.io/version") != __version__:
            violations.append(f"{role.value} does not bind the release version label")
        expected_think = "true" if ROLE_SPECS[role].think_bearing else "false"
        if labels.get("fyralis.io/think-bearing") != expected_think:
            violations.append(f"{role.value} has an incorrect Think-bearing label")
        role_specification = role_document.get("spec", {})
        if not isinstance(role_specification, dict) or set(role_specification) != {
            "replicas",
            "selector",
            "template",
        }:
            violations.append(f"{role.value} Deployment spec contains unapproved controls")
        replicas = role_specification.get("replicas")
        if not _bounded_integer(replicas, minimum=0, maximum=100):
            violations.append(f"{role.value} has an invalid replica count")
        template = role_specification.get("template")
        if not isinstance(template, dict) or set(template) != {"metadata", "spec"}:
            violations.append(f"{role.value} Pod template contains unapproved fields")
        pod = _pod_spec(role_document)
        if pod is None:
            violations.append(f"{role.value} has no valid PodSpec")
            continue
        active = _bounded_integer(replicas, minimum=1, maximum=100)
        expected_pod_fields = {
            "serviceAccountName",
            "automountServiceAccountToken",
            "terminationGracePeriodSeconds",
            "securityContext",
            "containers",
        }
        if (
            role
            in {
                RuntimeRole.WEBHOOK_API,
                RuntimeRole.POLL_BACKFILL,
                RuntimeRole.RAW_NORMALIZER,
            }
            and active
        ):
            expected_pod_fields.add("volumes")
        if set(pod) != expected_pod_fields:
            violations.append(f"{role.value} PodSpec contains an unapproved field")
        if pod.get("terminationGracePeriodSeconds") != 30:
            violations.append(f"{role.value} termination grace period is not exact")
        template_metadata = role_document.get("spec", {}).get("template", {}).get("metadata")
        if not isinstance(template_metadata, dict) or set(template_metadata) != {"labels"}:
            violations.append(f"{role.value} Pod template metadata is not exact")
            pod_labels: object = None
        else:
            pod_labels = template_metadata.get("labels")
        if release_name is not None:
            expected_pod_labels = {
                **_selector_labels(release_name, role.value),
                "app.kubernetes.io/version": __version__,
                "fyralis.io/think-bearing": expected_think,
            }
            if pod_labels != expected_pod_labels:
                violations.append(f"{role.value} Pod labels do not match its release identity")
        containers = pod.get("containers")
        if not isinstance(containers, list) or len(containers) != 1:
            violations.append(f"{role.value} must have exactly one container")
            continue
        container = cast(dict[str, Any], containers[0])
        expected_container_fields = {
            "name",
            "image",
            "imagePullPolicy",
            "command",
            "env",
            "securityContext",
            "resources",
            "startupProbe",
            "livenessProbe",
            "readinessProbe",
        }
        if (
            role
            in {
                RuntimeRole.WEBHOOK_API,
                RuntimeRole.POLL_BACKFILL,
                RuntimeRole.RAW_NORMALIZER,
            }
            and active
        ):
            expected_container_fields.add("volumeMounts")
        if set(container) != expected_container_fields:
            violations.append(f"{role.value} container contains an unapproved field")
        selector_block = role_document.get("spec", {}).get("selector")
        selector = selector_block.get("matchLabels") if isinstance(selector_block, dict) else None
        expected_selector = (
            None
            if release_name is None
            else {"matchLabels": _selector_labels(release_name, role.value)}
        )
        if not isinstance(selector, dict) or not isinstance(pod_labels, dict):
            violations.append(f"{role.value} is missing its Deployment selectors")
        elif selector_block != expected_selector:
            violations.append(f"{role.value} Deployment selector is not bound to its role")
        elif any(pod_labels.get(key) != value for key, value in selector.items()):
            violations.append(f"{role.value} Deployment selector does not match its Pod labels")
        image = container.get("image")
        if not isinstance(image, str) or _IMAGE.fullmatch(image) is None:
            violations.append(f"{role.value} image is not the approved digest reference")
        else:
            images.add(image)
        if container.get("command") != ["fyralis", "role", "run", role.value]:
            violations.append(f"{role.value} command does not match the role catalog")
        if (
            container.get("name") != role.value
            or container.get("imagePullPolicy") != "IfNotPresent"
        ):
            violations.append(f"{role.value} container identity is not exact")

        environment = container.get("env")
        if not isinstance(environment, list):
            violations.append(f"{role.value} environment is not explicit")
            environment = []
        if any(not isinstance(item, dict) for item in environment):
            violations.append(f"{role.value} environment contains a non-object entry")
        if "envFrom" in container:
            violations.append(f"{role.value} uses forbidden envFrom")
        names = [item.get("name") for item in environment if isinstance(item, dict)]
        environment_names = {name for name in names if isinstance(name, str)}
        if len(names) != len(set(names)):
            violations.append(f"{role.value} repeats an environment variable")
        by_name = {item.get("name"): item for item in environment if isinstance(item, dict)}
        if role is RuntimeRole.WEBHOOK_API:
            runtime_environment = (
                _SOURCE_WEBHOOK_REQUIRED_RUNTIME_ENV | _SOURCE_WEBHOOK_OPTIONAL_RUNTIME_ENV
            )
        elif role is RuntimeRole.POLL_BACKFILL:
            runtime_environment = (
                _SOURCE_POLL_REQUIRED_RUNTIME_ENV | _SOURCE_POLL_OPTIONAL_RUNTIME_ENV
            )
        elif role is RuntimeRole.RAW_NORMALIZER:
            runtime_environment = (
                _SOURCE_NORMALIZER_REQUIRED_RUNTIME_ENV | _SOURCE_NORMALIZER_OPTIONAL_RUNTIME_ENV
            )
        else:
            runtime_environment = set()
        unknown_names = (
            set(names)
            - _PLAIN_ENV
            - set(_SECRET_ENV.values())
            - runtime_environment
            - (_SOURCE_POLL_SECRET_ENV if role is RuntimeRole.POLL_BACKFILL else set())
        )
        if unknown_names:
            violations.append(f"{role.value} has unapproved environment variables: {unknown_names}")
        required_plain = {
            "FYRALIS_ROLE": role.value,
            "FYRALIS_RELEASE_VERSION": __version__,
            "FYRALIS_DATABASE_CONNECTIONS_PER_POD": str(
                ROLE_SPECS[role].database_connections_per_pod
            ),
        }
        for name, expected_value in required_plain.items():
            if by_name.get(name, {}).get("value") != expected_value:
                violations.append(f"{role.value} has an invalid {name} value")
        for name in (
            "FYRALIS_ROLE_ENABLED",
            "FYRALIS_SOURCE_INTAKE_ENABLED",
            "FYRALIS_ROUTE_RELEASE_ENABLED",
            "FYRALIS_THINK_ENABLED",
        ):
            if by_name.get(name, {}).get("value") not in {"true", "false"}:
                violations.append(f"{role.value} has a noncanonical {name} value")
        for name in _PLAIN_ENV:
            if "valueFrom" in by_name.get(name, {}):
                violations.append(f"{role.value} loads non-secret setting {name} from a secret")
            if set(by_name.get(name, {})) != {"name", "value"}:
                violations.append(f"{role.value} has a malformed plain setting {name}")

        credentials = _credential_classes(cast(list[dict[str, Any]], environment))
        expected_credentials = ROLE_SPECS[role].credentials if active else frozenset()
        expected_environment = _PLAIN_ENV | {
            _SECRET_ENV[credential] for credential in expected_credentials
        }
        if role is RuntimeRole.WEBHOOK_API:
            expected_environment |= _SOURCE_WEBHOOK_REQUIRED_RUNTIME_ENV
            expected_environment |= environment_names & _SOURCE_WEBHOOK_OPTIONAL_RUNTIME_ENV
        elif role is RuntimeRole.POLL_BACKFILL:
            expected_environment |= _SOURCE_POLL_REQUIRED_RUNTIME_ENV
            expected_environment |= environment_names & _SOURCE_POLL_OPTIONAL_RUNTIME_ENV
            if active:
                expected_environment |= environment_names & _SOURCE_POLL_SECRET_ENV
        elif role is RuntimeRole.RAW_NORMALIZER:
            expected_environment |= _SOURCE_NORMALIZER_REQUIRED_RUNTIME_ENV
            expected_environment |= environment_names & _SOURCE_NORMALIZER_OPTIONAL_RUNTIME_ENV
        if set(names) != expected_environment:
            violations.append(f"{role.value} environment does not match its exact role policy")
        if credentials != expected_credentials:
            violations.append(f"{role.value} credential exposure does not match its role policy")
        for credential in credentials:
            item = by_name[_SECRET_ENV[credential]]
            reference = item.get("valueFrom", {}).get("secretKeyRef")
            if (
                set(item) != {"name", "valueFrom"}
                or set(item.get("valueFrom", {})) != {"secretKeyRef"}
                or not isinstance(reference, dict)
                or set(reference) != {"name", "key"}
            ):
                violations.append(f"{role.value} {credential.value} credential is not an exact ref")
                continue
            suffix, key = _SECRET_SUFFIX_KEY[credential]
            expected_secret = (
                None
                if release_name is None
                else _resource_name(release_name, f"{role.value}-{suffix}")
            )
            if reference.get("name") != expected_secret:
                violations.append(
                    f"{role.value} {credential.value} credential crosses role identity"
                )
            if reference.get("key") != key:
                violations.append(f"{role.value} {credential.value} credential uses an invalid key")
        for item in environment:
            if not isinstance(item, dict) or "valueFrom" not in item:
                continue
            if item.get("name") in _SOURCE_POLL_SECRET_ENV:
                reference = item.get("valueFrom", {}).get("secretKeyRef")
                if (
                    not isinstance(reference, dict)
                    or set(reference) != {"name", "key"}
                    or not all(
                        isinstance(reference.get(field), str) and reference.get(field)
                        for field in ("name", "key")
                    )
                ):
                    violations.append(
                        f"{role.value} OAuth client credential is not an exact Secret ref"
                    )
                continue
            if item.get("name") not in {_SECRET_ENV[item] for item in expected_credentials}:
                violations.append(f"{role.value} has an unapproved credential reference")

        enabled_value = by_name.get("FYRALIS_ROLE_ENABLED", {}).get("value")
        source_value = by_name.get("FYRALIS_SOURCE_INTAKE_ENABLED", {}).get("value")
        think_value = by_name.get("FYRALIS_THINK_ENABLED", {}).get("value")
        gate_values.add(
            (
                source_value,
                by_name.get("FYRALIS_ROUTE_RELEASE_ENABLED", {}).get("value"),
                think_value,
            )
        )
        if active and enabled_value != "true":
            violations.append(f"{role.value} is active while its role switch is off")
        if (
            active
            and role in {RuntimeRole.WEBHOOK_API, RuntimeRole.POLL_BACKFILL}
            and source_value != "true"
        ):
            violations.append(f"{role.value} is active while source intake is off")
        if active and ROLE_SPECS[role].think_bearing and think_value != "true":
            violations.append(f"{role.value} is active while Think is off")

        security = container.get("securityContext", {})
        if security != {
            "allowPrivilegeEscalation": False,
            "readOnlyRootFilesystem": True,
            "capabilities": {"drop": ["ALL"]},
        }:
            violations.append(f"{role.value} container security context is not hardened")
        violations.extend(_validate_resources(container.get("resources"), role=role.value))
        for probe_name, kind in (
            ("startupProbe", "live"),
            ("livenessProbe", "live"),
            ("readinessProbe", "ready"),
        ):
            expected_command = ["fyralis", "role", "probe", role.value, kind]
            probe = container.get(probe_name)
            expected_probe_keys = {
                "exec",
                "initialDelaySeconds",
                "periodSeconds",
                "timeoutSeconds",
                "failureThreshold",
            }
            if (
                not isinstance(probe, dict)
                or set(probe) != expected_probe_keys
                or set(probe.get("exec", {})) != {"command"}
                or probe.get("exec", {}).get("command") != expected_command
            ):
                violations.append(f"{role.value} {probe_name} is not the approved exec probe")
            elif any(
                not _bounded_integer(probe.get(name), minimum=minimum, maximum=maximum)
                for name, minimum, maximum in (
                    ("initialDelaySeconds", 0, 300),
                    ("periodSeconds", 1, 300),
                    ("timeoutSeconds", 1, 60),
                    ("failureThreshold", 1, 30),
                )
            ):
                violations.append(f"{role.value} {probe_name} has invalid timing")

        pod_security = pod.get("securityContext", {})
        expected_pod_security = {
            "runAsNonRoot": True,
            "runAsUser": 65532,
            "runAsGroup": 65532,
            "fsGroup": 65532,
            "seccompProfile": {"type": "RuntimeDefault"},
        }
        if pod_security != expected_pod_security:
            violations.append(f"{role.value} Pod security context is not hardened")
        expected_token_mount = role is RuntimeRole.POLL_BACKFILL and bool(active)
        if pod.get("automountServiceAccountToken") is not expected_token_mount:
            violations.append(f"{role.value} mounts a Kubernetes service-account token")
        account = pod.get("serviceAccountName")
        expected_account = (
            None if release_name is None else _resource_name(release_name, role.value)
        )
        if (
            not isinstance(account, str)
            or account != expected_account
            or account == "default"
            or account in account_names
        ):
            violations.append(f"{role.value} does not have a unique service account")
        else:
            account_names.add(account)
        service_account = service_accounts.get(role.value)
        if (
            service_account is None
            or service_account.get("automountServiceAccountToken") is not False
        ):
            violations.append(f"{role.value} ServiceAccount is absent or mounts a token")
        elif set(service_account) != {
            "apiVersion",
            "kind",
            "metadata",
            "automountServiceAccountToken",
        } or set(service_account.get("metadata", {})) != {"name", "labels"}:
            violations.append(f"{role.value} ServiceAccount contains unapproved authority")
        elif service_account.get("metadata", {}).get("name") != account:
            violations.append(f"{role.value} Pod does not use its role ServiceAccount")
        policy = network_policies.get(role.value)
        policy_spec = {} if policy is None else policy.get("spec", {})
        expected_network_selector = (
            None
            if release_name is None
            else {"matchLabels": _selector_labels(release_name, role.value)}
        )
        expected_egress = policy_spec.get("egress")
        egress_is_valid = (
            isinstance(expected_egress, list) and bool(expected_egress)
            if role
            in {
                RuntimeRole.WEBHOOK_API,
                RuntimeRole.POLL_BACKFILL,
                RuntimeRole.RAW_NORMALIZER,
            }
            and active
            else expected_egress == []
        )
        expected_ingress = policy_spec.get("ingress")
        ingress_is_valid = (
            isinstance(expected_ingress, list) and bool(expected_ingress)
            if role is RuntimeRole.WEBHOOK_API and active
            else expected_ingress == []
        )
        if (
            policy is None
            or set(policy_spec) != {"podSelector", "policyTypes", "ingress", "egress"}
            or policy_spec.get("policyTypes") != ["Ingress", "Egress"]
            or not ingress_is_valid
            or not egress_is_valid
        ):
            violations.append(f"{role.value} lacks a default-deny NetworkPolicy")
        elif policy_spec.get("podSelector") != expected_network_selector:
            violations.append(f"{role.value} NetworkPolicy does not select its Deployment Pods")

    webhook_service = services.get(RuntimeRole.WEBHOOK_API.value)
    if webhook_active:
        webhook_spec = {} if webhook_service is None else webhook_service.get("spec", {})
        webhook_ports = webhook_spec.get("ports") if isinstance(webhook_spec, dict) else None
        webhook_selector = (
            None
            if release_name is None
            else _selector_labels(release_name, RuntimeRole.WEBHOOK_API.value)
        )
        if (
            webhook_service is None
            or set(webhook_spec) != {"type", "selector", "ports"}
            or webhook_spec.get("type") != "ClusterIP"
            or webhook_spec.get("selector") != webhook_selector
            or not isinstance(webhook_ports, list)
            or len(webhook_ports) != 1
            or set(webhook_ports[0]) != {"name", "port", "targetPort", "protocol"}
            or webhook_ports[0].get("name") != "http"
            or webhook_ports[0].get("protocol") != "TCP"
            or not _bounded_integer(webhook_ports[0].get("port"), minimum=1, maximum=65_535)
            or not _bounded_integer(webhook_ports[0].get("targetPort"), minimum=1, maximum=65_535)
        ):
            violations.append("webhook-api Service is absent or not exact ClusterIP HTTP")
    elif webhook_service is not None:
        violations.append("webhook-api Service exists while its Deployment is inactive")

    notion_document = deployments.get(_NOTION_AGGREGATE_WORKLOAD)
    if notion_document is not None:
        notion_violations, notion_image = _validate_notion_aggregate_deployment(
            notion_document,
            service_accounts.get(_NOTION_AGGREGATE_WORKLOAD),
            network_policies.get(_NOTION_AGGREGATE_WORKLOAD),
            release_name=release_name,
        )
        violations.extend(notion_violations)
        if notion_image is not None:
            images.add(notion_image)
    projection_document = deployments.get(_DOCUMENT_PROJECTION_WORKLOAD)
    if projection_document is not None:
        projection_violations, projection_image = _validate_document_projection_deployment(
            projection_document,
            service_accounts.get(_DOCUMENT_PROJECTION_WORKLOAD),
            network_policies.get(_DOCUMENT_PROJECTION_WORKLOAD),
            release_name=release_name,
        )
        violations.extend(projection_violations)
        if projection_image is not None:
            images.add(projection_image)
    routes_document = deployments.get(_DOCUMENT_ROUTES_WORKLOAD)
    if routes_document is not None:
        route_violations, route_image = _validate_document_projection_deployment(
            routes_document,
            service_accounts.get(_DOCUMENT_ROUTES_WORKLOAD),
            network_policies.get(_DOCUMENT_ROUTES_WORKLOAD),
            release_name=release_name,
            routes_only=True,
        )
        violations.extend(route_violations)
        if route_image is not None:
            images.add(route_image)
    onboarding_document = deployments.get(_SOURCE_ONBOARDING_WORKLOAD)
    if onboarding_document is not None:
        onboarding_violations, onboarding_image = _validate_source_onboarding_workload(
            onboarding_document,
            service_accounts.get(_SOURCE_ONBOARDING_WORKLOAD),
            network_policies.get(_SOURCE_ONBOARDING_WORKLOAD),
            services.get(_SOURCE_ONBOARDING_WORKLOAD),
            roles.get(_SOURCE_ONBOARDING_WORKLOAD),
            role_bindings.get(_SOURCE_ONBOARDING_WORKLOAD),
            release_name=release_name,
        )
        violations.extend(onboarding_violations)
        if onboarding_image is not None:
            images.add(onboarding_image)
    elif (
        (set(services) - {RuntimeRole.WEBHOOK_API.value})
        or (set(roles) - {RuntimeRole.POLL_BACKFILL.value})
        or (set(role_bindings) - {RuntimeRole.POLL_BACKFILL.value})
    ):
        violations.append("source-onboarding authority exists without its Deployment")

    if len(gate_values) != 1:
        violations.append("role Deployments do not share one global gate configuration")

    jobs = [document for document in documents if document.get("kind") == "Job"]
    if len(jobs) > 1:
        violations.append("render contains more than one migration Job")
    if jobs:
        job = jobs[0]
        job_spec = job.get("spec", {})
        if not isinstance(job_spec, dict) or set(job_spec) != {
            "activeDeadlineSeconds",
            "backoffLimit",
            "template",
        }:
            violations.append("migration Job spec contains unapproved execution controls")
        elif job_spec.get("activeDeadlineSeconds") != 600:
            violations.append("migration Job deadline is not the approved bound")
        elif job_spec.get("backoffLimit") != 0:
            violations.append("migration Job retries are not fail-closed")
        if _labels(job).get("fyralis.io/role") != "migration":
            violations.append("the only Job is not the migration role")
        metadata = job.get("metadata", {})
        annotations = metadata.get("annotations", {}) if isinstance(metadata, dict) else {}
        expected_migration_digest = load_migration_bundle().migration_set_digest
        attempt = (
            annotations.get("fyralis.io/migration-attempt")
            if isinstance(annotations, dict)
            else None
        )
        migration_digest = (
            annotations.get("fyralis.io/migration-set-digest")
            if isinstance(annotations, dict)
            else None
        )
        if (
            not isinstance(annotations, dict)
            or set(annotations)
            != {"fyralis.io/migration-attempt", "fyralis.io/migration-set-digest"}
            or not isinstance(attempt, str)
            or re.fullmatch(r"[a-f0-9]{32}", attempt) is None
            or migration_digest != expected_migration_digest
        ):
            violations.append("migration Job annotations do not bind one installed attempt")
        pod = _pod_spec(job)
        containers = [] if pod is None else pod.get("containers", [])
        if not isinstance(containers, list) or len(containers) != 1:
            violations.append("migration Job must have exactly one container")
        else:
            container = cast(dict[str, Any], containers[0])
            if set(container) != {
                "name",
                "image",
                "imagePullPolicy",
                "command",
                "env",
                "securityContext",
                "resources",
            }:
                violations.append("migration container contains an unapproved field")
            if container.get("command") != ["fyralis", "migrations", "apply"]:
                violations.append("migration Job does not use the approved command")
            if (
                container.get("name") != "migration"
                or container.get("imagePullPolicy") != "IfNotPresent"
            ):
                violations.append("migration container identity is not exact")
            environment = container.get("env", [])
            if not isinstance(environment, list):
                environment = []
                violations.append("migration environment is not explicit")
            if any(not isinstance(item, dict) for item in environment):
                violations.append("migration environment contains a non-object entry")
            names = [item.get("name") for item in environment if isinstance(item, dict)]
            if (
                len(names) != 4
                or len(names) != len(set(names))
                or set(names)
                != {
                    "FYRALIS_DATABASE_CONNECTIONS_PER_POD",
                    "FYRALIS_DATABASE_URL",
                    "FYRALIS_EXPECTED_MIGRATION_SET_DIGEST",
                    "FYRALIS_MIGRATION_ATTEMPT_ID",
                }
            ):
                violations.append("migration environment does not match its exact role policy")
            by_name = {item.get("name"): item for item in environment if isinstance(item, dict)}
            connection_setting = by_name.get("FYRALIS_DATABASE_CONNECTIONS_PER_POD", {})
            if (
                set(connection_setting) != {"name", "value"}
                or connection_setting.get("value") != "1"
            ):
                violations.append("migration database connection ceiling is invalid")
            expected_digest_setting = by_name.get("FYRALIS_EXPECTED_MIGRATION_SET_DIGEST", {})
            if (
                set(expected_digest_setting) != {"name", "value"}
                or expected_digest_setting.get("value") != expected_migration_digest
            ):
                violations.append("migration expected-set digest is not installed-bundle exact")
            attempt_setting = by_name.get("FYRALIS_MIGRATION_ATTEMPT_ID", {})
            if set(attempt_setting) != {"name", "value"} or attempt_setting.get("value") != attempt:
                violations.append("migration attempt environment does not match its Job identity")
            database_setting = by_name.get("FYRALIS_DATABASE_URL", {})
            database_reference = database_setting.get("valueFrom", {}).get("secretKeyRef")
            expected_migration_secret = (
                None if release_name is None else _resource_name(release_name, "migration-database")
            )
            if (
                set(database_setting) != {"name", "valueFrom"}
                or set(database_setting.get("valueFrom", {})) != {"secretKeyRef"}
                or not isinstance(database_reference, dict)
                or set(database_reference) != {"name", "key"}
                or database_reference.get("name") != expected_migration_secret
                or database_reference.get("key") != "database-url"
            ):
                violations.append("migration database credential is not the exact migration ref")
            credentials = _credential_classes(cast(list[dict[str, Any]], environment))
            if credentials != {CredentialClass.DATABASE}:
                violations.append("migration Job has credentials beyond its database owner")
            image = container.get("image")
            if not isinstance(image, str) or _IMAGE.fullmatch(image) is None:
                violations.append("migration Job image is not the approved digest reference")
            else:
                images.add(image)
            security = container.get("securityContext", {})
            if security != {
                "allowPrivilegeEscalation": False,
                "readOnlyRootFilesystem": True,
                "capabilities": {"drop": ["ALL"]},
            }:
                violations.append("migration container security context is not hardened")
            violations.extend(_validate_resources(container.get("resources"), role="migration"))
        if pod is None or pod.get("restartPolicy") != "Never":
            violations.append("migration Job restart policy is not fail-closed")
        if pod is not None:
            if set(pod) != {
                "restartPolicy",
                "serviceAccountName",
                "automountServiceAccountToken",
                "securityContext",
                "containers",
            }:
                violations.append("migration PodSpec contains an unapproved field")
            expected_security = {
                "runAsNonRoot": True,
                "runAsUser": 65532,
                "runAsGroup": 65532,
                "fsGroup": 65532,
                "seccompProfile": {"type": "RuntimeDefault"},
            }
            if pod.get("securityContext") != expected_security:
                violations.append("migration Pod security context is not hardened")
            if pod.get("automountServiceAccountToken") is not False:
                violations.append("migration Pod mounts a Kubernetes service-account token")
            migration_metadata = job.get("spec", {}).get("template", {}).get("metadata")
            expected_migration_labels = (
                None
                if release_name is None
                else {
                    **_selector_labels(release_name, "migration"),
                    "app.kubernetes.io/version": __version__,
                    "fyralis.io/migration-attempt": attempt,
                }
            )
            if (
                not isinstance(migration_metadata, dict)
                or set(migration_metadata) != {"labels", "annotations"}
                or migration_metadata.get("labels") != expected_migration_labels
                or migration_metadata.get("annotations")
                != {"fyralis.io/migration-set-digest": expected_migration_digest}
            ):
                violations.append("migration Pod labels do not match its release identity")
        migration_policy = network_policies.get("migration")
        migration_policy_spec = {} if migration_policy is None else migration_policy.get("spec", {})
        egress = migration_policy_spec.get("egress")
        network_is_exact = False
        if isinstance(egress, list) and len(egress) == 1 and isinstance(egress[0], dict):
            rule = egress[0]
            destinations = rule.get("to")
            ports = rule.get("ports")
            if (
                set(rule) == {"to", "ports"}
                and isinstance(destinations, list)
                and len(destinations) == 1
                and isinstance(destinations[0], dict)
            ):
                destination = destinations[0]
                namespace_selector = destination.get("namespaceSelector")
                pod_selector = destination.get("podSelector")
                if isinstance(namespace_selector, dict) and isinstance(pod_selector, dict):
                    namespace_labels = namespace_selector.get("matchLabels")
                    pod_labels = pod_selector.get("matchLabels")
                    if isinstance(namespace_labels, dict) and isinstance(pod_labels, dict):
                        namespace = namespace_labels.get("kubernetes.io/metadata.name")
                        pod_label = pod_labels.get("app.kubernetes.io/name")
                        network_is_exact = (
                            set(destination) == {"namespaceSelector", "podSelector"}
                            and set(namespace_selector) == {"matchLabels"}
                            and set(pod_selector) == {"matchLabels"}
                            and set(namespace_labels) == {"kubernetes.io/metadata.name"}
                            and set(pod_labels) == {"app.kubernetes.io/name"}
                            and isinstance(namespace, str)
                            and re.fullmatch(r"[a-z0-9]([-a-z0-9]*[a-z0-9])?", namespace)
                            is not None
                            and isinstance(pod_label, str)
                            and re.fullmatch(r"[a-z0-9]([-a-z0-9.]*[a-z0-9])?", pod_label)
                            is not None
                            and ports == [{"protocol": "TCP", "port": 5432}]
                        )
        if (
            migration_policy is None
            or set(migration_policy_spec) != {"podSelector", "policyTypes", "ingress", "egress"}
            or migration_policy_spec.get("policyTypes") != ["Ingress", "Egress"]
            or migration_policy_spec.get("ingress") != []
            or not network_is_exact
        ):
            violations.append("migration Job lacks one exact database-only NetworkPolicy")
        migration_account = service_accounts.get("migration")
        if (
            migration_account is None
            or migration_account.get("automountServiceAccountToken") is not False
        ):
            violations.append("migration ServiceAccount is absent or mounts a token")
        elif pod is not None and migration_account.get("metadata", {}).get("name") != pod.get(
            "serviceAccountName"
        ):
            violations.append("migration Pod does not use its migration ServiceAccount")
        if migration_account is not None and (
            set(migration_account)
            != {"apiVersion", "kind", "metadata", "automountServiceAccountToken"}
            or set(migration_account.get("metadata", {})) != {"name", "labels"}
        ):
            violations.append("migration ServiceAccount contains unapproved authority")
        expected_migration_account = (
            None if release_name is None else _resource_name(release_name, "migration")
        )
        if pod is not None and pod.get("serviceAccountName") != expected_migration_account:
            violations.append("migration Pod uses an invalid ServiceAccount")
        if pod is not None and migration_policy is not None:
            pod_labels = job.get("spec", {}).get("template", {}).get("metadata", {}).get("labels")
            expected_selector = {
                key: value
                for key, value in cast(dict[str, Any], pod_labels or {}).items()
                if key
                in {
                    "app.kubernetes.io/name",
                    "app.kubernetes.io/instance",
                    "fyralis.io/role",
                    "fyralis.io/migration-attempt",
                }
            }
            if migration_policy.get("spec", {}).get("podSelector") != {
                "matchLabels": expected_selector
            }:
                violations.append("migration NetworkPolicy does not select the migration Pod")

    expected_auxiliary_roles = expected_roles | ({"migration"} if jobs else set())
    if (
        len(service_account_documents) != len(expected_auxiliary_roles)
        or set(service_accounts) != expected_auxiliary_roles
    ):
        violations.append("rendered ServiceAccount inventory does not match workloads")
    if (
        len(network_policy_documents) != len(expected_auxiliary_roles)
        or set(network_policies) != expected_auxiliary_roles
    ):
        violations.append("rendered NetworkPolicy inventory does not match workloads")

    autoscalers = [
        document for document in documents if document.get("kind") == "HorizontalPodAutoscaler"
    ]
    disruption_budgets = [
        document for document in documents if document.get("kind") == "PodDisruptionBudget"
    ]
    if len({_labels(item).get("fyralis.io/role") for item in autoscalers}) != len(autoscalers):
        violations.append("render contains duplicate autoscalers for one role")
    if len({_labels(item).get("fyralis.io/role") for item in disruption_budgets}) != len(
        disruption_budgets
    ):
        violations.append("render contains duplicate disruption budgets for one role")
    for document in documents:
        if document.get("kind") == "HorizontalPodAutoscaler":
            role = _labels(document).get("fyralis.io/role")
            deployment = deployments.get(role)
            if deployment is None or deployment.get("spec", {}).get("replicas", 0) == 0:
                violations.append(f"HPA can revive disabled role {role}")
            specification = document.get("spec", {})
            if not isinstance(specification, dict) or set(specification) != {
                "scaleTargetRef",
                "minReplicas",
                "maxReplicas",
                "metrics",
            }:
                violations.append(f"HPA has unapproved scaling controls for {role}")
            minimum_replicas = specification.get("minReplicas")
            maximum_replicas = specification.get("maxReplicas")
            if (
                not _bounded_integer(minimum_replicas, minimum=1, maximum=100)
                or not _bounded_integer(maximum_replicas, minimum=1, maximum=100)
                or cast(int, minimum_replicas) > cast(int, maximum_replicas)
            ):
                violations.append(f"HPA has an invalid replica range for {role}")
            metrics = specification.get("metrics")
            target_cpu = None
            if isinstance(metrics, list) and len(metrics) == 1 and isinstance(metrics[0], dict):
                target_cpu = (
                    metrics[0].get("resource", {}).get("target", {}).get("averageUtilization")
                )
            expected_metrics = [
                {
                    "type": "Resource",
                    "resource": {
                        "name": "cpu",
                        "target": {
                            "type": "Utilization",
                            "averageUtilization": target_cpu,
                        },
                    },
                }
            ]
            if (
                not _bounded_integer(target_cpu, minimum=1, maximum=100)
                or metrics != expected_metrics
            ):
                violations.append(f"HPA metrics are not the approved CPU target for {role}")
            target = specification.get("scaleTargetRef", {})
            if deployment is not None and target != {
                "apiVersion": "apps/v1",
                "kind": "Deployment",
                "name": deployment.get("metadata", {}).get("name"),
            }:
                violations.append(f"HPA does not target its role Deployment for {role}")
        if document.get("kind") == "PodDisruptionBudget":
            role = _labels(document).get("fyralis.io/role")
            deployment = deployments.get(role)
            if deployment is None or deployment.get("spec", {}).get("replicas", 0) == 0:
                violations.append(f"PDB targets disabled role {role}")
            specification = document.get("spec", {})
            if not isinstance(specification, dict) or set(specification) != {
                "maxUnavailable",
                "selector",
            }:
                violations.append(f"PDB has unapproved disruption controls for {role}")
            if not _bounded_integer(specification.get("maxUnavailable"), minimum=0, maximum=1):
                violations.append(f"PDB has an invalid maxUnavailable for {role}")
            selector = specification.get("selector")
            deployment_selector = (
                None if deployment is None else deployment.get("spec", {}).get("selector")
            )
            if selector != deployment_selector:
                violations.append(f"PDB does not select its role Deployment for {role}")

    if len(images) != 1:
        violations.append("workloads do not share exactly one image digest")
    elif expected_image is not None and images != {expected_image}:
        violations.append("rendered image digest does not match the validated release manifest")

    if jobs:
        try:
            migration_attempt_documents(documents)
        except ValueError as error:
            violations.append(str(error))

    return violations


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render and validate the Fyralis Helm contract")
    parser.add_argument("--helm", type=Path, required=True)
    parser.add_argument("--values", type=Path, required=True)
    parser.add_argument("--chart", type=Path, default=CHART)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--signature-bundle", type=Path, required=True)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--sbom", type=Path, required=True)
    parser.add_argument("--scan-report", type=Path, required=True)
    parser.add_argument("--migration-output-dir", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.chart.resolve() != CHART.resolve():
            raise ValueError("deployment proof accepts only the repository's governing chart")
        manifest_bytes = args.manifest.read_bytes()
        manifest = json.loads(manifest_bytes)
        validate_release_manifest(manifest)
        artifact_violations = check_manifest_artifacts(
            manifest,
            wheel=args.wheel,
            sbom=args.sbom,
            scan_report=args.scan_report,
        )
        if artifact_violations:
            raise RuntimeError(f"release artifact validation failed: {artifact_violations}")
        verify_signed_release(
            args.manifest,
            args.signature_bundle,
            wheel=args.wheel,
            sbom=args.sbom,
            scan_report=args.scan_report,
        )
        source = cast(dict[str, str], manifest["source"])
        expected_source = (source["revision"], source["tree_digest"])
        if current_source_identity(ROOT) != expected_source:
            raise RuntimeError("deployment source/chart does not match the release manifest")
        locks = cast(dict[str, str], manifest["locks"])
        if hashlib.sha256((ROOT / "uv.lock").read_bytes()).hexdigest() != locks["uv"]:
            raise RuntimeError("deployment lock does not match the release manifest")
        image = cast(dict[str, Any], manifest["image"])
        expected_image = f"{image['repository']}@{image['digest']}"
        rendered = render_chart(
            args.helm,
            args.chart,
            args.values,
            image_digest=cast(str, image["digest"]),
        )
        documents = parse_rendered_documents(rendered)
        violations = validate_rendered_documents(documents, expected_image=expected_image)
        if args.migration_output_dir is None:
            violations.extend(validate_release_rollout_documents(documents))
        else:
            migration_attempt_documents(documents)
        if current_source_identity(ROOT) != expected_source:
            raise RuntimeError("deployment source/chart changed during deployment validation")
        final_artifact_violations = check_manifest_artifacts(
            manifest,
            wheel=args.wheel,
            sbom=args.sbom,
            scan_report=args.scan_report,
        )
        if final_artifact_violations:
            raise RuntimeError(
                f"release artifacts changed during deployment validation: "
                f"{final_artifact_violations}"
            )
        if args.manifest.read_bytes() != manifest_bytes:
            raise RuntimeError("release manifest changed during deployment validation")
        if violations:
            for violation in violations:
                print(f"deployment-check: FAIL: {violation}")
            return 1
        paths = (
            write_migration_attempt_documents(documents, args.migration_output_dir)
            if args.migration_output_dir is not None
            else ()
        )
    except (OSError, RuntimeError, ValueError, yaml.YAMLError) as error:
        print(f"deployment-check: FAIL: {error}")
        return 1
    for path in paths:
        print(f"deployment-check: wrote {path}")
    print("deployment-check: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
