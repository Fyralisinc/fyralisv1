"""Prepare and verify the local Jagadamba staff-teaching artifact without modifying Git."""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
import platform
import shutil
import site
import subprocess
import sys
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BRANCH = "codex/jagadamba-pilot"
COLLECTIONS_SUITE = "tests/product/test_staff_taught_collections.py"
COLLECTIONS_TESTS = (
    "test_collections_from_signed_ask_with_two_way_staff_replies",
    "test_collections_reviews_each_installment_through_posting_and_reversal",
)
COLLECTIONS = tuple(f"{COLLECTIONS_SUITE}::{name}" for name in COLLECTIONS_TESTS)
CORPUS = "tests/fixtures/staff_taught_workflows/six_cases.json"
SCHEMA = "jagadamba-staff-workflow-freeze-v2"
INDEXES = {
    "source_sha256": "source-files.json",
    "harness_sha256": "harness-files.json",
    "corpus_sha256": "corpus-files.json",
    "runtime_sha256": "runtime.json",
    "release_sha256": "release/release.json",
}


def _digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _json(path: Path, value: object) -> None:
    with path.open("x") as stream:
        json.dump(value, stream, sort_keys=True, indent=2)
        stream.write("\n")


def _git(repo: Path, *args: str) -> bytes:
    return subprocess.check_output(["git", *args], cwd=repo)


def _names(repo: Path) -> list[str]:
    # Include each unstaged/untracked non-ignored file; a deleted tracked file stays absent.
    names = _git(repo, "ls-files", "--cached", "--others", "--exclude-standard", "-z")
    return sorted(
        {os.fsdecode(n) for n in names.split(b"\0") if n and (repo / os.fsdecode(n)).exists()}
    )


def _check_plain(root: Path, name: str) -> Path:
    path = root / name
    if not path.is_file() or path.resolve() != path or not path.is_relative_to(root):
        raise ValueError(f"Invalid or missing frozen file {name}")
    return path


def _tree(root: Path) -> dict[str, str]:
    result = {}
    for folder, dirs, files in os.walk(root):
        directory = Path(folder)
        if any((directory / name).is_symlink() for name in dirs):
            raise ValueError(f"Unexpected linked directory in {directory}")
        for file in files:
            name = (directory / file).relative_to(root).as_posix()
            result[name] = _digest(_check_plain(root, name))
    return result


def _python_runtime() -> dict:
    return {
        "python": sys.version,
        "python_sha256": _digest(Path(sys.executable)),
        "platform": platform.platform(),
        "packages": {
            d.metadata["Name"].lower(): d.version for d in importlib.metadata.distributions()
        },
    }


def _passing_junit(path: Path, *, bindings: dict[str, str] | None = None) -> None:
    cases = ET.parse(path).findall(".//testcase")
    if len(cases) != len(COLLECTIONS_TESTS) or {case.get("name") for case in cases} != set(
        COLLECTIONS_TESTS
    ):
        raise ValueError("Expected both native signed Collections journeys")
    required = (
        "independent_qualification",
        "published_method",
        "case_id",
        "source_revisions",
        "reconciliation",
        "signed_corrections",
    )
    module = COLLECTIONS_SUITE.removesuffix(".py").replace("/", ".")
    for case in cases:
        if case.get("classname") != module or any(
            case.find(tag) is not None for tag in ("skipped", "error", "failure")
        ):
            raise ValueError("Expected passing native signed Collections journeys")
        properties = {p.get("name"): p.get("value") for p in case.findall("properties/property")}
        if not all(properties.get(name) for name in required):
            raise ValueError(
                "Missing signed Collections qualification, reconciliation or correction evidence"
            )
        if bindings and any(properties.get(key) != expected for key, expected in bindings.items()):
            raise ValueError(
                f"{case.get('name')} was not bound to this packaged release and source"
            )


def _build(repo: Path, root: Path, build_packages: Path | None, *, seal: bool) -> dict:
    if _git(repo, "branch", "--show-current").decode().strip() != BRANCH:
        raise ValueError("Expected Jagadamba pilot checkout")
    revision = _git(repo, "rev-parse", "HEAD")
    root.mkdir(mode=0o700)
    source = root / "source"
    names = _names(repo)
    for name in names:
        file = _check_plain(repo, name)
        destination = source / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(file, destination)
    files = _tree(source)
    if seal and (
        names != _names(repo)
        or revision != _git(repo, "rev-parse", "HEAD")
        or any(_digest(_check_plain(repo, name)) != files[name] for name in names)
    ):
        raise RuntimeError("Checkout changed during capture. Retry with a fresh target.")
    _json(root / "source-files.json", files)
    _json(
        root / "harness-files.json",
        {n: h for n, h in files.items() if n.startswith(("tests/", "scripts/")) and n != CORPUS},
    )
    _json(root / "corpus-files.json", {CORPUS: files[CORPUS]} if CORPUS in files else {})
    env = {
        **os.environ,
        "PYTHONDONTWRITEBYTECODE": "1",
        "RUFF_NO_CACHE": "true",
        "GIT_DIR": os.fsdecode(_git(repo, "rev-parse", "--absolute-git-dir")).strip(),
        "GIT_WORK_TREE": str(source),
        "PYTHONPATH": os.pathsep.join(map(str, [source / "src", source])),
    }
    if build_packages:
        # Only used to build the wheel offline when the optional locked build group is elsewhere.
        env["PYTHONPATH"] += os.pathsep + os.pathsep.join(
            [*site.getsitepackages(), str(build_packages)]
        )
    modules = source / "plugins/web/client/node_modules"
    modules.symlink_to(repo / "plugins/web/client/node_modules", target_is_directory=True)
    try:
        declared = json.loads((source / "plugins/web/client/package-lock.json").read_bytes())[
            "packages"
        ]
        installed = json.loads((modules / ".package-lock.json").read_bytes())["packages"]
        if any(
            declared.get(name, {}).get("version") != entry["version"]
            for name, entry in installed.items()
        ):
            raise ValueError("Installed Vite build dependencies differ from the frontend lockfile")
        runtime = {
            "installed_web_lock_sha256": _digest(modules / ".package-lock.json"),
            "node_sha256": _digest(Path(shutil.which("node") or "node")),
            "runtime": _python_runtime(),
            "node": subprocess.check_output(["node", "--version"], text=True).strip(),
            "vite": json.loads((modules / "vite/package.json").read_bytes())["version"],
            "hatchling": subprocess.check_output(
                [
                    sys.executable,
                    "-c",
                    "import importlib.metadata as m; print(m.version('hatchling'))",
                ],
                env=env,
                cwd=source,
                text=True,
            ).strip(),
        }
        _json(root / "runtime.json", runtime)
        with (root / "build.log").open("x") as log:
            subprocess.run(
                [
                    sys.executable,
                    "-P",
                    "-m",
                    "scripts.prepare_company_release",
                    "--work",
                    "--profile",
                    "jagadamba",
                    "--release-id",
                    "staff-teaching-" + _digest(root / "source-files.json")[:16],
                    "--output",
                    str(root / "release"),
                ],
                cwd=source,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
                check=True,
            )
    finally:
        modules.unlink()
    if _tree(source) != files:
        raise ValueError("Packaging changed the captured source")
    # Only tests may fall back to the qualification snapshot; every product script must ship.
    (root / "harness").mkdir()
    (root / "harness/tests").symlink_to(Path("../source/tests"), target_is_directory=True)
    return {k: _digest(root / v) for k, v in INDEXES.items()}


def packaged_env(root: Path) -> dict[str, str]:
    release = root / "release"
    return {
        **os.environ,
        "PYTHONPATH": os.pathsep.join(map(str, [release / "src", release, root / "harness"])),
        "PYTHONDONTWRITEBYTECODE": "1",
        "FYRALIS_STAFF_FROZEN_RELEASE": str(release),
    }


def pytest_sessionstart(session) -> None:
    """Loaded explicitly for the packaged gate; reject an accidental mutable-checkout import."""
    release = Path(os.environ["FYRALIS_STAFF_FROZEN_RELEASE"])
    import fyralis
    import scripts.company_release

    if (
        Path(fyralis.__file__).resolve() != release / "src/fyralis/__init__.py"
        or Path(scripts.company_release.__file__).resolve()
        != release / "scripts/company_release.py"
    ):
        raise RuntimeError("Staff acceptance must use the exact packaged Jagadamba runtime")


def pytest_collection_modifyitems(items) -> None:
    root = Path(os.environ["FYRALIS_STAFF_FROZEN_RELEASE"]).parent
    for item in items:
        item.user_properties.extend((key, _digest(root / name)) for key, name in INDEXES.items())


def verify_freeze(manifest: Path) -> dict:
    path = manifest.resolve(strict=True)
    root = path.parent
    data = json.loads(path.read_bytes())
    if path.name != "manifest.json" or data["schema"] != SCHEMA or data["freeze_root"] != str(root):
        raise ValueError("Unknown or foreign staff workflow freeze")
    if data["collections_nodeids"] != list(COLLECTIONS):
        raise ValueError("Unexpected Collections journeys")
    for key, name in {
        **INDEXES,
        "collections_junit_sha256": "collections.xml",
        "prefreeze_collections_sha256": "prefreeze-collections.xml",
    }.items():
        if _digest(_check_plain(root, name)) != data[key]:
            raise ValueError(f"Frozen digest mismatch for {name}")
    harness = root / "harness"
    if {p.name for p in harness.iterdir()} != {"tests"} or (
        harness / "tests"
    ).resolve() != root / "source/tests":
        raise ValueError("Frozen test imports must expose only the captured test suite")
    source = json.loads((root / "source-files.json").read_bytes())
    if _tree(root / "source") != source:
        raise ValueError("Frozen qualification source changed")
    if json.loads((root / "corpus-files.json").read_bytes()) != {CORPUS: source[CORPUS]}:
        raise ValueError("Frozen teaching corpus does not match captured source")
    if json.loads((root / "runtime.json").read_bytes())["runtime"] != _python_runtime():
        raise ValueError("Python execution environment differs from frozen qualification")
    release = json.loads((root / "release/release.json").read_bytes())
    if release["profile"] != "jagadamba" or _tree(root / "release") != {
        **release["files"],
        "release.json": data["release_sha256"],
    }:
        raise ValueError("Packaged Jagadamba files changed")
    _passing_junit(root / "prefreeze-collections.xml")
    _passing_junit(root / "collections.xml", bindings={key: data[key] for key in INDEXES})
    return data


def run(repo: Path, root: Path, build_packages: Path | None, prefreeze_junit: Path | None) -> None:
    os.umask(0o077)
    if prefreeze_junit:
        _passing_junit(prefreeze_junit)
    digests = _build(repo, root, build_packages, seal=prefreeze_junit is not None)
    if prefreeze_junit is None:
        print(f"Packaging preflight passed: {root / 'release/release.json'}")
        return
    if not (root / "source" / CORPUS).is_file():
        raise ValueError("Missing six-workflow teaching corpus")
    shutil.copyfile(prefreeze_junit, root / "prefreeze-collections.xml")
    env = packaged_env(root)

    def run_collections(nodeid: str) -> Path:
        test = nodeid.split("::")[1]
        receipt = root / f"{test}.xml"
        with (root / f"{test}.log").open("x") as log:
            subprocess.run(
                [
                    sys.executable,
                    "-P",
                    "-m",
                    "pytest",
                    "-p",
                    "no:cacheprovider",
                    "-p",
                    "tests.support.staff_workflow_freeze",
                    "--import-mode=importlib",
                    "-o",
                    "pythonpath=",
                    "-o",
                    "junit_family=legacy",
                    "-q",
                    "-c",
                    str(root / "source/pyproject.toml"),
                    str(root / "source" / nodeid),
                    "--junitxml",
                    str(receipt),
                ],
                env=env,
                cwd=root,
                stdout=log,
                stderr=subprocess.STDOUT,
                check=True,
            )
        return receipt

    merged = ET.Element("testsuites")
    # Each pytest process owns a separate temporary PostgreSQL database.
    with ThreadPoolExecutor(max_workers=len(COLLECTIONS)) as pool:
        for receipt in pool.map(run_collections, COLLECTIONS):
            merged.extend(ET.parse(receipt).getroot().findall("testsuite"))
    ET.ElementTree(merged).write(root / "collections.xml", encoding="utf-8", xml_declaration=True)
    _passing_junit(root / "collections.xml", bindings=digests)
    _json(
        root / "manifest.json",
        {
            "schema": SCHEMA,
            "freeze_root": str(root),
            **digests,
            "collections_nodeids": COLLECTIONS,
            "collections_junit_sha256": _digest(root / "collections.xml"),
            "prefreeze_collections_sha256": _digest(root / "prefreeze-collections.xml"),
        },
    )
    verify_freeze(root / "manifest.json")
    for folder, _, names in os.walk(root, topdown=False):
        directory = Path(folder)
        for name in names:
            file = directory / name
            file.chmod(0o500 if os.access(file, os.X_OK) else 0o400)
        directory.chmod(0o500)
    print(f"Verified frozen Jagadamba build: {root / 'manifest.json'}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--output", type=Path, required=True, help="New private directory")
    parser.add_argument(
        "--build-packages", type=Path, help="Optional local locked Hatchling location"
    )
    parser.add_argument(
        "--prefreeze-collections-junit",
        type=Path,
        help="Seal and re-prove collections; omitted for preflight",
    )
    args = parser.parse_args()
    run(
        args.repo.resolve(),
        args.output.resolve(),
        args.build_packages,
        args.prefreeze_collections_junit,
    )
