"""One portable source/frontend/schema inventory for the provider-disabled team host."""

import ast
import hashlib
import json
import tomllib
from configparser import ConfigParser
from email.parser import BytesParser
from io import BytesIO
from pathlib import Path
from typing import Literal
from zipfile import ZipFile

from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from pydantic import Field

from fyralis.app.migrations import load_migration_bundle
from fyralis.foundation import Contract
from fyralis.product.session import SESSION_CONTRACT_VERSION

ReleaseProfile = Literal["standard", "jagadamba"]

SOURCE_DIRS = (
    "src/fyralis",
    "migrations",
    "plugins/web/client/src",
    "plugins/web/client/public",
    "deploy/release",
    "plugins/web/python/src",
    "plugins/whatsapp/python/src",
    "plugins/sap_b1/python/src",
)
SAP_HELPER_FILES = tuple(
    "services/sap-b1-di-helper/" + name
    for name in (
        "Program.cs",
        "ComAutomation.cs",
        "ComFixtureAutomation.cs",
        "ComJson.cs",
        "ComMetadata.cs",
        "ComProjection.cs",
        "ComRows.cs",
        "ComSdkPreflight.cs",
        "ComSession.cs",
        "ComV2Protocol.cs",
        "ComWindows.cs",
        "SapB1DiHelper.csproj",
        "global.json",
        "README.md",
        "COM-V2.md",
    )
)
SOURCE_FILES = (
    *SAP_HELPER_FILES,
    "README.md",
    "pyproject.toml",
    "uv.lock",
    "plugins/web/python/pyproject.toml",
    "plugins/whatsapp/python/pyproject.toml",
    "plugins/sap_b1/python/pyproject.toml",
    "scripts/gateway_plugin_build.py",
    "scripts/build_gateway_bundle.py",
    "scripts/run_whatsapp_gateway_core.py",
    "plugins/web/client/package.json",
    "plugins/web/client/package-lock.json",
    "plugins/web/client/index.html",
    "plugins/web/client/vite.config.ts",
    "plugins/web/client/tsconfig.json",
    "plugins/web/client/tsconfig.app.json",
    "plugins/web/client/tsconfig.node.json",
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
    "plugins/web/client/package-lock.json",
    "plugins/web/client/dist/index.html",
    "plugins/web/client/dist/release-id.json",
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
            if relative.parts[:4] == ("plugins", "web", "client", "src") and (
                "prototypes" in relative.parts[4:]
                or "test" in relative.parts[4:]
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

        selected.update(_source_inventory(root, ("plugins/whatsapp/edge/src",)))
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
        p.relative_to(root).as_posix()
        for p in (root / "plugins/web/client/dist").rglob("*")
        if p.is_file()
    )
    wheels = set()
    if profile == "jagadamba":
        wheels = {p.relative_to(root).as_posix() for p in (root / "artifacts").glob("*.whl")}
    return tuple(sorted(set(source_files(root, profile=profile)) | set(static) | wheels))


def _required_files(root: Path, profile: ReleaseProfile) -> set[str]:
    required = set(REQUIRED)
    if profile == "jagadamba":
        from scripts.jagadamba_release import PROFILE_FILES, permits_path

        paths = _source_inventory(root, (*SOURCE_DIRS, "plugins/whatsapp/edge/src"))
        if any(not permits_path(name) for name in paths):
            raise ValueError("Jagadamba release contains an unused source connector")
        required.update(PROFILE_FILES)
        required.update(
            {
                "plugins/whatsapp/edge/package.json",
                "plugins/whatsapp/edge/package-lock.json",
                "plugins/whatsapp/edge/src/index.ts",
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
        elif path in SAP_HELPER_FILES:
            expected["fyralis/sap_b1_helper/" + Path(path).name] = digest
    wheel = next(path for path in files if path.startswith("artifacts/") and path.endswith(".whl"))
    with ZipFile(root / wheel) as archive:
        members = [
            name
            for name in archive.namelist()
            if name.startswith("fyralis/") and not name.startswith("fyralis/gateway_plugins/")
        ]
        if len(members) != len(expected) or set(members) != set(expected):
            raise ValueError("Jagadamba wheel inventory differs from the release source")
        for name in members:
            if hashlib.sha256(archive.read(name)).hexdigest() != expected[name]:
                raise ValueError(f"Jagadamba wheel source differs from the release: {name}")
        _require_plugin_bundle_source_match(root, files, archive)


def _require_plugin_bundle_source_match(
    root: Path, files: dict[str, str], archive: ZipFile
) -> None:
    """Nested distributions are inert root-wheel bytes bound to the released candidate."""
    modules = {
        "web": "fyralis_gateway_web",
        "whatsapp": "fyralis_whatsapp",
        "sap_b1": "fyralis_sap_b1",
    }
    nested = [name for name in archive.namelist() if name.startswith("fyralis/gateway_plugins/")]
    selected = any(name.startswith("plugins/") and "/python/" in name for name in files)
    gateway_marker = "src/fyralis/gateway/compatibility.py"
    if (
        not selected
        and not nested
        and gateway_marker not in files
        and not (root / gateway_marker).is_file()
    ):
        # Only an actual legacy core can omit plugins. Removing every selected
        # plugin/bundle from a gateway candidate cannot turn it into legacy evidence.
        return
    if len(nested) != 3 or any(not name.endswith(".whl") for name in nested):
        raise ValueError("Gateway release requires exactly three nested plugin wheels")
    if any(name not in files for name in SAP_HELPER_FILES):
        raise ValueError("Gateway release is missing its native SAP helper source inputs")
    module = ast.parse((root / "src/fyralis/__init__.py").read_text())
    version = next(
        ast.literal_eval(node.value)
        for node in module.body
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == "__version__" for target in node.targets
        )
    )
    candidate = hashlib.sha256()
    for path in sorted((root / "src/fyralis").rglob("*.py")):
        candidate.update(path.relative_to(root / "src/fyralis").as_posix().encode() + b"\0")
        candidate.update(hashlib.sha256(path.read_bytes()).digest())
    pin = {"version": version, "python_sources_sha256": candidate.hexdigest()}
    unused = set(nested)
    for plugin, package in modules.items():
        prefix = "plugins/" + plugin + "/python/"
        if prefix + "pyproject.toml" not in files:
            raise ValueError("Gateway release is missing its plugin package metadata")
        expected = {
            name.removeprefix(prefix + "src/"): digest
            for name, digest in files.items()
            if name.startswith(prefix + "src/")
        }
        matches = []
        for name in unused:
            with ZipFile(BytesIO(archive.read(name))) as wheel:
                if any(member.startswith(package + "/") for member in wheel.namelist()):
                    matches.append(name)
        if len(matches) != 1:
            raise ValueError("Gateway nested plugin identity differs from its selected package")
        name = matches[0]
        unused.remove(name)
        with ZipFile(BytesIO(archive.read(name))) as wheel:
            if any(
                not member.startswith((package + "/",)) and ".dist-info/" not in member
                for member in wheel.namelist()
            ):
                raise ValueError("Gateway nested plugin contains an unselected package")
            members = [
                member
                for member in wheel.namelist()
                if member.startswith(package + "/") and member != package + "/_core_pin.json"
            ]
            if set(members) != set(expected) or len(members) != len(expected):
                raise ValueError("Gateway nested plugin inventory differs from the release source")
            if any(
                hashlib.sha256(wheel.read(member)).hexdigest() != expected[member]
                for member in members
            ):
                raise ValueError("Gateway nested plugin source differs from the release")
            if json.loads(wheel.read(package + "/_core_pin.json")) != pin:
                raise ValueError("Gateway nested plugin candidate differs from the released core")
            metadata_paths = [
                member for member in wheel.namelist() if member.endswith(".dist-info/METADATA")
            ]
            if len(metadata_paths) != 1:
                raise ValueError("Gateway nested plugin has invalid distribution metadata")
            metadata = BytesParser().parsebytes(wheel.read(metadata_paths[0]))
            project = tomllib.loads((root / (prefix + "pyproject.toml")).read_text())["project"]
            expected_scripts = project.get("scripts", {})
            entry_paths = [
                member
                for member in wheel.namelist()
                if member.endswith(".dist-info/entry_points.txt")
            ]
            if len(entry_paths) > 1:
                raise ValueError("Gateway nested plugin has ambiguous entry points")
            entry_points = ConfigParser(interpolation=None)
            entry_points.optionxform = str
            if entry_paths:
                entry_points.read_string(wheel.read(entry_paths[0]).decode())
            actual_scripts = (
                dict(entry_points["console_scripts"])
                if entry_points.has_section("console_scripts")
                else {}
            )
            if actual_scripts != expected_scripts or set(entry_points.sections()) - {
                "console_scripts"
            }:
                raise ValueError(
                    "Gateway nested plugin entry points differ from its package source"
                )
            distribution = {
                "web": "fyralis-gateway-web",
                "whatsapp": "fyralis-whatsapp",
                "sap_b1": "fyralis-sap-b1",
            }[plugin]
            dependencies = metadata.get_all("Requires-Dist") or []
            requirement = Requirement(dependencies[0]) if len(dependencies) == 1 else None
            if (
                metadata.get("Name") != distribution
                or metadata.get("Version") != version
                or requirement is None
                or requirement.name != "fyralis"
                or requirement.specifier != SpecifierSet("==" + version)
                or requirement.extras
                or requirement.marker is not None
                or requirement.url is not None
                or SpecifierSet(metadata.get("Requires-Python", ""))
                != SpecifierSet(project["requires-python"])
            ):
                raise ValueError("Gateway nested plugin metadata differs from the released core")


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
    if json.loads((root / "plugins/web/client/dist/release-id.json").read_bytes()) != {
        "release_id": release_id
    }:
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
    if expected_runtime != root or static_root.resolve() != root / "plugins/web/client/dist":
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
    if json.loads((root / "plugins/web/client/dist/release-id.json").read_bytes()) != {
        "release_id": manifest.release_id
    }:
        raise ValueError("Frontend release ID differs from the runtime")
    return manifest
