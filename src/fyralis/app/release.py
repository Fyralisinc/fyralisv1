from __future__ import annotations

import hashlib
import json
import platform
import re
from datetime import UTC, datetime, timedelta
from importlib.resources import files
from pathlib import Path
from typing import Any, cast

from fyralis import __version__
from fyralis.app.commands import approved_role_commands
from fyralis.app.database_access import (
    database_access_policy_digest,
    load_database_access_policy,
)
from fyralis.app.migrations import load_migration_bundle

APPROVED_COMMANDS = (
    "fyralis version",
    "fyralis release inspect",
    "fyralis migrations inspect",
    "fyralis migrations apply",
    *approved_role_commands(),
)
_POLICY_KEYS = {
    "schema_version",
    "image",
    "tools",
    "commands",
    "sbom",
    "signing",
    "vulnerability",
}
_MANIFEST_KEYS = {
    "schema_version",
    "version",
    "source",
    "runtime",
    "image",
    "wheel",
    "locks",
    "migrations",
    "commands",
    "sbom",
    "scan",
    "signature",
}
_HEX_64 = re.compile(r"[a-f0-9]{64}")
_OCI_DIGEST = re.compile(r"sha256:[a-f0-9]{64}")
_FORBIDDEN_DONOR_TERMS = ("fyraliscore", "services/", "lib.shared", "lib.observability")
_APPROVED_IMAGE = {
    "repository": "ghcr.io/fyralisinc/fyralis",
    "platform": "linux/amd64",
    "python_version": "3.12.16",
    "build_base": (
        "mcr.microsoft.com/azurelinux/base/python:3.12.16-2-azl3.0.20261116-amd64@"
        "sha256:245cd38601c1eac71b237e00b4496afc85680fdd0c52e1c4106625ffac116cc0"
    ),
    "base": (
        "mcr.microsoft.com/azurelinux/distroless/python:"
        "3.12.16-2-nonroot-azl3.0.20261116-amd64@"
        "sha256:6a847630f7d541c17fc4ce21a0dceffe3766167ddb6e0117fbd18eee0eb4d616"
    ),
    "runtime_uid": 65532,
    "runtime_gid": 65532,
}
_APPROVED_TOOL_PINS = {
    "uv": (
        "0.12.9",
        "ghcr.io/astral-sh/uv:0.12.9@"
        "sha256:3f47db7d4a0e00a2323de663864d0b75cb53e5708121f44b8add6d598be667b9",
    ),
    "syft": (
        "1.51.1",
        "ghcr.io/anchore/syft:v1.51.1-nonroot@"
        "sha256:5427a02e4e3305bc784c68cb2fb4a34c31d45f85001c16eda9e4c73621bb6953",
    ),
    "grype": (
        "0.118.0",
        "ghcr.io/anchore/grype:v0.118.0-nonroot@"
        "sha256:7c47767f5331ca22106b99f4b2488a4cb9917a3100fe405012f6c98de204270b",
    ),
    "cosign": (
        "3.1.3",
        "ghcr.io/sigstore/cosign/cosign:v3.1.3@"
        "sha256:6ca1127dc1e9ff19f3f2bfa214936813a86fbbf52919652eda49d393c888ad3c",
    ),
    "migration_database": (
        "16.15-pgvector-0.8.6",
        "pgvector/pgvector:0.8.6-pg16-bookworm@"
        "sha256:eac621400b7b7ff52493883e41e930e3d104695fea5b68cc0c42370cf7880067",
    ),
}
_APPROVED_SIGNING = {
    "mode": "cosign-keyless-github-actions-oidc",
    "issuer": "https://token.actions.githubusercontent.com",
    "identity_regexp": (
        r"^https://github.com/Fyralisinc/fyralisv1/\.github/workflows/"
        r"release\.yml@refs/tags/v[0-9]+\.[0-9]+\.[0-9]+$"
    ),
    "require_digest_reference": True,
}
_APPROVED_VULNERABILITY = {
    "maximum_database_age_hours": 24,
    "fail_severities": ["High", "Critical"],
    "include_fixed": True,
    "include_unfixed": True,
    "exceptions": [],
}


def _object(value: object, *, context: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{context} must be an object")
    return cast(dict[str, Any], value)


def _exact_fields(value: dict[str, Any], fields: set[str], *, context: str) -> None:
    missing = fields - set(value)
    unknown = set(value) - fields
    if missing:
        raise ValueError(f"missing {context} fields: {sorted(missing)}")
    if unknown:
        raise ValueError(f"unknown {context} fields: {sorted(unknown)}")


def blocking_vulnerabilities(value: object, *, severities: set[str]) -> set[str]:
    report = _object(value, context="Grype report")
    matches = report.get("matches")
    if not isinstance(matches, list):
        raise ValueError("Grype report matches must be an array")
    blocked: set[str] = set()
    for match in matches:
        record = _object(match, context="Grype match")
        vulnerability = _object(record.get("vulnerability"), context="Grype vulnerability")
        identifier = vulnerability.get("id")
        severity = vulnerability.get("severity")
        if not isinstance(identifier, str) or not isinstance(severity, str):
            raise ValueError("Grype vulnerability requires id and severity")
        if severity in severities:
            blocked.add(identifier)
    return blocked


def _parse_utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(
        value.removesuffix("Z") + "+00:00" if value.endswith("Z") else value
    )
    if parsed.tzinfo is None:
        raise ValueError("timestamp must include a timezone")
    return parsed.astimezone(UTC)


def validate_grype_database_age(
    value: object,
    *,
    now: datetime,
    maximum_age: timedelta,
) -> str:
    report = _object(value, context="Grype report")
    descriptor = _object(report.get("descriptor"), context="Grype descriptor")
    database = _object(descriptor.get("db"), context="Grype database descriptor")
    status = _object(database.get("status"), context="Grype database status")
    if status.get("valid") is not True:
        raise ValueError("Grype database status is not valid")
    built = status.get("built")
    if not isinstance(built, str):
        raise ValueError("Grype database build timestamp is missing")
    built_at = _parse_utc(built)
    current = now.astimezone(UTC)
    if built_at > current + timedelta(minutes=5):
        raise ValueError("Grype database timestamp is in the future")
    if current - built_at > maximum_age:
        raise ValueError(f"Grype database is older than {maximum_age}")
    return built


def _policy_bytes(path: Path | None) -> bytes:
    if path is not None:
        return path.read_bytes()
    packaged = files("fyralis").joinpath("release", "policy.json")
    if packaged.is_file():
        return packaged.read_bytes()
    source = Path(__file__).resolve().parents[3] / "deploy" / "release" / "policy.json"
    if source.is_file():
        return source.read_bytes()
    raise RuntimeError("the Fyralis release policy is not installed")


def load_release_policy(path: Path | None = None) -> dict[str, Any]:
    raw = _policy_bytes(path)
    try:
        policy = _object(json.loads(raw.decode("utf-8")), context="release policy")
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("release policy must be UTF-8 JSON") from error
    _exact_fields(policy, _POLICY_KEYS, context="release policy")
    if policy["schema_version"] != "fyralis-release-policy-v3":
        raise ValueError("unsupported release policy version")

    image = _object(policy["image"], context="image policy")
    _exact_fields(
        image,
        {
            "repository",
            "platform",
            "python_version",
            "build_base",
            "base",
            "runtime_uid",
            "runtime_gid",
        },
        context="image policy",
    )
    if image != _APPROVED_IMAGE:
        raise ValueError("image policy does not match the approved release target")
    tools = _object(policy["tools"], context="tool policy")
    _exact_fields(
        tools,
        {"uv", "syft", "grype", "cosign", "migration_database"},
        context="tool policy",
    )
    for name, raw_tool in tools.items():
        tool = _object(raw_tool, context=f"{name} tool policy")
        required = {"version", "image"}
        if name == "migration_database":
            required |= {"major_version", "provides_extension"}
        _exact_fields(tool, required, context=f"{name} tool policy")
        if not isinstance(tool["version"], str) or not tool["version"]:
            raise ValueError(f"{name} tool version must be non-empty")
        if not isinstance(tool["image"], str) or not re.fullmatch(
            r"[^@\s]+@sha256:[a-f0-9]{64}", tool["image"]
        ):
            raise ValueError(f"{name} tool image must be digest-pinned")
        approved_version, approved_image = _APPROVED_TOOL_PINS[name]
        if tool["version"] != approved_version or tool["image"] != approved_image:
            raise ValueError(f"{name} tool policy does not match the approved release pin")
        if name == "migration_database" and (
            tool["major_version"] != 16 or tool["provides_extension"] != "vector"
        ):
            raise ValueError("migration database policy does not provide PostgreSQL 16 + vector")

    commands = policy["commands"]
    if not isinstance(commands, list) or tuple(commands) != APPROVED_COMMANDS:
        raise ValueError("release policy command surface does not match PR 1B")
    sbom = _object(policy["sbom"], context="SBOM policy")
    _exact_fields(sbom, {"format"}, context="SBOM policy")
    if sbom["format"] != "cyclonedx-json":
        raise ValueError("unsupported SBOM format")
    signing = _object(policy["signing"], context="signing policy")
    _exact_fields(
        signing,
        {"mode", "issuer", "identity_regexp", "require_digest_reference"},
        context="signing policy",
    )
    if signing != _APPROVED_SIGNING:
        raise ValueError("signing policy does not match the approved GitHub OIDC identity")
    vulnerability = _object(policy["vulnerability"], context="vulnerability policy")
    _exact_fields(
        vulnerability,
        {
            "maximum_database_age_hours",
            "fail_severities",
            "include_fixed",
            "include_unfixed",
            "exceptions",
        },
        context="vulnerability policy",
    )
    if vulnerability != _APPROVED_VULNERABILITY:
        raise ValueError("vulnerability policy does not match the approved fail-closed gate")
    return policy


def runtime_release_inspection() -> dict[str, object]:
    policy_raw = _policy_bytes(None)
    policy = load_release_policy()
    load_database_access_policy()
    bundle = load_migration_bundle()
    return {
        "schema_version": "fyralis-release-inspection-v2",
        "version": __version__,
        "python_runtime": platform.python_version(),
        "target_python": policy["image"]["python_version"],
        "target_platform": policy["image"]["platform"],
        "image_repository": policy["image"]["repository"],
        "commands": list(APPROVED_COMMANDS),
        "migration_count": bundle.migration_count,
        "migration_set_digest": bundle.migration_set_digest,
        "release_policy_digest": hashlib.sha256(policy_raw).hexdigest(),
        "database_access_policy_digest": database_access_policy_digest(),
    }


def build_release_manifest(
    *,
    source_revision: str,
    source_tree_digest: str,
    uv_lock_digest: str,
    wheel_filename: str,
    wheel_digest: str,
    image_digest: str,
    sbom_digest: str,
    scan_report_digest: str,
    scan_database_built_at: str,
) -> dict[str, object]:
    policy = load_release_policy()
    bundle = load_migration_bundle()
    return {
        "schema_version": "fyralis-release-manifest-v1",
        "version": __version__,
        "source": {"revision": source_revision, "tree_digest": source_tree_digest},
        "runtime": {
            "python_version": policy["image"]["python_version"],
            "base_image": policy["image"]["base"],
        },
        "image": {
            "repository": policy["image"]["repository"],
            "digest": image_digest,
            "platform": policy["image"]["platform"],
        },
        "wheel": {"filename": wheel_filename, "digest": wheel_digest},
        "locks": {"uv": uv_lock_digest},
        "migrations": {
            "count": bundle.migration_count,
            "digest": bundle.migration_set_digest,
        },
        "commands": list(APPROVED_COMMANDS),
        "sbom": {"format": policy["sbom"]["format"], "digest": sbom_digest},
        "scan": {
            "tool": policy["tools"]["grype"]["image"],
            "report_digest": scan_report_digest,
            "database_built_at": scan_database_built_at,
        },
        "signature": {
            "mode": policy["signing"]["mode"],
            "status": "pending_external_oidc",
            "bundle_digest": None,
        },
    }


def _require_hex(value: object, *, context: str, oci: bool = False) -> None:
    pattern = _OCI_DIGEST if oci else _HEX_64
    if not isinstance(value, str) or pattern.fullmatch(value) is None:
        raise ValueError(f"invalid {context}")


def validate_release_manifest(
    value: object,
    *,
    policy: dict[str, Any] | None = None,
) -> None:
    selected_policy = policy or load_release_policy()
    manifest = _object(value, context="release manifest")
    if manifest.get("schema_version") != "fyralis-release-manifest-v1":
        raise ValueError("unsupported release manifest version")
    _exact_fields(manifest, _MANIFEST_KEYS, context="release manifest")
    if manifest["version"] != __version__:
        raise ValueError("release manifest version mismatch")

    source = _object(manifest["source"], context="source")
    _exact_fields(source, {"revision", "tree_digest"}, context="source")
    if (
        not isinstance(source["revision"], str)
        or re.fullmatch(r"[a-f0-9]{40}", source["revision"]) is None
    ):
        raise ValueError("invalid source revision")
    _require_hex(source["tree_digest"], context="source tree digest")

    runtime = _object(manifest["runtime"], context="runtime")
    _exact_fields(runtime, {"python_version", "base_image"}, context="runtime")
    if runtime != {
        "python_version": selected_policy["image"]["python_version"],
        "base_image": selected_policy["image"]["base"],
    }:
        raise ValueError("release runtime does not match policy")

    image = _object(manifest["image"], context="image")
    _exact_fields(image, {"repository", "digest", "platform"}, context="image")
    if image["repository"] != selected_policy["image"]["repository"]:
        raise ValueError("image repository mismatch")
    if image["platform"] != selected_policy["image"]["platform"]:
        raise ValueError("image platform mismatch")
    _require_hex(image["digest"], context="image digest", oci=True)

    wheel = _object(manifest["wheel"], context="wheel")
    _exact_fields(wheel, {"filename", "digest"}, context="wheel")
    if wheel["filename"] != f"fyralis-{__version__}-py3-none-any.whl":
        raise ValueError("wheel filename mismatch")
    _require_hex(wheel["digest"], context="wheel digest")
    locks = _object(manifest["locks"], context="locks")
    _exact_fields(locks, {"uv"}, context="locks")
    _require_hex(locks["uv"], context="uv lock digest")

    bundle = load_migration_bundle()
    migrations = _object(manifest["migrations"], context="migrations")
    _exact_fields(migrations, {"count", "digest"}, context="migrations")
    if migrations != {"count": bundle.migration_count, "digest": bundle.migration_set_digest}:
        raise ValueError("migration bundle mismatch")
    if manifest["commands"] != list(APPROVED_COMMANDS):
        raise ValueError("release command surface mismatch")

    sbom = _object(manifest["sbom"], context="SBOM")
    _exact_fields(sbom, {"format", "digest"}, context="SBOM")
    if sbom["format"] != selected_policy["sbom"]["format"]:
        raise ValueError("SBOM format mismatch")
    _require_hex(sbom["digest"], context="SBOM digest")

    scan = _object(manifest["scan"], context="scan")
    _exact_fields(scan, {"tool", "report_digest", "database_built_at"}, context="scan")
    if scan["tool"] != selected_policy["tools"]["grype"]["image"]:
        raise ValueError("scan tool mismatch")
    _require_hex(scan["report_digest"], context="scan report digest")
    if not isinstance(scan["database_built_at"], str) or not scan["database_built_at"].endswith(
        "Z"
    ):
        raise ValueError("invalid scan database timestamp")

    signature = _object(manifest["signature"], context="signature")
    _exact_fields(signature, {"mode", "status", "bundle_digest"}, context="signature")
    if signature["mode"] != selected_policy["signing"]["mode"]:
        raise ValueError("signature mode mismatch")
    if signature["status"] != "pending_external_oidc" or signature["bundle_digest"] is not None:
        raise ValueError(
            "local release manifests require pending external cryptographic verification"
        )

    canonical = json.dumps(manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    if any(term in canonical.casefold() for term in _FORBIDDEN_DONOR_TERMS):
        raise ValueError("release manifest contains a forbidden donor reference")
