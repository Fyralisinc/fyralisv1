"""One portable source/frontend/schema inventory for the provider-disabled team host."""

import hashlib
import json
from pathlib import Path
from typing import Literal
from zipfile import ZipFile

from pydantic import Field

from fyralis.app.migrations import load_migration_bundle
from fyralis.foundation import Contract
from fyralis.product.session import SESSION_CONTRACT_VERSION

ReleaseProfile = Literal["standard", "jagadamba"]

SOURCE_DIRS = ("src/fyralis", "migrations", "web/src", "web/public", "deploy/release")
SOURCE_FILES = (
    "README.md",
    "pyproject.toml",
    "uv.lock",
    "web/package.json",
    "web/package-lock.json",
    "web/index.html",
    "web/vite.config.ts",
    "web/tsconfig.json",
    "web/tsconfig.app.json",
    "web/tsconfig.node.json",
    "scripts/serve_company_preview.py",
    "scripts/serve_company_work_team.py",
    "scripts/work_system_gate.py",
    "scripts/qualify_goal_work_loop.py",
    "scripts/qualify_unfamiliar_company_work.py",
    "scripts/qualification_dependencies.py",
    "scripts/browser_origin.py",
    "scripts/company_host_config.py",
    "scripts/company_human_processing.py",
    "scripts/company_release.py",
    "scripts/prepare_company_release.py",
    "scripts/company_work_preview.py",
    "scripts/compact_database_history.py",
    "scripts/migrate.py",
    "scripts/check_package.py",
)
REQUIRED = (
    "pyproject.toml",
    "uv.lock",
    "web/package-lock.json",
    "web/dist/index.html",
    "web/dist/release-id.json",
    "scripts/serve_company_preview.py",
    "src/fyralis/__init__.py",
    "src/fyralis/evidence/signal_types.md",
)


class WorkQualification(Contract):
    """Build-time fingerprints allow full gate receipts to travel without private fixtures."""

    work_files_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    goal_files_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    goal_checkout_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


def manifest_digest(files: dict[str, str]) -> str:
    return hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()


class CompanyRelease(Contract):
    schema_version: Literal["company-release-v1"] = "company-release-v1"
    release_id: str = Field(min_length=1, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
    source_revision: str = Field(min_length=1)
    source_inventory_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    migration_set_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    session_contract_version: Literal["product-browser-session-v1"] = SESSION_CONTRACT_VERSION
    files: dict[str, str]
    work_qualification: WorkQualification | None = None
    profile: ReleaseProfile = Field(
        default="standard", exclude_if=lambda value: value == "standard"
    )


def _source_inventory(root: Path, directories: tuple[str, ...]) -> set[str]:
    selected: set[str] = set()
    for directory in directories:
        for path in (root / directory).rglob("*"):
            if (
                not path.is_file()
                or "__pycache__" in path.parts
                or path.suffix in {".pyc", ".pyo"}
                or path.name == ".DS_Store"
            ):
                continue
            relative = path.relative_to(root)
            if relative.parts[:2] == ("web", "src") and (
                "prototypes" in relative.parts[2:]
                or "test" in relative.parts[2:]
                or ".test." in path.name
            ):
                # Saved-company experiments and validation fixtures stay local, outside a
                # deployable product package. The original stores/records are untouched.
                continue
            selected.add(relative.as_posix())
    return selected


def source_files(root: Path, *, profile: ReleaseProfile = "standard") -> tuple[str, ...]:
    selected = _source_inventory(root, SOURCE_DIRS)
    selected.update(name for name in SOURCE_FILES if (root / name).is_file())
    if profile == "jagadamba":
        from scripts.jagadamba_release import PROFILE_FILES, permits_path

        selected.update(_source_inventory(root, ("services/whatsapp-gateway/src",)))
        selected.update(name for name in PROFILE_FILES if (root / name).is_file())
        selected = {name for name in selected if permits_path(name)}
    return tuple(sorted(selected))


def file_digest(root: Path, name: str) -> str:
    path = root / name
    if (
        Path(name).is_absolute()
        or ".." in Path(name).parts
        or not path.resolve().is_relative_to(root.resolve())
    ):
        raise ValueError("Release file path escapes its root")
    if path.is_symlink():
        raise ValueError("Release files must be materialized, not symlinks")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_digest(root: Path, *, profile: ReleaseProfile = "standard") -> str:
    inventory = {name: file_digest(root, name) for name in source_files(root, profile=profile)}
    return manifest_digest(inventory)


def release_files(root: Path, *, profile: ReleaseProfile = "standard") -> tuple[str, ...]:
    static = tuple(
        p.relative_to(root).as_posix() for p in (root / "web/dist").rglob("*") if p.is_file()
    )
    wheels = set()
    if profile == "jagadamba":
        wheels = {p.relative_to(root).as_posix() for p in (root / "artifacts").glob("*.whl")}
    return tuple(sorted(set(source_files(root, profile=profile)) | set(static) | wheels))


def _required_files(root: Path, profile: ReleaseProfile) -> set[str]:
    required = set(REQUIRED)
    if profile == "jagadamba":
        from scripts.jagadamba_release import PROFILE_FILES, permits_path

        paths = _source_inventory(root, (*SOURCE_DIRS, "services/whatsapp-gateway/src"))
        if any(not permits_path(name) for name in paths):
            raise ValueError("Jagadamba release contains an unused source connector")
        required.update(PROFILE_FILES)
        required.update(
            {
                "services/whatsapp-gateway/package.json",
                "services/whatsapp-gateway/package-lock.json",
                "services/whatsapp-gateway/src/index.ts",
            }
        )
        wheels = list((root / "artifacts").glob("*.whl"))
        if len(wheels) != 1:
            raise ValueError("Jagadamba release requires exactly one wheel built from its source")
        with ZipFile(wheels[0]) as archive:
            for path in archive.namelist():
                if path.startswith("fyralis/") and not permits_path("src/" + path):
                    raise ValueError("Jagadamba wheel contains an unused source connector")
    return required


def _require_wheel_source_match(root: Path, files: dict[str, str]) -> None:
    expected = {}
    for path, digest in files.items():
        if path.startswith("src/fyralis/"):
            expected[path.removeprefix("src/")] = digest
        elif path.startswith("migrations/"):
            expected["fyralis/" + path] = digest
        elif path.startswith("deploy/release/"):
            expected["fyralis/" + path.removeprefix("deploy/")] = digest
    wheel = next(path for path in files if path.startswith("artifacts/") and path.endswith(".whl"))
    with ZipFile(root / wheel) as archive:
        members = [name for name in archive.namelist() if name.startswith("fyralis/")]
        if len(members) != len(expected) or set(members) != set(expected):
            raise ValueError("Jagadamba wheel inventory differs from the release source")
        for name in members:
            if hashlib.sha256(archive.read(name)).hexdigest() != expected[name]:
                raise ValueError(f"Jagadamba wheel source differs from the release: {name}")


def write_manifest(
    root: Path,
    *,
    release_id: str,
    source_revision: str,
    work_qualification: WorkQualification | None = None,
    profile: ReleaseProfile = "standard",
) -> Path:
    root = root.resolve()
    if any(not (root / name).is_file() for name in _required_files(root, profile)):
        raise ValueError(
            "Release is incomplete: source, lockfiles, resources and built frontend are required"
        )
    if json.loads((root / "web/dist/release-id.json").read_bytes()) != {"release_id": release_id}:
        raise ValueError("Frontend release ID differs; rebuild with VITE_FYRALIS_RELEASE_ID")
    files = {name: file_digest(root, name) for name in release_files(root, profile=profile)}
    if profile == "jagadamba":
        _require_wheel_source_match(root, files)
    manifest = CompanyRelease(
        release_id=release_id,
        source_revision=source_revision,
        work_qualification=work_qualification,
        profile=profile,
        source_inventory_digest=source_digest(root, profile=profile),
        migration_set_digest=load_migration_bundle(root / "migrations").migration_set_digest,
        files=files,
    )
    path = root / "release.json"
    path.write_text(manifest.model_dump_json(indent=2) + "\n")
    return path


def verify_release(
    path: Path, *, static_root: Path, runtime_root: Path | None = None
) -> CompanyRelease:
    root = path.resolve().parent
    expected_runtime = (runtime_root or Path(__file__).resolve().parents[1]).resolve()
    if expected_runtime != root or static_root.resolve() != root / "web/dist":
        raise ValueError("Release runtime root and static root must belong to this same artifact")
    if runtime_root is None:
        import fyralis

        if Path(fyralis.__file__).resolve() != root / "src/fyralis/__init__.py":
            raise ValueError("Installed Fyralis imports must resolve to this release's source tree")
    manifest = CompanyRelease.model_validate_json(path.read_bytes())
    if set(release_files(root, profile=manifest.profile)) != set(manifest.files) or not (
        _required_files(root, manifest.profile) <= set(manifest.files)
    ):
        raise ValueError("Release file mismatch: inventory changed; rebuild the complete release")
    for name, digest in manifest.files.items():
        if file_digest(root, name) != digest:
            raise ValueError(f"Release file mismatch: {name}; rebuild the complete release")
    if source_digest(root, profile=manifest.profile) != manifest.source_inventory_digest:
        raise ValueError("Release source inventory mismatch")
    if (
        load_migration_bundle(root / "migrations").migration_set_digest
        != manifest.migration_set_digest
    ):
        raise ValueError("Release migration-set mismatch")
    if json.loads((root / "web/dist/release-id.json").read_bytes()) != {
        "release_id": manifest.release_id
    }:
        raise ValueError("Frontend release ID differs from the runtime")
    return manifest
