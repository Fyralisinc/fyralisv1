#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import re
import tomllib
import zipfile
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path, PurePosixPath
from typing import Any, cast

from fyralis import __version__
from fyralis.app.migrations import load_migration_bundle
from fyralis.app.release import (
    blocking_vulnerabilities,
    load_release_policy,
    validate_grype_database_age,
    validate_release_manifest,
)

ROOT = Path(__file__).resolve().parents[1]
_FORBIDDEN_NAMES = {"fyraliscore", "services", "lib.shared", "lib.observability"}


def _normal_name(value: str) -> str:
    return re.sub(r"[-_.]+", "-", value).casefold()


def _has_forbidden_name(value: str) -> bool:
    normalized = _normal_name(value)
    return any(normalized == _normal_name(name) for name in _FORBIDDEN_NAMES)


def check_dependency_sources(pyproject_path: Path, lock_path: Path) -> list[str]:
    violations: list[str] = []
    pyproject = tomllib.loads(pyproject_path.read_text())
    project = cast(dict[str, Any], pyproject.get("project", {}))
    declarations: list[tuple[str, object]] = [
        ("project dependencies", project.get("dependencies", [])),
        (
            "build-system requirements",
            cast(dict[str, Any], pyproject.get("build-system", {})).get("requires", []),
        ),
    ]
    optional = project.get("optional-dependencies", {})
    if not isinstance(optional, dict):
        violations.append("pyproject optional dependencies are invalid")
    else:
        declarations.extend(
            (f"optional dependency group {name}", requirements)
            for name, requirements in optional.items()
        )
    dependency_groups = pyproject.get("dependency-groups", {})
    if not isinstance(dependency_groups, dict):
        violations.append("pyproject dependency groups are invalid")
    else:
        declarations.extend(
            (f"dependency group {name}", requirements)
            for name, requirements in dependency_groups.items()
        )

    for context, raw_requirements in declarations:
        if not isinstance(raw_requirements, list):
            violations.append(f"pyproject {context} must be an array")
            continue
        for requirement in raw_requirements:
            if not isinstance(requirement, str):
                continue
            name = re.split(r"[<>=!~\[; @]", requirement, maxsplit=1)[0]
            if _has_forbidden_name(name):
                violations.append(f"pyproject contains forbidden donor dependency: {name}")

    tool = cast(dict[str, Any], pyproject.get("tool", {}))
    uv = cast(dict[str, Any], tool.get("uv", {}))
    sources = uv.get("sources", {})
    if isinstance(sources, dict) and sources:
        violations.append("pyproject contains Git/path/workspace dependency sources")

    lock = tomllib.loads(lock_path.read_text())
    packages = lock.get("package", [])
    if not isinstance(packages, list):
        return [*violations, "uv.lock package inventory is invalid"]
    for raw_package in packages:
        if not isinstance(raw_package, dict):
            violations.append("uv.lock package entry is invalid")
            continue
        package = cast(dict[str, Any], raw_package)
        name = package.get("name")
        if isinstance(name, str) and _has_forbidden_name(name):
            violations.append(f"uv.lock contains forbidden donor dependency: {name}")
        source = package.get("source")
        if not isinstance(source, dict):
            continue
        local_keys = {"editable", "path", "directory", "git", "workspace"}.intersection(source)
        if not local_keys:
            continue
        is_root_project = name == "fyralis" and source == {"editable": "."}
        if not is_root_project:
            violations.append(
                f"uv.lock contains non-root editable/path dependency: {name or '<unknown>'}"
            )
    return violations


def check_migration_hash_lock(migrations_path: Path, lock_path: Path) -> list[str]:
    try:
        bundle = load_migration_bundle(migrations_path)
        lines = lock_path.read_text(encoding="utf-8").splitlines()
    except (OSError, RuntimeError, ValueError) as error:
        return [f"migration hash lock could not be validated: {error}"]

    locked: dict[str, str] = {}
    for line in lines:
        match = re.fullmatch(r"([a-f0-9]{64})  ([^\s]+)", line)
        if match is None:
            return ["migration hash lock contains an invalid line"]
        digest, relative = match.groups()
        if relative in locked:
            return [f"migration hash lock repeats path: {relative}"]
        locked[relative] = digest
    if locked != bundle.file_digests:
        missing = sorted(set(bundle.file_digests) - set(locked))
        extra = sorted(set(locked) - set(bundle.file_digests))
        changed = sorted(
            path
            for path in set(locked).intersection(bundle.file_digests)
            if locked[path] != bundle.file_digests[path]
        )
        return [
            "migration hash lock does not match the bundle: "
            f"missing={missing}, extra={extra}, changed={changed}"
        ]
    return []


def check_manifest_artifacts(
    value: object,
    *,
    wheel: Path,
    sbom: Path,
    scan_report: Path,
    now: datetime | None = None,
) -> list[str]:
    if not isinstance(value, dict):
        return ["release manifest root must be an object"]
    expected = {
        "wheel": (wheel, value.get("wheel")),
        "SBOM": (sbom, value.get("sbom")),
        "scan report": (scan_report, value.get("scan")),
    }
    violations: list[str] = []
    captured: dict[str, bytes] = {}
    for name, (path, raw_record) in expected.items():
        if not isinstance(raw_record, dict):
            violations.append(f"release manifest {name} record must be an object")
            continue
        digest_field = "report_digest" if name == "scan report" else "digest"
        expected_digest = raw_record.get(digest_field)
        try:
            content = path.read_bytes()
        except OSError as error:
            violations.append(f"{name} bytes are unavailable: {error}")
            continue
        captured[name] = content
        actual_digest = hashlib.sha256(content).hexdigest()
        if actual_digest != expected_digest:
            violations.append(f"{name} bytes do not match the release manifest")
    wheel_record = value.get("wheel")
    if isinstance(wheel_record, dict) and wheel_record.get("filename") != wheel.name:
        violations.append("wheel filename does not match the release manifest")
    if "SBOM" in captured:
        try:
            sbom_value: object = json.loads(captured["SBOM"])
        except ValueError as error:
            violations.append(f"SBOM does not satisfy release policy: {error}")
        else:
            violations.extend(check_sbom(sbom_value))
    if "scan report" in captured:
        try:
            policy = load_release_policy()
            report: object = json.loads(captured["scan report"])
            built = validate_grype_database_age(
                report,
                now=now or datetime.now(UTC),
                maximum_age=timedelta(hours=policy["vulnerability"]["maximum_database_age_hours"]),
            )
            blocked = blocking_vulnerabilities(
                report, severities=set(policy["vulnerability"]["fail_severities"])
            )
            scan_record = value.get("scan")
            if isinstance(scan_record, dict) and scan_record.get("database_built_at") != built:
                violations.append("scan database timestamp does not match the release manifest")
            if blocked:
                violations.append(
                    f"scan report contains {len(blocked)} blocked High/Critical finding(s)"
                )
        except (OSError, ValueError) as error:
            violations.append(f"scan report does not satisfy release policy: {error}")
    return violations


def check_archive_members(names: Iterable[str]) -> list[str]:
    violations: list[str] = []
    for name in names:
        parts = tuple(part.casefold() for part in PurePosixPath(name).parts)
        stems = tuple(PurePosixPath(part).stem for part in parts)
        dotted = ".".join(stems)
        forbidden_module = any(stem in {"fyraliscore", "services"} for stem in stems)
        forbidden_distribution = any(
            _normal_name(part).startswith(("fyraliscore-", "services-"))
            and part.endswith((".dist-info", ".egg-info"))
            for part in parts
        )
        forbidden_lib = any(
            stems[index] == "lib" and stems[index + 1] in {"shared", "observability"}
            for index in range(len(stems) - 1)
        )
        forbidden_dotted_lib = any(stem in {"lib.shared", "lib.observability"} for stem in stems)
        if (
            forbidden_module
            or forbidden_distribution
            or forbidden_lib
            or forbidden_dotted_lib
            or dotted.startswith("lib.shared")
            or dotted.startswith("lib.observability")
        ):
            violations.append(f"archive contains forbidden donor path: {name}")
    return violations


def check_sbom(value: object) -> list[str]:
    if not isinstance(value, dict):
        return ["SBOM root must be an object"]
    if value.get("bomFormat") != "CycloneDX" or value.get("specVersion") != "1.6":
        return ["SBOM must be CycloneDX 1.6 JSON"]
    components = value.get("components", [])
    if not isinstance(components, list):
        return ["SBOM components must be an array"]
    violations: list[str] = []
    includes_fyralis = False

    def inspect(component: object) -> None:
        nonlocal includes_fyralis
        if not isinstance(component, dict):
            violations.append("SBOM component must be an object")
            return
        name = component.get("name")
        if (
            isinstance(name, str)
            and _normal_name(name) == "fyralis"
            and component.get("version") == __version__
        ):
            includes_fyralis = True
        if isinstance(name, str) and _has_forbidden_name(name):
            violations.append(f"SBOM contains forbidden donor component: {name}")
        children = component.get("components", [])
        if not isinstance(children, list):
            violations.append("SBOM nested components must be an array")
            return
        for child in children:
            inspect(child)

    for component in components:
        inspect(component)
    metadata = value.get("metadata")
    if isinstance(metadata, dict) and metadata.get("component") is not None:
        inspect(metadata["component"])
    if not includes_fyralis:
        violations.append(f"SBOM does not contain Fyralis {__version__}")
    return violations


def check_release_configuration(dockerfile_path: Path, policy_path: Path) -> list[str]:
    violations: list[str] = []
    try:
        policy = load_release_policy(policy_path)
    except (OSError, ValueError) as error:
        return [f"invalid release policy: {error}"]
    dockerfile = dockerfile_path.read_text()
    from_instructions = [line for line in dockerfile.splitlines() if line.startswith("FROM ")]
    expected_instructions = [
        f"FROM {policy['tools']['uv']['image']} AS uv",
        f"FROM {policy['image']['build_base']} AS build",
        f"FROM {policy['image']['base']} AS runtime",
    ]
    if from_instructions != expected_instructions:
        violations.append("Dockerfile stage declarations do not exactly match the release policy")
    if "USER 65532:65532" not in dockerfile:
        violations.append("Dockerfile runtime user is not the approved non-root UID/GID")
    if dockerfile.startswith("# syntax="):
        violations.append("Dockerfile uses an unpinned mutable frontend directive")
    if "COPY .." in dockerfile:
        violations.append("Dockerfile copies a parent directory")
    forbidden_build_inputs = ("COPY src", "COPY migrations", "COPY pyproject.toml", "uv build")
    for value in forbidden_build_inputs:
        if value in dockerfile:
            violations.append(f"Dockerfile rebuilds or copies non-wheel input: {value}")
    required_build_contracts = (
        "COPY wheel/requirements.txt",
        "COPY wheel/fyralis-*.whl",
        "COPY code-model /opt/fyralis/models/jina-code",
        "org.fyralis.wheel.digest",
    )
    for value in required_build_contracts:
        if value not in dockerfile:
            violations.append(f"Dockerfile is missing controlled wheel input: {value}")
    runtime_marker = f"FROM {policy['image']['base']} AS runtime\n"
    if runtime_marker not in dockerfile:
        violations.append("Dockerfile distroless runtime stage is missing")
    elif any(
        re.match(r"^\s*RUN(?:\s|\[)", line, re.IGNORECASE)
        for line in dockerfile.split(runtime_marker, 1)[1].splitlines()
    ):
        violations.append("Dockerfile distroless runtime stage executes a build command")
    casefolded = dockerfile.casefold()
    if any(command in casefolded for command in ("apk add", "apt-get", "tdnf install")):
        violations.append("Dockerfile installs unapproved operating-system packages")
    for instruction in from_instructions:
        reference = instruction.removeprefix("FROM ").split(" AS ", 1)[0]
        if re.fullmatch(r"[^@\s]+@sha256:[a-f0-9]{64}", reference) is None:
            violations.append(f"Dockerfile uses an unpinned image reference: {reference}")
    lowered = dockerfile.casefold()
    for forbidden in _FORBIDDEN_NAMES:
        if forbidden in lowered:
            violations.append(f"Dockerfile contains forbidden donor reference: {forbidden}")
    expected_ignore = "**\n!Dockerfile\n!wheel/\n!wheel/**\n!code-model/\n!code-model/**\n"
    try:
        dockerignore = dockerfile_path.with_name(".dockerignore").read_text(encoding="utf-8")
    except OSError as error:
        violations.append(f"Docker build context policy is unavailable: {error}")
    else:
        if dockerignore != expected_ignore:
            violations.append("Docker build context is not restricted to the wheel inputs")
    return violations


def approved_notion_state_init_source(source: str) -> str | None:
    """The existing closed state-directory initializer, also checked after rendering."""
    marker = (
        '      {{- if and (eq $role.name "webhook-api") $active '
        '$.Values.notionWebhookSetup.enabled }}\n      initContainers:'
    )
    if source.count(marker) != 1:
        return None
    start = source.index(marker)
    end = source.find("      containers:", start)
    if end < 0:
        return None
    fragment = source[start:end]
    if (
        hashlib.sha256(fragment.encode()).hexdigest()
        != "c5832801088f415511fcb109f7c438976ae4fe460b5cfcc3c891186872b12431"
    ):
        return None
    return fragment


def check_deployment_sources(chart_path: Path) -> list[str]:
    violations: list[str] = []
    forbidden_escape_hatches = (
        "envFrom",
        "extraEnv",
        "extraSecret",
        "extraVolume",
        "extraContainer",
        "initContainers",
        "privileged",
        "hostNetwork",
        "hostPID",
        "hostIPC",
        "hostPath",
    )
    for path in sorted(chart_path.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(chart_path).as_posix()
        if relative.startswith("crds/"):
            violations.append(f"deployment source {relative} adds an unapproved CRD")
        for forbidden in _FORBIDDEN_NAMES:
            if forbidden.casefold() in relative.casefold():
                violations.append(
                    f"deployment source path {relative} contains forbidden donor reference: "
                    f"{forbidden}"
                )
        try:
            source = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as error:
            violations.append(f"deployment source {relative} is unreadable: {error}")
            continue
        lowered = source.casefold()
        for forbidden in _FORBIDDEN_NAMES:
            if forbidden.casefold() in lowered:
                violations.append(
                    f"deployment source {relative} contains forbidden donor reference: {forbidden}"
                )
        checked_source = lowered
        if relative == "templates/deployments.yaml":
            approved = approved_notion_state_init_source(source)
            if approved is not None:
                checked_source = source.replace(approved, "", 1).casefold()
        for escape_hatch in forbidden_escape_hatches:
            if escape_hatch.casefold() in checked_source:
                violations.append(
                    f"deployment source {relative} contains forbidden {escape_hatch} escape hatch"
                )
        if re.search(r"(?m)^\s*kind:\s*Secret\s*$", source):
            violations.append(f"deployment source {relative} creates inline Secret data")
    return violations


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--wheel", type=Path)
    parser.add_argument("--sbom", type=Path)
    parser.add_argument("--scan-report", type=Path)
    parser.add_argument("--manifest", type=Path)
    args = parser.parse_args(argv)

    violations = check_dependency_sources(ROOT / "pyproject.toml", ROOT / "uv.lock")
    violations.extend(
        check_migration_hash_lock(
            ROOT / "migrations", ROOT / "deploy" / "release" / "migrations.sha256"
        )
    )
    violations.extend(
        check_release_configuration(ROOT / "Dockerfile", ROOT / "deploy/release/policy.json")
    )
    violations.extend(check_deployment_sources(ROOT / "deploy" / "helm" / "fyralis"))
    if args.scan_report and not args.manifest:
        violations.append("--scan-report requires --manifest")
    if args.wheel:
        with zipfile.ZipFile(args.wheel) as archive:
            violations.extend(check_archive_members(archive.namelist()))
    if args.sbom:
        violations.extend(check_sbom(json.loads(args.sbom.read_text())))
    if args.manifest:
        try:
            manifest: object = json.loads(args.manifest.read_text())
            validate_release_manifest(manifest)
            artifacts = (args.wheel, args.sbom, args.scan_report)
            if any(path is None for path in artifacts):
                violations.append("manifest validation requires --wheel, --sbom, and --scan-report")
            else:
                wheel_path, sbom_path, scan_report_path = cast(tuple[Path, Path, Path], artifacts)
                violations.extend(
                    check_manifest_artifacts(
                        manifest,
                        wheel=wheel_path,
                        sbom=sbom_path,
                        scan_report=scan_report_path,
                    )
                )
        except (OSError, ValueError, json.JSONDecodeError) as error:
            violations.append(str(error))

    for violation in violations:
        print(violation)
    if violations:
        print(f"release-inputs: FAILED ({len(violations)} violation(s))")
        return 1
    print("release-inputs: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
