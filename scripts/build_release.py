#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
import zipfile
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

from fyralis import __version__
from fyralis.app.commands import ROLE_SPECS, RuntimeRole, role_inspection
from fyralis.app.database_access import database_access_policy_digest
from fyralis.app.migrations import load_migration_bundle
from fyralis.app.release import (
    blocking_vulnerabilities,
    build_release_manifest,
    load_release_policy,
    validate_grype_database_age,
    validate_release_manifest,
)
from fyralis.code_index.embedding import PINNED_JINA_CODE_MODEL_FILES_V1
from scripts.check_release import (
    check_archive_members,
    check_dependency_sources,
    check_deployment_sources,
    check_manifest_artifacts,
    check_migration_hash_lock,
    check_release_configuration,
    check_sbom,
)

ROOT = Path(__file__).resolve().parents[1]
_TREE_DIGEST_DOMAIN = b"fyralis-release-source-tree-v1\x00"
_HATCHLING_VERSION = "1.32.0"
_GRYPE_NO_REPORT_RETRIES = 2
_GRYPE_NO_REPORT_RETRY_DELAY_SECONDS = 1


def _run(
    command: Sequence[str],
    *,
    cwd: Path = ROOT,
    check: bool = True,
    input_text: str | None = None,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        command,
        cwd=cwd,
        check=False,
        input=input_text,
        env=env,
        capture_output=True,
        text=True,
    )
    if check and result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise RuntimeError(f"command failed ({' '.join(command[:3])}): {detail[-4000:]}")
    return result


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_tree_digest(root: Path, paths: Iterable[Path]) -> str:
    digest = hashlib.sha256(_TREE_DIGEST_DOMAIN)
    normalized: list[tuple[str, Path]] = []
    for path in paths:
        resolved = path if path.is_absolute() else root / path
        relative = resolved.relative_to(root).as_posix()
        normalized.append((relative, resolved))
    if len({relative for relative, _ in normalized}) != len(normalized):
        raise ValueError("source tree digest paths must be unique")
    for relative, path in sorted(normalized):
        encoded_path = relative.encode("utf-8")
        content = path.read_bytes()
        digest.update(len(encoded_path).to_bytes(8, "big"))
        digest.update(encoded_path)
        digest.update(len(content).to_bytes(8, "big"))
        digest.update(content)
    return digest.hexdigest()


def _release_source_paths(root: Path) -> list[Path]:
    result = _run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=root)
    return [root / item for item in result.stdout.split("\x00") if item]


def _source_snapshot(root: Path) -> tuple[str, str, str]:
    revision = _run(["git", "rev-parse", "HEAD"], cwd=root).stdout.strip()
    status = _run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=root).stdout
    digest = source_tree_digest(root, _release_source_paths(root))
    return revision, status, digest


def _object(value: object, *, context: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{context} must be an object")
    return cast(dict[str, Any], value)


def validate_build_tool_versions(
    *,
    uv_version: str,
    hatchling_version: str,
    expected_uv: str,
    expected_hatchling: str,
) -> None:
    if re.fullmatch(rf"uv {re.escape(expected_uv)}(?: \([^)]+\))?", uv_version.strip()) is None:
        raise RuntimeError("uv runtime version does not match release policy")
    if hatchling_version.strip() != expected_hatchling:
        raise RuntimeError("Hatchling runtime version does not match build metadata")


def validate_runtime_inspection(value: object, *, policy: dict[str, Any]) -> None:
    if not isinstance(value, dict):
        raise RuntimeError("runtime inspection must be a JSON object")
    expected = {
        "schema_version": "fyralis-release-inspection-v2",
        "version": __version__,
        "python_runtime": policy["image"]["python_version"],
        "target_python": policy["image"]["python_version"],
        "target_platform": policy["image"]["platform"],
        "image_repository": policy["image"]["repository"],
        "commands": policy["commands"],
        "migration_count": load_migration_bundle().migration_count,
        "migration_set_digest": load_migration_bundle().migration_set_digest,
        "release_policy_digest": hashlib.sha256(
            (ROOT / "deploy" / "release" / "policy.json").read_bytes()
        ).hexdigest(),
        "database_access_policy_digest": database_access_policy_digest(),
    }
    if set(value) != set(expected) or any(
        value.get(name) != expected_value for name, expected_value in expected.items()
    ):
        raise RuntimeError("runtime inspection does not match the release policy")


def cosign_verify_command(*, image: str, policy_path: Path) -> list[str]:
    if re.fullmatch(r"[^@\s]+@sha256:[a-f0-9]{64}", image) is None:
        raise ValueError("Cosign verification requires a digest-pinned image")
    policy = load_release_policy(policy_path)
    return [
        "docker",
        "run",
        "--rm",
        policy["tools"]["cosign"]["image"],
        "verify",
        "--certificate-oidc-issuer",
        policy["signing"]["issuer"],
        "--certificate-identity-regexp",
        policy["signing"]["identity_regexp"],
        image,
    ]


def _build_wheel(output: Path, *, policy: dict[str, Any]) -> tuple[Path, Path]:
    discovered = shutil.which("uv")
    uv = Path(discovered) if discovered is not None else Path(sys.executable).with_name("uv")
    if not uv.is_file():
        raise RuntimeError("the pinned uv executable is not available")
    uv_version = _run([str(uv), "--version"]).stdout
    validate_build_tool_versions(
        uv_version=uv_version,
        hatchling_version=_HATCHLING_VERSION,
        expected_uv=policy["tools"]["uv"]["version"],
        expected_hatchling=_HATCHLING_VERSION,
    )
    _run(
        [
            str(uv),
            "sync",
            "--frozen",
            "--only-group",
            "build",
            "--no-install-project",
            "--inexact",
        ]
    )
    hatchling_version = _run(
        [
            sys.executable,
            "-c",
            "from importlib.metadata import version; print(version('hatchling'))",
        ]
    ).stdout
    validate_build_tool_versions(
        uv_version=uv_version,
        hatchling_version=hatchling_version,
        expected_uv=policy["tools"]["uv"]["version"],
        expected_hatchling=_HATCHLING_VERSION,
    )
    _run([str(uv), "lock", "--check"])
    wheel_dir = output / "wheel"
    wheel_dir.mkdir(parents=True)
    environment = os.environ.copy()
    environment["SOURCE_DATE_EPOCH"] = _run(
        ["git", "show", "-s", "--format=%ct", "HEAD"]
    ).stdout.strip()
    _run(
        [
            str(uv),
            "build",
            "--wheel",
            "--no-build-isolation",
            "--no-build-logs",
            "--out-dir",
            str(wheel_dir),
        ],
        env=environment,
    )
    wheels = list(wheel_dir.glob("fyralis-*.whl"))
    if len(wheels) != 1:
        raise RuntimeError(f"expected one Fyralis wheel, found {len(wheels)}")
    requirements = wheel_dir / "requirements.txt"
    _run(
        [
            str(uv),
            "export",
            "--frozen",
            "--no-dev",
            "--extra",
            "code-index",
            "--extra",
            "code-embeddings",
            "--extra",
            "ingestion-runtime",
            "--no-emit-project",
            "--no-header",
            "--format",
            "requirements.txt",
            "--output-file",
            str(requirements),
        ]
    )
    return wheels[0], requirements


def _prepare_image_context(
    destination: Path,
    wheel: Path,
    requirements: Path,
    *,
    wheel_digest: str,
    requirements_digest: str,
    code_model_root: Path,
) -> Path:
    if _sha256(wheel) != wheel_digest or _sha256(requirements) != requirements_digest:
        raise RuntimeError("wheel inputs changed before preparing the image context")
    destination.mkdir(parents=True, exist_ok=True)
    if any(destination.iterdir()):
        raise RuntimeError("image context directory must be empty")
    shutil.copy2(ROOT / "Dockerfile", destination / "Dockerfile")
    shutil.copy2(ROOT / ".dockerignore", destination / ".dockerignore")
    wheel_directory = destination / "wheel"
    wheel_directory.mkdir()
    copied_wheel = wheel_directory / wheel.name
    copied_requirements = wheel_directory / "requirements.txt"
    shutil.copy2(wheel, copied_wheel)
    shutil.copy2(requirements, copied_requirements)
    model_directory = destination / "code-model"
    if not code_model_root.is_absolute() or code_model_root.is_symlink():
        raise RuntimeError("code model must be an absolute nonsymlink directory")
    for relative, digest in PINNED_JINA_CODE_MODEL_FILES_V1.items():
        source = code_model_root / relative
        if (
            not source.is_file()
            or source.is_symlink()
            or any(p.is_symlink() for p in source.parents)
        ):
            raise RuntimeError(f"code model file is not regular: {relative}")
        target = model_directory / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        with target.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise RuntimeError(f"code model file digest mismatch: {relative}")
    if _sha256(copied_wheel) != wheel_digest or _sha256(wheel) != wheel_digest:
        raise RuntimeError("wheel changed while preparing the image context")
    if (
        _sha256(copied_requirements) != requirements_digest
        or _sha256(requirements) != requirements_digest
    ):
        raise RuntimeError("requirements changed while preparing the image context")
    expected = {
        ".dockerignore",
        "Dockerfile",
        f"wheel/{wheel.name}",
        "wheel/requirements.txt",
    }
    expected.update("code-model/" + name for name in PINNED_JINA_CODE_MODEL_FILES_V1)
    actual = {
        path.relative_to(destination).as_posix()
        for path in destination.rglob("*")
        if path.is_file()
    }
    if actual != expected:
        raise RuntimeError(f"unexpected image context inventory: {sorted(actual - expected)}")
    return destination


def _build_image(
    output: Path,
    *,
    wheel: Path,
    requirements: Path,
    wheel_digest: str,
    requirements_digest: str,
    revision: str,
    policy: dict[str, Any],
    code_model_root: Path,
) -> tuple[str, str, Path]:
    tag = f"{policy['image']['repository']}:{__version__}-local-{uuid.uuid4().hex[:12]}"
    metadata_path = output / "build-metadata.json"
    with tempfile.TemporaryDirectory(prefix="fyralis-image-context-") as directory:
        context = _prepare_image_context(
            Path(directory),
            wheel,
            requirements,
            wheel_digest=wheel_digest,
            requirements_digest=requirements_digest,
            code_model_root=code_model_root,
        )
        _run(
            [
                "docker",
                "buildx",
                "build",
                "--platform",
                policy["image"]["platform"],
                "--pull",
                "--provenance=false",
                "--sbom=false",
                "--load",
                "--tag",
                tag,
                "--build-arg",
                f"FYRALIS_VERSION={__version__}",
                "--build-arg",
                f"FYRALIS_SOURCE_REVISION={revision}",
                "--build-arg",
                f"FYRALIS_WHEEL_DIGEST={wheel_digest}",
                "--metadata-file",
                str(metadata_path),
                str(context),
            ]
        )
    metadata = _object(json.loads(metadata_path.read_text()), context="BuildKit metadata")
    image_digest = metadata.get("containerimage.digest")
    config_digest = metadata.get("containerimage.config.digest")
    if (
        not isinstance(image_digest, str)
        or re.fullmatch(r"sha256:[a-f0-9]{64}", image_digest) is None
    ):
        raise RuntimeError("BuildKit did not report an OCI image digest")
    if (
        not isinstance(config_digest, str)
        or re.fullmatch(r"sha256:[a-f0-9]{64}", config_digest) is None
    ):
        raise RuntimeError("BuildKit did not report an image config digest")

    inspection = json.loads(_run(["docker", "image", "inspect", tag]).stdout)[0]
    if inspection["Architecture"] != "amd64" or inspection["Os"] != "linux":
        raise RuntimeError("built image platform does not match linux/amd64")
    if inspection["Config"]["User"] != "65532:65532":
        raise RuntimeError("built image does not use the approved non-root identity")
    labels = _object(inspection["Config"].get("Labels"), context="loaded image labels")
    expected_labels = {
        "org.opencontainers.image.version": __version__,
        "org.opencontainers.image.revision": revision,
        "org.fyralis.wheel.digest": wheel_digest,
    }
    if any(labels.get(name) != value for name, value in expected_labels.items()):
        raise RuntimeError("loaded image labels do not bind the release source and wheel")
    descriptor = _object(inspection.get("Descriptor"), context="loaded image descriptor")
    annotations = _object(descriptor.get("annotations"), context="loaded image annotations")
    descriptor_matches = descriptor.get("digest") == image_digest
    config_matches = annotations.get("config.digest") == config_digest
    if not descriptor_matches or not config_matches:
        raise RuntimeError("loaded image does not match BuildKit metadata")

    for arguments in (["version"], ["migrations", "inspect"]):
        _run(["docker", "run", "--rm", "--entrypoint", "fyralis", tag, *arguments])
    _prove_role_commands(tag)
    _run(
        [
            "docker",
            "run",
            "--rm",
            "--network=none",
            "--read-only",
            "--memory=2g",
            "--cpus=2",
            "--entrypoint",
            "/opt/fyralis/bin/python",
            tag,
            "-c",
            "import math; from pathlib import Path; "
            "from fyralis.code_index import PinnedJinaCodeEmbedderV1; "
            "m=PinnedJinaCodeEmbedderV1(Path('/opt/fyralis/models/jina-code')); "
            "v=m.embed(('def release_checkpoint(): return True',)); "
            "assert len(v)==1 and len(v[0])==768; "
            "assert all(math.isfinite(x) for x in v[0]); assert abs(sum(x*x for x in v[0])-1)<1e-5",
        ]
    )
    runtime_inspection = json.loads(
        _run(["docker", "run", "--rm", "--entrypoint", "fyralis", tag, "release", "inspect"]).stdout
    )
    validate_runtime_inspection(runtime_inspection, policy=policy)

    archive = output / "fyralis-image.tar"
    _run(["docker", "save", "--output", str(archive), tag])
    archive.chmod(0o444)
    return tag, image_digest, archive


def _role_container_command(image_tag: str, role: RuntimeRole, *arguments: str) -> list[str]:
    environment = {
        "FYRALIS_ROLE": role.value,
        "FYRALIS_RELEASE_VERSION": __version__,
        "FYRALIS_ROLE_ENABLED": "false",
        "FYRALIS_SOURCE_INTAKE_ENABLED": "false",
        "FYRALIS_ROUTE_RELEASE_ENABLED": "false",
        "FYRALIS_THINK_ENABLED": "false",
        "FYRALIS_DATABASE_CONNECTIONS_PER_POD": str(ROLE_SPECS[role].database_connections_per_pod),
    }
    command = ["docker", "run", "--rm"]
    for name, value in environment.items():
        command.extend(("--env", f"{name}={value}"))
    command.extend(("--entrypoint", "fyralis", image_tag, *arguments))
    return command


def _prove_role_commands(image_tag: str) -> None:
    installed_roles = json.loads(
        _run(
            [
                "docker",
                "run",
                "--rm",
                "--entrypoint",
                "fyralis",
                image_tag,
                "roles",
                "inspect",
            ]
        ).stdout
    )
    if installed_roles != role_inspection():
        raise RuntimeError("built image role catalog does not match the release source")

    for role in RuntimeRole:
        live = _run(
            _role_container_command(image_tag, role, "role", "probe", role.value, "live"),
            check=False,
        )
        ready = _run(
            _role_container_command(image_tag, role, "role", "probe", role.value, "ready"),
            check=False,
        )
        run = _run(
            _role_container_command(image_tag, role, "role", "run", role.value),
            check=False,
        )
        expected_live = {
            "schema_version": "fyralis-role-probe-v1",
            "role": role.value,
            "kind": "live",
            "ok": True,
            "status": "configured",
        }
        expected_ready = {
            "schema_version": "fyralis-role-probe-v1",
            "role": role.value,
            "kind": "ready",
            "ok": False,
            "status": "disabled",
        }
        try:
            live_value = json.loads(live.stdout)
            ready_value = json.loads(ready.stdout)
        except json.JSONDecodeError as error:
            raise RuntimeError(
                f"built image returned an invalid {role.value} role probe"
            ) from error
        if live.returncode != 0 or live_value != expected_live:
            raise RuntimeError(f"built image {role.value} liveness command is invalid")
        if ready.returncode != 1 or ready_value != expected_ready:
            raise RuntimeError(f"built image {role.value} readiness command is not fail-closed")
        if run.returncode != 78 or run.stderr.strip() != f"role '{role.value}' is disabled":
            raise RuntimeError(f"built image {role.value} run command is not fail-closed")


def _migration_database_is_ready(database: str, database_name: str) -> bool:
    result = _run(
        [
            "docker",
            "exec",
            database,
            "psql",
            "-h",
            "127.0.0.1",
            "-At",
            "-U",
            "postgres",
            "-d",
            database_name,
            "-c",
            "SELECT 1",
        ],
        check=False,
    )
    return result.returncode == 0 and result.stdout.strip() == "1"


def _prove_migrations(image_tag: str, *, policy: dict[str, Any]) -> None:
    suffix = uuid.uuid4().hex[:12]
    network = f"fyralis-release-{suffix}"
    database = f"fyralis-release-db-{suffix}"
    database_name = "fyralis_release"
    password = secrets.token_hex(24)
    migration_password = secrets.token_hex(24)
    with tempfile.TemporaryDirectory(prefix="fyralis-release-env-") as directory:
        environment_dir = Path(directory)
        database_env = environment_dir / "database.env"
        database_env.write_text(
            f"POSTGRES_PASSWORD={password}\nPOSTGRES_DB={database_name}\n", encoding="utf-8"
        )
        database_env.chmod(0o600)
        migration_env = environment_dir / "migration.env"
        migration_env.write_text(
            "FYRALIS_DATABASE_URL="
            f"postgresql://fyralis_migrator:{migration_password}@{database}:5432/{database_name}\n"
            f"FYRALIS_EXPECTED_MIGRATION_SET_DIGEST={load_migration_bundle().migration_set_digest}\n"
            f"FYRALIS_MIGRATION_ATTEMPT_ID={uuid.uuid4().hex}\n",
            encoding="utf-8",
        )
        migration_env.chmod(0o600)

        _run(["docker", "network", "create", network])
        try:
            _run(
                [
                    "docker",
                    "run",
                    "--detach",
                    "--name",
                    database,
                    "--network",
                    network,
                    "--env-file",
                    str(database_env),
                    policy["tools"]["migration_database"]["image"],
                ]
            )
            for _ in range(60):
                if _migration_database_is_ready(database, database_name):
                    break
                time.sleep(1)
            else:
                raise RuntimeError("disposable migration database did not become ready")

            bootstrap = (
                "CREATE EXTENSION IF NOT EXISTS vector;\n"
                f"CREATE ROLE fyralis_migrator LOGIN PASSWORD '{migration_password}';\n"
                f"GRANT CREATE ON DATABASE {database_name} TO fyralis_migrator;\n"
            )
            _run(
                [
                    "docker",
                    "exec",
                    "--interactive",
                    database,
                    "psql",
                    "-v",
                    "ON_ERROR_STOP=1",
                    "-U",
                    "postgres",
                    "-d",
                    database_name,
                ],
                input_text=bootstrap,
            )
            capabilities = _run(
                [
                    "docker",
                    "exec",
                    database,
                    "psql",
                    "-At",
                    "-U",
                    "postgres",
                    "-d",
                    database_name,
                    "-c",
                    (
                        "SELECT current_setting('server_version_num')::int / 10000; "
                        "SELECT extversion FROM pg_extension WHERE extname = 'vector';"
                    ),
                ]
            ).stdout.splitlines()
            if capabilities != ["16", "0.8.6"]:
                raise RuntimeError(
                    f"migration database capabilities do not match policy: {capabilities}"
                )
            for _ in range(2):
                _run(
                    [
                        "docker",
                        "run",
                        "--rm",
                        "--network",
                        network,
                        "--env-file",
                        str(migration_env),
                        "--entrypoint",
                        "fyralis",
                        image_tag,
                        "migrations",
                        "apply",
                    ]
                )
            count = _run(
                [
                    "docker",
                    "exec",
                    database,
                    "psql",
                    "-At",
                    "-U",
                    "postgres",
                    "-d",
                    database_name,
                    "-c",
                    "SELECT count(*) FROM fyralis_migrations.applied_migrations",
                ]
            ).stdout.strip()
            expected_count = str(load_migration_bundle().migration_count)
            if count != expected_count:
                raise RuntimeError(f"expected {expected_count} applied migrations, found {count}")
        finally:
            _run(["docker", "rm", "--force", "--volumes", database], check=False)
            _run(["docker", "network", "rm", network], check=False)


def _generate_sbom(output: Path, archive: Path, *, policy: dict[str, Any]) -> tuple[Path, object]:
    result = _run(
        [
            "docker",
            "run",
            "--rm",
            "--network",
            "none",
            "--env",
            "SYFT_CHECK_FOR_APP_UPDATE=false",
            "--volume",
            f"{archive}:/image.tar:ro",
            policy["tools"]["syft"]["image"],
            "docker-archive:/image.tar",
            "--output",
            "cyclonedx-json@1.6",
        ]
    )
    path = output / "sbom.cdx.json"
    path.write_text(result.stdout, encoding="utf-8")
    value: object = json.loads(result.stdout)
    sbom = _object(value, context="CycloneDX SBOM")
    if sbom.get("bomFormat") != "CycloneDX" or sbom.get("specVersion") != "1.6":
        raise RuntimeError("Syft did not generate CycloneDX 1.6 JSON")
    components = sbom.get("components")
    if not isinstance(components, list) or not any(
        isinstance(component, dict)
        and _normal_component_name(component.get("name")) == "fyralis"
        and component.get("version") == __version__
        for component in components
    ):
        raise RuntimeError("SBOM does not contain the installed Fyralis release")
    return path, value


def _normal_component_name(value: object) -> str:
    return value.casefold().replace("_", "-") if isinstance(value, str) else ""


def _scan_sbom(output: Path, sbom: Path, *, policy: dict[str, Any]) -> tuple[Path, object, str]:
    vulnerability = policy["vulnerability"]
    command = [
        "docker",
        "run",
        "--rm",
        "--volume",
        f"{sbom}:/sbom.json:ro",
        "--env",
        "GRYPE_DB_VALIDATE_AGE=true",
        "--env",
        f"GRYPE_DB_MAX_ALLOWED_BUILT_AGE={vulnerability['maximum_database_age_hours']}h",
        "--env",
        "GRYPE_DB_REQUIRE_UPDATE_CHECK=true",
        policy["tools"]["grype"]["image"],
        "sbom:/sbom.json",
        "--output",
        "json",
        "--fail-on",
        "high",
    ]
    result = _run(command, check=False)
    for _attempt in range(_GRYPE_NO_REPORT_RETRIES):
        if result.stdout:
            break
        time.sleep(_GRYPE_NO_REPORT_RETRY_DELAY_SECONDS)
        result = _run(command, check=False)
    if not result.stdout:
        raise RuntimeError(f"Grype produced no JSON report: {result.stderr.strip()}")
    path = output / "grype-report.json"
    path.write_text(result.stdout, encoding="utf-8")
    value: object = json.loads(result.stdout)
    built = validate_grype_database_age(
        value,
        now=datetime.now(UTC),
        maximum_age=timedelta(hours=vulnerability["maximum_database_age_hours"]),
    )
    blocked = blocking_vulnerabilities(value, severities=set(vulnerability["fail_severities"]))
    if blocked:
        raise RuntimeError(
            f"vulnerability policy blocked {len(blocked)} finding(s): {sorted(blocked)}"
        )
    if result.returncode != 0:
        raise RuntimeError(f"Grype failed without a policy finding: {result.stderr.strip()}")
    return path, value, built


def validate_candidate_artifacts(
    manifest: object,
    *,
    wheel: Path,
    sbom: Path,
    scan_report: Path,
) -> None:
    violations = check_manifest_artifacts(
        manifest,
        wheel=wheel,
        sbom=sbom,
        scan_report=scan_report,
    )
    if violations:
        raise RuntimeError(f"release artifact validation failed: {violations}")


def build_release_candidate(
    output: Path,
    *,
    code_model_root: Path | None = None,
) -> dict[str, object]:
    if output.exists() and any(output.iterdir()):
        raise RuntimeError(f"release output directory is not empty: {output}")
    output.mkdir(parents=True, exist_ok=True)
    initial_snapshot = _source_snapshot(ROOT)
    revision, status, tree_digest = initial_snapshot
    if status:
        raise RuntimeError("release candidates require a clean Git tree")
    if code_model_root is None:
        raise RuntimeError(
            "release candidates require --code-model-root with the pinned local bundle"
        )

    policy_path = ROOT / "deploy" / "release" / "policy.json"
    policy = load_release_policy(policy_path)
    violations = check_dependency_sources(ROOT / "pyproject.toml", ROOT / "uv.lock")
    violations.extend(
        check_migration_hash_lock(
            ROOT / "migrations", ROOT / "deploy" / "release" / "migrations.sha256"
        )
    )
    violations.extend(check_release_configuration(ROOT / "Dockerfile", policy_path))
    violations.extend(check_deployment_sources(ROOT / "deploy" / "helm" / "fyralis"))
    if violations:
        raise RuntimeError(f"release input checks failed: {violations}")

    wheel, requirements = _build_wheel(output, policy=policy)
    wheel_digest = _sha256(wheel)
    requirements_digest = _sha256(requirements)
    with zipfile.ZipFile(wheel) as archive:
        archive_violations = check_archive_members(archive.namelist())
    if archive_violations:
        raise RuntimeError(f"wheel contains donor artifacts: {archive_violations}")

    image_tag, image_digest, image_archive = _build_image(
        output,
        wheel=wheel,
        requirements=requirements,
        wheel_digest=wheel_digest,
        requirements_digest=requirements_digest,
        revision=revision,
        policy=policy,
        code_model_root=code_model_root,
    )
    _prove_migrations(image_tag, policy=policy)
    sbom_path, sbom_value = _generate_sbom(output, image_archive, policy=policy)
    sbom_violations = check_sbom(sbom_value)
    if sbom_violations:
        raise RuntimeError(f"SBOM contains donor artifacts: {sbom_violations}")
    sbom_digest = _sha256(sbom_path)
    scan_path, _, database_built_at = _scan_sbom(output, sbom_path, policy=policy)
    scan_report_digest = _sha256(scan_path)

    cosign_version = _run(["docker", "run", "--rm", policy["tools"]["cosign"]["image"], "version"])
    if policy["tools"]["cosign"]["version"] not in (cosign_version.stdout + cosign_version.stderr):
        raise RuntimeError("Cosign runtime version does not match release policy")
    cosign_verify_command(
        image=f"{policy['image']['repository']}@{image_digest}", policy_path=policy_path
    )

    final_violations = check_dependency_sources(ROOT / "pyproject.toml", ROOT / "uv.lock")
    final_violations.extend(
        check_migration_hash_lock(
            ROOT / "migrations", ROOT / "deploy" / "release" / "migrations.sha256"
        )
    )
    final_violations.extend(check_release_configuration(ROOT / "Dockerfile", policy_path))
    final_violations.extend(check_deployment_sources(ROOT / "deploy" / "helm" / "fyralis"))
    if final_violations:
        raise RuntimeError(f"release inputs changed during the build: {final_violations}")
    if _sha256(wheel) != wheel_digest or _sha256(requirements) != requirements_digest:
        raise RuntimeError("release wheel inputs changed during the build")

    manifest = build_release_manifest(
        source_revision=revision,
        source_tree_digest=tree_digest,
        uv_lock_digest=_sha256(ROOT / "uv.lock"),
        wheel_filename=wheel.name,
        wheel_digest=wheel_digest,
        image_digest=image_digest,
        sbom_digest=sbom_digest,
        scan_report_digest=scan_report_digest,
        scan_database_built_at=database_built_at,
    )
    validate_release_manifest(manifest, policy=policy)
    validate_candidate_artifacts(
        manifest,
        wheel=wheel,
        sbom=sbom_path,
        scan_report=scan_path,
    )
    if _source_snapshot(ROOT) != initial_snapshot:
        raise RuntimeError("release source revision or bytes changed during the build")
    manifest_path = output / "release-manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    try:
        validate_candidate_artifacts(
            manifest,
            wheel=wheel,
            sbom=sbom_path,
            scan_report=scan_path,
        )
        if _source_snapshot(ROOT) != initial_snapshot:
            raise RuntimeError("release source revision or bytes changed during finalization")
    except (OSError, RuntimeError, ValueError):
        manifest_path.unlink(missing_ok=True)
        raise
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=ROOT / "dist" / "release")
    parser.add_argument("--code-model-root", type=Path, required=True)
    args = parser.parse_args()
    try:
        manifest = build_release_candidate(
            args.output_dir.resolve(),
            code_model_root=args.code_model_root.absolute(),
        )
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        print(f"release-candidate: FAILED: {error}")
        return 1
    image = _object(manifest.get("image"), context="release manifest image")
    print(
        json.dumps(
            {
                "status": "locally_verified_signature_pending",
                "manifest": str((args.output_dir / "release-manifest.json").resolve()),
                "image_digest": image["digest"],
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
