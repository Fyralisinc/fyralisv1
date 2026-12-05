import hashlib
import json
import os
import shutil
import subprocess
import sys
import tomllib
import venv
import zipfile
from pathlib import Path

import pytest

from fyralis.app.migrations import apply_migrations, load_migration_bundle

ROOT = Path(__file__).resolve().parents[2]


def _build_wheel(destination: Path) -> Path:
    uv = shutil.which("uv") or str(Path(sys.executable).with_name("uv"))
    environment = os.environ.copy()
    environment["SOURCE_DATE_EPOCH"] = "1700000000"
    subprocess.run(
        [
            str(uv),
            "build",
            "--wheel",
            "--no-build-isolation",
            "--no-build-logs",
            "--out-dir",
            str(destination),
            str(ROOT),
        ],
        check=True,
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
    )
    return next(destination.glob("fyralis-*.whl"))


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_source_migration_bundle_matches_the_immutable_hash_lock() -> None:
    bundle = load_migration_bundle(ROOT / "migrations")
    locked = {
        line.split("  ", 1)[1]: line.split("  ", 1)[0]
        for line in (ROOT / "deploy" / "release" / "migrations.sha256").read_text().splitlines()
        if line
    }

    assert bundle.migration_count == len(locked) - 1
    assert bundle.origin == "explicit"
    assert locked == bundle.file_digests
    assert set(locked) == {"manifest.json", *bundle.migration_paths}


class _Context:
    def __enter__(self) -> "_Context":
        return self

    def __exit__(self, *_args: object) -> None:
        return None


class _Cursor(_Context):
    def __init__(self) -> None:
        self.statements: list[str] = []

    def execute(self, statement: object, *_args: object) -> None:
        self.statements.append(str(statement))

    def fetchone(self) -> None:
        return None

    def fetchall(self) -> list[object]:
        return []


class _Connection:
    def __init__(self) -> None:
        self.recording_cursor = _Cursor()

    def transaction(self) -> _Context:
        return _Context()

    def cursor(self) -> _Cursor:
        return self.recording_cursor


def test_migration_advisory_lock_precedes_ledger_ddl() -> None:
    connection = _Connection()

    apply_migrations(connection)  # type: ignore[arg-type]

    assert "pg_advisory_xact_lock" in connection.recording_cursor.statements[0]
    assert "CREATE SCHEMA" in connection.recording_cursor.statements[1]


def test_migration_execution_rejects_bytes_changed_after_bundle_load(tmp_path: Path) -> None:
    component = tmp_path / "sample"
    component.mkdir()
    migration = component / "001.sql"
    migration.write_text("SELECT 1;\n")
    (tmp_path / "manifest.json").write_text(
        json.dumps({"components": [{"name": "sample", "migrations": ["sample/001.sql"]}]})
    )
    bundle = load_migration_bundle(tmp_path)
    migration.write_text("SELECT 2;\n")

    with pytest.raises(RuntimeError, match="migration changed after bundle validation"):
        apply_migrations(_Connection(), bundle)  # type: ignore[arg-type]


def test_wheel_build_is_reproducible_and_carries_exact_migration_bytes(tmp_path: Path) -> None:
    first = _build_wheel(tmp_path / "first")
    second = _build_wheel(tmp_path / "second")

    assert _sha256(first) == _sha256(second)
    with zipfile.ZipFile(first) as wheel:
        names = set(wheel.namelist())
        packaged_manifest = wheel.read("fyralis/migrations/manifest.json")
        assert packaged_manifest == (ROOT / "migrations" / "manifest.json").read_bytes()
        assert (
            wheel.read("fyralis/release/policy.json")
            == (ROOT / "deploy" / "release" / "policy.json").read_bytes()
        )
        assert (
            wheel.read("fyralis/release/migrations.sha256")
            == (ROOT / "deploy" / "release" / "migrations.sha256").read_bytes()
        )
        assert (
            wheel.read("fyralis/release/database-access-v1.json")
            == (ROOT / "deploy" / "release" / "database-access-v1.json").read_bytes()
        )
        manifest = tomllib.loads((ROOT / "uv.lock").read_text())
        project = next(package for package in manifest["package"] if package["name"] == "fyralis")
        assert "version" not in project

        source_bundle = load_migration_bundle(ROOT / "migrations")
        for relative in source_bundle.migration_paths:
            assert (
                wheel.read(f"fyralis/migrations/{relative}")
                == (ROOT / "migrations" / relative).read_bytes()
            )

        assert not any(
            part in {"fyraliscore", "services"} for name in names for part in Path(name).parts
        )
        metadata = wheel.read("fyralis-0.1.0.dist-info/METADATA").decode()
        assert "Version: 0.1.0\n" in metadata
        entry_points = wheel.read("fyralis-0.1.0.dist-info/entry_points.txt").decode()
        assert entry_points == "[console_scripts]\nfyralis = fyralis.app.cli:main\n"


def test_fresh_wheel_runs_outside_the_checkout(tmp_path: Path) -> None:
    expected_count = load_migration_bundle(ROOT / "migrations").migration_count
    wheel = _build_wheel(tmp_path / "wheel")
    environment = tmp_path / "environment"
    venv.EnvBuilder(with_pip=True, symlinks=True).create(environment)
    python = environment / "bin" / "python"
    pip = environment / "bin" / "pip"
    executable = environment / "bin" / "fyralis"
    subprocess.run(
        [str(pip), "install", str(wheel)],
        check=True,
        capture_output=True,
        text=True,
    )
    clean_environment = {"PATH": str(environment / "bin"), "PYTHONPATH": ""}

    version = subprocess.run(
        [str(executable), "version"],
        check=True,
        cwd=tmp_path,
        env=clean_environment,
        capture_output=True,
        text=True,
    )
    assert version.stdout.strip() == "0.1.0"

    inspection = subprocess.run(
        [str(executable), "migrations", "inspect"],
        check=True,
        cwd=tmp_path,
        env=clean_environment,
        capture_output=True,
        text=True,
    )
    assert json.loads(inspection.stdout)["migration_count"] == expected_count
    assert '"origin":"package"' in inspection.stdout

    release = subprocess.run(
        [str(executable), "release", "inspect"],
        check=True,
        cwd=tmp_path,
        env=clean_environment,
        capture_output=True,
        text=True,
    )
    assert '"version":"0.1.0"' in release.stdout
    assert json.loads(release.stdout)["migration_count"] == expected_count

    imported = subprocess.run(
        [str(python), "-c", "import fyralis; print(fyralis.__version__)"],
        check=True,
        cwd=tmp_path,
        env=clean_environment,
        capture_output=True,
        text=True,
    )
    assert imported.stdout.strip() == "0.1.0"
